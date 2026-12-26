"""Isolated CI runner, independent Shapely audit, and v1/v2/v3 summary for BOLT Final 26 v3."""
import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from cases import BTC

HERE = Path(__file__).resolve().parent

BASELINE_V1_300S_FREE = {
    '228': (84.247, 711.757),
    '232161': (85.145, 703.560),
    '282626': (88.952, 676.012),
    '44720': (87.485, 688.874),
    '54304': (86.315, 692.639),
    '9968': (82.282, 794.207),
    'IN51': (87.758, 688.477),
    'PPJ-QJM-002-100CT': (85.881, 696.836),
    'V3207-BLUE': (82.549, 727.421),
    'Z80252': (90.079, 668.031),
}
BASELINE_V1_POOLED_PCT = 85.9990
BASELINE_V1_TOTAL_FABRIC = 7047.814

BASELINE_V2_300S_FREE = {
    '228': (84.203, 712.134),
    '232161': (86.041, 696.234),
    '282626': (88.520, 679.306),
    '44720': (87.862, 685.913),
    '54304': (87.134, 686.124),
    '9968': (82.669, 790.494),
    'IN51': (88.872, 679.849),
    'PPJ-QJM-002-100CT': (86.839, 689.153),
    'V3207-BLUE': (83.461, 719.475),
    'Z80252': (89.376, 673.284),
}
BASELINE_V2_POOLED_PCT = 86.4390
BASELINE_V2_TOTAL_FABRIC = 7011.966


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def run(a):
    from check import check
    import bench_ab

    name = BTC[a.index]
    src = Path(a.dataset) / f'{name}.json'
    d = read(src)
    folder = Path(a.outputs) / a.mode / name
    folder.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, str(HERE / 'solve.py'), str(src),
        '--mode', a.mode, '--seconds', str(a.seconds),
        '--seed', str(a.seed), '--out', str(folder),
    ]
    start = time.monotonic()
    cutoff = False
    try:
        subprocess.run(cmd, timeout=a.seconds + 25, check=True)
    except subprocess.TimeoutExpired:
        cutoff = True
        print('Time limit reached, validating saved incumbent.')
    elapsed = time.monotonic() - start
    report = read(folder / 'report.json')

    plans = []
    indep_ok = True
    indep_errors = []
    for opt in report['plans']:
        sol_path = folder / opt['file']
        sol = read(sol_path)
        metrics = check(d, sol, a.mode)
        audit = bench_ab.audit_plan(d, sol, a.mode)
        if not audit.get('valid', audit.get('ok', False)):
            indep_ok = False
            indep_errors.append(f"{opt['file']}: {audit.get('violations', audit.get('errors', []))[:2]}")
        plans.append((metrics['fabric_m'], opt['file'], metrics))

    _, best_file, m = min(plans, key=lambda x: x[0])
    best_opt = next((p for p in report['plans'] if p['file'] == best_file), report['plans'][0])
    sources = ','.join(sorted(set(best_opt.get('sources', []))))
    row = dict(
        test=name,
        mode=a.mode,
        W=d['W'],
        plans=len(plans),
        best=best_file,
        efficiency_pct=m['efficiency_pct'],
        fabric_m=m['fabric_m'],
        waste_m=m['waste_m'],
        markers=m['marker_count'],
        spreads=m['spread_count'],
        seconds=round(elapsed, 3),
        checkpoint_only=cutoff or not report.get('complete', False),
        valid=True,
        indep_audit=indep_ok,
        sources=sources,
    )
    print(json.dumps(row))
    (folder / 'result.json').write_text(json.dumps(row, indent=2), encoding='utf-8')
    if len(plans) < 3:
        raise ValueError(f'Expected >= 3 valid plans, got {len(plans)}')
    if not indep_ok:
        raise ValueError(f'Independent Shapely audit failed: {indep_errors}')


