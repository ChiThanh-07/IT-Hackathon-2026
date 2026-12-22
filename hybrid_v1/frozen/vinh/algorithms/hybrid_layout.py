"""Cải thiện các bố trí NFP và MaxRects bằng cách gom chỗ từ nhiều vùng trống."""

import math
from time import perf_counter

from .maxrects_layout import best_area, best_short_side, pack_maxrects, solve_maxrects, split_free
from .nest_geometry import improve_geometry, layout_shapes
from .nfp_layout import improve_with_nfp
from .quality_layout import fill_empty_strips
from .repack_layout import improve_by_repacking
from solve_layout import GAP, export_layout, piece_box, solve_with_report
from validate_layout import read_problem, validate_layout


def fill_box_gaps(problem, seed, report, *, seconds=1.25):
    if not seed["placements"]:
        return seed, report
    deadline = perf_counter() + seconds
    length, width, pieces = read_problem(problem)
    choices = [tuple(piece_box(piece_id, piece, turn) for turn in (False, True)) for piece_id, piece in pieces.items()]
    choices.sort(key=lambda pair: pair[0].width * pair[0].height, reverse=True)
    narrowest = min(min(pair[0].width, pair[0].height) for pair in choices) + GAP
    free = [(0, 0, length + GAP, width + GAP)]
    for _, _, shape in layout_shapes(pieces, seed["placements"]):
        if not free or perf_counter() >= deadline:
            return seed, report
        x, y, right, top = shape.bounds
        # Dùng cùng khoảng đệm một phía như MaxRects cho cả hộp đã đặt và hộp mới.
        free = [rect for rect in split_free(free, (x, y, right + GAP, top + GAP))
                if min(rect[2] - rect[0], rect[3] - rect[1]) >= narrowest - 1e-8]

    shift_id = max(piece["set_id"] for piece in seed["placements"])
    area = math.fsum(piece.quantity * piece.area for piece in pieces.values())
    ceiling = math.floor(length * width / area + 1e-6) - report["n"]
    best, best_report = seed, report
    for score in (best_short_side, best_area):
        low, high = best_report["n"] - report["n"], ceiling + 1
        while low + 1 < high and perf_counter() < deadline:
            target = (low + high) // 2
            packed = pack_maxrects(length, width, choices, target, score, deadline, free=free)
            if packed is not None:
                moved = export_layout([(piece, set_id + shift_id, x, y) for piece, set_id, x, y in packed], length, False)
                candidate = {"placements": seed["placements"] + moved["placements"]}
                checked = validate_layout(problem, candidate)
                if checked["valid"] and checked["n"] == report["n"] + target:
                    best, best_report = candidate, checked
                    low = target
                    continue
            high = target
    return best, best_report


def improve_hybrid(problem, nfp, rectangles):
    best = max((nfp, rectangles), key=lambda result: result[1]["n"])

    def keep(candidate):
        nonlocal best
        if candidate[1]["valid"] and candidate[1]["n"] > best[1]["n"]:
            best = candidate

    for seed in (nfp, rectangles):
        if seed[1]["n"] == 0:
            continue
        filled = fill_box_gaps(problem, *seed)
        keep(filled)
        keep(fill_empty_strips(problem, *filled))
    keep(improve_geometry(problem, *best))
    keep(improve_by_repacking(problem, *best))
    keep(improve_with_nfp(problem, *best, thorough=True, deadline=perf_counter() + 5))
    keep(fill_box_gaps(problem, *best))
    return best


def solve_hybrid(problem):
    nfp = improve_with_nfp(problem, *solve_with_report(problem))
    rectangles = solve_maxrects(problem)
    return improve_hybrid(problem, nfp, rectangles)
