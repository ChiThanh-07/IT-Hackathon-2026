# Hướng dẫn Phân tích Khám phá & Kiểm định Chất lượng EDA (`N = 5.100` ca)

Thư mục **`NestBench-4100/EDA/`** chứa toàn bộ mã nguồn, dữ liệu đặc trưng thô, nhật ký kiểm định và bộ `6` biểu đồ độ phân giải cao dùng để **kiểm chuẩn độc lập 100%** trên tổng mẫu **`N = 5.100` ca** gồm:
- **`BTC-Base-1000`** (`1.000` ca chuẩn gốc tại `../../TRAIN/train/`).
- **`NestBench-4100`** (`4.100` ca mở rộng tại `../Syn-Morph-1000/`, `../Syn-Adv-2000/`, `../Syn-Disk-100/`, `../BoundStress-1000/`).

![Quy trình xây dựng, kiểm định và phân tích EDA cho NestBench-4100](figures/fig_0_workflow.png)

---

## 1. Danh mục tệp trong `NestBench-4100/EDA/`

| Tệp / Thư mục | Vai trò & mô tả |
| :--- | :--- |
| [`verify_eda_audit.py`](verify_eda_audit.py) | Công cụ kiểm định độc lập: đọc trực tiếp toàn bộ `5.100` tệp JSON thô, kiểm tra luật thi, khử trùng `SHA-256`, kiểm tra đồng bộ `manifest.json` và đối chiếu tự động **`94/94`** chỉ tiêu (`EDA_Audit_Log.txt`). |
| [`run_eda.py`](run_eda.py) | Pipeline phân tích khám phá: trích xuất `9` đặc trưng hình học–tổ hợp theo `7` mốc thống kê, xuất `eda_raw_5100.csv`, `eda_verified_stats.json` và vẽ lại các biểu đồ `300 DPI` vào `figures/`. |
| [`eda_raw_5100.csv`](eda_raw_5100.csv) | Bảng dữ liệu đặc trưng cấp từng ca cho đầy đủ `5.100` bài toán (`dataset`, `file`, `U`, `n_types`, `n_pieces`, `max_verts`, `avg_solidity`, `axis_ratio`, `area_ratio`, `shape_kind`, ...). |
| [`eda_verified_stats.json`](eda_verified_stats.json) | Bảng thống kê tổng hợp theo từng phân tập và theo `10` nhóm kịch bản biên `lt_*` (đủ `7` mốc thống kê: `min`, `P10`, `P50`, `mean`, `sd`, `P90`, `max`). |
| [`EDA_Audit_Log.txt`](EDA_Audit_Log.txt) | Nhật ký xác thực gần nhất cho toàn bộ `94/94` tiêu chí (`PASSED: 94 / 94 | FAILED: 0`). |
| [`figures/`](figures/) | Bộ `6` biểu đồ trực quan chuẩn hóa (`fig_0_workflow.png` → `fig_5_advantage_profile.png`). |

---

## 2. Quy trình thực hiện EDA (4 bước tự động, tái lập hoàn toàn)

1. **Kiểm chuẩn ràng buộc đề thi:** đọc trực tiếp từng tệp JSON bằng Python (`Shapely` + `NumPy`), xác nhận `100%` bài toán đúng khổ vải `6.000 × 1.500 mm`, tổng số mảnh mỗi bộ `∑ q_i ≤ 40`, mọi đa giác là đa giác đơn hợp lệ có `3 ≤ v ≤ 256` đỉnh và toàn bộ **`7.427 / 7.427`** hình tròn có bán kính nguyên dương `R ∈ ℤ+`.
2. **Khử trùng lặp xuyên suốt bằng mã băm `SHA-256`:** chuẩn hóa thứ tự khóa JSON (`sort_keys=True`) và so khớp mã băm `SHA-256` cả trong nội bộ từng phân tập lẫn xuyên suốt toàn bộ `5.100` tệp, bảo đảm **`0` bản trùng lặp**.
3. **Trích xuất `9` đặc trưng theo `7` mốc thống kê:** tính cận trên số bộ `U`, số loại mảnh `m`, tổng mảnh/bộ, số đỉnh tối đa `v`, độ đặc trung bình `s̄` (`avg_solidity`), tỷ lệ cạnh song trục `ρ_axis` (`axis_ratio`), tỷ số diện tích mảnh lớn/nhỏ `κ_A` (`area_ratio`), loại hình học và phân bố bán kính `R` theo đủ `7` mốc (`min`, `P10`, `P50`, `trung bình`, `độ lệch chuẩn`, `P90`, `max`).
4. **Kiểm định đối chiếu độc lập & xuất biểu đồ:** xác nhận `94/94` chỉ tiêu khớp tuyệt đối với dữ liệu thô (`verify_eda_audit.py`) và kết xuất hệ thống biểu đồ phân tích (`run_eda.py`).

