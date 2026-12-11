"""python solve.py input.json output.json [seconds=120] [seed=1]"""
import argparse
from pathlib import Path
import subprocess
import tempfile

import conv
from server import compile_solver, SOLVER
from verify import check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("seconds", type=int, nargs="?", default=120)
    parser.add_argument("seed", type=int, nargs="?", default=1)
    args = parser.parse_args()
    if args.seconds < 1 or args.seed < 0:
        parser.error("seconds must be positive and seed must be nonnegative")
    compile_solver()
    with tempfile.TemporaryDirectory(prefix="occ-cli-") as temp:
        inp, raw = Path(temp) / "in.txt", Path(temp) / "out.txt"
        conv.to_txt(args.input, inp)
        subprocess.run([str(SOLVER), str(inp), str(raw), str(args.seconds), str(args.seed)], check=True)
        conv.to_json(args.input, raw, args.output)
    result = check(args.input, args.output)
    print(result)
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
