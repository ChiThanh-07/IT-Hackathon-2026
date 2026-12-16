"""Benchmark 20 disjoint shards of 50 contest inputs and check the merged results."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

import verify

ROOT = Path(__file__).resolve().parents[1]
TRAIN = ROOT / 'TRAIN' / 'train'
BASELINE = ROOT / 'demo_ver_7/benchmark_results/train_1000_benchmark.csv'
N_SHARDS = 20


def inputs():
    files = sorted(TRAIN.glob('set_*.json'))
    if [p.name for p in files] != [f'set_{i:06d}.json' for i in range(1000)]:
        raise ValueError('Expected exactly set_000000 through set_000999')
    return files


def solve(path, folder, budget=110):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    area = sum(p['quantity'] * (math.pi*p['radius']**2 if 'radius' in p
               else verify.Polygon(p['vertices']).area) for p in data['pieces'])
    sheet = data['L'] * data['W']
    out = folder / path.name
    log = out.with_suffix('.log')
    out.unlink(missing_ok=True)
    started = time.monotonic()
    timeout = False
    with log.open('w', encoding='utf8') as stream:
        process = subprocess.Popen(
            [sys.executable, str(ROOT/'nest9/solver.py'), str(path), str(out),
             '--seconds', str(budget), '--seed', '1'],
            stdout=stream, stderr=subprocess.STDOUT, start_new_session=os.name=='posix',
            env=dict(os.environ, NEST_FAST_ONLY='0', NEST_THREADS='4', NEST_PROFILE='auto'))
        try:
            process.wait(timeout=max(.1, 107 - (time.monotonic()-started)))
        except subprocess.TimeoutExpired:
            timeout = True
            if os.name == 'posix':
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait()
    elapsed = time.monotonic()-started
    try:
        c = verify.check(path, out)
    except Exception as exc:
        c = dict(valid=False, n=0, min_gap=-1, errors=[str(exc)])
    errors = list(c['errors'])
    if process.returncode or timeout:
        errors.append(f'exit={process.returncode}, timeout={timeout}')
    if not c['n']:
        errors.append('No complete sets')
    valid = c['valid'] and not errors
    within = elapsed <= 110 and not timeout
    n = c['n'] if valid and within else 0
    return dict(suite='train', test=path.name, U=math.floor(sheet/area+1e-9), n=n,
                valid=valid, within_110s=within, within_120s=elapsed<=120 and not timeout,
                util_pct=round(100*n*area/sheet,6), WA=round(sheet-n*area,2),
                min_gap=round(c['min_gap'],8), elapsed=round(elapsed,3),
                error='; '.join(errors[:3]))


def shard(index, dest):
    files = inputs()[index::N_SHARDS]
    folder = dest / f'layouts_{index:02d}'
    folder.mkdir(exist_ok=True, parents=True)
    with (dest/f'shard_{index:02d}.csv').open('w', newline='', encoding='utf8') as f:
        for i, path in enumerate(files,1):
            row = solve(path, folder)
            if i == 1:
                writer = csv.DictWriter(f,fieldnames=row)
                writer.writeheader()
            writer.writerow(row)
            f.flush()
            print(f'{i}/50', row, flush=True)
            if i == 1 and not row['valid']:
                print((folder/path.with_suffix('.log').name).read_text(errors='replace')[-3000:])
                raise RuntimeError('First test failed. Check solver installation.')


def read(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def merge(src,dest):
    expected = [p.name for p in inputs()]
    rows = []
    for k in range(N_SHARDS):
        group = read(src/f'shard_{k:02d}.csv')
        if [r['test'] for r in group] != expected[k::N_SHARDS]:
            raise ValueError(f'Missing, repeated or misplaced test in shard {k}')
        rows.extend(group)
    rows.sort(key=lambda r:r['test'])
    baseline = {r['test']:int(r['n']) for r in read(BASELINE)}
    for r in rows:
        r['v8_n'] = baseline[r['test']]
        r['delta_n'] = int(r['n'])-r['v8_n']
    dest.mkdir(parents=True,exist_ok=True)
    out = dest/'train_1000_benchmark.csv'
    with out.open('w',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    def avg(k):
        return round(statistics.mean(float(r[k]) for r in rows),5)
    n = sum(int(r['n']) for r in rows)
    valid = sum(r['valid']=='True' for r in rows)
    within = sum(r['within_110s']=='True' for r in rows)
    wins,ties,losses = [sum((r['delta_n']>0)-(r['delta_n']<0)==v for r in rows) for v in (1,0,-1)]
    overall = dict(tests=len(rows),sum_n=n,avg_n=avg('n'),contest_sum_n=n,contest_avg_n=avg('n'),
                   avg_util_pct=avg('util_pct'),avg_wa=avg('WA'),avg_elapsed_s=avg('elapsed'),
                   max_elapsed_s=max(float(r['elapsed']) for r in rows),valid=valid,within_110s=within,
                   at_least_79=sum(float(r['util_pct'])>=79 for r in rows),
                   wins=wins,ties=ties,losses=losses,delta_n=sum(r['delta_n'] for r in rows))
    stats = dict(commit=os.environ.get('GITHUB_SHA'), overall=overall, by_suite={'train':overall})
    out.with_suffix('.summary.json').write_text(json.dumps(stats,indent=2),encoding='utf8')
    lines = ['## Nest9 · 1.000 test TRAIN của BTC','',
             '| Chỉ số | Kết quả |','|---|---:|',
             f'| Hợp lệ | {valid}/1000 |',f'| Trong 110 giây | {within}/1000 |',
             f'| Tổng bộ | {n} |',f'| Bộ trung bình | {avg("n"):.3f} |',
             f'| Che phủ trung bình | {avg("util_pct"):.3f}% |',
             f'| WA trung bình | {avg("WA"):.2f} mm² |',
             f'| Đạt ít nhất 79% | {overall["at_least_79"]} |',
             f'| Giây trung bình / tối đa | {avg("elapsed"):.2f} / {overall["max_elapsed_s"]:.2f} |',
             f'| Tăng / hòa / giảm so với v8 lịch sử | {wins} / {ties} / {losses} |',
             f'| Chênh lệch số bộ | {overall["delta_n"]:+} |','',
             'Lượt lỗi hoặc quá giờ tính 0 bộ. Thời gian gồm khởi động và xuất nghiệm, chưa gồm chấm lại.']
    (dest/'summary.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(*lines,sep='\n')
    return valid==within==1000


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--shard',type=int,choices=range(N_SHARDS))
    mode.add_argument('--merge',type=Path)
    args=parser.parse_args()
    if args.merge:
        sys.exit(0 if merge(args.merge,Path('final_results')) else 1)
    shard(args.shard,Path('results'))
