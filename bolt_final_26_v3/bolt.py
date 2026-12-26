"""Mixed-size Multi-Island ILS & Warm-Chain packing engine over spyrrow 0.10.0.

Maintains a persistent top-2 elite archive per (ratio, mode, split_key) so
repeat visits warm-continue directly from prior spyrrow StripPackingSolutions
instead of restarting from scratch, while running parallel multi-island races
(GIL-free Rust threads) with dual speed/precision profiles and antiparallel
set-seeded hybrid islands in free mode.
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

# Mode-aware dual-profile spyrrow configs (no deprecated quadtree_depth).
# Within each (mode, is_set_seed) family, 'fast' and 'precise' share the exact
# same poly_simpl_tolerance so warm-chaining between profiles is 100% feasible
# without polygon-inflation collision rejections:
#   - free (angles=[0,180]): 1e-3 with 25/12 (fast explore/shake) & 36/18 (deep squeeze)
#   - set / set_seed (angles=[0]): 1e-3 with 36/18 (fast shake) & 50/25 (precise cold/squeeze)
#   - fixed (angles=[0], all same way): 1e-4 preserves concave pockets with 36/18 & 50/25
_PROFILE_TABLE = {
    "free": {
        "precise": dict(poly_simpl_tolerance=1e-3, n_container_samples=36, n_focussed_samples=18),
        "fast": dict(poly_simpl_tolerance=1e-3, n_container_samples=25, n_focussed_samples=12),
    },
    "set": {
        "precise": dict(poly_simpl_tolerance=1e-3, n_container_samples=50, n_focussed_samples=25),
        "fast": dict(poly_simpl_tolerance=1e-3, n_container_samples=36, n_focussed_samples=18),
    },
    "fixed": {
        "precise": dict(poly_simpl_tolerance=1e-4, n_container_samples=50, n_focussed_samples=25),
        "fast": dict(poly_simpl_tolerance=1e-4, n_container_samples=36, n_focussed_samples=18),
    },
}


def _is_set_seed(split_key):
    return isinstance(split_key, tuple) and len(split_key) == 2 and split_key[0] == "set_seed"


def _profile_spec(eff_mode, profile_name):
    return _PROFILE_TABLE.get(eff_mode, _PROFILE_TABLE["free"])[profile_name]


def _profile_simpl(eff_mode, profile_name, slack, init_simpl=None, has_init=False):
    """Select a safe poly_simpl_tolerance respecting strip slack and warm-start feasibility."""
    target = _profile_spec(eff_mode, profile_name)["poly_simpl_tolerance"]
    if slack <= 0.05:
        target = None
    elif slack <= 2.0 and target is not None:
        target = min(target, 1e-4)
    if has_init:
        if init_simpl is None or target is None:
            return None
        return min(target, init_simpl)
    return target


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
    # Use exact polygon separation by default; pack_smart falls back to 0.002
    # automatically if MarkerChecker ever rejects a numerical touch.
    sep = None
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
        # Precompute garment geometry profile (max piece height/W and area/bbox fill)
        # for concavity-aware sampling and two-stage exact-polygon micro-compression.
        W = max(1.0, float(data["W"]))
        tot_a = 0.0
        tot_b = 0.0
        max_h = 0.0
        for p in data["pieces"]:
            qty = int(p["quantity"]) * int(data["order"].get(p["size"], 0))
            if qty <= 0:
                continue
            pts = p["vertices"]
            xs = [u for u, _ in pts]
            ys = [v for _, v in pts]
            dx = max(xs) - min(xs)
            dy = max(ys) - min(ys)
            a = _poly_area(pts)
            tot_a += a * qty
            tot_b += max(1e-9, dx * dy) * qty
            if dy > max_h:
                max_h = dy
        self.max_h_over_w = max_h / W
        self.area_over_bbox = tot_a / max(1e-9, tot_b)
        self.high_concavity = (self.area_over_bbox < 0.72) or (self.max_h_over_w >= 0.70)
        # elites[(ratio, mode, split_key)] -> up to 2 best
        # (length, spyrrow_solution, records, instance, sep, sol_simpl) tuples.
        self.elites = {}
        self.visits = defaultdict(int)
        self.best_split = {}
        self.tried_splits = defaultdict(set)
        self._instances = {}
        self._unique_splits_cache = {}
        self._split_kits_cache = {}
        self._set_seed_kits_cache = {}
        self._sep_override = {}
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

    def _get_set_seed_kits(self, ratio):
        """Return up to 3 distinct antiparallel bundle-split kit dicts for free-mode seeding."""
        if self.mode != "free" or sum(ratio) < 2:
            return []
        cached = self._set_seed_kits_cache.get(ratio)
        if cached is not None:
            return cached
        kits_list = []
        if orient_search is not None:
            try:
                raw_list = orient_search.smart_bundle_splits(self.data, ratio, max_splits=5)
                # Keep genuinely antiparallel splits (both 0 and 180 deg kits present).
                kits_list = [k for k in raw_list if any(sign == -1 for (_s, sign) in k)][:3]
            except Exception as exc:
                log.debug("set_seed smart_bundle_splits fallback for %s: %s", ratio, exc)
        if not kits_list:
            seen = set()
            for sp in range(3):
                k = _groups(self.data, ratio, "set", 0, sp)
                if not any(sign == -1 for (_s, sign) in k):
                    continue
                sig = _split_signature(k)
                if sig not in seen:
                    seen.add(sig)
                    kits_list.append(k)
        self._set_seed_kits_cache[ratio] = kits_list
        return kits_list

    def _get_instance(self, ratio, split_key):
        key = (ratio, self.mode, split_key)
        with self._lock:
            cached = self._instances.get(key)
            sep_override = self._sep_override.get(key)
            kits_list = self._split_kits_cache.get(ratio)
            ss_kits = self._set_seed_kits_cache.get(ratio)
        if cached is not None:
            inst, records, base_sep, slack = cached
            return inst, records, (sep_override if sep_override is not None else base_sep), slack
        if _is_set_seed(split_key):
            if ss_kits is None:
                with self._lock:
                    ss_kits = self._get_set_seed_kits(ratio)
            sp_idx = split_key[1]
            if not (0 <= sp_idx < len(ss_kits)):
                raise ValueError(f"Unknown set_seed split {split_key!r} for {ratio}")
            inst, records, sep, slack = _instance_from_kits(self.data, ss_kits[sp_idx], "set")
        elif self.mode == "set" and kits_list is not None and 0 <= split_key < len(kits_list):
            inst, records, sep, slack = _instance_from_kits(self.data, kits_list[split_key], self.mode)
        else:
            inst, records, sep, slack = _instance(self.data, ratio, self.mode, 0, split_key)
        cached = (inst, records, sep, slack)
        with self._lock:
            self._instances[key] = cached
            sep_override = self._sep_override.get(key)
        return inst, records, (sep_override if sep_override is not None else sep), slack

    def _store_elite(self, key, entry):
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

    def _best_free_families(self, ratio, ss_count):
        """Return (free_best, ss_best) where each is (split_key, elite_entry) or None."""
        free_pool = self.elites.get((ratio, "free", 0), [])
        free_best = (0, free_pool[0]) if free_pool else None
        ss_best = None
        for idx in range(ss_count):
            sp = ("set_seed", idx)
            pool = self.elites.get((ratio, "free", sp), [])
            if pool and (ss_best is None or pool[0][0] < ss_best[1][0]):
                ss_best = (sp, pool[0])
        return free_best, ss_best

    def _make_config(self, budget, workers, sep, simpl, eff_mode, profile, seed, kind, ncc=None):
        prof = _profile_spec(eff_mode, profile)
        n_cont = prof["n_container_samples"]
        n_foc = prof["n_focussed_samples"]
        # Budget-adaptive sample resolution: on >=10s precise windows (tournament
        # seeds & ultra_squeeze), full 50/25 gives optimal GLS speed/accuracy.
        if eff_mode == "free":
            if (profile == "precise" or kind == "ultra_squeeze") and budget >= 10:
                n_cont, n_foc = 50, 25
            elif budget >= 15:
                n_cont, n_foc = 40, 20
        elif eff_mode == "fixed" and self.high_concavity and budget >= 12 and (
            profile == "precise" or kind in ("ultra_squeeze", "exact_polish")
        ):
            # Experiment-proven (+1.96 pp on V3207-BLUE): fixed mode has 1 angle (2x faster),
            # so dense 64/32 sampling finds tighter vertical stacks on tall/concave garments.
            n_cont, n_foc = 64, 32
        base = dict(
            num_workers=workers,
            min_items_separation=sep,
            early_termination=False,
            poly_simpl_tolerance=simpl,
            narrow_concavity_cutoff=ncc,
            n_container_samples=n_cont,
            n_focussed_samples=n_foc,
            seed=seed,
        )
        if kind == "cold" or budget < 3:
            return spyrrow.StripPackingConfig(**base, total_computation_time=max(1, budget))
        if kind == "exact_polish":
            explore = min(budget - 4, max(2, round(0.15 * budget)))
            return spyrrow.StripPackingConfig(
                **base,
                total_computation_time=None,
                exploration_time=explore,
                compression_time=max(4, budget - explore),
                compression_failure_decay_ratio=0.93,
            )
        if kind == "ultra_squeeze":
            ex_frac = 0.28 if eff_mode == "fixed" else 0.20
            explore = min(budget - 4, max(2, round(ex_frac * budget)))
            return spyrrow.StripPackingConfig(
                **base,
                total_computation_time=None,
                exploration_time=explore,
                compression_time=max(4, budget - explore),
                compression_failure_decay_ratio=0.92,
            )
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
            frac = 0.48 if eff_mode == "fixed" else 0.42
            decay = 0.78 if eff_mode == "fixed" else 0.80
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

    def _run_island(self, inst, sep, slack, eff_mode, profile, budget, workers, seed, kind, init_sol, init_simpl):
        t0 = time.monotonic()
        has_init = init_sol is not None
        simpl = _profile_simpl(eff_mode, profile, slack, init_simpl=init_simpl, has_init=has_init)
        # Use sparrow CLI's conservative narrow_concavity_cutoff=(0.01,0.01) on cold free/set
        # runs (>=6s) to speed up collision detection without losing usable pockets.
        use_ncc = (0.01, 0.01) if (
            not has_init and eff_mode in ("free", "set") and slack > 2.0 and budget >= 6
        ) else None

        # Two-Stage Exact-Polygon Micro-Compression on long ultra_squeeze (>=40s):
        # Stage 1 (~78%) compresses at current tolerance; Stage 2 (~22%, >=10s)
        # warm-starts with strictly tighter polygon contours (1e-3 -> 1e-4 for free/set,
        # 1e-4 -> None for fixed) to unlock curved armhole/crotch slack!
        if kind == "ultra_squeeze" and budget >= 40 and slack > 0.05:
            b1 = max(28, int(round(budget * (0.82 if eff_mode == "fixed" else 0.78))))
            stage2_simpl = None if (simpl is None or simpl <= 1e-4) else 1e-4
            cfg1 = self._make_config(b1, workers, sep, simpl, eff_mode, profile, seed, "ultra_squeeze", ncc=None)
            sol1 = None
            used1 = simpl
            try:
                sol1 = inst.solve(cfg1, initial_solution=init_sol)
            except (ValueError, RuntimeError, OverflowError) as exc:
                log.debug("ultra_squeeze stage1 failed (seed=%s, simpl=%s): %s", seed, simpl, exc)
                if has_init and simpl != init_simpl:
                    try:
                        rem1 = max(4, int(round(b1 - (time.monotonic() - t0))))
                        cfg1b = self._make_config(rem1, workers, sep, init_simpl, eff_mode, profile, seed + 11, "ultra_squeeze", ncc=None)
                        sol1 = inst.solve(cfg1b, initial_solution=init_sol)
                        used1 = init_simpl
                    except (ValueError, RuntimeError, OverflowError):
                        sol1 = None
            seed_sol = sol1 if sol1 is not None else init_sol
            seed_simpl = used1 if sol1 is not None else init_simpl
            rem2 = int(round(budget - (time.monotonic() - t0)))
            if seed_sol is not None and rem2 >= 8:
                try:
                    cfg2 = self._make_config(
                        rem2, workers, sep, stage2_simpl, eff_mode, "precise",
                        (seed + 104729) & 0xffffffff, "exact_polish", ncc=None,
                    )
                    sol2 = inst.solve(cfg2, initial_solution=seed_sol)
                    if sol2 is not None:
                        if sol1 is None or sol2.width <= sol1.width + 1e-6:
                            return sol2, stage2_simpl
                except (ValueError, RuntimeError, OverflowError) as exc2:
                    log.debug("ultra_squeeze stage2 exact_polish skipped: %s", exc2)
            if sol1 is not None:
                return sol1, used1
            rem_fb = max(2, int(round(budget - (time.monotonic() - t0))))
            try:
                cold = self._make_config(rem_fb, workers, sep, simpl, eff_mode, profile, seed + 17, "cold", ncc=None)
                return inst.solve(cold), simpl
            except (ValueError, RuntimeError, OverflowError):
                return None, None

        cfg = self._make_config(budget, workers, sep, simpl, eff_mode, profile, seed, kind, ncc=use_ncc)
        try:
            return inst.solve(cfg, initial_solution=init_sol), simpl
        except (ValueError, RuntimeError, OverflowError) as exc:
            log.debug("island %s/%s failed (seed=%s, simpl=%s): %s", kind, profile, seed, simpl, exc)
            rem = max(1, int(round(budget - (time.monotonic() - t0))))
            if has_init and simpl != init_simpl:
                # Retry warm-start with the exact simplification tolerance of init_sol.
                try:
                    same_cfg = self._make_config(rem, workers, sep, init_simpl, eff_mode, profile, seed + 11, kind)
                    return inst.solve(same_cfg, initial_solution=init_sol), init_simpl
                except (ValueError, RuntimeError, OverflowError) as exc1:
                    log.debug("island warm retry (simpl=%s) failed: %s", init_simpl, exc1)
                    rem = max(1, int(round(budget - (time.monotonic() - t0))))
            if has_init:
                # Graceful fallback to a clean cold solve on this island.
                cold_simpl = _profile_simpl(eff_mode, profile, slack)
                try:
                    cold = self._make_config(rem, workers, sep, cold_simpl, eff_mode, profile, seed + 17, "cold")
                    return inst.solve(cold), cold_simpl
                except (ValueError, RuntimeError, OverflowError) as exc2:
                    log.debug("island cold fallback failed: %s", exc2)
                    rem = max(1, int(round(budget - (time.monotonic() - t0))))
            if simpl is not None:
                try:
                    exact = self._make_config(rem, workers, sep, None, eff_mode, profile, seed + 31, "cold")
                    return inst.solve(exact), None
                except (ValueError, RuntimeError, OverflowError):
                    pass
            return None, None

    def _plan_islands(self, ratio, budget, seed, visit, n_islands):
        """Return list of (split_key, kind, profile, init_sol, init_simpl, init_sep, island_seed) jobs."""
        jobs = []

        def _warm_job(sp, kind, profile, entry, iseed):
            return (sp, kind, profile, entry[1], entry[5], entry[4], iseed)

        def _cold_job(sp, profile, iseed):
            return (sp, "cold", profile, None, None, None, iseed)

        if self.mode == "free":
            ss_kits = self._get_set_seed_kits(ratio)
            free_best, ss_best = self._best_free_families(ratio, len(ss_kits))
            if free_best is None and ss_best is None:
                # Visit 1 (cold): use precise (36/18) when running a single full-core
                # scout (>=6s) so Phase B cover selection is low-noise; otherwise pair
                # fast + precise across parallel islands.
                first_prof = "precise" if (n_islands == 1 and budget >= 6) else "fast"
                jobs.append(_cold_job(0, first_prof, seed))
                if n_islands >= 2:
                    jobs.append(_cold_job(0, "precise", (seed + 7919) & 0xffffffff))
                if n_islands >= 3:
                    iseed2 = (seed + 7919 * 2) & 0xffffffff
                    if ss_kits:
                        sp0 = ("set_seed", 0)
                        self.tried_splits[ratio].add(sp0)
                        jobs.append(_cold_job(sp0, "precise", iseed2))
                    else:
                        jobs.append(_cold_job(0, "fast", iseed2))
                if n_islands >= 4:
                    jobs.append(_cold_job(0, "fast", (seed + 7919 * 3) & 0xffffffff))
                return jobs

            if free_best is not None and (ss_best is None or free_best[1][0] <= ss_best[1][0]):
                overall_best, other_best = free_best, ss_best
            else:
                overall_best, other_best = ss_best, free_best

            # Visit 2: TRUE Multi-Seed Global Basin Hunt!
            # Visit 1 was typically a short 8s Phase B scout. Running TWO fresh
            # full-length 80/20 cold seeds (50/25 + 40/20) on Visit 2 prevents
            # ultra_squeeze from ever locking onto an unlucky 8s local minimum
            # (fixes -1.2 to -4.1 pp variance spikes on 228, V3207-BLUE, 54304).
            if visit == 2 and n_islands >= 2 and budget >= 12:
                jobs.append(_cold_job(0, "precise", seed))
                jobs.append(_cold_job(0, "fast", (seed + 7919) & 0xffffffff))
                if n_islands >= 3:
                    jobs.append(_warm_job(overall_best[0], "squeeze", "precise", overall_best[1],
                                          (seed + 7919 * 2) & 0xffffffff))
                if n_islands >= 4 and ss_kits:
                    sp0 = ("set_seed", 0)
                    self.tried_splits[ratio].add(sp0)
                    jobs.append(_cold_job(sp0, "precise", (seed + 7919 * 3) & 0xffffffff))
                return jobs

            # Island 0: ALWAYS Warm Deep Squeeze (precise) from the overall best elite.
            jobs.append(_warm_job(overall_best[0], "squeeze", "precise", overall_best[1], seed))

            win_pool = self.elites.get((ratio, "free", overall_best[0]), [])
            win_second = win_pool[-1] if win_pool else overall_best[1]

            if n_islands >= 2:
                iseed1 = (seed + 7919) & 0xffffffff
                sp0 = ("set_seed", 0)
                if visit <= 3 and ss_kits and sp0 not in self.tried_splits[ratio]:
                    # Visit 3 (or Visit 2 on short runs): probe antiparallel set_seed[0].
                    self.tried_splits[ratio].add(sp0)
                    jobs.append(_cold_job(sp0, "precise", iseed1))
                elif visit % 6 == 0:
                    jobs.append(_cold_job(0, "precise", iseed1))
                elif other_best is not None and (
                    _is_set_seed(overall_best[0])
                    or other_best[1][0] <= 1.008 * overall_best[1][0]
                ):
                    # Co-evolve the other family whenever set_seed leads or trails within 0.8%.
                    jobs.append(_warm_job(other_best[0], "shake", "fast", other_best[1], iseed1))
                elif _is_set_seed(overall_best[0]):
                    jobs.append(_cold_job(0, "fast", iseed1))
                else:
                    jobs.append(_warm_job(overall_best[0], "shake", "fast", win_second, iseed1))

            if n_islands >= 3:
                iseed2 = (seed + 7919 * 2) & 0xffffffff
                unseen_ss = [
                    ("set_seed", idx) for idx in range(len(ss_kits))
                    if ("set_seed", idx) not in self.tried_splits[ratio]
                ]
                if unseen_ss:
                    sp_new = unseen_ss[0]
                    self.tried_splits[ratio].add(sp_new)
                    jobs.append(_cold_job(sp_new, "precise", iseed2))
                else:
                    jobs.append(_cold_job(0, "fast", iseed2))
            if n_islands >= 4:
                iseed3 = (seed + 7919 * 3) & 0xffffffff
                jobs.append(_warm_job(overall_best[0], "mid_shake", "fast", win_second, iseed3))
            return jobs

        if self.mode == "set":
            unique_splits = self._get_unique_splits(ratio)
            unseen = [sp for sp in unique_splits if sp not in self.tried_splits[ratio]]
            if unseen and (visit == 1 or ratio not in self.best_split):
                # Visit 1: race top-ranked smart splits using set 'precise' (50/25).
                for k in range(n_islands):
                    iseed = (seed + 7919 * k) & 0xffffffff
                    if k < len(unseen):
                        sp = unseen[k]
                        self.tried_splits[ratio].add(sp)
                        jobs.append(_cold_job(sp, "precise", iseed))
                    else:
                        sp = unique_splits[k % len(unique_splits)]
                        prof = "fast" if (k % 2 == 1) else "precise"
                        jobs.append(_cold_job(sp, prof, iseed))
                return jobs
            if unseen and visit == 2 and n_islands >= 2 and ratio in self.best_split:
                # Visit 2: Island 0 warm-squeezes (precise) Visit 1's winning split while
                # Island 1 probes the next distinct geometric split (precise).
                win = self.best_split[ratio]
                pool = self.elites.get((ratio, self.mode, win), [])
                if pool:
                    jobs.append(_warm_job(win, "squeeze", "precise", pool[0], seed))
                else:
                    jobs.append(_cold_job(win, "precise", seed))
                for k in range(1, n_islands):
                    iseed = (seed + 7919 * k) & 0xffffffff
                    if k - 1 < len(unseen):
                        sp = unseen[k - 1]
                        self.tried_splits[ratio].add(sp)
                        jobs.append(_cold_job(sp, "precise", iseed))
                    elif pool:
                        jobs.append(_warm_job(win, "shake", "fast", pool[-1], iseed))
                    else:
                        jobs.append(_cold_job(win, "precise", iseed))
                return jobs
            split_key = self.best_split.get(ratio, unique_splits[0])
        else:
            split_key = 0

        key = (ratio, self.mode, split_key)
        pool = self.elites.get(key, [])
        if not pool:
            # Cold visit (fixed, single-kit free, or fallback): pair precise + fast profiles.
            for k in range(n_islands):
                prof = "precise" if (k % 2 == 0) else "fast"
                jobs.append(_cold_job(split_key, prof, (seed + 7919 * k) & 0xffffffff))
            return jobs

        # Visit >= 2: Basin-Hopping / ILS Warm-Chain from stored elites.
        # Island 0: Warm Deep Squeeze (precise) from best elite.
        jobs.append(_warm_job(split_key, "squeeze", "precise", pool[0], seed))
        if n_islands >= 2:
            iseed1 = (seed + 7919) & 0xffffffff
            if visit % 4 == 0:
                jobs.append(_cold_job(split_key, "fast", iseed1))
            else:
                # Basin-Hopping Shake (fast) from 2nd elite (if distinct) or best.
                jobs.append(_warm_job(split_key, "shake", "fast", pool[-1], iseed1))
        if n_islands >= 3:
            jobs.append(_cold_job(split_key, "fast", (seed + 7919 * 2) & 0xffffffff))
        if n_islands >= 4:
            jobs.append(_warm_job(split_key, "mid_shake", "fast", pool[0], (seed + 7919 * 3) & 0xffffffff))
        return jobs

    def pack_smart(self, ratio, seconds, seed, workers=None):
        """Run multi-island warm-chain ILS for ratio; return best validated layout or None."""
        budget = int(seconds)
        if budget < 1:
            return None
        ratio = tuple(ratio)
        seed = int(seed) & 0xffffffff
        eff_workers = self.workers if workers is None else max(1, min(self.workers, int(workers)))

        with self._lock:
            visit = self.visits[ratio] + 1
            self.visits[ratio] = visit

        # On <= 4 CPU cores (standard 4-vCPU runners), running 1x4 full-core spyrrow
        # avoids L2/L3 cache thrashing between competing Rust instances and yields
        # higher throughput per seed; multi-island 2x2 is only used when >= 8 cores
        # or on short non-tournament visits without an elite.
        has_elite = False
        with self._lock:
            if self.mode == "free":
                fb, sb = self._best_free_families(ratio, len(self._get_set_seed_kits(ratio)))
                has_elite = (fb is not None or sb is not None)
            else:
                sp_best = self.best_split.get(ratio, 0) if self.mode == "set" else 0
                has_elite = bool(self.elites.get((ratio, self.mode, sp_best)))

        if eff_workers <= 4:
            n_islands = 1
        elif has_elite and budget >= 18:
            n_islands = 1
        elif eff_workers >= 8 and budget >= 6:
            n_islands = min(4, eff_workers // 4)
        else:
            n_islands = 1
        island_workers = max(1, eff_workers // n_islands)

        with self._lock:
            jobs = self._plan_islands(ratio, budget, seed, visit, n_islands)
            if has_elite and len(jobs) == 1 and jobs[0][1] == "squeeze" and budget >= 15:
                j0 = jobs[0]
                jobs = [(j0[0], "ultra_squeeze", "precise", j0[3], j0[4], j0[5], j0[6])]

        prepared = []
        for split_key, kind, profile, init_sol, init_simpl, init_sep, iseed in jobs:
            try:
                inst, records, sep, slack = self._get_instance(ratio, split_key)
            except (ValueError, RuntimeError, OverflowError) as exc:
                log.debug("bolt instance unavailable for %s (split=%s): %s", ratio, split_key, exc)
                continue
            eff_sep = init_sep if (init_sol is not None and init_sep is not None) else sep
            eff_mode = "set" if _is_set_seed(split_key) else self.mode
            prepared.append(
                (split_key, kind, eff_mode, profile, init_sol, init_simpl, iseed, inst, records, eff_sep, slack)
            )
        if not prepared:
            return None

        if len(prepared) == 1:
            sp, kind, eff_mode, profile, init_sol, init_simpl, iseed, inst, records, sep, slack = prepared[0]
            sol, used_simpl = self._run_island(
                inst, sep, slack, eff_mode, profile, budget, island_workers, iseed, kind, init_sol, init_simpl
            )
            raw_results = [(sp, eff_mode, inst, records, sep, slack, profile, iseed, sol, used_simpl)]
        else:
            with ThreadPoolExecutor(max_workers=len(prepared)) as ex:
                futs = [
                    (
                        sp, eff_mode, inst, records, sep, slack, profile, iseed,
                        ex.submit(
                            self._run_island, inst, sep, slack, eff_mode, profile, budget,
                            island_workers, iseed, kind, init_sol, init_simpl,
                        ),
                    )
                    for sp, kind, eff_mode, profile, init_sol, init_simpl, iseed, inst, records, sep, slack in prepared
                ]
                raw_results = [
                    (sp, eff_mode, inst, records, sep, slack, profile, iseed, *f.result())
                    for sp, eff_mode, inst, records, sep, slack, profile, iseed, f in futs
                ]

        best_pts, best_len = None, float("inf")
        validated = []
        rejected_zero_sep = []
        for sp, eff_mode, inst, records, sep, slack, profile, iseed, sol, used_simpl in raw_results:
            if sol is None:
                continue
            try:
                pts = _export(sol, records, eff_mode)
                length = self.checker.validate_marker(pts, ratio, self.mode)
            except (ValueError, RuntimeError, OverflowError) as exc:
                log.debug("bolt export/validate rejected for %s (split=%s, sep=%s): %s", ratio, sp, sep, exc)
                if sep is None:
                    rejected_zero_sep.append((sp, eff_mode, inst, records, slack, iseed))
                continue
            validated.append((sp, inst, records, sep, used_simpl, sol, pts, length))

        # Safe fallback: if sep=None ever triggers a numerical-touch rejection on all
        # islands, automatically retry once with sep=0.002 and record the override.
        if not validated and rejected_zero_sep:
            sp, eff_mode, inst, records, slack, iseed = rejected_zero_sep[0]
            fb_sep = min(0.002, slack / 4.0) if slack > 0.004 else None
            if fb_sep is not None:
                with self._lock:
                    self._sep_override[(ratio, self.mode, sp)] = fb_sep
                fb_budget = max(2, min(budget, 5))
                sol, used_simpl = self._run_island(
                    inst, fb_sep, slack, eff_mode, "precise", fb_budget, eff_workers,
                    (iseed + 9973) & 0xffffffff, "cold", None, None,
                )
                if sol is not None:
                    try:
                        pts = _export(sol, records, eff_mode)
                        length = self.checker.validate_marker(pts, ratio, self.mode)
                        validated.append((sp, inst, records, fb_sep, used_simpl, sol, pts, length))
                    except (ValueError, RuntimeError, OverflowError) as exc:
                        log.debug("bolt sep=0.002 fallback rejected for %s (split=%s): %s", ratio, sp, exc)

        with self._lock:
            prev_best_len = float("inf")
            if self.mode in ("set", "free") and ratio in self.best_split:
                prev_pool = self.elites.get((ratio, self.mode, self.best_split[ratio]), [])
                if prev_pool:
                    prev_best_len = prev_pool[0][0]
            for sp, inst, records, sep, used_simpl, sol, pts, length in validated:
                key = (ratio, self.mode, sp)
                self._store_elite(key, (length, sol, records, inst, sep, used_simpl))
                if self.mode in ("set", "free") and length < prev_best_len:
                    prev_best_len = length
                    self.best_split[ratio] = sp
                if length < best_len:
                    best_len, best_pts = length, pts

        return best_pts

    def pack_tournament(self, ratio, total_seconds, seed, n_seeds=5):
        """Run n_seeds sequential full-core (1xW) independent cold seeds to find a
        top-20% global basin without L3 cache contention, storing the best elites
        for subsequent uninterrupted 1xW ultra_squeeze compression."""
        total_budget = int(total_seconds)
        if total_budget < 2:
            return None
        ratio = tuple(ratio)
        seed = int(seed) & 0xffffffff
        n_seeds = max(1, min(int(n_seeds), max(1, total_budget // 8)))
        per_seed = max(4, total_budget // n_seeds)
        eff_workers = self.workers

        # Build sequence of (split_key, profile, seed) full-core cold trials.
        trials = []
        if self.mode == "free":
            with self._lock:
                ss_kits = self._get_set_seed_kits(ratio)
            n_ss = 1 if (ss_kits and n_seeds >= 3) else 0
            n_free = n_seeds - n_ss
            for k in range(n_free):
                prof = "precise" if (per_seed >= 6 or k % 2 == 0) else "fast"
                trials.append((0, prof, (seed + 7919 * (k + 1)) & 0xffffffff))
            if n_ss:
                sp0 = ("set_seed", 0)
                with self._lock:
                    self.tried_splits[ratio].add(sp0)
                trials.append((sp0, "precise", (seed + 7919 * (n_free + 1)) & 0xffffffff))
        elif self.mode == "set":
            with self._lock:
                unique_splits = self._get_unique_splits(ratio)
            for k in range(n_seeds):
                sp = unique_splits[k % len(unique_splits)]
                with self._lock:
                    self.tried_splits[ratio].add(sp)
                trials.append((sp, "precise", (seed + 7919 * (k + 1)) & 0xffffffff))
        else:
            for k in range(n_seeds):
                trials.append((0, "precise", (seed + 7919 * (k + 1)) & 0xffffffff))

        best_pts, best_len = None, float("inf")
        t_start = time.monotonic()
        for idx, (sp, prof, iseed) in enumerate(trials):
            rem = int(round(total_budget - (time.monotonic() - t_start)))
            if rem < 2:
                break
            w = min(rem, per_seed if idx < len(trials) - 1 else rem)
            try:
                inst, records, sep, slack = self._get_instance(ratio, sp)
            except (ValueError, RuntimeError, OverflowError):
                continue
            eff_mode = "set" if _is_set_seed(sp) else self.mode
            sol, used_simpl = self._run_island(
                inst, sep, slack, eff_mode, prof, w, eff_workers, iseed, "cold", None, None
            )
            if sol is None:
                continue
            try:
                pts = _export(sol, records, eff_mode)
                length = self.checker.validate_marker(pts, ratio, self.mode)
            except (ValueError, RuntimeError, OverflowError):
                continue
            with self._lock:
                key = (ratio, self.mode, sp)
                self._store_elite(key, (length, sol, records, inst, sep, used_simpl))
                if self.mode in ("set", "free"):
                    prev_best = self.best_split.get(ratio)
                    prev_len = (
                        self.elites[(ratio, self.mode, prev_best)][0][0]
                        if (prev_best is not None and self.elites.get((ratio, self.mode, prev_best)))
                        else float("inf")
                    )
                    if length < prev_len:
                        self.best_split[ratio] = sp
                if length < best_len:
                    best_len, best_pts = length, pts

        with self._lock:
            self.visits[ratio] = max(self.visits[ratio] + len(trials), 3)
        return best_pts

    pack = pack_smart


def pack(data, ratio, mode, seconds, seed):
    """Return one validated mixed marker or None. Time is a soft budget."""
    return BoltEngine(data, mode).pack_smart(ratio, seconds, seed)
