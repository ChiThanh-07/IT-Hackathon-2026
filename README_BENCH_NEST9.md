# Kết quả Benchmark Chính thức — Thuật toán mới **Nest9.6** (`nest9/` · `<= 120s/set`)

Tài liệu này ghi nhận **kết quả Benchmark chính thức trên trọn bộ 1.000 test `BTC-Base-1000` (`TRAIN/train/set_000000.json` → `set_000999.json`)** của bộ giải mới **Nest9.6** (`nest9/solver.py` — kết hợp lõi C++17 `front` / `dense`, `parallel small-block pool`, `0/180 seam knapsack`, `wall-padding`, khai thác hốc Host–Guest và `specialize.py` cho đa giác biên phức tạp & đĩa tròn), chạy song song trên **20 máy ảo GitHub Actions `ubuntu-latest`**.

---

## 1. Cấu hình thực nghiệm & Dữ liệu kiểm chứng

- **Lượt chạy GitHub Actions:** [`ChiThanh-07/IT-Hackathon-2026` · `runs/50104311157`](https://github.com/ChiThanh-07/IT-Hackathon-2026/actions/runs/50104311157) (`Nest9.6 · train · 20 runners · 110s #4`, trạng thái: **Success**, tổng thời gian hoàn thành cả 1.000 test: **`2 giờ 54 phút 10 giây`**).
- **Commit kiểm chuẩn:** `df4a77d` (`df4a77d1303705fadcc8b93ebaa75de12f4a14db`)
- **Lệnh thực thi:** `python nest9/solver.py <input.json> <output.json> --seconds 110 --seed 1` (`NEST_FAST_ONLY=0`, `NEST_THREADS=4`, `NEST_PROFILE=auto`, khóa trần cứng bên trong `<= 114,5s` để an toàn tuyệt đối dưới giới hạn `120s` của BTC).
- **Hạ tầng:** 20 máy ảo `ubuntu-latest` song song (4 vCPU, 16 GB RAM/máy; 50 test/máy).
- **Bộ kiểm định hợp lệ:** `nest9/verify.py` (khe cắt $\ge 1{,}0000\text{ mm}$, không chồng lấn, không lật gương, nằm trọn trong $[0, 6000] \times [0, 1500]$).
- **Dữ liệu gốc 1.000 dòng tải trực tiếp từ artifact `nest96-train-final`:**
  - CSV chi tiết từng test (1.000 dòng): [`nest9/benchmark_results/train_1000/train_1000_benchmark.csv`](nest9/benchmark_results/train_1000/train_1000_benchmark.csv)
  - Tổng hợp JSON: [`nest9/benchmark_results/train_1000/train_1000_benchmark.summary.json`](nest9/benchmark_results/train_1000/train_1000_benchmark.summary.json)
  - Tóm tắt Actions: [`nest9/benchmark_results/train_1000/summary.md`](nest9/benchmark_results/train_1000/summary.md)

---

## 2. Bảng Tổng hợp Kết quả Chính thức (1.000 Test `BTC-Base-1000`)

| Chỉ số | Kết quả chính thức **Nest9.6** (1.000 test) |
|---|---|
| **Tổng số test hoàn thành** | **`1.000 / 1.000`** |
| **Tỷ lệ hợp lệ (`nest9/verify.py`)** | **`1.000 / 1.000` (`100,00%`)** — khe cắt nhỏ nhất toàn tập: **`1,00200 mm`** (`>= 1,0000 mm`) |
| **Tỷ lệ đúng hạn luật thi (`<= 120s`)** | **`1.000 / 1.000` (`100,00%`)** — **`0`** test quá giờ |
| **Tỷ lệ hoàn tất trong `<= 110s`** | **`1.000 / 1.000` (`100,00%`)** |
| **Tổng số bộ xếp được (`sum_n`)** | **`18.670` bộ** / tổng cận trên lý thuyết `22.508` = **`82,95%`** cận lý thuyết |
| **Trung bình số bộ (`avg_n`)** | **`18,670` bộ/test** (trung vị `17,0`, cao nhất `39` bộ) |
| **Trung bình % che phủ (`avg_util_pct`)** | **`80,506%`** (trung vị **`80,824%`**, `P10 = 76,706%`, `P90 = 83,923%`, thấp nhất `67,979%`, cao nhất **`88,119%`**) |
| **Trung bình diện tích vải thừa (`avg_wa`)** | **`1.754.468,70 mm²`** (trung vị `1.725.823,30 mm²`) |
| **Số bài đạt che phủ `>= 80%`** | **`599 / 1.000` (`59,9%`)** |
| **Số bài đạt che phủ `>= 79%`** | **`719 / 1.000` (`71,9%`)** |
| **Thời gian chạy TB / Tối đa (`elapsed`)** | **`102,95s` / `105,49s`** (thấp nhất `99,07s`, trung vị `102,99s`) |
| **Đối đầu trực diện với `v8` (`demo_ver_7`)** | **`378` thắng / `620` hòa / `2` giảm** (**tăng ròng `+398` bộ**) |

---

## 3. So sánh Đối đầu trên cùng 1.000 Test BTC (`<= 120s/set`)

| Chỉ số | `v8` cũ ([`README_BENCH.md`](README_BENCH.md)) | `dpvinh` ([`README_BENCH_DPVINH.md`](README_BENCH_DPVINH.md)) | **Nest9.6 mới (`nest9/`)** | Chênh lệch **Nest9.6 vs `v8`** | Chênh lệch **Nest9.6 vs `dpvinh`** |
|---|---:|---:|---:|---:|---:|
| **Hợp lệ & Đúng hạn `<= 120s`** | `1.000 / 1.000` | `1.000 / 1.000` | **`1.000 / 1.000`** | `0` | `0` |
| **Tổng số bộ (`sum_n`)** | `18.272` | `18.452` | **`18.670`** | **`+398` bộ** | **`+218` bộ** |
| **Trung bình số bộ (`avg_n`)** | `18,272` | `18,452` | **`18,670`** | **`+0,398`** | **`+0,218`** |
| **Tỷ lệ đạt cận lý thuyết (`sum_n / sum_U`)** | `81,18%` | `81,98%` | **`82,95%`** | **`+1,77%`** | **`+0,97%`** |
| **Che phủ trung bình (`avg_util_pct`)** | `78,944%` | `79,558%` | **`80,506%`** | **`+1,562%`** | **`+0,948%`** |
| **Che phủ trung vị (`P50`)** | `79,174%` | `79,642%` | **`80,824%`** | **`+1,650%`** | **`+1,182%`** |
| **Số bài đạt `>= 85%`** | `6` (`0,6%`) | `36` (`3,6%`) | **`43` (`4,3%`)** | **`+37` bài (×7,2)** | **`+7` bài** |
| **Số bài đạt `>= 80%`** | `370` (`37,0%`) | `448` (`44,8%`) | **`599` (`59,9%`)** | **`+229` bài** | **`+151` bài** |
| **Số bài đạt `>= 75%`** | `914` (`91,4%`) | `920` (`92,0%`) | **`957` (`95,7%`)** | **`+43` bài** | **`+37` bài** |
| **Vải thừa TB (`avg_wa`, mm²)** | `1.895.015,02` | `1.839.782,41` | **`1.754.468,70`** | **`-140.546,32`** | **`-85.313,71`** |
| **Thời gian TB / Tối đa** | `105,15s / 108,04s` | `97,53s / 97,56s` | **`102,95s / 105,49s`** | **`-2,20s / -2,55s`** | `+5,42s / +7,93s` |

> **Điểm nổi bật:** **Nest9.6** đã vượt mốc mục tiêu **`>= 80%`** trên toàn bộ 1.000 test chuẩn BTC (**`80,506%`**), dẫn trước `v8` **`+398` bộ** và vượt `dpvinh` **`+218` bộ**, đồng thời gần như triệt tiêu hoàn toàn hiện tượng thụt lùi so với `v8` (chỉ còn `2 / 1.000` test giảm `-1` bộ, so với `74` bài thụt lùi ở bản `nest9` sơ khai).

---

## 4. Phân bố % che phủ & Biến thiên số bộ so với `v8`

### Phân bố % che phủ (1.000 test)

| Khoảng % che phủ | Số test (`Nest9.6`) | Tỷ lệ | So với `v8` (`demo_ver_7`) |
|---|---:|---:|---:|
| **`>= 85%`** | **`43`** | `4,3%` | `+37` (từ `6`) |
| **`80% – 85%`** | **`556`** | `55,6%` | `+192` (từ `364`) |
| **`75% – 80%`** | `358` | `35,8%` | `-186` (dịch chuyển lên `>= 80%`) |
| **`70% – 75%`** | `41` | `4,1%` | `-42` (từ `83`) |
| **`< 70%`** | `2` | `0,2%` | `-1` (từ `3`) |
| **Tổng `>= 80%`** | **`599 / 1.000`** | **`59,9%`** | **`+229` bài** |
| **Tổng `>= 75%`** | **`957 / 1.000`** | **`95,7%`** | **`+43` bài** |

### Phân bố chênh lệch số bộ (`delta_n = Nest9.6 - v8`)

| Chênh lệch `delta_n` | Số test | Tỷ lệ | Ghi chú |
|---|---:|---:|---|
| **`+2` bộ** | **`22`** | `2,2%` | Bứt phá mạnh nhờ `seam knapsack` & `small-block pool` |
| **`+1` bộ** | **`356`** | `35,6%` | Cải thiện ổn định diện rộng |
| **`0` bộ (Hòa)** | `620` | `62,0%` | Giữ vững toàn bộ thành quả của `v8` |
| **`-1` bộ (Giảm)** | `2` | `0,2%` | `set_000073.json` (`20 → 19`), `set_000629.json` (`14 → 13`) |
| **Tổng ròng** | **`1.000`** | **`100%`** | **`+398` bộ** (`378` thắng / `620` hòa / `2` giảm) |

---

## 5. Top 5 bài nổi bật & Minh bạch điểm biên

### Top 5 bài có % che phủ cao nhất

| Test | Số bộ (`n / U`) | % che phủ | Tăng vs `v8` | Thời gian (s) |
|---|---:|---:|---:|---:|
| `set_000295.json` | `32 / 36` | **`88,119%`** | `+1` | `103,77` |
| `set_000409.json` | `39 / 44` | **`87,932%`** | `0` | `102,46` |
| `set_000652.json` | `39 / 44` | **`87,808%`** | **`+2`** | `103,18` |
| `set_000313.json` | `36 / 41` | **`87,555%`** | `0` | `103,06` |
| `set_000651.json` | `22 / 25` | **`87,000%`** | `+1` | `103,42` |

### Top 5 bài bứt phá lớn nhất so với `v8` (`+2` bộ)

| Test | `v8` (`n`) | **Nest9.6 (`n`)** | Chênh lệch | % che phủ (`Nest9.6`) |
|---|---:|---:|---:|---:|
| `set_000652.json` | `37` | **`39`** | **`+2`** | `87,808%` |
| `set_000895.json` | `35` | **`37`** | **`+2`** | `86,538%` |
| `set_000600.json` | `30` | **`32`** | **`+2`** | `86,253%` |
| `set_000240.json` | `34` | **`36`** | **`+2`** | `86,247%` |
| `set_000675.json` | `24` | **`26`** | **`+2`** | `85,929%` |

### 2 bài thấp nhất (`< 70%`) & 2 bài giảm `-1` bộ so với `v8`
- **2 bài `< 70%` (bị giới hạn lượng tử số bộ nhỏ `U = 7`, hòa `v8`):** `set_000659.json` (`5/7 = 67,979%`), `set_000115.json` (`5/7 = 69,622%`).
- **2 bài giảm `-1` bộ so với `v8`:** `set_000073.json` (`20 → 19`, `76,142%`), `set_000629.json` (`14 → 13`, `75,298%`).

---

## 6. Chạy Benchmark Nest9.6 trên GitHub Actions (bao gồm `BoundStress-1000` / VinhTg)

Repository hiện đã cấu hình sẵn hai workflow GitHub Actions chạy song song **20 máy ảo `ubuntu-latest` × 50 test**:

1. **Chạy 1.000 test `BoundStress-1000` (trước là `VinhTg`):**
   - Workflow: [`.github/workflows/nest9_boundstress_1000.yml`](.github/workflows/nest9_boundstress_1000.yml)
   - Vào tab **Actions** → chọn **`Nest9.6 - Benchmark 1000 BoundStress / VinhTg Tests (20 x 50 Parallel)`** → bấm **Run workflow** (mặc định `seconds = 110`, `seed = 1`).
   - Sau khi chạy xong, job gộp tự động đối chiếu trực tiếp với baseline `v8` (`demo_ver_7/benchmark_results/vinhtg_1000/vinhtg_1000_benchmark.csv`), xuất bảng phân rã theo **10 nhóm kịch bản biên (`lt_*`)** ra `$GITHUB_STEP_SUMMARY` và lưu artifact `nest96-boundstress-1000-final`.
2. **Chạy đa bộ test tùy chọn (`train`, `syn_morph`, `syn_adv`, `syn_disk`, `bound_stress`):**
   - Workflow: [`.github/workflows/nest9_train.yml`](.github/workflows/nest9_train.yml)
   - Vào tab **Actions** → chọn **`Nest9.6 - Benchmark 1000 Tests (20 x 50 Parallel)`** → chọn bộ test trong danh sách `suite` → bấm **Run workflow**.

### Chạy cục bộ một test hoặc một shard

```bash
# Biên dịch thư viện C++17 của Nest9.6
python nest9/build.py

# Chạy 1 test đơn lẻ (giới hạn 110s)
python nest9/solver.py TRAIN/train/set_000295.json out_0295.json --seconds 110 --seed 1

# Chạy 1 shard (50 test) của bộ BoundStress-1000 (VinhTg)
python nest9/benchmark.py --shard 0 --suite bound_stress --seconds 110 --seed 1
```
