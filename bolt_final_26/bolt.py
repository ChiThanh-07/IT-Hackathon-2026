"""Mixed-size adaptation of BOLT-Z Wallpaper v2.6, wp26_bs_direct.

Source: lenamkhanhh/ITHackPackingSolver @ 34acd8a2730e997bddfe6abd897f85a1b3e3c570
experiments/wallpaper_router/wallpaper_lib.py:direct_bs_solve
experiments/bolt_z300/tile_v2.py:build_tile_spyrrow, squeeze_placed_spyrrow

The Finals require a known ratio, variable strip length and no minimum kerf.
The full marker is built jointly, never multiplied by a preliminary area bound.
Stock spyrrow 0.10.0 accepts a previous solution directly. We use its native
compression settings instead of the upstream project's private Rust overrides.
"""
from __future__ import annotations

from collections import defaultdict
from math import isfinite, remainder
from numbers import Integral
import logging
import os
from random import Random
import time

import spyrrow

if __package__:
    from .check import MarkerChecker
else:
    from check import MarkerChecker

log = logging.getLogger(__name__)


def _groups(data, ratio, mode, seed):
    """Group identical copies by size and forced set direction.

    Set indices are shared across all pieces of a size, including quantity > 1.
    Using a pre-rotated polygon for a 180-degree set keeps the solver on its
    fixed-angle path, where a single mandatory nonzero angle can be ambiguous.
    """
    sizes = tuple(s for s, n in data["order"].items() if n > 0)
    if (len(sizes) != len(ratio) or not all(isinstance(n, Integral) and n >= 0 for n in ratio)
            or not sum(ratio) or mode not in ("fixed", "set", "free")):
        raise ValueError("Invalid marker ratio or orientation mode")
    kits = defaultdict(list)
    # Alternate across size boundaries as well. Later seeds try alternative
    # orientations for sizes with odd kit counts and imbalanced distributions.
    rng = Random(seed)
    sid = 0
    for size, n in zip(sizes, ratio):
        first_flip = rng.getrandbits(1) if seed % 4 == 1 else 0
        for index in range(n):
            flipped = False
            if mode == "set":
                if seed % 4 == 0:
                    flipped = bool(sid % 2)
                elif seed % 4 in (1, 2):
                    flipped = bool((index + first_flip) % 2)
                else:
                    flipped = bool(rng.getrandbits(1))
            sid += 1
            kits[size, -1 if flipped else 1].append(sid)
    return kits


def _instance(data, ratio, mode, seed):
    kits = _groups(data, ratio, mode, seed)
    angles = [0., 180.] if mode == "free" else [0.]
    items, records = [], {}
    slack = float(data["W"])
    for p in data["pieces"]:
        size = p["size"]
        for sign in (1, -1):
            ids = kits.get((size, sign))
            if not ids:
                continue
            raw = [(sign*x, sign*y) for x, y in p["vertices"]]
            xmin, ymin = map(min, zip(*raw))
            coords = [(x - xmin, y - ymin) for x, y in raw]
            # Keep the input vertex list intact for export. Only remove
            # redundant consecutive duplicates in the engine's own contour.
            ring = [pt for j, pt in enumerate(coords) if not j or pt != coords[j-1]]
            if ring[-1] == ring[0]:
                ring.pop()
            slack = min(slack, float(data["W"]) - max(y for x, y in ring))
            pid = str(len(items))
            owners = [sid for sid in ids for _ in range(p["quantity"])]
            records[pid] = size, p["id"], owners, coords
            items.append(spyrrow.Item(pid, ring, len(owners), angles))
    if not items or slack < -1e-8:
        raise ValueError("Marker has no items or a piece exceeds W")
    # Tiny guard against floating point contact errors. Do not exclude a
    # piece equal to the full fabric width by imposing a positive margin.
    sep = min(0.003, slack / 4) if slack > .004 else None
    return spyrrow.StripPackingInstance("bolt26", float(data["W"]), items), records, sep


def _export(solution, records, mode):
    owners_used = defaultdict(int)
    xmin = ymin = float("inf")
    placements = []
    for placed in solution.placed_items:
        angle = abs(remainder(placed.rotation, 360.))
        if placed.reflected or not isfinite(angle):
            raise ValueError("Reflection or invalid angle")
        if angle < .001:
            factor = 1
        elif mode == "free" and abs(angle - 180.) < .001:
            factor = -1
        else:
            raise ValueError("Disallowed turn")
        size, piece_id, owners, points = records[placed.id]
        sid = owners[owners_used[placed.id]]
        owners_used[placed.id] += 1
        x, y = placed.translation
        vertices = [[x + factor*u, y + factor*v] for u, v in points]
        xmin = min(xmin, min(a for a, b in vertices))
        ymin = min(ymin, min(b for a, b in vertices))
        placements.append(dict(set_id=sid, size=size, piece_id=piece_id, vertices=vertices))
    for p in placements:
        for point in p["vertices"]:
            point[0] = round(point[0] - xmin, 9)
            point[1] = round(point[1] - ymin, 9)
    return placements


def pack(data, ratio, mode, seconds, seed):
    """Return one validated mixed marker or None. Time is a soft budget."""
    budget = int(seconds)
    if budget < 1:
        return None
    seed = int(seed) & 0xffffffff
    start = time.monotonic()
    workers = max(1, min(os.cpu_count() or 1, int(os.getenv("BOLT_THREADS", "4"))))
    validator = MarkerChecker(data)
    try:
        instance, records, sep = _instance(data, ratio, mode, seed)
    except (ValueError, RuntimeError, OverflowError) as exc:
        log.debug("wp26 marker unavailable for %s: %s", ratio, exc)
        return None
    common = dict(num_workers=workers, min_items_separation=sep,
                  n_container_samples=80, n_focussed_samples=40,
                  early_termination=False, poly_simpl_tolerance=None)
    # v2.6's 72% discrete build, followed by a seeded squeeze. For short calls
    # avoid splitting the budget into two sub-second phases.
    build = round(.72 * budget) if budget >= 8 else budget
    best, best_len, initial = None, float("inf"), None
    for squeeze in (False, True):
        try:
            if not squeeze:
                config = spyrrow.StripPackingConfig(
                    **common, total_computation_time=build, seed=seed,
                    iter_no_imprv_limit=100, strike_limit=2,
                    narrow_concavity_cutoff=(.01, .01))
                result = instance.solve(config)
            else:
                rest = min(budget - build, round(seconds - (time.monotonic() - start)))
                if initial is None or rest < 2:
                    break
                explore = min(3, max(1, rest // 3))
                config = spyrrow.StripPackingConfig(
                    **common, total_computation_time=None, seed=seed + 101,
                    exploration_time=explore, compression_time=rest - explore,
                    compression_failure_decay_ratio=.82,
                    iter_no_imprv_limit=18, strike_limit=3)
                result = instance.solve(config, initial_solution=initial)
            points = _export(result, records, mode)
            length = validator.validate_marker(points, ratio, mode)
            if length < best_len - .02:
                best, best_len, initial = points, length, result
        except (ValueError, RuntimeError, OverflowError) as exc:
            log.debug("wp26 %s rejected for %s: %s", "squeeze" if squeeze else "build", ratio, exc)
            break
    return best
