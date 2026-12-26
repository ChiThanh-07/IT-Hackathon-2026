"""Fast exact geometric Tail-Rip & Cavity Re-Insertion LNS post-processor."""
from bisect import bisect_right
import random
from time import monotonic

import numpy as np
import shapely as sh

import check
import geometry

PAD = 0.002
IMPROVE_TOL = 0.05
SCAN_K = 140
PIECE_BINS = 48


def _prep_edges(verts):
    """Precompute non-horizontal edges ordered bottom-to-top for exact x-clearance."""
    v0 = verts[:-1] if np.allclose(verts[0], verts[-1]) else verts
    v1 = np.roll(v0, -1, axis=0)
    swap = v0[:, 1] > v1[:, 1]
    p = np.where(swap[:, None], v1, v0)
    q = np.where(swap[:, None], v0, v1)
    keep = q[:, 1] > p[:, 1] + 1e-12
    p, q = p[keep], q[keep]
    slope = (q[:, 0] - p[:, 0]) / (q[:, 1] - p[:, 1])
    return p[:, 0], p[:, 1], q[:, 1], slope


def _edge_scanlines(edge_tuple, ys, dy=0.0):
    """Exact interior horizontal spans (l, r) at each y in ys (even-odd rule)."""
    px, py0, py1, slope = edge_tuple
    lo = py0 + dy
    hi = py1 + dy
    m = (lo[None, :] <= ys[:, None]) & (ys[:, None] < hi[None, :])
    out = {}
    for k in np.flatnonzero(m.any(axis=1)):
        ei = np.flatnonzero(m[k])
        xs = np.sort(px[ei] + (ys[k] - lo[ei]) * slope[ei])
        spans = []
        for idx in range(0, len(xs) - 1, 2):
            a, b = float(xs[idx]), float(xs[idx + 1])
            if b > a + 1e-6:
                spans.append((a, b))
        if spans:
            out[int(k)] = spans
    return out


def _prep_piece_profile(edge_tuple, h):
    """Precompute conservative core (pl, pr) lookup table across PIECE_BINS vertical bins.

    For each bin b covering [b*dh, (b+1)*dh], intersect spans at bin endpoints & midpoint
    so any sample y in that bin strictly contains [pl[b], pr[b]] inside the polygon.
    """
    nb = min(PIECE_BINS, max(4, int(h / 4.0)))
    dh = h / nb
    # Sample 3 points per bin (lo, mid, hi) to take strict inner intersection
    pts = np.empty(3 * nb)
    for b in range(nb):
        pts[3 * b] = (b + 0.05) * dh
        pts[3 * b + 1] = (b + 0.50) * dh
        pts[3 * b + 2] = (b + 0.95) * dh
    sp = _edge_scanlines(edge_tuple, pts)
    pl = np.full(nb, np.inf)
    pr = np.full(nb, -np.inf)
    for b in range(nb):
        s0, s1, s2 = sp.get(3 * b), sp.get(3 * b + 1), sp.get(3 * b + 2)
        if not (s0 and s1 and s2):
            continue
        # Intersect the widest interior span across the 3 samples in this bin
        a0, b0 = max(s0, key=lambda t: t[1] - t[0])
        a1, b1 = max(s1, key=lambda t: t[1] - t[0])
        a2, b2 = max(s2, key=lambda t: t[1] - t[0])
        il = max(a0, a1, a2)
        ir = min(b0, b1, b2)
        if ir > il + 0.5:
            pl[b] = il
            pr[b] = ir
    return nb, 1.0 / dh if dh > 0 else 0.0, pl.tolist(), pr.tolist()


def _build_rows(scan_list, indices, K):
    """Merge precomputed scanline spans of core polygons into disjoint sorted intervals."""
    raw = [[] for _ in range(K)]
    for i in indices:
        for k, sp in scan_list[i].items():
            raw[k].extend(sp)
    rows_l, rows_r = [], []
    for r in raw:
        if not r:
            rows_l.append([])
            rows_r.append([])
            continue
        r.sort()
        ml, mr = [r[0][0]], [r[0][1]]
        for a, b in r[1:]:
            if a <= mr[-1] + 1e-9:
                if b > mr[-1]:
                    mr[-1] = b
            else:
                ml.append(a)
                mr.append(b)
        rows_l.append(ml)
        rows_r.append(mr)
    return rows_l, rows_r


