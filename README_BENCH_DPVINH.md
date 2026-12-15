# Kết quả Benchmark Chính thức — 1.000 Test `train/` (`xep-hinh-hoc` · `<= 120s/set`)

Tài liệu này tổng hợp kết quả Benchmark chính thức trên **toàn bộ 1.000 test `train/set_000000.json` → `set_000999.json`** của bộ giải C++17 `build/nest` (NFP Bottom-Left-Fill Portfolio + Strip-Shrink + Guided Local Search), chạy song song trên **20 máy ảo GitHub Actions `ubuntu-latest`**.

---

## 1. Cấu hình thực nghiệm

- **Lượt chạy GitHub Actions:** `ChiThanh-07/xep-hinh-hoc` (`runs/49069933422`, tổng thời gian hoàn thành cả 1.000 test: **`1 giờ 22 phút 48 giây`**)
- **Tham số bộ giải:** `build/nest <input.json> <output.json> --time 100 --seed 1 --threads 4`
- **Checker kiểm duyệt:** `tools/checker.py` (khe cắt $\ge 1\text{ mm}$, không lật gương, nằm trong $[0, L] \times [0, W]$)
- **Hạ tầng:** 20 máy ảo `ubuntu-latest` (4 vCPU, 16 GB RAM/máy; 50 test/máy)
- **File kết quả đầy đủ (đủ 1.000 dòng):**
  - Excel định dạng bảng hoàn chỉnh: [`benchmark_dpvinh_1000.xlsx`](benchmark_dpvinh_1000.xlsx)
  - Dữ liệu CSV gốc 1.000 dòng: [`benchmark_results_1000/train_1000_benchmark.csv`](benchmark_results_1000/train_1000_benchmark.csv)
  - File tổng hợp JSON: [`benchmark_results_1000/train_1000_benchmark.summary.json`](benchmark_results_1000/train_1000_benchmark.summary.json)

---

## 2. Bảng Tổng hợp Kết quả (1.000 Test)

| Chỉ số | Kết quả chính thức (1.000 test) |
|---|---|
| **Tổng số test hoàn thành** | **`1.000 / 1.000`** |
| **Tỷ lệ hợp lệ (`tools/checker.py`)** | **`1.000 / 1.000` (`100,00%`)** |
| **Tỷ lệ đúng hạn (`<= 120s`)** | **`1.000 / 1.000` (`100,00%`)** — **`0`** test quá giờ |
| **Trung bình số bộ (`avg_n`)** | **`18,452` bộ/test** (tổng **`18.452`** bộ / tổng cận trên `22.508` = **`81,98%`**; trung vị `17,0`) |
| **Trung bình số bộ theo luật BTC (`valid & <=120s`)** | **`18,452` bộ/test** (tổng **`18.452`** bộ) |
| **Trung bình % che phủ (`avg_util_pct`)** | **`79,558%`** (trung vị **`79,642%`**, thấp nhất `67,979%`, cao nhất **`89,473%`**) |
| **Trung bình thời gian chạy (`avg_elapsed_s`)** | **`97,53s`** (trung vị `97,53s`, thấp nhất `97,50s`, **lớn nhất `97,56s`**) |
| **Trung bình diện tích vải thừa (`avg_wa`)** | **`1.839.782,41 mm²`** (trung vị `1.832.195,54 mm²`, thấp nhất `947.464,06 mm²`) |

---

## 3. Phân bố % che phủ trên 1.000 test

| Khoảng % che phủ | Số test | Tỷ lệ |
|---|---:|---:|
| **`>= 85%`** | `36` | `3,6%` |
| **`80% – 85%`** | `412` | `41,2%` |
| **`75% – 80%`** | `472` | `47,2%` |
| **`70% – 75%`** | `77` | `7,7%` |
| **`< 70%`** | `3` | `0,3%` |
| **Tổng `>= 75%`** | **`920 / 1.000`** | **`92,0%`** |
| **Tổng `>= 80%`** | **`448 / 1.000`** | **`44,8%`** |

---

## 4. Top 5 bài có % che phủ cao nhất

| Test | Số bộ (`n / U`) | % che phủ | Thời gian (s) |
|---|---:|---:|---:|
| `set_000707.json` | `36 / 40` | **`89,473%`** | `97,55` |
| `set_000130.json` | `38 / 42` | **`88,613%`** | `97,52` |
| `set_000295.json` | `32 / 36` | **`88,119%`** | `97,53` |
| `set_000409.json` | `39 / 44` | **`87,932%`** | `97,53` |
| `set_000957.json` | `29 / 33` | **`87,844%`** | `97,55` |

---

## 5. Cách tự xuất lại file Excel từ CSV

```powershell
python export_excel.py --csv benchmark_results_1000/train_1000_benchmark.csv --out benchmark_dpvinh_1000.xlsx
```
