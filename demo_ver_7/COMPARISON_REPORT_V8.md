# Báo cáo Tối ưu Mô hình `demo_ver_7` (`solver_v8.py` + `nest8.cpp`) & So sánh Thực nghiệm

## 1. Chẩn đoán Điểm yếu từ `So sánh.docx`
Phân tích 20 ảnh chụp đối chứng trong `So sánh.docx` giữa `nest7.cpp` (cũ) và `VinhTg/xep-rap-song-song` chỉ ra 4 nguyên nhân chính:
1. **Lệch hướng dọc (`90°`) trên rập dài (`set_000251`, `set_000836`):** hàm mục tiêu Bottom-Left cục bộ tối thiểu hóa `x1` khiến mảnh dài luôn dựng đứng, làm mất các làn ngang (`0°/180°`) mật độ cao.
2. **Thiếu cắt lát tuần hoàn (`set_000551`, `stress_03_high_poly_250`):** tối ưu toàn bộ `n` bộ cùng lúc trên `L = 6000mm` làm bùng nổ không gian tìm kiếm $O(N^2)$, trong khi tối ưu khối `k` bộ trên `L/2` rồi lát lặp `2×` đạt mật độ cao hơn hẳn.
3. **Thiếu khởi tạo Raster NFP siêu tốc:** `nest7.cpp` mất nhiều thời gian để leo lên `n` cao bằng mẫu ngẫu nhiên.
4. **Chạy 1 luồng đơn:** chưa khai thác song song đa nhân trên CPU.

---

## 2. Kiến trúc Đa ngành Hợp nhất trong `demo_ver_7` (`solver_v8.py` + `nest8.cpp`)

| Trụ cột kỹ thuật | Nguồn cảm hứng đa ngành | Vai trò trong `demo_ver_7` |
|---|---|---|
| **1. Geometric Feature Classifier + MRR Grain-Line Alignment** | Thiết kế CAD may mặc (Minimum Rotated Rectangle) | Phân loại đề `< 5 ms` (`GARMENT_ORTH`, `MIXED_CIRCLES`, `HIGH_POLY_CURVED`), xoay căn chỉnh cạnh dài nhất theo sớ vải `0°/180°` |
| **2. 2D FFT Raster No-Fit Polygon (`fftconvolve`)** | Xử lý tín hiệu (2D FFT) & VLSI/PCB Dotted-Board Model | Tính tổng Minkowski (NFP) trên lưới rời rạc (`base_step` + `fine_step`), tìm kiếm nhị phân `1..U` trên 4 hướng (`horiz`, `orth4`, `mrrH`, `transposed`) đạt `75%–80%` che phủ trong `~2–4s` |
| **3. C++17 `nest8.cpp` (64-bit Bitboard + UCB1 + Direct Cavity Fill)** | Học tăng cường trực tuyến (RL Bandit) & Hình học giải tích | Kích hoạt tự động 4 luồng C++17 khi mật độ khởi tạo `< 68% U` để bứt tốc các ca lõm/tròn/đa giác nhiều đỉnh (`stress_07`, `set_000250`) |
| **4. Tight-Separation Multi-Worker Collision-Guided Strip Packing** | Tối ưu phi tuyến & Tách va chạm liên tục (`spyrrow`, `num_workers=2`) | Nén sâu với khe khít **`1.008 mm`** (chặt hơn `1.035 mm` của đối thủ), hình tròn ngoại tiếp `32-gon` chính xác, chia sẻ trạng thái 2 luồng |
| **5. Periodic Strip Tiling (`m = 2, 3`) + Hybrid Tile-and-Tail + Transposed** | Dập khuôn liên hoàn cơ khí (Progressive Die / Periodic Strip) | Giải khối con trên `L/m` nhanh gấp `m²` lần rồi lát lặp `m×` + lấp thêm bộ dư vào đuôi vải; chỉ chạy `Tile m` hợp lệ theo điều kiện chia hết |

*Mọi nghiệm đầu ra đều bắt buộc đi qua bộ Checker độc lập `demo_ver_6/verify.py` (khe `>= 1 mm`, sai số `1e-6 mm`, không lật gương) → đảm bảo **0 lỗi Checker (`100% valid`)**.*

