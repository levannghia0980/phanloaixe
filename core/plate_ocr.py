import json
import math
import os
import re
from typing import Dict, Any, Optional

import cv2
import numpy as np
import onnxruntime as ort


DIGIT_CONFUSION_MAP = {
    "Z": "2", "S": "5", "B": "8", "O": "0", "D": "0", "Q": "0", "U": "0",
    "I": "1", "L": "1", "T": "1", "J": "1", "A": "4", "G": "6", "E": "3",
}
ALPHA_CONFUSION_MAP = {
    "0": "D", "8": "B", "5": "S", "1": "T", "2": "Z", "6": "G", "4": "A", "3": "E", "7": "T",
}


class VietnamesePlateOCR:
    """Đọc biển số 1 dòng và 2 dòng Việt Nam bằng CRNN ONNX + CTC Beam Search ràng buộc cú pháp."""

    def __init__(
        self,
        model_path: Optional[str] = "weights/plate_ocr.onnx",
        anpr_config_path: Optional[str] = "weights/anpr_config.json",
        provinces_path: Optional[str] = "configs/vietnam_provinces.json",
    ):
        self.crnn_h = 48
        self.crnn_w = 192
        self.ocr_chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        self.conf_thresh = 0.35
        self.provinces: Dict[int, str] = {}

        if anpr_config_path and os.path.exists(anpr_config_path):
            with open(anpr_config_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            self.crnn_h = int(cfg.get("crnn_h", 48))
            self.crnn_w = int(cfg.get("crnn_w", 192))
            self.ocr_chars = cfg.get("ocr_chars", self.ocr_chars)
            self.conf_thresh = float(cfg.get("conf_thresh", 0.35))
            for k, v in cfg.get("valid_provinces", {}).items():
                self.provinces[int(k)] = v

        if not self.provinces and provinces_path and os.path.exists(provinces_path):
            with open(provinces_path, "r", encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    self.provinces[int(k)] = v

        self.idx_to_char = {i + 1: c for i, c in enumerate(self.ocr_chars)}
        self.sess = None
        if model_path and os.path.exists(model_path):
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 4
            self.sess = ort.InferenceSession(model_path, sess_options=opts, providers=["CPUExecutionProvider"])

    def classify_plate_color(self, bgr: np.ndarray) -> str:
        if bgr is None or bgr.size == 0:
            return "Trắng"
        h, w = bgr.shape[:2]
        core = bgr[int(h * 0.15):int(h * 0.85), int(w * 0.15):int(w * 0.85)]
        if core.size == 0:
            core = bgr
        hsv = cv2.cvtColor(core, cv2.COLOR_BGR2HSV)
        total = max(1, core.shape[0] * core.shape[1])
        yellow_r = np.count_nonzero((hsv[..., 0] >= 15) & (hsv[..., 0] <= 42) & (hsv[..., 1] >= 55) & (hsv[..., 2] >= 70)) / total
        blue_r = np.count_nonzero((hsv[..., 0] >= 90) & (hsv[..., 0] <= 135) & (hsv[..., 1] >= 55) & (hsv[..., 2] >= 60)) / total
        red_r = np.count_nonzero(((hsv[..., 0] <= 10) | (hsv[..., 0] >= 170)) & (hsv[..., 1] >= 65) & (hsv[..., 2] >= 60)) / total
        if yellow_r > 0.18:
            return "Vàng"
        if blue_r > 0.18:
            return "Xanh"
        if red_r > 0.18:
            return "Đỏ"
        return "Trắng"

    def _rectify_plate(self, crop_bgr: np.ndarray, corners: Optional[np.ndarray], is_two_line: bool) -> np.ndarray:
        h, w = crop_bgr.shape[:2]
        out_wh = (240, 180) if is_two_line else (384, 96)
        if corners is not None and len(corners) == 4:
            pts = np.asarray(corners, dtype=np.float32).reshape(4, 2)
            s = pts.sum(axis=1)
            d = np.diff(pts, axis=1).ravel()
            ordered = np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], dtype=np.float32)
            dst = np.array([[0, 0], [out_wh[0], 0], [out_wh[0], out_wh[1]], [0, out_wh[1]]], dtype=np.float32)
            M = cv2.getPerspectiveTransform(ordered, dst)
            return cv2.warpPerspective(crop_bgr, M, out_wh, flags=cv2.INTER_CUBIC)

        gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 50, 150)
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=30, minLineLength=max(16, int(w * 0.25)), maxLineGap=8)
        warped = crop_bgr
        if lines is not None:
            angles = []
            for ln in lines.reshape(-1, 4):
                dx, dy = ln[2] - ln[0], ln[3] - ln[1]
                if dx != 0:
                    ang = np.degrees(np.arctan2(dy, dx))
                    if abs(ang) < 25:
                        angles.append(ang)
            if angles:
                med = float(np.median(angles))
                if abs(med) > 1.2:
                    M_r = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), med, 1.0)
                    warped = cv2.warpAffine(crop_bgr, M_r, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        return cv2.resize(warped, out_wh, interpolation=cv2.INTER_CUBIC)

    def _find_split_y(self, gray: np.ndarray) -> int:
        h, w = gray.shape[:2]
        gx = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3))
        row_e = gx[:, int(w * 0.1):int(w * 0.9)].mean(axis=1)
        k = max(3, (h // 18) | 1)
        smooth = np.convolve(row_e, np.ones(k) / k, mode="same")
        lo, hi = int(h * 0.35), int(h * 0.65)
        return (lo + int(np.argmin(smooth[lo:hi]))) if hi > lo else int(h * 0.48)

    def _prepare_crnn_input(self, rect_bgr: np.ndarray, is_two_line: bool) -> np.ndarray:
        gray = cv2.cvtColor(rect_bgr, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]
        if np.mean(gray) < 110:
            gray = 255 - gray
        gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 4)).apply(gray)

        if is_two_line:
            sy = self._find_split_y(gray)
            pad_y = max(2, int(h * 0.03))
            top = gray[0:min(h, sy + pad_y), :]
            bot = gray[max(0, sy - pad_y):h, :]

            def _fit(part):
                ph, pw = part.shape[:2]
                nw = max(12, int(round(pw * (self.crnn_h / max(1, ph)))))
                return cv2.resize(part, (nw, self.crnn_h), interpolation=cv2.INTER_CUBIC)

            gap = np.full((self.crnn_h, 6), int(np.median(gray)), dtype=np.uint8)
            stitched = np.concatenate([_fit(top), gap, _fit(bot)], axis=1)
        else:
            nw = max(16, int(round(w * (self.crnn_h / max(1, h)))))
            stitched = cv2.resize(gray, (nw, self.crnn_h), interpolation=cv2.INTER_CUBIC)

        sh, sw = stitched.shape[:2]
        if sw > self.crnn_w:
            canvas = cv2.resize(stitched, (self.crnn_w, self.crnn_h), interpolation=cv2.INTER_AREA)
        else:
            canvas = np.full((self.crnn_h, self.crnn_w), int(np.percentile(stitched, 75)), dtype=np.uint8)
            canvas[:, :sw] = stitched

        arr = (canvas.astype(np.float32) / 255.0 - 0.5) / 0.5
        return arr[None, None, ...]

    def _ctc_beam_search(self, log_probs_2d: np.ndarray, beam_width: int = 8):
        T, V = log_probs_2d.shape
        beams = {(): (0.0, float("-inf"))}

        def _lse(a, b):
            if a == float("-inf"):
                return b
            if b == float("-inf"):
                return a
            m = max(a, b)
            return m + math.log(math.exp(a - m) + math.exp(b - m))

        for t in range(T):
            top_v = np.argsort(-log_probs_2d[t])[:min(V, beam_width + 2)]
            nxt = {}
            for pref, (pb, pnb) in beams.items():
                ptot = _lse(pb, pnb)
                lpb = float(log_probs_2d[t, 0])
                npb, npnb = nxt.get(pref, (float("-inf"), float("-inf")))
                nxt[pref] = (_lse(npb, ptot + lpb), npnb)
                for c_idx in top_v:
                    if c_idx == 0:
                        continue
                    lpc = float(log_probs_2d[t, c_idx])
                    last_c = pref[-1] if pref else None
                    if c_idx == last_c:
                        npb2, npnb2 = nxt.get(pref, (float("-inf"), float("-inf")))
                        nxt[pref] = (npb2, _lse(npnb2, pnb + lpc))
                        npref = pref + (int(c_idx),)
                        npb3, npnb3 = nxt.get(npref, (float("-inf"), float("-inf")))
                        nxt[npref] = (npb3, _lse(npnb3, pb + lpc))
                    else:
                        npref = pref + (int(c_idx),)
                        npb3, npnb3 = nxt.get(npref, (float("-inf"), float("-inf")))
                        nxt[npref] = (npb3, _lse(npnb3, ptot + lpc))
            beams = dict(sorted(nxt.items(), key=lambda kv: _lse(*kv[1]), reverse=True)[:beam_width])

        return [
            ("".join(self.idx_to_char.get(c, "") for c in p), float(math.exp(_lse(pb, pnb))))
            for p, (pb, pnb) in beams.items()
        ]

    def _apply_vn_syntax(self, raw_text: str, is_two_line: bool, vehicle_type: str):
        clean = re.sub(r"[^A-Z0-9]", "", raw_text.upper())
        if len(clean) < 7 or len(clean) > 10:
            return None
        ch = list(clean)
        ch[0] = DIGIT_CONFUSION_MAP.get(ch[0], ch[0])
        ch[1] = DIGIT_CONFUSION_MAP.get(ch[1], ch[1])
        if not (ch[0] in "123456789" and ch[1].isdigit()):
            return None
        prov_code = int(ch[0] + ch[1])
        if self.provinces and prov_code not in self.provinces:
            return None
        ch[2] = ALPHA_CONFUSION_MAP.get(ch[2], ch[2])
        if not ch[2].isalpha():
            return None

        if vehicle_type == "motorcycle":
            run_bike = True
        elif vehicle_type == "car" or (not is_two_line):
            run_bike = False
        else:
            run_bike = (len(ch) in (9, 10)) or (len(ch) == 8 and ch[3].isdigit())

        prov_name = self.provinces.get(prov_code, "Chưa rõ")
        if run_bike:
            if len(ch) == 10 and "".join(ch[2:4]) == "MD":
                s_end = 5
                ch[4] = DIGIT_CONFUSION_MAP.get(ch[4], ch[4])
            elif len(ch) in (8, 9):
                s_end = 4
                if not ch[3].isalpha() or ch[3] in ("O", "I", "Q"):
                    ch[3] = DIGIT_CONFUSION_MAP.get(ch[3], ch[3])
            else:
                return None
            for i in range(s_end, len(ch)):
                ch[i] = DIGIT_CONFUSION_MAP.get(ch[i], ch[i])
            tail = "".join(ch[s_end:])
            if not tail.isdigit() or len(tail) not in (4, 5):
                return None
            norm_raw = "".join(ch)
            t_fmt = f"{tail[:3]}.{tail[3:]}" if len(tail) == 5 else tail
            return {"raw": norm_raw, "display": f"{norm_raw[:2]}-{norm_raw[2:s_end]} {t_fmt}", "province": prov_name}

        d_start = 4 if (len(ch) == 9 and ch[3].isalpha() and not ch[3].isdigit()) else 3
        for i in range(d_start, len(ch)):
            ch[i] = DIGIT_CONFUSION_MAP.get(ch[i], ch[i])
        tail = "".join(ch[d_start:])
        if not tail.isdigit() or len(tail) not in (4, 5):
            return None
        norm_raw = "".join(ch)
        t_fmt = f"{tail[:3]}.{tail[3:]}" if len(tail) == 5 else tail
        return {"raw": norm_raw, "display": f"{norm_raw[:d_start]}-{t_fmt}", "province": prov_name}

    def recognize(
        self,
        plate_crop: np.ndarray,
        vehicle_type: str = "car",
        plate_type_hint: Optional[str] = None,
        corners: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        if plate_crop is None or plate_crop.size == 0 or self.sess is None:
            return {"plate_number": "Không đọc được", "is_valid": False, "province": "Chưa rõ", "confidence_score": 0.0, "plate_color": "Chưa rõ"}

        h, w = plate_crop.shape[:2]
        if plate_type_hint == "plate_1_line":
            is_two_line = False
        elif plate_type_hint == "plate_2_line":
            is_two_line = True
        else:
            is_two_line = (w / max(1, h)) < 2.3

        rect = self._rectify_plate(plate_crop, corners=corners, is_two_line=is_two_line)
        plate_color = self.classify_plate_color(rect)
        crnn_in = self._prepare_crnn_input(rect, is_two_line=is_two_line)

        in_name = self.sess.get_inputs()[0].name
        log_probs = self.sess.run(None, {in_name: crnn_in})[0][0]
        beams = self._ctc_beam_search(log_probs, beam_width=8)

        cands = []
        seen = set()
        for raw_txt, prob in beams:
            parsed = self._apply_vn_syntax(raw_txt, is_two_line=is_two_line, vehicle_type=vehicle_type)
            if parsed and parsed["raw"] not in seen:
                seen.add(parsed["raw"])
                cands.append((parsed, round(prob, 4)))

        if not cands or cands[0][1] < self.conf_thresh:
            best_p = round(beams[0][1], 4) if beams else 0.0
            return {
                "plate_number": "Không đọc được",
                "raw_text": beams[0][0] if beams else "",
                "province": "Chưa rõ",
                "is_valid": False,
                "confidence_score": best_p,
                "plate_color": plate_color,
            }

        best, conf = cands[0]
        return {
            "plate_number": best["display"],
            "raw_text": best["raw"],
            "province": best["province"],
            "is_valid": True,
            "confidence_score": conf,
            "plate_color": plate_color,
        }
