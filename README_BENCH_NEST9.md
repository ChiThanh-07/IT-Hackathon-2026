# Kết quả Benchmark Chính thức — Bộ giải **Nest9.6** (`nest9/` · `<= 120s/ca`)

Tài liệu này tổng hợp kết quả benchmark chính thức trên trọn bộ **`1.000` ca gốc `BTC-Base-1000`** (`TRAIN/train/set_000000.json` → `set_000999.json`) của bộ giải **`Nest9.6`** (`nest9/solver.py`), thực thi song song trên **20 máy ảo GitHub Actions `ubuntu-latest`**.

---

## 1. Cấu hình thực nghiệm & Dữ liệu kiểm chứng

- **Lượt chạy GitHub Actions:** [`ChiThanh-07/IT-Hackathon-2026` · `runs/50104311157`](https://github.com/ChiThanh-07/IT-Hackathon-2026/actions/runs/50104311157) (`Nest9.6 · train · 20 runners · 110s #4`, trạng thái: **Success**, tổng thời gian hoàn thành cả `1.000` ca: **`2 giờ 54 phút 10 giây`**).
- **Commit kiểm chuẩn:** `df4a77d`
- **Lệnh thực thi:** `python nest9/solver.py <input.json> <output.json> --seconds 110 --seed 1` (`NEST_FAST_ONLY=0`, `NEST_THREADS=4`, `NEST_PROFILE=auto`, khóa trần cứng nội bộ `<= 114,5s`).
- **Hạ tầng:** `20` máy ảo `ubuntu-latest` song song (`4` vCPU, `16 GB` RAM/máy; `50` ca/máy).
- **Bộ kiểm định hợp lệ:** `nest9/verify.py` (khe cắt `>= 1,0000 mm`, không chồng lấn, không lật gương, nằm trọn trong `[0, 6000] × [0, 1500]`).
- **Dữ liệu gốc `1.000` dòng:**
  - CSV chi tiết: [`nest9/benchmark_results/train_1000/train_1000_benchmark.csv`](nest9/benchmark_results/train_1000/train_1000_benchmark.csv)
  - Tổng hợp JSON: [`nest9/benchmark_results/train_1000/train_1000_benchmark.summary.json`](nest9/benchmark_results/train_1000/train_1000_benchmark.summary.json)
  - Báo cáo Actions: [`nest9/benchmark_results/train_1000/summary.md`](nest9/benchmark_results/train_1000/summary.md)

---

## 2. Bảng Tổng hợp Kết quả Chính thức (`1.000` ca `BTC-Base-1000`)

| Chỉ số | Kết quả chính thức **Nest9.6** (`1.000` ca) |
| :--- | :--- |
| **Tổng số ca hoàn thành** | **`1.000 / 1.000`** |
| **Tỷ lệ hợp lệ (`nest9/verify.py`)** | **`1.000 / 1.000` (`100,00%`)** — khe cắt nhỏ nhất toàn tập: **`1,00200 mm`** |
| **Tỷ lệ đúng hạn luật thi (`<= 120s`)** | **`1.000 / 1.000` (`100,00%`)** — **`0`** ca quá giờ |
| **Tỷ lệ hoàn tất trong `<= 110s`** | **`1.000 / 1.000` (`100,00%`)** |
| **Tổng số bộ xếp được (`sum_n`)** | **`18.670` bộ** / tổng cận trên lý thuyết `22.508` = **`82,95%`** cận lý thuyết |
| **Trung bình số bộ (`avg_n`)** | **`18,670` bộ/ca** (trung vị `17,0`, cao nhất `39` bộ) |
| **Trung bình % che phủ (`avg_util_pct`)** | **`80,506%`** (trung vị **`80,824%`**, `P10 = 76,706%`, `P90 = 83,923%`, cao nhất **`88,119%`**) |
| **Trung bình diện tích vải thừa (`avg_wa`)** | **`1.754.468,70 mm²`** (trung vị `1.725.823,30 mm²`) |
| **Số ca đạt che phủ `>= 80%`** | **`599 / 1.000` (`59,9%`)** |
| **Số ca đạt che phủ `>= 75%`** | **`957 / 1.000` (`95,7%`)** |
| **Thời gian chạy TB / Tối đa (`elapsed`)** | **`102,95s` / `105,49s`** (thấp nhất `99,07s`, trung vị `102,99s`) |
| **Cải thiện so với phiên bản `v8` trước đó** | **`378` thắng / `620` hòa / `2` giảm** (**tăng ròng `+398` bộ**, `+1,562%` che phủ) |

---

## 3. Phân bố % che phủ & Top 5 ca nổi bật

| Khoảng % che phủ | Số ca (`Nest9.6`) | Tỷ lệ |
| :--- | :---: | :---: |
| **`>= 85%`** | **`43`** | `4,3%` |
| **`80% – 85%`** | **`556`** | `55,6%` |
| **`75% – 80%`** | `358` | `35,8%` |
| **`70% – 75%`** | `41` | `4,1%` |
| **`< 70%`** | `2` | `0,2%` |

| Top 5 ca che phủ cao nhất | Số bộ (`n / U`) | % che phủ | Thời gian (`s`) |
| :--- | :---: | :---: | :---: |
| `set_000295.json` | `32 / 36` | **`88,119%`** | `103,77` |
| `set_000409.json` | `39 / 44` | **`87,932%`** | `102,46` |
| `set_000652.json` | `39 / 44` | **`87,808%`** | `103,18` |
| `set_000313.json` | `36 / 41` | **`87,555%`** | `103,06` |
| `set_000651.json` | `22 / 25` | **`87,000%`** | `103,42` |

---

## 4. Hướng dẫn chạy Benchmark mở rộng trên `NestBench-4100`

Xem chi tiết cấu trúc `4.100` ca kiểm thử và lệnh chạy từng phân tập (`syn_morph`, `syn_adv`, `syn_disk`, `bound_stress`) tại **[`NestBench-4100/README_BENCH_NESTBENCH.md`](NestBench-4100/README_BENCH_NESTBENCH.md)**.
