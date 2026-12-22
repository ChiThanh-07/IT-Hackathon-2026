"""Xếp rập trên lưới bằng mặt nạ tương quan, rồi kiểm tra trên hình học gốc."""

import math
import random
from dataclasses import dataclass
from time import perf_counter

import numpy as np
from scipy.signal import fftconvolve
from shapely import Point, Polygon, intersects_xy

from solve_layout import PieceBox, export_layout
from validate_layout import read_problem, validate_layout


@dataclass(eq=False)
class RasterPiece:
    piece: PieceBox
    mask: np.ndarray
    pad: int


def raster_pieces(pieces, step, turns, *, aligned=False):
    pad = 2
    margin = (step / math.sqrt(2) + 0.50001) / math.cos(math.pi / 32)
    groups = []
    for piece_id, piece in pieces.items():
        variants = []
        angles = (0,) if piece.radius else turns
        if aligned and not piece.radius:
            rectangle = Polygon(piece.vertices).minimum_rotated_rectangle
            if rectangle.geom_type == "Polygon":
                a, b = list(rectangle.exterior.coords)[:2]
                shift = (45 - math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))) % 90 - 45
                angles = tuple(angle + shift for angle in turns)
        for angle in angles:
            if piece.radius:
                diameter = 2 * piece.radius
                variant = PieceBox(piece_id, piece.quantity, piece.area, piece.radius, (), diameter, diameter)
                shape = Point(piece.radius, piece.radius).buffer(piece.radius + margin, quad_segs=8)
            else:
                theta = math.radians(angle)
                c, s = round(math.cos(theta), 15), round(math.sin(theta), 15)
                rotated = [(x*c - y*s, x*s + y*c) for x, y in piece.vertices]
                xs, ys = zip(*rotated)
                left, bottom = min(xs), min(ys)
                vertices = tuple((x-left, y-bottom) for x, y in rotated)
                variant = PieceBox(piece_id, piece.quantity, piece.area, 0, vertices, max(xs)-left, max(ys)-bottom)
                shape = Polygon(vertices).buffer(margin, quad_segs=8)
            x = step * np.arange(-pad, math.ceil(variant.width/step) + pad + 1)
            y = step * np.arange(-pad, math.ceil(variant.height/step) + pad + 1)
            mask = intersects_xy(shape, x[:, None], y[None, :])
            if any(variant.width == old.piece.width and variant.height == old.piece.height and np.array_equal(mask, old.mask) for old in variants):
                continue
            variants.append(RasterPiece(variant, mask.astype(np.float32), pad))
        groups.append(variants)
    return groups


def paint(blocked, fixed, moving, x, y, cache):
    key = fixed, moving
    if key not in cache:
        cache[key] = fftconvolve(fixed.mask, moving.mask[::-1, ::-1]) > 0.5
    mask = cache[key]
    x0 = x - moving.mask.shape[0] + 1
    y0 = y - moving.mask.shape[1] + 1
    l, r = max(x0, 0), min(x0 + mask.shape[0], blocked.shape[0])
    b, t = max(y0, 0), min(y0 + mask.shape[1], blocked.shape[1])
    if l < r and b < t:
        blocked[l:r, b:t] |= mask[l-x0:r-x0, b-y0:t-y0]


