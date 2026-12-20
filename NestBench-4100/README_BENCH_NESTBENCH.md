# Hướng dẫn Hệ sinh thái Kiểm thử `NestBench-4100` & Quy trình Benchmark

Tài liệu này mô tả đầy đủ kiến trúc, bảng phân loại chuẩn hóa của **`NestBench-4100`** (`4.100` ca kiểm thử mở rộng đối chiếu với **`BTC-Base-1000`** — tổng mẫu kiểm định **`N = 5.100` ca**), quy trình phân tích khám phá **EDA** và hướng dẫn chạy benchmark cục bộ lẫn song song trên GitHub Actions.

---

## 1. Kiến trúc tổng thể `NestBench-4100`

Mọi ca bài toán trong `NestBench-4100` đều tuân thủ **100%** ràng buộc đầu vào của *IT Hackathon 2026*:
- Khổ tấm vải chuẩn: `L × W = 6.000 × 1.500 mm`, khe cắt tối thiểu `1 mm`, cấm lật gương.
- Mỗi bộ sản phẩm có tổng số mảnh `∑ q_i ≤ 40`; mỗi đa giác là đa giác đơn hợp lệ có từ `3` đến `256` đỉnh.
- Toàn bộ **`7.427 / 7.427`** loại hình tròn có bán kính nguyên dương `R ∈ ℤ+` (`mm`).
- Khử trùng lặp bằng mã băm **`SHA-256`** trên JSON đã chuẩn hóa khóa: **`0` bản trùng lặp** trên toàn bộ `5.100` tệp.

![Quy trình xây dựng và kiểm định NestBench-4100](EDA/figures/fig_0_workflow.png)

Hệ sinh thái được chia thành **2 nhánh bổ trợ** với **4 phân tập**, tổ chức theo từng thư mục nhóm hình học riêng biệt để tiện lọc, chạy benchmark tách lớp và báo cáo minh bạch:

```text
NestBench-4100/
├── Syn-Morph-1000/        # 1.000 ca — 8 nhóm hình thái × 125 ca
├── Syn-Adv-2000/          # 2.000 ca — 8 nhóm đối kháng × 250 ca (đã đổi tên chuẩn hóa)
├── Syn-Disk-100/          #   100 ca — 5 nhóm thuần hình tròn × 20 ca
└── BoundStress-1000/      # 1.000 ca — 10 nhóm kịch bản biên lt_* × 100 ca
```

---

## 2. Chi tiết các tập kiểm thử đã chia nhóm và đổi tên chuẩn hóa

### 2.1. Nhánh 1 — Bộ dữ liệu tổng hợp có kiểm soát (`NestBench-Syn`, `3.100` ca)

#### (a) `Syn-Morph-1000` (`NestBench-4100/Syn-Morph-1000/` — `8 nhóm × 125 = 1.000 ca`)

| Thư mục nhóm | Quy ước tên tệp | Số ca | Đặc trưng hình học chính |
| :--- | :--- | :---: | :--- |
| `morph_anti_trap/` | `morph_anti_trap_0001..0125.json` | `125` | Đa giác bẫy đối xứng và nén góc khó |
| `morph_concave_host_guest/` | `morph_concave_host_guest_0001..0125.json` | `125` | Khung lõm sâu dạng chủ–khách (Host–Guest) cho phép lồng mảnh vào hốc |
| `morph_high_vertex_curved/` | `morph_high_vertex_curved_0001..0125.json` | `125` | Đa giác biên cong uốn lượn nhiều đỉnh (`v ≤ 228`) |
| `morph_long_thin_interlock/` | `morph_long_thin_interlock_0001..0125.json` | `125` | Thanh dài mảnh đan cài cần định hướng góc chính xác |
| `morph_micro_fragments/` | `morph_micro_fragments_0001..0125.json` | `125` | Mảnh lớn kết hợp mảnh vụn chênh lệch diện tích lớn (`κ_A ≤ 743×`) |
| `morph_multiscale_circles/` | `morph_multiscale_circles_0001..0125.json` | `125` | Hỗn hợp đa giác và hình tròn đa kích thước (`60,4%` toàn phân tập) |
| `morph_oblique_non_ortho/` | `morph_oblique_non_ortho_0001..0125.json` | `125` | Mảnh xoay chéo phi trực giao (`0°/90°` không tối ưu) |
| `morph_star_organic_hybrid/` | `morph_star_organic_hybrid_0001..0125.json` | `125` | Hình sao, biên hữu cơ hỗn hợp nhiều nhánh lõm |

