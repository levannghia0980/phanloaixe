import base64
import mimetypes
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from core.pipeline import VehicleRecognitionPipeline
from core.storage import VisionTrackStorage, normalize_plate
from core.video_analyzer import SCAN_MODES, VideoAnalyzer, render_annotated_video

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"
OUTPUTS_DIR = BASE_DIR / "outputs"
SAMPLES_DIR = BASE_DIR / "data" / "samples"
STORAGE_DIR = BASE_DIR / "data" / "app_storage"

OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
ALLOWED_VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".m4v"}

app = FastAPI(title="VisionTrack Pro — Giám sát Phương tiện & Biển số", version="3.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

pipeline = VehicleRecognitionPipeline()
video_analyzer = VideoAnalyzer(pipeline)
storage = VisionTrackStorage(STORAGE_DIR)
PIPELINE_LOCK = threading.Lock()

JOBS: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()

CAMERA_COOLDOWN: Dict[str, float] = {}
CAMERA_COOLDOWN_SEC = 15.0


def _resolve_within(root: Path, filename: str) -> Path:
    clean_name = Path(filename).name
    if not clean_name or clean_name != filename:
        raise HTTPException(status_code=400, detail="Tên file không hợp lệ.")
    target = (root / clean_name).resolve()
    root_resolved = root.resolve()
    if root_resolved not in target.parents:
        raise HTTPException(status_code=400, detail="Đường dẫn không hợp lệ.")
    return target


def _bgr_to_data_url(bgr: np.ndarray, quality: int = 88) -> Optional[str]:
    if bgr is None or bgr.size == 0:
        return None
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        return None
    b64 = base64.b64encode(buf.tobytes()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _has_active_video_job() -> Optional[str]:
    with JOBS_LOCK:
        for jid, info in JOBS.items():
            if info.get("status") in ("queued", "running"):
                return jid
    return None


def _get_job(job_id: str) -> Dict[str, Any]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ phân tích video.")
        return job


def _analyze_single_image(
    image_bgr: np.ndarray,
    *,
    source_type: str = "image",
    source_name: str = "upload.jpg",
    save_history: bool = True,
    return_data_urls: bool = True,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    h, w = image_bgr.shape[:2]

    raw_vehs = pipeline.vehicle_detector.detect(image_bgr, imgsz=640, use_tracking=False)
    vehicles_out: List[Dict[str, Any]] = []
    watchlist_hits: List[Dict[str, Any]] = []

    for idx, veh in enumerate(raw_vehs, start=1):
        v_type = veh["type_group"]
        bbox = [int(v) for v in veh["bbox"]]
        det_conf = round(float(veh["confidence"]), 4)
        crop = veh["crop"]

        b_res = pipeline.brand_classifier.classify(crop, vehicle_type=v_type)
        brand = b_res["brand"]
        brand_conf = round(float(b_res["confidence"]), 4)
        brand_top3 = [
            {"brand": item["brand"], "confidence": round(float(item["confidence"]), 4)}
            for item in b_res.get("top3", [])[:3]
        ]

        bw, bh = max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])
        pad_x, pad_y = int(round(bw * 0.10)), int(round(bh * 0.10))
        px1, py1 = max(0, bbox[0] - pad_x), max(0, bbox[1] - pad_y)
        px2, py2 = min(w, bbox[2] + pad_x), min(h, bbox[3] + pad_y)
        plate_search_crop = image_bgr[py1:py2, px1:px2] if (px2 > px1 and py2 > py1) else crop

        plates = pipeline.plate_detector.detect_in_vehicle(plate_search_crop, vehicle_type=v_type)
        plate_text = "Không đọc được"
        plate_conf = 0.0
        plate_valid = False
        plate_color = "Chưa rõ"
        plate_type = None
        province = "Chưa rõ"
        plate_crop_bgr = None
        plate_crop_url = None
        plate_bbox_abs = None

        if plates:
            p0 = plates[0]
            plate_crop_bgr = p0.get("crop")
            ocr_res = pipeline.ocr_engine.recognize(
                plate_crop_bgr,
                vehicle_type=v_type,
                plate_type_hint=p0.get("plate_type"),
                corners=p0.get("corners"),
            )
            plate_type = p0.get("plate_type")
            plate_color = ocr_res.get("plate_color", "Chưa rõ")
            raw_pconf = float(ocr_res.get("confidence_score", 0.0))
            plate_valid = bool(ocr_res.get("is_valid", False)) and raw_pconf >= 0.45
            if plate_valid:
                plate_text = ocr_res["plate_number"]
                plate_conf = round(raw_pconf, 4)
                province = ocr_res.get("province", "Chưa rõ")
            if return_data_urls:
                plate_crop_url = _bgr_to_data_url(plate_crop_bgr)
            pb = p0.get("bbox")
            if pb and len(pb) == 4:
                plate_bbox_abs = [
                    px1 + int(pb[0]),
                    py1 + int(pb[1]),
                    px1 + int(pb[2]),
                    py1 + int(pb[3]),
                ]

        wl_hit = None
        record_id = None
        veh_crop_url = _bgr_to_data_url(crop) if return_data_urls else None

        if save_history:
            rec = storage.save_vehicle_record(
                source_type=source_type,
                source_name=source_name,
                vehicle_type=v_type,
                det_conf=det_conf,
                brand=brand,
                brand_conf=brand_conf,
                brand_top3=brand_top3,
                plate_display=plate_text,
                plate_valid=plate_valid,
                plate_conf=plate_conf,
                plate_color=plate_color,
                province=province,
                model_profile=pipeline.active_profile,
                track_uid=idx,
                veh_crop_bgr=crop,
                plate_crop_bgr=plate_crop_bgr,
            )
            record_id = rec["id"]
            wl_hit = rec["watchlist_hit"]
            veh_crop_url = rec["veh_crop_url"] or veh_crop_url
            plate_crop_url = rec["plate_crop_url"] or plate_crop_url
        elif plate_valid:
            wl_raw = storage.match_watchlist(plate_text)
            if wl_raw:
                wl_hit = {"label": wl_raw["label"], "severity": wl_raw["severity"]}

        if wl_hit:
            watchlist_hits.append({
                "id": idx,
                "record_id": record_id,
                "plate": plate_text,
                "label": wl_hit["label"],
                "severity": wl_hit["severity"],
                "brand": brand,
                "type": v_type,
            })

        vehicles_out.append({
            "id": idx,
            "record_id": record_id,
            "type": v_type,
            "det_conf": det_conf,
            "bbox": bbox,
            "brand": brand,
            "brand_conf": brand_conf,
            "brand_top3": brand_top3,
            "plate": plate_text,
            "plate_conf": plate_conf,
            "plate_valid": plate_valid,
            "plate_color": plate_color,
            "plate_type": plate_type,
            "province": province,
            "plate_bbox": plate_bbox_abs,
            "veh_crop_url": veh_crop_url,
            "plate_crop_url": plate_crop_url,
            "watchlist_hit": wl_hit,
            "_raw_crop": crop if not save_history else None,
            "_raw_plate_crop": plate_crop_bgr if not save_history else None,
        })

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "image": {
            "filename": source_name,
            "width": w,
            "height": h,
            "processing_ms": elapsed_ms,
            "original_url": _bgr_to_data_url(image_bgr, quality=90) if return_data_urls else None,
        },
        "total_vehicles": len(vehicles_out),
        "watchlist_hits": watchlist_hits,
        "vehicles": vehicles_out,
    }