def _add_to_rows(rows_l, rows_r, spans_dict):
    """Insert one placed polygon's scanline spans into sorted disjoint rows."""
    for k, sp in spans_dict.items():
        ml, mr = rows_l[k], rows_r[k]
        if not ml:
            sp_s = sorted(sp)
            rows_l[k] = [a for a, _ in sp_s]
            rows_r[k] = [b for _, b in sp_s]
            continue
        merged = list(zip(ml, mr))
        merged.extend(sp)
        merged.sort()
        nl, nr = [merged[0][0]], [merged[0][1]]
        for a, b in merged[1:]:
            if a <= nr[-1] + 1e-9:
                if b > nr[-1]:
                    nr[-1] = b
            else:
                nl.append(a)
                nr.append(b)
        rows_l[k], rows_r[k] = nl, nr


def _sieve_x(rows_l, rows_r, p_rows, x, x_max):
    """Advance x past interior scanline overlaps (conservative: never skips valid x)."""
    m = len(p_rows)
    if m == 0:
        return x
    j = 0
    ok = 0
    while ok < m and x <= x_max:
        k, pl, pr = p_rows[j]
        mr = rows_r[k]
        if mr:
            ml = rows_l[k]
            idx = bisect_right(mr, x + pl + 1e-3)
            if idx < len(ml) and ml[idx] < x + pr - 1e-3:
                x = mr[idx] - pl
                ok = 0
                continue
        ok += 1
        j += 1
        if j == m:
            j = 0
    return x if x <= x_max else None


def _x_push(edge_q, edge_p, dy, h_p):
    """Exact minimum x so normalized P shifted by (x, dy) clears obstacle Q on the right."""
    qx, qy0, qy1, qs = edge_q
    qm = (qy1 > dy + 1e-12) & (qy0 < dy + h_p - 1e-12)
    if not qm.any():
        return -1e100
    qx, qy0, qy1, qs = qx[qm], qy0[qm], qy1[qm], qs[qm]
    px, py0, py1, ps = edge_p
    uy0 = py0 + dy
    uy1 = py1 + dy
    lo = np.maximum(qy0[:, None], uy0[None, :])
    hi = np.minimum(qy1[:, None], uy1[None, :])
    m = hi > lo + 1e-12
    if not m.any():
        return -1e100
    ii, jj = np.nonzero(m)
    y = np.where(qs[ii] > ps[jj], hi[ii, jj], lo[ii, jj])
    return float(np.max(qx[ii] - px[jj] + qs[ii] * (y - qy0[ii]) - ps[jj] * (y - uy0[jj])))


def _build_p_rows(prof, y, h, ys_list, step_inv):
    """O(K_piece) lookup of conservative core spans of P at height y."""
    nb, inv_dh, pl, pr = prof
    K = len(ys_list)
    s0 = max(0, int(y * step_inv))
    while s0 < K and ys_list[s0] <= y + 1e-4:
        s0 += 1
    y_hi = y + h - 1e-4
    p_rows = []
    k = s0
    while k < K and ys_list[k] < y_hi:
        b = int((ys_list[k] - y) * inv_dh)
        if 0 <= b < nb:
            a, c = pl[b], pr[b]
            if c > a:
                p_rows.append((k, a, c))
        k += 1
    if len(p_rows) > 1:
        p_rows.sort(key=lambda t: t[1] - t[2])
    return p_rows


