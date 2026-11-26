import json
import math
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import cv2
import numpy as np


SCAN_MODES = {
    "eco": {"label": "Tiết kiệm", "idle_fps": 1.5, "active_fps": 4.5, "imgsz": 640},
    "balanced": {"label": "Cân bằng", "idle_fps": 2.0, "active_fps": 7.0, "imgsz": 640},
    "accurate": {"label": "Chính xác", "idle_fps": 3.0, "active_fps": 12.0, "imgsz": 640},
}


def _imwrite_safe(path: Path, bgr: np.ndarray, quality: int = 90):
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if ok:
        path.write_bytes(buf.tobytes())


def _is_clipped(bbox: List[int], img_w: int, img_h: int, margin: int = 4) -> int:
    """Đếm số cạnh box bị chạm sát mép ảnh (xe bị cắt cụt)."""
    x1, y1, x2, y2 = bbox
    return int(x1 <= margin) + int(y1 <= margin) + int(x2 >= img_w - margin) + int(y2 >= img_h - margin)


def _crop_quality(crop_bgr: np.ndarray, bbox: List[int], img_w: int, img_h: int) -> float:
    if crop_bgr is None or crop_bgr.size == 0:
        return 0.0
    bw, bh = max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])
    area_score = min(bw * bh, 180_000) / 1000.0
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    sharp = min(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 350.0) * 0.25
    clip_pen = _is_clipped(bbox, img_w, img_h) * 45.0
    return area_score + sharp - clip_pen


def _padded_vehicle_crop(frame_bgr: np.ndarray, bbox: List[int], margin: float = 0.10) -> np.ndarray:
    h, w = frame_bgr.shape[:2]
    bw, bh = max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])
    px, py = int(round(bw * margin)), int(round(bh * margin))
    x1, y1 = max(0, bbox[0] - px), max(0, bbox[1] - py)
    x2, y2 = min(w, bbox[2] + px), min(h, bbox[3] + py)
    return frame_bgr[y1:y2, x1:x2].copy()


