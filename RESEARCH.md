# Nghiên cứu Kỹ thuật & Tài liệu Tham khảo (Research & Methodology)

Tài liệu này tổng hợp các kỹ thuật hình học tính toán, học tăng cường trực tuyến (Online RL / Bandit), tối ưu metaheuristic và các bài báo khoa học đa lĩnh vực đã được nghiên cứu để thiết kế bộ giải **IT Hackathon 2026**.

---

## 1. Các kỹ thuật đã sử dụng & Cách kết hợp

Bài toán xếp rập 2D yêu cầu giải quyết đồng thời hai mâu thuẫn: **(1) độ chính xác hình học tuyệt đối** ($d \ge 1\text{ mm}$, sai số $\le 10^{-6}\text{ mm}$ với đa giác tới 256 đỉnh + hình tròn) và **(2) tối đa hóa mật độ xếp trong thời gian thực $\le 120\text{ s}$**. Do đó, kiến trúc hệ thống kết hợp **6 lớp kỹ thuật**:

1. **Hình học giải tích chính xác + Spatial Hash Grid (`24 × 6` ô)**
   - Hình tròn được kiểm tra va chạm giải tích trực tiếp qua khoảng cách tâm–tâm và tâm–cạnh (không xấp xỉ đa giác), giúp giảm độ phức tạp từ $O(m^2)$ xuống $O(1)$ / $O(m)$.
   - Sử dụng lưới băm không gian để lọc ứng viên nhanh, đồng thời luôn gọi `gridRebuild()` ngay khi mảnh dịch chuyển trong `compactPass()` và xác thực `allValid()` trước khi xuất nghiệm.
2. **Online Multi-Armed Bandit (`UCB1`) chọn chiến lược dựng hình**
   - Thay vì cố định một thứ tự xếp duy nhất, bộ giải duy trì $6$ "cánh tay" chiến lược: xếp toàn cục giảm dần theo diện tích (`ORDER_MODE=0`), nhiễu thứ tự log-normal (`ORDER_NOISE = 0.10, 0.28`), ưu tiên mảnh cồng kềnh/lõm theo tích bán kính–kích thước (`ORDER_MODE=2`), và xếp theo sóng từng bộ (`ORDER_MODE=1`).
   - Hệ số UCB1 tự cập nhật phần thưởng chuẩn hóa theo tỷ số độ dài $\min(1.15, L / L_{\text{used}})$ sau mỗi lần dựng, tự động dồn ngân sách thời gian về chiến lược hiệu quả nhất cho từng loại đề cụ thể.
3. **Phát hiện hốc lõm & Gieo mầm lân cận (Cavity-Seeded + Neighbor-Boundary NFP Proxy)**
   - Với mỗi góc xoay của đa giác lõm/hình sao, thuật toán quét lưới $13 \times 13$ bên ngoài đa giác nhưng nằm trong bao chữ nhật để lưu tối đa $8$ tâm hốc lõm sâu (`pocketSeeds`), ưu tiên đặt hình tròn và mảnh nhỏ vào bên trong hốc.
   - `30%` mẫu tìm kiếm được gieo trực tiếp sát biên phải/trên/dưới của các mảnh đã đặt (xấp xỉ nhanh tập tiếp xúc của *No-Fit Polygon*).
4. **Frontier-Slide Probes & Trượt thích ứng đa hướng**
   - Gieo mẫu chắc chắn hợp lệ ngay bên phải đường biên `curMaxX` tại $5$ cao độ $\times$ $4$ góc trực giao, trượt sang trái (`-1, 0`), trượt đứng (`0, ±1`) với bước nhảy thích ứng nhân đôi, và trượt chéo (`-0.707, ±0.707`).
   - Mảnh thắng cuộc được vi chỉnh thêm góc xoay cục bộ ($\pm 0.04, \pm 0.015\text{ rad}$) để ôm khít đường cong.
5. **Leo tăng dần (`tryInsert`) + Nới lỏng chồng lấn kiểu Sparrow (`GLS`)**
   - Kế thừa ý tưởng của *Sparrow* (Gardeyn et al., 2025) và *Imamichi et al.*: chèn tăng dần từng bộ hoàn chỉnh vào các khoảng trống sẵn có; các mảnh chưa đặt được thả vào kèm chồng lấn tạm thời và giải phóng bằng **Guided Local Search (GLS)** với trọng số phạt động cho từng cặp va chạm.
6. **Kiến trúc Hybrid Python 3 + C++**
   - Python 3 phụ trách giao diện Web (`server.py`), chuyển đổi định dạng (`conv.py`), kiểm tra chuẩn Hình học (`verify.py` dùng `Shapely` + `STRtree` + `NumPy`) và chạy benchmark song song (`bench.py`).
   - C++ (`nest5.cpp` / `nest6.cpp`) thực thi lõi tính toán hình học tốc độ cao.

