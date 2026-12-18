# Quy trình Phân tích Khám phá (EDA) & Kiểm toán Dữ liệu `NestBench-4100`

Thư mục này lưu trữ trọn bộ **quy trình thực hiện, mã nguồn tái lập, kết quả thống kê thô, báo cáo kiểm toán 94/94 PASS, biểu đồ trực quan hóa và bản PDF/LaTeX hồ sơ dự thi** cho hệ sinh thái dữ liệu kiểm chuẩn mở rộng **`NestBench-4100`** (đối chiếu trực tiếp với tập gốc **`BTC-Base-1000`** — tổng mẫu kiểm toán **`N = 5.100` tệp JSON**).

---

## 1. Hệ thống tên chuẩn hóa các bộ test

Toàn bộ bộ dữ liệu kiểm thử mở rộng đã được chuẩn hóa cấu trúc thư mục và quy ước đặt tên tệp trong [`../NestBench-4100/`](../NestBench-4100/README.md):

| Tên chuẩn hóa | Đường dẫn trong repo | Quy ước tên tệp | Quy mô | Phân tầng & mục đích kiểm thử |
| :--- | :--- | :--- | :---: | :--- |
| **`BTC-Base-1000`** | `TRAIN/train/` | `set_000000..000999.json` | 1.000 | Tập huấn luyện chuẩn gốc của BTC (đối chiếu cơ sở). |
| **`Syn-Morph-1000`** | `NestBench-4100/Syn-Morph-1000/` | `morph_0000..0999.json` | 1.000 | 8 lớp đa hình thái (`8 × 125`): biên cong ≤ 228 đỉnh, lõm sâu Chủ–Khách, mảnh vụn đa tỷ lệ, xoay chéo, thanh mảnh, hỗn hợp tròn. |
| **`Syn-Adv-2000`** | `NestBench-4100/Syn-Adv-2000/` | `adv_nfp_0000..0999.json`<br>`adv_strip_0000..0999.json` | 2.000 | 8 lớp kiểm thử đối kháng (`8 × 250`): nhắm điểm mù họ NFP trực giao (`adv_nfp_*`) và họ nén dải/xếp khối liên tục (`adv_strip_*`). |
| **`Syn-Disk-100`** | `NestBench-4100/Syn-Disk-100/` | `disk_0000..0099.json` | 100 | 5 lớp thuần hình tròn (`5 × 20`, bán kính nguyên `R ∈ [8, 375] mm`): lục giác, hai đỉnh, Apollonian, khe 1 mm, mật độ cao. |
| **`BoundStress-1000`** | `NestBench-4100/BoundStress-1000/train/` | `lt_*.json` | 1.000 | 10 lớp kiểm thử biên cực trị (`10 × 100`): trần 256 đỉnh, 30 loại mảnh, `U ≤ 280` (7.240 cá thể), độ đặc `0,091`, khe 1 mm (`R ≤ 750 mm`), cấm lật gương. |
| **Tổng `NestBench-4100`** | `NestBench-4100/` | 4 phân tập chuẩn hóa | **4.100** | Kết hợp **`NestBench-Syn` (3.100)** + **`BoundStress-1000` (1.000)** (Tổng kiểm toán cùng `BTC-Base-1000`: **5.100**). |

---

## 2. Quy trình phân tích & kiểm định EDA (5 bước khép kín)

```mermaid
flowchart LR
    A["Bước 1: Đọc JSON thô<br/>(N = 5.100 tệp)"] --> B["Bước 2: Kiểm chuẩn đề thi<br/>& Băm SHA-256 khử trùng"]
    B --> C["Bước 3: Trích xuất 9 đặc trưng<br/>& 7 phân vị thống kê"]
    C --> D["Bước 4: Vẽ 4 biểu đồ EDA<br/>(200 DPI, đồng bộ tên)"]
    D --> E["Bước 5: Kiểm toán độc lập<br/>(verify_eda_audit.py · 94/94 PASS)"]
```

1. **Bước 1 — Nạp dữ liệu trực tiếp từ tệp JSON thô:** Đọc toàn bộ 5.100 tệp từ ổ cứng (`TRAIN/train/` và 4 phân tập trong `NestBench-4100/`), không phụ thuộc tệp tóm tắt trung gian.
2. **Bước 2 — Kiểm chuẩn ràng buộc đề thi & khử trùng lặp mật mã:**
   - Kiểm tra khổ vải chuẩn `6000 × 1500 mm`, tổng số mảnh mỗi bộ `≤ 40`, mọi đa giác đơn hợp lệ (`shapely.Polygon.is_valid`, diện tích `> 0`) với số đỉnh trong `[3, 256]`.
   - Kiểm tra toàn bộ hình tròn có bán kính nguyên dương (`R ∈ ℤ+`, `R ≥ 1 mm`) — xác nhận **7.427 / 7.427 đĩa đạt 100%**.
   - Chuẩn hóa JSON (`sort_keys=True`) và băm **SHA-256** để kiểm tra trùng lặp nội bộ từng tập và xuyên suốt 5.100 tệp — xác nhận **0 bản trùng lặp**.