def _bbox_iou(a: List[float], b: List[float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    aa = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    ab = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / (aa + ab - inter)


def _track_dominant_brand(tr: Dict[str, Any], v_type: str):
    votes = tr["brand_votes_by_type"].get(v_type, [])
    if not votes:
        return "Other", 0.0
    w_map = defaultdict(float)
    for b_name, b_conf, _ in votes:
        w_map[b_name] += b_conf if b_name != "Other" else b_conf * 0.4
    top_b = max(w_map.items(), key=lambda x: x[1])[0]
    confs = [c for bn, c, _ in votes if bn == top_b]
    return top_b, float(np.mean(confs)) if confs else 0.0


def _track_best_valid_plate(tr: Dict[str, Any]) -> Optional[str]:
    val = [r for r in tr.get("ocr_reads", []) if r.get("valid")]
    if not val:
        return None
    w_map = defaultdict(float)
    for r in val:
        w_map[r["plate"]] += float(r["conf"])
    return max(w_map.items(), key=lambda x: x[1])[0]


def _merge_broken_tracks(
    tracks: Dict[int, Dict[str, Any]],
    vid_w: int,
    vid_h: int,
    duration_ms: float,
) -> List[Dict[str, Any]]:
    """
    Gộp các track bị đứt đoạn (do xe bị khuất/nhòe rồi xuất hiện lại sau <= 3.8s)
    và loại bỏ track bóng ma ngắn chồng lấn lên cùng một phương tiện.
    """
    diag = math.hypot(max(1, vid_w), max(1, vid_h))
    valid_tracks = [
        tr for tr in tracks.values()
        if not (tr["n_hits"] < 2 and duration_ms > 1500.0) and tr.get("timeline")
    ]
    valid_tracks.sort(key=lambda x: (x["first_seen_ms"], -x["n_hits"]))

    merged: List[Dict[str, Any]] = []
    for cur in valid_tracks:
        cur_type = cur["type_votes"].most_common(1)[0][0]
        cur_plate = _track_best_valid_plate(cur)
        cur_brand, cur_bconf = _track_dominant_brand(cur, cur_type)
        cur_b0 = cur["timeline"][0]["bbox"]
        cur_cx = (cur_b0[0] + cur_b0[2]) * 0.5
        cur_cy = (cur_b0[1] + cur_b0[3]) * 0.5

        target = None
        for prev in reversed(merged):
            prev_type = prev["type_votes"].most_common(1)[0][0]
            if prev_type != cur_type:
                continue

            gap_ms = cur["first_seen_ms"] - prev["last_seen_ms"]
            prev_plate = _track_best_valid_plate(prev)
            same_plate = bool(cur_plate and prev_plate and cur_plate == prev_plate)

            # Không gộp 2 xe có biển số đọc rõ ràng khác nhau
            if cur_plate and prev_plate and cur_plate != prev_plate:
                continue

            prev_brand, prev_bconf = _track_dominant_brand(prev, prev_type)
            if (
                not same_plate
                and cur_brand not in ("Other", "Unknown")
                and prev_brand not in ("Other", "Unknown")
                and cur_brand != prev_brand
                and min(cur_bconf, prev_bconf) >= 0.72
            ):
                continue

            prev_last_b = prev["timeline"][-1]["bbox"]
            px = (prev_last_b[0] + prev_last_b[2]) * 0.5
            py = (prev_last_b[1] + prev_last_b[3]) * 0.5
            dist_norm = math.hypot(cur_cx - px, cur_cy - py) / max(1.0, diag)

            # Trường hợp 1: Track bị đứt rồi nối lại trong vòng <= 3.8 giây cùng hướng chuyển động
            is_reconnect = (-450.0 <= gap_ms <= 3800.0) and (
                same_plate or dist_norm <= 0.48 or _bbox_iou(prev_last_b, cur_b0) >= 0.05
            )

            # Trường hợp 2: Track bóng ma ngắn chồng lấn lên track dài đang chạy
            is_overlap_ghost = False
            if gap_ms < -450.0 and cur["n_hits"] <= 5 and cur["n_hits"] < prev["n_hits"] * 0.45:
                ov_iou = _bbox_iou(prev_last_b, cur_b0)
                if not ov_iou:
                    # Tìm box của prev ở gần thời điểm cur xuất hiện
                    near_item = min(prev["timeline"], key=lambda it: abs(it["t_ms"] - cur["first_seen_ms"]))
                    if abs(near_item["t_ms"] - cur["first_seen_ms"]) <= 450.0:
                        ov_iou = _bbox_iou(near_item["bbox"], cur_b0)
                if ov_iou >= 0.35:
                    is_overlap_ghost = True

            if is_reconnect or is_overlap_ghost:
                target = prev
                break

        if target is None:
            merged.append(cur)
        else:
            target["type_votes"].update(cur["type_votes"])
            target["det_confs"].extend(cur["det_confs"])
            target["n_hits"] += cur["n_hits"]
            target["first_seen_ms"] = min(target["first_seen_ms"], cur["first_seen_ms"])
            target["last_seen_ms"] = max(target["last_seen_ms"], cur["last_seen_ms"])

            tl_all = sorted(target["timeline"] + cur["timeline"], key=lambda it: it["t_ms"])
            dedup_tl = []
            for item in tl_all:
                if dedup_tl and abs(item["t_ms"] - dedup_tl[-1]["t_ms"]) < 10.0:
                    if item["conf"] > dedup_tl[-1]["conf"]:
                        dedup_tl[-1] = item
                else:
                    dedup_tl.append(item)
            target["timeline"] = dedup_tl

            segs = []
            for item in dedup_tl:
                t_val = item["t_ms"]
                if not segs or (t_val - segs[-1]["end_ms"]) > 1500.0:
                    segs.append({"start_ms": t_val, "end_ms": t_val})
                else:
                    segs[-1]["end_ms"] = t_val
            target["segments"] = segs

            if cur["best_quality"] > target["best_quality"]:
                target["best_quality"] = cur["best_quality"]
                target["best_frame_ms"] = cur["best_frame_ms"]
                target["best_bbox"] = cur["best_bbox"]
                target["best_veh_crop"] = cur["best_veh_crop"]

            for vt in ("car", "motorcycle"):
                if cur["best_quality_by_type"][vt] > target["best_quality_by_type"][vt]:
                    target["best_quality_by_type"][vt] = cur["best_quality_by_type"][vt]
                    target["best_crop_by_type"][vt] = cur["best_crop_by_type"][vt]
                target["brand_votes_by_type"][vt].extend(cur["brand_votes_by_type"][vt])
                for bk, bv in cur["brand_top3_by_type"][vt].items():
                    target["brand_top3_by_type"][vt][bk] += bv
                target["best_eval_q_by_type"][vt] = max(
                    target["best_eval_q_by_type"][vt], cur["best_eval_q_by_type"][vt]
                )

            if cur.get("best_plate_search_q", -1e9) > target.get("best_plate_search_q", -1e9):
                target["best_plate_search_q"] = cur.get("best_plate_search_q", -1e9)
                target["best_plate_search_crop"] = cur.get("best_plate_search_crop")

            target["ocr_reads"].extend(cur["ocr_reads"])
            if cur["best_plate_conf"] > target["best_plate_conf"]:
                target["best_plate_conf"] = cur["best_plate_conf"]
                target["best_plate_crop"] = cur["best_plate_crop"]
                target["best_plate_color"] = cur["best_plate_color"]
                target["best_plate_type"] = cur["best_plate_type"]

    return merged


def _format_ts(ms: float) -> str:
    sec_tot = max(0.0, ms / 1000.0)
    m = int(sec_tot // 60)
    s = sec_tot - m * 60
    return f"{m:02d}:{s:05.2f}"


def _interp_track_box(timeline: List[Dict[str, Any]], t_ms: float) -> Optional[List[float]]:
    if not timeline:
        return None
    if t_ms < timeline[0]["t_ms"] - 220.0 or t_ms > timeline[-1]["t_ms"] + 220.0:
        return None
    if t_ms <= timeline[0]["t_ms"]:
        return timeline[0]["bbox"]
    if t_ms >= timeline[-1]["t_ms"]:
        return timeline[-1]["bbox"]
    for i in range(len(timeline) - 1):
        a = timeline[i]
        b = timeline[i + 1]
        if a["t_ms"] <= t_ms <= b["t_ms"]:
            if b["t_ms"] - a["t_ms"] > 550.0:
                if abs(t_ms - a["t_ms"]) < 220.0:
                    return a["bbox"]
                if abs(b["t_ms"] - t_ms) < 220.0:
                    return b["bbox"]
                return None
            alpha = (t_ms - a["t_ms"]) / (b["t_ms"] - a["t_ms"]) if b["t_ms"] > a["t_ms"] else 0.0
            return [
                a["bbox"][j] + (b["bbox"][j] - a["bbox"][j]) * alpha
                for j in range(4)
            ]
    return None


def _draw_live_preview(
    frame_bgr: np.ndarray,
    raw_vehs: List[Dict[str, Any]],
    raw_to_uid: Dict[int, int],
    tracks: Dict[int, Dict[str, Any]],
    out_path: Path,
):
    h, w = frame_bgr.shape[:2]
    scale = min(1.0, 640.0 / max(1, max(h, w)))
    vis = cv2.resize(frame_bgr, (max(1, int(w * scale)), max(1, int(h * scale)))) if scale < 1.0 else frame_bgr.copy()
    for veh in raw_vehs:
        uid = raw_to_uid.get(int(veh["track_id"]), int(veh["track_id"]))
        tr = tracks.get(uid)
        v_type = veh["type_group"]
        bx = [int(round(v * scale)) for v in veh["bbox"]]
        color = (248, 189, 56) if v_type == "car" else (153, 211, 52)
        cv2.rectangle(vis, (bx[0], bx[1]), (bx[2], bx[3]), color, 2)

        tag_parts = [f"#{uid:02d}", "Oto" if v_type == "car" else "XeMay"]
        if tr:
            votes = tr["brand_votes_by_type"].get(v_type, [])
            if votes:
                top_b = Counter(b for b, _, _ in votes if b != "Other").most_common(1)
                if top_b:
                    tag_parts.append(top_b[0][0])
            val_p = [r["plate"] for r in tr.get("ocr_reads", []) if r.get("valid")]
            if val_p:
                tag_parts.append(Counter(val_p).most_common(1)[0][0])
        lbl = " | ".join(tag_parts)
        (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
        ty = max(th + 6, bx[1])
        lx = max(0, min(vis.shape[1] - tw - 8, bx[0]))
        cv2.rectangle(vis, (lx, ty - th - 6), (lx + tw + 8, ty), color, -1)
        cv2.putText(vis, lbl, (lx + 4, ty - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (12, 18, 28), 1, cv2.LINE_AA)

    ok, buf = cv2.imencode(".jpg", vis, [cv2.IMWRITE_JPEG_QUALITY, 78])
    if ok:
        tmp = out_path.with_suffix(".tmp.jpg")
        tmp.write_bytes(buf.tobytes())
        tmp.replace(out_path)


def render_annotated_video(video_path: Path, result_data: Dict[str, Any], out_mp4: Path) -> Path:
    """Xuất file MP4 đã gắn sẵn khung nhận diện, hãng xe và biển số mượt theo timeline."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Không thể mở video gốc: {video_path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    if fps <= 1.0 or fps > 120.0:
        fps = 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_mp4 = out_mp4.with_suffix(".tmp.mp4")
    writer = cv2.VideoWriter(str(tmp_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    tracks = result_data.get("tracks", [])
    font_scale = max(0.42, min(0.68, min(w, h) / 760.0))

    f_idx = 0
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret or frame is None:
            break
        cur_ms = float(cap.get(cv2.CAP_PROP_POS_MSEC))
        if cur_ms <= 0.0 and f_idx > 0:
            cur_ms = (f_idx / fps) * 1000.0

        for tr in tracks:
            box = _interp_track_box(tr.get("timeline", []), cur_ms)
            if not box:
                continue
            x1, y1, x2, y2 = [int(round(v)) for v in box]
            is_car = tr.get("type") == "car"
            color = (248, 189, 56) if is_car else (153, 211, 52)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

            parts = [f"#{int(tr['id']):02d}", "Oto" if is_car else "XeMay"]
            br = tr.get("brand", "Other")
            if br and br not in ("Other", "Unknown"):
                parts.append(f"{br} {int(round(float(tr.get('brand_conf', 0)) * 100))}%")
            if tr.get("plate_valid") and tr.get("plate"):
                parts.append(str(tr["plate"]))
            lbl = " | ".join(parts)

            (tw, th), _ = cv2.getTextSize(lbl, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
            ty = max(th + 8, y1)
            lx = max(0, min(w - tw - 10, x1))
            cv2.rectangle(frame, (lx, ty - th - 8), (min(w, lx + tw + 10), ty), color, -1)
            cv2.putText(frame, lbl, (lx + 5, ty - 5), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (10, 15, 22), 1, cv2.LINE_AA)

        writer.write(frame)
        f_idx += 1

    cap.release()
    writer.release()
    tmp_mp4.replace(out_mp4)
    return out_mp4


class VideoAnalyzer:
    """Phân tích video nhẹ CPU: lấy mẫu thích ứng + ByteTrack + giới hạn số lần gọi Hãng xe & OCR."""

    def __init__(self, pipeline):
        self.pipeline = pipeline

    def analyze_video(
        self,
        video_path: Path,
        output_dir: Path,
        mode: str = "balanced",
        progress_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        cfg = SCAN_MODES.get(mode, SCAN_MODES["balanced"])
        output_dir = Path(output_dir)
        crops_dir = output_dir / "crops"
        crops_dir.mkdir(parents=True, exist_ok=True)

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"Không thể mở file video: {video_path}")

        src_fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        if src_fps <= 1.0 or src_fps > 120.0:
            src_fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        vid_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        vid_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration_ms = (total_frames / src_fps * 1000.0) if total_frames > 0 else 0.0

        self.pipeline.vehicle_detector.reset_tracker()
        t_wall_start = time.perf_counter()

        tracks: Dict[int, Dict[str, Any]] = {}
        raw_to_uid: Dict[int, int] = {}
        next_uid = 1
        sampled_count = 0
        frame_idx = 0
        next_sample_ms = 0.0
        last_active_ms = -1e9
        last_preview_wall = 0.0
        preview_seq = 0
        preview_path = output_dir / "preview.jpg"

        while cap.isOpened():
            if cancel_event is not None and cancel_event.is_set():
                cap.release()
                raise RuntimeError("Đã hủy phân tích video theo yêu cầu.")

            grabbed = cap.grab()
            if not grabbed:
                break

            cur_ms = float(cap.get(cv2.CAP_PROP_POS_MSEC))
            if cur_ms <= 0.0 and frame_idx > 0:
                cur_ms = (frame_idx / src_fps) * 1000.0

            if cur_ms + 1e-3 < next_sample_ms:
                frame_idx += 1
                continue

            ok_ret, frame = cap.retrieve()
            if not ok_ret or frame is None:
                frame_idx += 1
                continue

            if vid_w == 0 or vid_h == 0:
                vid_h, vid_w = frame.shape[:2]

            sampled_count += 1
            raw_vehs = self.pipeline.vehicle_detector.detect(frame, imgsz=cfg["imgsz"], use_tracking=True)
            if raw_vehs:
                last_active_ms = cur_ms

            for veh in raw_vehs:
                raw_tid = int(veh["track_id"])
                bbox = veh["bbox"]
                v_type = veh["type_group"]
                crop = veh["crop"]
                q_score = _crop_quality(crop, bbox, vid_w, vid_h)

                prev_uid = raw_to_uid.get(raw_tid)
                if prev_uid is not None and (cur_ms - tracks[prev_uid]["last_seen_ms"]) > 2500.0:
                    prev_uid = None

                if prev_uid is None:
                    uid = next_uid
                    next_uid += 1
                    raw_to_uid[raw_tid] = uid
                    tracks[uid] = {
                        "id": uid,
                        "type": v_type,
                        "type_votes": Counter(),
                        "det_confs": [],
                        "first_seen_ms": round(cur_ms, 1),
                        "last_seen_ms": round(cur_ms, 1),
                        "segments": [{"start_ms": round(cur_ms, 1), "end_ms": round(cur_ms, 1)}],
                        "n_hits": 0,
                        "best_quality": -1e9,
                        "best_frame_ms": round(cur_ms, 1),
                        "best_bbox": bbox,
                        "best_veh_crop": None,
                        "best_quality_by_type": {"car": -1e9, "motorcycle": -1e9},
                        "best_crop_by_type": {"car": None, "motorcycle": None},
                        "best_eval_q_by_type": {"car": -1e9, "motorcycle": -1e9},
                        "brand_runs_by_type": {"car": 0, "motorcycle": 0},
                        "brand_votes_by_type": {"car": [], "motorcycle": []},
                        "brand_top3_by_type": {"car": defaultdict(float), "motorcycle": defaultdict(float)},
                        "ocr_runs": 0,
                        "last_ocr_ms": -1e9,
                        "best_plate_search_q": -1e9,
                        "best_plate_search_crop": None,
                        "ocr_reads": [],
                        "best_plate_conf": -1.0,
                        "best_plate_crop": None,
                        "best_plate_color": "Chưa rõ",
                        "best_plate_type": None,
                        "timeline": [],
                    }
                else:
                    uid = prev_uid

                tr = tracks[uid]
                tr["type_votes"][v_type] += 1
                tr["det_confs"].append(veh["confidence"])
                if (cur_ms - tr["last_seen_ms"]) > 1500.0:
                    tr["segments"].append({"start_ms": round(cur_ms, 1), "end_ms": round(cur_ms, 1)})
                else:
                    tr["segments"][-1]["end_ms"] = round(cur_ms, 1)

                tr["last_seen_ms"] = round(cur_ms, 1)
                tr["n_hits"] += 1
                tr["timeline"].append({
                    "t_ms": round(cur_ms, 1),
                    "bbox": bbox,
                    "conf": veh["confidence"],
                })

                if q_score > tr["best_quality"]:
                    tr["best_quality"] = q_score
                    tr["best_frame_ms"] = round(cur_ms, 1)
                    tr["best_bbox"] = bbox
                    tr["best_veh_crop"] = crop.copy()

                if q_score > tr["best_plate_search_q"]:
                    tr["best_plate_search_q"] = q_score
                    tr["best_plate_search_crop"] = _padded_vehicle_crop(frame, bbox, 0.10)

                if q_score > tr["best_quality_by_type"][v_type]:
                    tr["best_quality_by_type"][v_type] = q_score
                    tr["best_crop_by_type"][v_type] = crop.copy()

                # 1) Phân loại hãng tối đa 3 lần/loại xe khi box đủ to & ít cắt mép
                bw, bh = bbox[2] - bbox[0], bbox[3] - bbox[1]
                clipped_edges = _is_clipped(bbox, vid_w, vid_h)
                if tr["brand_runs_by_type"][v_type] < 3 and min(bw, bh) >= 72 and clipped_edges <= 1:
                    b_res = self.pipeline.brand_classifier.classify(crop, vehicle_type=v_type)
                    tr["brand_runs_by_type"][v_type] += 1
                    tr["best_eval_q_by_type"][v_type] = max(tr["best_eval_q_by_type"][v_type], q_score)
                    tr["brand_votes_by_type"][v_type].append(
                        (b_res["brand"], float(b_res["confidence"]), float(b_res.get("cosine", 0.0)))
                    )
                    for item_t3 in b_res.get("top3", []):
                        tr["brand_top3_by_type"][v_type][item_t3["brand"]] += float(item_t3["confidence"])

                # 2) Đọc biển phân bổ theo thời gian & chất lượng khung (chỉ tính lượt OCR khi YOLO thấy biển)
                high_hits = Counter(r["plate"] for r in tr["ocr_reads"] if r["valid"] and r["conf"] >= 0.72)
                already_locked = bool(high_hits and high_hits.most_common(1)[0][1] >= 2)
                time_ok = (cur_ms - tr["last_ocr_ms"]) >= 420.0
                better_q = q_score > tr["best_quality"] - 10.0 and (cur_ms - tr["last_ocr_ms"]) >= 200.0
                if not already_locked and tr["ocr_runs"] < 14 and (time_ok or better_q) and bw >= 56 and bh >= 45:
                    tr["last_ocr_ms"] = cur_ms
                    plate_search = _padded_vehicle_crop(frame, bbox, 0.10)
                    plates = self.pipeline.plate_detector.detect_in_vehicle(plate_search, vehicle_type=v_type)
                    if plates:
                        tr["ocr_runs"] += 1
                        p0 = plates[0]
                        ocr_res = self.pipeline.ocr_engine.recognize(
                            p0["crop"],
                            vehicle_type=v_type,
                            plate_type_hint=p0.get("plate_type"),
                            corners=p0.get("corners"),
                        )
                        ocr_conf = float(ocr_res["confidence_score"])
                        is_pl_valid = bool(ocr_res["is_valid"]) and ocr_conf >= 0.42
                        tr["ocr_reads"].append({
                            "plate": ocr_res["plate_number"],
                            "province": ocr_res["province"],
                            "conf": ocr_conf,
                            "valid": is_pl_valid,
                            "color": ocr_res.get("plate_color", "Chưa rõ"),
                        })
                        if p0["crop"] is not None and p0["crop"].size > 0:
                            cur_score = (1.0 + ocr_conf) if is_pl_valid else (0.2 * float(p0["confidence"]))
                            if cur_score > tr["best_plate_conf"]:
                                tr["best_plate_conf"] = cur_score
                                tr["best_plate_crop"] = p0["crop"].copy()
                                tr["best_plate_color"] = ocr_res.get("plate_color", "Chưa rõ")
                                tr["best_plate_type"] = p0.get("plate_type")

            # Cập nhật tốc độ lấy mẫu thích ứng
            is_active = (cur_ms - last_active_ms) < 2000.0
            step_fps = cfg["active_fps"] if is_active else cfg["idle_fps"]
            next_sample_ms = cur_ms + (1000.0 / step_fps)
            duration_ms = max(duration_ms, cur_ms)

            if progress_cb is not None:
                now_wall = time.perf_counter()
                if (now_wall - last_preview_wall) >= 0.35 or sampled_count <= 2:
                    _draw_live_preview(frame, raw_vehs, raw_to_uid, tracks, preview_path)
                    last_preview_wall = now_wall
                    preview_seq += 1

                pct = min(98.0, (frame_idx / max(1, total_frames)) * 100.0) if total_frames > 0 else 50.0
                progress_cb({
                    "progress_pct": round(pct, 1),
                    "processed_frames": sampled_count,
                    "total_frames": total_frames,
                    "current_ms": round(cur_ms, 1),
                    "tracks_found": len(tracks),
                    "preview_seq": preview_seq,
                })

            frame_idx += 1

        cap.release()
        elapsed_sec = time.perf_counter() - t_wall_start

        # Gộp các track bị đứt đoạn hoặc trùng bóng ma, sau đó tổng hợp phiếu & xuất crop
        merged_tracks = _merge_broken_tracks(tracks, vid_w, vid_h, duration_ms)
        track_summaries = []
        for tid, tr in enumerate(merged_tracks, start=1):

            v_type = tr["type_votes"].most_common(1)[0][0]
            det_conf = round(float(np.mean(tr["det_confs"])), 4)

            chosen_crop = tr["best_crop_by_type"].get(v_type)
            if chosen_crop is None:
                chosen_crop = tr["best_veh_crop"]

            b_votes = tr["brand_votes_by_type"][v_type]
            b_top3_acc = tr["brand_top3_by_type"][v_type]
            best_t_q = tr["best_quality_by_type"].get(v_type, -1e9)
            eval_t_q = tr["best_eval_q_by_type"].get(v_type, -1e9)

            # Chạy bù hoặc bổ sung 1 phiếu trên ảnh rõ nhất nếu trước đó bị clipped/mờ hơn
            if chosen_crop is not None and (not b_votes or best_t_q > eval_t_q + 15.0):
                b_res = self.pipeline.brand_classifier.classify(chosen_crop, vehicle_type=v_type)
                b_votes.append((b_res["brand"], float(b_res["confidence"]), float(b_res.get("cosine", 0.0))))
                for item_t3 in b_res.get("top3", []):
                    b_top3_acc[item_t3["brand"]] += float(item_t3["confidence"])

            if b_votes:
                vote_weights = defaultdict(float)
                for b_name, b_conf, _ in b_votes:
                    w_v = b_conf if b_name != "Other" else b_conf * 0.4
                    vote_weights[b_name] += w_v
                final_brand = max(vote_weights.items(), key=lambda x: x[1])[0]
                matched_confs = [c for bn, c, _ in b_votes if bn == final_brand]
                brand_conf = round(float(np.mean(matched_confs)), 4)
                tot_t3 = sum(b_top3_acc.values()) or 1.0
                brand_top3 = [
                    {"brand": k, "confidence": round(v / tot_t3, 4)}
                    for k, v in sorted(b_top3_acc.items(), key=lambda x: x[1], reverse=True)[:3]
                ]
            else:
                final_brand, brand_conf, brand_top3 = "Other", 0.0, []

            valid_plates = [r for r in tr["ocr_reads"] if r["valid"]]
            if not valid_plates and tr.get("best_plate_search_crop") is not None:
                pls_fb = self.pipeline.plate_detector.detect_in_vehicle(tr["best_plate_search_crop"], vehicle_type=v_type)
                if pls_fb:
                    p_fb = pls_fb[0]
                    ocr_fb = self.pipeline.ocr_engine.recognize(
                        p_fb["crop"],
                        vehicle_type=v_type,
                        plate_type_hint=p_fb.get("plate_type"),
                        corners=p_fb.get("corners"),
                    )
                    fb_conf = float(ocr_fb["confidence_score"])
                    if bool(ocr_fb["is_valid"]) and fb_conf >= 0.42:
                        valid_plates.append({
                            "plate": ocr_fb["plate_number"],
                            "province": ocr_fb["province"],
                            "conf": fb_conf,
                            "valid": True,
                            "color": ocr_fb.get("plate_color", "Chưa rõ"),
                        })
                        if p_fb["crop"] is not None and p_fb["crop"].size > 0:
                            tr["best_plate_crop"] = p_fb["crop"].copy()
                            tr["best_plate_color"] = ocr_fb.get("plate_color", "Chưa rõ")
                            tr["best_plate_type"] = p_fb.get("plate_type")

            if valid_plates:
                p_weights = defaultdict(float)
                p_meta = {}
                for r in valid_plates:
                    p_weights[r["plate"]] += r["conf"]
                    p_meta[r["plate"]] = r
                final_plate = max(p_weights.items(), key=lambda x: x[1])[0]
                plate_confs = [r["conf"] for r in valid_plates if r["plate"] == final_plate]
                plate_conf = round(float(np.mean(plate_confs)), 4)
                province = p_meta[final_plate]["province"]
                plate_color = p_meta[final_plate]["color"]
                plate_valid = True
            else:
                final_plate, plate_conf, province, plate_color, plate_valid = (
                    "Không đọc được", 0.0, "Chưa rõ", tr["best_plate_color"], False
                )

            veh_crop_rel = None
            if chosen_crop is not None:
                veh_fn = f"veh_{tid:03d}.jpg"
                _imwrite_safe(crops_dir / veh_fn, chosen_crop)
                veh_crop_rel = f"crops/{veh_fn}"

            plate_crop_rel = None
            if tr["best_plate_crop"] is not None:
                pl_fn = f"plate_{tid:03d}.jpg"
                _imwrite_safe(crops_dir / pl_fn, tr["best_plate_crop"])
                plate_crop_rel = f"crops/{pl_fn}"

            dur_s = round((tr["last_seen_ms"] - tr["first_seen_ms"]) / 1000.0, 2)
            track_summaries.append({
                "id": tid,
                "type": v_type,
                "det_conf": det_conf,
                "brand": final_brand,
                "brand_conf": brand_conf,
                "brand_top3": brand_top3,
                "plate": final_plate,
                "plate_conf": plate_conf,
                "plate_valid": plate_valid,
                "plate_color": plate_color,
                "plate_type": tr["best_plate_type"],
                "province": province,
                "first_seen_ms": tr["first_seen_ms"],
                "last_seen_ms": tr["last_seen_ms"],
                "first_seen_str": _format_ts(tr["first_seen_ms"]),
                "last_seen_str": _format_ts(tr["last_seen_ms"]),
                "duration_sec": dur_s,
                "n_hits": tr["n_hits"],
                "best_frame_ms": tr["best_frame_ms"],
                "best_bbox": tr["best_bbox"],
                "veh_crop": veh_crop_rel,
                "plate_crop": plate_crop_rel,
                "segments": tr["segments"],
                "timeline": tr["timeline"],
            })

        result_bundle = {
            "video": {
                "filename": video_path.name,
                "width": vid_w,
                "height": vid_h,
                "fps": round(src_fps, 2),
                "total_frames": total_frames,
                "duration_ms": round(duration_ms, 1),
                "duration_str": _format_ts(duration_ms),
                "mode": mode,
                "mode_label": cfg["label"],
                "sampled_frames": sampled_count,
                "processing_sec": round(elapsed_sec, 2),
            },
            "total_vehicles": len(track_summaries),
            "tracks": track_summaries,
        }
        (output_dir / "result.json").write_text(
            json.dumps(result_bundle, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return result_bundle
