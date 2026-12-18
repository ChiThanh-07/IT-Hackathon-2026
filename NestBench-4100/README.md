# NestBench-4100 — Hệ sinh thái dữ liệu kiểm chuẩn mở rộng (IT Hackathon 2026)

Bộ dữ liệu kiểm thử mở rộng gồm **4.100 bài toán** xếp hình 2D bất quy tắc trên khổ vải chuẩn `6000 × 1500 mm`, được chuẩn hóa 100% theo quy định đề thi (≤ 40 mảnh/bộ, đa giác đơn 3–256 đỉnh, toàn bộ 7.427/7.427 loại hình tròn có bán kính nguyên dương `R ∈ ℤ+`, 0 bản trùng lặp SHA-256 trên tổng 5.100 tệp khi đối chiếu với `TRAIN/train` — `BTC-Base-1000`).

## Cấu trúc thư mục chuẩn hóa

| Phân tập chuẩn hóa | Quy mô | Quy ước tên tệp | Vai trò kiểm thử |
| :--- | :---: | :--- | :--- |
| **`Syn-Morph-1000/`** | 1.000 | `morph_0000.json` .. `morph_0999.json` | 8 lớp đa hình thái (`8 × 125`): biên cong ≤ 228 đỉnh, lõm sâu Chủ–Khách, mảnh vụn đa tỷ lệ, xoay chéo, thanh dài, hình sao & hỗn hợp tròn. |
| **`Syn-Adv-2000/`** | 2.000 | `adv_nfp_0000..0999.json`, `adv_strip_0000..0999.json` | 8 lớp kiểm thử đối kháng (`8 × 250`): nhánh `adv_nfp_*` (họ NFP trực giao/rời rạc) và nhánh `adv_strip_*` (họ nén dải/xếp khối liên tục). |
| **`Syn-Disk-100/`** | 100 | `disk_0000.json` .. `disk_0099.json` | 5 lớp thuần hình tròn (`5 × 20`, `R ∈ [8, 375] mm`): lưới lục giác, hai đỉnh, Apollonian, đĩa sát khổ khe 1 mm, bầy đĩa mật độ cao. |
| **`BoundStress-1000/`** | 1.000 | `train/lt_*.json` | 10 lớp kiểm thử biên cực trị (`10 × 100`): chạm trần 256 đỉnh, 30 loại mảnh, `U ≤ 280` (7.240 cá thể), độ đặc `0,091`, khe tròn 1 mm (`R ≤ 750 mm`), đối xứng cấm lật gương. |

> Báo cáo phân tích khám phá (EDA), quy trình chạy tái lập 4 bước, bảng kiểm toán `94/94 PASS`, biểu đồ và hồ sơ LaTeX/PDF nằm trọn trong thư mục [`../EDA/`](../EDA/README.md).
