import os
from typing import List, Dict, Any, Optional, Tuple

import cv2
import numpy as np
import onnxruntime as ort


def _letterbox_det(bgr: np.ndarray, imgsz: int = 640) -> Tuple[np.ndarray, float, Tuple[int, int]]:
    h, w = bgr.shape[:2]
    scale = min(imgsz / max(1, h), imgsz / max(1, w))
    nh, nw = max(1, int(round(h * scale))), max(1, int(round(w * scale)))
    resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((imgsz, imgsz, 3), 114, dtype=np.uint8)
    dw = (imgsz - nw) // 2
    dh = (imgsz - nh) // 2
    canvas[dh:dh + nh, dw:dw + nw] = resized
    rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    tensor = np.transpose(rgb, (2, 0, 1))[None, ...]
    return tensor, scale, (dw, dh)


class LicensePlateDetector:
    """Phát hiện biển số (plate_1_line / plate_2_line) kèm 4 tọa độ góc bằng YOLOv8n-pose ONNX."""

    PLATE_CLASSES = {0: "plate_1_line", 1: "plate_2_line"}

    def __init__(self, model_path: Optional[str] = "weights/plate_det.onnx", conf_thresh: float = 0.28, imgsz: int = 640, device: str = "cpu"):
        self.conf_thresh = conf_thresh
        self.imgsz = imgsz
        self.sess = None
        if model_path and os.path.exists(model_path):
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 4
            self.sess = ort.InferenceSession(model_path, sess_options=opts, providers=["CPUExecutionProvider"])

    def detect_in_vehicle(self, vehicle_crop: np.ndarray, vehicle_type: str = "car") -> List[Dict[str, Any]]:
        if vehicle_crop is None or vehicle_crop.size == 0 or self.sess is None:
            return []

        h, w = vehicle_crop.shape[:2]
        inp, scale, (dw, dh) = _letterbox_det(vehicle_crop, self.imgsz)
        in_name = self.sess.get_inputs()[0].name
        raw = self.sess.run(None, {in_name: inp})[0]  # (1, C, N)
        pred = raw[0].T  # (N, C): C = 4 + 2 + 12 (pose) hoặc 4 + 2 (det)
        num_c = pred.shape[1]
        has_kpts = num_c >= 18

        cls_scores = pred[:, 4:6]
        cls_ids = cls_scores.argmax(axis=1)
        confs = cls_scores[np.arange(len(pred)), cls_ids]

        keep = confs >= self.conf_thresh
        if not np.any(keep):
            return []

        pred_k = pred[keep]
        confs_k = confs[keep]
        cls_k = cls_ids[keep]

        boxes_xywh_nms = []
        boxes_xyxy = []
        kpts_list = []

        for row in pred_k:
            cx, cy, bw, bh = row[0], row[1], row[2], row[3]
            x1 = (cx - bw / 2.0 - dw) / scale
            y1 = (cy - bh / 2.0 - dh) / scale
            x2 = (cx + bw / 2.0 - dw) / scale
            y2 = (cy + bh / 2.0 - dh) / scale
            x1_i, y1_i = max(0, int(round(x1))), max(0, int(round(y1)))
            x2_i, y2_i = min(w, int(round(x2))), min(h, int(round(y2)))
            boxes_xywh_nms.append([x1_i, y1_i, max(1, x2_i - x1_i), max(1, y2_i - y1_i)])
            boxes_xyxy.append([x1_i, y1_i, x2_i, y2_i])

            if has_kpts:
                pts = row[6:18].reshape(4, 3)[:, :2].copy()
                pts[:, 0] = np.clip((pts[:, 0] - dw) / scale - x1_i, 0, max(1, x2_i - x1_i))
                pts[:, 1] = np.clip((pts[:, 1] - dh) / scale - y1_i, 0, max(1, y2_i - y1_i))
                kpts_list.append(pts)
            else:
                kpts_list.append(None)

        idxs = cv2.dnn.NMSBoxes(boxes_xywh_nms, confs_k.tolist(), self.conf_thresh, 0.45)
        if len(idxs) == 0:
            return []

        results = []
        for idx_raw in np.array(idxs).flatten():
            x1, y1, x2, y2 = boxes_xyxy[idx_raw]
            if (x2 - x1) < 16 or (y2 - y1) < 8:
                continue
            cid = int(cls_k[idx_raw])
            ptype = self.PLATE_CLASSES.get(cid, "plate_1_line" if vehicle_type == "car" else "plate_2_line")
            crop = vehicle_crop[y1:y2, x1:x2].copy()
            results.append({
                "bbox": [x1, y1, x2, y2],
                "plate_type": ptype,
                "confidence": round(float(confs_k[idx_raw]), 4),
                "crop": crop,
                "corners": kpts_list[idx_raw],
            })

        results.sort(key=lambda item: item["confidence"], reverse=True)
        return results
