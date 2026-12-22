"""Replay the hash-frozen HYBRID V1 package without editing the checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
FROZEN = HERE / "frozen"
RUNTIME = HERE / ".runtime"


def verify():
    hashes = json.loads((FROZEN / "hashes.json").read_bytes())
    for name, digest in hashes.items():
        path = FROZEN / name
        if not path.resolve().is_relative_to(FROZEN.resolve()):
            raise ValueError(name)
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"File differs from full5010 benchmark: {name}")
        if name.endswith(".py"):
            compile(raw, name, "exec")
    return hashes


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--verify-only", action="store_true")
    p.add_argument("--prepare-runtime", action="store_true")
    p.add_argument("--variant", choices=["v1", "time-guard"], default="v1")
    args = p.parse_args()
    hashes = verify()
    if args.verify_only:
        if args.variant == "time-guard":
            from time_guard import patch
            patch((FROZEN / "compare.py").read_text(encoding="utf-8-sig"))
        print(f"Verified {len(hashes)} frozen HYBRID V1 files and Python syntax; variant={args.variant}")
        return
    if sys.platform != "linux" or platform.machine() != "x86_64" or sys.version_info[:2] != (3, 12):
        p.error("Use Linux x86-64-v3, Python 3.12, and three available CPUs")
    wheel = next(FROZEN.glob("*.whl"))
    if args.prepare_runtime:
        subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--no-deps",
                        "--upgrade", "--target", str(RUNTIME), str(wheel)], check=True)
        (RUNTIME / ".wheel.sha256").write_text(hashes[wheel.name])
        return
    if not args.input or not args.input.is_file() or not args.output:
        p.error("Supply --input and a new --output path")
    out = args.output.resolve()
    metrics = out.with_suffix(".metrics.json")
    if out == metrics or out.exists() or metrics.exists() or args.input.resolve() in {out, metrics}:
        p.error("Input, output and metrics must be separate. Output files must be new")
    stamp = RUNTIME / ".wheel.sha256"
    if not stamp.is_file() or stamp.read_text() != hashes[wheel.name]:
        p.error("Run --prepare-runtime once before replaying")
    if len(os.sched_getaffinity(0)) < 3:
        p.error("The frozen runner requires three available CPUs")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="bolt-hybrid-") as tmp:
        work = Path(tmp)
        shutil.copytree(FROZEN, work, dirs_exist_ok=True)
        for file in (work / "solver").rglob("*"):
            if file.is_file() and file.parent.name == "bin" and file.suffix == "":
                file.chmod(0o755)
        (work / "patched").symlink_to(RUNTIME.resolve(), target_is_directory=True)
        (work / "in").mkdir()
        (work / "out").mkdir()
        raw = args.input.read_bytes()
        (work / "in/input.json").write_bytes(raw)
        row = dict(case_id="input", seed=42, order=["H"], sha256=hashlib.sha256(raw).hexdigest())
        (work / "plan.json").write_text(json.dumps({"job": [row]}))
        env = dict(os.environ, GITHUB_RUN_ID=os.environ.get("GITHUB_RUN_ID", "local"),
                   OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
                   PYTHONDONTWRITEBYTECODE="1")
        for name in ("PYTHONPATH", "SPARROW_I1_EXE", "SPARROW_PARITY_EXE", "SPARROW_BLOCK_EXE",
                     "SPARROW_GROW_EXE", "PS_NATIVE_EXE", "SBLOCK_SHRINK", "GEO53_METHOD"):
            env.pop(name, None)
        driver = "compare.py"
        if args.variant == "time-guard":
            from time_guard import patch
            driver = "compare.time_guard.py"
            text = patch((work / "compare.py").read_text(encoding="utf-8-sig"))
            (work / driver).write_text(text, encoding="utf8")
            # The original driver is verified first. Record the actual patched driver separately.
        subprocess.run([sys.executable, "-B", driver, "job"], cwd=work, env=env, check=True)
        row = json.loads((work / "out/rows.jsonl").read_bytes())
        row["replay_variant"] = args.variant
        row["driver_sha256"] = hashlib.sha256((work / driver).read_bytes()).hexdigest()
        metrics.write_text(json.dumps(row, indent=2), encoding="utf8")
        if not row["valid"]:
            raise RuntimeError(f"Replay rejected: {row.get('status')}. See {metrics}")
        with out.open("xb") as f:
            f.write((work / "out/H.json").read_bytes())
        print(json.dumps({k: row.get(k) for k in ("n", "valid", "wall_s", "min_gap_lb_mm")}))


if __name__ == "__main__":
    main()
