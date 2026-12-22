# Kết quả Benchmark Chính thức — **BOLT-120** (`bolt_plus/` · `<= 120s/ca`, `1.000` ca `BTC-Base-1000`)

Tài liệu này tổng hợp kết quả benchmark chính thức mới nhất trên trọn bộ **`1.000` ca gốc `BTC-Base-1000`** (`TRAIN/train/set_000000.json` → `set_000999.json`) của bộ giải **`BOLT-120`** (`bolt_plus/bolt300.py` — chạy song song trọn `111s` 3 nhánh `parity_i1 seed=42` + `parity_i1 seed=137` + `hv_tile` kèm Pha 2 Basin-Hopping LNS tận dụng thời gian dư, khóa trần cứng `<= 115,5s`), thực thi song song trên **20 máy ảo GitHub Actions `ubuntu-latest`**.

---

## 1. Cấu hình thực nghiệm & Dữ liệu kiểm chứng

- **Lượt chạy GitHub Actions:** [`ChiThanh-07/IT-Hackathon-2026` · `runs/51062192637`](https://github.com/ChiThanh-07/IT-Hackathon-2026/actions/runs/51062192637) (`BOLT-120 · BTC-Base-1000 · 20 runners · 114s #2`, trạng thái: **Success**, hoàn thành trọn bộ `20/20` shard + job `summary` trong **`1 giờ 31 phút 01 giây`**).
- **Commit kiểm chuẩn:** `fbf62a6`
- **Cấu hình chạy:** `python bolt_plus/benchmark.py --shard <0..19> --seconds 114 --seed 42 --workers 3` (`4` vCPU, `16 GB` RAM/máy; `50` ca/máy).
- **Bộ kiểm định hợp lệ:** `hybrid_v1/frozen/checker/checker.py` + `safety.margin_audit()` (khe cắt `>= 1,0000 mm`, không chồng lấn, không lật gương, nằm trọn trong `[0, 6000] × [0, 1500]`).
- **Dữ liệu gốc `1.000` dòng (tải trực tiếp từ artifact `bolt300-btc1000-final`):** [`bolt_plus/benchmark_results/btc_1000/bolt120_v2_btc_1000_benchmark.csv`](bolt_plus/benchmark_results/btc_1000/bolt120_v2_btc_1000_benchmark.csv).

---

## 2. Bảng Tổng hợp Kết quả Chính thức (`1.000` ca `BTC-Base-1000`)

| Chỉ số | Kết quả chính thức **BOLT-120 (#2 · `fbf62a6`)** |
| :--- | :--- |
| **Tổng số ca hoàn thành** | **`1.000 / 1.000`** |
| **Tỷ lệ hợp lệ (`checker` + `margin_audit`)** | **`1.000 / 1.000` (`100,00%`)** — khe cắt nhỏ nhất toàn tập: **`1,00000 mm`** |
| **Tỷ lệ đúng hạn luật thi (`<= 120s`)** | **`1.000 / 1.000` (`100,00%`)** — **`0`** ca quá giờ |
| **Tổng số bộ xếp được (`sum_n`)** | **`19.180` bộ** / tổng cận trên lý thuyết `22.508` = **`85,21%`** cận lý thuyết |
| **Trung bình số bộ (`avg_n`)** | **`19,180` bộ/ca** |
| **Trung bình % che phủ (`avg_util_pct`)** | **`82,740%`** (trung vị **`83,012%`**, thấp nhất **`70,094%`** — `0` ca `< 70%`, cao nhất **`90,187%`**) |
| **Số ca đạt che phủ `>= 85%`** | **`217 / 1.000` (`21,7%`)** |
| **Số ca đạt che phủ `>= 83%`** | **`502 / 1.000` (`50,2%`)** |
| **Số ca đạt che phủ `>= 80%`** | **`830 / 1.000` (`83,0%`)** |
| **Số ca đạt che phủ `>= 75%`** | **`993 / 1.000` (`99,3%`)** |
| **Thời gian chạy TB / Tối đa (`elapsed`)** | **`107,57s` / `114,40s`** (thấp nhất `105,22s`, trung vị `107,41s`) |

---

## 3. So sánh Đối đầu trên cùng `1.000` ca `BTC-Base-1000` (`<= 120s/ca`)

| Chỉ số | `Nest9.6` ([`README_BENCH_NEST9.md`](README_BENCH_NEST9.md)) | `BOLT-120` (#1 · `2b765dd`) | `BOLT hybrid_v1` (`120s`) | **BOLT-120 (#2 · `fbf62a6`)** | Chênh lệch **vs `Nest9.6`** | Chênh lệch **vs `hybrid_v1`** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Hợp lệ & Đúng hạn `<= 120s`** | `1.000 / 1.000` | `1.000 / 1.000` | `1.000 / 1.000` | **`1.000 / 1.000`** | `0` | `0` |
| **Tổng số bộ (`sum_n`)** | `18.670` | `19.176` | `19.236` | **`19.180`** | **`+510` bộ** | `-56` bộ |
| **Che phủ trung bình (`avg_util_pct`)** | `80,506%` | `82,681%` | `83,018%` | **`82,740%`** | **`+2,234%`** | `-0,278%` |
| **Che phủ trung vị (`P50`)** | `80,824%` | `82,946%` | — | **`83,012%`** | **`+2,188%`** | — |
| **Số ca đạt `>= 85%` / `>= 83%`** | `43` / — | `213` / `495` | — | **`217` / `502`** | **`+174` ca (×5,0)** | — |
| **Số ca đạt `>= 80%` / `< 70%`** | `599` / `2` | `824` / `1` | — | **`830` / `0`** | **`+231` ca** | — |
| **Đối đầu (Thắng / Hòa / Thua)** | — | — | — | — | **`489W / 511T / 0L`** | `39W / 866T / 95L` |
| **Thời gian TB / Tối đa** | `102,95s / 105,49s` | `110,35s / 112,53s` | `~110s / 112,23s` | **`107,57s / 114,40s`** | `+4,62s` | `-2,4s` |

---

## 4. Phân rã nhánh thắng & Top 10 ca vượt `BOLT hybrid_v1` (`+1` bộ)

### Đóng góp theo từng nhánh trong `BOLT-120 (#2)`

| Nhánh thắng | Số ca (`1.000`) | Tỷ lệ | Vai trò |
| :--- | :---: | :---: | :--- |
| `p1_parity_s1` (`seed=42`) | `666` | `66,6%` | Nhánh chính `parity_i1` chạy trọn `111s` (`inject.patch` + `pace_kernel` + `GEO53=C`) |
| `p1_hv_tile` (checkpoint Pha 1) | `204` | `20,4%` | Nhánh xếp ô tuần hoàn `hv_tile` vượt ngay trong Pha 1 |
| `p1_parity_s2` (`seed=137`) | `121` | `12,1%` | Nhánh đa seed độc lập tìm được khối C1 hẹp hơn `seed=42` |
| `p2_hv_tile` (thu hoạch cuối) | `9` | `0,9%` | Nhánh `hv_tile` cải thiện thêm ở các giây cuối |

### Top 10 ca `BOLT-120 (#2)` tăng `+1` bộ so với `BOLT hybrid_v1`

| Ca kiểm thử | `hybrid_v1` (`n`) | **BOLT-120 #2 (`n`)** | Tăng che phủ | Nhánh thắng |
| :--- | :---: | :---: | :---: | :--- |
| `set_000264.json` | `9` | **`10`** | **`+8,54%`** | `p1_parity_s1` |
| `set_000612.json` | `9` | **`10`** | **`+8,38%`** | `p1_parity_s2` |
| `set_000287.json` | `11` | **`12`** | **`+7,00%`** | `p1_hv_tile` |
| `set_000715.json` | `14` | **`15`** | **`+5,80%`** | `p1_parity_s2` |
| `set_000992.json` | `14` | **`15`** | **`+5,67%`** | `p1_parity_s2` |
| `set_000694.json` | `15` | **`16`** | **`+5,39%`** | `p1_hv_tile` |
| `set_000297.json` | `17` | **`18`** | **`+4,64%`** | `p2_hv_tile` |
| `set_000982.json` | `18` | **`19`** | **`+4,55%`** | `p1_hv_tile` |
| `set_000402.json` | `19` | **`20`** | **`+4,42%`** | `p1_parity_s1` |
| `set_000955.json` | `18` | **`19`** | **`+4,40%`** | `p1_parity_s1` |

---

## 5. Điểm nổi bật của bản `#2` (`fbf62a6`)
1. **Tiến bộ rõ so với bản `#1` (`2b765dd`):** tăng **`+4` bộ** (`+0,059%` che phủ), trung vị vượt mốc **`83,012%`**, số ca `>= 83%` vượt quá nửa tập (`502/1.000`), xóa hoàn toàn ca `< 70%` (`min = 70,094%`), và chạy nhanh hơn trung bình **`2,78s/ca`**.
2. **Áp đảo `Nest9.6`:** thắng **`489` ca, hòa `511` ca, `0` ca thua** (`+510` bộ, `+2,234%` che phủ).
3. **Lý do còn lệch `-56` bộ (`-0,278%`) so với `hybrid_v1` ở giới hạn `120s` trên 4 vCPU:** trên máy 4 nhân, chạy đồng thời `parity_s1 (2 luồng) + parity_s2 (1 luồng) + hv_tile (1 luồng)` khiến nhánh `hv_tile` chỉ còn 1 luồng thay vì 2 luồng như `hybrid_v1` (và `parity_s1` + `parity_s2` chia băng thông cache L3), trong khi trên máy nhiều nhân hơn hoặc ở chế độ doanh nghiệp `--seconds 290` các nhánh không bị tranh chấp CPU.
