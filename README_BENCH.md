# Hướng dẫn & Kết quả Benchmark Mô hình (`demo_ver_7` — `v8.12` / `nest8`, giới hạn `<= 120s`)

Tài liệu này ghi nhận **kết quả Benchmark chính thức trên trọn bộ 1.000 test `TRAIN/train/` của BTC** (chạy song song 20 máy `ubuntu-latest` qua GitHub Actions, giới hạn `120s/set`, khóa trần cứng `<= 114.5s`) và hướng dẫn tự tái lập benchmark trên:
- **1.000 test chuẩn có sẵn:** `TRAIN/train/set_*.json`
- **211 test tự sinh mở rộng:** `TRAIN/Test_100/test_*.json` (200 bài) và `TRAIN/stress_tests/stress_*.json` (11 bài áp lực cao).

---

## 0. Kết quả Benchmark Chính thức — 1.000 Test `TRAIN/train/` (`<= 120s/set`)

- **Cấu hình chạy:** `demo_ver_7/solver_v8.py` (`--engine v8 --seconds 120 --workers 1 --seed 1`) trên **20 máy ảo `ubuntu-latest` song song** (4 vCPU, 16 GB RAM/máy), tổng thời gian thực thi toàn bộ 1.000 test: **`1 giờ 28 phút 52 giây`**.
- **Dữ liệu chi tiết từng test (1.000 dòng):** [`demo_ver_7/benchmark_results/train_1000_benchmark.csv`](demo_ver_7/benchmark_results/train_1000_benchmark.csv) và [`train_1000_benchmark.summary.json`](demo_ver_7/benchmark_results/train_1000_benchmark.summary.json).

| Chỉ số | Kết quả chính thức (1.000 test) |
|---|---|
| **Tổng số test hoàn thành** | **`1.000 / 1.000`** |
| **Tỷ lệ hợp lệ (`demo_ver_7/verify.py`)** | **`1.000 / 1.000` (`100,00%`)** — khe cắt nhỏ nhất toàn tập: **`1,00530 mm`** (`>= 1,0000 mm`) |
| **Tỷ lệ đúng hạn (`<= 120s`)** | **`1.000 / 1.000` (`100,00%`)** — **`0`** test quá giờ |
| **Trung bình số bộ (`avg_n`)** | **`18,272` bộ/test** (tổng **`18.272`** bộ / tổng cận trên `22.508` = **`81,18%`** cận lý thuyết; trung vị `17,0`) |
| **Trung bình số bộ theo luật BTC (`valid & <=120s`)** | **`18,272` bộ/test** (tổng **`18.272`** bộ) |
| **Trung bình % che phủ (`avg_util_pct`)** | **`78,944%`** (trung vị **`79,174%`**, thấp nhất `67,979%`, cao nhất **`87,932%`**) |
| **Trung bình thời gian chạy (`avg_elapsed_s`)** | **`105,145s`** (trung vị `105,20s`, thấp nhất `101,69s`, **lớn nhất `108,04s`**) |
| **Trung bình diện tích vải thừa (`avg_wa`)** | **`1.895.015,02 mm²`** (trung vị `1.874.394,60 mm²`) |

### Phân bố % che phủ trên 1.000 test
| Khoảng % che phủ | Số test | Tỷ lệ |
|---|---:|---:|
| **`>= 85%`** | `6` | `0,6%` |
| **`80% – 85%`** | `364` | `36,4%` |
| **`75% – 80%`** | `544` | `54,4%` |
| **`70% – 75%`** | `83` | `8,3%` |
| **`< 70%`** | `3` | `0,3%` |
| **Tổng `>= 75%`** | **`914 / 1.000`** | **`91,4%`** |

### Top 5 bài có % che phủ cao nhất
| Test | Số bộ (`n / U`) | % che phủ | Thời gian |
|---|---:|---:|---:|
| `set_000409.json` | `39 / 44` | **`87,932%`** | `106,46s` |
| `set_000313.json` | `36 / 41` | **`87,555%`** | `104,47s` |
| `set_000707.json` | `35 / 40` | **`86,987%`** | `104,43s` |
| `set_000802.json` | `18 / 20` | **`86,066%`** | `105,34s` |
| `set_000295.json` | `31 / 36` | **`85,365%`** | `104,94s` |

---

## 1. Các tệp liên quan

| Tệp | Vai trò |
|---|---|
| [`bench.py`](bench.py) | Entry-point chạy nhanh ở thư mục gốc (gọi trực tiếp `demo_ver_7/benchmark_120s.py`) |
| [`demo_ver_7/benchmark_120s.py`](demo_ver_7/benchmark_120s.py) | Script benchmark chính: tự biên dịch `nest8.cpp`, chạy đa luồng, kiểm tra bằng Checker `demo_ver_7/verify.py`, hỗ trợ Resume, xuất `.csv` và `.summary.json` |
| [`demo_ver_7/verify.py`](demo_ver_7/verify.py) | Checker chính xác kiểm tra khe cắt $\ge 1\text{ mm}$, nằm trong $[0, L] \times [0, W]$, bản sao cứng $\varepsilon = 10^{-6}\text{ mm}$ |

---

## 2. Yêu cầu môi trường
```bash
pip install -r demo_ver_7/requirements.txt
```
*(Có sẵn `g++` C++17 để tự biên dịch lõi `demo_ver_7/nest8.cpp` nếu chưa có file thực thi.)*

---

## 3. Cách chạy Benchmark

```bash
# Chạy trên 1.000 test TRAIN/train/ (khóa trần cứng <= 115s/test)
python bench.py --suite train --seconds 110 --workers 2

# Chạy trên 211 test tự sinh (TRAIN/Test_100/ + TRAIN/stress_tests/)
python bench.py --suite generated --seconds 110 --workers 2

# Chạy toàn bộ 1.211 test (hỗ trợ tự Resume nếu ngắt giữa chừng)
python bench.py --suite all --seconds 110 --workers 2

# Chạy thử nhanh 10 test đầu (mỗi test 20 giây)
python bench.py --suite train --seconds 20 --workers 2 --limit 10
```

---

## 4. Các chỉ số được tính & tự động xuất
Sau khi chạy xong, script in bảng tổng hợp cho **TỔNG CỘNG** và từng tập (`train`, `Test_100`, `stress_tests`) đồng thời lưu file **`<tên_csv>.summary.json`**:
1. **Trung bình số bộ (`TB số bộ` / `avg_n`)** và tổng số bộ (`sum_n`)
2. **Trung bình % che phủ (`TB % che phủ` / `avg_util_pct`)**
3. **Trung bình thời gian chạy (`TB thời gian` / `avg_elapsed_s`)** và thời gian lớn nhất (`max_elapsed_s`)
4. **Trung bình diện tích vải thừa (`TB WA` / `avg_wa`)**
5. **Tỷ lệ hợp lệ (`valid`)** theo `verify.py` và tỷ lệ đạt giới hạn **`<= 120s` (`within_120s`)**
