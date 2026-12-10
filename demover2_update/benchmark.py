"""Compare v2 and OCC on identical inputs, time budgets and seeds."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import conv
import verify

ROOT = Path(__file__).resolve().parent
PRESETS = (0, 55, 146, 215, 271, 298, 499, 653, 836, 999)


def measure(binary, inp, source, seconds, seed, scratch, env):
    raw = scratch / "layout.txt"
    raw.unlink(missing_ok=True)
    start = time.perf_counter()
    proc = subprocess.Popen([str(binary), str(inp), str(raw), str(seconds), str(seed)],
                            stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=env)
    try:
        proc.wait(timeout=max(.01, seconds - (time.perf_counter() - start)))
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    output = scratch / "layout.json"
    if raw.exists():
        conv.to_json(source, raw, output)
    else:
        output.write_text('{"placements":[]}', encoding="utf-8")
    result = verify.check(source, output)
    return {k: result[k] for k in ("n", "WA", "util", "valid", "errors")}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seconds", type=int, default=5)
    p.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
    args = p.parse_args()
    if args.seconds < 1 or any(seed < 0 for seed in args.seeds):
        p.error("Use a positive time budget and nonnegative seeds.")
    name = "nest.exe" if os.name == "nt" else "nest"
    binaries = {"v2": ROOT.parent / "Demo_ver_2" / name, "occ": ROOT / name}
    if any(not f.is_file() for f in binaries.values()):
        p.error("Build both binaries first.")
    env = {k: v for k, v in os.environ.items() if k not in ("OCC_ONLY", "OCC_K", "NF", "NG", "MNI")}
    rows = []
    with tempfile.TemporaryDirectory(prefix="occ-benchmark-") as td:
        scratch = Path(td)
        inp = scratch / "input.txt"
        for i, index in enumerate(PRESETS):
            test = f"set_{index:06d}.json"
            source = ROOT.parent / "train" / test
            conv.to_txt(source, inp)
            for j, seed in enumerate(args.seeds):
                result = {"test": test, "seed": seed}
                order = ("v2", "occ") if (i+j)%2==0 else ("occ", "v2")
                for mode in order:
                    result[mode] = measure(binaries[mode], inp, source, args.seconds, seed, scratch, env)
                rows.append(result)
                print(test, seed, result["v2"]["n"], result["occ"]["n"], flush=True)
    report = {"seconds": args.seconds, "seeds": args.seeds, "rows": rows}
    (ROOT / "benchmark-results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
