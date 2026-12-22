# Kết quả Benchmark Chính thức — **BOLT-120** (`bolt_plus/` · `<= 120s/ca`, `1.000` ca `BTC-Base-1000`)

Tài liệu này tổng hợp kết quả benchmark chính thức trên trọn bộ **`1.000` ca gốc `BTC-Base-1000`** (`TRAIN/train/set_000000.json` → `set_000999.json`) của bộ giải **`BOLT-120`** (`bolt_plus/bolt300.py` — chạy song song đa seed `parity_i1` + `hv_tile` + Pha 2 Basin-Hopping LNS, khóa trần cứng `<= 115,5s`), thực thi song song trên **20 máy ảo GitHub Actions `ubuntu-latest`**.

---

## 1. Cấu hình thực nghiệm & Dữ liệu kiểm chứng

- **Lượt chạy GitHub Actions:** [`ChiThanh-07/IT-Hackathon-2026` · `runs/51034012644`](https://github.com/ChiThanh-07/IT-Hackathon-2026/actions/runs/51034012644) (`BOLT-120 · BTC-Base-1000 · 20 runners · 114s #1`, hoàn thành **`20 / 20` shard = `1.000 / 1.000` ca** trong **`1 giờ 32 phút 59 giây`**).
- **Commit kiểm chuẩn:** `2b765dd`
- **Cấu hình chạy:** `python bolt_plus/benchmark.py --shard <0..19> --seconds 114 --seed 42 --workers 3` (`4` vCPU, `16 GB` RAM/máy; `50` ca/máy).
- **Bộ kiểm định hợp lệ:** `hybrid_v1/frozen/checker/checker.py` + `safety.margin_audit()` (khe cắt `>= 1,0000 mm`, không chồng lấn, không lật gương, nằm trọn trong `[0, 6000] × [0, 1500]`).
- **Dữ liệu gốc `1.000` dòng gộp từ 20 artifact shard:** [`bolt_plus/benchmark_results/btc_1000/bolt120_btc_1000_benchmark.csv`](bolt_plus/benchmark_results/btc_1000/bolt120_btc_1000_benchmark.csv).

---

## 2. Bảng Tổng hợp Kết quả Chính thức (`1.000` ca `BTC-Base-1000`)

| Chỉ số | Kết quả chính thức **BOLT-120** (`1.000` ca) |
| :--- | :--- |
| **Tổng số ca hoàn thành** | **`1.000 / 1.000`** |
| **Tỷ lệ hợp lệ (`checker` + `margin_audit`)** | **`1.000 / 1.000` (`100,00%`)** — khe cắt nhỏ nhất toàn tập: **`1,00000 mm`** |
| **Tỷ lệ đúng hạn luật thi (`<= 120s`)** | **`1.000 / 1.000` (`100,00%`)** — **`0`** ca quá giờ |
| **Tổng số bộ xếp được (`sum_n`)** | **`19.176` bộ** / tổng cận trên lý thuyết `22.508` = **`85,20%`** cận lý thuyết |
| **Trung bình số bộ (`avg_n`)** | **`19,176` bộ/ca** |
| **Trung bình % che phủ (`avg_util_pct`)** | **`82,681%`** (trung vị **`82,946%`**, thấp nhất `69,622%`, cao nhất **`90,187%`**) |
| **Số ca đạt che phủ `>= 85%`** | **`213 / 1.000` (`21,3%`)** |
| **Số ca đạt che phủ `>= 83%`** | **`495 / 1.000` (`49,5%`)** |
| **Số ca đạt che phủ `>= 80%`** | **`824 / 1.000` (`82,4%`)** |
| **Số ca đạt che phủ `>= 75%`** | **`991 / 1.000` (`99,1%`)** |
| **Thời gian chạy TB / Tối đa (`elapsed`)** | **`110,35s` / `112,53s`** (thấp nhất `105,66s`, trung vị `110,40s`) |

---

## 3. So sánh Đối đầu trên cùng `1.000` ca `BTC-Base-1000` (`<= 120s/ca`)

| Chỉ số | `Nest9.6` ([`README_BENCH_NEST9.md`](README_BENCH_NEST9.md)) | `BOLT hybrid_v1` (`120s`) | **BOLT-120 (`bolt_plus/`)** | Chênh lệch **vs `Nest9.6`** | Chênh lệch **vs `hybrid_v1`** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Hợp lệ & Đúng hạn `<= 120s`** | `1.000 / 1.000` | `1.000 / 1.000` | **`1.000 / 1.000`** | `0` | `0` |
| **Tổng số bộ (`sum_n`)** | `18.670` | `19.236` | **`19.176`** | **`+506` bộ** | `-60` bộ |
| **Trung bình số bộ (`avg_n`)** | `18,670` | `19,236` | **`19,176`** | **`+0,506`** | `-0,060` |
| **Che phủ trung bình (`avg_util_pct`)** | `80,506%` | `83,018%` | **`82,681%`** | **`+2,175%`** | `-0,337%` |
| **Số ca đạt `>= 85%`** | `43` (`4,3%`) | — | **`213` (`21,3%`)** | **`+170` ca (×5,0)** | — |
| **Số ca đạt `>= 80%`** | `599` (`59,9%`) | — | **`824` (`82,4%`)** | **`+225` ca** | — |
| **Đối đầu trực tiếp (Thắng / Hòa / Thua)** | — | — | — | **`481W / 519T / 0L`** | `35W / 870T / 95L` |
| **Thời gian chạy TB / Tối đa** | `102,95s / 105,49s` | `~110s / 112,23s` | **`110,35s / 112,53s`** | `+7,40s` | `~0s` |

---

## 4. Phân rã nhánh thắng & Top 10 ca vượt `BOLT hybrid_v1` (`+1` bộ)

### Đóng góp theo từng nhánh trong `BOLT-120`

| Nhánh thắng | Số ca (`1.000`) | Tỷ lệ | Vai trò |
| :--- | :---: | :---: | :--- |
| `p1_parity_s1` (`seed=42`) | `541` | `54,1%` | Nhánh chính `parity_i1` (`inject.patch` + `pace_kernel` + `GEO53=C`) |
| `p2_hv_tile` (thu hoạch cuối) | `174` | `17,4%` | Nhánh xếp ô tuần hoàn `hv_tile` tiếp tục cải thiện trong `76–112s` |
| `p1_hv_tile` (checkpoint Pha 1) | `161` | `16,1%` | Nhánh xếp ô tuần hoàn `hv_tile` vượt ngay trong `0–76s` |
| `p1_parity_s2` (`seed=137`) | `124` | `12,4%` | Nhánh đa seed độc lập tìm được khối C1 hẹp hơn `seed=42` |
| `p2_bh_*` (Basin-Hopping LNS) | `0` | `0,0%` | Bị giới hạn thời gian quá ngắn (`~18s`/wave ở mốc `114s`) |

### Top 10 ca `BOLT-120` tăng `+1` bộ so với `BOLT hybrid_v1`

| Ca kiểm thử | `hybrid_v1` (`n`) | **BOLT-120 (`n`)** | Tăng che phủ | Nhánh thắng |
| :--- | :---: | :---: | :---: | :--- |
| `set_000264.json` | `9` | **`10`** | **`+8,54%`** | `p1_parity_s1` |
| `set_000694.json` | `15` | **`16`** | **`+5,39%`** | `p2_hv_tile` |
| `set_000620.json` | `17` | **`18`** | **`+4,95%`** | `p1_parity_s2` |
| `set_000701.json` | `17` | **`18`** | **`+4,78%`** | `p2_hv_tile` |
| `set_000201.json` | `18` | **`19`** | **`+4,57%`** | `p2_hv_tile` |
| `set_000982.json` | `18` | **`19`** | **`+4,55%`** | `p2_hv_tile` |
| `set_000034.json` | `19` | **`20`** | **`+4,37%`** | `p1_parity_s2` |
| `set_000209.json` | `20` | **`21`** | **`+4,06%`** | `p1_hv_tile` |
| `set_000658.json` | `21` | **`22`** | **`+3,78%`** | `p1_hv_tile` |
| `set_000244.json` | `23` | **`24`** | **`+3,60%`** | `p2_hv_tile` |

---

## 5. Chẩn đoán kỹ thuật & Hướng nâng cấp tiếp theo

1. **Vượt trội tuyệt đối so với `Nest9.6`:** thắng **`481` ca, hòa `519` ca, `0` ca thua** (`+506` bộ, `+2,175%` che phủ, số ca `>= 85%` tăng gấp **5 lần** lên `213` ca).
2. **Vì sao kém `hybrid_v1` nhẹ `-60` bộ (`-0,337%`) ở cấu hình `114s` này:**
   - Do tách ngân sách Pha 1 chỉ còn **`75s`** (`66%` của `114s`) để dành `36s` cho Pha 2 Basin-Hopping LNS, nên ở 95 ca `parity_i1` bị thiếu `35s` nén C3 cuối (trong khi Pha 2 với `~18s`/wave chưa đủ dài để nén toàn tấm, ghi nhận `0` ca thắng).
   - Ngược lại, **đa seed (`p1_parity_s2` thắng 124 ca) + `hv_tile` (thắng 335 ca)** đã kéo về **`35` ca vượt `hybrid_v1`**.
3. **Hướng chỉnh trực tiếp để vượt hẳn `83,02%` ở `<= 120s` (và đẩy cao hơn ở `<= 300s`):**
   - **Ở mốc `<= 120s`:** bỏ Pha 2 ngắn `36s`, dồn trọn **`112s`** chạy song song 3 nhánh `parity_i1 (seed=42)` + `parity_i1 (seed=137)` + `hv_tile` trên 4 vCPU để giữ nguyên `35` ca thắng đa seed mà không bị cắt C3 ở `75s`.
   - **Ở mốc `<= 300s` (doanh nghiệp):** chạy đủ `115s` cho Pha 1 (3 nhánh song song) rồi dành trọn **`170s`** cho Pha 2 Basin-Hopping LNS (`45–60s`/wave).
