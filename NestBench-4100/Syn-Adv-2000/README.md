# `Gen_test_2/` — Bộ 2.000 Test Khó Đối Kháng Chuyên Sâu (`1.000 lnk` + `1.000 dpv`)

Thư mục này chứa **2.000 bài test khó định dạng `.json`** được thiết kế trực tiếp dựa trên các điểm yếu kiến trúc của 2 bộ giải:
- **`lnk_0000.json` → `lnk_0999.json` (`1.000` test)**: Tập trung đánh chặn cơ chế nhảy mục tiêu `0,82·U` bước `-1`, lượng giác trực tiếp (`direct trigonometry`) không giảm đỉnh và tìm kiếm khả thi trên hình tròn/mảnh dài mỏng.
- **`dpv_0000.json` → `dpv_0999.json` (`1.000` test)**: Tập trung đánh chặn bộ góc rời rạc $k \cdot 90^\circ$ (`In4/In2/Hull4/Mbr4`), cơ chế đơn giản hóa phồng ngoài `0,25%`, xấp xỉ `10` hình tròn nội tiếp (*Polylabel*) và bùng nổ bộ đệm NFP khi có `18–23` loại mảnh khác nhau.

---

## 1. Kiểm duyệt đầu vào (`overfit_validator.py`)

Mỗi test trước khi lưu vào `Gen_test_2/` đều đã vượt qua **6 tầng kiểm duyệt (`overfit`)** trong [`overfit_validator.py`](overfit_validator.py) (`L = 6000`, `W = 1500`, `3–256` đỉnh CCW hợp lệ, không tự cắt, cạnh $\ge 0,5\text{ mm}$, $U \in [3, 55]$, và chứng minh xếp vừa ít nhất `1` bộ với khe $\ge 1,05\text{ mm}$):
- **Kết quả kiểm duyệt**: **`2.000 / 2.000` đạt (`0` lỗi)**; đã tự động loại bỏ **`950`** bản nháp không đạt chuẩn trong quá trình sinh.

---

## 2. Phân bố 8 Nhóm Test (250 test/nhóm = 2.000 test)

| # | Nhóm test | Phạm vi file | Số test | `U` TB | Loại/bộ TB | Đỉnh max | Mảnh/bộ TB | Có tròn |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 1 | **`LNK_82PCT_DENSITY_CLIFF`** | `lnk_0000`–`lnk_0249` | `250` | `49,44` | `7,7` | `50` | `13,9` | `214` |
| 2 | **`LNK_DIRECT_TRIG_HIGH_VERTEX`** | `lnk_0250`–`lnk_0499` | `250` | `15,21` | `6,9` | `248` | `13,6` | `0` |
| 3 | **`LNK_MULTI_SCALE_CIRCLES_CONCAVE`** | `lnk_0500`–`lnk_0749` | `250` | `21,84` | `9,6` | `98` | `35,4` | `250` |
| 4 | **`LNK_LONG_THIN_SWARM_360`** | `lnk_0750`–`lnk_0999` | `250` | `35,60` | `9,6` | `58` | `42,2` | `200` |
| 5 | **`DPV_NON_90_ANGLE_TRAP`** | `dpv_0000`–`dpv_0249` | `250` | `27,90` | `6,4` | `18` | `12,8` | `0` |
| 6 | **`DPV_OUTWARD_SIMPLIFY_SERRATION`** | `dpv_0250`–`dpv_0499` | `250` | `13,60` | `8,1` | `232` | `15,9` | `0` |
| 7 | **`DPV_POLYLABEL_THIN_CAVITY_TRAP`** | `dpv_0500`–`dpv_0749` | `250` | `37,60` | `8,2` | `74` | `21,6` | `229` |
| 8 | **`DPV_MANY_TYPES_NFP_EXPLOSION`** | `dpv_0750`–`dpv_0999` | `250` | `26,32` | `17,5` | `96` | `26,8` | `198` |

---

## 3. Tự kiểm duyệt lại toàn bộ thư mục

```bash
python Gen_test_2/overfit_validator.py Gen_test_2
```
