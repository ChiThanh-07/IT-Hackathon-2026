# IT Hackathon 2026 — Tối ưu hóa Xếp hình Bất quy tắc 2D (2D Irregular Nesting)

Kho lưu trữ hoàn chỉnh mã nguồn, tập dữ liệu huấn luyện/kiểm thử, tài liệu LaTeX/PDF, báo cáo nghiên cứu khoa học và giao diện Web Demo cho bài toán **tối ưu cắt vải bất quy tắc 2D** (tối đa hóa số bộ hoàn chỉnh $n$ và tối thiểu hóa phần vải thừa $WA$ trên tấm vải cố định $L \times W$ trong giới hạn $\le 120\text{ s}$).

---

## 1. Cấu trúc Thư mục Dự án

| Thư mục / Tệp | Nội dung chính |
|---|---|
| **[`demo_ver_7/`](demo_ver_7/)** | **Phiên bản mới nhất (`v8.11`: `solver_v8.py` + `nest8.cpp`)** — kiến trúc đa ngành hợp nhất: MRR Grain-Line Alignment + 2D FFT Raster NFP + C++17 `nest8.cpp` (4 luồng Bitboard/UCB1/Cavity Fill) + Periodic Strip Tiling (`m=2,3`) + Tile-and-Tail + Multi-Worker Tight-Separation Strip Packing (`gap = 1.008 mm`), kèm báo cáo đối chứng [`COMPARISON_REPORT_V8.md`](demo_ver_7/COMPARISON_REPORT_V8.md) |
| **[`demo_ver_6/`](demo_ver_6/)** | **Phiên bản C++17 thuần (`nest7.cpp`)** — không phụ thuộc thư viện ngoài, kèm Web Demo (`server.py`, `demo.html`, `demo.js`, `engine.js`), Checker `verify.py`, `conv.py`, `benchmark_120s.py` và PDF LaTeX `IT_Hackathon_2026_Thuat_Toan.pdf` |
| **[`bench.py`](bench.py)** & **[`README_BENCH.md`](README_BENCH.md)** | Bộ công cụ & hướng dẫn chạy **Benchmark chuẩn thi (`<= 120s`)** mặc định dùng mô hình mới nhất `v8` (`--engine v8\|nest7`), tính **TB số bộ**, **TB thời gian chạy**, **TB % che phủ**, **TB WA** trên 1.000 test `TRAIN/train/` và 211 test tự sinh |
| **[`TRAIN/`](TRAIN/)** | **Toàn bộ tập dữ liệu kiểm thử** gom về 1 thư mục duy nhất gồm:<br>• `TRAIN/train/` (`1.000` đề chuẩn)<br>• `TRAIN/Test_100/` (`200` đề mở rộng hình tròn, sao, đa giác 3–256 đỉnh)<br>• `TRAIN/stress_tests/` (`11` bài kiểm tra áp lực cực khó) |
| **[`docs/`](docs/)** | Tài liệu LaTeX & PDF mới nhất: `bao_cao_thuat_toan_day_du.tex`, `IT_Hackathon_2026_Thuat_Toan.pdf`, `algorithm_overleaf.tex`, `algorithm_comparison.tex` |
| **[`IMPROVEMENT_LOG.md`](IMPROVEMENT_LOG.md)** | Giải pháp cải thiện mô hình và giao diện demo qua từng vòng cải tiến |
| **[`RESEARCH.md`](RESEARCH.md)** | Tổng hợp các lớp kỹ thuật kết hợp & 21 bài báo khoa học tham khảo đa lĩnh vực |

---

## 2. Mô tả Mô hình Mới nhất (`demo_ver_7` — `v8.11`)

