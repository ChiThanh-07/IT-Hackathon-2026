# Lộ trình Cải tiến Thuật toán & Giao diện Demo (Demo model → `demo_ver_6`)

Tài liệu này tổng hợp chi tiết các **điểm nghẽn đã phát hiện** và **giải pháp cải tiến qua từng phiên bản** trong quá trình xây dựng hệ thống tối ưu xếp hình bất quy tắc 2D cho **IT Hackathon 2026**.

---

## 1. `Demo model` (Prototype ban đầu — JavaScript / Python RL)
- **Hướng tiếp cận:** Thử nghiệm nguyên lý Bottom-Left-Fill, mô phỏng RL/MDP và giao diện trực quan hóa sơ đồ cắt ban đầu.
- **Điểm nghẽn:** Tốc độ tính toán hình học trên Python/JS thuần chậm gấp 20–100 lần C++ khi gặp đa giác nhiều đỉnh (tới 256 đỉnh) và số mảnh lớn, khó đạt nhiều bộ trong giới hạn $\le 120\text{ s}$.

## 2. `Demo_ver_2` (`nest.cpp` — OCC + GLS)
- **Giải pháp cải tiến:** Chuyển lõi tính toán hình học sang **C++17 (`-O3`)**, kết hợp pha dựng có trật tự (OCC) và **Guided Local Search (GLS)** nới lỏng chồng lấn tạm thời.
- **Điểm nghẽn:** Chưa tối ưu cho đa giác cong/nhiều đỉnh và hình tròn giải tích; còn bỏ sót nhiều khoảng trống trên đề hỗn hợp.

## 3. `Demo_ver_3` (`nest4.cpp` — Rập thẳng + Di dời biên phải)
- **Giải pháp cải tiến:** Bổ sung hàm chấm điểm theo mật độ tiếp xúc biên (`contactFrac`), nén cục bộ (`compactPass`) và di dời mảnh nhô xa nhất bên phải (`relocatePass`).
- **Điểm nghẽn:** Còn yếu trên các đề có nhiều hình tròn, hình sao lõm sâu và đa giác tới `256` đỉnh.

## 4. `Demo_ver_4` (`nest5.cpp` baseline — Hình tròn giải tích + Hốc lõm)
- **Giải pháp cải tiến:** Bổ sung kiểm tra va chạm **hình tròn giải tích chính xác** (tâm–tâm, tâm–cạnh), lưới băm không gian (`24 × 6`), phát hiện hốc lõm (`detectPockets`), và tạo giao diện web nâng cấp (`demover2_update`).
- **Điểm nghẽn phát hiện khi benchmark 100 test (`dev.txt`, `30s/test`):**
  - Đạt `sum_n = 1.245` bộ, `avg_util = 59.17%`, **nhưng có `2` ca lỗi Checker (`gap = 0`)** do `compactPass()` dịch mảnh mà chưa cập nhật lại lưới băm ngay lập tức.
  - Một số bài vượt thời gian (`max_elapsed = 61.3s` trên giới hạn `30s`) do thiếu kiểm tra `DEADLINE` ở tầng sâu.
  - Trọng số biên đứng lớn (`wTop = 0.65`) đẩy mảnh sang phải thay vì lấp kín hàng giữa.

## 5. `Demo_ver_5` (`nest6.cpp` v1 → v2 → v3 — Online UCB1 Bandit + Frontier-Slide + Sparrow `tryInsert`)
- **Giải pháp cải tiến:**
  1. **Sửa lỗi `0% invalid`:** gọi `gridRebuild()` ngay sau mỗi mảnh dịch chuyển trong `compactPass()` và xác thực `allValid()` $O(N^2)$ trước khi ghi file.
  2. **Online RL — Multi-Armed Bandit (`UCB1`):** tự học trực tuyến chọn chiến lược thứ tự dựng hình (`ORDER_MODE = 0, 1, 2`, nhiễu thứ tự log-normal, đa dạng trọng số).
  3. **Leo tăng dần (`tryInsert`) + GLS kiểu Sparrow:** chèn từng bộ vào lỗ trống thay vì nhảy cóc lên `nStart` quá cao.
  4. **Nâng cấp dò hốc lõm (`G=13`, `8` hốc) + Neighbor-Boundary NFP Proxy (`30%`) + Frontier-Slide Probes (`5 × 4`) + Vi chỉnh góc cục bộ ($\pm 0.04, \pm 0.015\text{ rad}$)** và giảm `wTop` xuống `0.12–0.14`.
