# `demo_ver_6` — Mô hình Hợp nhất Mới nhất (`nest7.cpp`)

Thư mục `demo_ver_6/` đóng gói hoàn chỉnh **phiên bản thuật toán mới nhất (`nest7.cpp`)** — 1 file C++ hợp nhất duy nhất — kèm bộ chuyển đổi `conv.py`, Checker chính xác `verify.py`, công cụ đo `bench.py`, giao diện Web Demo (`server.py`, `demo.html`, `demo.js`, `engine.js`) và tài liệu PDF LaTeX mới nhất (`IT_Hackathon_2026_Thuat_Toan.pdf`).

## 1. Kiến trúc Thuật toán trong `nest7.cpp`
- **Hình học giải tích chính xác + Spatial Hash Grid (`24 × 6`):** kiểm tra va chạm giải tích cho hình tròn và đa giác tới `256` đỉnh, đồng bộ lưới tức thì trong `compactPass()`, xác thực `allValid()` $O(N^2)$ trước khi lưu nghiệm (`0` lỗi Checker).
- **Online Reinforcement Learning — UCB1 Multi-Armed Bandit (7 cánh tay):** tự học trực tuyến chiến lược dựng hình tối ưu (`ORDER_MODE = 0, 1, 2, 3`, nhiễu thứ tự log-normal, đa dạng trọng số) theo phần thưởng $\min(1.15, L / L_{\text{used}})$.
- **Phát hiện hốc lõm & Direct $O(1)$ Host–Guest Cavity Fill:** leo đồi tìm tâm đường tròn nội tiếp cực đại (`pk.r`), tự động ghép cặp đa giác lõm với hình tròn lớn nhất vừa khít (ví dụ `Hook_220` + `Wheel_115` trong `stress_07`), kèm sửa va chạm `nudgeFreeIdx` và gieo tiếp tuyến lục giác $60^\circ$.
- **Xấp xỉ biên NFP + Frontier-Slide Probes + Vi chỉnh góc xoay:** 30% mẫu gieo sát biên mảnh lân cận, 20 mẫu chắc chắn hợp lệ trượt ép biên phải, trượt thích ứng 3 hướng (`-1,0`, `0,±1`, `-0.707,±0.707`) và vi chỉnh góc cục bộ $\pm 0.04, \pm 0.015\text{ rad}$.
- **Leo tăng dần kiểu Sparrow (`tryInsert`) + Tách đồng thời kiểu ILSQN (`continuousSep`) + GLS:** chèn tăng dần từng bộ vào khoảng trống, tách đồng thời cặp va chạm trước khi chạy Guided Local Search.

## 2. Kết quả Kiểm chứng Thực tế (`verify.py`, `invalid = 0`)
- **`stress_tests/` (11 bài khó — `20s/test`):** `sum_n = 198–199` bộ, TB che phủ **`71.47%–71.97%`** (`stress_07` tăng từ `16` lên **`19–20` bộ**), `max_elapsed = 19.5s`, `0` lỗi.
- **`quick.txt` (30 bài hỗn hợp `train/` + `Test_100/` — `15s/test`):** `sum_n = 506` bộ (**+24.3%** so với baseline `407`), TB che phủ **`69.153%`** (**+11.28%**), `max_elapsed = 14.5s`, `0` lỗi.
- **`hold.txt` (100 bài chưa từng thấy — `15s/test`):** `sum_n = 1.212` bộ, TB che phủ **`65.280%`** (`train/` 50 bài: `72.11%`; `Test_100/` 50 bài: `58.45%`), `0` lỗi.

## 3. Hướng dẫn chạy nhanh
```bash
# Chạy giao diện Web Demo (tự biên dịch nest7 nếu chưa có)
python demo_ver_6/server.py --port 8766

# Chạy benchmark chuẩn thi (<= 120s) trên 1.000 test TRAIN/train/
python demo_ver_6/benchmark_120s.py --suite train --seconds 105 --workers 8

# Chạy benchmark chuẩn thi (<= 120s) trên 211 test tự sinh (Test_100/ + stress_tests/)
python demo_ver_6/benchmark_120s.py --suite generated --seconds 105 --workers 8

# Chạy toàn bộ cả 2 tập (hỗ trợ tự Resume nếu ngắt giữa chừng)
python demo_ver_6/benchmark_120s.py --suite all --seconds 105 --workers 8
```
Mở `http://127.0.0.1:8766/` để chạy từng test hoặc chạy đánh giá lô 10 test trên `TRAIN/train/`, `TRAIN/Test_100/`, `TRAIN/stress_tests/`.