#### (b) `Syn-Adv-2000` (`NestBench-4100/Syn-Adv-2000/` — `8 nhóm × 250 = 2.000 ca`)

Toàn bộ `2.000` ca đối kháng được phân tách vào **8 thư mục nhóm hình học chuẩn hóa** theo đúng tính chất thử thách (bỏ hoàn toàn quy ước đặt tên nội bộ cũ, bảo toàn nguyên vẹn `100%` nội dung hình học và mã băm `SHA-256` từng ca):

| Thư mục nhóm (chuẩn hóa) | Quy ước tên tệp | Số ca | Thử thách trọng tâm đối với thuật toán xếp rập |
| :--- | :--- | :---: | :--- |
| `adv_high_density/` | `adv_high_density_0001..0250.json` | `250` | Mật độ cao sát trần diện tích (`U ≤ 62`), kiểm tra khả năng nén sát ngưỡng |
| `adv_high_vertex_curve/` | `adv_high_vertex_curve_0001..0250.json` | `250` | Đa giác biên cong nhiều đỉnh liên tục (`v ≤ 248`), tạo áp lực tính giao cắt |
| `adv_many_types/` | `adv_many_types_0001..0250.json` | `250` | Nhiều loại mảnh trong cùng một bộ (`m ≤ 20`), kiểm tra độ mở rộng tổ hợp |
| `adv_multiscale_circle_concave/` | `adv_multiscale_circle_concave_0001..0250.json` | `250` | Hỗn hợp đa giác hốc lõm sâu và hình tròn đa tỷ lệ bán kính |
| `adv_non_ortho_angle/` | `adv_non_ortho_angle_0001..0250.json` | `250` | Chi tiết xoay góc phi trực giao, phá vỡ giả định chỉ xoay `4` góc `0°/90°/180°/270°` |
| `adv_serrated_boundary/` | `adv_serrated_boundary_0001..0250.json` | `250` | Biên răng cưa mịn nhiều đỉnh dễ bị sai lệch diện tích nếu đơn giản hóa đa giác |
| `adv_sliver_swarm_360/` | `adv_sliver_swarm_360_0001..0250.json` | `250` | Nhóm thanh dài mảnh xoay tự do `360°` kết hợp mảnh nhỏ mật độ cao |
| `adv_thin_cavity/` | `adv_thin_cavity_0001..0250.json` | `250` | Đa giác có hốc lõm sâu và hẹp (`s̄` giảm tới `0,261`), kiểm tra năng lực lồng hốc |

#### (c) `Syn-Disk-100` (`NestBench-4100/Syn-Disk-100/` — `5 nhóm × 20 = 100 ca`)

| Thư mục nhóm | Quy ước tên tệp | Số ca | Đặc trưng phân bố hình tròn (`R ∈ [8; 375] mm`) |
| :--- | :--- | :---: | :--- |
| `disk_uniform_hex/` | `disk_uniform_hex_0001..0020.json` | `20` | Hình tròn kích thước đồng đều xếp chặt kiểu tổ ong lục giác |
| `disk_bimodal_large_tiny/` | `disk_bimodal_large_tiny_0001..0020.json` | `20` | Kết hợp hình tròn lớn và hình tròn nhỏ lấp khe trống |
| `disk_multiscale_apollonian/` | `disk_multiscale_apollonian_0001..0020.json` | `20` | Đa kích thước phân tầng (`κ_A ≤ 1.089×`) |
| `disk_near_width_gap_1mm/` | `disk_near_width_gap_1mm_0001..0020.json` | `20` | Hình tròn lớn sát khổ vải `W = 1.500 mm` yêu cầu chính xác khe `1 mm` |
| `disk_micro_swarm/` | `disk_micro_swarm_0001..0020.json` | `20` | Hình tròn cỡ nhỏ số lượng lớn (tối đa `2.720` mảnh theo trần diện tích) |

