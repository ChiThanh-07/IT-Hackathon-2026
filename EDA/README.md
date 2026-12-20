# Phân tích Khám phá & Kiểm định Chất lượng EDA (`N = 5.100` ca)

Thư mục này chứa toàn bộ mã nguồn, dữ liệu thống kê và biểu đồ tái lập độc lập cho `5.100` ca kiểm thử gồm **`BTC-Base-1000`** (`TRAIN/train/`) và **`NestBench-4100`** (`NestBench-4100/`).

## 1. Danh mục tệp trong `EDA/`

| Tệp | Chức năng |
| :--- | :--- |
| [`verify_eda_audit.py`](verify_eda_audit.py) | Đọc trực tiếp toàn bộ `5.100` tệp JSON thô, kiểm chuẩn luật thi, băm `SHA-256` và đối chiếu tự động **`94/94`** chỉ tiêu (`EDA_Audit_Log.txt`). |
| [`run_eda.py`](run_eda.py) | Trích xuất `9` đặc trưng hình học–tổ hợp theo `7` mốc thống kê, xuất `eda_raw_5100.csv`, `eda_verified_stats.json` và vẽ bộ biểu đồ `300 DPI`. |
| [`eda_raw_5100.csv`](eda_raw_5100.csv) | Bảng đặc trưng thô cho đủ `5.100` ca. |
| [`eda_verified_stats.json`](eda_verified_stats.json) | Bảng tổng hợp thống kê theo phân tập và theo từng nhóm kịch bản. |
| [`EDA_Audit_Log.txt`](EDA_Audit_Log.txt) | Nhật ký chạy kiểm định gần nhất (`94/94 PASS`). |
| [`figures/`](figures/) | Bộ `6` biểu đồ chất lượng cao (`fig_0_workflow.png` → `fig_5_advantage_profile.png`). |

## 2. Chạy tái lập kiểm định

```bash
python EDA/verify_eda_audit.py
python EDA/run_eda.py
```

## 3. Bộ biểu đồ trực quan

- **Hình 0 (`fig_0_workflow.png`):** Quy trình xây dựng, kiểm định và phân tích hệ sinh thái `NestBench-4100`.
- **Hình 1 (`fig_1_overview.png`):** Cơ cấu loại hình học và bản đồ độ phủ `7` nhóm đặc trưng.
- **Hình 2 (`fig_2_distributions.png`):** Phân phối `6` đặc trưng hình học–tổ hợp cốt lõi.
- **Hình 3 (`fig_3_boundstress_10fams.png`):** Giải phẫu `10` nhóm kịch bản biên `lt_*` của `BoundStress-1000`.
- **Hình 4 (`fig_4_complementarity.png`):** Bản đồ không gian hình học 2D trên `N = 5.100` ca và tính bổ trợ hai chiều.
- **Hình 5 (`fig_5_advantage_profile.png`):** Cơ cấu `5` nhóm độ khó loại trừ lẫn nhau `G1–G5` (`BTC-Base-1000` `0,0%` mở rộng vs `NestBench-Syn` `97,3%` vs `BoundStress-1000` `70,0%`).
