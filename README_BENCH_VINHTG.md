# Kết quả Benchmark Chính thức — 1.000 Test VinhTg (`bench_vinhtg_test/train` · `<= 120s/set`)

Tài liệu này tổng hợp kết quả Benchmark chính thức của bộ giải `demo_ver_7/solver_v8.py` trên **toàn bộ 1.000 test luyện tập của VinhTg (`bench_vinhtg_test/train/`)**, chạy song song trên **10 máy ảo GitHub Actions `ubuntu-latest`** với giới hạn thời gian nghiêm ngặt `<= 120s/set`.

---

## 1. Cấu hình thực nghiệm

- **Workflow GitHub Actions:** [`.github/workflows/benchmark_vinhtg_1000.yml`](.github/workflows/benchmark_vinhtg_1000.yml)
- **Bộ giải:** `demo_ver_7/solver_v8.py` (Multi-Paradigm 2D Irregular Nesting: 2D FFT Raster NFP + C++17 `nest8` + Multi-Worker Spyrrow + Periodic Strip Tiling)
- **Checker kiểm duyệt:** `demo_ver_7/verify.py` (khe cắt $\ge 1\text{ mm}$, không lật gương, nằm trong $[0, L] \times [0, W]$)
- **Hạ tầng:** 10 máy ảo `ubuntu-latest` (4 vCPU, 16 GB RAM/máy; 100 test/máy)
- **File kết quả đầy đủ (đủ 1.000 dòng):**
  - Dữ liệu CSV gốc 1.000 dòng: [`demo_ver_7/benchmark_results/vinhtg_1000/vinhtg_1000_benchmark.csv`](demo_ver_7/benchmark_results/vinhtg_1000/vinhtg_1000_benchmark.csv)
  - File tổng hợp JSON: [`demo_ver_7/benchmark_results/vinhtg_1000/vinhtg_1000_benchmark.summary.json`](demo_ver_7/benchmark_results/vinhtg_1000/vinhtg_1000_benchmark.summary.json)

---

## 2. Bảng Tổng hợp Kết quả (1.000 Test)

| Chỉ số | Kết quả chính thức (1.000 test) |
|---|---|
| **Tổng số test hoàn thành** | **`1.000` / `1.000`** |
| **Tỷ lệ hợp lệ (`demo_ver_7/verify.py`)** | **`1.000` / `1.000` (`100,00%`)** |
| **Tỷ lệ đúng hạn (`<= 120s`)** | **`1.000` / `1.000` (`100,00%`)** — **`0`** test quá giờ |
| **Trung bình số bộ (`avg_n`)** | **`35.929` bộ/test** (tổng **`35.929`** bộ / tổng cận trên `47.161` = **`76.18%`**; trung vị `28.0`) |
| **Trung bình số bộ theo luật BTC (`valid & <=120s`)** | **`35.929` bộ/test** (tổng **`35.929`** bộ) |
| **Trung bình % che phủ (`avg_util_pct`)** | **`74,777%`** (trung vị **`76,463%`**, thấp nhất `15,931%`, cao nhất **`98,633%`**) |
| **Trung bình thời gian chạy (`avg_elapsed_s`)** | **`100,17s`** (trung vị `104,80s`, thấp nhất `1,17s`, **lớn nhất `115,50s`**) |
| **Trung bình diện tích vải thừa (`avg_wa`)** | **`2.270.056,21 mm²`** (trung vị `2.118.252,60 mm²`, thấp nhất `123.000,02 mm²`) |
| **Đối đầu trực tiếp vs `verified_sets` của VinhTg** | **Thắng `898` / Hòa `95` / Thua `7`** trên `1000` test (tỷ lệ không thua: **`99,30%`**) |

---

## 3. Kết quả chi tiết theo 10 nhóm bài VinhTg

| Nhóm bài | Số test | TB số bộ (`n`) | TB % che phủ | TB thời gian (s) | Thắng / Hòa / Thua vs `verified_sets` |
|---|---:|---:|---:|---:|:---:|
| `lt_dinh_thang_hang` | `100` | `89,64` | **`93,14%`** | `103,36` | `100` / `0` / `0` |
| `lt_rap_trai_phai` | `100` | `36,46` | **`86,84%`** | `105,02` | `100` / `0` / `0` |
| `lt_rang_long` | `100` | `28,18` | **`85,79%`** | `105,01` | `100` / `0` / `0` |
| `lt_xoay_cheo` | `100` | `21,29` | **`84,89%`** | `59,64` | `50` / `43` / `7` |
| `lt_luoi_tron` | `100` | `13,14` | **`77,69%`** | `104,75` | `96` / `4` / `0` |
| `lt_nhieu_loai` | `100` | `42,54` | **`75,42%`** | `105,97` | `100` / `0` / `0` |
| `lt_bien_nhieu_dinh` | `100` | `47,89` | **`71,21%`** | `104,73` | `100` / `0` / `0` |
| `lt_tron_trong_rap_L` | `100` | `58,17` | **`68,97%`** | `104,83` | `100` / `0` / `0` |
| `lt_tron_khe_1mm` | `100` | `3,03` | **`61,36%`** | `104,80` | `52` / `48` / `0` |
| `lt_chenh_kich_thuoc` | `100` | `18,95` | **`42,45%`** | `103,61` | `100` / `0` / `0` |

---

## 4. Phân bố % che phủ trên 1.000 test

| Khoảng % che phủ | Số test | Tỷ lệ |
|---|---:|---:|
| **`>= 85%`** | `284` | `28,4%` |
| **`80% – 85%`** | `103` | `10,3%` |
| **`75% – 80%`** | `184` | `18,4%` |
| **`70% – 75%`** | `159` | `15,9%` |
| **`60% – 70%`** | `108` | `10,8%` |
| **`< 60%`** | `162` | `16,2%` |
| **Tổng `>= 75%`** | **`571 / 1000`** | **`57,1%`** |
| **Tổng `>= 80%`** | **`387 / 1000`** | **`38,7%`** |

---

## 5. Top 5 bài có % che phủ cao nhất

| Test | Số bộ (`n / U`) | % che phủ | Thời gian (s) |
|---|---:|---:|---:|
| `lt_xoay_cheo_006.json` | `2 / 2` | **`98,633%`** | `2,67` |
| `lt_xoay_cheo_030.json` | `2 / 2` | **`98,100%`** | `1,57` |
| `lt_xoay_cheo_044.json` | `2 / 2` | **`97,700%`** | `2,82` |
| `lt_dinh_thang_hang_022.json` | `81 / 82` | **`97,637%`** | `105,22` |
| `lt_dinh_thang_hang_054.json` | `49 / 50` | **`97,445%`** | `103,70` |
