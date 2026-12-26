"""Mixed-size Multi-Island ILS & Warm-Chain packing engine over spyrrow 0.10.0.

Maintains a persistent top-2 elite archive per (ratio, mode, split_key) so
repeat visits warm-continue directly from prior spyrrow StripPackingSolutions
instead of restarting from scratch, while running parallel multi-island races
(GIL-free Rust threads) to combine deep compression with basin-hopping escape.
"""
from __future__ import annotations

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import isfinite, remainder
from numbers import Integral
import logging
import os
import threading
import time

import spyrrow

if __package__:
    from .check import MarkerChecker
    try:
        from . import orient_search
    except ImportError:
        orient_search = None
else:
    from check import MarkerChecker
    try:
        import orient_search
    except ImportError:
        orient_search = None

log = logging.getLogger(__name__)


def _poly_area(pts):
    n = len(pts)
    return 0.5 * abs(
        sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    )


def _size_areas(data):
    areas = defaultdict(float)
    for p in data["pieces"]:
        areas[p["size"]] += _poly_area(p["vertices"]) * p["quantity"]
    return areas


def _groups(data, ratio, mode, seed=0, split_id=0):
    """Group identical copies by size and forced set direction.

    In 'set' mode, split_id selects one of 4 deterministic high-synergy
    orientation partitions (instead of random coin flips):
      0: Size-Balanced Descending Area Alternating (XL->L->M->S, 0/180 global)
      1: Per-Size Balanced + Reversed Phase (Thue-Morse parity on odd sizes)
      2: Antipodal Large-vs-Small (larger half of kit area at 0, smaller at 180)
      3: All 0-degree fallback (valid in set mode; wins on symmetric kits)
    """
    sizes = tuple(s for s, n in data["order"].items() if n > 0)
    if (len(sizes) != len(ratio) or not all(isinstance(n, Integral) and n >= 0 for n in ratio)
            or not sum(ratio) or mode not in ("fixed", "set", "free")):
        raise ValueError("Invalid marker ratio or orientation mode")

    kits = defaultdict(list)
    if mode != "set":
        sid = 0
        for size, n in zip(sizes, ratio):
            for _ in range(n):
                sid += 1
                kits[size, 1].append(sid)
        return kits

    areas = _size_areas(data)
    ordered = sorted(range(len(sizes)), key=lambda i: (-areas[sizes[i]], i))
    sp = int(split_id) % 4
    sid = 0

    if sp == 0:
        # Descending kit area alternating globally: largest kits always pair
        # nose-to-tail and every even-count size splits 50/50.
        for i in ordered:
            size = sizes[i]
            for _ in range(ratio[i]):
                flipped = bool(sid % 2)
                sid += 1
                kits[size, -1 if flipped else 1].append(sid)
    elif sp == 1:
        # Per-size balanced with reversed/paired phase across odd-count sizes
        # so odd sizes explore complementary groupings (e.g. {XL,S} vs {L,M}).
        odd_idx = 0
        for i in ordered:
            size, n = sizes[i], ratio[i]
            if not n:
                continue
            start = (1 if (odd_idx % 4 in (1, 2)) else 0) if (n % 2 == 1) else 0
            if n % 2 == 1:
                odd_idx += 1
            for j in range(n):
                flipped = bool((j + start) % 2)
                sid += 1
                kits[size, -1 if flipped else 1].append(sid)
    elif sp == 2:
        # Antipodal large-vs-small: larger half of total kit area at 0,
        # smaller half at 180.
        total_area = sum(areas[sizes[i]] * ratio[i] for i in ordered)
        half = 0.5 * total_area
        acc = 0.0
        total_kits = sum(ratio)
        for i in ordered:
            size, a = sizes[i], areas[sizes[i]]
            for _ in range(ratio[i]):
                if total_kits <= 1:
                    flipped = False
                elif sid == 0:
                    flipped = False
                elif sid == total_kits - 1 and acc >= half:
                    flipped = True
                else:
                    flipped = acc >= half
                acc += a
                sid += 1
                kits[size, -1 if flipped else 1].append(sid)
    else:
        # All 0-degree fallback.
        for i in ordered:
            size = sizes[i]
            for _ in range(ratio[i]):
                sid += 1
                kits[size, 1].append(sid)
    return kits


def _split_signature(kits):
    """Canonical signature invariant under global 180-degree strip reversal."""
    pos = tuple(sorted((size, sign, len(ids)) for (size, sign), ids in kits.items()))
    neg = tuple(sorted((size, -sign, len(ids)) for (size, sign), ids in kits.items()))
    return min(pos, neg)


