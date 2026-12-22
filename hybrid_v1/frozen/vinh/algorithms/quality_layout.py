"""Ưu tiên số bộ hợp lệ, thử thêm dải trống và các lượt NFP mở rộng."""

import math

from .maxrects_layout import solve_maxrects
from .nest_geometry import improve_geometry, layout_shapes
from .nfp_layout import improve_with_nfp
from .repack_layout import improve_by_repacking
from solve_layout import GAP, solve_with_report
from validate_layout import read_problem, validate_layout


def empty_strips(length, width, occupied, axis):
    """Tìm các dải trống chạy hết chiều ngang hoặc dọc tấm vải."""
    limit = (length, width)[axis]
    bounds = [shape.bounds for _, _, shape in occupied]
    intervals = sorted((border[axis], border[axis + 2]) for border in bounds)
    strips = []
    edge = 0.0
    for index, (start, end) in enumerate(intervals):
        left, right = edge + (GAP if index else 0), start - GAP
        if right - left >= 1:
            strips.append((left, math.floor(right - left)))
        edge = max(edge, end)
    left = edge + (GAP if intervals else 0)
    if limit - left >= 1:
        strips.append((left, math.floor(limit - left)))
    return strips


def fill_empty_strips(problem, solution, report):
    if not solution["placements"]:
        return solution, report
    length, width, pieces = read_problem(problem)
    occupied = layout_shapes(pieces, solution["placements"])
    best, best_report = solution, report
    for axis in (0, 1):
        placements = list(solution["placements"])
        shift_id = max(piece["set_id"] for piece in placements)
        for start, size in empty_strips(length, width, occupied, axis):
            subproblem = {**problem, ("L", "W")[axis]: size}
            patch, patch_report = solve_with_report(subproblem)
            for piece in patch["placements"]:
                moved = {**piece, "set_id": piece["set_id"] + shift_id}
                points = piece["vertices"] if "vertices" in piece else [piece["center"]]
                shifted = [point.copy() for point in points]
                for point in shifted:
                    point[axis] = round(point[axis] + start, 9)
                if "vertices" in piece:
                    moved["vertices"] = shifted
                else:
                    moved["center"] = shifted[0]
                placements.append(moved)
            shift_id += patch_report["n"]
        if len(placements) > len(best["placements"]):
            candidate = {"placements": placements}
            checked = validate_layout(problem, candidate)
            if checked["valid"] and checked["n"] > best_report["n"]:
                best, best_report = candidate, checked
    return best, best_report


def optimize_quality(problem, candidates=None):
    if candidates is None:
        shelf = solve_with_report(problem)
        geometry = improve_geometry(problem, *shelf)
        repacked = improve_by_repacking(problem, *geometry)
        nfp = improve_with_nfp(problem, *shelf)
        candidates = [shelf, geometry, repacked, nfp, solve_maxrects(problem)]

    best, report = max(candidates, key=lambda result: result[1]["n"])
    for solution, checked in candidates:
        filled, filled_report = fill_empty_strips(problem, solution, checked)
        if filled_report["n"] > report["n"]:
            best, report = filled, filled_report

    improved, improved_report = improve_with_nfp(problem, best, report, thorough=True)
    if improved_report["n"] > report["n"]:
        best, report = fill_empty_strips(problem, improved, improved_report)
    return improve_by_repacking(problem, best, report)
