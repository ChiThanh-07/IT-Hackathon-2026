"""Benchmark runner (<= 120s contest limit) for demo_ver_6 (nest7.cpp).

Chạy benchmark trên:
  - suite 'train'     : 1.000 test trong TRAIN/train/set_*.json
  - suite 'generated' : 211 test tự sinh (TRAIN/Test_100/ + TRAIN/stress_tests/)
  - suite 'all'       : cả 'train' và 'generated'

Ví dụ sử dụng:
  python demo_ver_6/benchmark_120s.py --suite train --seconds 105 --workers 8
  python demo_ver_6/benchmark_120s.py --suite generated --seconds 105 --workers 8
  python demo_ver_6/benchmark_120s.py --suite all --seconds 105 --workers 8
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

SOLVER_SRC = HERE / "nest7.cpp"
SOLVER_BIN = HERE / ("nest7.exe" if os.name == "nt" else "nest7")
SOLVER_V8 = ROOT / "demo_ver_7" / "solver_v8.py"
TRAIN_DIR = ROOT / "TRAIN" / "train"
TEST100_DIR = ROOT / "TRAIN" / "Test_100"
STRESS_DIR = ROOT / "TRAIN" / "stress_tests"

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


def ensure_solver_binary() -> Path:
    """Biên dịch nest7.cpp nếu chưa có file thực thi."""
    if SOLVER_BIN.is_file():
        return SOLVER_BIN
    compiler = shutil.which("g++")
    if not compiler and os.name == "nt":
        fallback = Path("C:/msys64/ucrt64/bin/g++.exe")
        if fallback.is_file():
            compiler = str(fallback)
    if not compiler:
        raise RuntimeError("Không tìm thấy g++ để biên dịch demo_ver_6/nest7.cpp")
    print(f"[Build] Biên dịch {SOLVER_SRC.name} -> {SOLVER_BIN.name} ...", flush=True)
    subprocess.run(
        [compiler, "-std=c++17", "-O3", "-march=native", str(SOLVER_SRC), "-o", str(SOLVER_BIN)],
        check=True,
    )
    return SOLVER_BIN


def compute_upper_bound(data: dict) -> tuple[int, float]:
    """Tính cận trên U = floor(L * W / A_set) và diện tích 1 bộ."""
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
    """Thu thập danh sách file JSON theo tên suite."""
    items: list[tuple[str, Path]] = []
    if suite in ("train", "all"):
        for p in sorted(glob.glob(str(TRAIN_DIR / "set_*.json"))):
            items.append(("train", Path(p)))
    if suite in ("generated", "all"):
        for p in sorted(glob.glob(str(TEST100_DIR / "test_*.json"))):
            items.append(("Test_100", Path(p)))
        for p in sorted(glob.glob(str(STRESS_DIR / "stress_*.json"))):
            items.append(("stress_tests", Path(p)))
    return items


def run_single_test(
    suite_label: str,
    inp_path: Path,
    solver_bin: Path | None,
    seconds: int = 105,
    seed: int = 1,
    samples: int = 100,
    engine: str = "v8",
) -> dict:
    """Chạy solver (v8 mới nhất hoặc nest7) trên 1 file JSON và chấm bằng verify.py."""
    data = json.loads(inp_path.read_text(encoding="utf-8"))
    u_bound, _ = compute_upper_bound(data)
    env = os.environ.copy()
    if os.name == "nt" and Path("C:/msys64/ucrt64/bin").is_dir():
        env["PATH"] = f"{env.get('PATH', '')};C:\\msys64\\ucrt64\\bin"

    with tempfile.TemporaryDirectory(prefix="bench120-") as tmp:
        js = Path(tmp) / "out.json"
        t0 = time.monotonic()
        try:
            if engine == "v8" and SOLVER_V8.is_file():
                subprocess.run(
                    [sys.executable, str(SOLVER_V8), str(inp_path), str(js), "--seconds", str(seconds), "--seed", str(seed)],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=max(125, seconds + 25),
                    check=False,
                )
                elapsed = round(time.monotonic() - t0, 2)
                chk = verify.check(str(inp_path), str(js))
            else:
                txt = Path(tmp) / "in.txt"
                out = Path(tmp) / "out.txt"
                conv.to_txt(str(inp_path), str(txt))
                subprocess.run(
                    [str(solver_bin), str(txt), str(out), str(seconds), str(seed), str(samples)],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=max(125, seconds + 25),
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
    """Tính và in bảng tổng hợp từ file CSV kết quả benchmark."""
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
        max_t = max(float(r["elapsed"]) for r in subset)
        print(
            f"  [{title:14s}] tests={cnt:4d} | TB số bộ={avg_n:5.2f} (tổng {sum_n}) | "
            f"TB % che phủ={avg_util:6.3f}% | TB thời gian={avg_elapsed:5.2f}s (max {max_t:5.1f}s) | "
            f"TB WA={avg_wa:10.1f} | hợp lệ={valid_cnt}/{cnt} | <=120s={ok_time}/{cnt}"
        )
        return dict(
            tests=cnt,
            sum_n=sum_n,
            avg_n=round(avg_n, 3),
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


def benchmark_suite(
    suite: str = "train",
    seconds: int = 105,
    workers: int = 4,
    seed: int = 1,
    samples: int = 100,
    out_csv: Path | None = None,
    limit: int | None = None,
    engine: str = "v8",
) -> dict:
    """Hàm chính chạy benchmark cho suite ('train', 'generated', 'all') có hỗ trợ Resume."""
    solver_bin = ensure_solver_binary() if engine == "nest7" else None
    all_items = collect_suite_files(suite)
    if limit is not None:
        all_items = all_items[:limit]
    if not all_items:
        raise FileNotFoundError(f"Không tìm thấy test nào cho suite='{suite}'. Kiểm tra thư mục TRAIN/.")

    csv_path = out_csv or (HERE / f"benchmark_{engine}_{suite}_{seconds}s.csv")
    done_keys: set[tuple[str, str]] = set()
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                done_keys.add((row["suite"], row["test"]))

    pending = [(lbl, p) for lbl, p in all_items if (lbl, p.name) not in done_keys]
    print(
        f"[Bench] engine={engine} | suite={suite} | tổng={len(all_items)} | đã xong={len(done_keys)} | "
        f"cần chạy={len(pending)} | seconds={seconds}s | workers={workers} | csv={csv_path.name}",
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
                    ex.submit(run_single_test, lbl, path, solver_bin, seconds, seed, samples, engine): (lbl, path)
                    for lbl, path in pending
                }
                for idx, fut in enumerate(as_completed(futs), 1):
                    res = fut.result()
                    writer.writerow(res)
                    f.flush()
                    if idx % 5 == 0 or idx == len(pending):
                        print(
                            f"[{idx}/{len(pending)}] {res['suite']}/{res['test']}: "
                            f"n={res['n']}/{res['U']} | util={res['util_pct']}% | "
                            f"time={res['elapsed']}s | valid={res['valid']}",
                            flush=True,
                        )
        print(f"[Bench] Hoàn tất {len(pending)} test trong {time.monotonic() - t_wall:.1f}s.", flush=True)

    return summarize_csv(csv_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark mô hình mới nhất (v8 / nest7) trên tập train (1000) & tập tự sinh (<=120s).")
    parser.add_argument("--engine", choices=["v8", "nest7"], default="v8", help="Chọn bộ giải: v8 (demo_ver_7 mới nhất) hoặc nest7 (demo_ver_6)")
    parser.add_argument("--suite", choices=["train", "generated", "all"], default="all", help="Tập test cần đo")
    parser.add_argument("--seconds", type=int, default=105, help="Thời gian cho mỗi test (mặc định 105s để đảm bảo tổng <= 120s)")
    parser.add_argument("--workers", type=int, default=max(1, min(4, os.cpu_count() or 2)), help="Số tiến trình chạy song song")
    parser.add_argument("--seed", type=int, default=1, help="Seed ngẫu nhiên")
    parser.add_argument("--samples", type=int, default=100, help="Số mẫu K (dành cho nest7)")
    parser.add_argument("--out", type=str, default=None, help="Đường dẫn file CSV đầu ra")
    parser.add_argument("--limit", type=int, default=None, help="Giới hạn số test (dùng để test nhanh)")
    args = parser.parse_args()

    benchmark_suite(
        suite=args.suite,
        seconds=args.seconds,
        workers=args.workers,
        seed=args.seed,
        samples=args.samples,
        out_csv=Path(args.out) if args.out else None,
        limit=args.limit,
        engine=args.engine,
    )


if __name__ == "__main__":
    main()
