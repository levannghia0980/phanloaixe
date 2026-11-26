import argparse
import os
import sys
from pathlib import Path

import cv2
import numpy as np

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core.pipeline import VehicleRecognitionPipeline


def _imread_safe(path: Path):
    arr = np.fromfile(str(path), dtype=np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def run_cli_test(image_path: str = None):
    pipeline = VehicleRecognitionPipeline()
    if image_path:
        targets = [Path(image_path)]
    else:
        samples_dir = BASE_DIR / "data" / "samples"
        targets = sorted(samples_dir.glob("car_1line_*.jpg"))[:2] + sorted(samples_dir.glob("plate_2line_*.jpg"))[:2]

    for img_p in targets:
        bgr = _imread_safe(img_p)
        res = pipeline.process_image(bgr)
        print(f"\n[Anh] {img_p.name} | {res['inference_time_ms']} ms | So xe: {res['total_vehicles']}")
        for v in res["vehicles"]:
            p = v["plate"]
            print(
                f"  - {v['type']:10s} | Hang: {v['brand']} ({v['brand_confidence']*100:.1f}%) "
                f"| Bien: {p['plate_number']} ({p['province']}, conf={p['confidence']:.2f})"
            )


def run_server(host: str = "0.0.0.0", port: int = 8000):
    import uvicorn
    print(f"Khoi chay Web UI tai http://localhost:{port}")
    uvicorn.run("api.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="He thong nhan dien hang xe & bien so VN")
    parser.add_argument("--server", action="store_true", help="Chay FastAPI Web Server")
    parser.add_argument("--port", type=int, default=8000, help="Cong HTTP")
    parser.add_argument("--image", type=str, default=None, help="Duong dan anh can kiem tra")
    args = parser.parse_args()

    if args.server:
        run_server(port=args.port)
    else:
        run_cli_test(args.image)