3. **Bước 3 — Trích xuất 9 đặc trưng hình học–tổ hợp & thống kê 7 phân vị:**
   - Tính trần số bộ lý thuyết `U`, số loại mảnh `n_types`, tổng mảnh mỗi bộ `n_pieces`, tổng cá thể cực đại `U × n_pieces`, số đỉnh lớn nhất `max_verts`, độ đặc trung bình `avg_solidity`, tỷ lệ cạnh song trục `axis_ratio`, chênh lệch diện tích `area_ratio`, dải bán kính tròn `R`.
   - Thống kê đầy đủ 7 phân vị (`Min, P10, P50, Mean, SD, P90, Max`) và 7 chiều thử thách (`has_circle`, `deep_concave < 0.72`, `oblique < 0.30`, `hi_vert ≥ 120`, `many_types ≥ 16`, `multi_scale ≥ 20×`, `hi_u > 30`).
   - Xuất bảng thô 5.100 dòng [`eda_raw_5100.csv`](eda_raw_5100.csv) (mở đối chiếu trực tiếp bằng Excel) và [`eda_verified_stats.json`](eda_verified_stats.json).
4. **Bước 4 — Trực quan hóa EDA:** Sinh tự động 4 biểu đồ 200-DPI vào thư mục [`figures/`](figures/) đối chiếu trực diện `BTC-Base-1000`, `NestBench-Syn` và `BoundStress-1000`.
5. **Bước 5 — Kiểm toán tái lập độc lập:** Chạy kịch bản [`verify_eda_audit.py`](verify_eda_audit.py) tính toán lại từ đầu 5.100 tệp JSON gốc, đối chiếu 94 tiêu chí thống kê & đồng bộ `manifest.json`, xuất báo cáo [`EDA_Audit_Log.txt`](EDA_Audit_Log.txt).

---

## 3. Hướng dẫn chạy tái lập từ dòng lệnh

### Yêu cầu môi trường
- Python `>= 3.10`
- Thư viện: `numpy`, `shapely>=2.0`, `matplotlib`

### Các bước thực thi (chạy tại thư mục gốc repository)

```bash
# Bước 1: Cài đặt thư viện cần thiết (nếu chưa có)
pip install numpy shapely matplotlib

# Bước 2: Chạy toàn bộ pipeline EDA (kiểm chuẩn, trích xuất 5.100 dòng CSV, JSON thống kê và vẽ 4 biểu đồ)
python EDA/run_eda.py

# Bước 3: Chạy kiểm toán độc lập xác nhận 94/94 tiêu chí PASS và xuất EDA/EDA_Audit_Log.txt
python EDA/verify_eda_audit.py
```

Kết quả đầu ra sau khi chạy thành công:
- `EDA/eda_raw_5100.csv` — Bảng dữ liệu thô 5.100 dòng (`17` cột đặc trưng + 12 ký tự đầu SHA-256).
- `EDA/eda_verified_stats.json` — Tệp thống kê 7 phân vị và 10 nhóm biên `BoundStress-1000`.
- `EDA/figures/fig_1_overview.png` .. `fig_4_complementarity.png` — 4 biểu đồ 200-DPI.
- `EDA/EDA_Audit_Log.txt` — Biên bản kiểm toán độc lập (**`PASSED: 94 / 94 | FAILED: 0`**).

---

## 4. Kết quả đối chiếu định lượng (`N = 5.100`)

| Chỉ tiêu đặc trưng | `BTC-Base-1000` (1.000) | `NestBench-Syn` (3.100) | `BoundStress-1000` (1.000) | Tổng `NestBench-4100` |
| :--- | :---: | :---: | :---: | :---: |
| Hợp lệ luật thi / Trùng SHA-256 | 100% / 0 | 100% / 0 | 100% / 0 | **100% / 0** |
| Chứa hình tròn (`R ∈ ℤ+`) / Thuần tròn | 0% / 0% | 57,9% / 3,2% | 55,0% / 20,0% | **57,2% / 7,3%** |
| Đa giác lõm sâu (`avg_solidity < 0,72`) | 0,0% | 54,7% | 20,1% | **46,2%** |
| Xoay chéo phi trực giao (`axis_ratio < 0,30`) | 0,0% | 88,6% | 13,7% | **70,4%** |
| Biên cong nhiều đỉnh (`≥ 120` đỉnh) | 0,0% | 22,0% | 15,0% | **20,3%** |
| Mật độ cao (`U > 30` bộ/tấm) | 22,1% | 32,5% | 61,9% | **39,7%** |
| Trần `U` tối đa / Tổng cá thể tối đa | 44 / 1.428 | 68 / 2.720 | 280 / 7.240 | **280 / 7.240** |
| Số đỉnh / Loại mảnh / Bán kính `R` (mm) | 96 / 16 / — | 248 / 20 / `[7, 375]` | 256 / 30 / `[1, 750]` | **256 / 30 / `[1, 750]`** |

