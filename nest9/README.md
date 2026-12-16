# Nest9

Bản đóng gói từ Nest8 v8.22 cho Windows và Ubuntu. Giữ lõi nest8.cpp cùng các mô-đun xếp rập, nén, kiểm tra khe cắt và tối ưu hình tròn. Cần Python 3.12 và g++ hỗ trợ C++17.

## Chạy từ gốc repo

    python -m pip install -r nest9/requirements.txt
    python nest9/build.py
    python nest9/solver.py TRAIN/train/set_000499.json layout.json --seconds 110 --seed 1
    python nest9/verify.py TRAIN/train/set_000499.json layout.json

## Benchmark 1.000 bài BTC

Trong Actions, chọn **Nest9 - BTC TRAIN 1000 (20 x 50)** rồi chọn **Run workflow** trên main. Mỗi runner xử lý tuần tự 50 bài. Runner k lấy các chỉ số k, k+20, …, k+980. Tối đa 20 runner Ubuntu chạy đồng thời tùy hàng đợi của GitHub. Seed 1, 4 luồng spyrrow. Mỗi bài được yêu cầu 110 giây. Bộ giám sát ngoài ngắt sau 107 giây để dự phòng. Thời gian gồm khởi động và xuất bố cục, chưa gồm chấm lại. Lượt lỗi, thiếu nghiệm hoặc vượt hạn nhận 0 bộ và được ghi rõ trong CSV.

Tải **nest9-train-1000-final** để lấy CSV, JSON và Markdown. Báo cáo so sánh với demo_ver_7/benchmark_results/train_1000_benchmark.csv. Mỗi nhóm còn có artifact CSV riêng và artifact bố cục JSON kèm log. Nếu thiếu hoặc trùng bài, bước gộp báo lỗi.
