"""Warm global garment compression: release every seam of composed n+1.

All native execution, padding and checker/margin validation use F4 helpers.
No replacement geometry, independent greedy reconstruction or subprocess pool.
"""
import copy
import math
import time
from collections import Counter


def garment(data):
    pieces = data.get('pieces', [])
    if not pieces or any('vertices' not in p for p in pieces):
        return False
    def rectangle(piece):
        v = piece['vertices']
        return len(v) == 4 and len({x for x,y in v}) == len({y for x,y in v}) == 2
    return not all(rectangle(p) for p in pieces)


def compress(data, items, length, target, deadline, seed, folder, api, log, workers=3):
    """Return an exact-count, margin-validated shortened whole-layout block."""
    started = time.perf_counter()
    log.update(entered=False, target=target)
    if not garment(data):
        log['skip'] = 'not_garment'
        return None
    L = float(data['L'])
    if not math.isfinite(float(length)) or L <= 0:
        log['skip'] = 'invalid_length'
        return None
    excess = float(length)/L-1
    log['excess'] = excess
    # Native F4 already has its proven near-fit path; preserve its whole budget.
    if excess <= .01+1e-12 or excess > .06+1e-12:
        log['skip'] = 'near_c3' if excess <= .01+1e-12 else 'excess'
        return None
    expected = Counter({i: target*int(p['quantity']) for i,p in enumerate(data['pieces'])
                        if int(p['quantity']) > 0})
    if target < 1 or not items or Counter(it['item_id'] for it in items) != expected:
        log['skip'] = 'not_exact_target'
        return None
    seconds = min(22., deadline-time.perf_counter()-1.0)
    if seconds < 5.:
        log['skip'] = 'budget'
        return None
    log.update(entered=True, start_length=float(length), seconds=seconds)
    try:
        # Native placed_items contains each physical polygon independently; block
        # membership is deliberately absent, allowing motion across every seam.
        warm = api.st.warm_doc(data, copy.deepcopy(items), target)
        warm['solution']['strip_width'] = max(float(length),
                                                float(warm['solution']['strip_width']))
        seconds = min(seconds, deadline-time.perf_counter()-1.0)
        if seconds < 4.:
            log['skip'] = 'warm_budget'
            return None
        block, reason = api._make_one_block_i1_with_reason(
            data, target, seconds, seed, folder,
            workers=max(1, min(3, int(workers))), warm_doc=warm,
            compress_only=True, use_i1a=False, use_i1b=True)
        log['reason'] = reason
        if time.perf_counter() >= deadline:
            log['discarded_deadline'] = True
            return None
        if block is None:
            return None
        # Helper already validates original polygon geometry and margin.
        # Recheck count and strict improvement before exposing a new warm strip.
        end_length = float(block['length'])
        if (int(block['k']) != target or not math.isfinite(end_length) or
                Counter(it['item_id'] for it in block['items']) != expected or
                end_length >= float(length)-1e-6):
            log['rejected'] = 'not_exact_improvement'
            return None
        log.update(end_length=end_length, improved=True, fit=end_length <= L+1e-6)
        return block
    finally:
        log['elapsed_s'] = round(time.perf_counter()-started, 4)


def apply(source: str) -> str:
    if 'log["world2"]' in source:
        return source
    marker = '                    can_c3, excess_n1 = parity.should_run_c3(len_n1, float(data["L"]))'
    if source.count(marker) != 1:
        raise ValueError('F4 C3 composition anchor missing or ambiguous')
    hook = '''                    # Global warm seam release; keep F4 C3 downstream reserve.
                    world2_log = log["world2"] = dict(target=best_n + 1)
                    try:
                        import world2
                        world2_target = best_n + 1
                        world2_end = min(time.perf_counter() + 23.0, work_deadline - 24.0)
                        world2_block = None
                        if n_n1 == world2_target:
                            world2_block = world2.compress(data, p_n1, len_n1, world2_target,
                                world2_end, seed, folder / "world2", sys.modules[__name__], world2_log, workers)
                        if world2_block is not None:
                            p_n1, len_n1, n_n1, m_n1 = (world2_block["items"], world2_block["length"],
                                world2_target, "world2")
                            if len_n1 <= float(data["L"]) + 1e-6:
                                world2_out = sb.to_output(data, st.warm_doc(data, p_n1, world2_target))
                                world2_log["adopted"] = update_incumbent(world2_out, "world2")
                                pnh_fit = pnh_fit or world2_log["adopted"]
                    except Exception as exc:
                        world2_log["error"] = f"{type(exc).__name__}: {exc}"[:220]
                    rem = work_deadline - time.perf_counter()
'''
    source = source.replace(marker, hook + marker)
    override = '                    n1_ov = (p_n1, len_n1, n_n1, m_n1) if use_gap_b else None'
    if source.count(override) != 1:
        raise ValueError('F4 C3 warm override anchor missing or ambiguous')
    return source.replace(override, override.replace('if use_gap_b else',
                          'if (use_gap_b or m_n1 == "world2") else'))
