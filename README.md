# IT Hackathon 2026 — Tối ưu hóa Xếp hình Bất quy tắc 2D (2D Irregular Nesting)

Kho lưu trữ hoàn chỉnh mã nguồn mô hình mới nhất (`demo_ver_7`), tập dữ liệu huấn luyện/kiểm thử (`TRAIN/`), tài liệu LaTeX/PDF (`docs/`), báo cáo nghiên cứu khoa học (`RESEARCH.md`) và giao diện Web Demo cho bài toán **tối ưu cắt vải bất quy tắc 2D** (tối đa hóa số bộ hoàn chỉnh $n$ và tối thiểu hóa phần vải thừa $WA$ trên tấm vải cố định $L \times W$ trong giới hạn $\le 120\text{ s}$).

---

## 1. Cấu trúc Thư mục Dự án

| Thư mục / Tệp | Nội dung chính |
|---|---|
| **[`demo_ver_7/`](demo_ver_7/)** | **Gói mô hình mới nhất độc lập hoàn toàn (`v8`: `solver_v8.py` + `nest8.cpp`)** — gồm bộ tối ưu đa ngành 4 luồng, lõi C++17 `nest8.cpp`, Web Demo (`server.py`, `demo.html`, `demo.js`, `engine.js`), Checker `verify.py`, `conv.py`, `benchmark_120s.py`, `requirements.txt` và tài liệu LaTeX `thuat_toan_v8.tex` |
| **[`bench.py`](bench.py)** & **[`README_BENCH.md`](README_BENCH.md)** | Bộ công cụ & hướng dẫn chạy **Benchmark chuẩn thi (`<= 120s`, khóa trần cứng `<= 115s`)** dùng `demo_ver_7` (`--engine v8\|nest8`), tính **TB số bộ**, **TB thời gian chạy**, **TB % che phủ**, **TB WA** trên 1.000 test `TRAIN/train/` và 211 test tự sinh |
| **[`TRAIN/`](TRAIN/)** | **Toàn bộ tập dữ liệu kiểm thử** gom về 1 thư mục duy nhất gồm:<br>• `TRAIN/train/` (`1.000` đề chuẩn)<br>• `TRAIN/Test_100/` (`200` đề mở rộng hình tròn, sao, đa giác 3–256 đỉnh)<br>• `TRAIN/stress_tests/` (`11` bài kiểm tra áp lực cực khó) |
| **[`docs/`](docs/)** | Tài liệu LaTeX & PDF mới nhất: `bao_cao_thuat_toan_day_du.tex`, `IT_Hackathon_2026_Thuat_Toan.pdf`, `algorithm_overleaf.tex`, `algorithm_comparison.tex` |
| **[`IMPROVEMENT_LOG.md`](IMPROVEMENT_LOG.md)** | Giải pháp cải thiện mô hình và giao diện demo qua từng vòng cải tiến |
| **[`RESEARCH.md`](RESEARCH.md)** | Tổng hợp các lớp kỹ thuật kết hợp & 21 bài báo khoa học tham khảo đa lĩnh vực |

---

## 2. Kiến trúc Mô hình Mới nhất (`demo_ver_7`)

`demo_ver_7` là gói độc lập hoàn chỉnh kết hợp 5 trụ cột đa ngành, chạy hết công suất tới sát biên an toàn **`<= 115s`** (chỉ dừng sớm khi chạm đúng cận trên toán học `n == U`):
1. **Geometric Feature Classifier + MRR Grain-Line Alignment:** phân loại đề `< 5 ms` (`GARMENT_ORTH`, `MIXED_CIRCLES`, `HIGH_POLY_CURVED`), xoay căn chỉnh cạnh dài nhất theo sớ vải `0°/180°` và bỏ qua nhánh MRR trùng lặp khi độ lệch `< 1,5°`.
2. **2D FFT Raster No-Fit Polygon (`fftconvolve`):** tính tổng Minkowski rời rạc trên lưới thô & mịn (`base_step`, `fine_step`), tìm kiếm nhị phân `1..U` theo 4 hướng (`horiz`, `orth4`, `mrrH`, `transposed`).
3. **C++17 `nest8.cpp` (4 luồng song song, tự biên dịch tự động):** 64-bit Bitboard Rasterizer + Online UCB1 Multi-Armed Bandit + Direct $O(1)$ Host–Guest Cavity Fill + ILSQN `continuousSep` + GLS; tự kích hoạt cho bài phức tạp/lõm (`< 68% U`) hoặc bài lưới gần chữ nhật (`axis_ratio >= 0,85`, đạt `20/20` bộ `97,34%` trên `stress_00` trong `2,3s`).
4. **Periodic Strip Tiling (`m = 2, 3`) + Hybrid Tile-and-Tail:** giải khối con trên `L/m` nhanh gấp `m²` lần rồi lát lặp `m×` + lấp thêm bộ dư vào đuôi vải (tự bỏ qua khi `m*k` vượt trần mật độ `83%`).
5. **High-Throughput Multi-Worker Strip Packing (`spyrrow`, `4` luồng, khe chặt `1.006 mm` / `1.010 mm` khi có hình tròn, `16-gon` nhanh cho tròn nhỏ & `32-gon` cho tròn lớn):** kiểm duyệt 100% bằng `demo_ver_7/verify.py` (`0` lỗi Checker).

---

## 3. Kết quả Kiểm chứng Thực nghiệm (`demo_ver_7/verify.py`, `0` lỗi Checker)

| Tập kiểm thử | Tổng bộ ($\sum n$) | % che phủ TB | Thời gian TB (Max) | Hợp lệ & `<= 120s` |
|---|---:|---:|---:|---:|
| **Toàn bộ 1.000 test `TRAIN/train/` (chuẩn thi `120s/set`, 20 máy GitHub Actions)** | **`18.272`** (**`18,272`** bộ/bài) | **`78,944%`** (trung vị `79,174%`, max **`87,932%`**) | **`105,15s`** (max **`108,04s`**) | **`1.000 / 1.000`** (`100%`) |
| **`stress_00_easy_90pct.json` (`U = 20`)** | **`20 / 20`** | **`97,34%`** | **`1,43s`** | **`1 / 1`** |
| **`set_000052.json` (`25s`)** | **`13 / 16`** | **`78,93%`** | **`11,01s`** (đạt `13`) | **`1 / 1`** |

*(Xem bảng phân bố chi tiết & dữ liệu 1.000 dòng tại [`README_BENCH.md`](README_BENCH.md) và [`demo_ver_7/benchmark_results/train_1000_benchmark.csv`](demo_ver_7/benchmark_results/train_1000_benchmark.csv).)*

---

## 4. Hướng dẫn Chạy Nhanh (`demo_ver_7`)

```bash
# Cài thư viện Python
pip install -r demo_ver_7/requirements.txt

# Chạy Giao diện Web Demo (mặc định cổng 8768, tự biên dịch nest8 nếu chưa có)
python demo_ver_7/server.py --port 8768

# Giải 1 đề qua CLI chuẩn thi (<= 115s) và kiểm tra Checker
python demo_ver_7/solver_v8.py TRAIN/train/set_000000.json result_v8.json --seconds 110
python demo_ver_7/verify.py TRAIN/train/set_000000.json result_v8.json

# Chạy Benchmark chuẩn thi trên 1.000 test TRAIN/train/ và 211 test tự sinh
python bench.py --suite train --seconds 110 --workers 2
python bench.py --suite generated --seconds 110 --workers 2
```
