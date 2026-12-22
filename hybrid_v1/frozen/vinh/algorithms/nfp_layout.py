"""Xếp rập bằng vùng cấm trong không gian tịnh tiến (No-Fit Polygon)."""

import math
from dataclasses import dataclass
from itertools import product
from time import perf_counter

from shapely import LineString, MultiPoint, Point, Polygon, box, constrained_delaunay_triangles, get_coordinates, union_all
from shapely.affinity import translate
from shapely.errors import GEOSException

from solve_layout import PieceBox, export_layout
from validate_layout import EPSILON, read_problem, validate_layout


SEARCH_LIMIT = 6.0
QUADRANT_SEGMENTS = 8
GAP = 1.00001
ARC_FACTOR = 1 / math.cos(math.pi / (4 * QUADRANT_SEGMENTS))


@dataclass(eq=False)
class Variant:
    piece: PieceBox
    convex_parts: list


def nfp_variants(piece_id, piece):
    if piece.radius:
        diameter = piece.radius * 2
        shape = PieceBox(piece_id, piece.quantity, piece.area, piece.radius, (), diameter, diameter)
        return [Variant(shape, [[(piece.radius, piece.radius)]])]

    variants = []
    vertices = piece.vertices
    for _ in range(4):
        xs, ys = zip(*vertices)
        left, bottom = min(xs), min(ys)
        normalized = tuple((x - left, y - bottom) for x, y in vertices)
        polygon = Polygon(normalized)
        hull = polygon.convex_hull
        if not any(polygon.equals(Polygon(variant.piece.vertices)) for variant in variants):
            convex = [hull] if polygon.equals(hull) else constrained_delaunay_triangles(polygon).geoms
            parts = [list(part.exterior.coords)[:-1] for part in convex]
            shape = PieceBox(piece_id, piece.quantity, piece.area, 0, normalized, max(xs) - left, max(ys) - bottom)
            variants.append(Variant(shape, parts))
        vertices = [(-y, x) for x, y in vertices]
    return variants


def forbidden_region(fixed, moving):
    """Minkowski A + (-B), cộng khe và bán kính nếu có hình tròn."""
    fixed_parts, moving_parts = fixed.convex_parts, moving.convex_parts
    # Cặp rập quá phức tạp dùng bao lồi làm cận ngoài để hạn chế chi phí.
    if len(fixed_parts) * len(moving_parts) > 512:
        if len(fixed_parts) > 1:
            fixed_parts = [list(Polygon(fixed.piece.vertices).convex_hull.exterior.coords)[:-1]]
        if len(moving_parts) > 1:
            moving_parts = [list(Polygon(moving.piece.vertices).convex_hull.exterior.coords)[:-1]]
    sums = [
        MultiPoint([(ax - bx, ay - by) for (ax, ay), (bx, by) in product(a, b)]).convex_hull
        for a, b in product(fixed_parts, moving_parts)
    ]
    radius = GAP + fixed.piece.radius + moving.piece.radius
    # GEOS nội tiếp các cung tròn; tăng bán kính để vùng cấm vẫn bao phủ đủ khe.
    safe_radius = radius * ARC_FACTOR
    return union_all(sums).buffer(safe_radius, quad_segs=QUADRANT_SEGMENTS)