def _video_worker(job_id: str, video_path: Path, output_dir: Path, orig_name: str, mode: str, cancel_event: threading.Event):
    def on_progress(info: Dict[str, Any]):
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if job and job["status"] == "running":
                job["progress_pct"] = info.get("progress_pct", job["progress_pct"])
                job["processed_frames"] = info.get("processed_frames", job["processed_frames"])
                job["total_frames"] = info.get("total_frames", job["total_frames"])
                job["current_ms"] = info.get("current_ms", job["current_ms"])
                job["tracks_found"] = info.get("tracks_found", job["tracks_found"])
                job["preview_seq"] = info.get("preview_seq", job.get("preview_seq", 0))

    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id]["status"] = "running"

    try:
        with PIPELINE_LOCK:
            used_profile = pipeline.active_profile
            result = video_analyzer.analyze_video(
                video_path=video_path,
                output_dir=output_dir,
                mode=mode,
                progress_cb=on_progress,
                cancel_event=cancel_event,
            )

        wl_hits = []
        for tr in result.get("tracks", []):
            veh_bytes = None
            pl_bytes = None
            if tr.get("veh_crop"):
                vp = output_dir / tr["veh_crop"]
                if vp.exists():
                    veh_bytes = vp.read_bytes()
            if tr.get("plate_crop"):
                pp = output_dir / tr["plate_crop"]
                if pp.exists():
                    pl_bytes = pp.read_bytes()

            rec = storage.save_vehicle_record(
                source_type="video",
                source_name=orig_name,
                job_id=job_id,
                track_uid=int(tr["id"]),
                vehicle_type=tr["type"],
                det_conf=tr["det_conf"],
                brand=tr["brand"],
                brand_conf=tr["brand_conf"],
                brand_top3=tr.get("brand_top3", []),
                plate_display=tr["plate"],
                plate_valid=tr["plate_valid"],
                plate_conf=tr["plate_conf"],
                plate_color=tr.get("plate_color", "Chưa rõ"),
                province=tr.get("province", "Chưa rõ"),
                model_profile=used_profile,
                veh_crop_bytes=veh_bytes,
                plate_crop_bytes=pl_bytes,
            )
            tr["record_id"] = rec["id"]
            tr["watchlist_hit"] = rec["watchlist_hit"]
            if rec["watchlist_hit"]:
                wl_hits.append({
                    "id": tr["id"],
                    "record_id": rec["id"],
                    "plate": tr["plate"],
                    "label": rec["watchlist_hit"]["label"],
                    "severity": rec["watchlist_hit"]["severity"],
                    "brand": tr["brand"],
                    "type": tr["type"],
                })
        result["watchlist_hits"] = wl_hits

        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]["status"] = "done"
                JOBS[job_id]["progress_pct"] = 100.0
                JOBS[job_id]["tracks_found"] = result.get("total_vehicles", 0)
                JOBS[job_id]["result"] = result
    except Exception as exc:
        with JOBS_LOCK:
            if job_id in JOBS:
                if cancel_event.is_set():
                    JOBS[job_id]["status"] = "cancelled"
                    JOBS[job_id]["error"] = "Đã hủy phân tích video."
                else:
                    JOBS[job_id]["status"] = "error"
                    JOBS[job_id]["error"] = str(exc)


