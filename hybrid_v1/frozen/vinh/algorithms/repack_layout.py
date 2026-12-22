"""Thêm bộ kế tiếp bằng cách gỡ và đặt lại một nhóm nhỏ các mảnh chắn."""

from collections import Counter
from itertools import islice
from time import perf_counter

from .nest_geometry import find_position, layout_shapes, occupied_shape, position_candidates, shape_options
from solve_layout import export_layout
from validate_layout import read_problem, validate_layout


SEARCH_LIMIT = 4.0
MAX_BLOCKERS = 4


def place_queue(length, width, queue, occupied, placed, deadline):
    """Trả số mảnh đã đặt liên tiếp từ đầu hàng đợi."""
    for index, (choices, set_id) in enumerate(queue):
        found = find_position(length, width, choices, occupied, deadline)
        if found is None:
            return index
        piece, x, y, entry = found
        placed.extend(export_layout([(piece, set_id, x, y)], length, False)["placements"])
        occupied.append(entry)
    return len(queue)


def repack_blocked(length, width, queue, occupied, placed, options, deadline):
    choices, set_id = queue[0]
    proposals = []
    seen = Counter()
    # Dành phần lớn thời gian còn lại để thử đặt lại các mảnh đã gỡ.
    now = perf_counter()
    scan_deadline = now + max(0, deadline - now) * 0.30
    areas = [options[placement["piece_id"]][0][0].area for placement in placed]
    for move in islice(position_candidates(length, width, choices, occupied, scan_deadline), 2400):
        blockers = tuple(sorted(move[-1]))
        if not 1 <= len(blockers) <= MAX_BLOCKERS or seen[blockers] >= 3:
            continue
        seen[blockers] += 1
        proposals.append(((len(blockers), sum(areas[i] for i in blockers)), move))

    for _, (piece, x, y, geometry, blockers) in sorted(proposals, key=lambda entry: entry[0])[:36]:
        if perf_counter() >= deadline:
            break
        removed = set(blockers)
        trial = [placement for i, placement in enumerate(placed) if i not in removed]
        nearby = [entry for i, entry in enumerate(occupied) if i not in removed]
        trial.extend(export_layout([(piece, set_id, x, y)], length, False)["placements"])
        nearby.append(occupied_shape(geometry, piece.radius))

        pending = [(options[placed[i]["piece_id"]], placed[i]["set_id"]) for i in blockers]
        pending.extend(queue[1:])
        pending.sort(key=lambda item: item[0][0][0].area, reverse=True)
        if place_queue(length, width, pending, nearby, trial, deadline) == len(pending):
            yield {"placements": trial}


def improve_by_repacking(problem, seed, seed_report):
    length, width, pieces = read_problem(problem)
    options = shape_options(pieces)
    types = sorted(options.values(), key=lambda choices: choices[0][0].area, reverse=True)
    set_pieces = [choices for choices in types for _ in range(choices[0][0].quantity)]
    set_area = sum(piece.quantity * piece.area for piece in pieces.values())
    deadline = perf_counter() + SEARCH_LIMIT
    best, report = seed, seed_report
    while perf_counter() < deadline and (report["n"] + 1) * set_area <= length * width + 1e-6:
        new_id = max((placement["set_id"] for placement in best["placements"]), default=0) + 1
        placed = list(best["placements"])
        occupied = layout_shapes(pieces, placed)
        queue = [(choices, new_id) for choices in set_pieces]
        now = perf_counter()
        direct_deadline = now + (deadline - now) * 0.35
        placed_count = place_queue(length, width, queue, occupied, placed, direct_deadline)
        if placed_count == len(queue):
            candidates = ({"placements": placed},)
        else:
            candidates = repack_blocked(length, width, queue[placed_count:], occupied, placed, options, deadline)
        for candidate in candidates:
            checked = validate_layout(problem, candidate)
            if checked["valid"] and checked["n"] == report["n"] + 1:
                best, report = candidate, checked
                break
        else:
            break
    return best, report