def _scan_x_at_y(norm_v, ep, prof, h, y, x_start, x_max, ys_list, step_inv,
                 rows_l, rows_r, polys, edges, tree):
    """Find leftmost exact feasible x in [x_start, x_max] at height y."""
    if x_start > x_max:
        return None
    p_rows = _build_p_rows(prof, y, h, ys_list, step_inv)
    x = _sieve_x(rows_l, rows_r, p_rows, x_start, x_max)
    if x is None:
        return None

    v_y = norm_v + np.array([0.0, y])
    for _ in range(250):
        poly = sh.polygons(v_y + np.array([x, 0.0]))
        hits = tree.query(poly, predicate='intersects')
        if len(hits) == 0:
            return x
        x_next = x
        real_hit = False
        for j in hits:
            d = _x_push(edges[j], ep, y, h)
            if d + PAD > x + 1e-7:
                real_hit = True
                if d + PAD > x_next:
                    x_next = d + PAD
            else:
                q_poly = polys[j]
                ov = sh.intersection(poly, q_poly)
                if sh.area(ov) > 1e-10 or sh.covers(q_poly, poly) or sh.covers(poly, q_poly):
                    real_hit = True
                    ob = ov.bounds
                    step = max(0.5, (ob[2] - ob[0]) + PAD) if ob else 1.0
                    if x + step > x_next:
                        x_next = x + step
        if not real_hit:
            if x + PAD <= x_max:
                p2 = sh.polygons(v_y + np.array([x + PAD, 0.0]))
                if len(tree.query(p2, predicate='intersects')) == 0:
                    return x + PAD
            return x
        x = _sieve_x(rows_l, rows_r, p_rows, x_next, x_max)
        if x is None:
            return None
    return None


def _dedup_ys(vals, y_max, min_gap, limit):
    clipped = sorted(v for v in vals if 0.0 <= v <= y_max)
    out = []
    last = -1e9
    for v in clipped:
        if v - last >= min_gap:
            out.append(v)
            last = v
            if len(out) >= limit:
                break
    return out


def _find_best_pose(spec_by_angle, angles, W, cur_L, L_cap, ys_list, step_inv,
                    rows_l, rows_r, polys, edges, bounds, tree, deadline, y_bias=0):
    """Exact leftmost-feasible cavity scan across grid, touching ledges, and micro-slides."""
    best = None  # (new_L, score_x, tie_y, x, y, angle)
    best_x = float('inf')

    order_x0 = np.argsort(bounds[:, 0]) if len(bounds) else np.empty(0, dtype=int)
    bx0, by0, bx1, by1 = (
        (bounds[:, 0], bounds[:, 1], bounds[:, 2], bounds[:, 3])
        if len(bounds)
        else (np.empty(0),) * 4
    )

    for angle in angles:
        if monotonic() > deadline:
            break
        norm_v, ep, prof, w, h, _, _ = spec_by_angle[angle]
        if h > W + 1e-6 or w > L_cap:
            continue
        x_max = L_cap - w
        if x_max < 0.0:
            continue
        y_max = max(0.0, W - h)

        def consider(x, y):
            nonlocal best, best_x
            new_L = cur_L if x + w <= cur_L else x + w
            if y_bias == 1:
                tie = y
            elif y_bias == -1:
                tie = y_max - y
            else:
                tie = min(y, y_max - y)
            key = (new_L, x, tie)
            if best is None or key < best[:3]:
                best = (new_L, x, tie, x, y, angle)
                best_x = x

        # Phase 1: Full-strip sweep on uniform grid + tail touching y-levels
        grid_n = 32 if y_max > 1.0 else 1
        y_cands = list(np.linspace(0.0, y_max, grid_n))
        if len(bounds):
            tail_idx = np.flatnonzero(bx1 >= 0.72 * cur_L)
            touch = []
            for j in tail_idx:
                touch.extend((by1[j] + PAD, by0[j] - h - PAD, by0[j], by1[j] - h))
            y_cands.extend(_dedup_ys(touch, y_max, max(2.0, W / 260.0), 30))
        y_cands = _dedup_ys(y_cands, y_max, 0.5, 70)
        if y_max > 0.0 and (not y_cands or y_max - y_cands[-1] > 1e-6):
            y_cands.append(y_max)

        for y in y_cands:
            scan_max = min(x_max, best_x - 1e-4)
            if scan_max < 0.0:
                break
            x = _scan_x_at_y(
                norm_v, ep, prof, h, y, 0.0, scan_max, ys_list, step_inv,
                rows_l, rows_r, polys, edges, tree
            )
            if x is not None:
                consider(x, y)

        # Phase 2: Fast interior cavity-ledge probe sorted left-to-right
        if h <= 0.65 * W and (best is None or best_x > 0.15 * cur_L):
            for j in order_x0:
                cur_lim = min(x_max, best_x - 1e-4)
                x_lo = max(0.0, float(bx0[j]) - w)
                if x_lo > cur_lim:
                    break
                x_hi = min(cur_lim, float(bx1[j]) + 25.0)
                if x_lo > x_hi:
                    continue
                for y_try in (float(by1[j]) + PAD, float(by0[j]) - h - PAD):
                    if 0.0 <= y_try <= y_max:
                        x = _scan_x_at_y(
                            norm_v, ep, prof, h, y_try, x_lo, x_hi, ys_list, step_inv,
                            rows_l, rows_r, polys, edges, tree
                        )
                        if x is not None:
                            consider(x, y_try)
                            x_hi = min(x_hi, best_x - 1e-4)
                            if x_lo > x_hi:
                                break

        # Phase 3: Local y micro-slide refinement around best placement if near frontier
        if best is not None and best[5] == angle and best_x + w > cur_L - 80.0 and y_max > 1.0:
            anchor_y = best[4]
            x_lo = max(0.0, best_x - max(w, 250.0))
            for dy in (-28.0, -14.0, -7.0, -3.0, -1.0, 1.0, 3.0, 7.0, 14.0, 28.0):
                y_try = min(y_max, max(0.0, anchor_y + dy))
                scan_max = min(x_max, best_x - 1e-4)
                if x_lo > scan_max:
                    break
                x = _scan_x_at_y(
                    norm_v, ep, prof, h, y_try, x_lo, scan_max, ys_list, step_inv,
                    rows_l, rows_r, polys, edges, tree
                )
                if x is not None:
                    consider(x, y_try)

    if best is None:
        return None
    return best[3], best[4], best[5]


