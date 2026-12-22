"""Analytic polygon relaxation. Wall allowance is independent of pair padding."""
import copy
import ctypes
from pathlib import Path
import time

import numpy as np
from scipy.optimize import minimize
from shapely.geometry import Polygon
from shapely import affinity
from shapely.strtree import STRtree


class Deadline(Exception):
    pass


def load_kernel(path=None):
    here = Path(__file__).resolve().parent
    candidates = [Path(path)] if path else [here / 'libfast.so', here.parent / 'R' / 'libfast.so']
    for candidate in candidates:
        if candidate.exists():
            library = ctypes.CDLL(str(candidate))
            function = library.evaluate
            dp = ctypes.POINTER(ctypes.c_double)
            function.argtypes = [ctypes.c_size_t, ctypes.POINTER(ctypes.c_int32), dp, dp, dp,
                                 ctypes.c_double, ctypes.c_double, ctypes.c_double, dp]
            function.restype = ctypes.c_double
            return library, function
    raise FileNotFoundError('libfast.so missing: ' + ', '.join(map(str, candidates)))


def kernel_evaluate(function, offsets, vertices, radii, state, length, width, wall):
    """Arrays must be C contiguous float64 (offsets int32). Returns value, gradient."""
    gradient = np.zeros_like(state)
    dp = ctypes.POINTER(ctypes.c_double)
    value = function(len(radii), offsets.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
                     vertices.ctypes.data_as(dp), radii.ctypes.data_as(dp),
                     state.ctypes.data_as(dp), length, width, wall,
                     gradient.ctypes.data_as(dp))
    return float(value), gradient


