# HYBRID V1 · mã đóng băng và bản time-guard đã xác nhận BTC1000

**Tích hợp web dùng `--variant time-guard`.** Bản này đạt 1.000/1.000 BTC, 19.236 bộ, phủ 83,02%, tối đa 112,23 giây. [Rows và số liệu](../../results/hybrid/guard1000/README.md) · [Hướng dẫn nối web](../../docs/WEB_INTEGRATION.md). Bản `v1` gốc vẫn là mặc định của wrapper để tái hiện kết quả cũ.

Bản dùng cho báo cáo BOLT. Mã tại [frozen](frozen/) khớp **81/81 SHA-256** của lượt full5010. Giữ nguyên checker `532d81a2…70f2b`, seed kế hoạch 42, ba CPU, 120 giây.

## Điểm vào

```bash
python -m pip install -r requirements.lock.txt threadpoolctl==3.6.0
python experiments/hybrid_v1/run.py --verify-only
python experiments/hybrid_v1/run.py --prepare-runtime
python experiments/hybrid_v1/run.py --input input.json --output new_output.json
```

Linux x86-64-v3 có AVX2, Python 3.12, glibc ≥ 2.34 và ít nhất ba lõi trong CPU affinity. Chạy từ gốc repo. `--verify-only` chỉ kiểm byte và cú pháp, dùng được trên Windows. Bước chuẩn bị cài wheel đã đo vào `.runtime`, dùng lại cho các lần chạy. Thư mục này không được commit.

Wrapper sao chép gói vào thư mục tạm, tạo một job cho input được chỉ định rồi gọi đúng `compare.py` đóng băng. Các sửa đổi runtime chỉ xảy ra trong bản sao. Seed nhánh khối là 42, nhánh ô giữ lịch seed nội bộ của bản đã đo. Wrapper xuất sơ đồ và `new_output.metrics.json`, từ chối ghi đè tệp có sẵn. Nếu runner loại kết quả, metrics vẫn được giữ và wrapper báo lỗi.

Đồng hồ của benchmark bắt đầu lúc khởi động nhánh đầu và gồm chọn, kiểm ứng viên. Thời gian chuẩn bị của wrapper nằm ngoài đồng hồ đó. Wrapper là công cụ replay, chưa được xác nhận là điểm vào nộp bài 120 giây tính từ lúc mở tiến trình. Đợt xuất bản đã kiểm hash, cú pháp và tính lại số liệu từ rows. Workflow kiểm tải thư viện native trên Linux bị GitHub chặn trước khi cấp runner vì thanh toán/hạn mức tài khoản. Chưa chạy lại solver hoặc benchmark chất lượng.

## Đọc mã theo thứ tự

| Tệp | Vai trò |
|---|---|
| [compare.py](frozen/compare.py) | Chia CPU, gọi hai nhánh, hạn giờ, chấm và chọn kết quả |
| [inject.py](frozen/inject.py), [fast.py](frozen/fast.py), [rounds.py](frozen/rounds.py) | Các biến đổi runtime của nhánh chính, được giữ đúng bản đo |
| [parity_i1.py](frozen/solver/parity_i1/parity_i1.py) | Dựng khối, ghép và điều phối nén |
| [last_c2.py](frozen/solver/parity_i1/last_c2.py) | Tận dụng phần khối đủ định mức cho đoạn cuối |
| [world2.py](frozen/solver/parity_i1/world2.py), [multi.py](frozen/solver/parity_i1/multi.py), [pace_kernel.py](frozen/pace_kernel.py) | Mở biên và nén tinh, dừng theo tiến triển |
| [extend.py](frozen/extend.py), [hetero_safe.py](frozen/hetero_safe.py) | Thử tận dụng phần dư, chỉ nhận sơ đồ hợp lệ tốt hơn |
| [hv_tile.py](frozen/hv_tile.py), [tile_layout.py](frozen/vinh/algorithms/tile_layout.py) | Nhánh lặp ô của Vinh |
| [hashes.json](frozen/hashes.json) | Hash 81 tệp trước khi runner thực hiện biến đổi runtime |
| [hvmini_batch.py](frozen/hvmini_batch.py) | Runner dùng một bản sao sạch cho mỗi input |

Không đổi `solver/solve.py` ở gốc. G2 và parity_i1 vẫn có điểm vào riêng để tái hiện kết quả lịch sử.

## Rust và thư viện native

Binary Sparrow nhánh chính có SHA-256 `339b44b682baa574d7f6171751b2235faf725fd534c4779737eeb4f74fe07b77`. Mã build gốc và giấy phép trong [frozen/solver/parity_i1/bin](frozen/solver/parity_i1/bin/), phần sửa Rust mới tại [build/rust/U.diff](build/rust/U.diff). Patch này áp lên Sparrow `6186a79ecc33ba74a4b559b74eb68910c830e073` sau combined/tune/parity patches. Build khác toolchain có thể cho hash khác.

Nhánh ô dùng wheel spyrrow đã vá, được giữ trong frozen. [Script build và patch](build/scripts/) ghim spyrrow v0.10.0 và Sparrow `b8ef03312b7a195895f6c5332c6674dd78420ede`. Bản build thử x86-64-v3 trước. Các số full5010 thuộc đúng wheel đóng băng, không suy sang wheel cài mới từ pip.

## Các bản sau V1

[archive](archive/) giữ phần mã thay đổi của V2, V2 sửa hạn giờ, Rust R1 và bộ chọn thích ứng. Đây là các hướng đối chiếu, chưa thay bản full5010.

Với V2 và V2 guard, `manifest.json` ánh xạ mọi tệp cần thiết về frozen hoặc delta của bản tương ứng, kèm SHA-256. Lắp lại bằng cách chép từng `source` về tên khóa trong một thư mục mới rồi dùng `hashes.json` của variant. Không dùng hash V1 để kiểm variant. Rust R1 và adaptive giữ runner, policy, selector và patch nghiên cứu, chưa có điểm vào độc lập được kiểm E2E trong lần xuất bản.

[Kết quả](../../results/hybrid/README.md) · [Lịch sử và giới hạn](../../docs/DEVELOPMENT.md) · [Giấy phép](../../THIRD_PARTY.md)


## Điều chỉnh thời gian đã xác nhận

Thêm `--variant time-guard` để cắt tìm kiếm sớm hơn và dùng lại kiểm tra của checkpoint trùng byte. Đã qua smoke set_000125 và lượt xác nhận đủ 1.000 BTC trên sáu repo geo-sweeps. Giữ 81 tệp frozen và checker nguyên byte. Hash driver sau vá và lịch 108/110/110,5 giây nằm trong [summary.json](../../results/hybrid/guard1000/summary.json). Các đoạn nói chưa chạy Linux phía trên mô tả lần xuất bản V1 gốc, trước lượt xác nhận này.
