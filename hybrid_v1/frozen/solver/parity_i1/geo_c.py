"""Compose strip searches and safely compress contact-connected rigid chains."""
import copy
import importlib
import time
from collections import Counter

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon

GAP = 1.0003


def _count(data, items):
    counts = Counter(it['item_id'] for it in items)
    quantities = [int(p['quantity']) for p in data['pieces']]
    n = min((counts[i] // q for i, q in enumerate(quantities)), default=0)
    return n if all(counts[i] == n*q for i, q in enumerate(quantities)) else 0


def _geometry(data, items, api):
    return [Polygon(api.core.transform(data['pieces'][it['item_id']]['vertices'],
                    it['transformation']['rotation'], it['transformation']['translation']))
            for it in items]


def _valid(gs, width, end):
    if not gs:
        return False
    bounds = np.array([g.bounds for g in gs])
    if bounds[:, 1].min() < -1e-7 or bounds[:, 3].max() > width + 1e-7:
        return False
    for i, g in enumerate(gs):
        if time.perf_counter() >= end or not g.is_valid:
            return False
        b = bounds[i]
        ids = np.flatnonzero((bounds[:, 0] < b[2]+GAP) &
                            (bounds[:, 2] > b[0]-GAP) &
                            (bounds[:, 1] < b[3]+GAP) &
                            (bounds[:, 3] > b[1]-GAP))
        for j in ids:
            if j > i and g.distance(gs[j]) < 1.0001-1e-8:
                return False
    return True


def _compress(data, items, deadline, api, log):
    """Advance by distance clearance, absorbing contacted pieces into the chain.

    Clearance is a Lipschitz bound on safe translation, so disconnected pockets
    cannot be skipped, unlike binary searches assuming monotone collision.
    """
    out = copy.deepcopy(items)
    gs = _geometry(data, out, api)
    if not _valid(gs, float(data['W']), deadline):
        return None
    bounds = np.array([g.bounds for g in gs])
    origin = float(bounds[:, 0].min())
    if origin:
        gs = [affinity.translate(g, xoff=-origin) for g in gs]
        bounds[:, [0, 2]] -= origin
        for it in out:
            it['transformation']['translation'][0] -= origin
    log['length_before'] = float(bounds[:, 2].max())
    moves = chains = 0
    for sweep in range(4):
        changed = False
        order = np.argsort(bounds[:, 0])
        if sweep % 2:
            order = order[::-1]
        for root in order:
            if time.perf_counter() >= deadline:
                break
            group = {int(root)}
            for step in range(48):
                if time.perf_counter() >= deadline:
                    break
                active = list(group)
                limit = float(bounds[active, 0].min())
                if limit < 1e-6:
                    break
                blockers = set()
                for i in active:
                    b = bounds[i]
                    # Only obstacles intersecting the swept vertical interval
                    # and reachable within the current leftward movement.
                    ids = np.flatnonzero((bounds[:, 3] >= b[1]-GAP) &
                                         (bounds[:, 1] <= b[3]+GAP) &
                                         (bounds[:, 2] >= b[0]-limit-GAP) &
                                         (bounds[:, 0] <= b[2]+GAP))
                    for j in ids:
                        if int(j) in group:
                            continue
                        # Right-side contacts cannot block a leftward move.
                        if bounds[j, 0] >= b[2]-1e-8:
                            continue
                        clearance = max(0., gs[i].distance(gs[j])-GAP)
                        if clearance < 2e-6:
                            blockers.add(int(j))
                            continue
                        limit = min(limit, clearance)
                if blockers:
                    group.update(blockers)
                    chains += 1
                    continue
                if limit <= 1e-6:
                    break
                for i in active:
                    gs[i] = affinity.translate(gs[i], xoff=-limit)
                    bounds[i, [0, 2]] -= limit
                    out[i]['transformation']['translation'][0] -= limit
                moves += 1
                changed = True
                if bounds[:, 2].max() <= float(data['L'])+1e-7:
                    log.update(chain_moves=moves, chain_merges=chains,
                               length_after=float(bounds[:, 2].max()))
                    return out
        if not changed or time.perf_counter() >= deadline:
            break
    log.update(chain_moves=moves, chain_merges=chains,
               length_after=float(bounds[:, 2].max()))
    return out if bounds[:, 2].max() <= float(data['L'])+1e-7 else None


def search(data, incumbent, deadline, seed, api, log, warm_items=None):
    start = time.perf_counter()
    end = min(deadline, start+10.)
    log.update(ran=True, errors=[], kits=incumbent)
    best = None
    candidates = []
    if warm_items:
        candidates.append(warm_items)
    for name, fraction in [('geo_a', .25), ('geo_b', .60)]:
        if time.perf_counter() >= end:
            break
        sublog = {}
        log[name] = sublog
        try:
            module = importlib.import_module((__package__+'.' if __package__ else '')+name)
            result = module.search(data, incumbent, min(end, start+fraction*(end-start)),
                                   seed, api, sublog)
            if result:
                n = _count(data, result)
                if n > incumbent:
                    best = result
                    incumbent = n
                    log['kits'] = n
                candidates.append(result)
        except Exception as exc:
            log['errors'].append({'source': name, 'error': repr(exc)})
    candidates.sort(key=lambda x: _count(data, x), reverse=True)
    for items in candidates:
        if time.perf_counter() >= end:
            break
        n = _count(data, items)
        if n <= incumbent:
            continue
        try:
            compressed = _compress(data, items, end, api, log)
            if compressed:
                best = compressed
                incumbent = n
                log['kits'] = n
        except Exception as exc:
            log['errors'].append({'source': 'compression', 'error': repr(exc)})
    log['error_count'] = len(log['errors'])
    log['elapsed'] = time.perf_counter()-start
    return best
