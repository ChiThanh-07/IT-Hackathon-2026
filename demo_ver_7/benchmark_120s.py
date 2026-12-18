"""Benchmark runner (<= 120s contest limit) for demo_ver_7 (v8.13: solver_v8.py + nest8.cpp).

Chạy benchmark trên:
  - suite 'train'     : 1.000 test trong TRAIN/train/set_*.json
  - suite 'generated' : 211 test tự sinh (TRAIN/Test_100/ + TRAIN/stress_tests/)
  - suite 'all'       : cả 'train' và 'generated'

Tính và xuất tự động:
  - Trung bình số bộ (avg_n) & tổng số bộ (sum_n)
  - Trung bình thời gian chạy (avg_elapsed_s) & thời gian tối đa (max_elapsed_s)
  - Trung bình % che phủ (avg_util_pct) & trung bình diện tích thừa WA (avg_wa)
  - Tỷ lệ hợp lệ theo verify.py (valid) & tỷ lệ đạt giới hạn <= 120s
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import glob
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import conv  # noqa: E402
import verify  # noqa: E402

SOLVER_V8 = HERE / "solver_v8.py"
NEST8_SRC = HERE / "nest8.cpp"
NEST8_BIN = HERE / ("nest8.exe" if os.name == "nt" else "nest8")
TRAIN_DIR = ROOT / "TRAIN" / "train"
TEST100_DIR = ROOT / "TRAIN" / "Test_100"
STRESS_DIR = ROOT / "TRAIN" / "stress_tests"
GEN_TEST_DIR = ROOT / "NestBench-4100" / "Syn-Morph-1000"
VINHTG_TEST_DIR = ROOT / "NestBench-4100" / "BoundStress-1000" / "train"

FIELDNAMES = [
    "suite",
    "test",
    "U",
    "n",
    "valid",
    "within_120s",
    "util_pct",
    "WA",
    "min_gap",
    "elapsed",
    "error",
]


def ensure_nest8_binary() -> Path | None:
    if NEST8_BIN.is_file():
        return NEST8_BIN
    compiler = shutil.which("g++")
    if not compiler and os.name == "nt":
        fb = Path("C:/msys64/ucrt64/bin/g++.exe")
        if fb.is_file():
            compiler = str(fb)
    if not compiler:
        return None
    print(f"[Build] Biên dịch {NEST8_SRC.name} -> {NEST8_BIN.name} ...", flush=True)
    subprocess.run(
        [compiler, "-std=c++17", "-O3", "-march=native", "-pthread", str(NEST8_SRC), "-o", str(NEST8_BIN)],
        check=True,
    )
    return NEST8_BIN


def compute_upper_bound(data: dict) -> tuple[int, float]:
    a_set = 0.0
    for p in data["pieces"]:
        if "radius" in p:
            area = math.pi * p["radius"] ** 2
        else:
            area = Polygon(p["vertices"]).area
        a_set += p["quantity"] * area
    u_bound = int((data["L"] * data["W"]) // a_set) if a_set > 0 else 0
    return u_bound, a_set


def collect_suite_files(suite: str) -> list[tuple[str, Path]]:
    items: list[tuple[str, Path]] = []
    if suite in ("train", "all"):
        for p in sorted(glob.glob(str(TRAIN_DIR / "set_*.json"))):
            items.append(("train", Path(p)))
    if suite in ("generated", "all"):
        for p in sorted(glob.glob(str(TEST100_DIR / "test_*.json"))):
            items.append(("Test_100", Path(p)))
        for p in sorted(glob.glob(str(STRESS_DIR / "stress_*.json"))):
            items.append(("stress_tests", Path(p)))
    if suite in ("gen_test", "syn_morph"):
        for p in sorted(glob.glob(str(GEN_TEST_DIR / "morph_*.json"))):
            items.append(("Syn-Morph-1000", Path(p)))
    if suite in ("vinhtg", "bound_stress"):
        for p in sorted(glob.glob(str(VINHTG_TEST_DIR / "*.json"))):
            items.append(("BoundStress-1000", Path(p)))
    return items


def run_single_test(
    suite_label: str,
    inp_path: Path,
    nest8_bin: Path | None,
    seconds: int = 110,
    seed: int = 1,
    samples: int = 100,
    engine: str = "v8",
) -> dict:
    data = json.loads(inp_path.read_text(encoding="utf-8-sig"))
    u_bound, _ = compute_upper_bound(data)
    env = os.environ.copy()
    if os.name == "nt" and Path("C:/msys64/ucrt64/bin").is_dir():
        env["PATH"] = f"{env.get('PATH', '')};C:\\msys64\\ucrt64\\bin"

    with tempfile.TemporaryDirectory(prefix="bench120-") as tmp:
        js = Path(tmp) / "out.json"
        t0 = time.monotonic()
        try:
            if engine == "v8":
                subprocess.run(
                    [sys.executable, str(SOLVER_V8), str(inp_path), str(js), "--seconds", str(seconds), "--seed", str(seed)],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=max(125, seconds + 20),
                    check=False,
                )
                elapsed = round(time.monotonic() - t0, 2)
                chk = verify.check(str(inp_path), str(js))
            else:
                txt = Path(tmp) / "in.txt"
                out = Path(tmp) / "out.txt"
                conv.to_txt(str(inp_path), str(txt))
                subprocess.run(
                    [str(nest8_bin), str(txt), str(out), str(seconds), str(seed), str(samples), "4"],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=max(125, seconds + 20),
                    check=False,
                )
                elapsed = round(time.monotonic() - t0, 2)
                conv.to_json(str(inp_path), str(out), str(js))
                chk = verify.check(str(inp_path), str(js))
        except Exception as exc:  # noqa: BLE001
            elapsed = round(time.monotonic() - t0, 2)
            chk = dict(valid=False, n=0, WA=float(data["L"] * data["W"]), util=0.0, min_gap=-1.0, errors=[str(exc)])

    min_gap = round(chk["min_gap"], 5) if 0 <= chk.get("min_gap", -1) < 1e8 else -1.0
    return {
        "suite": suite_label,
        "test": inp_path.name,
        "U": u_bound,
        "n": chk["n"],
        "valid": bool(chk["valid"]),
        "within_120s": elapsed <= 120.0,
        "util_pct": round(chk["util"] * 100.0, 3),
        "WA": round(chk["WA"], 2),
        "min_gap": min_gap,
        "elapsed": elapsed,
        "error": "; ".join(chk.get("errors", [])[:2]),
    }


def summarize_csv(csv_path: Path) -> dict:
    rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
    if not rows:
        print("Chưa có dữ liệu trong CSV.")
        return {}

    def _stats(subset: list[dict], title: str) -> dict:
        cnt = len(subset)
        sum_n = sum(int(r["n"]) for r in subset)
        avg_n = sum_n / cnt
        avg_util = sum(float(r["util_pct"]) for r in subset) / cnt
        avg_elapsed = sum(float(r["elapsed"]) for r in subset) / cnt
        avg_wa = sum(float(r["WA"]) for r in subset) / cnt
        valid_cnt = sum(1 for r in subset if r["valid"] == "True")
        ok_time = sum(1 for r in subset if r["within_120s"] == "True")
        contest_sum_n = sum(int(r["n"]) for r in subset if r["valid"] == "True" and r["within_120s"] == "True")
        contest_avg_n = contest_sum_n / cnt
        max_t = max(float(r["elapsed"]) for r in subset)
        print(
            f"  [{title:14s}] tests={cnt:4d} | TB số bộ={avg_n:5.2f} (tổng {sum_n}, BTC={contest_avg_n:5.2f}) | "
            f"TB % che phủ={avg_util:6.3f}% | TB thời gian={avg_elapsed:5.2f}s (max {max_t:5.1f}s) | "
            f"TB WA={avg_wa:10.1f} | hợp lệ={valid_cnt}/{cnt} | <=120s={ok_time}/{cnt}"
        )
        return dict(
            tests=cnt,
            sum_n=sum_n,
            avg_n=round(avg_n, 3),
            contest_sum_n=contest_sum_n,
            contest_avg_n=round(contest_avg_n, 3),
            avg_util_pct=round(avg_util, 3),
            avg_elapsed_s=round(avg_elapsed, 3),
            max_elapsed_s=round(max_t, 2),
            avg_wa=round(avg_wa, 2),
            valid=valid_cnt,
            within_120s=ok_time,
        )

    print("\n================ TỔNG HỢP BENCHMARK (<= 120s) ================")
    overall = _stats(rows, "TỔNG CỘNG")
    by_suite = {}
    for label in sorted({r["suite"] for r in rows}):
        by_suite[label] = _stats([r for r in rows if r["suite"] == label], label)
    print("==============================================================\n")
    summary_path = csv_path.with_suffix(".summary.json")
    summary_path.write_text(json.dumps({"overall": overall, "by_suite": by_suite}, indent=2, ensure_ascii=False), encoding="utf-8")
    return overall


def merge_shard_csvs(pattern: str, out_csv: Path, markdown_out: Path | None = None) -> dict:
    paths = sorted(glob.glob(pattern, recursive=True))
    if not paths:
        raise FileNotFoundError(f"Không tìm thấy file shard CSV nào khớp: {pattern}")
    merged: dict[tuple[str, str], dict] = {}
    for p in paths:
        with open(p, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                merged[(row["suite"], row["test"])] = row
    ordered = [merged[k] for k in sorted(merged.keys())]
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(ordered)
    print(f"[Merge] Đã gộp {len(paths)} file shard -> {len(ordered)} test vào {out_csv}", flush=True)
    overall = summarize_csv(out_csv)
    if markdown_out is not None and overall:
        ov_timeout = [r for r in ordered if r["within_120s"] != "True" or r["valid"] != "True"]
        lines = [
            "## Kết quả Benchmark 1.000 Test (`demo_ver_7` · <= 120s/set)",
            "",
            "| Chỉ số | Giá trị |",
            "|---|---|",
            f"| Tổng số test hoàn thành | **{overall['tests']}** |",
            f"| Hợp lệ (`verify.py`) | **{overall['valid']} / {overall['tests']}** |",
            f"| Đúng hạn (`<= 120s`) | **{overall['within_120s']} / {overall['tests']}** |",
            f"| Trung bình số bộ (`avg_n`) | **{overall['avg_n']:.3f}** (tổng `{overall['sum_n']}`) |",
            f"| Trung bình số bộ theo luật BTC (`valid & <=120s`) | **{overall['contest_avg_n']:.3f}** (tổng `{overall['contest_sum_n']}`) |",
            f"| Trung bình % che phủ (`avg_util_pct`) | **{overall['avg_util_pct']:.3f}%** |",
            f"| Trung bình thời gian chạy (`avg_elapsed_s`) | **{overall['avg_elapsed_s']:.2f}s** (max `{overall['max_elapsed_s']:.2f}s`) |",
            f"| Trung bình diện tích dư (`avg_wa`) | **{overall['avg_wa']:,.2f}** |",
            "",
        ]
        if ov_timeout:
            lines.append(f"### Danh sách test lỗi / quá 120s ({len(ov_timeout)} test)")
            lines.append("| Test | n/U | valid | elapsed(s) | error |")
            lines.append("|---|---|---|---|---|")
            for r in ov_timeout[:30]:
                lines.append(f"| {r['test']} | {r['n']}/{r['U']} | {r['valid']} | {r['elapsed']} | {r['error']} |")
        markdown_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return overall


def benchmark_suite(
    suite: str = "train",
    seconds: int = 120,
    workers: int = 1,
    seed: int = 1,
    samples: int = 100,
    out_csv: Path | None = None,
    limit: int | None = None,
    engine: str = "v8",
    shard_index: int = 0,
    num_shards: int = 1,
) -> dict:
    nest8_bin = ensure_nest8_binary()
    all_items = collect_suite_files(suite)
    if limit is not None:
        all_items = all_items[:limit]
    if num_shards > 1:
        all_items = [item for idx, item in enumerate(all_items) if idx % num_shards == shard_index]
    if not all_items:
        raise FileNotFoundError(f"Không tìm thấy test nào cho suite='{suite}' (shard {shard_index}/{num_shards}). Kiểm tra thư mục TRAIN/.")

    csv_path = out_csv or (HERE / f"benchmark_{engine}_{suite}_{seconds}s.csv")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    done_keys: set[tuple[str, str]] = set()
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done_keys.add((row["suite"], row["test"]))

    pending = [(lbl, p) for lbl, p in all_items if (lbl, p.name) not in done_keys]
    print(
        f"[Bench] engine={engine} | suite={suite} | shard={shard_index}/{num_shards} | tổng={len(all_items)} | "
        f"đã xong={len(done_keys)} | cần chạy={len(pending)} | seconds={seconds}s | workers={workers} | csv={csv_path.name}",
        flush=True,
    )

    if pending:
        write_header = not csv_path.exists()
        t_wall = time.monotonic()
        with csv_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            if write_header:
                writer.writeheader()
                f.flush()
            with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
                futs = {
                    ex.submit(run_single_test, lbl, path, nest8_bin, seconds, seed, samples, engine): (lbl, path)
                    for lbl, path in pending
                }
                for idx, fut in enumerate(as_completed(futs), 1):
                    res = fut.result()
                    writer.writerow(res)
                    f.flush()
                    print(
                        f"[{idx}/{len(pending)}] {res['suite']}/{res['test']}: "
                        f"n={res['n']}/{res['U']} | util={res['util_pct']}% | "
                        f"time={res['elapsed']}s | valid={res['valid']} | <=120s={res['within_120s']}",
                        flush=True,
                    )
        print(f"[Bench] Hoàn tất {len(pending)} test trong {time.monotonic() - t_wall:.1f}s.", flush=True)

    return summarize_csv(csv_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark demo_ver_7 (v8 / nest8) trên tập train (1000) & tập tự sinh (<=120s).")
    parser.add_argument("--engine", choices=["v8", "nest8"], default="v8", help="Chọn bộ giải: v8 (đầy đủ) hoặc nest8 (C++17 thuần)")
    parser.add_argument(
        "--suite",
        choices=["train", "generated", "all", "gen_test", "vinhtg"],
        default="all",
        help="Tập test cần đo (train, generated, all, gen_test, vinhtg)",
    )
    parser.add_argument("--seconds", type=int, default=120, help="Thời gian tối đa mỗi test (mặc định 120s, khóa trần cứng <= 114.5s)")
    parser.add_argument("--workers", type=int, default=1, help="Số test chạy song song trên cùng 1 máy (khuyến nghị 1 khi dùng v8 4-luồng)")
    parser.add_argument("--seed", type=int, default=1, help="Seed ngẫu nhiên")
    parser.add_argument("--samples", type=int, default=100, help="Số mẫu K (dành cho nest8)")
    parser.add_argument("--out", type=str, default=None, help="Đường dẫn file CSV đầu ra")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số test (dùng để test nhanh)")
    parser.add_argument("--shard-index", type=int, default=0, help="Chỉ số máy (0 .. num_shards-1) để chia song song")
    parser.add_argument("--num-shards", type=int, default=1, help="Tổng số máy chạy song song (ví dụ 20 trên GitHub Actions)")
    parser.add_argument("--merge-glob", type=str, default=None, help="Gộp các file CSV shard khớp glob pattern")
    parser.add_argument("--markdown-out", type=str, default=None, help="Xuất bảng tổng hợp Markdown (dùng cho GitHub Actions Summary)")
    args = parser.parse_args()

    if args.merge_glob:
        out_csv = Path(args.out) if args.out else (HERE / "benchmark_merged.csv")
        md_out = Path(args.markdown_out) if args.markdown_out else None
        merge_shard_csvs(args.merge_glob, out_csv, md_out)
        return

    benchmark_suite(
        suite=args.suite,
        seconds=args.seconds,
        workers=args.workers,
        seed=args.seed,
        samples=args.samples,
        out_csv=Path(args.out) if args.out else None,
        limit=args.limit,
        engine=args.engine,
        shard_index=args.shard_index,
        num_shards=args.num_shards,
    )


if __name__ == "__main__":
    main()