def _instance_from_kits(data, kits, mode):
    angles = [0., 180.] if mode == "free" else [0.]
    items, records = [], {}
    slack = float(data["W"])
    for p in data["pieces"]:
        size = p["size"]
        for sign in (1, -1):
            ids = kits.get((size, sign))
            if not ids:
                continue
            raw = [(sign * x, sign * y) for x, y in p["vertices"]]
            xmin, ymin = map(min, zip(*raw))
            coords = [(x - xmin, y - ymin) for x, y in raw]
            # Keep the input vertex list intact for export; only strip
            # redundant consecutive duplicates in the engine contour.
            ring = [pt for j, pt in enumerate(coords) if not j or pt != coords[j - 1]]
            if ring[-1] == ring[0]:
                ring.pop()
            slack = min(slack, float(data["W"]) - max(y for x, y in ring))
            pid = str(len(items))
            owners = [sid for sid in ids for _ in range(p["quantity"])]
            records[pid] = size, p["id"], owners, coords
            items.append(spyrrow.Item(pid, ring, len(owners), angles))
    if not items or slack < -1e-8:
        raise ValueError("Marker has no items or a piece exceeds W")
    sep = min(0.003, slack / 4) if slack > 0.004 else None
    return spyrrow.StripPackingInstance("bolt26", float(data["W"]), items), records, sep, slack


def _instance(data, ratio, mode, seed=0, split_id=0):
    kits = _groups(data, ratio, mode, seed, split_id)
    return _instance_from_kits(data, kits, mode)


def _export(solution, records, mode):
    owners_used = defaultdict(int)
    xmin = ymin = float("inf")
    placements = []
    for placed in solution.placed_items:
        angle = abs(remainder(placed.rotation, 360.))
        if placed.reflected or not isfinite(angle):
            raise ValueError("Reflection or invalid angle")
        if angle < 0.001:
            factor = 1
        elif mode == "free" and abs(angle - 180.) < 0.001:
            factor = -1
        else:
            raise ValueError("Disallowed turn")
        size, piece_id, owners, points = records[placed.id]
        sid = owners[owners_used[placed.id]]
        owners_used[placed.id] += 1
        x, y = placed.translation
        vertices = [[x + factor * u, y + factor * v] for u, v in points]
        xmin = min(xmin, min(a for a, b in vertices))
        ymin = min(ymin, min(b for a, b in vertices))
        placements.append(dict(set_id=sid, size=size, piece_id=piece_id, vertices=vertices))
    for p in placements:
        for point in p["vertices"]:
            point[0] = round(point[0] - xmin, 9)
            point[1] = round(point[1] - ymin, 9)
    return placements


