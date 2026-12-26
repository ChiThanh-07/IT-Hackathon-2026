# Giác sơ đồ và lập kế hoạch cắt

Web app vòng chung kết IT Hackathon 2026 của đội **Khô Gà Xé Sợi**. Từ khổ vải, đơn hàng và bộ rập, trang phối cỡ, giác từng sơ đồ, so sánh ít nhất 3 phương án và xuất kế hoạch cắt. `index.html` là trang giới thiệu, `ban-cat.html` là phần mềm.

> Bộ xếp trong `js/solver.js` là bản tạm để giao diện có số liệu thật. Thuật toán của đội sẽ thay vào tệp này.

## Chạy

```sh
cd finals_web
python serve.py
```

Mở <http://127.0.0.1:8150>. Trang chỉ gồm tệp tĩnh và không gọi ra mạng, nên có thể đưa lên GitHub Pages hoặc bất kỳ máy chủ tĩnh nào.

## Kiểm tra

```sh
cd finals_web
node --test
```

Bài kiểm tra gồm ví dụ 1 của đề, từng lỗi ở mục 6, và 10 bộ dữ liệu của ban tổ chức với ba nhóm thiết lập. Cần Node 22 trở lên, không phải cài thêm gói nào.

## Chức năng theo đề

| Mục | Trên trang |
| --- | --- |
| 1.2 | Lập kế hoạch cắt, so sánh phương án, tự chọn phương án hợp lệ có hiệu suất cao nhất |
| 1.2, 3.1 | Nhập số lớp tối đa, số bộ tối đa, chiều dài bàn cắt; ô trống thì trang đề xuất |
| 1.2, 4 | Ba chế độ chiều hướng; đặt 0° hoặc 180° cho từng chi tiết ở chế độ tự do |
| 1.2 | Kéo, xoay, khóa, bỏ ra, hoàn tác, giác lại phần chưa khóa, báo bộ thiếu chi tiết |
| 1.3 | Giác một sơ đồ theo số bộ tự nhập hoặc được gợi ý |
| 3.2 | Hình sơ đồ, 8 chỉ tiêu, JSON kết quả, báo cáo HTML in được ra PDF |
| 6 | Kiểm tra mọi điều kiện, sai số 0,01 mm; mở lại được JSON kết quả để kiểm tra |

## Thay thuật toán

Trang chỉ gọi ba hàm trong `js/solver.js`, kiểu dữ liệu ghi ở đầu tệp:

- `solve(problem, settings, progress)` trả ít nhất 3 phương án.
- `nest(problem, sets, settings, locked)` giác một sơ đồ và giữ nguyên các chi tiết đã khóa.
- `suggestCounts(problem, settings)` gợi ý số bộ mỗi cỡ.

Sau khi thay, chạy `node tools/story.js` để trang giới thiệu dùng sơ đồ và số liệu mới.

`js/worker.js` chạy hai hàm đầu ngoài luồng giao diện. Nếu thuật toán viết bằng Python hay Rust, đổi `js/worker.js` để gọi tới máy chủ của đội. 
Khi `finals_core` xong, `js/worker.js` gọi một máy chủ Python bọc `finals_core.pipeline`. Tên tương ứng:

| Trang | `finals_core` |
| --- | --- |
| `solve` | `pipeline.solve_order` |
| `nest` không có chi tiết khóa | `pipeline.nest_single_marker` |
| `nest` có `locked` | `nesting.renest_with_locks` |
| `suggestCounts` | `cop.suggest_ratio` |
| `mode`: `one`, `set`, `free` | `one_way`, `bundle_one_way`, `free_180` |
| `maxLayers`, `maxSets`, `tableLength` | `max_plies`, `max_sets`, `max_table_len` |
| `angles` | `custom_piece_angles` |

JSON kết quả của `finals_core` đọc được ngay bằng `fromResult()` trong `js/plan.js`, hoặc mở bằng nút "Mở JSON kết quả".

Trang luôn kiểm tra lại kết quả bằng `check()` trong `js/plan.js`, không tin sẵn vào thuật toán.

## Mã nguồn có sẵn và AI

- Từ sản phẩm vòng loại của đội ([xep-rap-song-song](https://github.com/VinhTg/xep-rap-song-song)): phông chữ, màu sắc, bố cục trong `style.css` và cảnh vải 3D trong `js/cloth.js`; cách kể chuyện theo thanh cuộn của trang giới thiệu.
- Vải, bìa rập, phấn, da và chỉ trong `js/fabric.js` vẽ bằng mã, không dùng ảnh ngoài.
- Thư viện: [three.js](https://threejs.org) (MIT). Phông: Bricolage Grotesque và Shrikhand VN (OFL). Giấy phép kèm trong `vendor/` và `fonts/`.
- Dữ liệu: [dataset-FinalHackathon](https://github.com/miqua2308/dataset-FinalHackathon) của ban tổ chức, bản `988dae4`.
- AI: Claude Code viết phần lớn mã giao diện, trang giới thiệu, bộ kiểm tra, bộ xếp tạm và bài kiểm tra theo yêu cầu của đội.
