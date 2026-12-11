"""Benchmark harness: run a solver exe on a fixed test list in parallel, verify, write CSV.

usage: python bench.py EXE LIST_FILE SECONDS PARALLEL OUT_CSV [K] [EXTRA_ARGS...]
LIST_FILE: text file, one json path per line.
"""
import csv, json, math, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conv, verify  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402


def upper(d):
    A = sum(p['quantity'] * (math.pi * p['radius'] ** 2 if 'radius' in p else Polygon(p['vertices']).area) for p in d['pieces'])
    return int(d['L'] * d['W'] // A), A


def run_one(exe, path, seconds, k, seed, extra):
    d = json.load(open(path))
    U, A = upper(d)
    with tempfile.TemporaryDirectory() as tmp:
        txt, out, js = f'{tmp}/in.txt', f'{tmp}/out.txt', f'{tmp}/out.json'
        conv.to_txt(path, txt)
        t0 = time.time()
        r = subprocess.run([exe, txt, out, str(seconds), str(seed), str(k)] + extra,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=seconds + 60)
        el = time.time() - t0
        try:
            conv.to_json(path, out, js)
            c = verify.check(path, js)
        except Exception as e:  # noqa: BLE001
            c = dict(valid=False, n=0, util=0.0, errors=[str(e)])
    return dict(test=Path(path).name, U=U, n=c['n'], valid=c['valid'], util=round(c['util'] * 100, 3),
                elapsed=round(el, 2), err=';'.join(c.get('errors', [])[:2]))


def main():
    exe, lst, seconds, par, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    k = int(sys.argv[6]) if len(sys.argv) > 6 else 100
    extra = sys.argv[7:]
    paths = [l.strip() for l in open(lst, encoding='utf-8') if l.strip()]
    t0 = time.time()
    with ThreadPoolExecutor(par) as ex:
        res = list(ex.map(lambda p: run_one(exe, p, seconds, k, 1, extra), paths))
    with open(out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(res[0].keys()))
        w.writeheader()
        w.writerows(res)
    n = sum(r['n'] for r in res)
    inv = sum(1 for r in res if not r['valid'])
    util = sum(r['util'] for r in res) / len(res)
    mx = max(r['elapsed'] for r in res)
    print(f'{exe} | tests={len(res)} sum_n={n} avg_util={util:.3f}% invalid={inv} max_elapsed={mx:.1f}s wall={time.time()-t0:.0f}s')


if __name__ == '__main__':
    main()
