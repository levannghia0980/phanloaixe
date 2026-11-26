import argparse
import importlib
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
ORIG_CWD = Path.cwd()
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
os.chdir(BASE_DIR)


def _resolve_input_path(raw: str) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p
    if (ORIG_CWD / p).exists():
        return (ORIG_CWD / p).resolve()
    return (BASE_DIR / p).resolve()


def _imread_safe(path: Path):
    import cv2
    import numpy as np

    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file ảnh: {path}")
    arr = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Không thể giải mã ảnh: {path}")
    return img


def preflight_check() -> List[str]:
    """Kiểm tra thư viện, cấu hình, giao diện web và các trọng số trước khi khởi chạy."""
    issues: List[str] = []

    required_pkgs = [
        ("cv2", "opencv-python"),
        ("numpy", "numpy"),
        ("yaml", "pyyaml"),
        ("onnxruntime", "onnxruntime"),
        ("ultralytics", "ultralytics"),
        ("lap", "lap"),
        ("fastapi", "fastapi"),
        ("uvicorn", "uvicorn"),
    ]
    for mod_name, pip_name in required_pkgs:
        try:
            importlib.import_module(mod_name)
        except Exception:
            issues.append(f"Thiếu thư viện Python '{pip_name}' (import {mod_name})")

    cfg_path = BASE_DIR / "configs" / "config.yaml"
    if not cfg_path.exists():
        issues.append(f"Thiếu file cấu hình: {cfg_path}")
    else:
        try:
            import yaml

            cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
            for key, rel_p in (cfg.get("models") or {}).items():
                p = BASE_DIR / str(rel_p)
                if not p.exists():
                    if key == "vehicle_detector" and (
                        (BASE_DIR / "weights" / "yolov8n.onnx").exists()
                        or (BASE_DIR / "weights" / "yolov8n.pt").exists()
                    ):
                        continue
                    issues.append(f"Thiếu file trọng số/cấu hình ({key}): {p}")
        except Exception as exc:
            issues.append(f"Lỗi đọc config.yaml: {exc}")

    for req_file in ("web/index.html", "api/app.py", "configs/vietnam_provinces.json"):
        p = BASE_DIR / req_file
        if not p.exists():
            issues.append(f"Thiếu file hệ thống: {p}")

    return issues


def _is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) != 0


def _resolve_port(requested_port: Optional[int]) -> int:
    if requested_port is not None:
        if not _is_port_free(requested_port):
            raise RuntimeError(f"Cổng {requested_port} đang bận. Hãy thử cổng khác với --port.")
        return requested_port

    for port in range(8000, 8021):
        if _is_port_free(port):
            return port
    raise RuntimeError("Không tìm thấy cổng trống trong khoảng 8000-8020.")


def _open_browser_when_ready(url: str, stop_event: threading.Event, timeout_sec: float = 30.0):
    deadline = time.monotonic() + timeout_sec
    health_url = f"{url}/api/system/info"
    while not stop_event.is_set() and time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1.0) as resp:
                if resp.status == 200:
                    print(f"[VisionTrack] Đang mở trình duyệt: {url}")
                    webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.35)


def run_check():
    print("=== Kiểm tra hệ thống VisionTrack ===")
    issues = preflight_check()
    if issues:
        for msg in issues:
            print(f"[LỖI] {msg}")
        raise SystemExit(1)

    print("[OK] Đầy đủ thư viện, cấu hình và bộ trọng số ONNX/YOLO.")
    samples = sorted((BASE_DIR / "data" / "samples").glob("car_1line_*.jpg"))[:1]
    if samples:
        from core.pipeline import VehicleRecognitionPipeline

        pipe = VehicleRecognitionPipeline()
        bgr = _imread_safe(samples[0])
        res = pipe.process_image(bgr)
        print(f"[OK] Nạp pipeline và test mẫu {samples[0].name}: {res['total_vehicles']} xe ({res['inference_time_ms']} ms).")


def run_image_cli(image_path: Path):
    from core.pipeline import VehicleRecognitionPipeline

    pipe = VehicleRecognitionPipeline()
    bgr = _imread_safe(image_path)
    res = pipe.process_image(bgr)
    print(f"\n[Ảnh] {image_path.name} | {res['inference_time_ms']} ms | Số xe: {res['total_vehicles']}")
    for idx, v in enumerate(res["vehicles"], start=1):
        p = v["plate"]
        print(
            f"  #{idx:02d} | {v['type']:10s} | Hãng: {v['brand']} ({v['brand_confidence']*100:.1f}%) "
            f"| Biển: {p['plate_number']} ({p['province']}, conf={p['confidence']:.2f})"
        )


def run_video_cli(video_path: Path, mode: str):
    from core.pipeline import VehicleRecognitionPipeline
    from core.video_analyzer import VideoAnalyzer

    if not video_path.exists():
        raise FileNotFoundError(f"Không tìm thấy video: {video_path}")

    pipe = VehicleRecognitionPipeline()
    analyzer = VideoAnalyzer(pipe)
    out_dir = BASE_DIR / "outputs" / f"cli_{video_path.stem}"

    print(f"[Video] Bắt đầu phân tích {video_path.name} (chế độ: {mode})...")
    result = analyzer.analyze_video(video_path=video_path, output_dir=out_dir, mode=mode)
    meta = result["video"]
    print(
        f"[Hoàn tất] {meta['width']}x{meta['height']} | {meta['duration_str']} | "
        f"Quét {meta['sampled_frames']}/{meta['total_frames']} khung trong {meta['processing_sec']}s | "
        f"Phát hiện {result['total_vehicles']} xe"
    )
    for tr in result["tracks"]:
        print(
            f"  #{tr['id']:03d} | {tr['type']:10s} | {tr['first_seen_str']} -> {tr['last_seen_str']} "
            f"({tr['duration_sec']}s) | Hãng: {tr['brand']} ({tr['brand_conf']*100:.1f}%) "
            f"| Biển: {tr['plate']} ({tr['plate_conf']*100:.1f}%)"
        )
    print(f"[Lưu kết quả] {out_dir / 'result.json'}")


