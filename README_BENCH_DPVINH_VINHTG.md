# Kết quả Benchmark Chính thức — `dpvinh` trên 1.000 Test VinhTg (`bench_vinhtg_test/train` · `<= 120s/set`)

Tài liệu này tổng hợp kết quả Benchmark chính thức của bộ giải C++17 `build/nest` (`dpvinh30092005/ithackathon2026-fabric-nesting`) trên **toàn bộ 1.000 test luyện tập của VinhTg (`bench_vinhtg_test/train/`)**, chạy song song trên **20 máy ảo GitHub Actions `ubuntu-latest`** với giới hạn `<= 120s/set`.

---

## 1. Cấu hình thực nghiệm

- **Lượt chạy GitHub Actions:** `ChiThanh-07/xep-hinh-hoc` (`runs/49505780247`, tổng thời gian hoàn thành cả 1.000 test: **`1 giờ 22 phút 41 giây`**)
- **Tham số bộ giải:** `build/nest <input.json> <output.json> --time 100 --seed 1 --threads 4`
- **Checker kiểm duyệt:** `tools/checker.py` (khe cắt $\ge 1\text{ mm}$, không lật gương, nằm trong $[0, L] \times [0, W]$)
- **Hạ tầng:** 20 máy ảo `ubuntu-latest` (4 vCPU, 16 GB RAM/máy; 50 test/máy)
- **File kết quả đầy đủ (đủ 1.000 dòng):**
  - Dữ liệu CSV gốc 1.000 dòng: [`demo_ver_7/benchmark_results/dpvinh_vinhtg_1000/dpvinh_vinhtg_1000_benchmark.csv`](demo_ver_7/benchmark_results/dpvinh_vinhtg_1000/dpvinh_vinhtg_1000_benchmark.csv)
  - File tổng hợp JSON: [`demo_ver_7/benchmark_results/dpvinh_vinhtg_1000/dpvinh_vinhtg_1000_benchmark.summary.json`](demo_ver_7/benchmark_results/dpvinh_vinhtg_1000/dpvinh_vinhtg_1000_benchmark.summary.json)

---

## 2. Bảng Tổng hợp Kết quả (1.000 Test VinhTg)

| Chỉ số | `dpvinh` (`build/nest`) | `demo_ver_7/solver_v8.py` (Bạn) | Chênh lệch (Bạn vs `dpvinh`) |
|---|---:|---:|---:|
| **Tổng số test hoàn thành** | **`1.000 / 1.000`** | **`1.000 / 1.000`** | `0` |
| **Tỷ lệ hợp lệ** | **`1000 / 1000` (`100,00%`)** | **`1.000 / 1.000` (`100,00%`)** | `0` |
| **Tỷ lệ đúng hạn (`<= 120s`)** | **`1000 / 1000` (`100,00%`)** | **`1.000 / 1.000` (`100,00%`)** | `0` |
| **Trung bình % che phủ (`avg_util_pct`)** | **`68,806%`** (trung vị `77,824%`) | **`74,777%`** | **`+5,972%`** |
| **Trung bình số bộ (`avg_n`)** | **`37,067`** (tổng `37.067`) | **`35,929`** | `-1,138` |
| **Trung bình thời gian chạy (`avg_elapsed_s`)** | **`85,90s`** (max `97,56s`) | **`100,17s`** (max `115,50s`) | `+14,27s` |
| **Trung bình diện tích vải thừa (`avg_wa`)** | **`2.807.496,04 mm²`** | **`2.270.111,01 mm²`** | **`-537.385,03 mm²`** |
| **Đối đầu trực tiếp vs `verified_sets` (VinhTg)** | Thắng `878` / Hòa `22` / Thua `100` | **Thắng `898` / Hòa `95` / Thua `7`** | — |
| **Đối đầu trực tiếp Bạn vs `dpvinh` (1.000 test)** | — | **Bạn thắng `219` / Hòa `331` / `dpvinh` thắng `450`** | **`-231` trận** |

---

## 3. Kết quả chi tiết theo 10 nhóm bài VinhTg

| Nhóm bài | Số test | `dpvinh` TB `n` | `dpvinh` TB % che phủ | Bạn (`v8`) TB % che phủ | Chênh lệch (Bạn - `dpvinh`) | `dpvinh` W/T/L vs `verified_sets` |
|---|---:|---:|---:|---:|---:|:---:|
| `lt_dinh_thang_hang` | `100` | `94,32` | `95,86%` | **`93,14%`** | **`-2,72%`** | `100` / `0` / `0` |
| `lt_rap_trai_phai` | `100` | `36,68` | `87,02%` | **`86,84%`** | **`-0,18%`** | `100` / `0` / `0` |
| `lt_rang_long` | `100` | `28,35` | `86,01%` | **`85,79%`** | **`-0,22%`** | `100` / `0` / `0` |
| `lt_nhieu_loai` | `100` | `44,89` | `79,23%` | **`75,42%`** | **`-3,81%`** | `100` / `0` / `0` |
| `lt_luoi_tron` | `100` | `13,21` | `77,31%` | **`77,69%`** | **`+0,38%`** | `94` / `6` / `0` |
| `lt_bien_nhieu_dinh` | `100` | `51,05` | `75,85%` | **`71,21%`** | **`-4,64%`** | `100` / `0` / `0` |
| `lt_tron_trong_rap_L` | `100` | `59,76` | `69,67%` | **`68,97%`** | **`-0,70%`** | `100` / `0` / `0` |
| `lt_xoay_cheo` | `100` | `21,94` | `44,60%` | **`84,89%`** | **`+40,29%`** | `50` / `0` / `50` |
| `lt_chenh_kich_thuoc` | `100` | `18,67` | `41,43%` | **`42,45%`** | **`+1,02%`** | `100` / `0` / `0` |
| `lt_tron_khe_1mm` | `100` | `1,80` | `31,07%` | **`61,36%`** | **`+30,30%`** | `34` / `16` / `50` |

---

## 4. Phân bố % che phủ của `dpvinh` trên 1.000 test VinhTg

| Khoảng % che phủ | Số test | Tỷ lệ |
|---|---:|---:|
| **`>= 85%`** | `284` | `28,4%` |
| **`80% – 85%`** | `127` | `12,7%` |
| **`75% – 80%`** | `210` | `21,0%` |
| **`70% – 75%`** | `83` | `8,3%` |
| **`60% – 70%`** | `62` | `6,2%` |
| **`< 60%`** | `234` | `23,4%` |
| **Tổng `>= 75%`** | **`621 / 1000`** | **`62,1%`** |
| **Tổng `>= 80%`** | **`411 / 1000`** | **`41,1%`** |

---

## 5. Top 5 bài có % che phủ cao nhất (`dpvinh`)

| Test | Số bộ (`n / U`) | % che phủ | Thời gian (s) |
|---|---:|---:|---:|
| `lt_dinh_thang_hang_020.json` | `71 / 72` | **`98,214%`** | `3,22` |
| `lt_dinh_thang_hang_061.json` | `52 / 53` | **`98,046%`** | `0,57` |
| `lt_dinh_thang_hang_042.json` | `152 / 155` | **`98,010%`** | `2,68` |
| `lt_dinh_thang_hang_040.json` | `49 / 50` | **`98,000%`** | `33,83` |
| `lt_dinh_thang_hang_082.json` | `60 / 61` | **`97,962%`** | `0,11` |
