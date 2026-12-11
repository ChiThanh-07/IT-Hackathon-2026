"""Chay mo hinh Demo_ver_4 (nest5.cpp) voi gioi han <= 120s.
Dung: python solve5.py input.json output.json [giay=105] [so_tien_trinh=1] [K=100]
"""
import os
import subprocess
import sys

import conv
import verify


def main():
    if len(sys.argv) < 3:
        print("Usage: python solve5.py input.json output.json [seconds=105] [procs=1] [K=100]")
        sys.exit(1)
    inp, out = sys.argv[1], sys.argv[2]
    sec = sys.argv[3] if len(sys.argv) > 3 else "105"
    procs = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    K = sys.argv[5] if len(sys.argv) > 5 else "100"

    here = os.path.dirname(os.path.abspath(__file__))
    exe = os.path.join(here, "nest5.exe" if os.name == "nt" else "nest5")
    tmp = out + ".in.txt"
    conv.to_txt(inp, tmp)

    ps = []
    for s in range(procs):
        sol = f"{out}.{s}.txt"
        ps.append((sol, subprocess.Popen([exe, tmp, sol, sec, str(s + 1), K], stderr=subprocess.DEVNULL)))

    best = None
    for sol, p in ps:
        p.wait()
        try:
            n = int(open(sol).readline().split()[0])
        except Exception:
            n = 0
        if best is None or n > best[0]:
            best = (n, sol)

    conv.to_json(inp, best[1], out)
    print(verify.check(inp, out))


if __name__ == "__main__":
    main()
