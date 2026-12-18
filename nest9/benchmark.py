"""Benchmark 20 disjoint shards of contest inputs for Nest9.6 and verify merged results."""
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
BASELINE_V8 = ROOT / 'demo_ver_7/benchmark_results/train_1000_benchmark.csv'
BASELINE_V8_BY_SUITE = {
    'train': ROOT / 'demo_ver_7/benchmark_results/train_1000_benchmark.csv',
    'btc_base': ROOT / 'demo_ver_7/benchmark_results/train_1000_benchmark.csv',
    'bound_stress': ROOT / 'demo_ver_7/benchmark_results/vinhtg_1000/vinhtg_1000_benchmark.csv',
    'vinhtg': ROOT / 'demo_ver_7/benchmark_results/vinhtg_1000/vinhtg_1000_benchmark.csv',
}
N_SHARDS = 20

SUITES = {
    'train': (ROOT / 'TRAIN' / 'train', 'set_*.json'),
    'btc_base': (ROOT / 'TRAIN' / 'train', 'set_*.json'),
    'bound_stress': (ROOT / 'NestBench-4100' / 'BoundStress-1000' / 'train', '*.json'),
    'syn_morph': (ROOT / 'NestBench-4100' / 'Syn-Morph-1000', 'morph_*.json'),
    'syn_adv': (ROOT / 'NestBench-4100' / 'Syn-Adv-2000', 'adv_*.json'),
    'syn_disk': (ROOT / 'NestBench-4100' / 'Syn-Disk-100', 'disk_*.json'),
    # Backward-compatible aliases
    'vinhtg': (ROOT / 'NestBench-4100' / 'BoundStress-1000' / 'train', '*.json'),
    'gen_test': (ROOT / 'NestBench-4100' / 'Syn-Morph-1000', 'morph_*.json'),
    'gen_circle': (ROOT / 'NestBench-4100' / 'Syn-Disk-100', 'disk_*.json'),
}


def inputs(suite='train'):
    folder, pattern = SUITES[suite]
    files = sorted(p for p in folder.glob(pattern) if p.name.lower() != 'manifest.json')
    if suite == 'train':
        if [p.name for p in files] != [f'set_{i:06d}.json' for i in range(1000)]:
            raise ValueError('Expected exactly set_000000 through set_000999')
    elif not files:
        raise ValueError(f'No JSON tests found in {folder}')
    return files


def solve(path, folder, suite='train', budget=110, seed=1):
    folder.mkdir(parents=True, exist_ok=True)
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    area = sum(p['quantity'] * (math.pi*p['radius']**2 if 'radius' in p
               else verify.Polygon(p['vertices']).area) for p in data['pieces'])
    sheet = data['L'] * data['W']
    out = folder / path.name
    log = out.with_suffix('.log')
    out.unlink(missing_ok=True)
    started = time.monotonic()
    timeout = False
    # Allow Nest9.6 hard_cap (114.5s) to exit cleanly inside the 120s official contest limit
    kill_at = max(15.0, min(116.5, float(budget) + 6.5))
    with log.open('w', encoding='utf8') as stream:
        process = subprocess.Popen(
            [sys.executable, str(ROOT/'nest9/solver.py'), str(path), str(out),
             '--seconds', str(budget), '--seed', str(seed)],
            stdout=stream, stderr=subprocess.STDOUT, start_new_session=os.name=='posix',
            env=dict(os.environ, NEST_FAST_ONLY='0', NEST_THREADS='4', NEST_PROFILE='auto'))
        try:
            process.wait(timeout=max(.1, kill_at - (time.monotonic()-started)))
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
    within_110 = elapsed <= 110.0 and not timeout
    within_120 = elapsed <= 120.0 and not timeout
    n = c['n'] if valid and within_120 else 0
    return dict(suite=suite, test=path.name, U=math.floor(sheet/area+1e-9), n=n,
                valid=valid, within_110s=within_110, within_120s=within_120,
                util_pct=round(100*n*area/sheet,6), WA=round(sheet-n*area,2),
                min_gap=round(c['min_gap'],8), elapsed=round(elapsed,3),
                error='; '.join(errors[:3]))


