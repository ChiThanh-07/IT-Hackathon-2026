# Demo nâng cấp OCC

Bản nâng cấp dùng Ordered Contact-driven Construction theo tài liệu
Thuật_toán_demo_version_2.pdf. Chọn **OCC + GLS** để co dải khi cần hoặc
**Chỉ OCC** để kiểm tra riêng thuật toán dựng bố cục.

## Mở giao diện
Chạy `Mo demo.bat`. Giao diện chạy tại http://127.0.0.1:8766/ và dùng
10 test từ thư mục ../train. Thời gian và seed có thể chỉnh trên giao diện.
K = 0 dùng 12 mẫu mỗi loại lúc đầu, tăng khi các lượt thử bị kẹt (tối đa 120).
K từ 1 đến 300 buộc dùng số mẫu cố định.

## Thuật toán
OCC dùng góc vuông và góc song song các cạnh dài, lấy mẫu quanh biên đang
xếp và trên toàn dải. Ứng viên khả thi được trượt lên trên–trái, sau đó
chọn điểm nhỏ nhất trong tất cả loại còn thiếu. Điểm dùng công thức trong
PDF. Các mảnh cùng loại được đánh nhãn bộ theo thứ tự xuất hiện. Khi có
nhiều chỗ trống, bản này thử nhảy vài bộ dựa trên mật độ hiện tại. Nếu
mục tiêu đó thất bại, chương trình quay lại thử n+1. Bước GLS giữ một lượt
sửa tối đa 2 giây mỗi lần co để dành thời gian cho nhiều cách dựng.

## Đo đối chứng
Chạy `python -B benchmark.py --seconds 5 --seeds 1 2` với hai binary đã
biên dịch và đã cài Shapely/NumPy. Kết quả JSON được đọc trên giao diện.
Đối chứng dùng cùng test và seed, bắt đầu từ vải trống, chạy tuần tự và
đổi thứ tự hai phiên bản giữa các lượt. Lời giải được chấm bằng verify.py.