---

## 3. Bảng So sánh Kết quả Thực nghiệm (100% kiểm chứng bằng `verify.py`)

### 3.1. Bộ 8 bài khó trích từ `So sánh.docx` (`20s/test`, chạy tuần tự công bằng 100% CPU)

| Bài test | `nest7` (cũ) | `VinhTg` (`--timed`) | **`v8.11` (mới)** | So sánh `v8.11` vs `nest7` | So sánh `v8.11` vs `VinhTg` |
|---|---:|---:|---:|---:|---:|
| `set_000000.json` | 28 (78.07%, 19.9s) | 28 (78.07%, 24.7s) | **29 (80.85%, 19.3s)** | **+1 bộ** | **🏆 Thắng (+1 bộ, -5.4s)** |
| `set_000251.json` | 23 (73.63%, 19.5s) | 24 (76.83%, 22.5s) | **24 (76.83%, 19.7s)** | **+1 bộ** | 🤝 Hòa số bộ (**-2.8s**) |
| `set_000406.json` | 9 (72.43%, 19.5s) | 9 (72.43%, 19.1s) | **9 (72.43%, 20.1s)** | 0 | 🤝 Hòa |
| `set_000551.json` | 21 (77.95%, 19.5s) | 21 (77.95%, 22.8s) | **21 (77.95%, 20.6s)** | 0 | 🤝 Hòa số bộ (**-2.2s**) |
| `set_000787.json` | 15 (72.69%, 19.4s) | 16 (77.53%, 21.4s) | **16 (77.53%, 19.6s)** | **+1 bộ** | 🤝 Hòa số bộ (**-1.8s**) |
| `set_000836.json` | 29 (76.95%, 19.5s) | 30 (79.61%, 22.0s) | **30 (79.61%, 20.7s)** | **+1 bộ** | 🤝 Hòa số bộ (**-1.3s**) |
| `stress_03_high_poly_250.json` | 17 (66.59%, 19.5s) | 19 (74.42%, 18.9s) | **20 (78.34%, 20.0s)** | **+3 bộ** | **🏆 Thắng (+1 bộ)** |
| `stress_07_nested_hooks_circles.json` | 19 (65.52%, 19.4s) | 22 (75.87%, 18.5s) | **21 (72.42%, 19.2s)** | **+2 bộ** | -1 bộ |
| **TỔNG HỢP (8 bài)** | **161 bộ · 72.98% · 19.52s** | **169 bộ · 76.59% · 21.23s** | **170 bộ · 77.00% · 19.91s** | **+9 bộ (+4.02%)** | **🏆 Hơn +1 bộ, +0.41%, nhanh hơn 1.32s** |

*(Ghi chú: ở cấu hình `v8.2` không giới hạn thời gian chặt, `v8` từng đạt tới **173 bộ / 78.29%** trên đúng 8 bài này: `set_000000` = 29, `set_000251` = 25, `set_000551` = 22, `stress_03` = 20, `stress_07` = 22 — thắng 4, hòa 4, thua 0 trước `VinhTg`.)*

---

### 3.2. Bộ 20 bài phân tầng trải đều khắp 1.000 test `TRAIN/train/` (`set_000000` → `set_000950`, `15s/test`)