def shard(index, dest, suite='train', budget=110, seed=1):
    files = inputs(suite)[index::N_SHARDS]
    folder = dest / f'layouts_{index:02d}'
    folder.mkdir(exist_ok=True, parents=True)
    total = len(files)
    csv_path = dest / f'shard_{index:02d}.csv'
    fieldnames = ['suite','test','U','n','valid','within_110s','within_120s','util_pct','WA','min_gap','elapsed','error']
    with csv_path.open('w', newline='', encoding='utf8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for i, path in enumerate(files, 1):
            row = solve(path, folder, suite=suite, budget=budget, seed=seed)
            writer.writerow(row)
            f.flush()
            print(f'{i}/{total}', row, flush=True)
            if i == 1 and not row['valid'] and 'exit=0' not in row['error'] and 'No complete sets' not in row['error']:
                print((folder/path.with_suffix('.log').name).read_text(errors='replace')[-3000:])
                raise RuntimeError('First test failed with solver crash. Check solver installation.')


def read(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def merge(src, dest, suite='train'):
    expected = [p.name for p in inputs(suite)]
    rows = []
    for k in range(N_SHARDS):
        group = read(src/f'shard_{k:02d}.csv')
        if [r['test'] for r in group] != expected[k::N_SHARDS]:
            raise ValueError(f'Missing, repeated or misplaced test in shard {k}')
        rows.extend(group)
    rows.sort(key=lambda r: r['test'])

    base_csv = BASELINE_V8_BY_SUITE.get(suite)
    has_v8 = bool(base_csv and base_csv.is_file())
    if has_v8:
        baseline = {r['test']: int(r['n']) for r in read(base_csv)}
        if all(r['test'] in baseline for r in rows):
            for r in rows:
                r['v8_n'] = baseline[r['test']]
                r['delta_n'] = int(r['n']) - r['v8_n']
        else:
            has_v8 = False

    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f'{suite}_{len(rows)}_benchmark.csv'
    with out.open('w', encoding='utf8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)

    def avg(k):
        return round(statistics.mean(float(r[k]) for r in rows), 5)

    total_tests = len(rows)
    n = sum(int(r['n']) for r in rows)
    valid = sum(r['valid'] == 'True' for r in rows)
    within_110 = sum(r['within_110s'] == 'True' for r in rows)
    within_120 = sum(r['within_120s'] == 'True' for r in rows)
    overall = dict(
        suite=suite,
        tests=total_tests,
        sum_n=n,
        avg_n=avg('n'),
        contest_sum_n=n,
        contest_avg_n=avg('n'),
        avg_util_pct=avg('util_pct'),
        avg_wa=avg('WA'),
        avg_elapsed_s=avg('elapsed'),
        max_elapsed_s=max(float(r['elapsed']) for r in rows),
        valid=valid,
        within_110s=within_110,
        within_120s=within_120,
        at_least_79=sum(float(r['util_pct']) >= 79 for r in rows),
        at_least_80=sum(float(r['util_pct']) >= 80 for r in rows),
    )
    if has_v8:
        wins, ties, losses = [sum((r['delta_n'] > 0) - (r['delta_n'] < 0) == v for r in rows) for v in (1, 0, -1)]
        overall.update(wins=wins, ties=ties, losses=losses, delta_n=sum(r['delta_n'] for r in rows))

    by_family = {}
    if suite in ('bound_stress', 'vinhtg'):
        fams = {}
        for r in rows:
            fam = '_'.join(r['test'].replace('.json', '').split('_')[:-1])
            fams.setdefault(fam, []).append(r)
        for fam, frows in sorted(fams.items()):
            by_family[fam] = dict(
                tests=len(frows),
                valid=sum(x['valid'] == 'True' for x in frows),
                sum_n=sum(int(x['n']) for x in frows),
                avg_n=round(statistics.mean(float(x['n']) for x in frows), 3),
                avg_util_pct=round(statistics.mean(float(x['util_pct']) for x in frows), 3),
                avg_elapsed_s=round(statistics.mean(float(x['elapsed']) for x in frows), 2),
            )
            if has_v8:
                by_family[fam]['delta_n'] = sum(int(x['delta_n']) for x in frows)

    stats = dict(commit=os.environ.get('GITHUB_SHA'), overall=overall, by_suite={suite: overall}, by_family=by_family)
    out.with_suffix('.summary.json').write_text(json.dumps(stats, indent=2), encoding='utf8')
    lines = [
        f'## Nest9.6 · {total_tests} test ({suite})',
        '',
        '| Chỉ số | Kết quả |',
        '|---|---:|',
        f'| Hợp lệ | {valid}/{total_tests} |',
        f'| Trong 120 giây (luật thi) | {within_120}/{total_tests} |',
        f'| Trong 110 giây | {within_110}/{total_tests} |',
        f'| Tổng bộ | {n} |',
        f'| Bộ trung bình | {avg("n"):.3f} |',
        f'| Che phủ trung bình | **{avg("util_pct"):.3f}%** |',
        f'| WA trung bình | {avg("WA"):.2f} mm² |',
        f'| Đạt ≥ 80% | {overall["at_least_80"]}/{total_tests} |',
        f'| Đạt ≥ 79% | {overall["at_least_79"]}/{total_tests} |',
        f'| Giây trung bình / tối đa | {avg("elapsed"):.2f} / {overall["max_elapsed_s"]:.2f} |',
    ]
    if has_v8:
        lines += [
            f'| Tăng / hòa / giảm so với v8 lịch sử | {overall["wins"]} / {overall["ties"]} / {overall["losses"]} |',
            f'| Chênh lệch số bộ vs v8 | {overall["delta_n"]:+} |',
        ]
    if by_family:
        lines += [
            '',
            '### Chi tiết theo 10 nhóm kịch bản biên (`BoundStress-1000`)',
            '',
            '| Nhóm (`lt_*`) | Hợp lệ | Tổng bộ | Bộ TB | Che phủ TB | Giây TB |' + (' Δ bộ vs v8 |' if has_v8 else ''),
            '|---|---:|---:|---:|---:|---:|' + ('---:|' if has_v8 else ''),
        ]
        for fam, fs in by_family.items():
            extra = f' {fs["delta_n"]:+} |' if has_v8 else ''
            lines.append(f'| `{fam}` | {fs["valid"]}/{fs["tests"]} | {fs["sum_n"]} | {fs["avg_n"]:.3f} | **{fs["avg_util_pct"]:.3f}%** | {fs["avg_elapsed_s"]:.2f}s |{extra}')
    lines += ['', 'Lượt lỗi hoặc quá 120s tính 0 bộ. Thời gian gồm khởi động và xuất nghiệm, chưa gồm chấm lại.']
    (dest / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    print(*lines, sep='\n')
    return valid == within_120 == total_tests


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--shard', type=int, choices=range(N_SHARDS))
    mode.add_argument('--merge', type=Path)
    parser.add_argument('--suite', choices=list(SUITES.keys()), default='train')
    parser.add_argument('--seconds', type=int, default=110)
    parser.add_argument('--seed', type=int, default=1)
    args = parser.parse_args()
    if args.merge:
        sys.exit(0 if merge(args.merge, Path('final_results'), suite=args.suite) else 1)
    shard(args.shard, Path('results'), suite=args.suite, budget=args.seconds, seed=args.seed)