def run_server(host: str, requested_port: Optional[int], auto_open: bool):
    issues = preflight_check()
    if issues:
        print("Không thể khởi chạy vì thiếu thành phần sau:")
        for msg in issues:
            print(f"  - {msg}")
        raise SystemExit(1)

    port = _resolve_port(requested_port)
    local_url = f"http://127.0.0.1:{port}"

    print("============================================================")
    print("  VisionTrack — Phân tích Phương tiện, Hãng xe & Biển số")
    print(f"  Địa chỉ Web UI : {local_url}")
    print(f"  Bind host      : {host}:{port}")
    print("  Nhấn Ctrl+C để dừng server")
    print("============================================================")

    stop_event = threading.Event()
    if auto_open:
        threading.Thread(
            target=_open_browser_when_ready,
            args=(local_url, stop_event),
            daemon=True,
        ).start()

    import uvicorn

    if sys.platform.startswith("win"):
        import asyncio
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    try:
        uvicorn.run("api.app:app", host=host, port=port, reload=False)
    finally:
        stop_event.set()


def apply_colab_bundle(bundle_path: Path, use_convnext_brand: bool = False):
    """Giải nén gói btl_onnx_v3_ready.zip từ Colab vào weights/ & reports/ và bật cấu hình tối ưu."""
    import zipfile
    import yaml

    if not bundle_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file gói nâng cấp: {bundle_path}")

    print(f"=== Đang nạp gói nâng cấp từ Colab: {bundle_path.name} ===")
    copied_weights = []
    copied_reports = 0
    with zipfile.ZipFile(bundle_path, "r") as zf:
        for member in zf.infolist():
            clean = member.filename.replace("\\", "/").lstrip("/")
            if not clean or clean.endswith("/"):
                continue
            if clean.startswith("weights/"):
                dst = BASE_DIR / "weights" / Path(clean).name
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(zf.read(member))
                copied_weights.append(dst.name)
            elif clean.startswith("reports/"):
                dst = BASE_DIR / clean
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(zf.read(member))
                copied_reports += 1

    print(f"[OK] Đã cập nhật {len(copied_weights)} file vào weights/: {', '.join(copied_weights)}")
    if copied_reports:
        print(f"[OK] Đã lưu {copied_reports} bảng biểu/hình ảnh báo cáo vào reports/.")

    cfg_path = BASE_DIR / "configs" / "config.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    m_cfg = cfg.setdefault("models", {})
    if (BASE_DIR / "weights" / "vehicle_det.onnx").exists():
        m_cfg["vehicle_detector"] = "weights/vehicle_det.onnx"
    if use_convnext_brand:
        m_cfg["car_brand_classifier"] = "weights/car_brand_convnext_int8.onnx"
        m_cfg["bike_brand_classifier"] = "weights/bike_brand_convnext_int8.onnx"
    elif (BASE_DIR / "weights" / "car_brand_fast.onnx").exists():
        m_cfg["car_brand_classifier"] = "weights/car_brand_fast.onnx"
        m_cfg["bike_brand_classifier"] = "weights/bike_brand_fast.onnx"

    cfg_path.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"[OK] Đã đồng bộ configs/config.yaml -> Detector: {m_cfg.get('vehicle_detector')} | Car: {m_cfg.get('car_brand_classifier')}")
    run_check()


def main():
    parser = argparse.ArgumentParser(
        description="VisionTrack — Khởi chạy toàn bộ hệ thống nhận diện phương tiện, hãng xe & biển số"
    )
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Địa chỉ bind HTTP (mặc định: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=None, help="Cổng HTTP (mặc định: tự chọn từ 8000)")
    parser.add_argument("--no-browser", action="store_true", help="Không tự động mở trình duyệt khi chạy server")
    parser.add_argument("--check", action="store_true", help="Kiểm tra môi trường, trọng số và test nhanh 1 ảnh mẫu")
    parser.add_argument("--apply-bundle", type=str, default=None, help="Nạp gói btl_onnx_v3_ready.zip tải về từ Colab")
    parser.add_argument("--use-convnext", action="store_true", help="Chọn bản ConvNeXt INT8 thay vì bản Fast khi dùng --apply-bundle")
    parser.add_argument("--image", type=str, default=None, help="Chạy nhanh CLI trên một file ảnh")
    parser.add_argument("--video", type=str, default=None, help="Chạy nhanh CLI trên một file video")
    parser.add_argument(
        "--mode",
        type=str,
        default="balanced",
        choices=["eco", "balanced", "accurate"],
        help="Chế độ quét video cho --video (eco | balanced | accurate)",
    )
    args = parser.parse_args()

    if args.apply_bundle:
        apply_colab_bundle(_resolve_input_path(args.apply_bundle), use_convnext_brand=args.use_convnext)
    elif args.check:
        run_check()
    elif args.image:
        run_image_cli(_resolve_input_path(args.image))
    elif args.video:
        run_video_cli(_resolve_input_path(args.video), args.mode)
    else:
        run_server(host=args.host, requested_port=args.port, auto_open=not args.no_browser)


if __name__ == "__main__":
    main()