- **Kết quả kiểm chứng thực tế:**
  - Trên `dev.txt` (100 test, `30s`): nhảy từ `1.245` (`59.17%`, `2` lỗi) lên **`1.478` bộ (`68.45%`, `0` lỗi)** — riêng 50 test `train/` thắng `45`, hòa `5`, thua `0`!
  - Trên `quick.txt` (30 test, `15s`): tăng liên tục `407` (`57.87%`) → `439` (`62.92%`) → `491` (`67.82%`) → **`509` bộ (`69.53%`, `0` lỗi, `max_elapsed = 14.5s`)**.

## 6. `demo_ver_6` (`nest7.cpp` — Bản Hợp nhất Mới nhất: Host–Guest + ILSQN-Sep + Hexagonal Circles)
- **Điểm nghẽn cần xử lý tiếp (từ `Diem_nghen/Điểm nghẽn của thuật toán.docx` & ảnh chụp `stress_07`):**
  - Hình tròn lớn (như `Wheel_115`, `r=115 mm`) không chui vào lòng chữ C của móc câu (`Hook_220`, bán kính nội tiếp `126.8 mm`) vì chỉ mảnh nhỏ (`isSmall`) mới dò `pocketSeeds`, và các móc câu cài vào nhau làm bít hốc trước khi hình tròn lớn được đặt.
  - Hình tròn nhiều mảnh chưa khai thác cấu trúc tiếp tuyến tổ ong $60^\circ$.
- **Giải pháp đột phá trong `demo_ver_6` (`nest7.cpp`):**
  1. **Leo đồi tìm tâm đường tròn nội tiếp cực đại (`pk.r`, tối đa 5 bước/tầng)** và mở rộng `pocketSeeds` lên `2500` hốc.
  2. **Direct $O(1)$ Host–Guest Cavity Fill (`hostGuest` + `ORDER_MODE=3`):** tự động ghép cặp đa giác lõm với hình tròn lớn nhất vừa khít và thả thẳng vào tâm hốc ngay sau khi đặt mảnh chủ (`keepInPocket`).
  3. **Sửa va chạm hốc lõm (`nudgeFreeIdx`) + Tiếp tuyến lục giác $60^\circ$ (`Hexagonal Tangent Circle Seeding`).**
  4. **Tách chồng lấn đồng thời kiểu ILSQN (`continuousSep(16)`)** trước GLS cho đề có hình tròn / đa giác $\ge 128$ đỉnh.
  5. **Giao diện Web nâng cấp:** hợp nhất 1 file C++ duy nhất, thêm chế độ **đánh giá lô 10 test ngẫu nhiên** trên `TRAIN/train/`, `TRAIN/Test_100/`, `TRAIN/stress_tests/` kèm vẽ SVG từng test và tính trung bình.
- **Kết quả kiểm chứng thực tế (`verify.py`, `invalid = 0`):**
  - **`stress_tests/` (11 bài khó, `20s`):** tăng từ `193` (`69.69%`) lên **`198–199` bộ (`71.47%–71.97%`, `max_elapsed = 19.5s`)**; riêng `stress_07` tăng từ `16` lên **`19–20` bộ (`65.53%–68.97%`)**.
  - **`quick.txt` (30 test, `15s`):** **`506` bộ (`69.153%`, `+24.3%` so với baseline, `max_elapsed = 14.5s`)**.
  - **`hold.txt` (100 test chưa từng thấy, `15s`):** **`1.212` bộ (`65.280%`, `0` lỗi Checker)** — khẳng định khả năng tổng quát hóa ổn định.
