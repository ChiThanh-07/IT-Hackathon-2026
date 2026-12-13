# `Gen_test/` — Bộ 1.000 Test Khó Đối Kháng (Adversarial Hard Benchmark)

Thư mục này chứa **1.000 bài test khó định dạng `.json`** (`gen_0000.json` → `gen_0999.json`) tuân thủ nghiêm ngặt quy định đề thi IT Hackathon 2026 (`L = 6000 mm`, `W = 1500 mm`, khe cắt $\ge 1\text{ mm}$, `3–256` đỉnh/đa giác, đa giác đơn CCW hợp lệ, không lật gương).

---

## 1. Bộ Kiểm Duyệt Đầu Vào (`overfit_validator.py`)

Mỗi test trước khi được ghi vào `Gen_test/` đều phải vượt qua **6 tầng kiểm duyệt (`overfit`)** trong [`overfit_validator.py`](overfit_validator.py):
1. Đúng khóa gốc `{"L": 6000, "W": 1500, "pieces": [...]}` và `id` duy nhất.
2. Mỗi mảnh chỉ chứa duy nhất `"vertices"` **hoặc** `"radius"` (không chứa đồng thời cả hai).
3. Đa giác đơn hợp lệ (`Shapely is_valid & is_simple`), chiều CCW, diện tích $\ge 25\text{ mm}^2$, cạnh nhỏ nhất $\ge 0,5\text{ mm}$, số đỉnh trong `[3, 256]`.
4. Hình tròn có bán kính hữu hạn trong `[5, 450] mm`.
5. Cận trên $U \in [3, 55]$ và tổng số mảnh/bộ $\in [5, 65]$.
6. **Chứng minh khả thi xây dựng (Constructive 1-Set Shelf-Pack)**: xác nhận tồn tại ít nhất `1` bộ hoàn chỉnh xếp vừa vào tấm `6000 × 1500 mm` với khe $\ge 1,05\text{ mm}$.

- **Kết quả kiểm duyệt**: **`1.000 / 1.000` đạt (`0` lỗi)**; đã tự động lọc bỏ **`33`** bản nháp không đạt chuẩn trong quá trình sinh.

---

## 2. Phân bố 8 Nhóm Test Khó (125 test/nhóm = 1.000 test)

| # | Nhóm test (`manifest.json`) | Phạm vi file | Số test | `U` TB | Đỉnh max | Mảnh/bộ TB | Có hình tròn | Mục tiêu thử thách thuật toán |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | **`HIGH_VERTEX_CURVED`** | `gen_0000`–`gen_0124` | `125` | `9,82` | `228` | `15,9` | `63` | Đường cong sóng / Fourier `90–228` đỉnh gây áp lực lớn lên thuật toán giảm đỉnh & NFP |
| 2 | **`MULTI_SCALE_CIRCLES`** | `gen_0125`–`gen_0249` | `125` | `16,08` | `80` | `35,5` | `125` | Nhiều hình tròn đa kích cỡ (`r = 8–220 mm`) trộn với đa giác lõm |
| 3 | **`CONCAVE_HOST_GUEST`** | `gen_0250`–`gen_0374` | `125` | `35,24` | `82` | `20,4` | `90` | Mảnh Host chữ C, U, E, L có hốc sâu kèm Guest nhỏ/tròn lồng vào hốc |
| 4 | **`MICRO_FRAGMENTS`** | `gen_0375`–`gen_0499` | `125` | `35,37` | `62` | `47,9` | `108` | Cực nhiều mảnh vụn (`~48` mảnh/bộ → tới `>1.200` mảnh trên tấm vải) |
| 5 | **`OBLIQUE_TILTED_NON_ORTHO`** | `gen_0500`–`gen_0624` | `125` | `20,00` | `8` | `17,2` | `0` | Mảnh xoay sẵn góc nghiêng lẻ (`13°–74°`), phá giả định xoay $k \cdot 90^\circ$ |
| 6 | **`LONG_THIN_SLIVERS_INTERLOCK`** | `gen_0625`–`gen_0749` | `125` | `15,30` | `88` | `19,3` | `0` | Thanh răng cưa, dải dài mảnh (`420–1250 mm × 18–55 mm`) cần cài khớp chéo |
| 7 | **`WEIRD_STAR_ORGANIC_HYBRID`** | `gen_0750`–`gen_0874` | `125` | `16,32` | `120` | `19,3` | `93` | Sao `5–11` cánh, bánh răng, chữ thập, tạ đôi, hình hữu cơ kỳ dị + tròn |
| 8 | **`ANTI_SOLVER_TRAPS`** | `gen_0875`–`gen_0999` | `125` | `28,88` | `154` | `26,2` | `125` | Kết hợp bẫy chiều cao `741–749 mm` (chặn xếp chồng 2 hàng), lõm nhiều đỉnh, góc lẻ, tròn đa cỡ & mảnh vụn |

---

## 3. Tự kiểm tra lại toàn bộ thư mục

```bash
python Gen_test/overfit_validator.py Gen_test
```
