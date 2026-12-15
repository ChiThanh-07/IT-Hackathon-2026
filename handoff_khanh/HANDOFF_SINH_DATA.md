# Handoff: sinh bộ test chuẩn cho team (Khánh → Thành, 15/12/2026)

Đây là bản tổng hợp những gì team đã làm và nghiên cứu về data, đã lọc lại phần cần cho việc sinh test. Mục tiêu là bộ test mới vừa **đúng đề**, vừa **khó đúng chỗ**, và dùng được ngay cho bench của team.

Tóm tắt nhanh:
- Bán kính tròn đã được Thành sửa xong (commit `efac490`).
- **Còn 1 lỗi: 351 file có hơn 40 mảnh mỗi bộ.** Sửa theo mục 2.
- Dùng `handoff_khanh/validate_inputs.py` làm cổng trước khi push.

## 1. Luật đầu vào theo đề chính thức

Nguồn: [đề thi 02/12/2026](https://drive.google.com/file/d/1njmnKPSuhtUYkZwaulVTtCOkXdtalkSG/view), mục Giới hạn, Dữ liệu, Cam kết về dữ liệu đầu vào.

| Ràng buộc | Theo đề |
|---|---|
| Tấm | `L = 6000`, `W = 1500`, số nguyên (mm) |
| Loại mảnh / bộ | 1–30 |
| **Tổng mảnh / bộ** (tổng `quantity`) | **≤ 40** |
| Đa giác | 3–256 đỉnh; đơn, không lỗ, diện tích > 0; **ngược chiều kim đồng hồ** |
| Đỉnh | hai đỉnh liên tiếp không trùng; được thẳng hàng; số thực **≤ 6 chữ số thập phân** |
| Hình tròn | `radius` **số nguyên ≥ 1**, thay cho `vertices` |
| `id` / `quantity` | chuỗi không trùng / số nguyên dương; ảnh gương là loại riêng |
| Khóa JSON | gốc chỉ có `L`, `W`, `pieces`; mảnh chỉ có `id`, `quantity`, `vertices` hoặc `radius` |

Yêu cầu thêm của team: mỗi test phải kèm **witness xếp được ít nhất 1 bộ** với khe ≥ 1,05 mm. Validator của Thành đã có phần này.

## 2. Tình trạng hiện tại (sau commit `efac490`)

Kết quả chạy `python handoff_khanh/validate_inputs.py <thư mục>`:

| Bộ | File | Hợp lệ | Lỗi |
|---|---:|---:|---|
| `Gen_test_2` | 2000 | 1798 | **202 file > 40 mảnh/bộ** (vd `lnk_0510` có 49) |
| `Gen_test` | 1000 | 874 | **126 file > 40 mảnh/bộ** (vd `gen_0126` có 51) |
| `gen_circle_test` | 100 | 77 | **23 file > 40 mảnh/bộ** (vd `circle_0020` có 49) |
| BTC train (đối chứng) | 1000 | 1000 | — |

Cách sửa:
1. **Generator:** sau khi dựng danh sách mảnh, chặn `sum(quantity) ≤ 40`. Ví dụ giảm `quantity` của loại nhiều nhất, hoặc bỏ bớt loại nhỏ, cho tới khi đạt. Sau đó **chứng nhận lại** witness 1 bộ. Áp cho mọi hàm `build_*`; các nhóm nhiều hình tròn và LONG_THIN_SWARM là nơi hay vượt.
2. **`overfit_validator.py`:** thêm 2 kiểm tra, cách đơn giản nhất là gọi luôn `handoff_khanh/validate_inputs.py`:
   - `sum(quantity) ≤ 40`;
   - `1 ≤ số loại ≤ 30`.
3. Sinh lại các file lỗi. Giữ nguyên tên file của các file đã hợp lệ, để số đo cũ vẫn so được.

## 3. BTC train trông thế nào

Đây là đối chứng để biết test mới khác BTC ở đâu.

| Đặc trưng | BTC train (1000 file) |
|---|---|
| Loại / bộ | 6–16, trung vị 12 |
| Mảnh / bộ | 9–40, trung vị 25 |
| Đỉnh lớn nhất / mảnh | 52–96 |
| Hình tròn | 0 |
| U = ⌊L·W / diện tích bộ⌋ | 6–44, trung vị 21; một bộ chiếm khoảng 4,8% tấm |
| Nguồn hình | đường viền rập quần thật |

Đề có câu "Các file đầu vào khác dùng **khác đường viền hoặc khác khoảng giá trị**". Vì vậy bộ test của mình **nên phủ cả vùng ngoài BTC**: hình tròn, tới 256 đỉnh, ít loại mảnh, U lớn. Bộ của Thành đang làm đúng việc này.

## 4. Kiểu test nên có (đã đo được là làm solver yếu)

| Kiểu | Vì sao cần |
|---|---|
| **Ca nhiều bộ**: U lớn, mảnh nhỏ, tới hàng nghìn bộ | bộ điều khiển kiểu "nhảy tới mật độ mục tiêu" dễ kẹt ở nghiệm ban đầu |
| **Bộ chỉ 1–2 loại mảnh** | xếp lặp đều là chính, solver dựng khối dễ thua |
| **Đa giác lõm 200–256 đỉnh**, đủ 40 mảnh/bộ | dò va chạm chậm; có solver ra 0 bộ khi chạy đủ 120 s |
| **Hình tròn bán kính nguyên**, một cỡ và nhiều cỡ, trộn mảnh lõm | BTC không có, nhưng đề cho phép |
| **Mảnh khớp nhau với khe sát 1 mm** | engine đơn giản hóa hoặc phình hình sẽ thấy chồng lấn giả |
| **Mảnh chạm mép tấm** | được phép, nhưng engine co biên dễ sai |
| **Góc lẻ** (không chia hết 90°) | solver chỉ thử k·90° bị kém |
| **Mảnh dài mảnh, đỉnh thẳng hàng, đủ 6 chữ số thập phân** | lộ lỗi số học và lỗi đọc/ghi |
| **Ca không xếp nổi bộ nào** (vài file, để riêng một nhóm) | kiểm output rỗng `{"placements": []}` |

Có hai kiểu **không cần sinh**: tấm khác 6000×1500 (đề cố định), và file vi phạm luật mục 1.

## 5. Cách sinh để bộ test "chuẩn"

1. **Trộn có nhãn:** khoảng 40% giống BTC, khoảng 40% nhóm khó ở mục 4, khoảng 20% biên và ứng suất. Không để một nhóm khó chiếm quá nửa, kẻo bench lệch khỏi đề.
2. **Mô tả theo đặc trưng hình học, không theo code bên trong một solver.** Tên nhóm hiện tại (`lnk_*`, `dpv_*`) gắn với chi tiết nội bộ của từng solver. Test như vậy dễ "khó giả": khó với một bản code, nhưng không đại diện cho test ẩn. Nên đặt nhóm theo U, số đỉnh, có tròn hay không, độ lõm, số loại mảnh. Độ khó thì đo bằng nhiều solver (của Thành, Vinh, Khánh).
3. **Manifest** (`manifest.jsonl`, mỗi dòng một file) có:
   - `id`, `class`, `seed`, tham số sinh, `sha256` của input;
   - feature: `types`, `pieces`, `max_vertices`, `circles`, `U`, `kit_area`;
   - `status`: `FEASIBLE` nếu có witness qua checker, `PROVEN_ZERO` nếu chứng minh được không xếp nổi bộ nào, `UNKNOWN` nếu chưa rõ. **Không lọc bỏ ca khó chỉ vì solver chưa giải ra.**
   - `witness_path` và `witness_min_pair_gap_mm`: khe nhỏ nhất đo độc lập trên witness đã ghi ra file; tròn tính theo bán kính thật, không xấp xỉ bằng đa giác.
4. **Chia sẵn `dev` / `val` / `locked`** theo nhóm và seed, ghi trong manifest. `locked` chỉ dùng xác nhận cuối, không dùng để chỉnh solver. Biến thể của cùng một ca (xoay, đổi thứ tự đỉnh) phải nằm **cùng tập** với ca gốc, nếu không sẽ rò rỉ.
5. **Cổng trước khi push:**
   - `validate_inputs.py` báo 100% hợp lệ, 0 trùng;
   - witness 1 bộ qua checker;
   - thống kê phân bố từng nhóm được in ra (validator đã in sẵn min, trung vị, max).

## 6. Tóm tắt nghiên cứu team đã làm về sinh data (13/12, Codex)

Đây là 6 họ phương pháp đã khảo sát và thứ tự nên làm. Bản đầy đủ nằm ở repo team, mục 8.

| Họ | Ý chính | Dùng khi nào |
|---|---|---|
| A. Sinh theo miền (GarmentCode, rập tham số) | dùng cấu trúc rập may thật | nguồn chính để có test "giống thật" |
| B. Mô hình sinh học từ data | che một phần rồi sinh lại | chưa có bằng chứng lợi; để sau |
| C. Tiến hóa theo feature (Smith-Miles) | lấp vùng đặc trưng còn trống | khi đã có bản đồ feature |
| D. Quality-diversity (MAP-Elites, novelty) | tìm ca đa dạng và làm các solver chênh nhau | cho tập stress hoặc dev, gắn nhãn thiên lệch |
| E. LLM viết bộ sinh | sinh họ đề mới | chỉ sau khi các tầng cơ bản đã ổn |
| F. Biến thể đối xứng (xoay, hoán vị đỉnh) | tăng số ca rẻ | giữ cùng tập với ca gốc; kết quả bench phải đo lại, không chép nhãn |

Thứ tự ưu tiên:
1. Dùng nguồn có sẵn (BTC, stress của Vinh).
2. Rập tham số thật.
3. Thay một phần bộ bằng mảnh cùng vai trò, có ghi nguồn gốc.
4. Lấp vùng feature trống.
5. Quality-diversity.
6. Đối kháng (chỉ cho dev).
7. Biến thể biểu diễn.
8. Ca biết sẵn tối ưu.

## 7. Bàn giao cho team

Khi xong một đợt, push vào repo này một thư mục mới, ví dụ `Gen_test_3/`, gồm:
- các file JSON input;
- `manifest.jsonl` như mục 5;
- thư mục `witness/`;
- kết quả `validate_inputs.py` (log hoặc `report.csv`);
- README ngắn: tỉ lệ từng nhóm, seed, lệnh sinh lại.

Báo Khánh để team chạy bench của các solver trên bộ mới.

## 8. Đọc thêm ở repo private của team

Repo [`lenamkhanhh/ITHackPackingSolver`](https://github.com/lenamkhanhh/ITHackPackingSolver) là private; Thành đã có quyền đọc. Các file dưới đây chứa chi tiết nội bộ (số đo solver, so sánh đội khác, kế hoạch bench), nên **chỉ để trong repo private, không chép sang repo public này**.

Thứ tự nên đọc:

| # | File | Đọc khi nào / để làm gì |
|---|---|---|
| 1 | [docs/HANDOFF_SINH_DATA.md](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/docs/HANDOFF_SINH_DATA.md) | **Đọc đầu tiên.** Bản handoff đầy đủ, có số đo nội bộ: solver nào yếu ở đâu, bao nhiêu bộ |
| 2 | [docs/research/IT_Hackathon_2026_DATASET_20261213/HANDOFF_DATA_PIPELINE.md](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/docs/research/IT_Hackathon_2026_DATASET_20261213/HANDOFF_DATA_PIPELINE.md) | **Trước khi viết lại generator.** Khung validator / generator / checker / cổng; mỗi cổng có ca đúng và ca sai để tự kiểm. Generator mới chỉ cần khớp vào khung này |
| 3 | [docs/research/IT_Hackathon_2026_DATASET_20261213/AUGMENT_RESEARCH.md](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/docs/research/IT_Hackathon_2026_DATASET_20261213/AUGMENT_RESEARCH.md) | **Khi chọn cách sinh.** 6 họ phương pháp, 8 tầng, quy tắc ghi nguồn gốc khi ghép hay thay mảnh, biến thể nào phải đo lại |
| 4 | [docs/research/IT_Hackathon_2026_DATASET_20261213/VERIFICATION_RESEARCH.md](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/docs/research/IT_Hackathon_2026_DATASET_20261213/VERIFICATION_RESEARCH.md) | **Khi làm cổng kiểm.** Kiểm chứng data: metamorphic, differential, witness, chống rò rỉ giữa các tập |
| 5 | [bench/splits/manifest.jsonl](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/bench/splits/manifest.jsonl), [bench/splits/DATASET_REPORT.md](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/bench/splits/DATASET_REPORT.md) | **Khi viết manifest.** Manifest mẫu đủ trường (family, split, proof, witness, `witness_min_pair_gap_mm`) của bộ MVP 510 ca |
| 6 | [docs/research/IT_Hackathon_2026_DATASET_20261213/DATASET_PLAN.md](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/docs/research/IT_Hackathon_2026_DATASET_20261213/DATASET_PLAN.md) | Kế hoạch tổng: nguồn data, mốc thời gian, việc sau 20/12 |
| 7 | [checker/checker.py](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/checker/checker.py), [checker/SPEC.md](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/checker/SPEC.md), [checker/validate_inputs.py](https://github.com/lenamkhanhh/ITHackPackingSolver/blob/main/checker/validate_inputs.py) | Checker của team (dùng để chấm witness) và đặc tả; `validate_inputs.py` bản gốc của file trong thư mục này |

Nếu link báo 404 tức là GitHub chưa nhận quyền truy cập: kiểm lời mời collaborator trong email hoặc ở https://github.com/notifications.
