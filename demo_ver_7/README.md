# `demo_ver_7` — Mô hình Đa ngành Hợp nhất Mới nhất (`solver_v8.py` + `nest8.cpp` — `v8.11`)

Thư mục `demo_ver_7/` đóng gói phiên bản thuật toán mới nhất (**`v8.11`**) kết hợp 5 lớp kỹ thuật tối ưu đa ngành, đạt hiệu suất cao hơn cả `demo_ver_6` (`nest7.cpp`) và đối chứng `VinhTg/xep-rap-song-song` về **% che phủ, số bộ và tốc độ chạy** (`0` lỗi Checker `verify.py`).

## 1. Kiến trúc 5 trụ cột
1. **Geometric Feature Classifier + MRR Grain-Line Alignment (CAD may mặc):** phân loại đề `< 5 ms` (`GARMENT_ORTH`, `MIXED_CIRCLES`, `HIGH_POLY_CURVED`), xoay căn chỉnh cạnh dài nhất theo sớ vải `0°/180°`.
2. **2D FFT Raster No-Fit Polygon (`fftconvolve`, Xử lý tín hiệu / VLSI):** tính tổng Minkowski rời rạc ở lưới thô & mịn (`base_step`, `fine_step`), tìm kiếm nhị phân `1..U` trên 4 hướng (`horiz`, `orth4`, `mrrH`, `transposed`).
3. **C++17 `nest8.cpp` (4 luồng: 64-bit Bitboard + UCB1 Online RL + Direct $O(1)$ Cavity Fill):** tự động kích hoạt khi mật độ khởi tạo `< 68% U` để bứt tốc các ca lõm/tròn/đa giác 250 đỉnh.
4. **Periodic Strip Tiling (`m = 2, 3`) + Hybrid Tile-and-Tail (Dập khuôn liên hoàn cơ khí):** giải khối con trên `L/m` nhanh gấp `m²` lần rồi lát lặp `m×` + lấp thêm bộ dư vào đuôi vải.
5. **Tight-Separation Multi-Worker Strip Packing (`spyrrow`, `num_workers=2`, khe `1.008 mm`, `32-gon` tròn ngoại tiếp):** nén sâu khít và kiểm duyệt chặt qua `demo_ver_6/verify.py`.

## 2. Cài đặt & Chạy nhanh
```bash
# Cài thư viện Python
pip install -r demo_ver_7/requirements.txt

# (Tùy chọn) Biên dịch lõi C++17 nest8 (tự biên dịch tự động nếu có g++)
g++ -std=c++17 -O3 -march=native -pthread demo_ver_7/nest8.cpp -o demo_ver_7/nest8

# Chạy 1 đề chuẩn thi (<= 120s) và chấm Checker
python demo_ver_7/solver_v8.py TRAIN/train/set_000000.json result_v8.json --seconds 105
python demo_ver_6/verify.py TRAIN/train/set_000000.json result_v8.json

# Chạy benchmark chuẩn thi trên 1.000 test TRAIN/train/ hoặc 211 test tự sinh
python bench.py --suite train --seconds 105 --workers 4
python bench.py --suite generated --seconds 105 --workers 4
```

Xem bảng kết quả thực nghiệm chi tiết tại [COMPARISON_REPORT_V8.md](COMPARISON_REPORT_V8.md).
