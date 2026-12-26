"""BOLT Wallpaper v2.6 cutting-plan solver with Multi-Island Warm-Chain ILS."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import logging
from math import isfinite
import os
from pathlib import Path
import threading
from time import monotonic

import bolt
import check
import geometry
import hybrid
import planner
from renest import renest
try:
    import native_engine
except ImportError:
    native_engine = None
try:
    import tail_lns
except ImportError:
    tail_lns = None
try:
    import orient_search
except ImportError:
    orient_search = None

log = logging.getLogger('bolt-final')


def _compact_2d(layout, width):
    fn = getattr(geometry, 'compact_2d', None)
    return fn(layout, width) if fn is not None else geometry.compact(layout)


def _is_ratio(obj, n):
    return (isinstance(obj, (tuple, list)) and len(obj) == n
            and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in obj))


def _structured_covers(pool, layers, limit=24, cap_override=None):
    """Safely query hybrid.structured_covers if present, returning (ratios, plans, pairs)."""
    fn = getattr(hybrid, 'structured_covers', None)
    if fn is None:
        return [], [], []
    use_cap = pool.sets if cap_override is None else min(pool.sets, max(1, int(cap_override)))
    try:
        raw = fn(pool.demands, use_cap, pool.area_lengths, max_length=pool.length, limit=limit)
    except TypeError:
        try:
            raw = fn(pool.demands, use_cap, pool.area_lengths, pool.length, limit)
        except Exception as exc:
            log.debug('structured_covers skipped: %s', exc)
            return [], [], []
    except Exception as exc:
        log.debug('structured_covers skipped: %s', exc)
        return [], [], []

    n = len(pool.demands)
    ratios, seen_r, plans, cover_pairs = [], set(), [], []

    def add_ratio(r):
        r = tuple(r)
        if r not in seen_r and pool.allowed(r):
            seen_r.add(r)
            ratios.append(r)

    def try_plan(entries):
        if not entries or not all(r in pool.cost and k > 0 for r, k in entries):
            return
        counts = tuple(sum(r[i] * k for r, k in entries) for i in range(n))
        if counts != pool.demands:
            return
        agg = Counter()
        for r, k in entries:
            agg[r] += k
        plans.append({r: planner._spreads(k, layers) for r, k in agg.items()})

    for item in (raw or ()):
        if isinstance(item, dict):
            entries = []
            for r, v in item.items():
                if not _is_ratio(r, n):
                    entries = []
                    break
                k = sum(v) if isinstance(v, (list, tuple)) else int(v)
                add_ratio(r)
                entries.append((tuple(r), int(k)))
            try_plan(entries)
        elif isinstance(item, (tuple, list)):
            if _is_ratio(item, n):
                add_ratio(item)
            elif len(item) == 4 and _is_ratio(item[0], n) and (item[2] is None or _is_ratio(item[2], n)):
                a, k = tuple(item[0]), int(item[1])
                add_ratio(a)
                if item[2] is None:
                    if pool.allowed(a):
                        cover_pairs.append((a, k, None, 0))
                    try_plan([(a, k)])
                else:
                    b, h = tuple(item[2]), int(item[3])
                    add_ratio(b)
                    if pool.allowed(a) and pool.allowed(b):
                        cover_pairs.append((a, k, b, h))
                    try_plan([(a, k), (b, h)])
            elif len(item) == 2 and _is_ratio(item[0], n) and isinstance(item[1], int):
                a, k = tuple(item[0]), int(item[1])
                add_ratio(a)
                if pool.allowed(a):
                    cover_pairs.append((a, k, None, 0))
                try_plan([(a, k)])
            elif all(isinstance(x, (tuple, list)) and len(x) == 2 and _is_ratio(x[0], n) for x in item):
                entries = []
                for r, k in item:
                    add_ratio(r)
                    entries.append((tuple(r), int(k)))
                try_plan(entries)
    return ratios, plans, cover_pairs


def _multi_scale_covers(pool, layers, scales, limit=16):
    """Collect structured 1/2-marker covers across multiple set-cap scales (sweet-spot first)."""
    ratios, plans, pairs = [], [], []
    seen_r, seen_p = set(), set()
    for sc in dict.fromkeys(scales):
        r_list, p_list, c_list = _structured_covers(pool, layers, limit=limit, cap_override=sc)
        for r in r_list:
            if r not in seen_r:
                seen_r.add(r)
                ratios.append(r)
        plans.extend(p_list)
        for c in c_list:
            key = (c[0], c[2])
            if key not in seen_p:
                seen_p.add(key)
                pairs.append(c)
    return ratios, plans, pairs


class Portfolio:
    def __init__(self, data, mode, sets, length):
        self.data, self.mode, self.sets, self.length = data, mode, sets, length
        self.checker = check.MarkerChecker(data)
        self.engine = bolt.BoltEngine(data, mode)
        self.sizes = self.checker.sizes
        self.area_lengths = [self.checker.area[s] / data['W'] for s in self.sizes]
        self.demands = tuple(self.checker.order.values())
        self.cost = {}
        self.layout = {}
        self.source = {}
        self.stats = Counter()
        self.tried = set()
        self.spyrrow_ratios = set()
        self._lock = threading.Lock()

    def bound(self, r):
        return sum(x * y for x, y in zip(self.area_lengths, r))

    def allowed(self, r):
        return (len(r) == len(self.sizes) and 0 < sum(r) <= self.sets and
                all(0 <= x <= d for x, d in zip(r, self.demands)) and
                (self.length is None or self.bound(r) <= self.length + 1e-7))

    def offer(self, r, points, source):
        if not points:
            return False
        try:
            value = self.checker.validate_marker(points, r, self.mode, self.sets, self.length)
        except ValueError as exc:
            log.debug('%s %s rejected: %s', source, r, exc)
            with self._lock:
                self.stats['rejected'] += 1
            return False
        if self.length is not None and value > self.length + 1e-7:
            return False
        with self._lock:
            if value + 1e-7 >= self.cost.get(r, float('inf')):
                return False
            self.cost[r], self.layout[r], self.source[r] = value, points, source
            self.stats[source] += 1
        return True

    def screen(self, r, seeds, bands=128):
        if not self.allowed(r) or r in self.spyrrow_ratios:
            return
        self.tried.add(r)
        fast = geometry.Screen(self.data, r, self.mode)
        trials = []
        for seed in seeds:
            L, pose = fast.trial(seed, bands)
            if pose is not None:
                trials.append((L, seed, pose))
        for L, seed, pose in sorted(trials, key=lambda v: v[0])[:2]:
            raw = fast.emit(pose)
            tag = 'slates' if seed % 3 == 2 else 'front'
            if not self.offer(r, _compact_2d(raw, self.data['W']), tag):
                self.offer(r, raw, tag)

    def direct(self, r, seconds, seed, workers=None):
        """Run stateful Multi-Island Warm-Chain ILS + 2D compaction; return mm gained."""
        with self._lock:
            self.stats['wp26_calls'] += 1
            self.tried.add(r)
            before = self.cost.get(r, float('inf'))
        try:
            raw = self.engine.pack_smart(r, seconds, seed, workers=workers)
        except (ValueError, RuntimeError, OverflowError) as exc:
            log.warning('wp26 %s: %s', r, exc)
            return 0.0
        if raw:
            with self._lock:
                self.spyrrow_ratios.add(r)
            improved = self.offer(r, raw, 'wp26')
            cur_cost = self.cost.get(r, float('inf'))
            if improved or not isfinite(cur_cost) or (
                self.length is not None and cur_cost > self.length
            ):
                self.offer(r, _compact_2d(raw, self.data['W']), 'wp26_compact')
            else:
                raw_max = max(x for p in raw for x, _ in p['vertices'])
                if raw_max <= cur_cost + 3.0:
                    self.offer(r, _compact_2d(raw, self.data['W']), 'wp26_compact')
        after = self.cost.get(r, float('inf'))
        return max(0.0, before - after) if isfinite(before) and isfinite(after) else (1.0 if isfinite(after) else 0.0)

    def tournament(self, r, total_seconds, seed, n_seeds=5):
        """Run sequential full-core multi-seed tournament + 2D compaction; return mm gained."""
        with self._lock:
            self.stats['wp26_calls'] += 1
            self.tried.add(r)
            before = self.cost.get(r, float('inf'))
        try:
            raw = self.engine.pack_tournament(r, total_seconds, seed, n_seeds=n_seeds)
        except (ValueError, RuntimeError, OverflowError) as exc:
            log.warning('wp26_tourn %s: %s', r, exc)
            return 0.0
        if raw:
            with self._lock:
                self.spyrrow_ratios.add(r)
            improved = self.offer(r, raw, 'wp26')
            cur_cost = self.cost.get(r, float('inf'))
            if improved or not isfinite(cur_cost) or (
                self.length is not None and cur_cost > self.length
            ):
                self.offer(r, _compact_2d(raw, self.data['W']), 'wp26_compact')
            else:
                raw_max = max(x for p in raw for x, _ in p['vertices'])
                if raw_max <= cur_cost + 3.0:
                    self.offer(r, _compact_2d(raw, self.data['W']), 'wp26_compact')
        after = self.cost.get(r, float('inf'))
        return max(0.0, before - after) if isfinite(before) and isfinite(after) else (1.0 if isfinite(after) else 0.0)

    def tail_finish(self, r, budget_s=1.2, seed=42):
        """Run native C++ LNS (if available) or Python Tail-Rip LNS + 2D compaction."""
        if (native_engine is None and tail_lns is None) or r not in self.layout or budget_s < 0.25:
            return 0.0
        before = self.cost.get(r, float('inf'))
        used_native = False
        if native_engine is not None and hasattr(native_engine, 'compress'):
            try:
                res = native_engine.compress(
                    self.data, self.layout[r], r, self.mode,
                    sets=self.sets, length=self.length,
                    budget_s=budget_s, seed=seed, threads=self.engine.workers,
                )
                cand = res[0] if (isinstance(res, tuple) and len(res) >= 1 and isinstance(res[0], list)) else res
                if isinstance(cand, list) and cand:
                    used_native = True
                    self.stats['native_lns_calls'] += 1
                    if self.offer(r, cand, 'native_lns'):
                        self.offer(r, _compact_2d(cand, self.data['W']), 'native_lns_2d')
            except Exception as exc:
                log.debug('native_engine %s skipped: %s', r, exc)
        if not used_native and tail_lns is not None:
            try:
                cand = tail_lns.tail_rip_improve(
                    self.data, self.layout[r], r, self.mode,
                    sets=self.sets, length=self.length, budget_s=budget_s,
                )
            except Exception as exc:
                log.debug('tail_lns %s skipped: %s', r, exc)
                return 0.0
            if cand is not None:
                self.stats['tail_lns_calls'] += 1
                if self.offer(r, cand, 'tail_lns'):
                    self.offer(r, _compact_2d(cand, self.data['W']), 'tail_lns_2d')
        after = self.cost.get(r, float('inf'))
        return max(0.0, before - after) if isfinite(before) and isfinite(after) else 0.0

    def combine(self, r, limit=2):
        pairs = []
        for a in self.cost:
            b = tuple(j - i for i, j in zip(a, r))
            if b in self.cost:
                pairs.append((self.cost[a] + self.cost[b], a, b))
        for L, a, b in sorted(pairs)[:limit]:
            if L > self.cost.get(r, float('inf')) * 1.12:
                break
            for flip in ([False] if self.mode == 'fixed' else [False, True]):
                raw = geometry.join(self.layout[a], self.layout[b], self.cost[a], self.data['W'], flip)
                self.offer(r, raw, 'p2' if flip else 'p1')

    def repair_end(self, r, visit):
        """Legacy pinned-end skyline repair (only used as fallback before spyrrow)."""
        if r in self.spyrrow_ratios or r not in self.layout:
            return
        layout = self.layout[r]
        end = self.cost[r]
        cut = end * (.86, .76, .66)[(visit - 1) % 3]
        pinned = []
        for i, p in enumerate(layout):
            v = p['vertices']
            right = max(x for x, y in v)
            area = (right - min(x for x, y in v)) * (max(y for x, y in v) - min(y for x, y in v))
            if right <= cut and (area > .015 * self.data['W'] ** 2 or (i + visit) % 3):
                pinned.append(i)
        if not pinned or len(pinned) == len(layout):
            return
        self.stats['endcap_calls'] += 1
        candidate = renest(self.data, layout, self.mode, locked=pinned,
                           sets=self.sets, length=self.length, trials=3)
        self.offer(r, candidate, 'pinned_end')
        self.offer(r, _compact_2d(candidate, self.data['W']), 'end_compact')

    def assemble(self, plan):
        markers, placements = [], []
        for mid, (r, spreads) in enumerate(sorted(plan.items()), 1):
            markers.append(dict(marker_id=mid, spreads=list(map(int, spreads))))
            placements.extend(dict(p, marker_id=mid) for p in self.layout[r])
        return dict(markers=markers, placements=placements)


def _write(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    tmp.replace(path)


def solve(data, out, mode='free', layers=None, sets=None, length=None, seconds=90, seed=42,
          columns=48, ratio=None):
    t0 = monotonic()
    deadline = t0 + seconds - min(seconds * .1, max(0, float(os.getenv('BOLT_FINAL_RESERVE', '0'))))
    total_budget = max(1.0, deadline - t0)
    if not isfinite(seconds) or seconds < 1 or columns < 1:
        raise ValueError('Invalid budget')
    check._limits(mode, sets, length, layers)
    out = Path(out)
    out.mkdir(exist_ok=True, parents=True)

    total = sum(data['order'].values())
    active = [s for s, n in data['order'].items() if n]
    pieces = sum(p['quantity'] for p in data['pieces'] if p['size'] in active)
    mean_pieces = pieces / max(1, len(active))
    _, pre_al = planner._data(data)
    mean_al_pre = sum(pre_al) / max(1, len(pre_al))
    al_over_w = mean_al_pre / max(1.0, float(data['W']))
    if total_budget >= 90 and al_over_w < 0.40:
        # Short-strip garments (e.g. Z80252, V3207-BLUE, 232161): expand search cap
        # so multi-size covers amortize end-cap waste over a longer strip.
        recommended_search = max(
            6,
            min(18, max(round(240 / max(1, mean_pieces)), min(12, round(4.0 / max(0.05, al_over_w))))),
        )
    else:
        recommended_search = max(6, min(14, round(210 / max(1, mean_pieces))))
    cap = min(total, sets or (sum(ratio) if ratio else recommended_search))
    # Budget-adaptive piece sweet spot + physical strip aspect-ratio floor:
    # - Large-area garments (mean_al/W >= 0.42): compact 120-160 piece markers
    #   pack 1.5-2.5% tighter in short/medium budgets than 200+ piece monsters.
    # - Small-area garments (mean_al/W < 0.42, e.g. V3207-BLUE): keep strip
    #   bound >= ~4.0*W so end-cap waste is amortized over a full strip.
    pool = Portfolio(data, mode, cap, length)
    units = [tuple(int(i == j) for i in range(len(pool.sizes))) for j in range(len(pool.sizes))]
    mean_al = sum(pool.area_lengths) / max(1, len(pool.sizes))
    small_area_garment = (mean_al / max(1.0, float(data['W']))) < 0.42
    if mode == 'fixed':
        # Experiment-proven for one_way (fixed, 1e-4 exact pockets): compact all-4-size
        # 4-8 set markers pack significantly tighter and faster than 10+ set monsters.
        target_pcs = 124.0 if total_budget <= 45 else (140.0 if total_budget <= 150 else 144.0)
    else:
        target_pcs = 136.0 if total_budget <= 45 else (160.0 if total_budget <= 150 else 164.0)
    sweet_cap = max(4, min(cap, round(target_pcs / max(1.0, mean_pieces))))
    if small_area_garment:
        sweet_cap = max(sweet_cap, min(cap, round((3.0 if mode == 'fixed' else 3.5) * float(data['W']) / max(1.0, mean_al))))
        target_pcs = max(target_pcs, sweet_cap * mean_pieces)
    compact_cap = max(4, min(cap, round((100.0 if mode == 'fixed' else 120.0) / max(1.0, mean_pieces))))
    cover_scales = list(dict.fromkeys([
        sweet_cap, min(cap, sweet_cap + 1), max(4, sweet_cap - 1),
        *([] if total_budget <= 150 else [max(4, sweet_cap - 2)]),
        *([] if compact_cap >= sweet_cap - 1 else [compact_cap]),
        cap,
    ]))

    def remain():
        return deadline - monotonic()

    # Single-marker mode (--ratio)
    if ratio is not None:
        r = tuple(ratio)
        if not pool.allowed(r):
            raise ValueError('Invalid or infeasible ratio')
        pool.screen(r, [0, 2, seed], 192)
        rnd = 0
        while remain() >= 1.2:
            rnd += 1
            rem = int(remain() - 0.3)
            if rem < 1:
                break
            win = rem if rem <= 12 else min(rem, max(8, int(total_budget * 0.45)))
            pool.direct(r, win, (seed + 1009 * rnd) % 2000000000)
        if r not in pool.cost:
            raise ValueError('No feasible marker found')
        one = pool.assemble({r: [1]})
        _write(out / 'marker.json', one)
        meta = dict(scope='single marker only', sizes=pool.sizes, ratio=r, length_mm=pool.cost[r],
                    efficiency_pct=100 * pool.bound(r) / pool.cost[r],
                    engine=pool.source[r], elapsed_s=monotonic() - t0)
        _write(out / 'marker_metrics.json', meta)
        return meta

    # ------------------------------------------------------------------
    # PHASE A (~5% of budget): Fast skyline screening + instant valid plans
    # ------------------------------------------------------------------
    phase_a_end = t0 + max(0.8, 0.05 * total_budget)
    sc_ratios, _, sc_pairs = _multi_scale_covers(pool, layers, cover_scales, limit=12)
    tfc_ratios = []
    if hasattr(hybrid, 'tail_free_covers'):
        try:
            for entries in hybrid.tail_free_covers(pool.demands, sweet_cap, pool.area_lengths, max_length=pool.length, limit=4):
                for r_tfc, _ in entries:
                    if pool.allowed(r_tfc):
                        tfc_ratios.append(tuple(r_tfc))
        except Exception as exc:
            log.debug('tail_free_covers skipped: %s', exc)
    raw_cands = [tuple(map(int, r)) for r in planner.candidates(data, cap, length, budget=max(columns, len(units)))]
    if mode == 'fixed' and orient_search is not None and raw_cands:
        try:
            raw_cands = orient_search.rank_one_way_ratios(data, raw_cands)
        except Exception as exc:
            log.debug('rank_one_way_ratios skipped: %s', exc)
    ratios = list(dict.fromkeys(units + sc_ratios + tfc_ratios + raw_cands))

    for i, r in enumerate(ratios):
        if i >= len(units) and monotonic() > phase_a_end:
            break
        pool.screen(r, [0, 2, seed + 3 * i] if sum(r) == 1 else [0, 2])

    # Rescue any missing singleton unit under tight length caps.
    for i, r in enumerate(units):
        if r not in pool.cost and pool.allowed(r):
            pool.screen(r, range(3, 10), 256)
            if r not in pool.cost and remain() > 2:
                pool.direct(r, min(8, max(2, int(remain() / max(2, len(units))))), seed + i)

    pairs = hybrid.residual_pairs(pool, limit=8)
    for _, _, b, _ in pairs:
        if monotonic() > phase_a_end + max(0.4, 0.02 * total_budget) or remain() < total_budget * 0.75:
            break
        if b not in pool.tried:
            pool.screen(b, [0, 2], 144)

    def optimize():
        if not pool.cost:
            return []
        return planner.plans(data, dict(pool.cost), layers, count=3,
                             seconds=min(1.8, max(.12, remain() * .04)))

    _, sc_plans, _ = _multi_scale_covers(pool, layers, cover_scales, limit=12)
    plans = optimize() + list(hybrid.pair_plans(pairs, pool, layers)) + sc_plans
    if not plans and remain() > 1:
        for r in ratios:
            if remain() < 1:
                break
            if r not in pool.cost and pool.allowed(r):
                pool.screen(r, range(3, 8), 220)
        plans = optimize()
    if not plans:
        raise ValueError('No verified exact plan found under these limits. Feasibility remains unknown.')

    archive = {}

    def remember(options):
        return hybrid.select(archive, options, pool)

    def ensure_three(choices):
        if len(choices) >= 3:
            return choices
        alternatives = []
        for opt in choices:
            for r, spreads in opt.items():
                n = max(spreads)
                if n < 2:
                    continue
                rest = list(spreads)
                rest.remove(n)
                for a in sorted({1, n // 2, n // 3}):
                    if a <= 0:
                        continue
                    alt = dict(opt)
                    alt[r] = sorted(rest + [n - a, a], reverse=True)
                    alternatives.append(alt)
        return remember(alternatives)

    history = []

    def trace(step, choices):
        history.append(dict(stage=step, elapsed_s=round(monotonic() - t0, 3),
                            fabric_m=hybrid.cost(choices[0], pool) / 1000,
                            verified_ratios=len(pool.cost)))

    plans = ensure_three(remember(plans))
    trace('initial', plans)

    def save(current, final=False):
        results = []
        for i, p in enumerate(current, 1):
            solution = pool.assemble(p)
            metrics = check.check(data, solution, mode, layers, sets, length)
            metrics['sources'] = [pool.source[r] for r in sorted(p)]
            metrics['limits'] = dict(
                layers=layers or max(max(k) for k in p.values()),
                sets=sets or max(map(sum, p)),
                length_mm=length or max(pool.cost[r] for r in p),
            )
            metrics['file'] = f'plan_{i}.json'
            _write(out / metrics['file'], solution)
            results.append(metrics)
        report = dict(
            mode=mode, sizes=pool.sizes, seed=seed, seconds_requested=seconds,
            elapsed_s=monotonic() - t0, verified_ratios=len(pool.cost),
            statistics=dict(pool.stats), complete=final, three_options=len(results) >= 3,
            plans=results, distinct_layer_plans=len({hybrid.signature(p) for p in current}),
            history=history, search_cap=cap,
            savings_from_initial_m=history[0]['fabric_m'] - results[0]['fabric_m'],
        )
        report['suggested_ratio'] = max(results[0]['markers'], key=lambda m: m['layers'] * m['length_m'])['ratio']
        report['elapsed_min'] = report['elapsed_s'] / 60
        _write(out / 'report.json', report)
        log.info('%d plans, %d ratios, best %.3f m / %.3f%%, %.1fs', len(results), len(pool.cost),
                 results[0]['fabric_m'], results[0]['efficiency_pct'], report['elapsed_s'])
        return report

    def refresh_plans(choices, step, gen_columns=False, max_new=8):
        """Re-optimize plans over verified pool; optionally screen a few unseen columns."""
        extra = hybrid.residual_pairs(pool, limit=8)
        sc_r, sc_p, _ = _multi_scale_covers(pool, layers, cover_scales, limit=12)
        if gen_columns and remain() > 1.5:
            cutoff = monotonic() + min(2.0, remain() * 0.10, total_budget * 0.025)
            new = hybrid.exchange_targets(choices[0], pool, max_new // 2, pool.tried)
            proposals = planner.propose(data, dict(pool.cost), choices[0], cap, length,
                                        budget=max_new + len(pool.tried) - len(pool.cost))
            new.extend(b for _, _, b, _ in extra if b not in pool.tried)
            new.extend(r for r in sc_r if r not in pool.tried)
            new.extend(b for b in proposals if b not in pool.tried)
            for j, r in enumerate(dict.fromkeys(new)):
                if j >= max_new or monotonic() > cutoff:
                    break
                if r not in pool.spyrrow_ratios:
                    pool.screen(r, [0, 2], 144)
                    if monotonic() < cutoff:
                        pool.combine(r, limit=1)
            extra = hybrid.residual_pairs(pool, limit=8)
            _, sc_p, _ = _multi_scale_covers(pool, layers, cover_scales, limit=12)

        fresh = list(hybrid.pair_plans(extra, pool, layers)) + sc_p
        fresh.extend(hybrid.exchange(p, pool, layers) for p in choices)
        if remain() > 0.4:
            fresh.extend(optimize())
        result = remember(fresh)
        trace(step, result)
        return result

    save(plans)

    # ------------------------------------------------------------------
    # PHASE B (~20-26% of budget): Parallel real-spyrrow scout on
    # complete sweet-spot 1/2-marker exact covers + Plan #1 challengers
    # ------------------------------------------------------------------
    has_post = (native_engine is not None) or (tail_lns is not None)
    lns_cap_long = 18.0 if mode == 'fixed' else 15.0
    lns_reserve = min(lns_cap_long if total_budget >= 180 else 4.2, max(2.2, 0.08 * total_budget)) if (has_post and total_budget >= 15) else 0.0
    scout_frac = 0.24 if total_budget <= 45 else (0.20 if total_budget <= 150 else 0.15)
    scout_budget = min(max(0.0, remain() - lns_reserve - 4.0), scout_frac * total_budget)
    if scout_budget >= 3.0:
        scout_end = monotonic() + scout_budget
        # On 300s runs with <= 4 cores, sequential 1x4 full-core scouts avoid L3
        # cache contention and give each ratio full 4-core SIMD speed.
        parallel_slots = 1 if (total_budget >= 150 and pool.engine.workers <= 4) else (2 if pool.engine.workers >= 4 else 1)
        per_scout = 3 if total_budget <= 45 else (5 if total_budget <= 150 else 6)
        max_batches = max(1, int(scout_budget // per_scout))
        target_scouts = min(7 if total_budget >= 150 else (6 if total_budget >= 45 else 4),
                            max_batches * parallel_slots)

        # Prioritized scout queue:
        # (a) Top sweet-spot all-size 1/2-marker exact cover (both partners),
        # (b) Top full-cap all-size 1/2-marker exact cover (catches small-piece
        #     cases where longer strips reduce end-cap overhead),
        # (c) Next best diverse covers + current Plan #1 markers.
        scout_queue = []
        seen_s = set()

        def enqueue(r):
            if r is not None and r not in seen_s and pool.allowed(r):
                seen_s.add(r)
                scout_queue.append(r)

        n_sizes = max(1, len(pool.sizes))
        tot_d = max(1, sum(pool.demands))
        d_prop = [x / tot_d for x in pool.demands]
        ow_cache = {}

        def ow_score(r):
            if mode != 'fixed' or orient_search is None or r is None:
                return 0.0
            val = ow_cache.get(r)
            if val is None:
                try:
                    val = float(orient_search.score_one_way_ratio(data, r))
                except Exception:
                    val = 0.0
                ow_cache[r] = val
            return val

        def cover_priority(c, pref_pcs=target_pcs, max_pref_cap=sweet_cap + 2):
            a, ka, b, kb = c
            ba = pool.bound(a)
            bb = 0.0 if b is None else pool.bound(b)
            tot_b = max(1e-9, ka * ba + kb * bb)
            sa = sum(a)
            sb = sa if b is None else sum(b)
            div_a = sum(1 for x in a if x > 0) / n_sizes
            div_b = div_a if b is None else sum(1 for x in b if x > 0) / n_sizes
            w_div = (div_a * ka * ba + div_b * kb * bb) / tot_b
            # Prefer markers whose internal size mix stays close to order balance
            # (avoids skewed ratios like (3,1,1,3) that pack worse than (2,2,2,2)).
            imb_a = sum(abs(x / max(1, sa) - p) for x, p in zip(a, d_prop))
            imb_b = imb_a if b is None else sum(abs(x / max(1, sb) - p) for x, p in zip(b, d_prop))
            w_imb = (imb_a * ka * ba + imb_b * kb * bb) / tot_b
            pcs_a = sa * mean_pieces
            pcs_b = sb * mean_pieces
            err_a = abs(pcs_a - pref_pcs) / max(40.0, pref_pcs)
            err_b = abs(pcs_b - pref_pcs) / max(40.0, pref_pcs)
            w_err = (err_a * ka * ba + err_b * kb * bb) / tot_b
            min_pref_sets = 4 if mode == 'fixed' else (6 if (total_budget >= 180 and cap >= 8) else 4)
            small_pen = max(0, min_pref_sets - min(sa, sb)) * 2.5
            big_pen = max(0, max(sa, sb) - max_pref_cap) * 1.2
            min_div = min(div_a, div_b)
            partial_pen = 0.0
            if n_sizes >= 2:
                if min_div < 0.75 - 1e-9:
                    partial_pen = 3.5 + 10.0 * (0.75 - min_div)
                elif min_div < 1.0 - 1e-9:
                    partial_pen = 2.0 * (1.0 - min_div)
            main_share = (ka * ba) / tot_b
            # Mode-specific geometric priors:
            # - fixed (one_way): reward vertical strip-fit compatibility across W.
            # - set (bundle_one_way): mild bonus for even-count kits (clean 50/50 0/180 splits).
            mode_bonus = 0.0
            if mode == 'fixed':
                w_ow = (ow_score(a) * ka * ba + ow_score(b) * kb * bb) / tot_b
                mode_bonus = 4.5 * w_ow
            elif mode == 'set':
                even_a = 1.0 if sa % 2 == 0 else 0.0
                even_b = even_a if b is None else (1.0 if sb % 2 == 0 else 0.0)
                mode_bonus = 0.45 * (even_a * ka * ba + even_b * kb * bb) / tot_b
            # Fabric-weighted excess skew penalty: strongly penalizes skewed large-share
            # markers (e.g. 9968's (4,1,1,4) / V3207's (1,8,1,3)) without killing tiny
            # 10% residual tails on clean 85/15 covers like IN51's 85x(2,2,1,1)+10x(0,0,5,1).
            w_skew = ((ka * ba * max(0.0, imb_a - 0.45)) + (kb * bb * max(0.0, imb_b - 0.45))) / tot_b
            skew_pen = 2.8 * w_skew
            return (5.0 * w_div - 1.4 * w_imb - skew_pen - 2.0 * w_err - small_pen - big_pen - partial_pen
                    + (0.8 if b is None else 0.35 * main_share) + mode_bonus)

        _, _, sc_now_pairs = _multi_scale_covers(pool, layers, cover_scales, limit=12)
        ranked_sweet = sorted(sc_now_pairs, key=cover_priority, reverse=True)
        # 1) Always enqueue top sweet-spot exact cover first.
        for a, ka, b, kb in ranked_sweet:
            need = [r for r in (a, b) if r is not None and r not in seen_s and pool.allowed(r)]
            if len(scout_queue) + len(need) <= target_scouts:
                for r in need:
                    enqueue(r)
                break
        # 2) Also enqueue top full-cap exact cover ONLY when full-cap markers stay
        #    within <=205 pieces (avoids 230-piece skewed monsters on V3207-BLUE).
        if (cap > sweet_cap + 1 and cap * mean_pieces <= 205.0
                and (small_area_garment or target_scouts >= 6) and len(scout_queue) < target_scouts):
            cap_pcs = cap * mean_pieces
            ranked_full = sorted(
                (c for c in sc_now_pairs if max(sum(c[0]), 0 if c[2] is None else sum(c[2])) >= cap - 1),
                key=lambda c: cover_priority(c, pref_pcs=cap_pcs, max_pref_cap=cap),
                reverse=True,
            )
            for a, ka, b, kb in ranked_full:
                need = [r for r in (a, b) if r is not None and r not in seen_s and pool.allowed(r)]
                if need and len(scout_queue) + len(need) <= target_scouts:
                    for r in need:
                        enqueue(r)
                    break
        # 3) Fill remaining scout slots with next best sweet-spot covers.
        for a, ka, b, kb in ranked_sweet:
            need = [r for r in (a, b) if r is not None and r not in seen_s and pool.allowed(r)]
            if need and len(scout_queue) + len(need) <= target_scouts:
                for r in need:
                    enqueue(r)
            if len(scout_queue) >= target_scouts:
                break

        if len(plans[0]) <= 2 or total_budget < 120:
            for r, spreads in sorted(plans[0].items(), key=lambda kv: pool.cost[kv[0]] * sum(kv[1]), reverse=True):
                if len(scout_queue) >= target_scouts:
                    break
                enqueue(r)

        def cand_score(r):
            cover_k = min(d // x for d, x in zip(pool.demands, r) if x)
            frac = cover_k * sum(r) / max(1, sum(pool.demands))
            sweet_bonus = 1.0 - 0.025 * abs(sum(r) - sweet_cap)
            return (pool.bound(r) / pool.cost[r]) * sweet_bonus * (1.0 + 0.08 * min(1.0, frac))

        multi_pool = [r for r in pool.cost if r not in seen_s and sum(r) >= 2]
        for r in sorted(multi_pool, key=cand_score, reverse=True):
            if len(scout_queue) >= target_scouts:
                break
            enqueue(r)

        scout_list = scout_queue[:target_scouts]
        if scout_list:
            slot_workers = max(1, pool.engine.workers // parallel_slots)
            idx = 0
            while idx < len(scout_list):
                rem_scout = scout_end - monotonic()
                w = min(per_scout, int(rem_scout + 0.4), int(remain() - lns_reserve - 2.5))
                if w < 2:
                    break
                batch = scout_list[idx:idx + parallel_slots]
                if len(batch) == 1:
                    pool.direct(batch[0], w, (seed + 1009 * (idx + 1)) % 2000000000)
                else:
                    with ThreadPoolExecutor(max_workers=len(batch)) as ex:
                        futs = [
                            ex.submit(
                                pool.direct, r, w,
                                (seed + 1009 * (idx + j + 1)) % 2000000000,
                                slot_workers,
                            )
                            for j, r in enumerate(batch)
                        ]
                        for f in futs:
                            f.result()
                idx += len(batch)

            for r in list(plans[0]):
                if remain() < lns_reserve + 1.5:
                    break
                pool.combine(r, limit=2)
            plans = refresh_plans(plans, 'spyrrow scout', gen_columns=False)
            save(plans)

    # ------------------------------------------------------------------
    # PHASE C-1 (300s runs): Deep 50/25 Multi-Seed Global Basin Race
    # (2 x 20-28s full-core seeds per dominant marker eliminates seed-luck
    # variance before locking into continuous ultra_squeeze!)
    # ------------------------------------------------------------------
    tourn_done = set()
    if total_budget >= 180 and remain() >= lns_reserve + 95.0:
        plans = remember(plans)
        p0 = plans[0]
        p0_fab = max(1e-6, hybrid.cost(p0, pool))
        dom_list = sorted(
            p0.items(),
            key=lambda kv: max(0.001, pool.cost[kv[0]] - pool.bound(kv[0])) * sum(kv[1]),
            reverse=True,
        )
        tourn_targets = [
            (rm, max(0.001, pool.cost[rm] - pool.bound(rm)) * sum(spr))
            for rm, spr in dom_list
            if (pool.cost[rm] * sum(spr)) / p0_fab >= 0.08
        ][:3]
        tourn_pool_budget = min(90.0, 0.30 * total_budget)
        if tourn_targets and tourn_pool_budget >= 20.0:
            tot_tw = sum(w for _, w in tourn_targets)
            for t_idx, (rm, tw) in enumerate(tourn_targets):
                avail_t = int(remain() - lns_reserve - 55.0)
                if avail_t < 16:
                    break
                share_t = tw / max(1e-9, tot_tw)
                per_t = max(20, min(56, int(round(tourn_pool_budget * share_t))))
                w_t = min(avail_t, per_t)
                # Mode-aware deep basin count:
                # - set (bundle_one_way): 1 angle (~1.8x faster) -> race 3-4 distinct bundle
                #   0/180 splits at 12-14s each to lock onto the best kit-orientation split!
                # - fixed (one_way): 1 angle (~1.8x faster) -> race 2-3 independent 16-20s
                #   cold seeds to escape rigid vertical-stacking local minima!
                # - free: 2 deep 20-28s @ 50/25 full-core seeds to eliminate seed luck.
                if mode == 'set':
                    n_sd = 4 if w_t >= 44 else (3 if w_t >= 30 else 2)
                elif mode == 'fixed':
                    n_sd = 3 if w_t >= 45 else (2 if w_t >= 28 else 1)
                else:
                    n_sd = 2 if w_t >= 32 else 1
                pool.tournament(rm, w_t, (seed + 5003 * (t_idx + 1)) % 2000000000, n_seeds=n_sd)
                tourn_done.add(rm)
            plans = refresh_plans(plans, 'basin tournament', gen_columns=False)
            save(plans)

    # ------------------------------------------------------------------
    # PHASE C-2 (~55-72% of budget): Guaranteed Per-Marker Uninterrupted
    # 1x4 Full-Core Ultra-Squeeze + Zero-Skyline Rule + Tail Repair
    # ------------------------------------------------------------------
    stale_visits = Counter()
    squeezed_long = set()
    spyr_attempted = set(pool.spyrrow_ratios)
    tail_repair_done = False
    iteration = 0
    while remain() >= lns_reserve + 2.2:
        plans = remember(plans)
        p0 = plans[0]
        p0_fabric = max(1e-6, hybrid.cost(p0, pool))

        # Mid-Solve Tail-Elimination Check (once around ~35-68% elapsed time when total_budget >= 60):
        # If Plan #1 is fragmented (>=3 markers) or has a weak/skyline tail (>2.0 pp below dominant),
        # scout top 2 unseen all-size replacement ratios in parallel with spyrrow and refresh MILP.
        elapsed_now = monotonic() - t0
        can_repair = (
            not tail_repair_done
            and total_budget >= 60
            and hasattr(hybrid, 'tail_repair_ratios')
            and 0.35 * total_budget <= elapsed_now <= 0.68 * total_budget
            and remain() >= lns_reserve + 10.0
        )
        if can_repair and len(p0) >= 2:
            dom_r = max(p0, key=lambda c: pool.cost[c] * sum(p0[c]))
            dom_eta = pool.bound(dom_r) / max(1e-9, pool.cost[dom_r])
            tail_etas = [pool.bound(c) / max(1e-9, pool.cost[c]) for c in p0 if c != dom_r]
            has_weak_tail = bool(tail_etas) and (dom_eta - min(tail_etas) > 0.020)
            has_skyline_tail = any(c not in pool.spyrrow_ratios for c in p0)
            if len(p0) >= 3 or has_weak_tail or has_skyline_tail:
                tail_repair_done = True
                rep_cands = list(hybrid.tail_repair_ratios(p0, pool, cap, limit=4))
                # Also test 2x-doubled short strips (L < 4.8m, layers >= 10) to cut
                # end-cap waste in half when 2*r fits within cap & piece sweet spot.
                for cm, spr in sorted(p0.items(), key=lambda kv: pool.cost[kv[0]] * sum(kv[1]), reverse=True):
                    if sum(spr) >= 10 and pool.cost[cm] < 4800.0:
                        dbl = tuple(2 * x for x in cm)
                        if pool.allowed(dbl) and sum(dbl) * mean_pieces <= 220 and dbl not in rep_cands:
                            rep_cands.insert(0, dbl)
                            break
                unseen_rep = [
                    rc for rc in rep_cands
                    if rc not in pool.spyrrow_ratios and rc not in spyr_attempted and pool.allowed(rc)
                ][:2]
                if unseen_rep:
                    scout_w = 8 if total_budget >= 150 else 6
                    scout_w = min(scout_w, max(2, int(remain() - lns_reserve - 2.5)))
                    if scout_w >= 2:
                        slot_workers = max(1, pool.engine.workers // len(unseen_rep))
                        for rc in unseen_rep:
                            spyr_attempted.add(rc)
                        if len(unseen_rep) == 1:
                            pool.direct(unseen_rep[0], scout_w, (seed + 7919) % 2000000000)
                        else:
                            with ThreadPoolExecutor(max_workers=len(unseen_rep)) as ex:
                                futs = [
                                    ex.submit(
                                        pool.direct, rc, scout_w,
                                        (seed + 7919 + 1009 * j) % 2000000000,
                                        slot_workers,
                                    )
                                    for j, rc in enumerate(unseen_rep)
                                ]
                                for f in futs:
                                    f.result()
                        plans = refresh_plans(plans, 'tail repair', gen_columns=False)
                        save(plans)
                        continue

        # Focus strictly on Plan #1's dominant fabric waste, enforcing the
        # Strict Zero-Skyline Plan #1 Rule (plus rare challenger check on long runs).
        r = None
        fabric_share = 0.20
        compact_unspyr = False
        was_unspyr = False

        unspyr_qual = []
        for cand, spreads in p0.items():
            layers_c = sum(spreads)
            waste_c = max(0.001, pool.cost[cand] - pool.bound(cand)) * layers_c
            share_c = (pool.cost[cand] * layers_c) / p0_fabric
            if cand not in pool.spyrrow_ratios and cand not in spyr_attempted and (share_c >= 0.005 or waste_c >= 400.0):
                unspyr_qual.append((12.0 * waste_c, share_c, cand))

        if unspyr_qual:
            unspyr_qual.sort(reverse=True)
            # If >=2 small skyline tails exist in Plan #1 and we have >=4 cores,
            # clear two of them in parallel so no junk tails linger.
            if len(unspyr_qual) >= 2 and pool.engine.workers >= 4 and unspyr_qual[0][1] < 0.25:
                avail = int(remain() - lns_reserve - 0.5)
                if avail >= 3:
                    iteration += 1
                    batch_u = [unspyr_qual[0][2], unspyr_qual[1][2]]
                    cap_u = 10 if total_budget >= 60 else 5
                    floor_u = 4 if total_budget >= 60 else 3
                    w_u = min(avail, max(floor_u, min(cap_u, int(round(total_budget * 0.08)))))
                    slot_workers = max(1, pool.engine.workers // 2)
                    for rc in batch_u:
                        spyr_attempted.add(rc)
                    with ThreadPoolExecutor(max_workers=2) as ex:
                        futs = [
                            ex.submit(
                                pool.direct, rc, w_u,
                                (seed + 1009 * (iteration + 16 + j)) % 2000000000,
                                slot_workers,
                            )
                            for j, rc in enumerate(batch_u)
                        ]
                        gains = [f.result() for f in futs]
                    if remain() > lns_reserve + 1.2:
                        plans = refresh_plans(plans, f'ils round {iteration}', gen_columns=False)
                        save(plans)
                    elif max(gains, default=0.0) >= 0.05:
                        plans = remember(plans)
                        trace(f'ils round {iteration}', plans)
                        save(plans)
                    continue
            _, fabric_share, r = unspyr_qual[0]
            compact_unspyr = (fabric_share < 0.25)
            was_unspyr = True
        elif total_budget >= 60 and iteration > 0 and iteration % 10 == 9:
            challengers = [a for a in pool.cost if a not in p0 and sum(a) >= 2 and a not in pool.spyrrow_ratios]
            if not challengers and len(plans) > 1:
                challengers = [a for a in plans[1] if a not in p0]
            if challengers:
                r = max(
                    challengers,
                    key=lambda a: (pool.bound(a) / pool.cost[a]) / (1.0 + 0.5 * stale_visits[a]),
                )
                fabric_share = 0.18

        if r is None:
            scores = {}
            unsqueezed_sig = [
                cand for cand, spreads in p0.items()
                if cand not in squeezed_long
                and ((pool.cost[cand] * sum(spreads)) / p0_fabric) >= 0.04
            ]
            for cand, spreads in p0.items():
                layers_c = sum(spreads)
                waste_c = max(0.001, pool.cost[cand] - pool.bound(cand)) * layers_c
                share_c = (pool.cost[cand] * layers_c) / p0_fabric
                unspyr_boost = 12.0 if (
                    cand not in pool.spyrrow_ratios and cand not in spyr_attempted
                    and (share_c >= 0.015 or waste_c >= 800.0)
                ) else (2.5 if (cand not in pool.spyrrow_ratios and cand not in spyr_attempted) else 1.0)
                # Guarantee every significant marker in Plan #1 receives its full
                # uninterrupted ultra_squeeze before any marker gets a second squeeze.
                visits_c = pool.engine.visits.get(cand, 0)
                if total_budget >= 180 and unsqueezed_sig:
                    fair_boost = 6.0 if cand in unsqueezed_sig else 0.15
                else:
                    fair_boost = 1.95 if (share_c >= 0.10 and visits_c <= 3) else 1.0
                scores[cand] = unspyr_boost * fair_boost * waste_c / (1.0 + 0.75 * stale_visits[cand])
            if not scores:
                break
            r = max(scores, key=scores.get)
            fabric_share = (pool.cost[r] * sum(p0[r])) / p0_fabric
            was_unspyr = r not in pool.spyrrow_ratios

        iteration += 1
        sub_seed = (seed + 1009 * (iteration + 16)) % 2000000000

        # Stage 2 (300s runs after basin tournament & zero skyline):
        # give EACH significant marker in Plan #1 ONE continuous uninterrupted 1x4
        # full-core ultra_squeeze proportional to its share of remaining unsqueezed waste!
        cur_visits = pool.engine.visits.get(r, 0)
        all_hunted = (not unspyr_qual) and all(
            pool.engine.visits.get(c, 0) >= 3
            for c in p0 if (pool.cost[c] * sum(p0[c])) / p0_fabric >= 0.08
        )
        is_long_squeeze = False
        if total_budget >= 180 and all_hunted and cur_visits >= 3 and not compact_unspyr:
            rem_c = max(0.0, remain() - lns_reserve - 1.0)
            unsq_list = [
                c for c in p0
                if c not in squeezed_long and ((pool.cost[c] * sum(p0[c])) / p0_fabric) >= 0.04
            ]
            if r in unsq_list:
                is_long_squeeze = True
                if len(unsq_list) == 1:
                    target_win = int(round(rem_c))
                else:
                    tot_uw = sum(max(0.001, pool.cost[c] - pool.bound(c)) * sum(p0[c]) for c in unsq_list)
                    my_w = max(0.001, pool.cost[r] - pool.bound(r)) * sum(p0[r])
                    w_frac = my_w / max(1e-9, tot_uw)
                    reserve_others = 26 * (len(unsq_list) - 1)
                    max_for_me = max(25, min(115, int(round(rem_c - reserve_others))))
                    target_win = max(25, min(max_for_me, int(round(rem_c * w_frac))))
            else:
                target_win = max(20, min(60, int(round(rem_c))))
        else:
            min_win = 12 if total_budget >= 180 else (10 if total_budget >= 60 else max(4, int(total_budget * 0.20)))
            max_win = 24 if total_budget >= 180 else (35 if total_budget >= 90 else max(min_win, int(total_budget * 0.40)))
            target_win = int(round(total_budget * (0.08 + 0.14 * fabric_share)))
            target_win = max(min_win, min(max_win, target_win))
        avail = int(remain() - lns_reserve - 0.5)
        if avail < 2:
            break
        if avail <= int(target_win * 1.25) and not (is_long_squeeze and len([
            c for c in p0 if c not in squeezed_long and c != r and ((pool.cost[c] * sum(p0[c])) / p0_fabric) >= 0.04
        ]) > 0):
            window = avail
        else:
            window = min(avail, target_win)
        if compact_unspyr:
            cap_u = 14 if total_budget >= 60 else 7
            floor_u = 4 if total_budget >= 60 else 3
            window = min(avail, max(floor_u, min(cap_u, int(round(window * 0.6)))))

        spyr_attempted.add(r)
        gain = pool.direct(r, window, sub_seed)
        if is_long_squeeze and window >= 20:
            squeezed_long.add(r)
        if gain < 0.05:
            stale_visits[r] += 1
        else:
            stale_visits[r] = 0

        if remain() > lns_reserve + 1.2 and (gain > 1.0 or (was_unspyr and gain > 0.2) or iteration % 3 == 0):
            # Never inject un-spyrrowed skyline columns in Phase C once Plan #1
            # already uses spyrrow-verified markers (prevents 5-marker fragmentation).
            want_cols = any(m not in pool.spyrrow_ratios for m in p0)
            plans = refresh_plans(plans, f'ils round {iteration}', gen_columns=want_cols, max_new=6)
            save(plans)
        elif gain >= 0.05:
            plans = remember(plans)
            trace(f'ils round {iteration}', plans)
            save(plans)

    # ------------------------------------------------------------------
    # PHASE D (final ~2-10s): Native C++ LNS (or Python Tail-Rip LNS)
    # + 2D compaction on Plan #1's unique markers
    # ------------------------------------------------------------------
    if has_post and remain() >= 0.9:
        plans = remember(plans)
        p0 = plans[0]
        ranked_m = sorted(
            p0.items(),
            key=lambda kv: max(0.001, pool.cost[kv[0]] - pool.bound(kv[0])) * sum(kv[1]),
            reverse=True,
        )
        n_m = min(4 if total_budget >= 180 else 3, len(ranked_m))
        max_per_m = (9.0 if mode == 'fixed' else 7.5) if (native_engine is not None and total_budget >= 180) else (4.0 if native_engine is not None else 1.8)
        any_lns = False
        for k_idx, (rm, _) in enumerate(ranked_m[:n_m]):
            left = remain() - 0.35
            if left < 0.45:
                break
            b_s = min(max_per_m, left / max(1, n_m - k_idx))
            if pool.tail_finish(rm, budget_s=b_s, seed=(seed + 97 * (k_idx + 1)) % 2000000000) > 0.01:
                any_lns = True
        if any_lns:
            plans = remember(plans)
            trace('tail_lns', plans)

    # Final exact re-pricing & guarantee 3 distinct valid plans from verified pool.
    if remain() > 0.3:
        extra = hybrid.residual_pairs(pool, limit=8)
        _, sc_p, _ = _multi_scale_covers(pool, layers, cover_scales, limit=12)
        plans = remember(optimize() + list(hybrid.pair_plans(extra, pool, layers)) + sc_p)
        plans = remember([hybrid.exchange(p, pool, layers) for p in plans])
    plans = ensure_three(remember(plans))
    trace('final', plans)
    return save(plans, True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='BOLT Wallpaper 2.6 / Multi-Island ILS cutting plan')
    ap.add_argument('input', type=Path)
    ap.add_argument('--out', type=Path)
    ap.add_argument('--mode', choices=['fixed', 'set', 'free'], default='free')
    ap.add_argument('--ratio', help='Single marker, e.g. S=2,M=1,L=1,XL=0')
    for k in ('sets', 'layers'):
        ap.add_argument('--' + k, type=int)
    ap.add_argument('--length', type=float, help='Table length cap in mm')
    ap.add_argument('--seconds', type=float, default=90)
    ap.add_argument('--columns', type=int, default=48)
    ap.add_argument('--seed', type=int, default=42)
    args = vars(ap.parse_args())
    file = args.pop('input')
    data = json.loads(file.read_text(encoding='utf-8-sig'))
    if args['out'] is None:
        args['out'] = Path('runs') / (file.stem + '_' + args['mode'])
    if args['ratio'] is not None:
        mapped = dict(x.split('=') for x in args['ratio'].split(','))
        if not set(mapped) <= set(s for s, v in data['order'].items() if v):
            ap.error('Unknown size')
        args['ratio'] = tuple(int(mapped.get(s, 0)) for s, v in data['order'].items() if v)
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    report = solve(data, **args)
    if 'plans' in report and not report['three_options']:
        log.warning('Fewer than 3 distinct verified options. See report.json.')
    print(args['out'].resolve())