---

## 2. Danh mục Tài liệu Tham khảo Đa lĩnh vực (21 Bài báo tiêu biểu)

### Nhóm A: May mặc, Da giày & Xếp hình bất quy tắc 2D (NFP, Khoảng cách tách & Độ sâu xuyên thấu)
1. **E. K. Burke, J. Hellier, G. Kendall, G. Whitwell** — *"Complete and robust no-fit polygon generation for the irregular stock cutting problem"*, *European Journal of Operational Research*.
2. **J. A. Bennell, X. Song** — *"A comprehensive and robust procedure for obtaining the no-fit polygon using Minkowski sums"*, *Computers & Operations Research*.
3. **J. A. Bennell, J. F. Oliveira** — *"The geometry of nesting problems: a tutorial"*, *European Journal of Operational Research*.
4. **T. Imamichi, H. Nagamochi, T. Ibaraki** — *"An iterated local search algorithm based on nonlinear programming for the irregular strip packing problem"*, *EURO Journal on Computational Optimization*.
5. **V. Milenkovic, Z. Li** — *"Compaction and separation algorithms for non-convex polygons and their applications"*, *European Journal of Operational Research*.
6. **J. Egeblad, B. K. Nielsen, A. Odgaard** — *"Fast neighborhood search for two- and three-dimensional nesting problems"*, *European Journal of Operational Research*.
7. **A. Elkeran** — *"A new approach for sheet nesting problem using guided cuckoo search and pairwise clustering"*, *European Journal of Operational Research* (2013).
8. **A. A. S. Leao et al.** — *"Irregular packing problems: A review of mathematical models"*, *European Journal of Operational Research* (2020).
9. **J. Gardeyn, G. Vanden Berghe, T. Wauters** — *"An open-source heuristic to reboot 2D nesting research"*, *arXiv* (2025) — Thuật toán `sparrow` & `jagua-rs`.
10. *"Improved Sliding Algorithm for Generating No-Fit Polygon in the 2D Irregular Packing Problem"*, *MDPI* (2022).
11. *"2D Irregular Optimization Nesting Method based on Adaptive Probabilistic Genetic Simulated Annealing Algorithm"*, *Computer-Aided Design and Applications* (2021).

### Nhóm B: Cơ khí hàn, Cắt tấm Laser & Robot công nghiệp (SDF & Khoảng cách an toàn)
12. *"A distributed variable density path search and simplification method for industrial manipulators with end-effector's attitude constraints"*, *Frontiers of Information Technology & Electronic Engineering* (Springer) — Distributed Signed-Distance-Field (DSDF) cho robot hàn & phun sơn.
13. *"Path Planning Methodology for Multi-Layer Welding of Intersecting Pipes Considering Collision Avoidance"*, *Robotica* (Cambridge University Press).
14. *"Collision-Free Path Planning for Multi-Pass Robotic Welding"*, *IEEE 20th Conference on Emerging Technologies & Factory Automation (ETFA)*.
15. *"Robot Path Planning in Multi-Pass Weaving Welding for Thick Plates"*, *Robotic Welding, Intelligence and Automation* (Springer).

### Nhóm C: Lắp ráp cơ khí, CAD, Robot học & Đồ họa tính toán (GJK, EPA & Active Learning)
16. **E. G. Gilbert, D. W. Johnson, S. S. Keerthi** — *"A Fast Procedure for Computing the Distance Between Complex Objects in Three-Dimensional Space"*, *IEEE Journal of Robotics and Automation* (1988) — Thuật toán GJK.
17. **G. van den Bergen** — *"Proximity Queries and Penetration Depth Computation on 3D Game Objects"* (GDC 2001) & *Collision Detection in Interactive 3D Environments* — Thuật toán EPA.
18. **Y. J. Kim, M. C. Lin, D. Manocha** — *"DEEP: Dual-space expansion for estimating penetration depth between convex polytopes"* (2002).
19. **S. Redon, M. C. Lin** — *"A Fast Method for Local Penetration Depth Computation"*, *Journal of Graphics Tools* (2006).
20. **J. Pan, S. Chitta, D. Manocha** — *"FCL: A General Purpose Library for Collision and Proximity Queries"*, *IEEE ICRA* (2012).
21. **J. Pan, X. Zhang, D. Manocha** — *"Efficient Penetration Depth Approximation using Active Learning"*, *ACM Transactions on Graphics / SIGGRAPH Asia* (2013).
