# IT Hackathon 2026 — Tối ưu hóa Xếp hình Bất quy tắc 2D (2D Irregular Nesting)

Kho lưu trữ hoàn chỉnh mã nguồn, tập dữ liệu huấn luyện/kiểm thử, tài liệu LaTeX/PDF, báo cáo nghiên cứu khoa học và giao diện Web Demo cho bài toán **tối ưu cắt vải bất quy tắc 2D** (tối đa hóa số bộ hoàn chỉnh $n$ và tối thiểu hóa phần vải thừa $WA$ trên tấm vải cố định $L \times W$ trong giới hạn $\le 120\text{ s}$).

---

## 1. Cấu trúc Thư mục Dự án

| Thư mục / Tệp | Nội dung chính |
|---|---|
| **[`demo_ver_6/`](demo_ver_6/)** | **Phiên bản mới nhất (`nest7.cpp`)** — đóng gói trọn bộ mô hình hợp nhất (1 file C++), Web Demo (`server.py`, `demo.html`, `demo.js`, `engine.js`), Checker `verify.py`, `conv.py`, `benchmark_120s.py`, `bench.py` và PDF LaTeX `IT_Hackathon_2026_Thuat_Toan.pdf` |
| **[`bench.py`](bench.py)** & **[`README_BENCH.md`](README_BENCH.md)** | Bộ công cụ & hướng dẫn chạy **Benchmark chuẩn thi (`<= 120s`)** tính **TB số bộ**, **TB thời gian chạy**, **TB % che phủ**, **TB WA** trên 1.000 test `TRAIN/train/` và 211 test tự sinh |
| **[`TRAIN/`](TRAIN/)** | **Toàn bộ tập dữ liệu kiểm thử** gom về 1 thư mục duy nhất gồm:<br>• `TRAIN/train/` (`1.000` đề chuẩn)<br>• `TRAIN/Test_100/` (`200` đề mở rộng hình tròn, sao, đa giác 3–256 đỉnh)<br>• `TRAIN/stress_tests/` (`11` bài kiểm tra áp lực cực khó) |
| **[`docs/`](docs/)** | Tài liệu LaTeX & PDF mới nhất: `bao_cao_thuat_toan_day_du.tex`, `IT_Hackathon_2026_Thuat_Toan.pdf`, `algorithm_overleaf.tex`, `algorithm_comparison.tex` |
| **[`IMPROVEMENT_LOG.md`](IMPROVEMENT_LOG.md)** | Giải pháp cải thiện mô hình và giao diện demo qua từng vòng cải tiến |
| **[`RESEARCH.md`](RESEARCH.md)** | Tổng hợp 6 lớp kỹ thuật kết hợp & 21 bài báo khoa học tham khảo đa lĩnh vực |

---

## 2. Mô tả Mô hình Mới nhất (`demo_ver_6` — `nest7.cpp`)

`demo_ver_6` sử dụng **1 file C++ hợp nhất duy nhất (`nest7.cpp`)** kết hợp cùng lớp điều phối & kiểm tra chuẩn Python 3 (`conv.py`, `verify.py`, `server.py`):
- **Hình học giải tích chính xác + Spatial Hash Grid (`24 × 6`):** hỗ trợ đa giác 3–256 đỉnh và hình tròn chính xác, khe cắt an toàn $G = 1.001\text{ mm}$, kiểm tra lại toàn cục `allValid()` đảm bảo `0` lỗi Checker.
- **Online Reinforcement Learning (`UCB1` Multi-Armed Bandit):** tự học trực tuyến trên 7 chiến lược sắp xếp (`ORDER_MODE = 0, 1, 2, 3`, nhiễu thứ tự, đa dạng trọng số).
- **Direct $O(1)$ Host–Guest Cavity Fill & Pocket Nudge:** leo đồi tìm tâm đường tròn nội tiếp cực đại trong hốc lõm, tự ghép cặp đa giác lõm với hình tròn lớn nhất vừa khít, kèm gieo tiếp tuyến lục giác $60^\circ$.
- **Xấp xỉ NFP + Frontier-Slide Probes + Vi chỉnh góc xoay:** 30% mẫu bám biên lân cận, 20 mẫu trượt biên phải chắc chắn hợp lệ, trượt thích ứng 3 hướng và vi chỉnh góc cục bộ $\pm 0.04, \pm 0.015\text{ rad}$.
- **Sparrow `tryInsert` + ILSQN `continuousSep` + GLS:** chèn tăng dần từng bộ vào khoảng trống, tách chồng lấn đồng thời trước khi chạy Guided Local Search.

---

## 3. Tổng hợp Kết quả Benchmark Thực nghiệm (xác thực qua `verify.py`)

| Tập kiểm thử | Phiên bản | Tổng bộ ($\sum n$) | % che phủ TB | Lỗi (`invalid`) | `max_elapsed` |
|---|---|---:|---:|---:|---:|
| **`dev.txt`** (`100` test: 50 `train` + 50 `Test_100`, `30s`) | Trước cải tiến (`nest5_base`) | `1.245` | `59.17%` | `2` | `61.3s` |
| **`dev.txt`** (`100` test, `30s`) | Cải tiến `nest6` v1 | `1.478` (`+233`) | `68.45%` (`+9.28%`) | `0` | `40.9s` |
| **`quick.txt`** (`30` test hỗn hợp, `15s`) | Trước cải tiến (`nest5_base`) | `407` | `57.871%` | `0` | `14.2s` |
| **`quick.txt`** (`30` test hỗn hợp, `15s`) | Cải tiến `nest6` v3 | `509` (`+25.1%`) | `69.529%` | `0` | `14.5s` |
| **`quick.txt`** (`30` test hỗn hợp, `15s`) | **`demo_ver_6` (`nest7`)** | **`506`** (`+24.3%`) | **`69.153%`** | **`0`** | **`14.5s`** |
| **`stress_tests/`** (`11` bài khó, `20s`) | `nest6` v3 | `193` | `69.689%` | `0` | `20.3s` |
| **`stress_tests/`** (`11` bài khó, `20s`) | **`demo_ver_6` (`nest7`)** | **`198–199`** | **`71.47–71.97%`** | **`0`** | **`19.5s`** |
| **`hold.txt`** (`100` test độc lập chưa thấy, `15s`) | **`demo_ver_6` (`nest7`)** | **`1.212`** | **`65.280%`** | **`0`** | **`16.2s`** |

---

## 4. Hướng dẫn Chạy Nhanh (`demo_ver_6`)

### Chạy Giao diện Web Demo
```bash
python demo_ver_6/server.py --port 8766
```
Truy cập `http://127.0.0.1:8766/` để:
- Chạy từng bộ đề đơn lẻ (đa luồng, xem sơ đồ SVG trực tiếp, phóng to/thu nhỏ, chấm Checker, xuất JSON/SVG).
- Chạy **đánh giá lô 10 test ngẫu nhiên** trên `TRAIN/train/`, `TRAIN/Test_100/` hoặc `TRAIN/stress_tests/` kèm sơ đồ từng test và bảng tính trung bình.

### Biên dịch & chạy CLI độc lập
```bash
g++ -std=c++17 -O3 -march=native demo_ver_6/nest7.cpp -o nest7
python demo_ver_6/conv.py in TRAIN/train/set_000000.json input.txt
./nest7 input.txt output.txt 105 1 100
python demo_ver_6/conv.py out TRAIN/train/set_000000.json output.txt result.json
python demo_ver_6/verify.py TRAIN/train/set_000000.json result.json
```
