# Hướng dẫn Benchmark Mô hình (`demo_ver_7` — `v8` / `nest8`, giới hạn `<= 120s`)

Tài liệu này hướng dẫn cách chạy bộ benchmark chuẩn thi cho mô hình mới nhất **`demo_ver_7/solver_v8.py` (`--engine v8`, mặc định)** hoặc lõi C++17 thuần **`demo_ver_7/nest8.cpp` (`--engine nest8`)** trên:
- **1.000 test chuẩn có sẵn:** `TRAIN/train/set_*.json`
- **211 test tự sinh mở rộng:** `TRAIN/Test_100/test_*.json` (200 bài) và `TRAIN/stress_tests/stress_*.json` (11 bài áp lực cao).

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