def optimize(data, placed, target, deadline, seed, shape_polygon, stop_event=None):
    started = time.perf_counter()
    n = len(placed)
    diag = dict(attempts=0, evaluations=0, rotations=0, minimum_penalty=None,
                elapsed_s=0., finite_lengths=[], feasible=False, pieces=n,
                geometry='actual polygons, conservative round padding, analytic gradient')
    if not n:
        return None, diag

    def check_deadline():
        if time.perf_counter() >= deadline or (stop_event is not None and stop_event.is_set()):
            raise Deadline()

    try:
        check_deadline()
        library, function = load_kernel()
        L, W = float(data['L']), float(data['W'])
        # Shapely round arcs are inscribed. Inflate so their supporting lines
        # remain at least half the requested clearance from the actual polygon.
        clearance = 1.03
        allowance = clearance / 2
        resolution = 4
        buffer_radius = (allowance + 1e-7) / np.cos(np.pi / (4 * resolution))
        centers, radii, raw, padded, initial = [], [], [], [], []
        for item in placed:
            check_deadline()
            points = np.asarray(shape_polygon(data['pieces'][item['item_id']]), dtype=np.float64)
            center = (points.min(axis=0) + points.max(axis=0)) / 2
            local = points - center
            polygon = Polygon(local)
            if not polygon.is_valid or polygon.is_empty or polygon.area <= 0:
                raise ValueError('shape_polygon returned an invalid simple polygon')
            # No topology repair: that could silently change the source geometry.
            expanded = polygon.buffer(buffer_radius, resolution=resolution)
            if expanded.geom_type != 'Polygon' or expanded.interiors:
                raise ValueError('buffer must produce one polygon without holes')
            coords = np.asarray(expanded.exterior.coords[:-1], dtype=np.float64)
            signed = np.sum(coords[:, 0] * np.roll(coords[:, 1], -1)
                            - coords[:, 1] * np.roll(coords[:, 0], -1))
            if signed < 0:
                coords = coords[::-1]
            radius = max(1., float(np.linalg.norm(local, axis=1).max()))
            angle = np.deg2rad(float(item['transformation']['rotation']))
            c, s = np.cos(angle), np.sin(angle)
            xy = center @ np.array([[c, s], [-s, c]]) + np.asarray(item['transformation']['translation'])
            centers.append(center); radii.append(radius); raw.append(polygon); padded.append(coords)
            initial.append([xy[0], xy[1], angle * radius])
        radii = np.ascontiguousarray(radii, dtype=np.float64)
        initial = np.asarray(initial, dtype=np.float64)
        offsets = np.asarray([0] + list(np.cumsum([len(p) for p in padded])), dtype=np.int32)
        vertices = np.ascontiguousarray(np.concatenate(padded), dtype=np.float64)
        rng = np.random.default_rng(seed)
        state = initial.copy()
        # Compress only x to fit the desired sheet; every piece remains movable.
        extent = max(affinity.translate(affinity.rotate(raw[i], state[i, 2] / radii[i],
                     origin=(0, 0), use_radians=True), *state[i, :2]).bounds[2] for i in range(n))
        state[:, 0] *= min(1., L / max(extent, 1.))
        if seed:
            state[:, :2] += rng.normal(0, .6, (n, 2))
            state[:, 2] += rng.normal(0, 1.2, n)
        best_state, best_score = None, float('inf')
        # A shifted, expanded wall box gives raw polygons their own wall budget;
        # pair clearance padding does not unnecessarily shrink the usable sheet.
        weight = 10.
        history=[]
        stale=0
        tick=time.perf_counter()
        diag['pace']={'stopped':False,'samples':history}
        for tolerance in (1e-8, 1e-11, 1e-14):
            check_deadline()
            diag['attempts'] += 1

            def evaluate(flat):
                nonlocal best_score, best_state, stale, tick
                check_deadline()
                current = np.ascontiguousarray(flat.reshape(n, 3))
                shifted = current.copy()
                shifted[:, :2] += allowance
                value, gradient = kernel_evaluate(function, offsets, vertices, radii,
                    shifted, L + 2 * allowance, W + 2 * allowance, weight)
                diag['evaluations'] += 1
                if not np.isfinite(value) or not np.all(np.isfinite(gradient)):
                    raise ValueError('kernel returned nonfinite objective or gradient')
                if value < best_score:
                    best_score, best_state = value, current.copy()
                # Sample the monotone best objective every 2 seconds.
                now=time.perf_counter()
                if not history or now-tick>=2.:
                    tick=now
                    history.append((round(now-started,3),float(best_score)))
                    if len(history)>=4 and best_score>1e-6 and diag['evaluations']>=80:
                        previous=history[-4][1]
                        gain=(previous-best_score)/max(previous,1e-12)
                        stale=stale+1 if gain<.01 else 0
                        if stale>=2 and deadline-now>.5:
                            diag['pace'].update(stopped=True,gain6=float(gain),remaining=round(deadline-now,3))
                            raise Deadline()
                return value, gradient.ravel()

            result = minimize(evaluate, state.ravel(), jac=True, method='L-BFGS-B',
                options=dict(maxiter=350, maxls=25, ftol=tolerance, gtol=1e-7, maxcor=12))
            state = result.x.reshape(n, 3).copy()
            diag['last_message'] = str(result.message)
            if best_score < 1e-12:
                break
    except Deadline:
        diag['deadline'] = not diag.get('pace',{}).get('stopped',False)
    except (OSError, ValueError) as error:
        diag['error'] = str(error)
    if 'best_state' not in locals() or best_state is None:
        diag['elapsed_s'] = time.perf_counter() - started
        return None, diag
    diag['minimum_penalty'] = float(best_score)
    diag['rotations'] = int(np.count_nonzero(np.abs(best_state[:, 2] - initial[:, 2]) > 1e-6))
    out = copy.deepcopy(placed)
    actual = []
    for i, item in enumerate(out):
        angle = best_state[i, 2] / radii[i]
        c, s = np.cos(angle), np.sin(angle)
        trans = best_state[i, :2] - centers[i] @ np.array([[c, s], [-s, c]])
        item['transformation'] = dict(rotation=float(np.rad2deg(angle)), translation=trans.tolist())
        actual.append(affinity.translate(affinity.rotate(raw[i], angle,
                      origin=(0, 0), use_radians=True), *best_state[i, :2]))
    bounds = np.asarray([p.bounds for p in actual])
    diag['finite_lengths'] = [float(bounds[:, 2].max())]
    inside = bool(np.all(bounds[:, :2] >= -1e-8) and np.all(bounds[:, 2:] <= [L + 1e-8, W + 1e-8]))
    # Vectorized spatial candidate filtering avoids a quadratic Python scan.
    pairs = STRtree(actual).query(actual, predicate='dwithin', distance=1.0001)
    left, right = pairs[:, pairs[0] < pairs[1]]
    diag['feasible'] = inside and all(actual[i].distance(actual[j]) >= 1.0001
                                      for i, j in zip(left, right))
    diag['elapsed_s'] = time.perf_counter() - started
    return out, diag
