"""CPU-native C++17 + OpenMP Strip-Compression & Ruin-and-Recreate LNS Engine."""
import ctypes as ct
from functools import lru_cache
import os
from pathlib import Path
import subprocess
from time import monotonic

import numpy as np

import check

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'bolt_native.cpp'
LIB = ROOT / ('bolt_native.dll' if os.name == 'nt' else 'libbolt_native.so')

MODES = ('fixed', 'set', 'free')


def _compile_cmds():
    base = [
        'g++', '-O3', '-march=native', '-mtune=native', '-ffast-math',
        '-funroll-loops', '-std=c++17',
    ]
    platform = ['-shared', '-static'] if os.name == 'nt' else ['-shared', '-fPIC']
    omp_cmd = base + ['-fopenmp'] + platform + [SRC.name, '-o', LIB.name]
    no_omp_cmd = base + platform + [SRC.name, '-o', LIB.name]
    return omp_cmd, no_omp_cmd


def build():
    """Compile bolt_native.cpp into bolt_native.dll / libbolt_native.so and print flags."""
    omp_cmd, no_omp_cmd = _compile_cmds()
    try:
        print('Compiling native engine:', ' '.join(omp_cmd), flush=True)
        subprocess.run(omp_cmd, cwd=ROOT, check=True)
        # Verify the compiled binary actually loads (e.g., OpenMP runtime available)
        ct.CDLL(str(LIB))
    except Exception as exc:
        print(f'OpenMP build/load failed ({exc}); falling back without -fopenmp:',
              ' '.join(no_omp_cmd), flush=True)
        subprocess.run(no_omp_cmd, cwd=ROOT, check=True)
        ct.CDLL(str(LIB))
    lib.cache_clear()
    return LIB


@lru_cache(None)
def lib():
    if not LIB.exists():
        build()
    h = ct.CDLL(str(LIB))
    I, D, V = ct.c_int, ct.c_double, ct.c_void_p
    h.tighten_2d_native.argtypes = [I, D, V, V, V, V]
    h.tighten_2d_native.restype = None
    h.native_lns_compress.argtypes = [
        I, D, I, I, I, I,
        V, V, V,
        V, V, V,
    ]
    h.native_lns_compress.restype = I
    return h


def _arrays(layout):
    verts = [np.asarray(p['vertices'], dtype=np.float64) for p in layout]
    nv = np.array([len(v) for v in verts], dtype=np.int32)
    xy = np.ascontiguousarray(np.concatenate(verts), dtype=np.float64)
    return nv, xy


def _reconstruct(layout, nv, xy):
    splits = np.split(xy, np.cumsum(nv)[:-1])
    return [dict(p, vertices=v.round(9).tolist()) for p, v in zip(layout, splits)]


def compact_2d(layout, W):
    """6-pass continuous 2D alternating compaction preserving exact angles and vertex order."""
    if not layout:
        return []
    nv, xy = _arrays(layout)
    dx = np.zeros(len(nv), dtype=np.float64)
    dy = np.zeros(len(nv), dtype=np.float64)
    lib().tighten_2d_native(
        len(nv), float(W),
        nv.ctypes.data, xy.ctypes.data,
        dx.ctypes.data, dy.ctypes.data,
    )
    xy[:, 0] += np.repeat(dx, nv)
    xy[:, 1] += np.repeat(dy, nv)
    xy[:, 0] -= xy[:, 0].min()
    return _reconstruct(layout, nv, xy)


def compress(data, layout, ratio, mode, sets=None, length=None,
             budget_s=2.0, seed=42, threads=4):
    """Run CPU-native parallel LNS strip compression with strict MarkerChecker validation.

    Returns (best_layout, stats_dict). Always returns original layout if no valid gain.
    """
    t0 = monotonic()
    if mode not in MODES:
        raise ValueError(f'Unknown mode: {mode}')
    mode_id = MODES.index(mode)

    if not layout or len(layout) < 2 or budget_s <= 0:
        L = max((x for p in layout for x, _ in p['vertices']), default=0.0) if layout else 0.0
        return layout, dict(
            before_mm=float(L), after_mm=float(L), saved_mm=0.0,
            evals=0, evals_per_sec=0.0, elapsed_s=monotonic() - t0, valid=True,
        )

    checker = check.MarkerChecker(data)
    try:
        before_mm = float(checker.validate_marker(layout, ratio, mode, sets, length))
    except ValueError:
        L = max(x for p in layout for x, _ in p['vertices'])
        return layout, dict(
            before_mm=float(L), after_mm=float(L), saved_mm=0.0,
            evals=0, evals_per_sec=0.0, elapsed_s=monotonic() - t0, valid=False,
        )

    nv, xy = _arrays(layout)
    # Map arbitrary hashable set_id values (int or str) to contiguous int32 IDs
    sid_map = {}
    sids = np.empty(len(layout), dtype=np.int32)
    for i, p in enumerate(layout):
        raw_sid = p['set_id']
        mapped = sid_map.get(raw_sid)
        if mapped is None:
            mapped = len(sid_map)
            sid_map[raw_sid] = mapped
        sids[i] = mapped

    out_xy = np.empty_like(xy)
    out_flipped = np.zeros(len(layout), dtype=np.int32)
    out_evals = ct.c_longlong(0)

    budget_ms = max(1, int(round(float(budget_s) * 1000.0)))
    W = float(data['W'])

    t_run = monotonic()
    rc = lib().native_lns_compress(
        len(layout), W, mode_id, budget_ms, int(seed) % 2147483647, max(1, int(threads)),
        nv.ctypes.data, xy.ctypes.data, sids.ctypes.data,
        out_xy.ctypes.data, out_flipped.ctypes.data, ct.byref(out_evals),
    )
    run_s = max(1e-9, monotonic() - t_run)

    best_layout = layout
    after_mm = before_mm
    valid = True

    if rc == 1:
        cand = _reconstruct(layout, nv, out_xy)
        try:
            cand_L = float(checker.validate_marker(cand, ratio, mode, sets, length))
            if cand_L < before_mm - 1e-6:
                best_layout = cand
                after_mm = cand_L
        except ValueError:
            # Strict safety fallback: never return an invalid marker
            best_layout = layout
            after_mm = before_mm

    elapsed_s = monotonic() - t0
    evals = int(out_evals.value)
    stats = dict(
        before_mm=before_mm,
        after_mm=after_mm,
        saved_mm=before_mm - after_mm,
        evals=evals,
        evals_per_sec=evals / run_s,
        elapsed_s=elapsed_s,
        valid=valid,
    )
    return best_layout, stats


if __name__ == '__main__':
    build()
