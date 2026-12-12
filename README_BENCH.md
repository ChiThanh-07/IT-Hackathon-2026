# Hướng dẫn Benchmark Mô hình (`demo_ver_7` — `v8.11` / `demo_ver_6` — `nest7.cpp`, giới hạn `<= 120s`)

Tài liệu này hướng dẫn cách chạy bộ benchmark chuẩn thi cho **mô hình mới nhất `demo_ver_7/solver_v8.py` (`--engine v8`, mặc định)** hoặc bản C++17 thuần `demo_ver_6/nest7.cpp` (`--engine nest7`) trên:
- **1.000 test chuẩn có sẵn:** `TRAIN/train/set_*.json`
- **211 test tự sinh mở rộng:** `TRAIN/Test_100/test_*.json` (200 bài: hình tròn lớn/nhỏ, đa giác 3–256 đỉnh, hình sao/lõm) và `TRAIN/stress_tests/stress_*.json` (11 bài kiểm tra áp lực cực khó).

---

## 1. Các tệp liên quan

| Tệp | Vai trò |
|---|---|
| [`bench.py`](bench.py) | Entry-point chạy nhanh ở thư mục gốc (gọi trực tiếp `demo_ver_6/benchmark_120s.py`) |
| [`demo_ver_6/benchmark_120s.py`](demo_ver_6/benchmark_120s.py) | Script benchmark chính: tự biên dịch `nest7.cpp`, chạy đa luồng, kiểm tra bằng Checker `verify.py`, hỗ trợ Resume, xuất `.csv` và `.summary.json` |
| [`demo_ver_6/bench.py`](demo_ver_6/bench.py) | Script benchmark theo file danh sách tùy chọn (`.txt`) |
| [`demo_ver_6/verify.py`](demo_ver_6/verify.py) | Checker chính xác kiểm tra khe cắt $\ge 1\text{ mm}$, nằm trong $[0, L] \times [0, W]$, bản sao cứng $\varepsilon = 10^{-6}\text{ mm}$ |

---

## 2. Yêu cầu môi trường

- Python 3.9+ với thư viện `shapely`:
  ```bash
  pip install shapely
  ```
- Trình biên dịch `g++` hỗ trợ C++17 (Linux/Colab: `g++`; Windows: MSYS2 UCRT64 `C:\msys64\ucrt64\bin\g++.exe`). Script sẽ tự biên dịch `demo_ver_6/nest7.cpp` nếu chưa có file thực thi.

---

## 3. Cách chạy Benchmark

### 3.1. Chạy trên 1.000 test `TRAIN/train/` (giới hạn `<= 120s/test`)
```bash
python bench.py --suite train --seconds 105 --workers 8
```

### 3.2. Chạy trên 211 test tự sinh (`TRAIN/Test_100/` + `TRAIN/stress_tests/`)
```bash
python bench.py --suite generated --seconds 105 --workers 8
```

### 3.3. Chạy toàn bộ 1.211 test (`train` + `Test_100` + `stress_tests`)
```bash
python bench.py --suite all --seconds 105 --workers 8
```

### 3.4. Chạy thử nhanh (ví dụ 10 test đầu, mỗi test 15 giây)
```bash
python bench.py --suite train --seconds 15 --workers 4 --limit 10
```

> **Ghi chú về `--seconds 105`:** Đặt thời gian solver `105s` để chừa biên an toàn cho chuyển đổi định dạng (`conv.py`) và kiểm tra Checker (`verify.py`), đảm bảo tổng thời gian thực tế mỗi test luôn `<= 120s` theo quy định cuộc thi.

---

## 4. Danh sách tham số dòng lệnh

| Tham số | Giá trị mặc định | Ý nghĩa |
|---|---|---|
| `--engine` | `v8` | Chọn mô hình: `v8` (`demo_ver_7/solver_v8.py` mới nhất) hoặc `nest7` (`demo_ver_6/nest7.cpp`) |
| `--suite` | `all` | Chọn tập test: `train` (1.000 test), `generated` (211 test), hoặc `all` (1.211 test) |
| `--seconds` | `105` | Thời gian chạy tối đa cho solver trên mỗi test (giây) |
| `--workers` | `min(4, cpu_count)` | Số tiến trình chạy song song |
| `--seed` | `1` | Seed ngẫu nhiên cho `nest7` |
| `--samples` | `100` | Số mẫu ứng viên $K$ mỗi lần đặt |
| `--out` | `demo_ver_6/benchmark_<suite>_<seconds>s.csv` | Đường dẫn file CSV kết quả (nếu đã tồn tại, script tự **Resume** các test chưa chạy) |
| `--limit` | `None` | Giới hạn số test chạy (dùng để kiểm tra nhanh) |

---

## 5. Các chỉ số được tính & định dạng đầu ra

Sau khi chạy xong (hoặc chạy lại trên file CSV đã có), script in bảng tổng hợp cho **TỔNG CỘNG** và từng tập (`train`, `Test_100`, `stress_tests`) với đầy đủ các chỉ số:

1. **Trung bình số bộ (`TB số bộ` / `avg_n`)** và tổng số bộ (`sum_n`)
2. **Trung bình % che phủ (`TB % che phủ` / `avg_util_pct`)**
3. **Trung bình thời gian chạy (`TB thời gian` / `avg_elapsed_s`)** và thời gian lớn nhất (`max_elapsed_s`)
4. **Trung bình diện tích vải thừa (`TB WA` / `avg_wa`)**
5. **Tỷ lệ hợp lệ (`valid`)** theo `verify.py` và tỷ lệ đạt giới hạn **`<= 120s` (`within_120s`)**

### Tệp đầu ra tự động sinh
- **File chi tiết từng test (`.csv`):** gồm các cột `suite, test, U, n, valid, within_120s, util_pct, WA, min_gap, elapsed, error`.
- **File tổng hợp (`.summary.json`):** lưu cùng tên với file CSV (ví dụ `benchmark_all_105s.summary.json`) theo cấu trúc:
  ```json
  {
    "overall": {
      "tests": 1211,
      "sum_n": 0,
      "avg_n": 0.0,
      "avg_util_pct": 0.0,
      "avg_elapsed_s": 0.0,
      "max_elapsed_s": 0.0,
      "avg_wa": 0.0,
      "valid": 1211,
      "within_120s": 1211
    },
    "by_suite": {
      "train": {},
      "Test_100": {},
      "stress_tests": {}
    }
  }
  ```

---

## 6. Kết quả Kiểm chứng Thực tế Hiện có (`demo_ver_6/nest7.cpp`, `invalid = 0`)

Các kết quả dưới đây đã được đo trực tiếp và xác thực bằng `verify.py` (lưu tại `demo_ver_6/*.csv`):

| Tập kiểm thử | Số test | Thời gian/test | Tổng bộ ($\sum n$) | TB % che phủ | `max_elapsed` | Lỗi (`invalid`) |
|---|---:|---:|---:|---:|---:|---:|
| `stress_tests/` (`v7h_stress20.csv`) | `11` | `20s` | `198–199` | `71.47–71.97%` | `19.5s` | `0` |
| `quick.txt` (`v7h_q15.csv`) | `30` | `15s` | `506` | `69.153%` | `14.5s` | `0` |
| `hold.txt` (`v7_hold15.csv`, 100 test chưa thấy) | `100` | `15s` | `1.212` | `65.280%` | `16.2s` | `0` |
