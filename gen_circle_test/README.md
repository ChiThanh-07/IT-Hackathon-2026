# `gen_circle_test/` — Bộ 100 Test Thuần Hình Tròn (Pure-Circle Packing)

Thư mục này chứa **100 bài test định dạng `.json` chỉ gồm toàn bộ hình tròn** (`circle_0000.json` → `circle_0099.json`, `L = 6000 mm`, `W = 1500 mm`, khe cắt $\ge 1\text{ mm}$).

---

## 1. Kiểm duyệt đầu vào (`overfit_validator.py`)

Mỗi test trước khi lưu vào `gen_circle_test/` đều đã vượt qua:
- Kiểm tra thuần hình tròn (`100%` mảnh chỉ chứa `"radius"`, không có `"vertices"`).
- Đủ 6 tầng kiểm duyệt chuẩn đề thi (`L = 6000`, `W = 1500`, `r` hữu hạn trong `[5, 450] mm`, $U \in [3, 55]$, và chứng minh xếp vừa ít nhất `1` bộ với khe $\ge 1,05\text{ mm}$).
- **Kết quả kiểm duyệt**: **`100 / 100` đạt (`0` lỗi)**; đã tự động lọc bỏ **`27`** bản nháp lỗi trong quá trình sinh.

---

## 2. Phân bố 5 Nhóm Test Hình Tròn (20 test/nhóm = 100 test)

| # | Nhóm test | Phạm vi file | Số test | `U` TB | Số tròn/bộ TB | Dải bán kính `r` (mm) | Mục tiêu thử thách |
|---:|---|---|---:|---:|---:|---|---|
| 1 | **`UNIFORM_HEX_PACKING`** | `circle_0000`–`0019` | `20` | `17,75` | `9,0` | `84,58 – 206,12` | Xếp lưới lục giác chặt (giới hạn lý thuyết ~90,69% trừ khe 1 mm) |
| 2 | **`BIMODAL_LARGE_TINY`** | `circle_0020`–`0039` | `20` | `14,20` | `30,9` | `8,10 – 309,48` | Đĩa rất lớn kèm đàn tròn siêu nhỏ lọt vào khe tam giác giữa các đĩa lớn |
| 3 | **`MULTI_SCALE_APOLLONIAN`** | `circle_0040`–`0059` | `20` | `20,25` | `28,0` | `9,20 – 246,33` | 6–12 cấp bán kính theo cấp số nhân (kiểu Apollonian gasket) |
| 4 | **`NEAR_W_GAP_TRAPS`** | `circle_0060`–`0079` | `20` | `17,45` | `25,1` | `10,60 – 374,58` | Bẫy bán kính sát ước của `W = 1500` (`r ≈ 374,5 / 249,5 / 187 mm`), ép phải xếp so le lục giác để đủ khe 1 mm |
| 5 | **`MICRO_SWARM_HIGH_QTY`** | `circle_0080`–`0099` | `20` | `41,35` | `51,1` | `7,74 – 129,55` | Mật độ số lượng cực cao (`~51` tròn/bộ → `> 1.500` hình tròn trên tấm vải) |

---

## 3. Tự kiểm duyệt lại

```bash
python Gen_test_2/overfit_validator.py gen_circle_test
```
