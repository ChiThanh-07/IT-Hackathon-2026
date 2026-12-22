"""Tìm thêm bộ bằng bộ xếp dải Sparrow và kiểm tra lại theo đề."""

import math
from collections import Counter
from dataclasses import replace
from time import perf_counter

import spyrrow
from shapely import Polygon

from .nest_geometry import layout_shapes, shape_options
from .repack_layout import place_queue
from validate_layout import EPSILON, read_problem, validate_layout


def export_sparrow(placed, pieces):
    counts = Counter()
    raw = []
    left, bottom = math.inf, math.inf
    for item in placed:
        piece = pieces[item.id]
        if item.reflected:
            return None
        t = math.radians(item.rotation)
        c, s = math.cos(t), math.sin(t)
        x, y = item.translation
        placement = {"piece_id": item.id, "set_id": counts[item.id] // piece.quantity + 1}
        counts[item.id] += 1
        if piece.radius:
            placement["center"] = [x, y]
            left, bottom = min(left, x-piece.radius), min(bottom, y-piece.radius)
        else:
            positions = [[x + vx*c - vy*s, y + vx*s + vy*c] for vx, vy in piece.vertices]
            placement["vertices"] = positions
            left = min(left, min(p[0] for p in positions))
            bottom = min(bottom, min(p[1] for p in positions))
        raw.append(placement)
    for placement in raw:
        points = placement["vertices"] if "vertices" in placement else [placement["center"]]
        for point in points:
            point[0], point[1] = round(point[0]-left, 9), round(point[1]-bottom, 9)
    return {"placements":raw}


def improve_sparrow(problem, seed, report, *, deadline, on_improvement=None, deep=False):
    length, width, pieces = read_problem(problem)
    ceiling = math.floor(length*width / math.fsum(p.area*p.quantity for p in pieces.values()) + EPSILON)
    best = seed
    attempts = 0
    upper = ceiling + 1
    while report["n"] + 1 < upper and deadline - perf_counter() >= 2 and (not deep or attempts < 9):
        target = report["n"] + 1
        if attempts and attempts % 3 == 0:
            target = min(target + 1, upper - 1)
        orientations = [0, 90, 180, 270] if attempts % 4 < 2 else list(range(0, 360, 45))
        if deep and attempts % 3 == 2:
            orientations = None
        counters = (12, 18, 24) if deep else (8, 11, 14, 9)
        seconds = counters[attempts % len(counters)]
        if math.isfinite(deadline):
            seconds = min(seconds, int(deadline - perf_counter()) - 1)
        if seconds < 1:
            break
        instance = _strip_instance(pieces, target, width - 0.02, dict.fromkeys(pieces, orientations))
        config = spyrrow.StripPackingConfig(total_computation_time=seconds, min_items_separation=1.035,
                                            num_workers=1, seed=attempts + (101 if deep else 13), early_termination=False)
        try:
            result = instance.solve(config)
        except (ValueError, RuntimeError):
            attempts += 1
            continue
        attempts += 1
        if result.width > length + 0.1:
            continue
        solution = export_sparrow(result.placed_items, pieces)
        if solution is None:
            continue
        checked = validate_layout(problem, solution)
        if checked["valid"] and checked["n"] == target:
            best, report = solution, checked
            if on_improvement is not None:
                on_improvement((best, report))
            if not deep:
                break
    return best, report


def _strip_instance(pieces, target, width, orientations):
    items = []
    for piece_id, piece in pieces.items():
        if piece.radius:
            radius = piece.radius / math.cos(math.pi / 32)
            contour = [(radius * math.cos(i * math.tau / 32), radius * math.sin(i * math.tau / 32)) for i in range(32)]
        else:
            contour = piece.vertices
        angles = [0] if piece.radius else orientations[piece_id]
        items.append(spyrrow.Item(piece_id, contour, piece.quantity * target, angles))
    return spyrrow.StripPackingInstance("hackathon", width, items)


def right_edge(placement, pieces):
    piece = pieces[placement["piece_id"]]
    if piece.radius:
        return placement["center"][0] + piece.radius
    return max(x for x, _ in placement["vertices"])


def clipped_sparrow(result, pieces, length, fabric_width, columns, target, deadline):
    exported = export_sparrow(result.placed_items, pieces)
    if exported is None:
        return None

    span = fabric_width if columns else length
    offset = 0.0
    if deadline is not None and getattr(result, "width", span) > span:
        bounds = []
        for placement in exported["placements"]:
            piece = pieces[placement["piece_id"]]
            left = placement["center"][0] - piece.radius if piece.radius else min(x for x, _ in placement["vertices"])
            bounds.append((left, right_edge(placement, pieces), piece.area))
        excess = max(right for _, right, _ in bounds) - span
        if 0 < excess <= span / 8:
            cuts = {0.0, excess} | {left for left, _, _ in bounds if 0 < left < excess}

            def cost(cut):
                dropped = [area for left, right, area in bounds if left < cut or right > cut + span + EPSILON / 2]
                return len(dropped), sum(dropped)

            offset = min(cuts, key=cost)
    by_type = {piece_id: [] for piece_id in pieces}
    for placement in exported["placements"]:
        if right_edge(placement, pieces) > offset + span + EPSILON / 2:
            continue
        if offset:
            piece = pieces[placement["piece_id"]]
            points = placement["vertices"] if not piece.radius else [placement["center"]]
            if min(point[0] for point in points) - piece.radius < offset:
                continue
            for point in points:
                point[0] = round(point[0] - offset, 9)
        by_type[placement["piece_id"]].append(placement)

    count = min(len(group) // pieces[piece_id].quantity for piece_id, group in by_type.items())
    missing = sum(max(0, target * pieces[key].quantity - len(group)) for key, group in by_type.items())
    repair = deadline is not None and 0 < missing <= 4
    placements = []
    queue = []
    options = shape_options(pieces) if repair else {}
    for piece_id, group in by_type.items():
        quantity = pieces[piece_id].quantity
        limit = target * quantity if repair else count * quantity
        for index, placement in enumerate(group[:limit]):
            placement["set_id"] = index // quantity + 1
            if columns:
                points = placement["vertices"] if "vertices" in placement else [placement["center"]]
                for point in points:
                    point[0], point[1] = round(length - point[1], 9), point[0]
            placements.append(placement)
        if repair:
            queue.extend((options[piece_id], index // quantity + 1) for index in range(len(group), limit))
    if queue:
        complete = [placement for placement in placements if placement["set_id"] <= count]
        queue.sort(key=lambda entry: entry[0][0][0].area, reverse=True)
        occupied = layout_shapes(pieces, placements)
        if place_queue(length, fabric_width, queue, occupied, placements,
                       min(deadline, perf_counter() + 0.8)) != len(queue):
            placements = complete
    return {"placements": placements}


def aligned_orientations(pieces):
    """Góc vuông và góc vuông lệch theo hình chữ nhật bao nhỏ nhất của từng đa giác; hình tròn không cần góc."""
    aligned = {}
    for piece_id, piece in pieces.items():
        if piece.radius:
            continue
        corners = Polygon(piece.vertices).minimum_rotated_rectangle.exterior.coords
        dx, dy = corners[1][0] - corners[0][0], corners[1][1] - corners[0][1]
        offset = (45 - math.degrees(math.atan2(dy, dx))) % 90 - 45
        aligned[piece_id] = sorted({(angle + shift) % 360 for angle in range(0, 360, 90) for shift in (0, offset)})
    return aligned


def search_strip(problem, count, ceiling, deadline, keep, *, known_count=lambda: 0):
    length, width, pieces = read_problem(problem)
    plans = [(False, 90), (False, 45), (True, 90), (False, 0),
             (False, None), (True, 45), (True, 0), (False, 15)]
    aligned = aligned_orientations(pieces)
    trials = []
    attempt = 0
    set_size = sum(piece.quantity for piece in pieces.values())
    while count < ceiling:
        if known_count() > count:
            count = known_count()
            trials.clear()
        if count >= ceiling:
            return
        remaining = int(deadline - perf_counter()) - 1
        if remaining < 2:
            return
        # Compare equally sized targets before spending longer on the closest strip.
        nearby = [trial for trial in trials if trial[1] == count + 1]
        if nearby and (len(nearby) >= 3 or remaining < 10) and attempt % 3 != 1:
            trial = min(nearby, key=lambda trial: trial[0])
            _, target, columns, instance, initial = trial
            seconds = min(remaining, 20)
            trials.remove(trial)
        else:
            columns, angle = plans[attempt % len(plans)]
            target = count + 1
            seconds = min(remaining, 11)
            if angle == 0:
                orientations = aligned
            else:
                orientations = dict.fromkeys(pieces, None if angle is None else list(range(0, 360, angle)))
            instance = _strip_instance(pieces, target, (length if columns else width) - 0.01, orientations)
            initial = None
        compression = max(1, seconds * (3 if initial else 1) // 4)
        config = spyrrow.StripPackingConfig(
            total_computation_time=None, exploration_time=seconds - compression, compression_time=compression,
            min_items_separation=1.022, poly_simpl_tolerance=0.001,
            num_workers=1, seed=102 + attempt, early_termination=False,
        )
        attempt += 1
        try:
            result = instance.solve(config, initial_solution=initial)
        except (ValueError, RuntimeError):
            continue
        solution = clipped_sparrow(result, pieces, length, width, columns, count + 1,
                                   min(deadline - 1, perf_counter() + 0.8))
        if solution is not None and len(solution["placements"]) // set_size > count:
            report = validate_layout(problem, solution)
            if report["valid"]:
                count = report["n"]
                trials.clear()
                keep((solution, report))
                continue
        if initial is None:
            span = width if columns else length
            trials.append((result.width / span, target, columns, instance, result))


def tile_strips(problem, count, deadline, keep):
    length, width, pieces = read_problem(problem)
    ceiling = int(length * width / sum(piece.area * piece.quantity for piece in pieces.values()) + EPSILON)
    patterns = {0: (0.0, [])}
    for attempt, fraction in enumerate((0.5, 0.34, 0.25, 0.45, 0.58, 0.5)):
        seconds = min(13, int(deadline - perf_counter()) - 1)
        if seconds < 2 or count == ceiling:
            break
        size = max(1, round((count + 1) * fraction))
        angles = [0, 90, 180, 270] if attempt < 4 else list(range(0, 360, 45))
        instance = _strip_instance(pieces, size, width - 0.01, dict.fromkeys(pieces, angles))
        config = spyrrow.StripPackingConfig(total_computation_time=seconds, min_items_separation=1.025,
                                            num_workers=1, seed=217 + attempt, early_termination=False)
        try:
            result = instance.solve(config)
        except (ValueError, RuntimeError):
            continue
        exported = export_sparrow(result.placed_items, pieces)
        if exported is None:
            continue
        extent = max(right_edge(placement, pieces) for placement in exported["placements"])
        if not validate_layout({**problem, "L": math.ceil(extent)}, exported)["valid"]:
            continue
        span = extent + 1.015
        # Keep the shortest concatenation for each attainable number of complete sets.
        for total in range(size, ceiling + 1):
            previous = patterns.get(total - size)
            if previous and previous[0] + span <= length + 1.015 and previous[0] + span < patterns.get(total, (math.inf, []))[0]:
                patterns[total] = previous[0] + span, previous[1] + [(size, previous[0], exported)]
        for total in range(ceiling, count, -1):
            used, tiles = patterns.get(total, (math.inf, []))
            if used - 1.015 > length:
                continue
            solution = combine_tiles(tiles)
            report = validate_layout(problem, solution)
            if report["valid"]:
                count = report["n"]
                keep((solution, report))
                break
    return count


def combine_tiles(tiles):
    placements = []
    set_offset = 0
    for size, offset, tile in tiles:
        for placement in tile["placements"]:
            moved = {**placement, "set_id": placement["set_id"] + set_offset}
            if "center" in placement:
                x, y = placement["center"]
                moved["center"] = [round(x + offset, 9), y]
            else:
                moved["vertices"] = [[round(x + offset, 9), y] for x, y in placement["vertices"]]
            placements.append(moved)
        set_offset += size
    return {"placements": placements}


def repack_tail(problem, incumbent, deadline, keep):
    length, width, pieces = read_problem(problem)
    seed, score = incumbent
    target = score["n"] + 1
    placements = seed["placements"]
    edges = sorted(((right_edge(p, pieces), p) for p in placements), key=lambda entry: entry[0])
    if not edges:
        return
    area = sum(piece.area * piece.quantity for piece in pieces.values())
    for attempt, fraction in enumerate((0.67, 0.47, 0.80, 0.57, 0.36, 0.72)):
        seconds = min(9, int(deadline - perf_counter()) - 1)
        if seconds < 2:
            break
        cut = edges[round((len(edges) - 1) * fraction)][0] + 1.015
        prefix = [placement for edge, placement in edges if edge <= cut - 1.015 + EPSILON / 2]
        counts = Counter(placement["piece_id"] for placement in prefix)
        if target * area - sum(pieces[piece_id].area * n for piece_id, n in counts.items()) > (length - cut) * width:
            continue
        tail_pieces = {piece_id: replace(piece, quantity=target * piece.quantity - counts[piece_id])
                       for piece_id, piece in pieces.items()}
        angles = list(range(0, 360, 90 if attempt < 3 else 45))
        instance = _strip_instance(tail_pieces, 1, width - 0.01, dict.fromkeys(pieces, angles))
        config = spyrrow.StripPackingConfig(total_computation_time=seconds, min_items_separation=1.025,
                                            num_workers=1, seed=81 + attempt, early_termination=False)
        try:
            result = instance.solve(config)
        except (ValueError, RuntimeError):
            continue
        tail = export_sparrow(result.placed_items, pieces)
        if tail is None or max(right_edge(p, pieces) for p in tail["placements"]) + cut > length:
            continue
        shifted = combine_tiles([(0, cut, tail)])["placements"]
        labels = Counter()
        merged = []
        for placement in prefix + shifted:
            piece_id = placement["piece_id"]
            merged.append({**placement, "set_id": labels[piece_id] // pieces[piece_id].quantity + 1})
            labels[piece_id] += 1
        solution = {"placements": merged}
        checked = validate_layout(problem, solution)
        if checked["valid"] and checked["n"] == target:
            keep((solution, checked))
            return


def pack_sparrow_fast(problem, target, width, seconds, seed, *, columns, rotation_step, compress=False,
                      wider_search=False, deadline=None):
    length, fabric_width, pieces = read_problem(problem)
    items = []
    for piece_id, piece in pieces.items():
        if piece.radius:
            radius = piece.radius / math.cos(math.pi / 32)
            contour = [(radius * math.cos(i * math.tau / 32), radius * math.sin(i * math.tau / 32)) for i in range(32)]
        else:
            contour = piece.vertices
        orientations = [0] if piece.radius else None
        step = None if piece.radius else rotation_step
        if wider_search and step is not None:
            orientations, step = list(range(0, 360, step)), None
        items.append(spyrrow.Item(piece_id, contour, piece.quantity * target, orientations, rotation_step=step))
    instance = spyrrow.StripPackingInstance("hackathon", width - (0.005 if wider_search else 0.02), items)
    fast_options = {} if compress else {"max_conseq_failed_attempts": 3, "iter_no_imprv_limit": 55,
                                        "strike_limit": 2, "n_container_samples": 28, "n_focussed_samples": 15}
    time_config = {"total_computation_time": seconds}
    if wider_search:
        time_config = {"total_computation_time": None, "exploration_time": 16, "compression_time": 8}
    config = spyrrow.StripPackingConfig(min_items_separation=1.025 if wider_search else 1.035,
                                        num_workers=2 if wider_search else 1, seed=seed,
                                        early_termination=not compress, **time_config, **fast_options)
    try:
        result = instance.solve(config)
    except (ValueError, RuntimeError):
        return None
    return clipped_sparrow(result, pieces, length, fabric_width, columns, target, deadline)