class BoltEngine:
    """Stateful Multi-Island ILS & Warm-Chain packing engine for one order."""

    def __init__(self, data, mode):
        self.data = data
        self.mode = mode
        self.checker = MarkerChecker(data)
        self.workers = max(1, min(os.cpu_count() or 1, int(os.getenv("BOLT_THREADS", "4"))))
        # elites[(ratio, mode, split_key)] -> up to 2 best
        # (length, spyrrow_solution, records, instance, sep) tuples.
        self.elites = {}
        self.visits = defaultdict(int)
        self.best_split = {}
        self.tried_splits = defaultdict(set)
        self._instances = {}
        self._unique_splits_cache = {}
        self._split_kits_cache = {}
        self._lock = threading.Lock()

    def _get_unique_splits(self, ratio):
        if self.mode != "set":
            return [0]
        cached = self._unique_splits_cache.get(ratio)
        if cached is not None:
            return cached
        if orient_search is not None:
            try:
                kits_list = orient_search.smart_bundle_splits(self.data, ratio, max_splits=6)
                if kits_list:
                    ids = list(range(len(kits_list)))
                    self._split_kits_cache[ratio] = kits_list
                    self._unique_splits_cache[ratio] = ids
                    return ids
            except Exception as exc:
                log.debug("smart_bundle_splits fallback for %s: %s", ratio, exc)
        seen, unique = set(), []
        for sp in range(4):
            sig = _split_signature(_groups(self.data, ratio, self.mode, 0, sp))
            if sig not in seen:
                seen.add(sig)
                unique.append(sp)
        self._unique_splits_cache[ratio] = unique
        return unique

    def _get_instance(self, ratio, split_key):
        key = (ratio, self.mode, split_key)
        with self._lock:
            cached = self._instances.get(key)
            kits_list = self._split_kits_cache.get(ratio)
        if cached is not None:
            return cached
        if self.mode == "set" and kits_list is not None and 0 <= split_key < len(kits_list):
            inst, records, sep, slack = _instance_from_kits(self.data, kits_list[split_key], self.mode)
        else:
            inst, records, sep, slack = _instance(self.data, ratio, self.mode, 0, split_key)
        simpl = 1e-4 if slack > 0.05 else None
        cached = (inst, records, sep, simpl)
        with self._lock:
            self._instances[key] = cached
        return cached

    def _store_elite(self, key, entry):
        length = entry[0]
        pool = self.elites.get(key, [])
        # Keep top-2 distinct solutions so Island 1 can basin-hop from elite #2.
        merged = sorted(pool + [entry], key=lambda e: e[0])
        kept = [merged[0]]
        for cand in merged[1:]:
            if len(kept) >= 2:
                break
            if abs(cand[0] - kept[0][0]) > 1e-4 or cand[1] is not kept[0][1]:
                kept.append(cand)
        self.elites[key] = kept

    def _make_config(self, budget, workers, sep, simpl, seed, kind):
        base = dict(
            num_workers=workers,
            min_items_separation=sep,
            early_termination=False,
            poly_simpl_tolerance=simpl,
            seed=seed,
        )
        if kind == "cold" or budget < 3:
            return spyrrow.StripPackingConfig(**base, total_computation_time=max(1, budget))
        if kind == "squeeze":
            explore = min(budget - 2, max(1, round(0.15 * budget)))
            return spyrrow.StripPackingConfig(
                **base,
                total_computation_time=None,
                exploration_time=explore,
                compression_time=max(2, budget - explore),
                compression_failure_decay_ratio=0.90,
            )
        # kind == "shake" (warm basin-hopping) or "mid_shake"
        if kind == "shake":
            frac = 0.48 if self.mode == "fixed" else 0.42
            decay = 0.78 if self.mode == "fixed" else 0.80
        else:
            frac = 0.30
            decay = 0.84
        explore = min(budget - 2, max(1 if budget == 3 else 2, round(frac * budget)))
        return spyrrow.StripPackingConfig(
            **base,
            total_computation_time=None,
            exploration_time=explore,
            compression_time=max(2, budget - explore),
            compression_failure_decay_ratio=decay,
        )

    def _run_island(self, inst, sep, simpl, budget, workers, seed, kind, init_sol):
        t0 = time.monotonic()
        cfg = self._make_config(budget, workers, sep, simpl, seed, kind)
        try:
            return inst.solve(cfg, initial_solution=init_sol)
        except (ValueError, RuntimeError, OverflowError) as exc:
            log.debug("island %s failed (seed=%s): %s", kind, seed, exc)
            rem = max(1, int(round(budget - (time.monotonic() - t0))))
            if init_sol is not None:
                # Graceful fallback to a clean cold solve on this island.
                try:
                    cold = self._make_config(rem, workers, sep, simpl, seed + 17, "cold")
                    return inst.solve(cold)
                except (ValueError, RuntimeError, OverflowError) as exc2:
                    log.debug("island cold fallback failed: %s", exc2)
            if simpl is not None:
                try:
                    exact = self._make_config(rem, workers, sep, None, seed + 31, "cold")
                    return inst.solve(exact)
                except (ValueError, RuntimeError, OverflowError):
                    pass
            return None

    def _plan_islands(self, ratio, budget, seed, visit, n_islands):
        """Return list of (split_key, kind, init_sol, island_seed) jobs."""
        jobs = []
        if self.mode == "set":
            unique_splits = self._get_unique_splits(ratio)
            unseen = [sp for sp in unique_splits if sp not in self.tried_splits[ratio]]
            if unseen and (visit == 1 or ratio not in self.best_split):
                # Visit 1: race top-ranked smart splits (0 vs 1, e.g., Area-Balanced
                # Antiparallel vs Per-Size Balanced DP).
                for k in range(n_islands):
                    iseed = (seed + 7919 * k) & 0xffffffff
                    if k < len(unseen):
                        sp = unseen[k]
                        self.tried_splits[ratio].add(sp)
                        jobs.append((sp, "cold", None, iseed))
                    else:
                        sp = unique_splits[k % len(unique_splits)]
                        jobs.append((sp, "cold", None, iseed))
                return jobs
            if unseen and visit == 2 and n_islands >= 2 and ratio in self.best_split:
                # Visit 2: Island 0 warm-squeezes Visit 1's winning split while
                # Island 1 probes the next distinct geometric split (e.g., Exact
                # 2-Way Area Partition or Height-Complementary).
                win = self.best_split[ratio]
                pool = self.elites.get((ratio, self.mode, win), [])
                init = pool[0][1] if pool else None
                jobs.append((win, "squeeze" if init else "cold", init, seed))
                for k in range(1, n_islands):
                    iseed = (seed + 7919 * k) & 0xffffffff
                    if k - 1 < len(unseen):
                        sp = unseen[k - 1]
                        self.tried_splits[ratio].add(sp)
                        jobs.append((sp, "cold", None, iseed))
                    else:
                        jobs.append((win, "shake" if init else "cold", pool[-1][1] if pool else None, iseed))
                return jobs
            split_key = self.best_split.get(ratio, unique_splits[0])
        else:
            split_key = 0

        key = (ratio, self.mode, split_key)
        pool = self.elites.get(key, [])
        if not pool:
            for k in range(n_islands):
                jobs.append((split_key, "cold", None, (seed + 7919 * k) & 0xffffffff))
            return jobs

        # Visit >= 2: Basin-Hopping / ILS Warm-Chain from stored elites.
        # Island 0: Warm Deep Squeeze from best elite.
        jobs.append((split_key, "squeeze", pool[0][1], seed))
        if n_islands >= 2:
            iseed1 = (seed + 7919) & 0xffffffff
            if visit % 4 == 0:
                jobs.append((split_key, "cold", None, iseed1))
            else:
                # Basin-Hopping Shake + Squeeze from 2nd elite (if distinct) or best.
                jobs.append((split_key, "shake", pool[-1][1], iseed1))
        if n_islands >= 3:
            jobs.append((split_key, "cold", None, (seed + 7919 * 2) & 0xffffffff))
        if n_islands >= 4:
            jobs.append((split_key, "mid_shake", pool[0][1], (seed + 7919 * 3) & 0xffffffff))
        return jobs

    def pack_smart(self, ratio, seconds, seed, workers=None):
        """Run multi-island warm-chain ILS for ratio; return best validated layout or None."""
        budget = int(seconds)
        if budget < 1:
            return None
        ratio = tuple(ratio)
        seed = int(seed) & 0xffffffff
        eff_workers = self.workers if workers is None else max(1, min(self.workers, int(workers)))

        if eff_workers >= 4 and budget >= 4:
            n_islands = 2 if eff_workers <= 4 else min(4, eff_workers // 2)
        elif eff_workers >= 2 and budget >= 6:
            n_islands = 2
        else:
            n_islands = 1
        island_workers = max(1, eff_workers // n_islands)

        with self._lock:
            visit = self.visits[ratio] + 1
            self.visits[ratio] = visit
            jobs = self._plan_islands(ratio, budget, seed, visit, n_islands)

        prepared = []
        for split_key, kind, init_sol, iseed in jobs:
            try:
                inst, records, sep, simpl = self._get_instance(ratio, split_key)
            except (ValueError, RuntimeError, OverflowError) as exc:
                log.debug("bolt instance unavailable for %s (split=%s): %s", ratio, split_key, exc)
                continue
            prepared.append((split_key, kind, init_sol, iseed, inst, records, sep, simpl))
        if not prepared:
            return None

        if len(prepared) == 1:
            sp, kind, init_sol, iseed, inst, records, sep, simpl = prepared[0]
            raw_results = [
                (sp, inst, records, sep,
                 self._run_island(inst, sep, simpl, budget, island_workers, iseed, kind, init_sol))
            ]
        else:
            with ThreadPoolExecutor(max_workers=len(prepared)) as ex:
                futs = [
                    (sp, inst, records, sep,
                     ex.submit(self._run_island, inst, sep, simpl, budget, island_workers,
                               iseed, kind, init_sol))
                    for sp, kind, init_sol, iseed, inst, records, sep, simpl in prepared
                ]
                raw_results = [(sp, inst, records, sep, f.result()) for sp, inst, records, sep, f in futs]

        best_pts, best_len = None, float("inf")
        validated = []
        for sp, inst, records, sep, sol in raw_results:
            if sol is None:
                continue
            try:
                pts = _export(sol, records, self.mode)
                length = self.checker.validate_marker(pts, ratio, self.mode)
            except (ValueError, RuntimeError, OverflowError) as exc:
                log.debug("bolt export/validate rejected for %s (split=%s): %s", ratio, sp, exc)
                continue
            validated.append((sp, inst, records, sep, sol, pts, length))

        with self._lock:
            prev_best_len = float("inf")
            if self.mode == "set" and ratio in self.best_split:
                prev_pool = self.elites.get((ratio, self.mode, self.best_split[ratio]), [])
                if prev_pool:
                    prev_best_len = prev_pool[0][0]
            for sp, inst, records, sep, sol, pts, length in validated:
                key = (ratio, self.mode, sp)
                self._store_elite(key, (length, sol, records, inst, sep))
                if self.mode == "set" and length < prev_best_len:
                    prev_best_len = length
                    self.best_split[ratio] = sp
                if length < best_len:
                    best_len, best_pts = length, pts

        return best_pts

    pack = pack_smart


def pack(data, ratio, mode, seconds, seed):
    """Return one validated mixed marker or None. Time is a soft budget."""
    return BoltEngine(data, mode).pack_smart(ratio, seconds, seed)