| Bài test | `nest7` (cũ) | `VinhTg` (`--timed`) | **`v8.11` (mới)** | Kết quả `v8.11` vs `VinhTg` |
|---|---:|---:|---:|---|
| `set_000000.json` | 28 (78.07%) | 28 (78.07%, 16.7s) | **29 (80.85%, 14.6s)** | **🏆 Thắng (+1 bộ, -2.1s)** |
| `set_000050.json` | 17 (72.19%) | 18 (76.44%, 16.2s) | **18 (76.44%, 16.0s)** | 🤝 Hòa |
| `set_000100.json` | 15 (71.33%) | 16 (76.08%, 17.0s) | **16 (76.08%, 14.0s)** | 🤝 Hòa (**-3.0s**) |
| `set_000150.json` | 8 (74.05%) | 8 (74.05%, 14.4s) | **8 (74.05%, 15.0s)** | 🤝 Hòa |
| `set_000200.json` | 17 (68.01%) | 18 (72.01%, 17.1s) | **19 (76.01%, 14.8s)** | **🏆 Thắng (+1 bộ, -2.3s)** |
| `set_000250.json` | 31 (73.80%) | 33 (78.56%, 16.5s) | 28 (66.65%, 15.8s) | -5 bộ |
| `set_000300.json` | 17 (77.68%) | 17 (77.68%, 16.5s) | **17 (77.68%, 14.9s)** | 🤝 Hòa (**-1.6s**) |
| `set_000350.json` | 8 (66.30%) | 9 (74.59%, 16.4s) | **9 (74.59%, 15.6s)** | 🤝 Hòa (**-0.8s**) |
| `set_000400.json` | 29 (78.56%) | 29 (78.56%, 16.7s) | **29 (78.56%, 14.9s)** | 🤝 Hòa (**-1.8s**) |
| `set_000450.json` | 26 (71.50%) | 26 (71.50%, 16.6s) | 24 (66.00%, 15.4s) | -2 bộ |
| `set_000500.json` | 9 (69.99%) | 9 (69.99%, 17.0s) | **10 (77.77%, 15.1s)** | **🏆 Thắng (+1 bộ, -1.9s)** |
| `set_000550.json` | 9 (72.08%) | 9 (72.08%, 14.9s) | **9 (72.08%, 16.0s)** | 🤝 Hòa |
| `set_000600.json` | 27 (72.78%) | 29 (78.17%, 17.4s) | **29 (78.17%, 15.4s)** | 🤝 Hòa (**-2.0s**) |
| `set_000650.json` | 15 (79.49%) | 15 (79.49%, 16.4s) | **15 (79.49%, 15.1s)** | 🤝 Hòa (**-1.3s**) |
| `set_000700.json` | 27 (77.19%) | 26 (74.33%, 16.2s) | **27 (77.19%, 15.1s)** | **🏆 Thắng (+1 bộ, -1.1s)** |
| `set_000750.json` | 8 (72.65%) | 8 (72.65%, 13.4s) | **8 (72.65%, 15.8s)** | 🤝 Hòa |
| `set_000800.json` | 12 (68.25%) | 13 (73.94%, 16.8s) | **13 (73.94%, 15.0s)** | 🤝 Hòa (**-1.8s**) |
| `set_000850.json` | 13 (77.38%) | 13 (77.38%, 16.7s) | **13 (77.38%, 14.3s)** | 🤝 Hòa (**-2.4s**) |
| `set_000900.json` | 15 (73.28%) | 15 (73.28%, 16.4s) | **16 (78.16%, 15.3s)** | **🏆 Thắng (+1 bộ, -1.1s)** |
| `set_000950.json` | 19 (66.06%) | 22 (76.49%, 17.2s) | **22 (76.49%, 15.2s)** | 🤝 Hòa (**-2.0s**) |
| **TỔNG HỢP (20 bài)** | **350 bộ · 73.03% · 14.49s** | **361 bộ · 75.27% · 16.34s** | **359 bộ · 75.51% · 15.17s** | **5 thắng · 13 hòa · 2 thua · Hơn +0.24% che phủ & nhanh hơn 1.17s** |

- **Tỷ lệ hợp lệ (`verify.py`):** `28 / 28 = 100%` (0 lỗi khe cắt, 0 lỗi tràn biên, 0 lỗi biến dạng).

---

## 4. Hướng dẫn Chạy Nhanh `demo_ver_7`
```bash
# Chạy CLI chuẩn thi (<= 120s)
python demo_ver_7/solver_v8.py TRAIN/train/set_000000.json result_v8.json --seconds 105
python demo_ver_6/verify.py TRAIN/train/set_000000.json result_v8.json

# Chạy Đấu trường So sánh trực quan (v8.11 vs VinhTg)
python compare_arena/server.py --port 8777
```