---

### 2.2. Nhánh 2 — Bộ kiểm thử biên cực trị (`BoundStress-1000`, `10 nhóm lt_* × 100 = 1.000 ca`)

Toàn bộ `1.000` ca trong `NestBench-4100/BoundStress-1000/` được phân tách rõ ràng thành **10 thư mục `lt_*`** (mỗi thư mục đúng `100` ca):

| Thư mục nhóm (`lt_*`) | Quy ước tên tệp | Số ca | Kịch bản kiểm thử biên cực trị |
| :--- | :--- | :---: | :--- |
| `lt_bien_nhieu_dinh/` | `lt_bien_nhieu_dinh_001..100.json` | `100` | Đa giác biên nhiều đỉnh chạm trần đề thi (`v = 256` đỉnh) |
| `lt_chenh_kich_thuoc/` | `lt_chenh_kich_thuoc_001..100.json` | `100` | Chênh lệch kích thước cực trị (`κ_A` lên tới `89.630×`, `s̄` xuống tới `0,091`) |
| `lt_dinh_thang_hang/` | `lt_dinh_thang_hang_001..100.json` | `100` | Đa giác có nhiều đỉnh thẳng hàng (`v ≤ 256`) và mật độ bộ rất cao (`U ≤ 250`) |
| `lt_luoi_tron/` | `lt_luoi_tron_001..100.json` | `100` | Lưới hình tròn đều & hai cỡ hình tròn xếp khít |
| `lt_nhieu_loai/` | `lt_nhieu_loai_001..100.json` | `100` | Số loại mảnh trong một bộ chạm ngưỡng tối đa (`m ≤ 30` loại) |
| `lt_rang_long/` | `lt_rang_long_001..100.json` | `100` | Chi tiết biên răng cưa lồng khớp yêu cầu căn biên chặt |
| `lt_rap_trai_phai/` | `lt_rap_trai_phai_001..100.json` | `100` | Các cặp rập đối xứng trái–phải kiểm định ràng buộc cấm lật gương |
| `lt_tron_khe_1mm/` | `lt_tron_khe_1mm_001..100.json` | `100` | Hình tròn bán kính lớn (`R ≤ 750 mm`) sát khổ vải với khe cắt đúng `1 mm` |
| `lt_tron_trong_rap_L/` | `lt_tron_trong_rap_L_001..100.json` | `100` | Hình tròn lồng trong khung chữ L (`U ≤ 280`, tối đa `7.240` mảnh theo trần diện tích) |
| `lt_xoay_cheo/` | `lt_xoay_cheo_001..100.json` | `100` | Đa giác xoay chéo liên tục ở các góc bất kỳ |

---

## 3. Tóm tắt kết quả Kiểm định EDA (`N = 5.100` ca)

| Chỉ tiêu đặc trưng | `BTC-Base-1000` | `NestBench-Syn` (`3.100`) | `BoundStress-1000` (`1.000`) | Tổng `NestBench-4100` |
| :--- | :---: | :---: | :---: | :---: |
| Số ca / Trùng lặp `SHA-256` | `1.000 / 0` | `3.100 / 0` | `1.000 / 0` | **`4.100 / 0`** |
| Hợp lệ quy định đề thi | `100%` | `100%` | `100%` | **`100%`** |
| Ca có hình tròn (`R ∈ ℤ+`) / Thuần tròn | `0,0% / 0,0%` | `57,9% / 3,2%` | `55,0% / 20,0%` | **`57,2% / 7,3%`** |
| Đa giác lõm sâu (`s̄ < 0,72`) | `0,0%` | `54,7%` | `20,1%` | **`46,2%`** |
| Xoay chéo phi trực giao (`ρ_axis < 0,30`) | `0,0%` | `88,6%` | `13,7%` | **`70,4%`** |
| Đa giác nhiều đỉnh (`v ≥ 120`) | `0,0%` | `22,0%` | `15,0%` | **`20,3%`** |
| Mật độ cao (`U > 30`) | `22,1%` | `32,5%` | `61,9%` | **`39,7%`** |
| Tỷ lệ hình học mở rộng (`G3 + G4 + G5`) | `0,0%` | **`97,3%`** | **`70,0%`** | **`90,7%`** |
| Đỉnh `max v` / Loại `max m` / Miền `R` (`mm`) | `96 / 16 / —` | `248 / 20 / [7; 375]` | `256 / 30 / [1; 750]` | **`256 / 30 / [1; 750]`** |

