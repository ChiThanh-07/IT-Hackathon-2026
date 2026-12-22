"""Xếp hộp bao bằng MaxRects, duy trì các hình chữ nhật trống cực đại."""

import math
from time import perf_counter

from solve_layout import GAP, export_layout, piece_box
from validate_layout import read_problem, validate_layout


def split_free(free, placed):
    px, py, pr, pt = placed
    fragments = set()
    for x, y, right, top in free:
        if px >= right or pr <= x or py >= top or pt <= y:
            fragments.add((x, y, right, top))
            continue
        if x < px:
            fragments.add((x, y, px, top))
        if pr < right:
            fragments.add((pr, y, right, top))
        if y < py:
            fragments.add((x, y, right, py))
        if pt < top:
            fragments.add((x, pt, right, top))

    maximal = []
    for rect in sorted(fragments, key=lambda r: (-(r[2] - r[0]) * (r[3] - r[1]), r)):
        x, y, right, top = rect
        if not any(a <= x and b <= y and c >= right and d >= top for a, b, c, d in maximal):
            maximal.append(rect)
    return maximal


def best_short_side(w, h, pw, ph):
    return min(w - pw, h - ph), max(w - pw, h - ph)


def best_area(w, h, pw, ph):
    return w * h - pw * ph, min(w - pw, h - ph)


def pack_maxrects(length, width, ordered, target, score, deadline, interleave=False, *, free=None):
    if free is None:
        free = [(0.0, 0.0, length + GAP, width + GAP)]
    placements = []
    if interleave:
        tasks = ((variants, set_id) for set_id in range(1, target + 1) for variants in ordered
                 for _ in range(variants[0].quantity))
    else:
        tasks = ((variants, copy // variants[0].quantity + 1) for variants in ordered
                 for copy in range(target * variants[0].quantity))
    for variants, set_id in tasks:
        if perf_counter() >= deadline:
            return None
        rank, selected = None, None
        for x, y, right, top in free:
            w, h = right - x, top - y
            for piece in variants:
                pw, ph = piece.width + GAP, piece.height + GAP
                if pw > w + 1e-8 or ph > h + 1e-8:
                    continue
                candidate = (*score(w, h, pw, ph), y, x)
                if rank is None or candidate < rank:
                    rank, selected = candidate, (piece, x, y, min(x + pw, right), min(y + ph, top))
        if selected is None:
            return None
        piece, x, y, right, top = selected
        placements.append((piece, set_id, x, y))
        free = split_free(free, (x, y, right, top))
    return placements


def solve_maxrects(problem, *, seconds=6.0):
    deadline = perf_counter() + seconds
    length, width, pieces = read_problem(problem)
    variants = []
    for piece_id, piece in pieces.items():
        first = piece_box(piece_id, piece, False)
        turned = piece_box(piece_id, piece, True)
        choices = (first, turned) if first.width != first.height else (first,)
        fitting = tuple(p for p in choices if p.width <= length and p.height <= width)
        if not fitting:
            return {"placements": []}, validate_layout(problem, {"placements": []})
        variants.append(fitting)
    variants.sort(key=lambda group: group[0].width * group[0].height, reverse=True)
    area = math.fsum(group[0].quantity * (group[0].width + GAP) * (group[0].height + GAP) for group in variants)
    ceiling = math.floor(math.nextafter((length + GAP) * (width + GAP) / area, math.inf))
    best = {"placements": []}
    report = validate_layout(problem, best)
    scores = [best_short_side, best_area]
    plans = [(score, interleave) for interleave in (False, True) for score in scores]
    for index, (score, interleave) in enumerate(plans):
        now = perf_counter()
        if now >= deadline or report["n"] == ceiling:
            break
        end = now + (deadline - now) / (len(plans) - index)
        low, high = report["n"], ceiling + 1
        while high - low > 1 and perf_counter() < end:
            target = (low + high) // 2
            packed = pack_maxrects(length, width, variants, target, score, end, interleave)
            if packed is not None:
                candidate = export_layout(packed, length, False)
                checked = validate_layout(problem, candidate)
                if checked["valid"] and checked["n"] == target:
                    best, report = candidate, checked
                    low = target
                    continue
            high = target
    return best, report