def first_free(variant, occupied, length, width, start_x, cache, translated, deadline):
    piece = variant.piece
    right, top = length - piece.width, width - piece.height
    if right < start_x or top < 0:
        return None
    span = max(piece.width, 8.0)
    left = start_x
    while left <= right and perf_counter() < deadline:
        end = min(right, left + span)
        if left == end and top == 0:
            region = Point(left, 0)
        elif left == end or top == 0:
            region = LineString([(left, 0), (end, top)])
        else:
            region = box(left, 0, end, top)
        obstacles = []
        for index, (fixed, x, y) in enumerate(occupied):
            radii = piece.radius + fixed.piece.radius
            margin = GAP * ARC_FACTOR + radii * (ARC_FACTOR - 1)
            if x > end + piece.width + margin or x + fixed.piece.width + margin < left:
                continue
            key = fixed, variant
            if key not in cache:
                if perf_counter() >= deadline:
                    return None
                cache[key] = forbidden_region(*key)
            obstacle = cache[key]
            x0, y0, x1, y1 = obstacle.bounds
            if x + x0 <= end and x + x1 >= left and y + y0 <= top and y + y1 >= 0:
                location_key = index, variant
                if location_key not in translated:
                    translated[location_key] = translate(obstacle, xoff=x, yoff=y)
                obstacles.append(translated[location_key])
        free = region.difference(union_all(obstacles)) if obstacles else region
        if not free.is_empty:
            x, y = min(get_coordinates(free), key=lambda xy: (round(float(xy[0]), 8), xy[1]))
            return float(x), float(y)
        if end == right:
            break
        left = end
        span *= 2
    return None


def pack_nfp(length, width, ordered, target, cache, deadline, adaptive):
    occupied, packed = [], []
    translated = {}
    for variants in ordered:
        fitting = [variant for variant in variants if variant.piece.width <= length and variant.piece.height <= width]
        if not fitting:
            return None
        if not adaptive:
            fitting = fitting[:1]
        start_x = 0.0
        quantity = fitting[0].piece.quantity
        for copy in range(target * quantity):
            best = None
            for variant in fitting:
                max_x = length if best is None else min(length, best[0] + variant.piece.width + EPSILON)
                position = first_free(variant, occupied, max_x, width, start_x, cache, translated, deadline)
                if position is not None and (best is None or position < best[:2]):
                    best = *position, variant
            if best is None:
                return None
            x, y, variant = best
            start_x = x
            packed.append((variant.piece, copy // quantity + 1, x, y))
            occupied.append((variant, x, y))
    return packed


def improve_with_nfp(problem, seed, seed_report, *, thorough=False, deadline=None, on_improvement=None):
    length, width, pieces = read_problem(problem)
    set_area = math.fsum(piece.quantity * piece.area for piece in pieces.values())
    upper_bound = math.floor(length * width / set_area + EPSILON)
    if seed_report["n"] >= upper_bound:
        return seed, seed_report

    if deadline is None:
        deadline = math.inf if thorough else perf_counter() + SEARCH_LIMIT
    try:
        variants = [nfp_variants(piece_id, piece) for piece_id, piece in pieces.items()]
    except GEOSException:
        return seed, seed_report
    by_area = sorted(variants, key=lambda choices: choices[0].piece.area, reverse=True)
    by_height = sorted(variants, key=lambda choices: choices[0].piece.height, reverse=True)
    sideways = [sorted(choices, key=lambda variant: variant.piece.height, reverse=True) for choices in by_area]
    strategies = [(by_area, False, False), (sideways, False, False), (by_height, False, False), (by_area, True, False)]
    if thorough:
        strategies += [(by_area, False, True), (sideways, False, True), (by_area, True, True)]
    best, report = seed, seed_report
    cache = {}
    for index, (ordered, adaptive, columns) in enumerate(strategies):
        now = perf_counter()
        if now >= deadline or report["n"] >= upper_bound:
            break
        slice_end = now + (deadline - now) / (len(strategies) - index)
        span, depth = (width, length) if columns else (length, width)
        anchor = report["n"]
        jump = 1
        failed_target = None
        while perf_counter() < slice_end and report["n"] < upper_bound:
            if failed_target is None:
                target = min(anchor + jump, upper_bound)
            else:
                if failed_target - report["n"] <= 1:
                    break
                target = (report["n"] + failed_target) // 2
            try:
                packed = pack_nfp(span, depth, ordered, target, cache, slice_end, adaptive)
            except GEOSException:
                break
            if packed is None:
                failed_target = target
                continue
            candidate = export_layout(packed, length, columns)
            checked = validate_layout(problem, candidate)
            if checked["valid"] and checked["n"] == target:
                best, report = candidate, checked
                if on_improvement is not None:
                    on_improvement((best, report))
                jump *= 2
            else:
                failed_target = target
    return best, report