def _range_video_response(file_path: Path, request: Request):
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy file video.")

    file_size = file_path.stat().st_size
    mime_type, _ = mimetypes.guess_type(str(file_path))
    content_type = mime_type or "video/mp4"
    range_header = request.headers.get("range")

    def iter_chunk(start_pos: int, length: int, chunk_size: int = 262144):
        with open(file_path, "rb") as fh:
            fh.seek(start_pos)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(chunk_size, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    if not range_header:
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
        }
        return StreamingResponse(
            iter_chunk(0, file_size),
            status_code=200,
            media_type=content_type,
            headers=headers,
        )

    match = re.match(r"bytes=(\d*)-(\d*)", range_header.strip())
    if not match:
        raise HTTPException(status_code=416, detail="Range header không hợp lệ.")

    start_str, end_str = match.groups()
    start = int(start_str) if start_str else 0
    end = int(end_str) if end_str else file_size - 1
    end = min(end, file_size - 1)
    if start < 0 or start >= file_size or end < start:
        raise HTTPException(status_code=416, detail="Range vượt kích thước file.")

    content_len = end - start + 1
    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_len),
    }
    return StreamingResponse(
        iter_chunk(start, content_len),
        status_code=206,
        media_type=content_type,
        headers=headers,
    )


@app.get("/", response_class=HTMLResponse)
async def serve_index():
    index_path = WEB_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy giao diện web.")
    return HTMLResponse(
        content=index_path.read_text(encoding="utf-8"),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/system/info")
async def system_info():
    samples = []
    if SAMPLES_DIR.exists():
        for p in sorted(SAMPLES_DIR.iterdir()):
            if not p.is_file():
                continue
            ext = p.suffix.lower()
            if ext in ALLOWED_IMAGE_EXTS:
                samples.append({"name": p.name, "kind": "image", "url": f"/api/samples/{p.name}"})
            elif ext in ALLOWED_VIDEO_EXTS:
                samples.append({"name": p.name, "kind": "video", "url": f"/api/samples/{p.name}"})

    modes = [
        {
            "key": k,
            "label": cfg["label"],
            "idle_fps": cfg["idle_fps"],
            "active_fps": cfg["active_fps"],
            "imgsz": cfg["imgsz"],
        }
        for k, cfg in SCAN_MODES.items()
    ]
    stats = storage.get_dashboard_stats()
    return {
        "app_name": "VisionTrack Pro",
        "version": "3.0.0",
        "runtime": "CPU / ONNX Runtime",
        "active_profile": pipeline.active_profile,
        "profiles": pipeline.get_available_profiles(),
        "scan_modes": modes,
        "samples": samples,
        "summary": stats["summary"],
    }


@app.post("/api/settings/profile")
async def update_model_profile(payload: Dict[str, Any] = Body(...)):
    target = str(payload.get("profile", "fast"))
    if _has_active_video_job():
        raise HTTPException(status_code=409, detail="Đang xử lý video, vui lòng chờ hoàn tất trước khi đổi mô hình.")
    try:
        with PIPELINE_LOCK:
            active = pipeline.set_brand_profile(target)
        return {"active_profile": active, "profiles": pipeline.get_available_profiles()}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/samples/{filename}")
async def serve_sample(filename: str, request: Request):
    target = _resolve_within(SAMPLES_DIR, filename)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy file mẫu.")
    if target.suffix.lower() in ALLOWED_VIDEO_EXTS:
        return _range_video_response(target, request)
    return FileResponse(path=str(target))


@app.post("/api/predict/image")
async def predict_image(
    file: Optional[UploadFile] = File(None),
    sample_name: Optional[str] = Form(None),
    save_history: bool = Form(True),
):
    if _has_active_video_job():
        raise HTTPException(
            status_code=409,
            detail="Hệ thống đang phân tích video. Vui lòng chờ hoàn tất hoặc bấm Hủy.",
        )

    if sample_name:
        sample_path = _resolve_within(SAMPLES_DIR, sample_name)
        if not sample_path.exists() or sample_path.suffix.lower() not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=404, detail="Ảnh mẫu không tồn tại.")
        raw_bytes = sample_path.read_bytes()
        filename = sample_path.name
    elif file is not None:
        raw_bytes = await file.read()
        filename = Path(file.filename or "upload.jpg").name
    else:
        raise HTTPException(status_code=400, detail="Thiếu file ảnh hoặc tên ảnh mẫu.")

    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Không thể giải mã file ảnh.")

    with PIPELINE_LOCK:
        res = _analyze_single_image(img_bgr, source_type="image", source_name=filename, save_history=save_history)
    for v in res["vehicles"]:
        v.pop("_raw_crop", None)
        v.pop("_raw_plate_crop", None)
    return JSONResponse(content=res)


