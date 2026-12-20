# `NestBench-4100` — Bộ Dữ liệu Kiểm thử Mở rộng (`4.100` ca)

> Xem tài liệu hướng dẫn đầy đủ và kết quả phân tích EDA tại **[`../README_BENCH_NESTBENCH.md`](../README_BENCH_NESTBENCH.md)**.

## Cấu trúc thư mục

| Phân tập | Số ca | Phân nhóm thư mục con | Chi tiết |
| :--- | :---: | :--- | :--- |
| **[`Syn-Morph-1000/`](Syn-Morph-1000/README.md)** | `1.000` | `8` nhóm `morph_*` × `125` ca | Đa dạng hình thái biên cong, hốc lõm, xoay chéo, hỗn hợp đa giác–hình tròn |
| **[`Syn-Adv-2000/`](Syn-Adv-2000/README.md)** | `2.000` | `8` nhóm `adv_*` × `250` ca | Kiểm thử đối kháng theo 8 nhóm điểm yếu hình học & tổ hợp chuẩn hóa |
| **[`Syn-Disk-100/`](Syn-Disk-100/README.md)** | `100` | `5` nhóm `disk_*` × `20` ca | Thuần hình tròn bán kính nguyên dương `R ∈ [8; 375] mm` |
| **[`BoundStress-1000/`](BoundStress-1000/README.md)** | `1.000` | `10` nhóm `lt_*` × `100` ca | 10 kịch bản biên cực trị luật thi (`256` đỉnh, `30` loại, `U ≤ 280`, khe `1 mm`) |

Mọi phân tập đều có tệp `manifest.json` ánh xạ đầy đủ đường dẫn tương đối và siêu dữ liệu từng ca.
