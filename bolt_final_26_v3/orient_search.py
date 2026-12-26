"""Orientation search for bundle-one-way ('set') and one-way ('fixed') nesting.

Pure Python + NumPy, zero external dependencies.

Exports:
  - smart_bundle_splits(data, ratio, max_splits=6):
      Shape-aware, deduplicated kit orientation splits for mode == "set",
      returning dicts {(size, sign): [set_ids]} matching bolt._groups semantics.
  - score_one_way_ratio(data, ratio):
      Fast geometric vertical-strip compatibility score in (0, 1] for mode == "fixed".
  - rank_one_way_ratios(data, ratios, return_scores=False):
      Rank candidate ratios best-first for mode == "fixed" by 1D/2D vertical
      height compatibility across fabric width W.
"""
from __future__ import annotations

from numbers import Integral
import numpy as np


def _poly_area(vertices) -> float:
    """Exact simple polygon area via NumPy shoelace formula."""
    pts = np.asarray(vertices, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[0] < 3 or pts.shape[1] != 2:
        return 0.0
    x = pts[:, 0]
    y = pts[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _extract_size_geometry(data):
    """Extract per-size piece dimensions, kit areas, and max piece heights."""
    sizes = tuple(s for s, n in data["order"].items() if n > 0)
    W = float(data["W"])
    pieces_by_size = {s: [] for s in sizes}
    kit_area = {s: 0.0 for s in sizes}
    kit_taper = {s: 0.0 for s in sizes}
    kit_max_dy = {s: 0.0 for s in sizes}
    kit_second_dy = {s: 0.0 for s in sizes}

    for p in data["pieces"]:
        s = p["size"]
        if s not in pieces_by_size:
            continue
        pts = np.asarray(p["vertices"], dtype=np.float64)
        dx = float(pts[:, 0].max() - pts[:, 0].min())
        dy = float(pts[:, 1].max() - pts[:, 1].min())
        area = _poly_area(pts)
        bbox = max(1e-9, dx * dy)
        qty = int(p["quantity"])
        pieces_by_size[s].append((dy, dx, area, qty))
        kit_area[s] += area * qty
        # Non-rectangular taper/concavity mass: pieces with low area/bbox benefit most
        # from antiparallel (0 vs 180 deg) kit pairing in bundle_one_way ('set') mode.
        kit_taper[s] += area * max(0.0, 1.0 - area / bbox) * qty

    for s in sizes:
        all_dys = sorted(
            (dy for dy, _dx, _area, qty in pieces_by_size[s] for _ in range(qty)),
            reverse=True,
        )
        kit_max_dy[s] = all_dys[0] if all_dys else 0.0
        kit_second_dy[s] = all_dys[1] if len(all_dys) > 1 else kit_max_dy[s]

    return sizes, W, pieces_by_size, kit_area, kit_max_dy, kit_second_dy, kit_taper


def _validate_ratio(sizes, ratio):
    if (
        len(sizes) != len(ratio)
        or not all(isinstance(n, Integral) and not isinstance(n, bool) and n >= 0 for n in ratio)
        or sum(ratio) <= 0
    ):
        raise ValueError(f"Invalid marker ratio {ratio!r} for sizes {sizes!r}")
    return tuple(int(n) for n in ratio)


def _canonical_plus_counts(ratio, plus_counts):
    """Canonicalize +1 counts per size under global 180-deg flip (+1 <-> -1).

    For any ratio with sum(ratio) > 0, let `first` be the first index with
    ratio[first] > 0. Because sig[first] + flip_sig[first] == ratio[first] > 0,
    max(sig, flip_sig) guarantees:
      1. Complete invariance under both intra-size kit relabeling and global
         +1 <-> -1 inversion.
      2. canon[first] >= ceil(ratio[first] / 2) >= 1, so set_id 1 (the first
         kit) is always assigned +1 when constructing the kits dict.
    """
    sig = tuple(int(c) for c in plus_counts)
    flip_sig = tuple(int(n - c) for n, c in zip(ratio, sig))
    return sig if sig >= flip_sig else flip_sig


def _counts_to_kits(sizes, ratio, canon_plus):
    """Convert canonical +1 counts per size to bolt._groups dict {(size, sign): [set_ids]}."""
    kits = {}
    sid = 0
    for s, n, n_plus in zip(sizes, ratio, canon_plus):
        if n <= 0:
            continue
        sids = list(range(sid + 1, sid + n + 1))
        sid += n
        if n_plus > 0:
            kits[(s, 1)] = sids[:n_plus]
        if n_plus < n:
            kits[(s, -1)] = sids[n_plus:]
    return kits


def _alternating_split(ratio, key_per_size):
    """Sort individual kits by key_per_size descending and assign alternating +1 / -1."""
    kits = []
    for idx, n in enumerate(ratio):
        for copy_i in range(n):
            kits.append((key_per_size[idx], idx, copy_i))
    kits.sort(key=lambda t: (t[0], t[1], -t[2]), reverse=True)
    plus = [0] * len(ratio)
    for pos, (_k, idx, _ci) in enumerate(kits):
        if pos % 2 == 0:
            plus[idx] += 1
    return tuple(plus)


def _per_size_balanced_split(ratio, areas):
    """Split each size ceil(n/2) vs floor(n/2), balancing odd-count sizes to min |A+ - A-|."""
    base_plus = [n // 2 for n in ratio]
    odd_indices = [i for i, n in enumerate(ratio) if n % 2 == 1]
    if not odd_indices:
        return tuple(base_plus)

    k = len(odd_indices)
    # Exact subset balance for up to 16 odd-count sizes (typical garment order has <= 4).
    if k <= 16:
        odd_areas = [areas[i] for i in odd_indices]
        best_diff = float("inf")
        best_mask = 0
        # Fix first odd size to +1 (bit 0 = 1) by global flip symmetry.
        half_states = 1 << (k - 1)
        for sub in range(half_states):
            mask = 1 | (sub << 1)
            diff = 0.0
            for bit in range(k):
                diff += odd_areas[bit] if (mask & (1 << bit)) else -odd_areas[bit]
            adiff = abs(diff)
            if adiff < best_diff - 1e-9:
                best_diff = adiff
                best_mask = mask
            elif abs(adiff - best_diff) <= 1e-9:
                # Tie-break toward balanced count of +1 vs -1 extras.
                if abs(bin(mask).count("1") - k / 2) < abs(bin(best_mask).count("1") - k / 2):
                    best_mask = mask
        plus = list(base_plus)
        for bit, idx in enumerate(odd_indices):
            if best_mask & (1 << bit):
                plus[idx] += 1
        return tuple(plus)

    # Greedy LPT fallback for huge size counts (> 16 odd sizes).
    plus = list(base_plus)
    diff = 0.0
    for idx in sorted(odd_indices, key=lambda i: areas[i], reverse=True):
        if diff <= 0.0:
            plus[idx] += 1
            diff += areas[idx]
        else:
            diff -= areas[idx]
    return tuple(plus)


def _exact_two_way_partitions(ratio, weights, top_k=3):
    """Find top_k distinct canonical 2-way partitions minimizing |sum(w_+1) - sum(w_-1)|.

    Operates over count vectors c_i in [0, ratio[i]] so state space is
    prod(ratio[i] + 1) instead of 2^sum(ratio). Falls back to sorted greedy LPT
    if the Cartesian space exceeds 50,000 states.
    """
    total_kits = sum(ratio)
    if total_kits <= 1:
        return [tuple(ratio)]

    state_count = 1
    for n in ratio:
        state_count *= (n + 1)
        if state_count > 50000:
            break

    total_w = sum(n * w for n, w in zip(ratio, weights))
    target = 0.5 * total_w

    if state_count <= 50000:
        active = [i for i, n in enumerate(ratio) if n > 0]
        # Build Cartesian combinations over active sizes using NumPy for speed.
        grids = np.meshgrid(*[np.arange(ratio[i] + 1, dtype=np.int32) for i in active], indexing="ij")
        mat = np.stack([g.ravel() for g in grids], axis=1)  # shape (S, m_active)
        w_vec = np.array([weights[i] for i in active], dtype=np.float64)
        w_plus = mat @ w_vec
        imbalance = np.abs(2.0 * w_plus - total_w)
        n_plus_tot = mat.sum(axis=1)
        count_imb = np.abs(2 * n_plus_tot - total_kits)

        # Exclude trivial all-+1 / all--1 partitions from balanced partition ranking.
        non_trivial = (n_plus_tot > 0) & (n_plus_tot < total_kits)
        idxs = np.nonzero(non_trivial)[0]
        if len(idxs) == 0:
            return [tuple(ratio)]

        order = idxs[np.lexsort((count_imb[idxs], imbalance[idxs]))]
        results = []
        seen = set()
        for row_idx in order:
            row = mat[row_idx]
            full = [0] * len(ratio)
            for pos, i in enumerate(active):
                full[i] = int(row[pos])
            canon = _canonical_plus_counts(ratio, full)
            if canon not in seen:
                seen.add(canon)
                results.append(canon)
                if len(results) >= top_k:
                    break
        return results

    # Greedy LPT fallback for very large ratios.
    kits = []
    for idx, n in enumerate(ratio):
        for _ in range(n):
            kits.append((weights[idx], idx))
    kits.sort(key=lambda t: t[0], reverse=True)
    plus = [0] * len(ratio)
    w_p = 0.0
    w_m = 0.0
    for w, idx in kits:
        if w_p <= w_m:
            plus[idx] += 1
            w_p += w
        else:
            w_m += w
    return [_canonical_plus_counts(ratio, plus)]


def _half_block_split(ratio, key_per_size):
    """Assign tallest/largest ceil(N/2) kits to +1 and shortest floor(N/2) kits to -1."""
    kits = []
    for idx, n in enumerate(ratio):
        for copy_i in range(n):
            kits.append((key_per_size[idx], idx, copy_i))
    kits.sort(key=lambda t: (t[0], t[1], -t[2]), reverse=True)
    cut = (len(kits) + 1) // 2
    plus = [0] * len(ratio)
    for _k, idx, _ci in kits[:cut]:
        plus[idx] += 1
    return tuple(plus)


def _size_group_alternating_split(ratio):
    """Keep each size internally parallel while alternating orientation across active sizes."""
    plus = [0] * len(ratio)
    turn = 0
    for idx, n in enumerate(ratio):
        if n > 0:
            if turn % 2 == 0:
                plus[idx] = n
            turn += 1
    return tuple(plus)


def smart_bundle_splits(data, ratio, max_splits=6):
    """Return up to `max_splits` distinct, shape-aware kit orientation splits for `set` mode.

    Each returned item is a dict `{(size, sign): [set_ids]}` matching `bolt._groups`
    semantics, with 1-based set_ids assigned consecutively per active size and
    canonicalized so global +1 <-> -1 flips and intra-size kit relabelings never
    produce duplicates (the first kit always gets sign +1).

    Strategies generated in priority order:
      1. Area-Descending Antiparallel Pairing (largest kits interlock 0 / 180 deg)
      2. Per-Size Balanced Split (ceil(n/2) vs floor(n/2) with optimal odd-size balance)
      3. Area-Balanced Partition (exact 2-way partition minimizing |A_+1 - A_-1|)
      4. Height-Complementary Split (tallest max-dy kits alternate +1 / -1)
      5. All-+1 (0 deg) fallback (always valid in set mode)
      6+. Additional shape-aware splits (tall-vs-short block, height-balanced
          2-way partition, size-group alternating, runner-up area partitions)
          if deduplication leaves room up to `max_splits`.
    """
    if max_splits <= 0:
        return []

    sizes, _W, _pieces, kit_area, kit_max_dy, kit_second_dy, kit_taper = _extract_size_geometry(data)
    ratio = _validate_ratio(sizes, ratio)

    areas = [kit_area[s] for s in sizes]
    tapers = [kit_taper[s] for s in sizes]
    max_dys = [kit_max_dy[s] for s in sizes]
    dy_keys = [(kit_max_dy[s], kit_second_dy[s], kit_area[s]) for s in sizes]

    area_partitions = _exact_two_way_partitions(ratio, areas, top_k=max(3, max_splits))
    taper_partitions = _exact_two_way_partitions(ratio, tapers, top_k=2)
    height_partitions = _exact_two_way_partitions(ratio, max_dys, top_k=2)

    candidates = [
        # 1. Taper-Balanced Antiparallel Partition (interlocks most-tapered kits 0 vs 180)
        taper_partitions[0],
        # 2. Area-Descending Antiparallel Pairing (largest kits interlock 0 / 180 deg)
        _alternating_split(ratio, areas),
        # 3. Per-Size Balanced Split (ceil(n/2) vs floor(n/2) with optimal odd-size balance)
        _per_size_balanced_split(ratio, areas),
        # 4. Area-Balanced Partition (Exact 2-Way Partition)
        area_partitions[0],
        # 5. Height-Complementary Split (max piece dy descending alternating)
        _alternating_split(ratio, dy_keys),
        # 6. All-+1 (0 deg) fallback
        ratio,
        # 7+. Extra distinct shape-aware fallbacks if collisions leave room
        _half_block_split(ratio, dy_keys),
        height_partitions[0],
        _size_group_alternating_split(ratio),
    ]
    candidates.extend(taper_partitions[1:])
    candidates.extend(area_partitions[1:])
    candidates.extend(height_partitions[1:])

    seen = set()
    splits = []
    for raw_plus in candidates:
        canon = _canonical_plus_counts(ratio, raw_plus)
        if canon in seen:
            continue
        seen.add(canon)
        splits.append(_counts_to_kits(sizes, ratio, canon))
        if len(splits) >= max_splits:
            break

    return splits


def _pocket_strip_fill(pieces, W: float) -> float:
    """Fast length-aware 2D vertical-pocket BFD strip fill efficiency in (0, 1].

    Models 0-degree (one-way) strip nesting across fabric width W:
    pieces cannot rotate, so vertical height `dy` is rigid while horizontal
    extent is modeled as an effective footprint blending bbox `dx` and
    true polygon mean width `area / dy`.
    """
    if not pieces:
        return 0.0

    # Each entry: (dy, dx_eff, footprint_area)
    items = []
    for dy, dx, area, qty in pieces:
        if dy <= 1e-9 or dx <= 1e-9 or qty <= 0:
            continue
        dx_eff = 0.5 * (dx + area / dy)
        fp = dy * dx_eff
        for _ in range(qty):
            items.append((dy, dx_eff, fp))

    if not items:
        return 0.0

    items.sort(key=lambda t: (t[0], t[1]), reverse=True)
    min_dy = items[-1][0]
    eps = 1e-7

    # Open residual vertical pockets: list of [rem_y, avail_dx]
    pockets = []
    total_L = 0.0
    total_fp = 0.0

    for dy, dx, fp in items:
        total_fp += fp
        best_idx = -1
        best_key = None

        for j, (rem_y, avail_dx) in enumerate(pockets):
            if rem_y + eps < dy:
                continue
            # Require meaningful horizontal overlap so a long piece doesn't
            # falsely tuck into a tiny sliver pocket.
            if avail_dx < 0.45 * dx:
                continue
            slack_y = rem_y - dy
            if slack_y < 0.0:
                slack_y = 0.0
            overhang = 0.0 if avail_dx >= dx else (dx - avail_dx)
            # Primary: minimal vertical residual slack; secondary: minimal overhang;
            # tertiary: tightest fitting pocket width.
            key = (slack_y, overhang, avail_dx)
            if best_key is None or key < best_key:
                best_key = key
                best_idx = j

        if best_idx >= 0:
            rem_y, avail_dx = pockets.pop(best_idx)
            new_rem_y = rem_y - dy
            if dx <= avail_dx:
                if new_rem_y >= min_dy - eps:
                    pockets.append((new_rem_y, dx))
                rem_dx = avail_dx - dx
                if rem_dx > 1e-5:
                    pockets.append((rem_y, rem_dx))
            else:
                extra_dx = dx - avail_dx
                total_L += extra_dx
                if new_rem_y >= min_dy - eps:
                    pockets.append((new_rem_y, dx))
                # The overhang extends the strip length, opening vertical space
                # above/below the existing band along extra_dx.
                above_y = W - rem_y
                if above_y >= min_dy - eps:
                    pockets.append((above_y, extra_dx))
        else:
            total_L += dx
            rem_y = W - dy
            if rem_y >= min_dy - eps:
                pockets.append((rem_y, dx))

    if total_L <= 1e-9 or W <= 1e-9:
        return 0.0
    return min(1.0, total_fp / (total_L * W))


def _vertical_1d_bfd_fill(pieces, W: float) -> float:
    """1D Best-Fit Decreasing bin-packing fill of major piece heights `dy` into width `W`.

    Measures how cleanly major piece heights (`dy >= 0.18 * W`) pack into vertical
    bins of capacity `W`, weighted by each bin's dominant horizontal span `dx`.
    """
    major = []
    all_p = []
    thresh = 0.18 * W
    for dy, dx, area, qty in pieces:
        if dy <= 1e-9 or dx <= 1e-9 or qty <= 0:
            continue
        dx_eff = 0.5 * (dx + area / dy)
        for _ in range(qty):
            all_p.append((dy, dx_eff))
            if dy >= thresh:
                major.append((dy, dx_eff))

    if not major:
        all_p.sort(key=lambda t: t[0], reverse=True)
        major = all_p[: max(1, (len(all_p) + 1) // 2)]

    if not major:
        return 0.0

    major.sort(key=lambda t: (t[0], t[1]), reverse=True)
    eps = 1e-7
    # Each bin: [used_y, max_dx, sum_dy_dx]
    bins = []
    for dy, dx in major:
        best_j = -1
        best_rem = float("inf")
        for j, (used_y, _mdx, _acc) in enumerate(bins):
            rem = W - used_y - dy
            if rem >= -eps and rem < best_rem:
                best_rem = rem
                best_j = j
        if best_j >= 0:
            b = bins[best_j]
            b[0] += dy
            if dx > b[1]:
                b[1] = dx
            b[2] += dy * dx
        else:
            bins.append([dy, dx, dy * dx])

    # Unweighted 1D height utilization across bins
    unweighted = sum(b[0] for b in bins) / (len(bins) * W)
    # Length-weighted 1D strip utilization (penalizes half-empty bins with long pieces)
    denom_w = sum(b[1] for b in bins) * W
    weighted = sum(b[0] * b[1] for b in bins) / denom_w if denom_w > 1e-9 else unweighted
    return min(1.0, 0.5 * unweighted + 0.5 * weighted)


def _score_ratio_from_cache(sizes, W, pieces_by_size, ratio) -> float:
    ratio = _validate_ratio(sizes, ratio)
    expanded = []
    total_kits = 0
    active_sizes = 0
    for s, n in zip(sizes, ratio):
        if n <= 0:
            continue
        total_kits += n
        active_sizes += 1
        for dy, dx, area, qty in pieces_by_size[s]:
            expanded.append((dy, dx, area, qty * n))

    pocket_eff = _pocket_strip_fill(expanded, W)
    strip_1d_eff = _vertical_1d_bfd_fill(expanded, W)
    # Mild end-cap amortization + multi-size complementarity diversity bonus.
    amort = 1.0 - 1.0 / (total_kits + 2.0)
    mix_div = (active_sizes - 1) / max(1, len(sizes) - 1) if total_kits >= 2 and len(sizes) > 1 else 0.0

    return float(0.55 * pocket_eff + 0.25 * strip_1d_eff + 0.12 * amort + 0.08 * mix_div)


def score_one_way_ratio(data, ratio) -> float:
    """Compute a fast geometric compatibility score in (0, 1] for `mode == 'fixed'`.

    Higher scores indicate tighter 1D/2D vertical strip packing across fabric
    width `W` with smaller wasted vertical residual strips.
    """
    sizes, W, pieces_by_size, _ka, _kmd, _ksd, _kt = _extract_size_geometry(data)
    return _score_ratio_from_cache(sizes, W, pieces_by_size, ratio)


def rank_one_way_ratios(data, ratios, return_scores: bool = False):
    """Rank candidate ratios best-first for `mode == 'fixed'` (one-way, 0 deg).

    Computes a fast vertical strip-fit compatibility score for each candidate
    ratio measuring how well its pieces' vertical heights (`dy`) bin-pack across
    fabric width `W`, favoring complementary multi-size mixes (e.g. S + XL or
    M + L) that minimize wasted vertical residual strips.

    Args:
        data: Problem instance dict with keys `'W'`, `'order'`, `'pieces'`.
        ratios: Iterable of candidate ratio tuples aligned with active sizes.
        return_scores: If True, returns `[(ratio, score), ...]` sorted best-first;
            otherwise returns `[ratio, ...]` sorted best-first.
    """
    ratio_list = [tuple(int(v) for v in r) for r in ratios]
    if not ratio_list:
        return []

    sizes, W, pieces_by_size, _ka, _kmd, _ksd, _kt = _extract_size_geometry(data)
    scored = []
    for r in ratio_list:
        s = _score_ratio_from_cache(sizes, W, pieces_by_size, r)
        scored.append((r, s))

    scored.sort(key=lambda item: (-item[1], item[0]))
    if return_scores:
        return scored
    return [r for r, _s in scored]