@app.post("/api/predict/batch")
async def predict_batch(files: List[UploadFile] = File(...)):
    if _has_active_video_job():
        raise HTTPException(status_code=409, detail="Hệ thống đang phân tích video. Vui lòng chờ xong.")
    if not files:
        raise HTTPException(status_code=400, detail="Chưa chọn ảnh nào.")
    if len(files) > 30:
        raise HTTPException(status_code=400, detail="Mỗi lượt quét hàng loạt tối đa 30 ảnh để đảm bảo tốc độ CPU.")

    results_out = []
    tot_vehs = 0
    tot_plates = 0
    all_wl_hits = []
    t_all = time.perf_counter()

    for up in files:
        fname = Path(up.filename or "batch.jpg").name
        raw = await up.read()
        arr = np.frombuffer(raw, dtype=np.uint8)
        img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img_bgr is None:
            results_out.append({"filename": fname, "error": "Không đọc được file ảnh", "total_vehicles": 0, "vehicles": []})
            continue
        with PIPELINE_LOCK:
            res = _analyze_single_image(img_bgr, source_type="batch", source_name=fname, save_history=True)
        for v in res["vehicles"]:
            v.pop("_raw_crop", None)
            v.pop("_raw_plate_crop", None)
            if v.get("plate_valid"):
                tot_plates += 1
        tot_vehs += res["total_vehicles"]
        all_wl_hits.extend(res.get("watchlist_hits", []))
        results_out.append(res)

    return JSONResponse(content={
        "total_images": len(results_out),
        "total_vehicles": tot_vehs,
        "total_plates": tot_plates,
        "processing_ms": round((time.perf_counter() - t_all) * 1000.0, 1),
        "watchlist_hits": all_wl_hits,
        "items": results_out,
    })


