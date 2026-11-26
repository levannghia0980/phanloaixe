import os
import time
from collections import defaultdict, Counter
from typing import Dict, Any, Optional

import cv2
import numpy as np
import yaml

from .vehicle_detector import VehicleDetector
from .plate_detector import LicensePlateDetector
from .plate_ocr import VietnamesePlateOCR
from .brand_classifier import VehicleBrandClassifier


class VehicleRecognitionPipeline:
    """Pipeline nhận diện phương tiện, phân loại hãng và đọc biển số bằng ONNX Runtime."""

    def __init__(self, config_path: Optional[str] = None):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if config_path is None:
            config_path = os.path.join(base_dir, "configs", "config.yaml")

        self.config = {}
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                self.config = yaml.safe_load(f) or {}

        def _abs(rel: Optional[str]) -> Optional[str]:
            if not rel:
                return None
            return rel if os.path.isabs(rel) else os.path.join(base_dir, rel)

        self._abs = _abs
        p_cfg = self.config.get("pipeline", {})
        m_cfg = self.config.get("models", {})
        self.device = p_cfg.get("device", "cpu")
        device = self.device
        self.imgsz = int(p_cfg.get("imgsz", 640))
        self.calibration_path = _abs(m_cfg.get("brand_calibration", "weights/brand_calibration.json"))

        self.vehicle_detector = VehicleDetector(
            model_path=_abs(m_cfg.get("vehicle_detector", "weights/yolov8n.pt")),
            conf_thresh=float(p_cfg.get("conf_vehicle", 0.35)),
            iou_thresh=float(p_cfg.get("iou_threshold", 0.45)),
            device=device,
        )
        self.plate_detector = LicensePlateDetector(
            model_path=_abs(m_cfg.get("plate_detector", "weights/plate_det.onnx")),
            conf_thresh=float(p_cfg.get("conf_plate", 0.28)),
            device=device,
        )
        self.ocr_engine = VietnamesePlateOCR(
            model_path=_abs(m_cfg.get("plate_ocr", "weights/plate_ocr.onnx")),
            anpr_config_path=_abs(m_cfg.get("anpr_config", "weights/anpr_config.json")),
            provinces_path=os.path.join(base_dir, "configs", "vietnam_provinces.json"),
        )

        car_init = _abs(m_cfg.get("car_brand_classifier", "weights/car_brand_fast.onnx"))
        bike_init = _abs(m_cfg.get("bike_brand_classifier", "weights/bike_brand_fast.onnx"))
        self.active_profile = "accurate" if (car_init and "convnext" in car_init) else "fast"
        self._brand_cache: Dict[str, VehicleBrandClassifier] = {}
        self.brand_classifier = VehicleBrandClassifier(
            car_weights_path=car_init,
            bike_weights_path=bike_init,
            calibration_path=self.calibration_path,
            device=device,
        )
        self._brand_cache[self.active_profile] = self.brand_classifier
        self.track_history = defaultdict(lambda: {
            "brands": [],
            "brand_confs": [],
            "plates": [],
            "plate_provinces": {},
            "last_seen": time.time(),
        })

    def get_available_profiles(self):
        fast_ok = os.path.exists(self._abs("weights/car_brand_fast.onnx") or "") and os.path.exists(
            self._abs("weights/bike_brand_fast.onnx") or ""
        )
        acc_ok = os.path.exists(self._abs("weights/car_brand_convnext_int8.onnx") or "") and os.path.exists(
            self._abs("weights/bike_brand_convnext_int8.onnx") or ""
        )
        out = []
        if fast_ok:
            out.append({
                "key": "fast",
                "label": "EffNet-B0 (Nhanh ~55ms)",
                "desc": "EfficientNet-B0 chưng cất — tốc độ cao cho video & camera.",
            })
        if acc_ok:
            out.append({
                "key": "accurate",
                "label": "ConvNeXt INT8 (Chính xác)",
                "desc": "ConvNeXt-Tiny INT8 — độ chính xác cao nhất trên ảnh khó.",
            })
        return out

    def get_brand_classifier(self, profile: str) -> VehicleBrandClassifier:
        profile = "accurate" if profile == "accurate" else "fast"
        if profile in self._brand_cache:
            return self._brand_cache[profile]

        if profile == "accurate":
            c_path = self._abs("weights/car_brand_convnext_int8.onnx")
            b_path = self._abs("weights/bike_brand_convnext_int8.onnx")
        else:
            c_path = self._abs("weights/car_brand_fast.onnx")
            b_path = self._abs("weights/bike_brand_fast.onnx")

        if not (c_path and os.path.exists(c_path) and b_path and os.path.exists(b_path)):
            raise FileNotFoundError(f"Không tìm thấy bộ trọng số cho chế độ '{profile}'.")

        clf = VehicleBrandClassifier(
            car_weights_path=c_path,
            bike_weights_path=b_path,
            calibration_path=self.calibration_path,
            device=self.device,
        )
        self._brand_cache[profile] = clf
        return clf

    def set_brand_profile(self, profile: str) -> str:
        profile = "accurate" if profile == "accurate" else "fast"
        if profile == "fast" or profile == "accurate":
            self.brand_classifier = self.get_brand_classifier(profile)
            self.active_profile = profile
        return self.active_profile

    def _run_on_vehicles(self, image: np.ndarray, raw_vehicles, use_track_cache: bool = False) -> Dict[str, Any]:
        start_time = time.time()
        detected_vehicles = []
        annotated = image.copy()

        for veh in raw_vehicles:
            tid = veh["track_id"]
            vx1, vy1, vx2, vy2 = veh["bbox"]
            v_crop = veh["crop"]
            v_type = veh["type_group"]
            hist = self.track_history[tid]

            # Ở chế độ video, mỗi xe chỉ chạy phân loại hãng tối đa 3 lần khi đủ rõ để giữ tốc độ cao
            if use_track_cache and len(hist["brands"]) >= 3:
                voted_b = Counter(hist["brands"]).most_common(1)[0][0]
                brand_res = {"brand": voted_b, "confidence": float(np.mean(hist["brand_confs"])), "top3": []}
            else:
                brand_res = self.brand_classifier.classify(veh["brand_crop"], vehicle_type=v_type)
                if use_track_cache and brand_res["brand"] not in ("Other", "Unknown"):
                    hist["brands"].append(brand_res["brand"])
                    hist["brand_confs"].append(brand_res["confidence"])

            plates = self.plate_detector.detect_in_vehicle(v_crop, vehicle_type=v_type)
            best_plate_info = {
                "plate_number": "Không đọc được",
                "province": "Chưa rõ",
                "is_valid": False,
                "confidence": 0.0,
                "plate_bbox": None,
                "plate_type": None,
                "plate_color": "Chưa rõ",
            }
            if plates:
                p0 = plates[0]
                px1, py1, px2, py2 = p0["bbox"]
                ocr_res = self.ocr_engine.recognize(
                    p0["crop"],
                    vehicle_type=v_type,
                    plate_type_hint=p0.get("plate_type"),
                    corners=p0.get("corners"),
                )
                best_plate_info = {
                    "plate_number": ocr_res["plate_number"],
                    "province": ocr_res["province"],
                    "is_valid": ocr_res["is_valid"],
                    "confidence": ocr_res["confidence_score"],
                    "plate_bbox": [vx1 + px1, vy1 + py1, vx1 + px2, vy1 + py2],
                    "plate_type": p0.get("plate_type"),
                    "plate_color": ocr_res.get("plate_color", "Chưa rõ"),
                }
                if use_track_cache and ocr_res["is_valid"]:
                    hist["plates"].append(ocr_res["plate_number"])
                    hist["plate_provinces"][ocr_res["plate_number"]] = ocr_res["province"]

            voted_brand = Counter(hist["brands"]).most_common(1)[0][0] if hist["brands"] else brand_res["brand"]
            voted_plate = Counter(hist["plates"]).most_common(1)[0][0] if hist["plates"] else best_plate_info["plate_number"]

            item = {
                "id": tid,
                "type": v_type,
                "class_name": veh["class_name"],
                "bbox": [vx1, vy1, vx2, vy2],
                "confidence": veh["confidence"],
                "brand": voted_brand if use_track_cache else brand_res["brand"],
                "brand_confidence": round(brand_res["confidence"], 4),
                "brand_top3": brand_res.get("top3", []),
                "plate": best_plate_info,
                "voted_brand": voted_brand,
                "voted_plate": voted_plate,
            }
            detected_vehicles.append(item)
            self._draw_annotation(annotated, item)

        return {
            "total_vehicles": len(detected_vehicles),
            "vehicles": detected_vehicles,
            "inference_time_ms": round((time.time() - start_time) * 1000, 2),
            "annotated_image": annotated,
        }

    def process_image(self, image: np.ndarray) -> Dict[str, Any]:
        if image is None or image.size == 0:
            return {"vehicles": [], "total_vehicles": 0, "inference_time_ms": 0.0}
        raw_vehicles = self.vehicle_detector.detect(image, imgsz=self.imgsz, use_tracking=False)
        return self._run_on_vehicles(image, raw_vehicles, use_track_cache=False)

    def process_frame_with_tracking(self, frame: np.ndarray, frame_idx: int = 0) -> Dict[str, Any]:
        if frame is None or frame.size == 0:
            return {"vehicles": [], "total_vehicles": 0, "inference_time_ms": 0.0}
        raw_vehicles = self.vehicle_detector.detect(frame, imgsz=self.imgsz, use_tracking=True)
        return self._run_on_vehicles(frame, raw_vehicles, use_track_cache=True)

    def _draw_annotation(self, img: np.ndarray, veh: Dict[str, Any]):
        vx1, vy1, vx2, vy2 = veh["bbox"]
        is_moto = veh["type"] == "motorcycle"
        box_color = (30, 180, 255) if is_moto else (0, 200, 95)
        cv2.rectangle(img, (vx1, vy1), (vx2, vy2), box_color, 2)

        plate = veh["plate"]
        if plate["plate_bbox"]:
            px1, py1, px2, py2 = plate["plate_bbox"]
            cv2.rectangle(img, (px1, py1), (px2, py2), (0, 0, 255), 2)

        brand_txt = f"{veh['brand']} ({int(veh['brand_confidence'] * 100)}%)"
        plate_txt = f"{plate['plate_number']} [{plate['province']}]"
        t1 = f"{'XE MAY' if is_moto else 'O TO'} #{veh['id']}: {brand_txt}"
        t2 = f"BIEN SO: {plate_txt}"

        by1 = max(0, vy1 - 42)
        bx2 = min(img.shape[1], vx1 + 330)
        cv2.rectangle(img, (vx1, by1), (bx2, vy1), (20, 25, 30), -1)
        cv2.putText(img, t1, (vx1 + 5, by1 + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(img, t2, (vx1 + 5, by1 + 34), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 230, 255), 1, cv2.LINE_AA)
