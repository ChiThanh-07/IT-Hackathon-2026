# IT Hackathon 2026 — Tối ưu hóa Xếp hình Bất quy tắc 2D (2D Irregular Nesting)

Kho lưu trữ mã nguồn, tập dữ liệu kiểm thử, tài liệu nghiên cứu và giao diện web demo cho bài toán **tối ưu cắt vải / xếp rập bất quy tắc 2D** (tối đa hóa số bộ hoàn chỉnh $n$ và tối thiểu hóa phần vải thừa $WA$ trên tấm vải $L \times W$ trong giới hạn $\le 120\text{ s}$).

## 1. Cấu trúc thư mục

| Thư mục / Tệp | Mô tả |
|---|---|
| `Demo_ver_5/` | **Phiên bản thuật toán mới nhất (`nest6.cpp`)** kèm bộ benchmark (`bench.py`, `dev.txt`, `hold.txt`, `quick.txt`) và kết quả CSV |
| `Demo_ver_4/` | Bản hợp nhất `nest5.cpp` (đã đồng bộ từ `nest6.cpp`), solver CUDA `nest_gpu.cu`, checker `verify.py`, bộ chuyển đổi `conv.py` |
| `demover2_update/` | **Giao diện Web Demo cục bộ** (`server.py`, `demo.html`, `demo.js`, `engine.js`) hỗ trợ chạy đơn luồng/đa luồng và đánh giá lô 10 test ngẫu nhiên |
| `Demo_ver_3/`, `Demo_ver_2/`, `Demo model/` | Các phiên bản mô hình tiền nhiệm (`nest4.cpp`, `nest.cpp`, mô hình RL/prototype ban đầu) để đối chiếu tiến hóa |
| `train/` | **1.000 bộ test chuẩn** (`set_000000.json` – `set_000999.json`) |
| `Test_100/` | **200 bộ test mở rộng** (`test_001.json` – `test_200.json`) gồm hình tròn, hình sao lõm sâu, đa giác cong 3–256 đỉnh |
| `stress_tests/` | **11 bộ test kiểm tra áp lực** (nhiều hình tròn, đa giác cực đại 256 đỉnh, mảnh siêu nhỏ) |
| `docs/algorithm_comparison.tex` | Tài liệu LaTeX mô tả chi tiết thuật toán **trước cải tiến** và **sau cải tiến** |
| `RESEARCH.md` | Tổng hợp tài liệu tham khảo (21 bài báo đa lĩnh vực) và kiến trúc kết hợp kỹ thuật |

## 2. Quy ước bài toán & Kiểm tra hợp lệ (`verify.py`)

- Tấm vải chữ nhật đóng $[0, L] \times [0, W]$, góc quay dương ngược chiều kim đồng hồ, **chỉ phép dời + xoay cứng** (không lật gương, không co giãn).
- Khoảng cách Euclid tối thiểu giữa mọi cặp mảnh bất kỳ (kể cả cùng bộ) phải thỏa $d \ge g = 1\text{ mm}$ (sai số Checker $\varepsilon = 10^{-6}\text{ mm}$).
- Chỉ tính các bộ (`set_id`) có **đủ mọi loại mảnh** với đúng `quantity`.
- Thời gian thực thi mỗi test phải $\le 120\text{ s}$.

## 3. Kết quả Benchmark thực nghiệm

### Tập `dev.txt` (100 test: 50 `train/` + 50 `Test_100/`, giới hạn `30s/test`)

| Phiên bản | Tổng số bộ ($\sum n$) | % che phủ TB | Số bài lỗi (`invalid`) | Ghi chú |
|---|---:|---:|---:|---|
| Trước cải tiến (`nest5_base`) | `1.245` | `59.17%` | `2` (`gap = 0`) | `max_elapsed = 61.3s` |
| **Cải tiến vòng 1 (`nest6` v1)** | **`1.478`** (`+233`) | **`68.45%`** (`+9.28%`) | **`0`** | Thắng `63`, Hòa `34`, Thua `3` |

### Tập `quick.txt` (30 test hỗn hợp `train/` + `Test_100/`, giới hạn `15s/test`)

| Phiên bản | Tổng số bộ ($\sum n$) | % che phủ TB | `max_elapsed` | Số bài lỗi |
|---|---:|---:|---:|---:|
| Trước cải tiến (`nest5_base`) | `407` | `57.871%` | `14.2s` | `0` |
| Cải tiến v1 (`nest6` v1) | `439` | `62.917%` | `32.2s` | `0` |
| Cải tiến v2 (`nest6` v2) | `491` | `67.823%` | `33.0s` | `0` |
| **Cải tiến v3 (`nest6` v3 — hiện tại)** | **`509`** (`+25.1%`) | **`69.529%`** (`+11.66%`) | **`14.5s`** | **`0`** |

## 4. Hướng dẫn chạy nhanh

### Chạy Web Demo (khuyến nghị)
```bash
python demover2_update/server.py --port 8766
```
Mở `http://127.0.0.1:8766/` để chạy từng test hoặc chạy **10 test ngẫu nhiên trong `train/`** kèm sơ đồ SVG và thống kê trung bình.

### Biên dịch & chạy dòng lệnh (CLI)
```bash
g++ -std=c++17 -O3 -march=native Demo_ver_4/nest5.cpp -o nest_unified
python Demo_ver_4/conv.py in train/set_000000.json input.txt
./nest_unified input.txt output.txt 105 1 100
python Demo_ver_4/conv.py out train/set_000000.json output.txt result.json
python Demo_ver_4/verify.py train/set_000000.json result.json
```
