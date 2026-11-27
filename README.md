# VisionTrack Pro — Hệ thống Nhận diện Phương tiện, Hãng xe & Biển số Việt Nam

Đồ án môn Thị giác Máy tính: hệ thống 2 tầng phát hiện phương tiện (`Ô tô` / `Xe máy`), phân loại **22 hãng xe phổ biến tại Việt Nam** (15 hãng ô tô, 7 hãng xe máy) và nhận diện **biển số 1 dòng / 2 dòng** chạy trực tiếp trên CPU bằng ONNX Runtime, kèm ứng dụng web **VisionTrack Pro** hỗ trợ đối sánh **2 mô hình phân loại hãng xe** (`EfficientNet-B0` vs `ConvNeXt-Tiny INT8`), lưu trữ nhật ký SQLite, cảnh báo biển số theo dõi (`Watchlist`) và thống kê tổng quan.

---

## 1. Yêu cầu môi trường

- **Hệ điều hành:** Windows 10/11, Linux hoặc macOS.
- **Python:** **3.10 hoặc 3.11** (khuyên dùng **Python 3.11** để tương thích ổn định với `onnxruntime`, `ultralytics` và `opencv-python`).
- **Phần cứng tối thiểu:** CPU đa nhân, RAM tối thiểu **4 GB** (khuyến nghị 8 GB khi phân tích video); không bắt buộc GPU rời.
- **Mạng Internet lần đầu:** để tải các gói thư viện qua `pip` (khoảng 300–500 MB do `ultralytics` cài kèm PyTorch bản chạy CPU).

Kiểm tra nhanh phiên bản Python trên máy:

```bash
python --version
```

---

## 2. Hướng dẫn cài đặt thư viện (cho thành viên mới clone về)

### Bước 1: Clone mã nguồn về máy

```bash
git clone <URL_REPO_GITHUB_CUA_NHOM>
cd btl_tgmt
```

*(Nếu nhận file nén `.zip` hoàn chỉnh, hãy giải nén thư mục `btl_tgmt/` rồi mở Terminal/PowerShell đi vào đúng thư mục `btl_tgmt` đó).*

### Bước 2: Tạo và kích hoạt môi trường ảo (`venv` — khuyến nghị)

**Trên Windows (PowerShell):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

> Nếu PowerShell báo lỗi chặn chạy script (`ExecutionPolicy`), chạy lệnh sau 1 lần rồi kích hoạt lại:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

**Trên Windows (Command Prompt / CMD):**

```cmd
python -m venv .venv
.\.venv\Scripts\activate.bat
```

**Trên macOS / Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### Bước 3: Cài đặt thư viện trong `requirements.txt`

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Danh sách 10 thư viện lõi được cài tự động từ `requirements.txt`:

| Thư viện | Vai trò trong hệ thống |
|---|---|
| `ultralytics>=8.3.0`, `lap>=0.5.12` | Nạp detector YOLO (`vehicle_det.onnx`, `plate_det.onnx`) và theo dõi đa đối tượng (`ByteTrack` + `LAP`) |
| `onnxruntime>=1.18.0` | Chạy suy luận mô hình phân loại hãng xe (`EffNet-B0`, `ConvNeXt INT8`) và OCR biển số trên CPU |
| `opencv-python>=4.9.0`, `numpy>=1.26.0`, `pillow>=10.0.0` | Xử lý ảnh, cắt vùng xe/biển số, chuẩn hóa ảnh và ghi video `.MP4` |
| `pyyaml>=6.0` | Đọc cấu hình pipeline (`configs/config.yaml`) |
| `fastapi>=0.110.0`, `uvicorn>=0.29.0`, `python-multipart>=0.0.9` | Backend API, upload ảnh/video và phục vụ giao diện Web **VisionTrack Pro** |

### Bước 4: Kiểm tra hệ thống trước khi chạy thử

```bash
python run.py --check
```

Nếu thấy thông báo `[OK] Đầy đủ thư viện, cấu hình và bộ trọng số ONNX/YOLO.` và test mẫu `car_1line_1.jpg` thành công thì môi trường đã sẵn sàng 100%.

---

## 3. Cách chạy chương trình

### Cách 1: Khởi chạy giao diện Web VisionTrack Pro (Khuyên dùng)

```bash
python run.py
```

- Chương trình tự kiểm tra thư viện/trọng số, tìm cổng trống trong dải `8000–8020` và tự mở trình duyệt tại `http://127.0.0.1:8000`.
- Để tắt server: quay lại Terminal và bấm `Ctrl + C`.
- Tùy chọn thêm cho Web Server:

```bash
python run.py --port 8080 --no-browser   # Chỉ định cổng riêng và không tự mở trình duyệt
```

#### Hướng dẫn thao tác trên 5 tab giao diện & So sánh 2 mô hình

1. **Chuyển đổi & Đối sánh 2 mô hình phân loại hãng xe:**
   - **Góc dưới thanh bên trái (`Mô hình phân loại hãng xe`):** bấm chuyển trực tiếp giữa **`EffNet-B0`** (tốc độ cao ~55 ms/xe, hợp video/camera) và **`ConvNeXt`** (`ConvNeXt-Tiny INT8`, độ chính xác cao ~490 ms/xe).
   - **Tab `Phân tích Ảnh` -> nút `So sánh 2 mô hình`:** chạy **đồng thời cả `EfficientNet-B0` và `ConvNeXt-Tiny INT8`** trên cùng ảnh hiện tại (hoặc ảnh mẫu mặc định nếu chưa chọn ảnh), hiển thị bảng so sánh tốc độ (ms), tỉ lệ tăng tốc, Top-3 dự đoán và trạng thái **Đồng thuận / Khác biệt** cho từng xe.
2. **Tab `Phân tích Ảnh`:** kéo thả hoặc chọn 1 ảnh hay **hàng loạt tối đa 30 ảnh**, bấm thử bộ ảnh mẫu (`data/samples/`), xem bounding box, cắt ảnh xe/biển số và chỉnh sửa nhãn nếu cần.
3. **Tab `Phân tích Video`:** upload file `.MP4`/`.AVI` hoặc bấm thử `traffic_vn_sample.mp4`, chọn 1 trong 3 chế độ quét (`Tiết kiệm` / `Cân bằng` / `Chính xác`), xem **Live Preview**, danh sách xe duy nhất theo Track ID (không đếm trùng một xe nhiều lần) và tải về **Video đã gắn nhãn (.MP4)**.
4. **Tab `Camera Trực tiếp`:** dùng Webcam máy tính hoặc chọn chế độ **Giả lập luồng Camera** bằng video mẫu để test nhận diện + cảnh báo thời gian thực.
5. **Tab `Nhật ký & Cảnh báo` & `Thống kê Tổng quan`:** lưu lịch sử SQLite tại `data/app_storage/visiontrack.db`, tra cứu biển số, thêm biển số cần theo dõi (`Watchlist`), xuất bảng `.CSV` và xem biểu đồ KPI.

### Cách 2: Chạy nhanh bằng dòng lệnh (CLI)

```bash
python run.py --image data/samples/car_1line_1.jpg
python run.py --video data/samples/traffic_vn_sample.mp4 --mode eco
```

*(Các chế độ `--mode`: `eco`, `balanced`, `accurate`).*

---

## 4. Cấu trúc dự án & Đóng gói Git cho nhóm

```text
btl_tgmt/
├── api/                 # FastAPI backend (routes ảnh, batch, video, camera, compare, history, watchlist)
├── configs/             # config.yaml & bảng 63 mã tỉnh vietnam_provinces.json
├── core/                # Pipeline ONNX/YOLO, tracker video, OCR biển số, SQLite storage
├── web/                 # Giao diện Web VisionTrack Pro (index.html, style.css, app.js)
├── weights/             # Trọng số ONNX/YOLO đã huấn luyện (tất cả file < 33 MB, đẩy thẳng Git không cần LFS)
├── notebooks/           # 3 file Colab đã chạy hoàn chỉnh kèm đầy đủ log & biểu đồ
├── reports/             # 40 file bảng số liệu .CSV và biểu đồ 300 DPI phục vụ viết báo cáo
├── data/
│   ├── 01_hang_xe_roi_336/    # Data 1: 11.000 ảnh 22 hãng xe cắt ROI 336×336 (ignored trên Git)
│   ├── 02_bien_so_anpr/       # Data 2: 4.798 ảnh YOLO biển 4 góc + 2.849 ảnh OCR (ignored trên Git)
│   ├── 03_duong_pho_goc_640/  # Data 3: 11.000 ảnh đường phố gốc ~640px nền thật (ignored trên Git)
│   ├── samples/               # 13 ảnh & video mẫu test nhanh sau khi clone
│   ├── brand_split_metadata.csv
│   ├── plate_labels.csv
│   └── plate_data.yaml
├── .gitignore           # Bỏ qua 3 bộ ảnh train gốc (~1.5 GB), .venv, __pycache__, outputs, app_storage
├── requirements.txt
└── run.py               # Điểm khởi chạy chính (Web UI + CLI + Preflight Check)
```