def pack_raster(length, width, groups, step, target, cache, deadline, batches=1, width_bias=0):
    occupied, placements = [], []
    for batch, group in ((batch, group) for batch in range(batches) for group in groups):
        grids = {}
        for variant in group:
            x_size = 1 + math.floor((length - variant.piece.width + 1e-8) / step)
            y_size = 1 + math.floor((width - variant.piece.height + 1e-8) / step)
            if min(x_size, y_size) <= 0:
                continue
            grid = np.zeros((x_size, y_size), dtype=bool)
            for fixed, x, y in occupied:
                if perf_counter() >= deadline:
                    return None
                paint(grid, fixed, variant, x, y, cache)
            grids[variant] = grid
        quantity = group[0].piece.quantity
        x_start = 0
        frontiers = dict.fromkeys(grids, 0) if width_bias else {}
        for copy in range(quantity * (target * batch // batches), quantity * (target * (batch + 1) // batches)):
            if perf_counter() >= deadline:
                return None
            best = None
            best_score = math.inf, math.inf
            for variant, grid in grids.items():
                start = frontiers[variant] if width_bias else x_start
                penalty = width_bias * variant.piece.width / step if width_bias else 0
                if best is None:
                    x_end = grid.shape[0]
                elif width_bias:
                    x_end = math.floor(best_score[0] - penalty) + 1
                else:
                    x_end = best[0] + 1
                if x_end <= start:
                    continue
                window = grid[start:x_end]
                if window.size:
                    index = int(np.argmin(window))
                    if not window.flat[index]:
                        dx, y = divmod(index, grid.shape[1])
                        if width_bias:
                            frontiers[variant] = dx + start
                        score = (dx + start + penalty, y)
                        if score < best_score:
                            best = dx + start, y, variant
                            best_score = score
                    elif width_bias:
                        frontiers[variant] = min(x_end, grid.shape[0])
            if best is None:
                return None
            x, y, fixed = best
            if not width_bias:
                x_start = x
            placements.append((fixed.piece, copy // quantity + 1, x * step, y * step))
            occupied.append((fixed, x, y))
            for moving, grid in grids.items():
                paint(grid, fixed, moving, x, y, cache)
    return placements


def improve_raster(problem, seed, report, *, deadline, on_improvement=None, deep=False, multi_order=False):
    length, width, pieces = read_problem(problem)
    area = math.fsum(p.quantity*p.area for p in pieces.values())
    ceiling = math.floor(length*width/area + 1e-6)
    cell = max(1, min(length, width) / 750, math.sqrt(length * width / 3_000_000))
    best = seed
    plans = [(2.0, (0, 180), False), (2.0, (90, 270), False), (1.0, (0, 180), False),
             (1.0, (90, 270), False), (1.0, (0, 90, 180, 270), True),
             (1.0, (0, 90, 180, 270), False), (1.0, (0, 45, 90, 135, 180, 225, 270, 315), False)]
    if deep:
        quarter_turns = (0, 90, 180, 270)
        eighth_turns = tuple(range(0, 360, 45))
        plans = [(factor, turns, columns) for factor in (0.7, 0.5)
                 for turns in (quarter_turns, eighth_turns) for columns in (False, True)]
    if multi_order:
        turns = (0, 90, 180, 270)
        eighth_turns = tuple(range(0, 360, 45))
        plans = [(1.0, turns, False), (1.0, turns, True), (0.78, turns, False),
                 (1.0, eighth_turns, False), (0.78, turns, True), (1.0, eighth_turns, True)]
    rng = random.Random(328)
    for index, (factor, turns, columns) in enumerate(plans):
        if report["n"] >= ceiling or perf_counter() >= deadline:
            break
        step = factor * cell
        groups = raster_pieces(pieces, step, turns, aligned=multi_order and index % 3 == 2)
        groups.sort(key=lambda group: group[0].piece.area, reverse=True)
        cache = {}
        span, depth = (width, length) if columns else (length, width)
        if multi_order:
            for order, batches, width_bias in raster_orders(groups, rng):
                while report["n"] < ceiling and perf_counter() < deadline:
                    target = report["n"] + 1
                    packed = pack_raster(span, depth, order, step, target, cache, deadline, batches, width_bias)
                    if packed is None:
                        break
                    solution = export_layout(packed, length, columns)
                    checked = validate_layout(problem, solution)
                    if not checked["valid"]:
                        break
                    best, report = solution, checked
                    if on_improvement is not None:
                        on_improvement((best, report))
            continue
        low, high = report["n"], ceiling + 1
        jump = 1
        while low + 1 < high and perf_counter() < deadline:
            target = min(low + jump, high - 1)
            packed = pack_raster(span, depth, groups, step, target, cache, deadline)
            if packed is not None:
                solution = export_layout(packed, length, columns)
                checked = validate_layout(problem, solution)
                if checked["valid"] and checked["n"] == target:
                    best, report = solution, checked
                    if on_improvement is not None:
                        on_improvement((best, report))
                    low = target
                    jump *= 2
                    continue
            high = target
            jump = max(1, (high - low) // 2)
    return best, report


def raster_orders(groups, rng):
    yield groups, 1, 0
    yield groups, 1, 0.65
    yield sorted(groups, key=lambda group: min(max(v.piece.width, v.piece.height) for v in group), reverse=True), 1, 0
    yield sorted(groups, key=lambda group: group[0].piece.area * group[0].piece.quantity, reverse=True), 1, 0
    for batches in (1, 1, 2, 1, 3, 1, 2):
        order = sorted(groups, key=lambda group: group[0].piece.area * rng.uniform(0.55, 1.8), reverse=True)
        yield order, batches, 0
