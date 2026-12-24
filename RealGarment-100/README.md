# RealGarment-100 — Bộ 100 Test Mảnh Rập Thực Tế Nhà Máy (Có Size Grading & Ràng Buộc Xoay B / S / Z)

Bộ dữ liệu **100 ca kiểm thử thực tế** (`RealGarment-100`) được trích xuất trực tiếp đường biên CAD từ **18 bộ ảnh mảnh rập thật** (quần jeans, quần cargo, quần jogger, quần tây, quần short, áo sơ mi, áo thun, áo khoác jean/kaki, áo vest/blazer, đầm, áo ghi-lê, mũ bucket) theo kích thước mm thực tế trên khổ vải chuẩn đề thi `6000 × 1500 mm`.

## 1. Phân bố 100 bài toán (từ đủ 18 bộ ảnh rập gốc)
- **Quần (`pants`, 32 ca):** Quần Jeans cổ điển, Quần Jeans Nam A0 (`QN112505`), Quần Jeans Nữ, Quần Túi Hộp Cargo, Quần Jogger, Quần Tây Công Sở.
- **Áo khoác & Blazer (`jacket`, 18 ca):** Áo Khoác Jean Nam, Áo Khoác Kaki, Áo Vest / Blazer Nữ.
- **Áo sơ mi (`shirt`, 17 ca):** Áo Sơ Mi Dài Tay, Áo Sơ Mi Ngắn Tay, Áo Sơ Mi / Áo Khoác CAD.
- **Áo thun (`tshirt`, 12 ca):** Áo Thun Ngắn Tay, Áo Thun Đồng Phục.
- **Đầm / Quần Short / Ghi-lê / Mũ (`21 ca`):** Đầm Nữ (6), Quần Short (5), Áo Ghi-lê (5), Mũ Bucket (5 — gồm chóp mũ hình tròn bán kính nguyên dương `radius`).

## 2. Quy tắc nhảy cỡ thực tế (Size Grading XS → XXL)
Mỗi ca được sinh theo cỡ đơn (`XS`, `S`, `M`, `L`, `XL`, `XXL`) hoặc đơn cắt nhiều cỡ ghép chung một bàn cắt (`S+M+L`, `M+L+XL`, `S+M+L+XL`) với hệ số nhảy cỡ chuẩn ngành may (cỡ lớn hơn luôn có kích thước rộng và dài lớn hơn cỡ nhỏ hơn):

| Cỡ | Hệ số rộng (ngực/eo/mông) | Hệ số dài (thân/ống) |
| :--- | :---: | :---: |
| `XS` | `0.88` | `0.94` |
| `S` | `0.94` | `0.97` |
| `M` (chuẩn) | `1.00` | `1.00` |
| `L` | `1.06` | `1.03` |
| `XL` | `1.12` | `1.06` |
| `XXL` | `1.18` | `1.09` |

## 3. Tham số ràng buộc xoay công nghiệp (`rotation_mode`: B / S / Z)
Theo chuẩn phần mềm giác sơ đồ công nghiệp (Lectra, Gerber, Optitex), mỗi tệp JSON chứa trường `"rotation_mode"` và `"rotation_spec"` (giữ nguyên tương thích ngược với các bộ giải chỉ đọc `L`, `W`, `pieces`):

| Chế độ | Số ca | Trong cùng 1 bộ (áo/quần) | Giữa các bộ khác nhau | Lật khối `180°` | Ứng dụng thực tế |
| :---: | :---: | :--- | :--- | :---: | :--- |
| **`B`** | `33` | Mọi mảnh cùng 1 chiều (`0°`) | Mọi bộ cùng 1 chiều (`0°`) | **Không** | Vải hoa văn 1 chiều, vải tuyết/nhung, wash định hướng |
| **`S`** | `34` | Mọi mảnh cùng 1 chiều | Được ngược chiều nhau (`0°` hoặc `180°`) | **Có** (lật nguyên bộ) | Quần jeans, áo sơ mi, áo khoác (tránh lệch ánh vải thân–tay) |
| **`Z`** | `33` | Xoay tự do từng mảnh | Xoay tự do từng mảnh | **Có** | Vải trơn không ánh, vải lót, quần short, mũ |

## 4. Kiểm định chất lượng tự động
- **Tuân thủ luật thi:** `100/100` ca đúng khổ `6000 × 1500 mm`, `sum(quantity) <= 40` (thực tế `2..38`), đa giác đơn không tự cắt (`3..256` đỉnh), bán kính hình tròn nguyên dương.
- **Trùng lặp SHA-256:** `0/100` bản trùng.
- **Chi tiết từng ca:** xem [manifest.json](manifest.json).
