# `NestBench-4100` — Hệ sinh thái Kiểm thử Mở rộng (`4.100` ca) & Phân tích EDA

Thư mục này tập trung trọn bộ hệ sinh thái kiểm thử mở rộng **`NestBench-4100`** (`4.100` ca hợp lệ `100%` luật thi, `0` trùng `SHA-256`) cùng toàn bộ quy trình phân tích khám phá và kiểm định độc lập **`EDA/`** trên tổng mẫu **`N = 5.100` ca** (đối chiếu với `BTC-Base-1000` tại `../TRAIN/train/`).

## Tài liệu hướng dẫn chính

| Tài liệu / Thư mục | Nội dung chính |
| :--- | :--- |
| **[`README_BENCH_NESTBENCH.md`](README_BENCH_NESTBENCH.md)** | **Hướng dẫn đầy đủ `NestBench-4100` & quy trình Benchmark**: chi tiết cấu trúc 31 nhóm hình học, bảng đổi tên chuẩn hóa `Syn-Adv-2000`, `10` nhóm `lt_*` của `BoundStress-1000` và lệnh chạy cục bộ / GitHub Actions. |
| **[`EDA/README.md`](EDA/README.md)** | **Hướng dẫn đầy đủ quy trình Phân tích & Kiểm định EDA**: cách chạy tái lập kiểm toán `94/94`, giải thích bộ `6` biểu đồ chất lượng cao (`fig_0` → `fig_5`) và cấu trúc tệp thống kê `5.100` ca. |

## Cấu trúc các phân tập kiểm thử (`4.100` ca)

| Phân tập | Số ca | Phân nhóm thư mục con | Chi tiết |
| :--- | :---: | :--- | :--- |
| **[`Syn-Morph-1000/`](Syn-Morph-1000/README.md)** | `1.000` | `8` nhóm `morph_*` × `125` ca | Đa dạng hình thái biên cong, hốc lõm Host–Guest, xoay chéo, hỗn hợp đa giác–hình tròn |
| **[`Syn-Adv-2000/`](Syn-Adv-2000/README.md)** | `2.000` | `8` nhóm `adv_*` × `250` ca | Kiểm thử đối kháng theo 8 nhóm điểm yếu hình học & tổ hợp chuẩn hóa |
| **[`Syn-Disk-100/`](Syn-Disk-100/README.md)** | `100` | `5` nhóm `disk_*` × `20` ca | Thuần hình tròn bán kính nguyên dương `R ∈ [8; 375] mm` |
| **[`BoundStress-1000/`](BoundStress-1000/README.md)** | `1.000` | `10` nhóm `lt_*` × `100` ca | `10` kịch bản biên cực trị luật thi (`256` đỉnh, `30` loại, `U ≤ 280`, khe `1 mm`) |
| **[`EDA/`](EDA/README.md)** | `N = 5.100` | Mã nguồn, CSV/JSON & `6` biểu đồ | Kiểm định chất lượng tự động (`94/94 PASS`) và trực quan hóa không gian hình học |

## Chạy nhanh kiểm định EDA

```bash
python NestBench-4100/EDA/verify_eda_audit.py
python NestBench-4100/EDA/run_eda.py
```
