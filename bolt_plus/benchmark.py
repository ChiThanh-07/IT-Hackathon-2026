"""20-shard parallel benchmark runner & merger for BOLT-300 (<=300s) on BTC-Base-1000."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import statistics
import sys

THIS_DIR = Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parent

N_SHARDS = 20


def get_btc_files(limit: int | None = None) -> list[Path]:
    folder = REPO_ROOT / "TRAIN" / "train"
    files = sorted(folder.glob("set_*.json"))
    if limit is not None and limit > 0:
        files = files[:limit]
    return files


def run_shard(shard: int, seconds: float, seed: int, workers: int, limit: int | None) -> None:
    sys.path.insert(0, str(THIS_DIR))
    import bolt300
    files = get_btc_files(limit)[shard::N_SHARDS]
    out_dir = Path("results")
    lay_dir = out_dir / f"layouts_shard_{shard:02d}"
    lay_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / f"shard_{shard:02d}.csv"

    rows = []
    for fp in files:
        res = bolt300.solve_bolt300(fp, lay_dir / fp.name, budget_s=seconds, seed=seed, workers=workers)
        res["shard"] = shard
        rows.append(res)
        print(
            f"[shard {shard:02d}] {res['test']}: n={res['n']}/{res['U']} ({res['util_pct']:.2f}%) "
            f"valid={res['valid']} t={res['elapsed']:.1f}s src={res['source']}",
            flush=True,
        )

    if rows:
        with csv_path.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)


def merge_shards(shards_dir: Path, dest: Path) -> None:
    rows = []
    for p in sorted(shards_dir.rglob("shard_*.csv")):
        with p.open("r", encoding="utf-8", newline="") as f:
            rows.extend(csv.DictReader(f))
    rows.sort(key=lambda r: r["test"])
    dest.mkdir(parents=True, exist_ok=True)
    out_csv = dest / f"bolt300_btc_{len(rows)}.csv"
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    tot_n = sum(int(r["n"]) for r in rows)
    tot_u = sum(int(r["U"]) for r in rows)
    avg_util = statistics.mean(float(r["util_pct"]) for r in rows)
    med_util = statistics.median(float(r["util_pct"]) for r in rows)
    valid_cnt = sum(1 for r in rows if str(r["valid"]).lower() == "true")
    avg_t = statistics.mean(float(r["elapsed"]) for r in rows)
    max_t = max(float(r["elapsed"]) for r in rows)
    is_300 = max_t > 125.0
    lim_s = 300 if is_300 else 120
    within_cnt = sum(1 for r in rows if float(r["elapsed"]) <= float(lim_s))
    tag = "BOLT-300" if is_300 else "BOLT-120"
    ge85 = sum(1 for r in rows if float(r["util_pct"]) >= 85.0)
    ge83 = sum(1 for r in rows if float(r["util_pct"]) >= 83.0)

    md = "\n".join([
        f"# Kết quả Benchmark {tag} (`<= {lim_s}s/ca`, đa seed + `hv_tile` + Basin-Hopping LNS) — `{len(rows)}` ca `BTC-Base-1000`",
        "",
        f"| Chỉ số | Kết quả **{tag}** | So với `BOLT hybrid_v1` (120s: `83,018%`, `19.236` bộ) |",
        "| :--- | :---: | :---: |",
        f"| Hợp lệ (`checker` + `margin_audit`) | **`{valid_cnt} / {len(rows)}`** | — |",
        f"| Đúng hạn (`<= {lim_s}s`) | **`{within_cnt} / {len(rows)}`** | — |",
        f"| Tổng số bộ (`sum_n`) | **`{tot_n:,}`** / `{tot_u:,}` (`{100*tot_n/tot_u:.2f}%` trần `U`) | `{tot_n - 19236:+d}` bộ |",
        f"| Che phủ trung bình (`avg_util_pct`) | **`{avg_util:.3f}%`** (trung vị `{med_util:.3f}%`) | `{avg_util - 83.018:+.3f}%` |",
        f"| Số ca đạt `>= 85%` / `>= 83%` | **`{ge85}`** / **`{ge83}`** | — |",
        f"| Thời gian chạy TB / Tối đa | `{avg_t:.1f}s` / `{max_t:.1f}s` | `<= {lim_s}s` |",
    ]) + "\n"
    (dest / "summary.md").write_text(md, encoding="utf-8")
    print(md)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--shard", type=int, default=None)
    p.add_argument("--merge", type=Path, default=None)
    p.add_argument("--seconds", type=float, default=114.0)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--limit", type=int, default=None)
    args = p.parse_args()
    if args.merge is not None:
        merge_shards(args.merge, Path("final_results"))
    elif args.shard is not None:
        run_shard(args.shard, args.seconds, args.seed, args.workers, args.limit)
    else:
        raise SystemExit("Pass --shard <0..19> or --merge <dir>")


if __name__ == "__main__":
    main()