![So sánh cơ cấu hình học mở rộng G1–G5](EDA/figures/fig_5_advantage_profile.png)

Xem đầy đủ 6 biểu đồ EDA độ phân giải cao và bảng phân vị chi tiết tại **[`EDA/README.md`](EDA/README.md)**.

---

## 4. Hướng dẫn chạy Kiểm định EDA & Benchmark `NestBench-4100`

### 4.1. Cài đặt môi trường tối thiểu

```bash
pip install -r nest9/requirements.txt
pip install matplotlib numpy shapely
```

### 4.2. Chạy kiểm toán độc lập `5.100` ca & tái tạo biểu đồ EDA

```bash
# Kiểm định toàn bộ 5.100 tệp JSON trực tiếp từ ổ cứng (kỳ vọng: 94/94 PASS)
python NestBench-4100/EDA/verify_eda_audit.py

# Tái xuất CSV/JSON thống kê và 4 biểu đồ phân tích lõi trong EDA/figures/
python NestBench-4100/EDA/run_eda.py
```

### 4.3. Chạy Benchmark cục bộ với bộ giải `nest9`

```bash
# Bước 1: Biên dịch các module C++17 của bộ giải
python nest9/build.py

# Bước 2: Chạy thử 1 ca bất kỳ (ví dụ 1 ca trong nhóm lt_tron_trong_rap_L hoặc adv_thin_cavity)
python nest9/solver.py NestBench-4100/BoundStress-1000/lt_tron_trong_rap_L/lt_tron_trong_rap_L_001.json out.json --seconds 110 --seed 1
python nest9/verify.py NestBench-4100/BoundStress-1000/lt_tron_trong_rap_L/lt_tron_trong_rap_L_001.json out.json

# Bước 3: Chạy theo shard (1/20 tổng số ca của từng suite)
# Các giá trị --suite hợp lệ: train | syn_morph | syn_adv | syn_disk | bound_stress | nestbench_all
python nest9/benchmark.py --shard 0 --suite bound_stress --seconds 110 --seed 1
python nest9/benchmark.py --shard 0 --suite syn_adv --seconds 110 --seed 1
```

### 4.4. Chạy Benchmark song song `20` máy ảo trên GitHub Actions

Repository cấu hình sẵn 2 workflow chạy song song **20 runners `ubuntu-latest`**:
1. **[`.github/workflows/nest9_train.yml`](../.github/workflows/nest9_train.yml)** — Chọn một trong các bộ `train`, `syn_morph`, `syn_adv`, `syn_disk`, `bound_stress`, đặt `seconds = 110` và bấm **Run workflow**.
2. **[`.github/workflows/nest9_boundstress_1000.yml`](../.github/workflows/nest9_boundstress_1000.yml)** — Chạy trọn bộ `1.000` ca `BoundStress-1000`, tự động tổng hợp bảng phân rã theo **10 nhóm `lt_*`** vào Job Summary và lưu artifact kết quả CSV/JSON.

> **Nguyên tắc báo cáo kết quả:** Do quy mô các phân tập khác nhau (từ `100` ca ở `Syn-Disk-100` tới `2.000` ca ở `Syn-Adv-2000`), mọi đánh giá hiệu năng cần báo cáo tách riêng từng phân tập và từng nhóm hình học thay vì chỉ gộp một con số trung bình duy nhất.