def _piece_angle_bits(placed_verts, template_verts, mode):
    """Match check.py bitmask: 1 = 0 deg, 2 = 180 deg, 3 = both."""
    bits = 1 if check._fits(placed_verts - template_verts) else 0
    if mode != 'fixed' and check._fits(placed_verts + template_verts):
        bits |= 2
    return bits


def tail_rip_improve(data, layout, ratio, mode, sets=None, length=None, budget_s=1.5):
    """Exact geometric Tail-Rip & Cavity Re-Insertion LNS post-processor.

    Returns (best_layout, best_L). Never mutates input layout or returns invalid geometry.
    """
    if not layout or len(layout) < 2 or budget_s <= 0:
        L = max((x for p in layout for x, _ in p['vertices']), default=0.0) if layout else 0.0
        return layout, float(L)

    t0 = monotonic()
    deadline = t0 + float(budget_s)
    W = float(data['W'])
    ys = (np.arange(SCAN_K) + 0.5) * (W / SCAN_K)
    ys_list = ys.tolist()
    step_inv = SCAN_K / W
    checker = check.MarkerChecker(data)

    try:
        best_L = float(checker.validate_marker(layout, ratio, mode, sets, length))
    except ValueError:
        L = max(x for p in layout for x, _ in p['vertices'])
        return layout, float(L)
    best_layout = list(layout)

    def try_accept(cand):
        nonlocal best_layout, best_L
        accepted = False
        for trial in (cand, geometry.compact(cand)):
            try:
                val = float(checker.validate_marker(trial, ratio, mode, sets, length))
            except ValueError:
                continue
            if val < best_L - IMPROVE_TOL:
                best_L = val
                best_layout = trial
                accepted = True
        return accepted

    # Quick baseline horizontal compaction check
    try_accept(best_layout)

    # Precompute template geometry + conservative scanline lookup table for pieces in layout
    used_keys = {(p['size'], p['piece_id']) for p in best_layout}
    spec_cache = {}
    for key in used_keys:
        tmpl = checker.templates[key]
        by_ang = {}
        for ang, sign in ((0, 1.0), (180, -1.0)):
            base = tmpl * sign
            mn = base.min(axis=0)
            mx = base.max(axis=0)
            norm_v = base - mn
            w = float(mx[0] - mn[0])
            h = float(mx[1] - mn[1])
            ep = _prep_edges(norm_v)
            prof = _prep_piece_profile(ep, h)
            by_ang[ang] = (norm_v, ep, prof, w, h, base, mn)
        spec_cache[key] = by_ang

    n = len(best_layout)
    rng = random.Random(42)

    def analyze(cur):
        polys, edges, scans, bounds, areas, bits = [], [], [], np.empty((n, 4)), np.empty(n), []
        for i, p in enumerate(cur):
            arr = np.asarray(p['vertices'], float)
            poly = sh.Polygon(arr)
            sh.prepare(poly)
            ed = _prep_edges(arr)
            polys.append(poly)
            edges.append(ed)
            scans.append(_edge_scanlines(ed, ys))
            bounds[i] = poly.bounds
            areas[i] = poly.area
            bits.append(_piece_angle_bits(arr, checker.templates[p['size'], p['piece_id']], mode))
        return polys, edges, scans, bounds, areas, bits

    def reinsert_pass(extracted, polys, edges, scans, bounds, areas, bits):
        ext_set = set(extracted)
        core_idx = [i for i in range(n) if i not in ext_set]
        if not core_idx:
            return False

        core_polys_0 = [polys[i] for i in core_idx]
        core_edges_0 = [edges[i] for i in core_idx]
        core_bounds_0 = bounds[core_idx]
        core_L_0 = float(core_bounds_0[:, 2].max())
        base_rl, base_rr = _build_rows(scans, core_idx, SCAN_K)

        core_set_bits = {}
        if mode == 'set':
            for i in core_idx:
                sid = best_layout[i]['set_id']
                core_set_bits[sid] = core_set_bits.get(sid, 3) & bits[i]

        # Diverse orderings + wall bias (0=nearest wall, 1=bottom-left, -1=top-left)
        orderings = [
            (sorted(extracted, key=lambda i: -areas[i]), 0),                                       # largest-first
            (sorted(extracted, key=lambda i: (-(bounds[i, 3] - bounds[i, 1]), -areas[i])), 1),     # tallest-first BL
            (sorted(extracted, key=lambda i: -bounds[i, 2]), -1),                                  # rightmost-first TL
            (sorted(extracted, key=lambda i: (-(bounds[i, 2] - bounds[i, 0]), -areas[i])), 0),     # widest-first
            (sorted(extracted, key=lambda i: areas[i]), 0),                                        # smallest-first
        ]
        if len(extracted) > 2:
            shuf = list(extracted)
            rng.shuffle(shuf)
            orderings.append((shuf, rng.choice((-1, 0, 1))))

        seen_orders = set()
        for seq, y_bias in orderings:
            if monotonic() > deadline:
                return False
            t_seq = (tuple(seq), y_bias)
            if t_seq in seen_orders:
                continue
            seen_orders.add(t_seq)

            L_cap = best_L - IMPROVE_TOL
            if length is not None:
                L_cap = min(L_cap, float(length))
            if core_L_0 >= L_cap:
                return False

            cur_polys = list(core_polys_0)
            cur_edges = list(core_edges_0)
            cur_bounds = core_bounds_0.copy()
            cur_rl = [list(r) for r in base_rl]
            cur_rr = [list(r) for r in base_rr]
            cur_L = core_L_0
            tree = sh.STRtree(cur_polys)
            set_bits = dict(core_set_bits) if mode == 'set' else None
            placed = {}
            ok = True

            for idx in seq:
                if monotonic() > deadline:
                    ok = False
                    break
                p = best_layout[idx]
                key = (p['size'], p['piece_id'])
                specs = spec_cache[key]
                if mode == 'fixed':
                    angles = (0,)
                elif mode == 'set':
                    sb = set_bits.get(p['set_id'], 3)
                    angles = (0, 180) if sb == 3 else ((0,) if (sb & 1) else (180,))
                else:
                    angles = (0, 180)

                pose = _find_best_pose(
                    specs, angles, W, cur_L, L_cap, ys_list, step_inv, cur_rl, cur_rr,
                    cur_polys, cur_edges, cur_bounds, tree, deadline, y_bias=y_bias
                )
                if pose is None:
                    ok = False
                    break
                x, y, ang = pose
                _, _, _, w, h, base, mn = specs[ang]
                verts = (base + np.array([x - mn[0], y - mn[1]])).round(9)
                poly = sh.Polygon(verts)
                sh.prepare(poly)
                ed = _prep_edges(verts)
                placed[idx] = verts.tolist()

                cur_polys.append(poly)
                cur_edges.append(ed)
                _add_to_rows(cur_rl, cur_rr, _edge_scanlines(ed, ys))
                cur_bounds = np.vstack((cur_bounds, np.array([[x, y, x + w, y + h]])))
                tree = sh.STRtree(cur_polys)
                if x + w > cur_L:
                    cur_L = x + w
                if mode == 'set':
                    sid = p['set_id']
                    bit = _piece_angle_bits(verts, checker.templates[key], mode)
                    set_bits[sid] = set_bits.get(sid, 3) & bit

            if ok and cur_L < best_L - IMPROVE_TOL:
                cand = [
                    dict(best_layout[i], vertices=placed[i]) if i in placed else best_layout[i]
                    for i in range(n)
                ]
                if try_accept(cand):
                    return True
        return False

    stale_passes = 0
    while monotonic() < deadline and stale_passes < 20:
        polys, edges, scans, bounds, areas, bits = analyze(best_layout)
        total_area = float(areas.sum())
        by_right = [int(i) for i in np.argsort(-bounds[:, 2])]
        tail14 = [i for i in by_right if bounds[i, 2] >= 0.86 * best_L]
        tiny_right = [
            i for i in by_right
            if bounds[i, 0] > 0.40 * best_L and areas[i] < 0.02 * total_area
        ]

        if stale_passes == 0:
            rip_plans = []
            # Laser rips starting from single rightmost piece up to 10 tail pieces
            for k in (1, 2, 4, 6, 9):
                if k < n:
                    rip_plans.append(by_right[:k])
            # Tail + tiny right-half fillers to open cavities
            for k, nf in ((2, 3), (5, 3), (min(10, max(6, len(tail14))), 4), (min(14, max(8, len(tail14))), 4)):
                base_r = by_right[:min(k, n - 1)]
                r_set = set(base_r)
                fillers = [i for i in tiny_right if i not in r_set][:nf]
                r = base_r + fillers
                if len(r) < n:
                    rip_plans.append(r)
            # Blocking-neighbor rip around the top-3 rightmost pieces
            top3 = by_right[:min(3, n - 1)]
            t_set = set(top3)
            blockers = []
            for t in top3:
                tx0, ty0, _, ty1 = bounds[t]
                for j in by_right:
                    if j in t_set:
                        continue
                    if bounds[j, 2] >= tx0 - 180.0 and bounds[j, 0] <= tx0 + 25.0:
                        if bounds[j, 3] > ty0 and bounds[j, 1] < ty1:
                            blockers.append(j)
                            t_set.add(j)
                            if len(blockers) >= 5:
                                break
                if len(blockers) >= 5:
                    break
            if blockers and len(top3) + len(blockers) < n:
                rip_plans.append(top3 + blockers)
        else:
            # Randomized LNS perturbations combining rightmost piece + tail subset + fillers
            rip_plans = []
            for _ in range(6):
                k = rng.randint(2, min(14, n - 1))
                pool = tail14 if len(tail14) >= k else by_right[:min(max(k + 6, 14), n - 1)]
                must = [by_right[0]]
                rest = [i for i in pool if i != must[0]]
                picked = must + rng.sample(rest, min(k - 1, len(rest)))
                p_set = set(picked)
                rem_tiny = [i for i in tiny_right if i not in p_set]
                nf = rng.randint(0, min(4, len(rem_tiny)))
                if nf:
                    picked.extend(rng.sample(rem_tiny, nf))
                if len(picked) < n:
                    rip_plans.append(picked)

        improved = False
        seen_rips = set()
        for rip in rip_plans:
            if monotonic() > deadline:
                break
            key = frozenset(rip)
            if key in seen_rips:
                continue
            seen_rips.add(key)
            if reinsert_pass(rip, polys, edges, scans, bounds, areas, bits):
                improved = True
                stale_passes = 0
                break
        if not improved:
            stale_passes += 1

    return best_layout, best_L