@app.post("/api/predict/frame")
async def predict_camera_frame(
    file: UploadFile = File(...),
    auto_save: bool = Form(True),
):
    if _has_active_video_job():
        raise HTTPException(status_code=409, detail="Video job đang chạy.")
    raw = await file.read()
    arr = np.frombuffer(raw, dtype=np.uint8)
    img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Khung hình camera không hợp lệ.")

    with PIPELINE_LOCK:
        res = _analyze_single_image(
            img_bgr,
            source_type="camera",
            source_name="Camera trực tiếp",
            save_history=False,
            return_data_urls=False,
        )

    now = time.time()
    newly_logged = 0
    for v in res["vehicles"]:
        raw_c = v.pop("_raw_crop", None)
        raw_pc = v.pop("_raw_plate_crop", None)
        if auto_save and v.get("plate_valid"):
            p_raw = normalize_plate(v.get("plate"))
            last_t = CAMERA_COOLDOWN.get(p_raw, 0.0)
            if p_raw and (now - last_t) >= CAMERA_COOLDOWN_SEC:
                CAMERA_COOLDOWN[p_raw] = now
                rec = storage.save_vehicle_record(
                    source_type="camera",
                    source_name="Camera trực tiếp",
                    vehicle_type=v["type"],
                    det_conf=v["det_conf"],
                    brand=v["brand"],
                    brand_conf=v["brand_conf"],
                    brand_top3=v.get("brand_top3", []),
                    plate_display=v["plate"],
                    plate_valid=True,
                    plate_conf=v["plate_conf"],
                    plate_color=v.get("plate_color", "Chưa rõ"),
                    province=v.get("province", "Chưa rõ"),
                    model_profile=pipeline.active_profile,
                    track_uid=v["id"],
                    veh_crop_bgr=raw_c,
                    plate_crop_bgr=raw_pc,
                )
                v["record_id"] = rec["id"]
                v["veh_crop_url"] = rec["veh_crop_url"]
                v["plate_crop_url"] = rec["plate_crop_url"]
                newly_logged += 1

    res["newly_logged"] = newly_logged
    return JSONResponse(content=res)


@app.post("/api/video")
async def create_video_job(
    file: Optional[UploadFile] = File(None),
    sample_name: Optional[str] = Form(None),
    mode: str = Form("balanced"),
):
    if mode not in SCAN_MODES:
        raise HTTPException(status_code=400, detail=f"Chế độ quét không hợp lệ: {mode}")

    running_id = _has_active_video_job()
    if running_id:
        raise HTTPException(
            status_code=409,
            detail="Đang có video khác được phân tích. Hãy chờ xong hoặc bấm Hủy trước.",
        )

    job_id = uuid.uuid4().hex[:12]
    job_dir = OUTPUTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    if sample_name:
        sample_path = _resolve_within(SAMPLES_DIR, sample_name)
        if not sample_path.exists() or sample_path.suffix.lower() not in ALLOWED_VIDEO_EXTS:
            raise HTTPException(status_code=404, detail="Video mẫu không tồn tại.")
        orig_name = sample_path.name
        ext = sample_path.suffix.lower()
        video_path = job_dir / f"input{ext}"
        video_path.write_bytes(sample_path.read_bytes())
    elif file is not None:
        orig_name = Path(file.filename or "video.mp4").name
        ext = Path(orig_name).suffix.lower()
        if ext not in ALLOWED_VIDEO_EXTS:
            raise HTTPException(status_code=400, detail=f"Định dạng video không hỗ trợ: {ext}")
        video_path = job_dir / f"input{ext}"
        with open(video_path, "wb") as fh:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
    else:
        raise HTTPException(status_code=400, detail="Thiếu file video hoặc tên video mẫu.")

    cancel_event = threading.Event()
    with JOBS_LOCK:
        JOBS[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "mode": mode,
            "mode_label": SCAN_MODES[mode]["label"],
            "filename": orig_name,
            "progress_pct": 0.0,
            "processed_frames": 0,
            "total_frames": 0,
            "current_ms": 0.0,
            "tracks_found": 0,
            "preview_seq": 0,
            "error": None,
            "cancel_event": cancel_event,
            "video_path": video_path,
            "output_dir": job_dir,
            "result": None,
        }

    worker = threading.Thread(
        target=_video_worker,
        args=(job_id, video_path, job_dir, orig_name, mode, cancel_event),
        daemon=True,
    )
    worker.start()

    return {"job_id": job_id, "status": "queued", "mode": mode}


