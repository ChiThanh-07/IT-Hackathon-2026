# IT Hackathon 2026 — Hệ sinh thái Kiểm thử `NestBench-4100` & Bộ giải Xếp rập 2D (`nest9`)

Kho lưu trữ chính thức phục vụ nghiên cứu, kiểm định dữ liệu khám phá (**EDA**) và đánh giá hiệu năng thuật toán cho bài toán **Tối ưu hóa Xếp hình Bất quy tắc 2D** (*IT Hackathon 2026* — khổ vải chuẩn `6.000 × 1.500 mm`, khe cắt tối thiểu `1 mm`, giới hạn thực thi `<= 120s/ca`).

---

## 1. Cấu trúc Repository

| Thư mục / Tệp | Mô tả |
| :--- | :--- |
| **[`README_BENCH_NESTBENCH.md`](README_BENCH_NESTBENCH.md)** | **Tài liệu hướng dẫn chính thức về hệ sinh thái `NestBench-4100`**: cấu trúc phân tầng `4.100` ca, bảng đổi tên chuẩn hóa các nhóm `Syn-Adv-2000` & `10` nhóm `lt_*` của `BoundStress-1000`, kết quả EDA và hướng dẫn chạy benchmark. |
| **[`README_BENCH_NEST9.md`](README_BENCH_NEST9.md)** | Kết quả benchmark chính thức của bộ giải **`nest9` (Nest9.6)** trên toàn bộ `1.000` ca gốc `BTC-Base-1000` (**`80,506%`** che phủ trung bình, **`18.670`** bộ, **`1.000/1.000`** hợp lệ & đúng hạn). |
| **[`NestBench-4100/`](NestBench-4100/README.md)** | Hệ sinh thái `4.100` ca kiểm thử mở rộng tuân thủ `100%` luật thi và `0` bản trùng lặp `SHA-256`, chia thành `4` phân tập với đầy đủ thư mục con theo từng nhóm hình học. |
| **[`TRAIN/train/`](TRAIN/train/)** | Tập huấn luyện gốc của Ban Tổ Chức **`BTC-Base-1000`** (`set_000000.json` → `set_000999.json`, `1.000` ca). |
| **[`EDA/`](EDA/README.md)** | Pipeline phân tích khám phá (`run_eda.py`), kiểm định độc lập `94/94` chỉ tiêu (`verify_eda_audit.py`), bảng dữ liệu thô `5.100` ca (`eda_raw_5100.csv`) và bộ `6` biểu đồ chất lượng cao (`EDA/figures/`). |
| **[`nest9/`](nest9/README.md)** | Mã nguồn bộ giải C++17 / Python (`solver.py`, `build.py`, `verify.py`, `benchmark.py`) và dữ liệu kết quả chạy chính thức `1.000` ca (`nest9/benchmark_results/`). |
| **[`.github/workflows/`](.github/workflows/)** | Quy trình GitHub Actions chạy benchmark song song `20` máy ảo `ubuntu-latest` cho `BTC-Base-1000` và các phân tập `NestBench-4100`. |

---

## 2. Tổng quan nhanh Hệ sinh thái Dữ liệu (`N = 5.100` ca)

| Bộ dữ liệu | Đường dẫn | Số ca | Cấu trúc phân nhóm | Vai trò đánh giá |
| :--- | :--- | :---: | :--- | :--- |
| **`BTC-Base-1000`** | `TRAIN/train/` | `1.000` | `1` tập gốc (`set_000000`..`000999`) | Tập chuẩn của BTC (`100%` đa giác cơ bản, `0%` hình tròn / lõm sâu / xoay chéo) |
| **`Syn-Morph-1000`** | `NestBench-4100/Syn-Morph-1000/` | `1.000` | `8` nhóm hình thái × `125` ca | Đa dạng biên cong, hốc lõm Host–Guest, xoay chéo, hỗn hợp đa giác–hình tròn (`60,4%`) |
| **`Syn-Adv-2000`** | `NestBench-4100/Syn-Adv-2000/` | `2.000` | `8` nhóm đối kháng × `250` ca | Kiểm thử điểm yếu phổ biến: xoay góc phi trực giao, hốc hẹp, răng cưa, mật độ cao |
| **`Syn-Disk-100`** | `NestBench-4100/Syn-Disk-100/` | `100` | `5` nhóm hình tròn × `20` ca | Thuần hình tròn bán kính nguyên `R ∈ [8; 375] mm` (xếp tổ ong, lấp khe, số lượng lớn) |
| **`BoundStress-1000`** | `NestBench-4100/BoundStress-1000/` | `1.000` | `10` nhóm `lt_*` × `100` ca | Biên cực trị luật thi: `256` đỉnh, `30` loại mảnh, `U ≤ 280`, khe `1 mm`, cấm lật gương |

---

## 3. Khởi chạy nhanh

```bash
# 1. Kiểm định độc lập toàn bộ 5.100 ca (100% luật thi, 0 trùng SHA-256, 94/94 chỉ tiêu)
python EDA/verify_eda_audit.py

# 2. Tái tạo toàn bộ bảng thống kê & biểu đồ EDA
python EDA/run_eda.py

# 3. Biên dịch lõi C++17 của bộ giải và chạy thử 1 ca
python nest9/build.py
python nest9/solver.py TRAIN/train/set_000295.json out_0295.json --seconds 110 --seed 1
python nest9/verify.py TRAIN/train/set_000295.json out_0295.json
```

Xem hướng dẫn chi tiết từng phân tập kiểm thử và cách chạy benchmark đa bộ tại **[`README_BENCH_NESTBENCH.md`](README_BENCH_NESTBENCH.md)**.