### Lưu ý khi dùng Git cùng nhóm

- Toàn bộ trọng số trong `weights/` đều dưới `33 MB` nên đẩy thẳng lên GitHub bình thường (tổng dung lượng repo khoảng **185 MB**).
- Ba thư mục ảnh huấn luyện gốc (`data/01_hang_xe_roi_336/`, `data/02_bien_so_anpr/`, `data/03_duong_pho_goc_640/` ~1.5 GB) và dữ liệu sinh ra lúc chạy test (`outputs/`, `data/app_storage/`) đã được đưa vào `.gitignore` để giữ repo nhẹ và không xung đột DB giữa các thành viên.
- Nếu cần bộ ảnh gốc để viết chương Data trong báo cáo hoặc chạy lại Colab, chia sẻ riêng qua Google Drive.

**Lệnh đẩy lần đầu lên GitHub (trưởng nhóm):**

```bash
git remote add origin <URL_REPO_GITHUB_MOI_TAO>
git push -u origin main
```

**Lệnh cập nhật code mới cho thành viên sau khi đã clone:**

```bash
git pull origin main
```

---

## 5. Xử lý lỗi thường gặp

- **`Thiếu thư viện Python ...`**: kiểm tra đã kích hoạt đúng `.venv` chưa rồi chạy lại `pip install -r requirements.txt`.
- **Cổng `8000` đang bận**: `run.py` mặc định tự tìm cổng kế tiếp (`8001–8020`), hoặc chỉ định `python run.py --port 8080`.
- **Không mở được Webcam ở tab Camera**: kiểm tra quyền Camera trên Windows Privacy Settings hoặc chuyển sang nút **Giả lập từ Video mẫu** ngay trong tab Camera để demo ổn định.
- **Máy CPU yếu chạy video bị chậm**: ở Sidebar giữ mô hình **`EffNet-B0`** và chọn chế độ Video **`Tiết kiệm` (`eco`)**.

---

## 6. Tóm tắt kết quả thực nghiệm (phục vụ Báo cáo BTL)

1. **Nghiên cứu đối sánh phân loại hãng xe (`reports/brand/`):**
   - **Ô tô (15 hãng):** `M0_Baseline_MobileNetV3` đạt **79.11%** -> `M1_ConvNeXt_SubArc` đạt **87.73%**, `M2_DINOv2_SubArc` đạt **88.62%**; bản chưng cất `EffNet-B0` đạt **86.84%** (2-View TTA: **87.29%**) với tốc độ CPU **62.78 ms/xe** (nhanh **8.53x**).
   - **Xe máy (7 hãng):** `M0_Baseline_MobileNetV3` đạt **64.00%** -> `M1_ConvNeXt_SubArc` đạt **78.67%** (Top-3: **92.19%**), bản chưng cất đạt **76.38%** (2-View TTA: **77.33%**).
2. **Nâng cấp Detector 2 lớp & thích nghi nền đường phố thật (`reports/v3_upgrade/`):**
   - **Detector 2 lớp (`vehicle_det.onnx`):** Precision **92.39%**, Recall **88.48%**, **mAP@0.5 = 95.62%** (Ô tô: **96.38%**, Xe máy: **94.86%**).
   - **Hãng xe nền đường phố thật (ONNX CPU):**
     - Ô tô: `ConvNeXt-Tiny INT8 (336px)` đạt **88.66% Top-1** (Top-3: **94.82%**, `481.66 ms`); `EffNet-B0 Distilled (256px)` đạt **85.89% Top-1** (Top-3: **93.12%**, `52.07 ms`).
     - Xe máy: `ConvNeXt-Tiny INT8 (336px)` đạt **74.10% Top-1** (Top-3: **91.81%**, `507.36 ms`); `EffNet-B0 Distilled (256px)` đạt **73.33% Top-1** (Top-3: **90.86%**, `58.44 ms`).
3. **Phát hiện & đọc Biển số (`reports/plate/`):**
   - `plate_det.onnx`: `plate_1_line` mAP@0.5 = **99.50%**, `plate_2_line` mAP@0.5 = **99.45%**.
   - `plate_ocr.onnx` (Test 397 biển thật): chính xác cả biển **91.18%**, chính xác ký tự **98.21%**, độ trễ **11.41 ms/biển** trên CPU.
