# BOLT Wallpaper 2.6 cho đề chung kết

Bộ giải dòng lệnh cho đơn hàng nhiều cỡ. Đây là bản phát triển riêng dựa trên nhánh wp26_bs_direct của [ITHackPackingSolver](https://github.com/lenamkhanhh/ITHackPackingSolver/tree/34acd8a2730e997bddfe6abd897f85a1b3e3c570/experiments/wallpaper_router) tại commit 34acd8a. Giữ ghi nhận tác giả và kiểm tra quyền chia sẻ trước khi công bố lại mã nguồn của nhóm. Xem thêm [ghi nhận thư viện của repo gốc](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/34acd8a2730e997bddfe6abd897f85a1b3e3c570/THIRD_PARTY.md).

## Chạy trên máy này

Mở RUN_10_BTC.cmd, chọn chế độ rồi nhập thời gian mong muốn cho mỗi file. Dữ liệu mặc định ở Downloads/dataset-FinalHackathon. Danh sách trong batch.py gồm 10 đơn ban đầu, bỏ qua dev3-105-pcs.json. Chọn chế độ all để chạy 30 lượt. Các lượt chạy tuần tự. Khi BGK chỉ định hướng, chỉ so sánh kết quả cùng chế độ.

Mở PowerShell trong thư mục này. Các lệnh sau là những cách gọi độc lập.

~~~powershell
python solve.py "../../dataset-FinalHackathon/V3207-BLUE.json" --mode free --seconds 90 --out runs/blue
python check.py "../../dataset-FinalHackathon/V3207-BLUE.json" runs/blue/plan_1.json --mode free
python batch.py --mode set --layers 80 --sets 8 --length 6000 --seconds 120
python batch.py --mode fixed --only 9968 228 --seconds 60
python solve.py "../../dataset-FinalHackathon/V3207-BLUE.json" --ratio S=1,M=2,L=2,XL=2 --mode set --seconds 30 --out runs/ratio
~~~

Khi chấm lại đơn có giới hạn, truyền đúng các cờ --sets, --layers và --length cho check.py. Mỗi lần chạy đơn lẻ nên chọn thư mục --out mới. Lệnh batch tự tạo thư mục theo thời gian. Dùng --data để đổi đường dẫn dữ liệu.

| Tham số | Ý nghĩa |
|---|---|
| --mode fixed | Toàn bộ giữ 0° |
| --mode set | Mỗi bộ cùng hướng 0° hoặc 180° |
| --mode free | Từng mảnh được chọn 0° hoặc 180° |
| --length | Chiều dài bàn tối đa theo mm |
| --sets | Tổng số bộ tối đa trên mỗi sơ đồ |
| --layers | Số lớp tối đa mỗi bàn trải |
| --seconds | Ngân sách mềm trên một đơn, mặc định 90 giây, có thể vượt do nén, chấm và ghi file |
| --columns | Số tỷ lệ đưa vào đợt sàng lọc đầu, mặc định 48 |
| --seed | Mặc định 42, có thể đổi để tìm bố cục khác |
| BOLT_THREADS | Biến môi trường cho spyrrow, mặc định tối đa 4 luồng |

Khổ W luôn đọc từ file. Khi bỏ trống giới hạn, report.json đề xuất giá trị đủ dùng cho từng phương án theo số lớp, số bộ và chiều dài lớn nhất thực tế. Không đặt trần bàn cắt mặc định. Khi không nhập --sets, phạm vi tìm tự điều chỉnh từ 6 đến 14 bộ dựa trên số mảnh trung bình mỗi bộ và bị chặn bởi tổng đơn. Tăng --sets và --columns để mở rộng. Những con số này là cấu hình khởi đầu, chưa được hiệu chỉnh trên dữ liệu dự thi.

## Kết quả

- plan_1.json là phương án có tổng mét vải nhỏ nhất đã tìm thấy. plan_2.json và plan_3.json là các phương án thay thế khi tìm đủ. Mỗi file chỉ chứa markers và placements.
- report.json cho biết số liệu, thông số đề xuất, thuật toán thắng trên từng sơ đồ và thời gian. Kiểm tra complete, three_options và danh sách plans. Chỉ sử dụng các file mà báo cáo hiện tại liệt kê. Nếu ít tỷ lệ khả thi, phương án bổ sung có thể chỉ khác cách chia bàn. Chương trình báo thiếu nếu không có đủ ba phương án.
- summary.csv so sánh 10 đơn. Hiệu suất gộp lấy tổng diện tích chi tiết chia tổng diện tích vải, có tính khổ W khác nhau. Cần xem số đơn không đạt trước.
- --ratio chỉ giác một sơ đồ, trả marker.json và marker_metrics.json. Đây là kết quả trung gian, không dùng chấm toàn đơn.

## Các thành phần

1. planner.py sinh tỷ lệ phối cỡ, lọc theo cận dưới diện tích và ưu tiên tỷ lệ khớp đơn. Dùng quy hoạch tuyến tính để xếp thứ tự ứng viên bổ sung theo giá đối ngẫu. Đây là sinh cột heuristic, không có chứng nhận tối ưu toàn cục.
2. strip.cpp và slate.hpp dùng biên dạng theo dải ngang và tìm hốc trống. Nhánh ghép cặp điều chỉnh từ discover_bs_slates của v2.6, thử 7 độ lệch đứng và ngưỡng cải thiện 1,025. tighten.hpp ép trái theo điểm đầu cuối của các cạnh trên từng đoạn giao theo trục y. geometry.py ghép các cụm cùng chiều hoặc quay cả cụm 180° khi được phép.
3. bolt.py chuyển direct_bs_solve và tile_v2 sang bài nhiều cỡ, gọi spyrrow bản chuẩn. Khi có từ 8 giây cho một sơ đồ, dùng khoảng 72% để dựng và phần còn lại để nén khi đủ thời gian. Đệm số học tối đa 0,003 mm cho spyrrow, không ép khe 1 mm. Mỗi bộ giữ đủ số lượng mảnh theo cặp size và id.
4. solve.py dùng chiều dài đo được làm giá từng cột. Bài toán nguyên chọn tổng số lớp từng sơ đồ sao cho số bộ mỗi cỡ nhân số lớp cộng lại đúng bằng đơn. Chia bàn sau khi xác định tổng lớp. Ưu tiên nén theo lượng vải còn có thể tiết kiệm nhân với số lớp, đồng thời thử tỷ lệ khác. Giữ phương án tốt nhất đã kiểm tra.
5. check.py kiểm tra riêng hình học, hướng, số lượng, giới hạn và tính lại hiệu suất. Ngưỡng 0,01 mm cho chồng lấn được xấp xỉ bằng co vùng giao vào trong 0,005 mm. Cần đối chiếu checker BTC nếu được cung cấp.
6. renest.py cung cấp hàm renest(data, placements, mode, locked=[0,3], angles={1:180}, sets=None, length=None). Đưa vào danh sách placements của đúng một sơ đồ. Chỉ số tính từ 0. Sau khi sửa tọa độ, thêm mảnh đó vào locked để giữ nguyên. angles chỉ dùng với free. Hàm trả về danh sách mảnh mới, cần chấm lại cả kế hoạch sau khi thay. Chưa tích hợp giao diện web.

## Cài lại trên máy khác

Dùng Python, g++ hỗ trợ C++17 và các thư viện trong requirements.txt. Thư viện strip.dll đã biên dịch cho Windows. Nếu đổi nền tảng hoặc sửa C++, biên dịch lại trước khi chạy.

~~~powershell
python -m pip install -r requirements.txt
python geometry.py
~~~

Các thành phần bên ngoài gồm [Spyrrow](https://github.com/PaulDL-RS/spyrrow), [Sparrow](https://github.com/JeroenGar/sparrow), [Jagua-rs](https://github.com/JeroenGar/jagua-rs), NumPy, SciPy/HiGHS và Shapely/GEOS. Đọc [đề chung kết](https://docs.google.com/document/d/1BrpsByQTJB5BOQNtbVwdt5wnYKi7borzgIzL2y0qc6k/edit?tab=t.0) và [nguồn dữ liệu BTC](https://github.com/miqua2308/dataset-FinalHackathon) trước khi dùng.
