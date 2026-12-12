# `demo_ver_7` — Mô hình Đa ngành Hợp nhất Mới nhất (`solver_v8.py` + `nest8.cpp`)

Thư mục `demo_ver_7/` đóng gói **độc lập hoàn toàn** phiên bản thuật toán mới nhất kèm giao diện Web Demo (`server.py`, `demo.html`, `demo.js`, `engine.js`), Checker chính xác (`verify.py`), bộ chuyển đổi (`conv.py`), công cụ benchmark (`benchmark_120s.py`) và tài liệu LaTeX (`thuat_toan_v8.tex`).

## 1. Kiến trúc 5 trụ cột (khóa trần cứng `<= 115s`, chỉ dừng sớm khi `n == U`)
1. **Geometric Feature Classifier + MRR Grain-Line Alignment:** phân loại đề `< 5 ms` (`GARMENT_ORTH`, `MIXED_CIRCLES`, `HIGH_POLY_CURVED`), căn chỉnh cạnh dài nhất theo sớ vải `0°/180°` và bỏ qua nhánh MRR trùng lặp (`< 1,5°`).
2. **2D FFT Raster No-Fit Polygon (`fftconvolve`):** tính tổng Minkowski rời rạc trên lưới thô & mịn (`base_step`, `fine_step`), tìm kiếm nhị phân `1..U` trên 4 hướng (`horiz`, `orth4`, `mrrH`, `transposed`).
3. **C++17 `nest8.cpp` (4 luồng, tự biên dịch tự động):** 64-bit Bitboard + UCB1 Online RL + Direct $O(1)$ Cavity Fill + ILSQN `continuousSep` + GLS; tự kích hoạt khi `< 68% U` hoặc lưới gần chữ nhật (`axis_ratio >= 0,85`).
4. **Periodic Strip Tiling (`m = 2, 3`) + Hybrid Tile-and-Tail:** giải khối con trên `L/m` nhanh gấp `m²` lần rồi lát lặp `m×` + lấp thêm bộ dư vào đuôi vải.
5. **High-Throughput 4-Worker Strip Packing (`spyrrow`, `4` luồng, khe chặt `1.006 mm` / `1.010 mm`):** kiểm duyệt 100% qua `verify.py` (`0` lỗi Checker).

## 2. Cài đặt & Chạy nhanh
```bash
# Cài thư viện Python
pip install -r demo_ver_7/requirements.txt

# Chạy giao diện Web Demo (cổng 8768)
python demo_ver_7/server.py --port 8768

# Chạy CLI 1 đề chuẩn thi (<= 115s) và chấm Checker
python demo_ver_7/solver_v8.py TRAIN/train/set_000000.json result_v8.json --seconds 110
python demo_ver_7/verify.py TRAIN/train/set_000000.json result_v8.json

# Chạy benchmark chuẩn thi trên 1.000 test TRAIN/train/ hoặc 211 test tự sinh
python bench.py --suite train --seconds 110 --workers 2
python bench.py --suite generated --seconds 110 --workers 2
```