`demo_ver_7` kết hợp 5 lớp kỹ thuật đa ngành từ CAD may mặc, dập khuôn cơ khí, xử lý tín hiệu số, học tăng cường trực tuyến và hình học tính toán:
1. **Geometric Feature Classifier + MRR Grain-Line Alignment:** phân loại bài toán `< 5 ms` (`GARMENT_ORTH`, `MIXED_CIRCLES`, `HIGH_POLY_CURVED`), xoay căn chỉnh cạnh dài nhất theo sớ vải `0°/180°`.
2. **2D FFT Raster No-Fit Polygon (`fftconvolve`):** tính tổng Minkowski rời rạc ở lưới thô & mịn (`base_step`, `fine_step`), tìm kiếm nhị phân `1..U` trên 4 hướng (`horiz`, `orth4`, `mrrH`, `transposed`).
3. **C++17 `nest8.cpp` (4 luồng song song):** 64-bit Bitboard Rasterizer + Online UCB1 Multi-Armed Bandit + Direct $O(1)$ Host–Guest Cavity Fill + ILSQN `continuousSep` + GLS, tự kích hoạt khi mật độ khởi tạo `< 68% U`.
4. **Periodic Strip Tiling (`m = 2, 3`) + Hybrid Tile-and-Tail:** giải khối con trên `L/m` nhanh gấp `m²` lần rồi lát lặp `m×` và chèn thêm bộ dư vào đuôi vải.
5. **Tight-Separation Multi-Worker Strip Packing (`spyrrow`, `num_workers=2`, `gap = 1.008 mm`, `32-gon` tròn ngoại tiếp):** nén sâu khít và kiểm duyệt 100% bằng `demo_ver_6/verify.py` (`0` lỗi Checker).

---

## 3. Tổng hợp Kết quả Benchmark Thực nghiệm (xác thực qua `verify.py`)

| Tập kiểm thử | Mô hình | Tổng bộ ($\sum n$) | % che phủ TB | Thời gian TB | Lỗi (`invalid`) |
|---|---|---:|---:|---:|---:|
| **8 bài khó (`So sánh.docx`, `20s`)** | `nest7` (`demo_ver_6`) | `161` | `72.98%` | `19.52s` | `0` |
| **8 bài khó (`So sánh.docx`, `20s`)** | Đối chứng `VinhTg` (`--timed`) | `169` | `76.59%` | `21.23s` | `0` |
| **8 bài khó (`So sánh.docx`, `20s`)** | **`v8.11` (`demo_ver_7` mới nhất)** | **`170`** (`+9` vs `nest7`, `+1` vs `VinhTg`) | **`77.00%`** | **`19.91s`** (`-1.32s`) | **`0`** |
| **20 bài phân tầng `TRAIN/train/` (`15s`)** | `nest7` (`demo_ver_6`) | `350` | `73.03%` | `14.49s` | `0` |
| **20 bài phân tầng `TRAIN/train/` (`15s`)** | Đối chứng `VinhTg` (`--timed`) | `361` | `75.27%` | `16.34s` | `0` |
| **20 bài phân tầng `TRAIN/train/` (`15s`)** | **`v8.11` (`demo_ver_7` mới nhất)** | `359` (`+9` vs `nest7`) | **`75.51%`** (`+0.24%`) | **`15.17s`** (`-1.17s`) | **`0`** |
| **`hold.txt` (`100` test độc lập, `15s`)** | `nest7` (`demo_ver_6`) | `1.212` | `65.280%` | `15.0s` | `0` |

Xem bảng từng test chi tiết tại [`demo_ver_7/COMPARISON_REPORT_V8.md`](demo_ver_7/COMPARISON_REPORT_V8.md).

---

## 4. Hướng dẫn Chạy Nhanh

### Chạy Mô hình Mới nhất (`demo_ver_7` — `v8.11`)
```bash
pip install -r demo_ver_7/requirements.txt
g++ -std=c++17 -O3 -march=native -pthread demo_ver_7/nest8.cpp -o demo_ver_7/nest8

# Giải 1 đề chuẩn thi (<= 120s) và kiểm tra Checker
python demo_ver_7/solver_v8.py TRAIN/train/set_000000.json result_v8.json --seconds 105
python demo_ver_6/verify.py TRAIN/train/set_000000.json result_v8.json

# Chạy benchmark chuẩn thi trên 1.000 test TRAIN/train/ và 211 test tự sinh
python bench.py --suite train --seconds 105 --workers 4
python bench.py --suite generated --seconds 105 --workers 4
```

### Chạy Giao diện Web Demo (`demo_ver_6`)
```bash
python demo_ver_6/server.py --port 8766
```
Truy cập `http://127.0.0.1:8766/` để chạy trực quan từng đề hoặc chạy lô 10 test.
