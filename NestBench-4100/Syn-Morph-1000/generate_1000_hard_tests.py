"""Generator for 1,000 hard adversarial 2D Irregular Nesting tests (Gen_test/gen_0000.json .. gen_0999.json).

Targets the known weak spots of 4 solvers (demo_ver_7, VinhTg, dpvinh, ITHackPackingSolver):
  1. HIGH_VERTEX_CURVED          (125 tests): 80-240 vertex wavy/Fourier/scalloped curves
  2. MULTI_SCALE_CIRCLES         (125 tests): multi-radius circles (8..200 mm) + polygons
  3. CONCAVE_HOST_GUEST          (125 tests): C-rings, U-hooks, E-combs, crescents + cavity guests
  4. MICRO_FRAGMENTS             (125 tests): 25-55 pieces/set mixing huge panels + tiny slivers/buttons
  5. OBLIQUE_TILTED_NON_ORTHO    (125 tests): irrational/non-90 deg rotated shapes (11..79 deg)
  6. LONG_THIN_SLIVERS_INTERLOCK (125 tests): high aspect-ratio blades, sawtooth bars, S/Z ribbons
  7. WEIRD_STAR_ORGANIC_HYBRID   (125 tests): multi-point stars, gears, dumbbells, crosses, boomerangs
  8. ANTI_SOLVER_TRAPS           (125 tests): W/2=745mm gap traps + high-vert concave + circles + fragments

Every generated test is strictly verified ('overfit') via `overfit_validator.validate_test()` before saving.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import statistics
import sys
import time
from typing import Any

from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import overfit_validator as ov  # noqa: E402

L = 6000
W = 1500


# ======================= GEOMETRY PRIMITIVES =======================
def _rotate_pts(pts: list[tuple[float, float]], deg: float) -> list[tuple[float, float]]:
    if abs(deg) < 1e-9:
        return pts
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return [(x * c - y * s, x * s + y * c) for x, y in pts]


def _normalize_poly(pts: list[tuple[float, float]], rot_deg: float = 0.0) -> list[list[float]] | None:
    if rot_deg:
        pts = _rotate_pts(pts, rot_deg)
    # Remove consecutive too-close points
    cleaned: list[tuple[float, float]] = []
    for x, y in pts:
        if not cleaned or math.hypot(x - cleaned[-1][0], y - cleaned[-1][1]) >= 0.7:
            cleaned.append((x, y))
    while len(cleaned) >= 3 and math.hypot(cleaned[0][0] - cleaned[-1][0], cleaned[0][1] - cleaned[-1][1]) < 0.7:
        cleaned.pop()
    if not (3 <= len(cleaned) <= 256):
        return None
    min_x = min(p[0] for p in cleaned)
    min_y = min(p[1] for p in cleaned)
    verts = [[round(x - min_x, 3), round(y - min_y, 3)] for x, y in cleaned]
    # Ensure CCW
    if ov._signed_area(verts) < 0:
        verts.reverse()
    if ov._signed_area(verts) <= 30.0:
        return None
    poly = Polygon(verts)
    if not poly.is_valid or not poly.is_simple:
        return None
    # Check min edge after rounding
    n = len(verts)
    for i in range(n):
        if math.hypot(verts[(i + 1) % n][0] - verts[i][0], verts[(i + 1) % n][1] - verts[i][1]) < 0.55:
            return None
    return verts


def make_fourier_blob(rng: random.Random, r_base: float, n_verts: int, n_harmonics: int = 4, wobble: float = 0.28) -> list[list[float]] | None:
    amps = [rng.uniform(0.05, wobble / (k + 0.5)) for k in range(2, 2 + n_harmonics)]
    phases = [rng.uniform(0, math.tau) for _ in amps]
    sx = rng.uniform(0.65, 1.55)
    sy = rng.uniform(0.65, 1.55)
    pts = []
    for i in range(n_verts):
        t = i * math.tau / n_verts
        r = r_base * (1.0 + sum(a * math.sin((k + 2) * t + ph) for k, (a, ph) in enumerate(zip(amps, phases))))
        r = max(r_base * 0.35, r)
        pts.append((r * sx * math.cos(t), r * sy * math.sin(t)))
    return _normalize_poly(pts, rot_deg=rng.uniform(0, 360))


def make_wavy_garment_panel(rng: random.Random, length: float, width: float, n_verts: int, rot_deg: float = 0.0) -> list[list[float]] | None:
    """High-vertex garment-like curved contour (smooth sinusoidal top/bottom edges + curved armholes)."""
    n_side = max(12, (n_verts - 4) // 2)
    f1, f2 = rng.uniform(1.0, 3.5), rng.uniform(1.0, 3.5)
    p1, p2 = rng.uniform(0, math.tau), rng.uniform(0, math.tau)
    a1, a2 = width * rng.uniform(0.08, 0.22), width * rng.uniform(0.08, 0.22)
    pts: list[tuple[float, float]] = []
    for i in range(n_side + 1):
        u = i / n_side
        x = u * length
        y = a1 * math.sin(f1 * math.pi * u + p1)
        pts.append((x, y))
    for i in range(n_side, -1, -1):
        u = i / n_side
        x = u * length
        y = width + a2 * math.sin(f2 * math.pi * u + p2)
        pts.append((x, y))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_c_ring(rng: random.Random, r_out: float, r_in: float, gap_deg: float, segs: int = 24, rot_deg: float = 0.0) -> list[list[float]] | None:
    """Concave C-shaped arc (Host for circular/small guests)."""
    start = math.radians(gap_deg * 0.5)
    end = math.tau - math.radians(gap_deg * 0.5)
    pts = []
    for i in range(segs + 1):
        a = start + (end - start) * i / segs
        pts.append((r_out * math.cos(a), r_out * math.sin(a)))
    for i in range(segs, -1, -1):
        a = start + (end - start) * i / segs
        pts.append((r_in * math.cos(a), r_in * math.sin(a)))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_u_hook(w: float, h: float, thick: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = [
        (0, 0), (w, 0), (w, h), (w - thick, h),
        (w - thick, thick), (thick, thick), (thick, h), (0, h),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_e_comb(w: float, h: float, thick: float, teeth: int = 3, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts: list[tuple[float, float]] = [(0, 0), (w, 0)]
    step = h / (2 * teeth - 1)
    for t in range(teeth):
        y0 = 2 * t * step
        y1 = min(h, y0 + step)
        if t > 0:
            pts.append((w, y0))
        pts.append((w, y1))
        if t < teeth - 1:
            pts.append((thick, y1))
            pts.append((thick, (2 * t + 2) * step))
    pts.append((0, h))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_l_bracket(w: float, h: float, thick: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = [(0, 0), (w, 0), (w, thick), (thick, thick), (thick, h), (0, h)]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_star(n_points: int, r_out: float, r_in: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = []
    for i in range(2 * n_points):
        a = i * math.pi / n_points
        r = r_out if i % 2 == 0 else r_in
        pts.append((r * math.cos(a), r * math.sin(a)))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_gear(n_teeth: int, r_out: float, r_in: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = []
    step = math.tau / n_teeth
    for i in range(n_teeth):
        a0 = i * step
        pts.append((r_in * math.cos(a0), r_in * math.sin(a0)))
        pts.append((r_out * math.cos(a0 + 0.18 * step), r_out * math.sin(a0 + 0.18 * step)))
        pts.append((r_out * math.cos(a0 + 0.52 * step), r_out * math.sin(a0 + 0.52 * step)))
        pts.append((r_in * math.cos(a0 + 0.70 * step), r_in * math.sin(a0 + 0.70 * step)))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_cross(arm_len: float, arm_w: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    a, b = arm_w / 2.0, arm_len / 2.0
    pts = [
        (-a, -b), (a, -b), (a, -a), (b, -a), (b, a), (a, a),
        (a, b), (-a, b), (-a, a), (-b, a), (-b, -a), (-a, -a),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_dumbbell(length: float, end_h: float, neck_h: float, end_w: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    dy = (end_h - neck_h) / 2.0
    pts = [
        (0, 0), (end_w, 0), (end_w, dy), (length - end_w, dy), (length - end_w, 0), (length, 0),
        (length, end_h), (length - end_w, end_h), (length - end_w, end_h - dy),
        (end_w, end_h - dy), (end_w, end_h), (0, end_h),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_chevron(w: float, h: float, thick: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = [
        (0, 0), (thick, 0), (w, h / 2.0), (thick, h), (0, h), (w - thick, h / 2.0),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_sawtooth_bar(length: float, base_h: float, tooth_h: float, n_teeth: int, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts: list[tuple[float, float]] = [(0, 0), (length, 0)]
    dx = length / n_teeth
    for i in range(n_teeth, 0, -1):
        pts.append((i * dx, base_h))
        pts.append(((i - 0.5) * dx, base_h + tooth_h))
    pts.append((0, base_h))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_z_ribbon(w: float, h: float, thick: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    mx = w / 2.0
    pts = [
        (0, 0), (mx + thick / 2.0, 0), (mx + thick / 2.0, h - thick), (w, h - thick),
        (w, h), (mx - thick / 2.0, h), (mx - thick / 2.0, thick), (0, thick),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_skew_trapezoid(b1: float, b2: float, h: float, skew: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = [(0, 0), (b1, 0), (skew + b2, h), (skew, h)]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_rect(w: float, h: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    return _normalize_poly([(0, 0), (w, 0), (w, h), (0, h)], rot_deg=rot_deg)


def make_triangle(b: float, h: float, apex_x: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    return _normalize_poly([(0, 0), (b, 0), (apex_x, h)], rot_deg=rot_deg)


def _piece_poly(pid: str, qty: int, verts: list[list[float]] | None) -> dict[str, Any] | None:
    if verts is None:
        return None
    return {"id": pid, "quantity": int(qty), "vertices": verts}


def _piece_circle(pid: str, qty: int, radius: float) -> dict[str, Any]:
    return {"id": pid, "quantity": int(qty), "radius": round(float(radius), 3)}


# ======================= 8 ADVERSARIAL CLASS BUILDERS =======================
def build_high_vertex_curved(rng: random.Random) -> dict[str, Any]:
    pieces = []
    n_types = rng.randint(5, 10)
    for i in range(n_types):
        pid = f"piece{i}"
        qty = rng.randint(1, 3)
        if i < 2:
            v = make_wavy_garment_panel(rng, rng.uniform(320, 620), rng.uniform(140, 260), rng.randint(110, 230), rng.uniform(0, 180))
        elif i < 5:
            v = make_fourier_blob(rng, rng.uniform(80, 175), rng.randint(90, 210), rng.randint(3, 6), rng.uniform(0.18, 0.34))
        elif rng.random() < 0.25:
            pieces.append(_piece_circle(pid, rng.randint(1, 4), rng.uniform(18, 75)))
            continue
        else:
            v = make_c_ring(rng, rng.uniform(95, 180), rng.uniform(55, 85), rng.uniform(50, 100), segs=rng.randint(32, 60), rot_deg=rng.uniform(0, 360))
        pc = _piece_poly(pid, qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


def build_multi_scale_circles(rng: random.Random) -> dict[str, Any]:
    pieces = []
    idx = 0
    # 1-2 large circles
    for _ in range(rng.randint(1, 2)):
        pieces.append(_piece_circle(f"piece{idx}", rng.randint(1, 2), rng.uniform(120, 220)))
        idx += 1
    # 2-3 medium circles
    for _ in range(rng.randint(2, 3)):
        pieces.append(_piece_circle(f"piece{idx}", rng.randint(2, 5), rng.uniform(45, 105)))
        idx += 1
    # 2-4 micro circles
    for _ in range(rng.randint(2, 4)):
        pieces.append(_piece_circle(f"piece{idx}", rng.randint(3, 10), rng.uniform(8, 32)))
        idx += 1
    # 2-4 polygons (concave or curved) mixed in
    for _ in range(rng.randint(2, 4)):
        choice = rng.randint(0, 2)
        if choice == 0:
            v = make_c_ring(rng, rng.uniform(130, 210), rng.uniform(75, 115), rng.uniform(55, 105), segs=24, rot_deg=rng.uniform(0, 360))
        elif choice == 1:
            v = make_u_hook(rng.uniform(180, 340), rng.uniform(140, 260), rng.uniform(35, 60), rot_deg=rng.uniform(0, 360))
        else:
            v = make_fourier_blob(rng, rng.uniform(75, 150), rng.randint(32, 80), 4, 0.22)
        pc = _piece_poly(f"piece{idx}", rng.randint(1, 2), v)
        if pc:
            pieces.append(pc)
            idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_concave_host_guest(rng: random.Random) -> dict[str, Any]:
    pieces = []
    idx = 0
    # 2-4 deep concave Hosts
    for _ in range(rng.randint(2, 4)):
        kind = rng.randint(0, 3)
        if kind == 0:
            r_out = rng.uniform(140, 240)
            r_in = r_out * rng.uniform(0.55, 0.72)
            v = make_c_ring(rng, r_out, r_in, rng.uniform(55, 110), segs=rng.randint(20, 40), rot_deg=rng.uniform(0, 360))
        elif kind == 1:
            w = rng.uniform(220, 420)
            h = rng.uniform(180, 340)
            v = make_u_hook(w, h, rng.uniform(35, 65), rot_deg=rng.uniform(0, 360))
        elif kind == 2:
            w = rng.uniform(220, 380)
            h = rng.uniform(220, 380)
            v = make_e_comb(w, h, rng.uniform(35, 60), teeth=rng.randint(3, 4), rot_deg=rng.uniform(0, 360))
        else:
            v = make_l_bracket(rng.uniform(240, 440), rng.uniform(200, 380), rng.uniform(40, 75), rot_deg=rng.uniform(0, 360))
        pc = _piece_poly(f"piece{idx}", rng.randint(1, 2), v)
        if pc:
            pieces.append(pc)
            idx += 1
    # 3-6 Guests sized to nest inside cavities
    for _ in range(rng.randint(3, 6)):
        gkind = rng.randint(0, 3)
        if gkind == 0:
            pieces.append(_piece_circle(f"piece{idx}", rng.randint(2, 6), rng.uniform(12, 58)))
            idx += 1
        elif gkind == 1:
            v = make_triangle(rng.uniform(50, 120), rng.uniform(45, 110), rng.uniform(15, 80), rot_deg=rng.uniform(0, 360))
            pc = _piece_poly(f"piece{idx}", rng.randint(2, 5), v)
            if pc:
                pieces.append(pc)
                idx += 1
        elif gkind == 2:
            v = make_rect(rng.uniform(35, 110), rng.uniform(25, 70), rot_deg=rng.uniform(0, 360))
            pc = _piece_poly(f"piece{idx}", rng.randint(2, 5), v)
            if pc:
                pieces.append(pc)
                idx += 1
        else:
            v = make_star(rng.randint(5, 7), rng.uniform(35, 75), rng.uniform(16, 32), rot_deg=rng.uniform(0, 360))
            pc = _piece_poly(f"piece{idx}", rng.randint(1, 4), v)
            if pc:
                pieces.append(pc)
                idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_micro_fragments(rng: random.Random) -> dict[str, Any]:
    pieces = []
    idx = 0
    # 2-3 medium/large anchors
    for _ in range(rng.randint(2, 3)):
        v = make_wavy_garment_panel(rng, rng.uniform(240, 440), rng.uniform(110, 210), rng.randint(24, 64), rng.uniform(0, 180))
        pc = _piece_poly(f"piece{idx}", rng.randint(1, 2), v)
        if pc:
            pieces.append(pc)
            idx += 1
    # 6-10 fragment types (high total qty = 28..58 pieces/set!)
    for _ in range(rng.randint(6, 10)):
        fkind = rng.randint(0, 4)
        qty = rng.randint(3, 8)
        if fkind == 0:
            pieces.append(_piece_circle(f"piece{idx}", qty, rng.uniform(7, 24)))
            idx += 1
        elif fkind == 1:
            v = make_rect(rng.uniform(20, 75), rng.uniform(12, 32), rot_deg=rng.uniform(0, 180))
            pc = _piece_poly(f"piece{idx}", qty, v)
            if pc:
                pieces.append(pc)
                idx += 1
        elif fkind == 2:
            v = make_triangle(rng.uniform(25, 70), rng.uniform(20, 60), rng.uniform(5, 50), rot_deg=rng.uniform(0, 360))
            pc = _piece_poly(f"piece{idx}", qty, v)
            if pc:
                pieces.append(pc)
                idx += 1
        elif fkind == 3:
            v = make_l_bracket(rng.uniform(35, 85), rng.uniform(35, 85), rng.uniform(12, 22), rot_deg=rng.uniform(0, 360))
            pc = _piece_poly(f"piece{idx}", qty, v)
            if pc:
                pieces.append(pc)
                idx += 1
        else:
            v = make_skew_trapezoid(rng.uniform(35, 90), rng.uniform(20, 60), rng.uniform(18, 45), rng.uniform(8, 30), rot_deg=rng.uniform(0, 360))
            pc = _piece_poly(f"piece{idx}", qty, v)
            if pc:
                pieces.append(pc)
                idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_oblique_tilted(rng: random.Random) -> dict[str, Any]:
    pieces = []
    # Pick awkward non-90/non-45 base tilt angles (e.g., 17, 23, 31, 37, 53, 67, 73 deg)
    bad_angles = [13.0, 17.5, 22.0, 27.3, 33.7, 38.2, 52.8, 61.4, 68.5, 74.2]
    n_types = rng.randint(6, 11)
    for i in range(n_types):
        rot = rng.choice(bad_angles) + rng.uniform(-2.5, 2.5)
        kind = rng.randint(0, 4)
        qty = rng.randint(1, 3)
        if kind == 0:
            v = make_skew_trapezoid(rng.uniform(220, 440), rng.uniform(120, 300), rng.uniform(90, 190), rng.uniform(40, 140), rot_deg=rot)
        elif kind == 1:
            v = make_chevron(rng.uniform(200, 380), rng.uniform(140, 260), rng.uniform(45, 90), rot_deg=rot)
        elif kind == 2:
            v = make_l_bracket(rng.uniform(200, 380), rng.uniform(160, 300), rng.uniform(45, 80), rot_deg=rot)
        elif kind == 3:
            v = make_z_ribbon(rng.uniform(220, 400), rng.uniform(140, 260), rng.uniform(40, 75), rot_deg=rot)
        else:
            v = make_rect(rng.uniform(180, 420), rng.uniform(70, 160), rot_deg=rot)
        pc = _piece_poly(f"piece{i}", qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


def build_long_thin_interlock(rng: random.Random) -> dict[str, Any]:
    pieces = []
    n_types = rng.randint(5, 10)
    for i in range(n_types):
        kind = rng.randint(0, 4)
        qty = rng.randint(1, 4)
        rot = rng.choice([0.0, 90.0, rng.uniform(12, 78)])
        if kind == 0:
            v = make_sawtooth_bar(rng.uniform(420, 1050), rng.uniform(22, 48), rng.uniform(22, 50), rng.randint(4, 10), rot_deg=rot)
        elif kind == 1:
            v = make_rect(rng.uniform(450, 1250), rng.uniform(18, 52), rot_deg=rot)
        elif kind == 2:
            v = make_z_ribbon(rng.uniform(360, 820), rng.uniform(110, 220), rng.uniform(24, 48), rot_deg=rot)
        elif kind == 3:
            v = make_triangle(rng.uniform(420, 1050), rng.uniform(45, 115), rng.uniform(60, 350), rot_deg=rot)
        else:
            v = make_wavy_garment_panel(rng, rng.uniform(420, 950), rng.uniform(35, 85), rng.randint(40, 90), rot_deg=rot)
        pc = _piece_poly(f"piece{i}", qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


def build_weird_star_organic(rng: random.Random) -> dict[str, Any]:
    pieces = []
    n_types = rng.randint(6, 11)
    for i in range(n_types):
        kind = rng.randint(0, 5)
        qty = rng.randint(1, 3)
        rot = rng.uniform(0, 360)
        if kind == 0:
            r_out = rng.uniform(85, 185)
            v = make_star(rng.randint(5, 11), r_out, r_out * rng.uniform(0.35, 0.58), rot_deg=rot)
        elif kind == 1:
            r_out = rng.uniform(90, 175)
            v = make_gear(rng.randint(6, 14), r_out, r_out * rng.uniform(0.68, 0.80), rot_deg=rot)
        elif kind == 2:
            v = make_cross(rng.uniform(160, 340), rng.uniform(42, 85), rot_deg=rot)
        elif kind == 3:
            v = make_dumbbell(rng.uniform(220, 420), rng.uniform(120, 220), rng.uniform(35, 70), rng.uniform(55, 105), rot_deg=rot)
        elif kind == 4:
            v = make_fourier_blob(rng, rng.uniform(75, 165), rng.randint(48, 120), rng.randint(4, 7), rng.uniform(0.24, 0.36))
        else:
            pieces.append(_piece_circle(f"piece{i}", rng.randint(2, 5), rng.uniform(15, 65)))
            continue
        pc = _piece_poly(f"piece{i}", qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


def build_anti_solver_traps(rng: random.Random) -> dict[str, Any]:
    """Combines ALL solver traps in one set: W/2=745mm anti-stack trap + oblique + high-vert concave + circles + fragments."""
    pieces = []
    idx = 0
    # 1. Near W/2 trap (742-749 mm so 2 stacked = 1498 mm -> violates 1mm gap unless rotated!)
    trap_h = rng.uniform(741.0, 749.5)
    trap_w = rng.uniform(140.0, 230.0)
    if rng.random() < 0.5:
        v = make_wavy_garment_panel(rng, trap_h, trap_w, rng.randint(80, 160), rot_deg=rng.choice([0.0, 90.0, 23.0]))
    else:
        v = make_l_bracket(trap_w * 1.4, trap_h, rng.uniform(55, 95), rot_deg=rng.choice([0.0, 17.0, 90.0]))
    pc = _piece_poly(f"piece{idx}", 1, v)
    if pc:
        pieces.append(pc)
        idx += 1

    # 2. High-vertex concave Host (C-ring or Gear)
    v2 = make_c_ring(rng, rng.uniform(145, 220), rng.uniform(85, 130), rng.uniform(60, 100), segs=rng.randint(36, 64), rot_deg=rng.uniform(11, 79))
    pc2 = _piece_poly(f"piece{idx}", rng.randint(1, 2), v2)
    if pc2:
        pieces.append(pc2)
        idx += 1

    # 3. Oblique sawtooth / chevron
    v3 = make_sawtooth_bar(rng.uniform(320, 620), rng.uniform(30, 55), rng.uniform(25, 50), rng.randint(5, 9), rot_deg=rng.uniform(15, 75))
    pc3 = _piece_poly(f"piece{idx}", rng.randint(1, 2), v3)
    if pc3:
        pieces.append(pc3)
        idx += 1

    # 4. Multi-scale circles (large + tiny)
    pieces.append(_piece_circle(f"piece{idx}", rng.randint(1, 3), rng.uniform(55, 110)))
    idx += 1
    pieces.append(_piece_circle(f"piece{idx}", rng.randint(3, 8), rng.uniform(9, 26)))
    idx += 1

    # 5. Weird star + tiny fragments
    v5 = make_star(rng.randint(6, 10), rng.uniform(65, 120), rng.uniform(28, 52), rot_deg=rng.uniform(0, 360))
    pc5 = _piece_poly(f"piece{idx}", rng.randint(1, 3), v5)
    if pc5:
        pieces.append(pc5)
        idx += 1

    for _ in range(rng.randint(2, 4)):
        v_frag = make_skew_trapezoid(rng.uniform(35, 95), rng.uniform(20, 65), rng.uniform(20, 48), rng.uniform(10, 35), rot_deg=rng.uniform(0, 360))
        pc_f = _piece_poly(f"piece{idx}", rng.randint(2, 6), v_frag)
        if pc_f:
            pieces.append(pc_f)
            idx += 1

    return {"L": L, "W": W, "pieces": pieces}


CLASSES = [
    ("HIGH_VERTEX_CURVED", 125, build_high_vertex_curved),
    ("MULTI_SCALE_CIRCLES", 125, build_multi_scale_circles),
    ("CONCAVE_HOST_GUEST", 125, build_concave_host_guest),
    ("MICRO_FRAGMENTS", 125, build_micro_fragments),
    ("OBLIQUE_TILTED_NON_ORTHO", 125, build_oblique_tilted),
    ("LONG_THIN_SLIVERS_INTERLOCK", 125, build_long_thin_interlock),
    ("WEIRD_STAR_ORGANIC_HYBRID", 125, build_weird_star_organic),
    ("ANTI_SOLVER_TRAPS", 125, build_anti_solver_traps),
]


def main() -> None:
    t0 = time.monotonic()
    rng = random.Random(20261213)
    manifest: list[dict[str, Any]] = []
    class_stats: dict[str, dict[str, Any]] = {}
    total_retries = 0
    file_idx = 0

    for cls_name, count, builder in CLASSES:
        u_vals, v_vals, q_vals, c_vals = [], [], [], []
        cls_retries = 0
        for _ in range(count):
            while True:
                cand = builder(rng)
                ok, errs, metrics = ov.validate_test(cand)
                if ok:
                    fname = f"gen_{file_idx:04d}.json"
                    out_path = HERE / fname
                    out_path.write_text(json.dumps(cand, separators=(",", ":")), encoding="utf-8")
                    manifest.append({"file": fname, "class": cls_name, **metrics})
                    u_vals.append(metrics["U"])
                    v_vals.append(metrics["max_verts"])
                    q_vals.append(metrics["total_qty"])
                    c_vals.append(metrics["num_circles"])
                    file_idx += 1
                    break
                cls_retries += 1
                total_retries += 1
                if cls_retries > count * 40:
                    raise RuntimeError(f"Too many retries in class {cls_name}: last errs={errs}")

        class_stats[cls_name] = {
            "count": count,
            "retries_filtered_by_overfit": cls_retries,
            "avg_U": round(statistics.mean(u_vals), 2),
            "avg_max_verts": round(statistics.mean(v_vals), 1),
            "max_verts": max(v_vals),
            "avg_pieces_per_set": round(statistics.mean(q_vals), 1),
            "tests_with_circles": sum(1 for x in c_vals if x > 0),
        }
        print(
            f"[Gen] {cls_name:28s}: {count:3d} OK (filtered {cls_retries:3d}) | "
            f"avg_U={class_stats[cls_name]['avg_U']:5.2f} | max_v={class_stats[cls_name]['max_verts']:3d} | "
            f"avg_qty={class_stats[cls_name]['avg_pieces_per_set']:4.1f} | circles={class_stats[cls_name]['tests_with_circles']:3d}",
            flush=True,
        )

    summary = {
        "total_tests": file_idx,
        "total_filtered_by_overfit": total_retries,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "classes": class_stats,
    }
    (HERE / "manifest.json").write_text(
        json.dumps({"summary": summary, "tests": manifest}, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n[DONE] Generated & overfit-verified {file_idx} tests in {summary['elapsed_s']}s (rejected {total_retries} invalid drafts).", flush=True)


if __name__ == "__main__":
    main()