@app.get("/api/video/{job_id}/progress")
async def video_progress(job_id: str):
    job = _get_job(job_id)
    with JOBS_LOCK:
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "mode": job["mode"],
            "mode_label": job["mode_label"],
            "filename": job["filename"],
            "progress_pct": job["progress_pct"],
            "processed_frames": job["processed_frames"],
            "total_frames": job["total_frames"],
            "current_ms": job["current_ms"],
            "tracks_found": job["tracks_found"],
            "preview_seq": job.get("preview_seq", 0),
            "error": job["error"],
        }


@app.get("/api/video/{job_id}/preview")
async def video_preview(job_id: str):
    job = _get_job(job_id)
    prev_path = job["output_dir"] / "preview.jpg"
    if not prev_path.exists():
        raise HTTPException(status_code=404, detail="Chưa có ảnh xem trước.")
    return Response(
        content=prev_path.read_bytes(),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/video/{job_id}/cancel")
async def cancel_video_job(job_id: str):
    job = _get_job(job_id)
    with JOBS_LOCK:
        job["cancel_event"].set()
        if job["status"] in ("queued", "running"):
            job["status"] = "cancelling"
    return {"job_id": job_id, "status": job["status"]}


@app.get("/api/video/{job_id}/result")
async def video_result(job_id: str):
    job = _get_job(job_id)
    with JOBS_LOCK:
        status = job["status"]
        err = job["error"]
        result = job.get("result")

    if status in ("queued", "running", "cancelling"):
        raise HTTPException(status_code=409, detail="Video vẫn đang được phân tích.")
    if status != "done" or result is None:
        raise HTTPException(status_code=400, detail=err or f"Tác vụ không thành công ({status}).")

    tracks_enriched = []
    for tr in result.get("tracks", []):
        item = dict(tr)
        if tr.get("veh_crop"):
            crop_name = Path(tr["veh_crop"]).name
            item["veh_crop_url"] = f"/api/video/{job_id}/crops/{crop_name}"
        else:
            item["veh_crop_url"] = None

        if tr.get("plate_crop"):
            pl_name = Path(tr["plate_crop"]).name
            item["plate_crop_url"] = f"/api/video/{job_id}/crops/{pl_name}"
        else:
            item["plate_crop_url"] = None

        tracks_enriched.append(item)

    return {
        "job_id": job_id,
        "media_url": f"/api/video/{job_id}/media",
        "export_video_url": f"/api/video/{job_id}/export-video",
        "video": result["video"],
        "total_vehicles": result["total_vehicles"],
        "watchlist_hits": result.get("watchlist_hits", []),
        "tracks": tracks_enriched,
    }


@app.get("/api/video/{job_id}/export-video")
async def video_export_annotated(job_id: str):
    job = _get_job(job_id)
    with JOBS_LOCK:
        if job["status"] != "done" or job.get("result") is None:
            raise HTTPException(status_code=409, detail="Video chưa phân tích xong.")
        video_path = job["video_path"]
        out_dir = job["output_dir"]
        result = job["result"]
        orig_stem = Path(job["filename"]).stem

    out_mp4 = out_dir / "annotated.mp4"
    if not out_mp4.exists():
        render_annotated_video(video_path, result, out_mp4)
    return FileResponse(
        path=str(out_mp4),
        media_type="video/mp4",
        filename=f"{orig_stem}_visiontrack.mp4",
    )


@app.get("/api/video/{job_id}/media")
async def video_media(job_id: str, request: Request):
    job = _get_job(job_id)
    return _range_video_response(job["video_path"], request)


@app.get("/api/video/{job_id}/crops/{filename}")
async def video_crop(job_id: str, filename: str):
    job = _get_job(job_id)
    crops_root = job["output_dir"] / "crops"
    crop_path = _resolve_within(crops_root, filename)
    if not crop_path.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh cắt phương tiện.")
    return FileResponse(path=str(crop_path), media_type="image/jpeg")


@app.get("/api/storage/crops/{filename}")
async def storage_crop(filename: str):
    target = _resolve_within(storage.crops_dir, filename)
    if not target.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy ảnh lưu trữ.")
    return FileResponse(path=str(target), media_type="image/jpeg")


@app.get("/api/history")
async def list_history(
    q: str = "",
    vehicle_type: str = "all",
    brand: str = "all",
    plate_color: str = "all",
    source_type: str = "all",
    watchlist_only: bool = False,
    plate_only: bool = False,
    limit: int = 150,
    offset: int = 0,
):
    return storage.list_records(
        q=q,
        vehicle_type=vehicle_type,
        brand=brand,
        plate_color=plate_color,
        source_type=source_type,
        watchlist_only=watchlist_only,
        plate_only=plate_only,
        limit=limit,
        offset=offset,
    )


@app.get("/api/history/export")
async def export_history_csv(
    q: str = "",
    vehicle_type: str = "all",
    brand: str = "all",
    plate_color: str = "all",
    source_type: str = "all",
    watchlist_only: bool = False,
    plate_only: bool = False,
):
    csv_bytes = storage.export_csv(
        q=q,
        vehicle_type=vehicle_type,
        brand=brand,
        plate_color=plate_color,
        source_type=source_type,
        watchlist_only=watchlist_only,
        plate_only=plate_only,
    )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="visiontrack_nhat_ky.csv"'},
    )


