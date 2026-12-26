# BOLT Wallpaper 2.6 kết hợp lập kế hoạch cắt cho vòng chung kết

## Mục tiêu và dữ liệu

Với mỗi cỡ s, D[s] là số sản phẩm đặt và A[s] là tổng diện tích rập của một sản phẩm tính cả quantity. Một cột j gồm tỷ lệ a[j], bố cục đã qua kiểm tra và chiều dài L[j] đo từ x = 0 tới đỉnh xa nhất. k[j] là tổng số lớp dùng bố cục này.

- Tối thiểu hóa F = Σ L[j] k[j], tính bằng mm.
- Ràng buộc Σ a[j,s] k[j] = D[s] cho từng cỡ. k[j] nguyên không âm.
- Hiệu suất toàn đơn là 100 × Σ D[s] A[s] / (W F). Tổng diện tích rập cố định khi đơn được cắt đủ.
- Nếu trần lớp là N thì tách k lớp thành các bàn N lớp và một bàn cho số dư khác 0. Tách bàn không làm đổi F. Chỉ dùng phương án hợp lệ để so sánh.

## Các bước trong mã

1. Giữ nhánh B/S của [BOLT Wallpaper 2.6](https://github.com/lenamkhanhh/ITHackPackingSolver/tree/34acd8a2730e997bddfe6abd897f85a1b3e3c570/experiments/wallpaper_router). Bản chuyển thể dùng spyrrow tiêu chuẩn. Khóa góc theo từng mảnh hoặc từng bộ, không dùng nhánh Z xoay 360°. Chi tiết nhận dạng bằng cặp size và id. Một bộ trên mỗi sơ đồ được nhận dạng bằng set_id.
2. Lọc các tỷ lệ có cận dưới Σ a[j,s] A[s] / W vượt trần chiều dài. Sàng lọc nhanh bằng biên dạng C++, ghép đôi theo độ lệch đứng, lấp khoảng trống, dồn trái và xác thực lại trên đa giác thật.
3. Với sơ đồ a và k lớp, tính R = D − k a. Nếu R khác 0, tính g = gcd(R). Mỗi ước q của g cho tỷ lệ b = q R/g và h = g/q lớp. Đẳng thức k a + h b = D đúng từng cỡ. Chỉ giữ b qua giới hạn và kiểm tra hình học. Với đơn lớn, chỉ duyệt một phần miền k.
4. Giải MILP trên các cột đã đo. Nghiệm LP thư giãn cho giá đối ngẫu để ưu tiên thử các tỷ lệ mới. Dự đoán chiều dài bằng hiệu suất của tối đa bốn tỷ lệ lân cận. Giá dự đoán chỉ dùng để xếp thứ tự thử.
5. Thử thay hai sơ đồ a, b bằng c, d sao cho a + b = c + d. Với h lớp thay được, số mm tiết kiệm bằng h × (L[a] + L[b] − L[c] − L[d]). Nếu a = b chỉ thay được tối đa floor(k[a]/2) cặp. Thử sinh d còn thiếu rồi đo lại bằng xếp thật. Bước cải thiện chỉ chấp nhận mức tiết kiệm dương.
6. Ưu tiên các sơ đồ có nhiều vải thừa sau khi nhân số lớp. Giữ cố định một phần lõi, thử xếp lại đuôi dải và mảnh nhỏ. Chạy BOLT trực tiếp và nén tiếp khi đủ thời gian. Cập nhật kho cột, giải lại MILP và so sánh mọi phương án đã lưu theo chiều dài mới. Nghiệm đơn hàng cũ vẫn khả dụng khi bộ giải nguyên hết thời gian.
7. Chấm lại, ưu tiên ba kế hoạch khác tỷ lệ hoặc tổng số lớp. Nếu không đủ, có thể bổ sung cách chia bàn khác. Xem distinct_layer_plans để phân biệt. Không coi đổi thứ tự bàn là kế hoạch mới.

## Ví dụ kiểm tra bằng tay

Với D = (200,280,320,280), a = (1,2,2,2), k = 140, phần thiếu là (60,0,40,0). Khi g = 20 và q = 1, sơ đồ b = (3,0,2,0) cần 20 lớp. Nếu mỗi bàn tối đa 80 lớp, hai sơ đồ sử dụng [80,60] và [20]. Giảm 10 mm trên a tiết kiệm 1,4 m, cùng mức giảm trên b tiết kiệm 0,2 m. Ví dụ chỉ minh họa số lượng, chưa chứng minh bố cục nằm vừa bàn.

## Cách đọc báo cáo

- history lưu lượng vải của phương án tốt nhất theo từng vòng. savings_from_initial_m đo mức giảm so với phương án đầu trong cùng lượt chạy, không phải mức cải thiện so với BOLT gốc.
- suggested_ratio là tỷ lệ của sơ đồ đóng góp nhiều mét vải nhất trong phương án đầu bảng. Đây là gợi ý để người dùng mở chế độ giác riêng một sơ đồ.
- Kiểm tra complete, three_options, distinct_layer_plans, các giới hạn và số sản phẩm. Không dùng trung bình cộng hiệu suất các sơ đồ để xếp hạng.
- Không chứng minh tối ưu toàn cục. Ngân sách thời gian mềm và các hằng số sàng lọc cần được đo trên máy chạy. Checker cục bộ dùng xấp xỉ độ dày giao ở ngưỡng 0,01 mm.

## Cơ sở nghiên cứu

- [M’Hallah và Bouziri](https://doi.org/10.1111/itor.12104) về liên kết kế hoạch cắt với giác sơ đồ 2D.
- [Nunes và cộng sự](https://doi.org/10.1111/itor.70286) về kho sơ đồ phát triển thích nghi và MILP. Bản này đặt khớp đơn hàng là ràng buộc cứng theo đề.
- [Song và Bennell](https://doi.org/10.1057/jors.2013.44) về sinh cột cho chi tiết bất quy tắc. Quy tắc ước lượng ở đây là heuristic, không có bảo đảm tìm toàn bộ cột cải thiện.
- [Gardeyn và cộng sự](https://arxiv.org/abs/2509.13329) về nén dải và giải quyết va chạm bằng Sparrow.
- [Đề chính thức](https://docs.google.com/document/d/1BrpsByQTJB5BOQNtbVwdt5wnYKi7borzgIzL2y0qc6k/edit?tab=t.0) quy định ba chế độ hướng, giới hạn, chuẩn JSON, chỉ tiêu và xếp hạng.
