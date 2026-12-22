"""Thử bổ sung bộ rập bằng khoảng cách Euclid trên đường biên thật."""

import math
from time import perf_counter

from shapely import Point, Polygon, STRtree, box, dwithin
from shapely.affinity import translate

from solve_layout import export_layout, piece_box
from validate_layout import EPSILON, read_problem, validate_layout


GAP = 1.0
SEARCH_LIMIT = 2.0


def occupied_shape(geometry, radius):
    x0, y0, x1, y1 = geometry.bounds
    return geometry, radius, box(x0 - radius, y0 - radius, x1 + radius, y1 + radius)


def candidate_positions(length, width, piece, occupied):
    right, top = length - piece.width, width - piece.height
    if right < 0 or top < 0:
        return []
    candidates = {(0, 0), (right, 0), (0, top), (right, top)}
    for geometry, radius, bounds in occupied:
        x0, y0, x1, y1 = bounds.bounds
        for x in (x0 - piece.width - GAP, x0, x1 - piece.width, x1 + GAP):
            for y in (y0 - piece.height - GAP, y0, y1 - piece.height, y1 + GAP, 0, top):
                candidates.add((x, y))
        for y in (y0 - piece.height - GAP, y0, y1 - piece.height, y1 + GAP):
            candidates.add((0, y))
            candidates.add((right, y))

        # Các điểm trong hộp của mảnh lõm cho phép thử vùng hõm.
        if radius == 0 and geometry.area < bounds.area * 0.995:
            for row in range(1, 6):
                y = y0 + (y1 - y0) * row / 6 - piece.height / 2
                for column in range(1, 6):
                    x = x0 + (x1 - x0) * column / 6 - piece.width / 2
                    candidates.add((x, y))

    return sorted(
        ((x, y) for x, y in candidates if 0 <= x <= right and 0 <= y <= top),
        key=lambda point: (point[1], point[0]),
    )


def position_candidates(length, width, choices, occupied, deadline):
    tree = STRtree([entry[2] for entry in occupied])
    geometries = [entry[0] for entry in occupied]
    radii = [entry[1] for entry in occupied]
    for piece, base_shape in choices:
        candidates = candidate_positions(length, width, piece, occupied)
        for x, y in candidates:
            if perf_counter() >= deadline:
                return
            nearby = tree.query(box(x - GAP, y - GAP, x + piece.width + GAP, y + piece.height + GAP))
            geometry = translate(base_shape, xoff=x, yoff=y)
            blockers = tuple(
                int(index)
                for index in nearby
                if dwithin(geometry, geometries[index], GAP - EPSILON / 2 + piece.radius + radii[index])
            )
            yield piece, x, y, geometry, blockers


def find_position(length, width, choices, occupied, deadline):
    for piece, x, y, geometry, blockers in position_candidates(length, width, choices, occupied, deadline):
        if not blockers:
            return piece, x, y, occupied_shape(geometry, piece.radius)
    return None


def shape_options(pieces):
    options = {}
    for piece_id, piece in pieces.items():
        choices = []
        for turn in ((False,) if piece.radius else (False, True)):
            variant = piece_box(piece_id, piece, turn)
            geometry = Point(piece.radius, piece.radius) if piece.radius else Polygon(variant.vertices)
            choices.append((variant, geometry))
        options[piece_id] = choices
    return options


def layout_shapes(pieces, placements):
    occupied = []
    for placement in placements:
        piece = pieces[placement["piece_id"]]
        shape = Point(placement["center"]) if piece.radius else Polygon(placement["vertices"])
        occupied.append(occupied_shape(shape, piece.radius))
    return occupied


def improve_geometry(problem, seed, seed_report):
    """Giữ bố trí đã kiểm tra nếu các vị trí thử chưa thêm được trọn một bộ."""
    deadline = perf_counter() + SEARCH_LIMIT
    length, width, pieces = read_problem(problem)
    set_area = math.fsum(piece.area * piece.quantity for piece in pieces.values())
    upper_bound = math.floor(length * width / set_area + EPSILON)
    if seed_report["n"] >= upper_bound:
        return seed, seed_report

    options = sorted(shape_options(pieces).values(), key=lambda choices: choices[0][0].width * choices[0][0].height, reverse=True)
    set_pieces = [choices for choices in options for _ in range(choices[0][0].quantity)]

    best, best_report = seed, seed_report
    starts = [(seed["placements"], seed_report["n"] + 1)]
    if seed["placements"]:
        starts.append(([], 1))
    for initial, first_set in starts:
        if perf_counter() >= deadline:
            break
        placements = list(initial)
        occupied = layout_shapes(pieces, placements)

        for set_id in range(first_set, upper_bound + 1):
            pending = []
            for choices in set_pieces:
                found = find_position(length, width, choices, occupied, deadline)
                if found is None:
                    break
                piece, x, y, entry = found
                pending.append((piece, set_id, x, y))
                occupied.append(entry)
            else:
                placements.extend(export_layout(pending, length, False)["placements"])
                continue
            break

        if len(placements) > len(best["placements"]):
            candidate = {"placements": placements}
            report = validate_layout(problem, candidate)
            if report["valid"]:
                best, best_report = candidate, report
        if best_report["n"] == upper_bound:
            break
    return best, best_report
