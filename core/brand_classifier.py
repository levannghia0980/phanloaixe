import json
import os
from pathlib import Path
from typing import Dict, Any, Optional

import cv2
import numpy as np
import onnxruntime as ort


def _letterbox_square(bgr: np.ndarray, size: int, pad_color=(114, 114, 114)) -> np.ndarray:
    h, w = bgr.shape[:2]
    scale = min(size / max(1, h), size / max(1, w))
    nh, nw = max(1, int(round(h * scale))), max(1, int(round(w * scale)))
    resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((size, size, 3), pad_color, dtype=np.uint8)
    y0 = (size - nh) // 2
    x0 = (size - nw) // 2
    canvas[y0:y0 + nh, x0:x0 + nw] = resized
    return canvas


class VehicleBrandClassifier:
    """Phân loại hãng ô tô (15 hãng) và xe máy (7 hãng) bằng ONNX Runtime CPU."""

    CAR_BRANDS = [
        "Toyota", "Hyundai", "Kia", "VinFast", "Mazda",
        "Ford", "Honda", "Mitsubishi", "Suzuki", "Mercedes-Benz",
        "BMW", "Isuzu", "Peugeot", "Chevrolet", "Lexus",
    ]
    BIKE_BRANDS = ["Honda", "Yamaha", "Suzuki", "SYM", "Piaggio", "VinFast", "Kymco"]

    def __init__(
        self,
        car_weights_path: Optional[str] = "weights/car_brand_fast.onnx",
        bike_weights_path: Optional[str] = "weights/bike_brand_fast.onnx",
        calibration_path: Optional[str] = "weights/brand_calibration.json",
        device: str = "cpu",
    ):
        self.mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        self.std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        self.calib = {}

        if calibration_path and os.path.exists(calibration_path):
            with open(calibration_path, "r", encoding="utf-8") as f:
                self.calib = json.load(f)
            self.mean = np.array(self.calib.get("imagenet_mean", [0.485, 0.456, 0.406]), dtype=np.float32)
            self.std = np.array(self.calib.get("imagenet_std", [0.229, 0.224, 0.225]), dtype=np.float32)

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        providers = ["CPUExecutionProvider"]

        self.car_sess = self._load_session(car_weights_path, opts, providers)
        self.bike_sess = self._load_session(bike_weights_path, opts, providers)

        models_cfg = self.calib.get("models", {})
        if "cars" in models_cfg and models_cfg["cars"].get("class_names"):
            self.CAR_BRANDS = models_cfg["cars"]["class_names"]
        if "motorcycles" in models_cfg and models_cfg["motorcycles"].get("class_names"):
            self.BIKE_BRANDS = models_cfg["motorcycles"]["class_names"]

        self.car_meta = self._resolve_branch_meta("cars", car_weights_path)
        self.bike_meta = self._resolve_branch_meta("motorcycles", bike_weights_path)

    def _load_session(self, path: Optional[str], opts, providers):
        if path and os.path.exists(path):
            return ort.InferenceSession(path, sess_options=opts, providers=providers)
        return None

    def _resolve_branch_meta(self, branch: str, onnx_path: Optional[str]) -> Dict[str, Any]:
        b_cfg = self.calib.get("models", {}).get(branch, {})
        fname = Path(onnx_path).name if onnx_path else ""
        if "fast" in fname and "fast_calibration" in b_cfg:
            c = b_cfg["fast_calibration"]
            return {"img_size": int(c.get("img_size", 256)), "tau_sim": float(c.get("tau_sim", 0.45))}
        c = b_cfg.get("convnext_calibration", {})
        return {"img_size": int(self.calib.get("img_size", 336)), "tau_sim": float(c.get("tau_sim", 0.45))}

    def _preprocess(self, crop_bgr: np.ndarray, img_size: int) -> np.ndarray:
        sq = _letterbox_square(crop_bgr, img_size)
        rgb = cv2.cvtColor(sq, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        normed = (rgb - self.mean) / self.std
        return np.transpose(normed, (2, 0, 1))[None, ...]

    def classify_car(self, vehicle_crop: np.ndarray) -> Dict[str, Any]:
        return self._predict(vehicle_crop, self.car_sess, self.CAR_BRANDS, self.car_meta)

    def classify_bike(self, vehicle_crop: np.ndarray) -> Dict[str, Any]:
        return self._predict(vehicle_crop, self.bike_sess, self.BIKE_BRANDS, self.bike_meta)

    def classify(self, vehicle_crop: np.ndarray, vehicle_type: str = "car") -> Dict[str, Any]:
        if vehicle_crop is None or vehicle_crop.size == 0:
            return {"brand": "Unknown", "confidence": 0.0, "cosine": 0.0, "top3": []}
        if vehicle_type == "motorcycle":
            return self.classify_bike(vehicle_crop)
        return self.classify_car(vehicle_crop)

    def _predict(self, crop_bgr: np.ndarray, sess, class_names, meta) -> Dict[str, Any]:
        if sess is None:
            return {"brand": "Unknown", "confidence": 0.0, "cosine": 0.0, "top3": []}

        inp = self._preprocess(crop_bgr, meta["img_size"])
        in_name = sess.get_inputs()[0].name
        cos_scores, cal_probs, emb = sess.run(None, {in_name: inp})
        cos_1d = cos_scores[0]
        probs_1d = cal_probs[0]

        order = np.argsort(-probs_1d)
        top_idx = int(order[0])
        top_brand = class_names[top_idx]
        top_conf = float(probs_1d[top_idx])
        top_cos = float(cos_1d[top_idx])

        # Open-set: từ chối nếu độ tương đồng cosine thấp (xe bị cắt cụt/khuất góc không thấy logo)
        reject_thresh = max(0.36, meta["tau_sim"] * 0.75)
        if top_cos < reject_thresh:
            top_brand = "Other"

        top3 = [
            {"brand": class_names[int(i)], "confidence": round(float(probs_1d[int(i)]), 4)}
            for i in order[:3]
        ]
        return {
            "brand": top_brand,
            "confidence": round(top_conf, 4),
            "cosine": round(top_cos, 4),
            "top3": top3,
            "embedding": emb[0],
        }