---

## 3. Hướng dẫn chạy tái lập từng bước

### Bước 1: Cài đặt thư viện Python cần thiết

```bash
pip install numpy shapely matplotlib
```

### Bước 2: Chạy kiểm định độc lập `94/94` chỉ tiêu

Chạy từ thư mục gốc của repository:

```bash
python NestBench-4100/EDA/verify_eda_audit.py
```

Kết quả kỳ vọng ở dòng đầu đầu ra và trong [`EDA_Audit_Log.txt`](EDA_Audit_Log.txt):

```text
=== INDEPENDENT EDA AUDIT REPORT (N = 5100 raw JSON files) ===
PASSED: 94 / 94 | FAILED: 0
```

### Bước 3: Chạy lại pipeline trích xuất dữ liệu & tái tạo biểu đồ EDA

```bash
python NestBench-4100/EDA/run_eda.py
```

Lệnh này tự động đọc toàn bộ `5.100` tệp JSON, ghi mới `eda_raw_5100.csv`, `eda_verified_stats.json` và xuất lại các biểu đồ phân tích trong `NestBench-4100/EDA/figures/`.

---

## 4. Kết quả định lượng cốt lõi & Hệ thống biểu đồ trực quan

| Chỉ tiêu kiểm định | `BTC-Base-1000` (`1.000` ca) | `NestBench-Syn` (`3.100` ca) | `BoundStress-1000` (`1.000` ca) | Tổng `NestBench-4100` (`4.100` ca) |
| :--- | :---: | :---: | :---: | :---: |
| Hợp lệ luật thi / Trùng `SHA-256` | `100%` / `0` | `100%` / `0` | `100%` / `0` | **`100%` / `0`** |
| Chứa hình tròn (`R ∈ ℤ+`) / Thuần tròn | `0,0%` / `0,0%` | `57,9%` / `3,2%` | `55,0%` / `20,0%` | **`57,2%` / `7,3%`** |
| Đa giác lõm sâu (`s̄ < 0,72`) | `0,0%` | `54,7%` | `20,1%` | **`46,2%`** |
| Xoay chéo phi trực giao (`ρ_axis < 0,30`) | `0,0%` | `88,6%` | `13,7%` | **`70,4%`** |
| Đa giác nhiều đỉnh (`v ≥ 120`) | `0,0%` | `22,0%` | `15,0%` | **`20,3%`** |
| Mật độ cao (`U > 30`) | `22,1%` | `32,5%` | `61,9%` | **`39,7%`** |
| Tỷ lệ hình học mở rộng (`G3 + G4 + G5`) | `0,0%` | **`97,3%`** | **`70,0%`** | **`90,7%`** |
| Cực đại `U` / Trần số mảnh theo diện tích | `44` / `1.428` | `68` / `2.720` | `280` / `7.240` | **`280` / `7.240`** |

### Hình 1 — Cơ cấu loại hình học & độ phủ `7` nhóm đặc trưng (`fig_1_overview.png`)
![Hình 1: Cơ cấu loại hình học và bản đồ độ phủ 7 nhóm đặc trưng](figures/fig_1_overview.png)

### Hình 2 — Phân phối `6` đặc trưng hình học–tổ hợp cốt lõi (`fig_2_distributions.png`)
![Hình 2: Phân phối 6 đặc trưng hình học-tổ hợp cốt lõi](figures/fig_2_distributions.png)

### Hình 3 — Phân rã định lượng `10` nhóm kịch bản biên `lt_*` (`fig_3_boundstress_10fams.png`)
![Hình 3: Phân rã 10 nhóm kịch bản biên BoundStress-1000](figures/fig_3_boundstress_10fams.png)

### Hình 4 — Bản đồ phủ không gian hình học 2D (`N = 5.100`) & tính bổ trợ hai chiều (`fig_4_complementarity.png`)
![Hình 4: Bản đồ phủ không gian hình học 2D và tính bổ trợ](figures/fig_4_complementarity.png)

### Hình 5 — Phân loại độc lập `5` nhóm độ khó `G1–G5` (`fig_5_advantage_profile.png`)
![Hình 5: Phân loại 5 nhóm độ khó G1-G5](figures/fig_5_advantage_profile.png)

---

Xem thêm hướng dẫn chạy benchmark các phân tập kiểm thử tại **[`../README_BENCH_NESTBENCH.md`](../README_BENCH_NESTBENCH.md)**.
