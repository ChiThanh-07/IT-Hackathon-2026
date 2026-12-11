# Nesting solver (Sparrow-style) – IT Hackathon 2026
Pipeline: greedy chèn 1 bộ mới ở cuối dải vải -> co chiều dài dải 1% mỗi bước, cho phép chồng lấn tạm thời
-> GLS (Guided Local Search: trọng số tăng dần trên cặp va chạm, mỗi mảnh thử vị trí/góc xoay ngẫu nhiên
toàn cục + cục bộ + tinh chỉnh) cho tới khi hết vi phạm -> chấp nhận. Lặp cho n+1 bộ.
Hình học chính xác (khoảng cách đoạn-đoạn, độ sâu xuyên), khe g=1mm + biên 0.001mm; hình tròn xấp xỉ
đa giác ngoại tiếp 48 cạnh (an toàn). verify.py kiểm tra lại bằng Shapely (tròn thật).

## Giao diện HTML v2

Trên Windows, mở **Mo demo.bat**. Có thể chạy `python server.py` trong
thư mục này và mở http://127.0.0.1:8765/ nếu trình duyệt chưa tự mở.
Nhấn Ctrl+C trong cửa sổ dòng lệnh để dừng máy chủ.

Máy chủ cục bộ gọi trực tiếp bộ xếp C++ và tự biên dịch bằng g++ nếu cần.
Giao diện dùng trình chấm JavaScript cục bộ. Lệnh solve.py vẫn dùng
trình chấm Python riêng. Mười bộ test mẫu được đọc từ thư mục ../train.
