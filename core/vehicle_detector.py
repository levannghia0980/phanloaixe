import ast
import os
from pathlib import Path
from typing import Any, Dict, List

import numpy as np


class VehicleDetector:
    """
    Phát hiện & theo dõi phương tiện chạy ưu tiên trên ONNX Runtime CPU:
      - Tự nhận diện mô hình chuyên biệt 2 lớp (0: car, 1: motorcycle -> vehicle_det.onnx)
      - Hoặc tự fallback về mô hình COCO 80 lớp (yolov8n.onnx / yolov8n.pt).
    """

    COCO_FALLBACK_CLASSES = {
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck",
    }

    def __init__(
        self,
        model_path: str = "weights/vehicle_det.onnx",
        conf_thresh: float = 0.35,
        iou_thresh: float = 0.45,
        device: str = "cpu",
    ):
        self.conf_thresh = conf_thresh
        self.iou_thresh = iou_thresh
        self.device = device
        self.model = None
        self.resolved_path = self._resolve_model_path(model_path)
        self.is_onnx = bool(self.resolved_path and self.resolved_path.lower().endswith(".onnx"))
        self.onnx_imgsz = 640
        self.target_classes = dict(self.COCO_FALLBACK_CLASSES)

        if self.resolved_path and os.path.exists(self.resolved_path):
            from ultralytics import YOLO

            if self.is_onnx:
                self._inspect_onnx_metadata(self.resolved_path)
                self.model = YOLO(self.resolved_path, task="detect")
            else:
                self.model = YOLO(self.resolved_path)
                self._map_names_dict(getattr(self.model, "names", None))

    @staticmethod
    def _resolve_model_path(model_path: str) -> str:
        if model_path and os.path.exists(model_path):
            return model_path
        if model_path:
            w_dir = Path(model_path).parent
            for fallback_name in ("vehicle_det.onnx", "yolov8n.onnx", "yolov8n.pt"):
                cand = w_dir / fallback_name
                if cand.exists():
                    return str(cand)
        return model_path

    def _map_names_dict(self, names_obj: Any):
        if not isinstance(names_obj, dict):
            return
        mapped: Dict[int, str] = {}
        for k, v in names_obj.items():
            v_low = str(v).strip().lower()
            if v_low in ("car", "bus", "truck", "oto", "o_to"):
                mapped[int(k)] = v_low if v_low in ("car", "bus", "truck") else "car"
            elif v_low in ("motorcycle", "motorbike", "bike", "xe_may", "xemay"):
                mapped[int(k)] = "motorcycle"
        if mapped:
            self.target_classes = mapped

    def _inspect_onnx_metadata(self, onnx_path: str):
        try:
            import onnxruntime as ort

            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = 2
            sess = ort.InferenceSession(onnx_path, sess_options=sess_opts, providers=["CPUExecutionProvider"])
            in_shape = sess.get_inputs()[0].shape
            if len(in_shape) == 4 and isinstance(in_shape[2], int) and in_shape[2] > 0:
                self.onnx_imgsz = int(in_shape[2])
            meta = sess.get_modelmeta().custom_metadata_map or {}
            if "names" in meta:
                parsed = ast.literal_eval(meta["names"])
                self._map_names_dict(parsed)
        except Exception:
            pass

    def reset_tracker(self):
        """Đặt lại trạng thái ByteTrack trước khi phân tích video mới."""
        if self.model is not None and getattr(self.model, "predictor", None) is not None:
            try:
                if hasattr(self.model.predictor, "trackers"):
                    self.model.predictor.trackers = None
            except Exception:
                pass

    def _parse_results(self, results, image: np.ndarray) -> List[Dict[str, Any]]:
        h, w = image.shape[:2]
        vehicles = []
        for r in results:
            if r.boxes is None:
                continue
            for idx, box in enumerate(r.boxes):
                cls_id = int(box.cls[0].item())
                if cls_id not in self.target_classes:
                    continue
                class_name = self.target_classes[cls_id]
                conf = float(box.conf[0].item())
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                if (x2 - x1) < 20 or (y2 - y1) < 20:
                    continue

                track_id = int(box.id[0].item()) if box.id is not None else (idx + 1)
                crop = image[y1:y2, x1:x2].copy()
                vehicles.append({
                    "track_id": track_id,
                    "bbox": [x1, y1, x2, y2],
                    "class_name": class_name,
                    "type_group": "motorcycle" if class_name == "motorcycle" else "car",
                    "confidence": round(conf, 4),
                    "crop": crop,
                    "brand_crop": crop,
                })
        return self._dedup_vehicles(vehicles, iou_thresh=self.iou_thresh)

    @staticmethod
    def _dedup_vehicles(
        vehicles: List[Dict[str, Any]],
        iou_thresh: float = 0.45,
        io_min_thresh: float = 0.82,
    ) -> List[Dict[str, Any]]:
        """Loại bỏ box trùng hoặc box con nằm lọt trong cùng một phương tiện."""
        if len(vehicles) <= 1:
            return vehicles

        ordered = sorted(vehicles, key=lambda v: v["confidence"], reverse=True)
        kept: List[Dict[str, Any]] = []
        for cand in ordered:
            b1 = cand["bbox"]
            a1 = max(1, (b1[2] - b1[0]) * (b1[3] - b1[1]))
            suppressed = False
            for ref in kept:
                b2 = ref["bbox"]
                ix1, iy1 = max(b1[0], b2[0]), max(b1[1], b2[1])
                ix2, iy2 = min(b1[2], b2[2]), min(b1[3], b2[3])
                inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
                if inter <= 0:
                    continue
                a2 = max(1, (b2[2] - b2[0]) * (b2[3] - b2[1]))
                iou = inter / float(a1 + a2 - inter)
                io_min = inter / float(min(a1, a2))
                if iou > iou_thresh or (cand["type_group"] == ref["type_group"] and io_min >= io_min_thresh):
                    suppressed = True
                    break
            if not suppressed:
                kept.append(cand)
        return kept

    def detect(self, image: np.ndarray, imgsz: int = 640, use_tracking: bool = False) -> List[Dict[str, Any]]:
        if image is None or image.size == 0 or self.model is None:
            return []
        run_imgsz = self.onnx_imgsz if self.is_onnx else imgsz
        cls_ids = list(self.target_classes.keys())
        if use_tracking:
            results = self.model.track(
                source=image,
                conf=self.conf_thresh,
                iou=self.iou_thresh,
                agnostic_nms=True,
                imgsz=run_imgsz,
                persist=True,
                tracker="bytetrack.yaml",
                classes=cls_ids,
                device=self.device,
                verbose=False,
            )
        else:
            results = self.model.predict(
                source=image,
                conf=self.conf_thresh,
                iou=self.iou_thresh,
                agnostic_nms=True,
                imgsz=run_imgsz,
                classes=cls_ids,
                device=self.device,
                verbose=False,
            )
        return self._parse_results(results, image)