@app.patch("/api/history/{record_id}")
async def update_history_record(record_id: int, payload: Dict[str, Any] = Body(...)):
    rec = storage.update_record(
        record_id,
        brand=payload.get("brand"),
        plate_display=payload.get("plate_display"),
        vehicle_type=payload.get("vehicle_type"),
        province=payload.get("province"),
        plate_color=payload.get("plate_color"),
        note=payload.get("note"),
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi phương tiện.")
    return rec


@app.delete("/api/history/{record_id}")
async def delete_history_record(record_id: int):
    if not storage.delete_record(record_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi.")
    return {"deleted": record_id}


@app.delete("/api/history")
async def clear_history():
    cnt = storage.clear_records()
    return {"cleared": cnt}


@app.get("/api/watchlist")
async def get_watchlist():
    return {"items": storage.list_watchlist()}


@app.post("/api/watchlist")
async def add_watchlist(payload: Dict[str, Any] = Body(...)):
    try:
        item = storage.add_watchlist(
            plate_text=str(payload.get("plate_display", "")),
            label=str(payload.get("label", "Xe cần chú ý")),
            severity=str(payload.get("severity", "alert")),
            note=str(payload.get("note", "")),
        )
        return item
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/watchlist/{item_id}")
async def remove_watchlist(item_id: int):
    if not storage.remove_watchlist(item_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy mục cảnh báo.")
    return {"deleted": item_id}


@app.get("/api/dashboard")
async def get_dashboard():
    return storage.get_dashboard_stats()


@app.post("/api/predict/compare")
async def predict_compare_models(
    file: Optional[UploadFile] = File(None),
    sample_name: Optional[str] = Form(None),
    image_data_url: Optional[str] = Form(None),
):
    """Chạy đối sánh trực tiếp cả 2 mô hình (EfficientNet-B0 Fast vs ConvNeXt-Tiny INT8) trên cùng 1 ảnh."""
    if _has_active_video_job():
        raise HTTPException(status_code=409, detail="Hệ thống đang phân tích video. Vui lòng chờ xong.")

    if sample_name:
        sample_path = _resolve_within(SAMPLES_DIR, sample_name)
        if not sample_path.exists() or sample_path.suffix.lower() not in ALLOWED_IMAGE_EXTS:
            raise HTTPException(status_code=404, detail="Ảnh mẫu không tồn tại.")
        raw_bytes = sample_path.read_bytes()
        filename = sample_path.name
    elif file is not None:
        raw_bytes = await file.read()
        filename = Path(file.filename or "compare.jpg").name
    elif image_data_url and "," in image_data_url:
        raw_bytes = base64.b64decode(image_data_url.split(",", 1)[1])
        filename = "current_image.jpg"
    else:
        raise HTTPException(status_code=400, detail="Thiếu dữ liệu ảnh để so sánh.")

    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise HTTPException(status_code=400, detail="Không thể giải mã ảnh.")

    h, w = img_bgr.shape[:2]
    with PIPELINE_LOCK:
        t_det0 = time.perf_counter()
        raw_vehs = pipeline.vehicle_detector.detect(img_bgr, imgsz=640, use_tracking=False)
        det_ms = round((time.perf_counter() - t_det0) * 1000.0, 1)

        clf_fast = pipeline.get_brand_classifier("fast")
        clf_acc = pipeline.get_brand_classifier("accurate")

        items_out = []
        fast_brand_sum_ms = 0.0
        acc_brand_sum_ms = 0.0

        for idx, veh in enumerate(raw_vehs, start=1):
            v_type = veh["type_group"]
            bbox = [int(v) for v in veh["bbox"]]
            crop = veh["crop"]

            tf0 = time.perf_counter()
            res_fast = clf_fast.classify(crop, vehicle_type=v_type)
            f_ms = round((time.perf_counter() - tf0) * 1000.0, 1)
            fast_brand_sum_ms += f_ms

            ta0 = time.perf_counter()
            res_acc = clf_acc.classify(crop, vehicle_type=v_type)
            a_ms = round((time.perf_counter() - ta0) * 1000.0, 1)
            acc_brand_sum_ms += a_ms

            bw, bh = max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])
            pad_x, pad_y = int(round(bw * 0.10)), int(round(bh * 0.10))
            px1, py1 = max(0, bbox[0] - pad_x), max(0, bbox[1] - pad_y)
            px2, py2 = min(w, bbox[2] + pad_x), min(h, bbox[3] + pad_y)
            p_crop = img_bgr[py1:py2, px1:px2] if (px2 > px1 and py2 > py1) else crop
            plates = pipeline.plate_detector.detect_in_vehicle(p_crop, vehicle_type=v_type)
            plate_txt = "Không đọc được"
            if plates:
                ocr = pipeline.ocr_engine.recognize(
                    plates[0]["crop"],
                    vehicle_type=v_type,
                    plate_type_hint=plates[0].get("plate_type"),
                    corners=plates[0].get("corners"),
                )
                if ocr.get("is_valid") and float(ocr.get("confidence_score", 0.0)) >= 0.45:
                    plate_txt = ocr["plate_number"]

            items_out.append({
                "id": idx,
                "type": v_type,
                "plate": plate_txt,
                "crop_url": _bgr_to_data_url(crop),
                "agree": res_fast["brand"] == res_acc["brand"],
                "fast": {
                    "brand": res_fast["brand"],
                    "conf": round(float(res_fast["confidence"]), 4),
                    "ms": f_ms,
                    "top3": [{"brand": x["brand"], "conf": round(float(x["confidence"]), 4)} for x in res_fast.get("top3", [])[:3]],
                },
                "accurate": {
                    "brand": res_acc["brand"],
                    "conf": round(float(res_acc["confidence"]), 4),
                    "ms": a_ms,
                    "top3": [{"brand": x["brand"], "conf": round(float(x["confidence"]), 4)} for x in res_acc.get("top3", [])[:3]],
                },
            })

    return JSONResponse(content={
        "filename": filename,
        "det_ms": det_ms,
        "fast_ms": round(fast_brand_sum_ms, 1),
        "accurate_ms": round(acc_brand_sum_ms, 1),
        "speedup": round(acc_brand_sum_ms / max(0.1, fast_brand_sum_ms), 2) if fast_brand_sum_ms > 0 else 1.0,
        "total_vehicles": len(items_out),
        "vehicles": items_out,
    })