---

## 5. Trực quan hóa kết quả EDA

### Hình 1: Cơ cấu hình học và độ phủ 7 vùng thử thách (`NestBench-Syn` vs `BTC-Base-1000`)
![Cơ cấu hình học và độ phủ vùng thử thách](figures/fig_1_overview.png)

### Hình 2: Phân phối xác suất 6 đặc trưng cốt lõi (`NestBench-Syn` vs `BTC-Base-1000`)
![Phân phối 6 đặc trưng cốt lõi](figures/fig_2_distributions.png)

### Hình 3: Đặc trưng định lượng 10 nhóm kịch bản biên của `BoundStress-1000`
![10 nhóm kịch bản biên BoundStress-1000](figures/fig_3_boundstress_10fams.png)

### Hình 4: Bản đồ phủ không gian hình học 2D (`N = 5.100`) và tính bổ trợ hai chiều
![Không gian hình học 2D và tính bổ trợ](figures/fig_4_complementarity.png)

---

## 6. Danh mục tài liệu trong thư mục `EDA/`

| Tệp | Mô tả |
| :--- | :--- |
| [`README.md`](README.md) | Tài liệu quy trình EDA, hướng dẫn chạy từng bước và kết quả tổng hợp. |
| [`run_eda.py`](run_eda.py) | Mã nguồn chạy toàn bộ pipeline EDA (Bước 1 → Bước 4). |
| [`verify_eda_audit.py`](verify_eda_audit.py) | Kịch bản kiểm toán độc lập xác nhận 94/94 tiêu chí PASS trên 5.100 tệp JSON gốc. |
| [`EDA_Audit_Log.txt`](EDA_Audit_Log.txt) | Biên bản kết quả kiểm toán tự động (`PASSED: 94 / 94`). |
| [`eda_raw_5100.csv`](eda_raw_5100.csv) | Bảng dữ liệu thô 5.100 bộ test để kiểm tra chéo độc lập. |
| [`eda_verified_stats.json`](eda_verified_stats.json) | Tệp JSON chứa toàn bộ phân vị thống kê và đặc trưng 10 nhóm biên. |
| [`B5_Noi_Dung_3_Dataset_EDA_NestBench4100.pdf`](B5_Noi_Dung_3_Dataset_EDA_NestBench4100.pdf) | Bản PDF hoàn chỉnh mục B5.2 — Nội dung 3 phục vụ Hồ sơ đăng ký Mẫu S1. |
| [`B5_Noi_Dung_3_NestBench4100_XeLaTeX.tex`](B5_Noi_Dung_3_NestBench4100_XeLaTeX.tex) | Mã nguồn XeLaTeX chuẩn mẫu HCMUS–FIT cho báo cáo EDA. |
| [`figures/`](figures/) | 4 biểu đồ PNG 200-DPI đã đồng bộ tên chuẩn hóa `NestBench-4100`. |

---

## Tài liệu tham khảo (Chuẩn MLA)

- BTC IT Hackathon 2026. *Tập dữ liệu huấn luyện chuẩn `BTC-Base-1000` (1.000 bộ test Xếp hình bất quy tắc 2D)*. Trường Đại học Khoa học Tự nhiên, ĐHQG-HCM, 2026.
- ChiThanh-07. *IT-Hackathon-2026: Hệ sinh thái dữ liệu kiểm thử mở rộng `NestBench-4100` & Bộ kiểm toán EDA*. GitHub, 2026, https://github.com/ChiThanh-07/IT-Hackathon-2026.
- Gillies, Sean, et al. *Shapely: Manipulation and Analysis of Geometric Objects in Python*. Read the Docs, 2025, https://shapely.readthedocs.io.
- Harris, Charles R., et al. "Array Programming with NumPy." *Nature*, tập 585, 2020, tr. 357–362, https://doi.org/10.1038/s41586-020-2649-2.
- VinhTg. *xep-rap-song-song: Bộ kiểm thử biên chuẩn hóa 1.000 bộ (`BoundStress-1000`)*. GitHub, 2026, https://github.com/VinhTg/xep-rap-song-song.
