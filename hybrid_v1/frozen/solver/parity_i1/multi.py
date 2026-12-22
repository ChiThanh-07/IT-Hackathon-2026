"""Three CPU cooperative multistart for analytic.optimize; deadlines use perf_counter."""
import copy
import importlib
import inspect
import math
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from threadpoolctl import threadpool_limits


def _seeds(seed):
    # Start zero preserves the unperturbed baseline; two distinct stable restarts.
    base = int(seed) & 0x7fffffff
    return [0, ((base ^ 0x13579B) % 2147483646) + 1,
            ((base ^ 0x2468AC) % 2147483646) + 1]


def optimize(data, placed, target, deadline, seed, shape_polygon):
    started = time.perf_counter()
    diag = dict(attempts=0, evaluations=0, rotations=0, minimum_penalty=None,
                elapsed_s=0., feasible=False, workers=3, runs=[],
                strategy='three seeded analytic continuation starts')
    if not placed or started >= deadline:
        diag['elapsed_s'] = time.perf_counter() - started
        diag['deadline'] = started >= deadline
        return None, diag
    backend = importlib.import_module('analytic')
    accepts_stop = 'stop_event' in inspect.signature(backend.optimize).parameters
    # Reserve time for cooperative exit, collection and JSON diagnostics.
    worker_deadline = deadline - min(.15, (deadline - started) * .03)
    stop = threading.Event()
    try:
        cores = sorted(os.sched_getaffinity(0))[:3]
    except AttributeError:
        cores = []

    def run(index, run_seed):
        old_affinity = None
        try:
            if cores:
                old_affinity = os.sched_getaffinity(0)
                os.sched_setaffinity(0, {cores[index % len(cores)]})
            kwargs = dict(stop_event=stop) if accepts_stop else {}
            return backend.optimize(data, copy.deepcopy(placed), target,
                                    worker_deadline, run_seed, shape_polygon, **kwargs)
        finally:
            if old_affinity is not None:
                os.sched_setaffinity(0, old_affinity)

    results = []
    # One process-wide scope: nested per-thread scopes can restore BLAS limits early.
    with threadpool_limits(limits=1):
        pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix='packing')
        futures = {pool.submit(run, i, s): (i, s) for i, s in enumerate(_seeds(seed))}
        pending = set(futures)
        try:
            while pending and time.perf_counter() < deadline:
                done, pending = wait(pending, timeout=max(0., deadline-time.perf_counter()),
                                     return_when=FIRST_COMPLETED)
                for future in sorted(done, key=lambda f: futures[f][0]):
                    index, run_seed = futures[future]
                    try:
                        candidate, info = future.result()
                        info = dict(info)
                    except Exception as exc:
                        candidate, info = None, {'error': type(exc).__name__ + ': ' + str(exc)}
                    info.update(start=index, seed=run_seed)
                    results.append((index, candidate, info))
                    if candidate is not None and len(candidate) == len(placed) and info.get('feasible') is True:
                        stop.set()
            stop.set()
        finally:
            # Backend checks its absolute deadline and stop event each evaluation.
            # Waiting joins native calls before restoring process-wide BLAS limits.
            pool.shutdown(wait=True, cancel_futures=True)
        recorded = {r[0] for r in results}
        for future, (index, run_seed) in futures.items():
            if index not in recorded and future.done() and not future.cancelled():
                try:
                    candidate, info = future.result()
                    results.append((index, candidate, dict(info, start=index, seed=run_seed)))
                except Exception as exc:
                    results.append((index, None, dict(start=index, seed=run_seed, error=str(exc))))
    best = None
    best_key = (float('inf'), float('inf'), 999)
    for index, candidate, info in sorted(results):
        diag['runs'].append(info)
        for name in ('attempts', 'evaluations', 'rotations'):
            diag[name] += int(info.get(name, 0))
        penalty = info.get('minimum_penalty')
        if isinstance(penalty, (int, float)) and math.isfinite(penalty):
            diag['minimum_penalty'] = penalty if diag['minimum_penalty'] is None else min(diag['minimum_penalty'], penalty)
        if candidate is not None and len(candidate) == len(placed) and info.get('feasible') is True:
            # Every feasible candidate has target cardinality; smaller extent breaks ties.
            lengths = [float(x) for x in info.get('finite_lengths', []) if math.isfinite(float(x))]
            extent = info.get('final_length', lengths[-1] if lengths else float('inf'))
            key = (float(extent), float(penalty) if penalty is not None else float('inf'), index)
            if len(candidate) == len(placed) and key < best_key:
                best, best_key = candidate, key
                diag['selected_start'] = index
    diag.update(feasible=best is not None, elapsed_s=time.perf_counter()-started,
                deadline=time.perf_counter() >= deadline,
                cooperative_stop=accepts_stop)
    return best, diag

