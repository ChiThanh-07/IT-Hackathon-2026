"""Isolated CI runner, independent Shapely audit, and multi-mode summary for BOLT Final 26 v2."""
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

# Verified 300s baseline from bolt_final_26 (GitHub Actions run 51918592352, free mode).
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
        subprocess.run(cmd, timeout=a.seconds + 20, check=True)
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
    if expected_modes:
        modes_order = [m for m in expected_modes if m in ('free', 'set', 'fixed')]
    else:
        modes_order = modes_present

    by_key = {(r['mode'], r['test']): r for r in rows}

    # Write combined CSV sorted by mode & BTC case order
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
        '# BOLT Final 26 v2 — 300s BTC Finals Benchmark Summary',
        '',
        'Architecture: **Multi-Island Warm-Chain ILS + Budget-Adaptive All-Size GCD Covers + C++ 2D Alternating Compaction + Tail-Rip LNS + Smart Orientation Splits**.',
        '',
        '## Mode Overview (Area-Weighted Pooled Score)',
        '',
        '| Mode | Valid | Pooled Coverage | Total Fabric (m) | Total Waste (m) | Avg Markers | Delta vs v1 (300s free) |',
        '|---|---:|---:|---:|---:|---:|---:|',
    ]

    mode_stats = {}
    for mode in modes_order:
        mrows = [by_key[(mode, n)] for n in BTC if (mode, n) in by_key]
        tot_area = sum(r['fabric_m'] * r['W'] for r in mrows)
        tot_waste = sum(r['waste_m'] * r['W'] for r in mrows)
        pct = 100.0 * (1.0 - tot_waste / tot_area) if tot_area else 0.0
        fab = sum(r['fabric_m'] for r in mrows)
        wst = sum(r['waste_m'] for r in mrows)
        avg_mk = sum(r['markers'] for r in mrows) / len(mrows) if mrows else 0.0
        ok_cnt = sum(1 for r in mrows if r.get('valid') and r.get('indep_audit', True) and r.get('plans', 0) >= 3)
        delta_str = f'{pct - BASELINE_V1_POOLED_PCT:+.4f} pp ({BASELINE_V1_TOTAL_FABRIC - fab:+.2f} m)' if mode == 'free' else '—'
        mode_stats[mode] = (ok_cnt, len(BTC), pct, fab, wst, avg_mk)
        lines.append(
            f'| `{mode}` | {ok_cnt}/{len(BTC)} | **{pct:.4f}%** | {fab:.3f} | {wst:.3f} | {avg_mk:.2f} | {delta_str} |'
        )

    for mode in modes_order:
        ok_cnt, total_cnt, pct, fab, wst, avg_mk = mode_stats[mode]
        lines.extend([
            '',
            f'## Detailed Results — `{mode}` ({ok_cnt}/{total_cnt} PASS · Pooled **{pct:.4f}%** · Fabric **{fab:.3f} m**)',
            '',
        ])
        if mode == 'free':
            lines.append('| Input | Plans | Mk | Sp | Fabric (m) | Waste (m) | Coverage | v1 300s | Delta | Saved (m) | Wall (s) | Audit |')
            lines.append('|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|')
        else:
            lines.append('| Input | Plans | Mk | Sp | Fabric (m) | Waste (m) | Coverage | Wall (s) | Audit | Sources |')
            lines.append('|---|---:|---:|---:|---:|---:|---:|---:|---|---|')

        for name in BTC:
            r = by_key.get((mode, name))
            if not r:
                if mode == 'free':
                    lines.append(f'| {name} | — | — | — | — | — | Missing | — | — | — | — | FAIL |')
                else:
                    lines.append(f'| {name} | — | — | — | — | — | Missing | — | FAIL | — |')
                continue
            audit_tag = 'PASS' if (r.get('valid') and r.get('indep_audit', True) and not r.get('checkpoint_only')) else (
                'PASS (ckpt)' if (r.get('valid') and r.get('indep_audit', True)) else 'FAIL'
            )
            if mode == 'free':
                b_pct, b_fab = BASELINE_V1_300S_FREE.get(name, (0.0, 0.0))
                d_pct = r['efficiency_pct'] - b_pct
                d_fab = b_fab - r['fabric_m']
                lines.append(
                    f"| {name} | {r['plans']} | {r['markers']} | {r['spreads']} | "
                    f"{r['fabric_m']:.3f} | {r['waste_m']:.3f} | **{r['efficiency_pct']:.3f}%** | "
                    f"{b_pct:.3f}% | {d_pct:+.3f} pp | {d_fab:+.3f} | {r['seconds']:.1f} | {audit_tag} |"
                )
            else:
                lines.append(
                    f"| {name} | {r['plans']} | {r['markers']} | {r['spreads']} | "
                    f"{r['fabric_m']:.3f} | {r['waste_m']:.3f} | **{r['efficiency_pct']:.3f}%** | "
                    f"{r['seconds']:.1f} | {audit_tag} | `{r.get('sources', '')}` |"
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