def merge(merged_dir='merged', expected_modes=None):
    rows = [read(p) for p in Path(merged_dir).rglob('result.json')]
    if not rows:
        raise ValueError(f'No result.json files found under {merged_dir}')

    modes_present = [m for m in ('free', 'set', 'fixed') if any(r['mode'] == m for r in rows)]
    modes_order = [m for m in expected_modes if m in ('free', 'set', 'fixed')] if expected_modes else modes_present
    by_key = {(r['mode'], r['test']): r for r in rows}

    fieldnames = [
        'mode', 'test', 'W', 'plans', 'markers', 'spreads',
        'fabric_m', 'waste_m', 'efficiency_pct', 'seconds',
        'checkpoint_only', 'valid', 'indep_audit', 'best', 'sources',
    ]
    with open('summary.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        w.writeheader()
        for mode in modes_order:
            for name in BTC:
                r = by_key.get((mode, name))
                if r:
                    w.writerow(r)

    lines = [
        '# BOLT Final 26 v3 — CPU-Native 300s BTC Finals Benchmark Summary',
        '',
        'Engine: **CPU-Native C++17 OpenMP LNS (`bolt_native`, `-O3 -march=native -fopenmp`) + Native Rust `spyrrow` (`x86-64-v3 + fat-LTO`) + Dual-Profile `2+2` Multi-Island (`sep=None, 1e-3, 25/12 & 36/18`) + Antiparallel `set_seed` Island + Zero-Tail All-Size Cover Repair**.',
        '',
        '## Mode Overview (Area-Weighted Pooled Score)',
        '',
        '| Mode | Valid | Pooled Coverage | Mean 10-Case | Total Fabric (m) | Avg Markers | vs v1 (85.999%) | vs v2 (86.439%) |',
        '|---|---:|---:|---:|---:|---:|---:|---:|',
    ]

    mode_stats = {}
    for mode in modes_order:
        mrows = [by_key[(mode, n)] for n in BTC if (mode, n) in by_key]
        tot_area = sum(r['fabric_m'] * r['W'] for r in mrows)
        tot_waste = sum(r['waste_m'] * r['W'] for r in mrows)
        pct = 100.0 * (1.0 - tot_waste / tot_area) if tot_area else 0.0
        mean_pct = sum(r['efficiency_pct'] for r in mrows) / len(mrows) if mrows else 0.0
        fab = sum(r['fabric_m'] for r in mrows)
        avg_mk = sum(r['markers'] for r in mrows) / len(mrows) if mrows else 0.0
        ok_cnt = sum(1 for r in mrows if r.get('valid') and r.get('indep_audit', True) and r.get('plans', 0) >= 3)
        d1 = f'{pct - BASELINE_V1_POOLED_PCT:+.4f} pp ({BASELINE_V1_TOTAL_FABRIC - fab:+.2f} m)' if mode == 'free' else '—'
        d2 = f'{pct - BASELINE_V2_POOLED_PCT:+.4f} pp ({BASELINE_V2_TOTAL_FABRIC - fab:+.2f} m)' if mode == 'free' else '—'
        mode_stats[mode] = (ok_cnt, len(BTC), pct, mean_pct, fab, avg_mk)
        lines.append(
            f'| `{mode}` | {ok_cnt}/{len(BTC)} | **{pct:.4f}%** | {mean_pct:.4f}% | {fab:.3f} | {avg_mk:.2f} | {d1} | {d2} |'
        )

    for mode in modes_order:
        ok_cnt, total_cnt, pct, mean_pct, fab, avg_mk = mode_stats[mode]
        lines.extend([
            '',
            f'## Detailed Results — `{mode}` ({ok_cnt}/{total_cnt} PASS · Pooled **{pct:.4f}%** · Mean **{mean_pct:.4f}%** · Fabric **{fab:.3f} m**)',
            '',
        ])
        if mode == 'free':
            lines.append('| Input | Mk | Fabric (m) | **v3 Coverage** | v2 300s | vs v2 | v1 300s | vs v1 | Wall (s) | Audit | Sources |')
            lines.append('|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|')
        else:
            lines.append('| Input | Mk | Fabric (m) | Waste (m) | **v3 Coverage** | Wall (s) | Audit | Sources |')
            lines.append('|---|---:|---:|---:|---:|---:|---|---|')

        for name in BTC:
            r = by_key.get((mode, name))
            if not r:
                lines.append(f'| {name} | — | — | Missing | — | — | — | — | — | FAIL | — |' if mode == 'free' else f'| {name} | — | — | — | Missing | — | FAIL | — |')
                continue
            audit_tag = 'PASS' if (r.get('valid') and r.get('indep_audit', True) and not r.get('checkpoint_only')) else (
                'PASS (ckpt)' if (r.get('valid') and r.get('indep_audit', True)) else 'FAIL'
            )
            if mode == 'free':
                b1_pct, _ = BASELINE_V1_300S_FREE.get(name, (0.0, 0.0))
                b2_pct, _ = BASELINE_V2_300S_FREE.get(name, (0.0, 0.0))
                lines.append(
                    f"| {name} | {r['markers']} | {r['fabric_m']:.3f} | **{r['efficiency_pct']:.3f}%** | "
                    f"{b2_pct:.3f}% | {r['efficiency_pct'] - b2_pct:+.3f} pp | "
                    f"{b1_pct:.3f}% | {r['efficiency_pct'] - b1_pct:+.3f} pp | "
                    f"{r['seconds']:.1f} | {audit_tag} | `{r.get('sources', '')}` |"
                )
            else:
                lines.append(
                    f"| {name} | {r['markers']} | {r['fabric_m']:.3f} | {r['waste_m']:.3f} | "
                    f"**{r['efficiency_pct']:.3f}%** | {r['seconds']:.1f} | {audit_tag} | `{r.get('sources', '')}` |"
                )

    msg = '\n'.join(lines) + '\n'
    Path('summary.md').write_text(msg, encoding='utf-8')
    print(msg)
    step_summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if step_summary:
        with open(step_summary, 'a', encoding='utf-8') as out:
            out.write(msg)

    expected_keys = {(m, n) for m in modes_order for n in BTC}
    missing = expected_keys - set(by_key)
    bad = [r for r in rows if r.get('plans', 0) < 3 or not r.get('indep_audit', True)]
    if missing or bad:
        raise ValueError(f'Incomplete or invalid benchmark: missing={len(missing)}, bad={len(bad)}')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--index', type=int)
    p.add_argument('--mode', choices=['fixed', 'set', 'free'], default='free')
    p.add_argument('--seconds', type=int, default=300)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--dataset', default='dataset')
    p.add_argument('--outputs', default='outputs')
    p.add_argument('--merge', action='store_true')
    p.add_argument('--merged-dir', default='merged')
    p.add_argument('--modes', default='', help='Expected modes for --merge, e.g. free,set,fixed')
    a = p.parse_args()
    if a.merge or a.index is None:
        exp = [m.strip() for m in a.modes.split(',') if m.strip()] or None
        merge(a.merged_dir, exp)
    else:
        run(a)
