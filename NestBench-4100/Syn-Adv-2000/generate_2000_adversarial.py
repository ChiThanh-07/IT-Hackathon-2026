"""Generate 2,000 surgical adversarial tests in Gen_test_2/:
  - 1,000 tests targeting lenamkhanh (ITHackPackingSolver): lnk_0000.json .. lnk_0999.json
      1. LNK_82PCT_DENSITY_CLIFF         (250): high-U low-density traps defeating 0.82*U start & -1 step-down
      2. LNK_DIRECT_TRIG_HIGH_VERTEX     (250): 140-250 vertex curved/notched polygons slowing direct-trig O(V^2)
      3. LNK_MULTI_SCALE_CIRCLES_CONCAVE (250): deep concave hosts + 15-35 multi-radius circles
      4. LNK_LONG_THIN_SWARM_360         (250): long thin needles/blades + fragment swarm (30-55 pcs/set)
  - 1,000 tests targeting dpvinh (xep-hinh-hoc): dpv_0000.json .. dpv_0999.json
      5. DPV_NON_90_ANGLE_TRAP           (250): oblique/asymmetric shapes defeating In4/In2/Hull4/Mbr4 (k*90 deg)
      6. DPV_OUTWARD_SIMPLIFY_SERRATION  (250): deep serrations/gears (150-240 verts) defeating 0.25% simplifyOutward
      7. DPV_POLYLABEL_THIN_CAVITY_TRAP  (250): thin-walled multi-tooth combs/spirals/snakes breaking 10-pole proxy
      8. DPV_MANY_TYPES_NFP_EXPLOSION    (250): 16-23 distinct complex types exploding Phase-1 NFP cache (>4,000 pairs)

Every single test passes `overfit_validator.validate_test()` before being written to Gen_test_2/.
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
    if ov._signed_area(verts) < 0:
        verts.reverse()
    if ov._signed_area(verts) <= 30.0:
        return None
    poly = Polygon(verts)
    if not poly.is_valid or not poly.is_simple:
        return None
    n = len(verts)
    for i in range(n):
        if math.hypot(verts[(i + 1) % n][0] - verts[i][0], verts[(i + 1) % n][1] - verts[i][1]) < 0.55:
            return None
    return verts


def _poly(pid: str, qty: int, verts: list[list[float]] | None) -> dict[str, Any] | None:
    if verts is None:
        return None
    return {"id": pid, "quantity": int(qty), "vertices": verts}


def _circle(pid: str, qty: int, r: float) -> dict[str, Any]:
    return {"id": pid, "quantity": int(qty), "radius": round(float(r), 3)}


def make_fourier_curve(rng: random.Random, r_base: float, n_verts: int, harmonics: int = 5, wobble: float = 0.30, rot_deg: float = 0.0) -> list[list[float]] | None:
    amps = [rng.uniform(0.04, wobble / (k + 0.4)) for k in range(2, 2 + harmonics)]
    phases = [rng.uniform(0, math.tau) for _ in amps]
    sx = rng.uniform(0.65, 1.55)
    sy = rng.uniform(0.65, 1.55)
    pts = []
    for i in range(n_verts):
        t = i * math.tau / n_verts
        r = r_base * (1.0 + sum(a * math.sin((k + 2) * t + ph) for k, (a, ph) in enumerate(zip(amps, phases))))
        r = max(r_base * 0.32, r)
        pts.append((r * sx * math.cos(t), r * sy * math.sin(t)))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_serrated_gear(n_teeth: int, r_out: float, r_in: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    """High-vertex serrated gear where every tooth notch is deep (>0.5% area), resisting outward simplification."""
    pts = []
    step = math.tau / n_teeth
    for i in range(n_teeth):
        a0 = i * step
        pts.append((r_in * math.cos(a0), r_in * math.sin(a0)))
        pts.append((r_out * math.cos(a0 + 0.16 * step), r_out * math.sin(a0 + 0.16 * step)))
        pts.append((r_out * math.cos(a0 + 0.48 * step), r_out * math.sin(a0 + 0.48 * step)))
        pts.append((r_in * math.cos(a0 + 0.64 * step), r_in * math.sin(a0 + 0.64 * step)))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_serrated_blade(length: float, base_h: float, tooth_h: float, n_teeth: int, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts: list[tuple[float, float]] = [(0.0, 0.0)]
    dx = length / n_teeth
    for i in range(n_teeth):
        pts.append(((i + 0.5) * dx, -tooth_h * 0.6))
        pts.append(((i + 1.0) * dx, 0.0))
    for i in range(n_teeth, 0, -1):
        pts.append((i * dx, base_h))
        pts.append(((i - 0.5) * dx, base_h + tooth_h))
    pts.append((0.0, base_h))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_c_ring(r_out: float, r_in: float, gap_deg: float, segs: int = 30, rot_deg: float = 0.0) -> list[list[float]] | None:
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


def make_thin_comb(w: float, h: float, thick: float, teeth: int = 5, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts: list[tuple[float, float]] = [(0.0, 0.0), (w, 0.0)]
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
    pts.append((0.0, h))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_thin_s_snake(seg_len: float, seg_h: float, thick: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    """Thin-walled S-shaped ribbon that defeats 10-pole inscribed circle approximation."""
    t = thick
    w = seg_len
    h = seg_h
    pts = [
        (0, 0), (w, 0), (w, h), (t, h), (t, 2 * h - t), (w, 2 * h - t),
        (w, 2 * h), (0, 2 * h), (0, h - t), (w - t, h - t), (w - t, t), (0, t),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_thin_spiral_hook(w: float, h: float, t: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    """G-shaped spiral hook with deep semi-enclosed pocket."""
    in_w = w * 0.45
    in_h = h * 0.42
    pts = [
        (0, 0), (w, 0), (w, h), (0, h), (0, in_h), (t, in_h),
        (t, h - t), (w - t, h - t), (w - t, t), (t, t),
        (t, in_h - 2 * t), (in_w, in_h - 2 * t), (in_w, in_h - t),
        (0, in_h - t),
    ]
    if in_h - 2 * t <= t + 4.0:
        return make_c_ring(min(w, h) * 0.5, min(w, h) * 0.34, 65.0, segs=24, rot_deg=rot_deg)
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_asymmetric_boomerang(arm1: float, arm2: float, thick: float, bend_deg: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    """V-shaped boomerang with arbitrary bend angle (non-90 deg)."""
    rad = math.radians(bend_deg)
    dx, dy = arm2 * math.cos(rad), arm2 * math.sin(rad)
    nx, ny = -math.sin(rad) * thick, math.cos(rad) * thick
    pts = [
        (0, 0), (arm1, 0), (arm1, thick), (thick * 1.1, thick),
        (dx + nx, dy + ny), (dx, dy),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_obtuse_chevron(w: float, h: float, thick: float, skew_y: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = [
        (0, 0), (thick, 0), (w, skew_y), (thick, h), (0, h), (w - thick, skew_y),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_star(n_pts: int, r_out: float, r_in: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    pts = []
    for i in range(2 * n_pts):
        a = i * math.pi / n_pts
        r = r_out if i % 2 == 0 else r_in
        pts.append((r * math.cos(a), r * math.sin(a)))
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_cross_frame(arm_len: float, arm_w: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    a, b = arm_w / 2.0, arm_len / 2.0
    pts = [
        (-a, -b), (a, -b), (a, -a), (b, -a), (b, a), (a, a),
        (a, b), (-a, b), (-a, a), (-b, a), (-b, -a), (-a, -a),
    ]
    return _normalize_poly(pts, rot_deg=rot_deg)


def make_skew_trap(b1: float, b2: float, h: float, skew: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    return _normalize_poly([(0, 0), (b1, 0), (skew + b2, h), (skew, h)], rot_deg=rot_deg)


def make_l_shape(w: float, h: float, t: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    return _normalize_poly([(0, 0), (w, 0), (w, t), (t, t), (t, h), (0, h)], rot_deg=rot_deg)


def make_rect(w: float, h: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    return _normalize_poly([(0, 0), (w, 0), (w, h), (0, h)], rot_deg=rot_deg)


def make_tri(b: float, h: float, ax: float, rot_deg: float = 0.0) -> list[list[float]] | None:
    return _normalize_poly([(0, 0), (b, 0), (ax, h)], rot_deg=rot_deg)


# ======================= 4 LENAMKHANH-BLOCKING BUILDERS =======================
def build_lnk_82pct_cliff(rng: random.Random) -> dict[str, Any]:
    """High-U, low-true-packing-density sets (52-68%) so lenamkhanh's 0.82*U start & -1 step-down burns 120s."""
    pieces = []
    idx = 0
    # Thin stars + wide crosses + large hollow C-rings (tiny area, huge convex hull -> high U, low feasible density!)
    for _ in range(rng.randint(2, 3)):
        r_out = rng.uniform(115, 175)
        v = make_star(rng.randint(5, 9), r_out, r_out * rng.uniform(0.24, 0.36), rot_deg=rng.uniform(0, 360))
        pc = _poly(f"piece{idx}", rng.randint(1, 2), v)
        if pc:
            pieces.append(pc)
            idx += 1
    for _ in range(rng.randint(1, 2)):
        v = make_cross_frame(rng.uniform(190, 290), rng.uniform(22, 38), rot_deg=rng.uniform(0, 360))
        pc = _poly(f"piece{idx}", rng.randint(1, 2), v)
        if pc:
            pieces.append(pc)
            idx += 1
    for _ in range(rng.randint(1, 2)):
        r_out = rng.uniform(110, 165)
        v = make_c_ring(r_out, r_out * rng.uniform(0.76, 0.84), rng.uniform(55, 110), segs=24, rot_deg=rng.uniform(0, 360))
        pc = _poly(f"piece{idx}", 1, v)
        if pc:
            pieces.append(pc)
            idx += 1
    for _ in range(rng.randint(2, 4)):
        if rng.random() < 0.4:
            pieces.append(_circle(f"piece{idx}", rng.randint(2, 4), rng.uniform(18, 42)))
            idx += 1
        else:
            v = make_asymmetric_boomerang(rng.uniform(140, 240), rng.uniform(110, 200), rng.uniform(18, 32), rng.uniform(50, 130), rot_deg=rng.uniform(0, 360))
            pc = _poly(f"piece{idx}", rng.randint(1, 2), v)
            if pc:
                pieces.append(pc)
                idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_lnk_direct_trig_high_vertex(rng: random.Random) -> dict[str, Any]:
    """140-250 vertex wavy/serrated polygons without simplification, stalling PackingSolver direct-trigonometry."""
    pieces = []
    n_types = rng.randint(5, 9)
    for i in range(n_types):
        qty = rng.randint(1, 3)
        if i < 3:
            v = make_fourier_curve(rng, rng.uniform(85, 165), rng.randint(150, 248), harmonics=rng.randint(5, 8), wobble=rng.uniform(0.22, 0.35), rot_deg=rng.uniform(0, 360))
        elif i < 5:
            v = make_serrated_gear(rng.randint(36, 60), rng.uniform(95, 165), rng.uniform(62, 105), rot_deg=rng.uniform(0, 360))
        else:
            v = make_c_ring(rng.uniform(100, 175), rng.uniform(62, 105), rng.uniform(50, 100), segs=rng.randint(60, 110), rot_deg=rng.uniform(0, 360))
        pc = _poly(f"piece{i}", qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


def build_lnk_circles_concave(rng: random.Random) -> dict[str, Any]:
    """Deep concave C/U/Comb hosts + 15-35 multi-scale circles defeating feasibility local search."""
    pieces = []
    idx = 0
    for _ in range(rng.randint(2, 4)):
        if rng.random() < 0.5:
            r_out = rng.uniform(140, 225)
            v = make_c_ring(r_out, r_out * rng.uniform(0.58, 0.72), rng.uniform(55, 110), segs=rng.randint(28, 48), rot_deg=rng.uniform(0, 360))
        else:
            v = make_thin_comb(rng.uniform(220, 360), rng.uniform(200, 340), rng.uniform(28, 48), teeth=rng.randint(3, 5), rot_deg=rng.uniform(0, 360))
        pc = _poly(f"piece{idx}", rng.randint(1, 2), v)
        if pc:
            pieces.append(pc)
            idx += 1
    # Multi-scale circles (large + medium + tiny swarm)
    pieces.append(_circle(f"piece{idx}", rng.randint(1, 2), rng.uniform(95, 165)))
    idx += 1
    for _ in range(rng.randint(2, 3)):
        pieces.append(_circle(f"piece{idx}", rng.randint(2, 5), rng.uniform(38, 78)))
        idx += 1
    for _ in range(rng.randint(2, 4)):
        pieces.append(_circle(f"piece{idx}", rng.randint(4, 10), rng.uniform(8, 25)))
        idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_lnk_long_thin_swarm(rng: random.Random) -> dict[str, Any]:
    """Long thin blades/needles + micro-fragment swarm (30-58 pcs/set), exploiting lenamkhanh's known stress failure."""
    pieces = []
    idx = 0
    for _ in range(rng.randint(2, 4)):
        rot = rng.uniform(0, 180)
        if rng.random() < 0.5:
            v = make_serrated_blade(rng.uniform(520, 1280), rng.uniform(16, 36), rng.uniform(14, 34), rng.randint(6, 14), rot_deg=rot)
        else:
            v = make_rect(rng.uniform(550, 1320), rng.uniform(15, 38), rot_deg=rot)
        pc = _poly(f"piece{idx}", rng.randint(1, 3), v)
        if pc:
            pieces.append(pc)
            idx += 1
    for _ in range(rng.randint(5, 8)):
        qty = rng.randint(3, 8)
        k = rng.randint(0, 3)
        if k == 0:
            pieces.append(_circle(f"piece{idx}", qty, rng.uniform(7, 22)))
            idx += 1
        elif k == 1:
            v = make_tri(rng.uniform(35, 95), rng.uniform(18, 48), rng.uniform(5, 70), rot_deg=rng.uniform(0, 360))
            pc = _poly(f"piece{idx}", qty, v)
            if pc:
                pieces.append(pc)
                idx += 1
        elif k == 2:
            v = make_rect(rng.uniform(28, 85), rng.uniform(10, 26), rot_deg=rng.uniform(0, 180))
            pc = _poly(f"piece{idx}", qty, v)
            if pc:
                pieces.append(pc)
                idx += 1
        else:
            v = make_l_shape(rng.uniform(40, 88), rng.uniform(35, 82), rng.uniform(10, 19), rot_deg=rng.uniform(0, 360))
            pc = _poly(f"piece{idx}", qty, v)
            if pc:
                pieces.append(pc)
                idx += 1
    return {"L": L, "W": W, "pieces": pieces}


# ======================= 4 DPVINH-BLOCKING BUILDERS =======================
def build_dpv_non90_angle_trap(rng: random.Random) -> dict[str, Any]:
    """Asymmetric oblique shapes rotated off-axis (13..77 deg) where In4/In2/Hull4/Mbr4 (k*90) all waste 15-25%."""
    bad_rots = [13.5, 19.2, 24.8, 31.3, 37.6, 52.4, 58.7, 65.1, 71.8, 76.4]
    pieces = []
    n_types = rng.randint(6, 10)
    for i in range(n_types):
        rot = rng.choice(bad_rots) + rng.uniform(-2.0, 2.0)
        qty = rng.randint(1, 3)
        kind = rng.randint(0, 4)
        if kind == 0:
            v = make_asymmetric_boomerang(rng.uniform(220, 420), rng.uniform(170, 360), rng.uniform(38, 72), rng.uniform(48, 128), rot_deg=rot)
        elif kind == 1:
            v = make_obtuse_chevron(rng.uniform(200, 380), rng.uniform(150, 290), rng.uniform(42, 82), rng.uniform(40, 220), rot_deg=rot)
        elif kind == 2:
            v = make_skew_trap(rng.uniform(240, 440), rng.uniform(110, 280), rng.uniform(85, 175), rng.uniform(65, 180), rot_deg=rot)
        elif kind == 3:
            v = make_tri(rng.uniform(220, 440), rng.uniform(130, 280), rng.uniform(25, 120), rot_deg=rot)
        else:
            v = make_star(rng.choice([5, 7, 9]), rng.uniform(95, 170), rng.uniform(40, 75), rot_deg=rot)
        pc = _poly(f"piece{i}", qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


def build_dpv_serration_anti_simplify(rng: random.Random) -> dict[str, Any]:
    """Deeply serrated 150-240 vertex gears & blades where every notch > 0.25% area, neutralizing dpvinh's simplifyOutward."""
    pieces = []
    n_types = rng.randint(6, 10)
    for i in range(n_types):
        qty = rng.randint(1, 3)
        rot = rng.uniform(11, 79)
        if i < 3:
            n_teeth = rng.randint(36, 58)  # 4 * n_teeth = 144..232 vertices!
            r_out = rng.uniform(100, 170)
            v = make_serrated_gear(n_teeth, r_out, r_out * rng.uniform(0.60, 0.72), rot_deg=rot)
        elif i < 6:
            n_teeth = rng.randint(28, 52)  # ~114..210 vertices!
            v = make_serrated_blade(rng.uniform(340, 620), rng.uniform(38, 72), rng.uniform(26, 52), n_teeth, rot_deg=rot)
        else:
            v = make_fourier_curve(rng, rng.uniform(80, 145), rng.randint(140, 220), harmonics=rng.randint(6, 9), wobble=rng.uniform(0.24, 0.36), rot_deg=rot)
        pc = _poly(f"piece{i}", qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


def build_dpv_polylabel_thin_cavity(rng: random.Random) -> dict[str, Any]:
    """Thin-walled 5-7 tooth combs, S-snakes, spiral hooks, thin C-rings breaking dpvinh's 10-pole overlap proxy."""
    pieces = []
    idx = 0
    for _ in range(rng.randint(3, 5)):
        rot = rng.uniform(12, 78)
        kind = rng.randint(0, 3)
        if kind == 0:
            v = make_thin_comb(rng.uniform(220, 380), rng.uniform(220, 360), rng.uniform(20, 34), teeth=rng.randint(5, 7), rot_deg=rot)
        elif kind == 1:
            v = make_thin_s_snake(rng.uniform(240, 420), rng.uniform(110, 190), rng.uniform(18, 30), rot_deg=rot)
        elif kind == 2:
            v = make_thin_spiral_hook(rng.uniform(220, 360), rng.uniform(200, 340), rng.uniform(18, 30), rot_deg=rot)
        else:
            r_out = rng.uniform(135, 220)
            v = make_c_ring(r_out, r_out * rng.uniform(0.76, 0.85), rng.uniform(45, 95), segs=36, rot_deg=rot)
        pc = _poly(f"piece{idx}", rng.randint(1, 2), v)
        if pc:
            pieces.append(pc)
            idx += 1
    # Guest pieces sized to nest inside thin cavities
    for _ in range(rng.randint(3, 5)):
        if rng.random() < 0.55:
            pieces.append(_circle(f"piece{idx}", rng.randint(2, 6), rng.uniform(10, 34)))
            idx += 1
        else:
            v = make_tri(rng.uniform(35, 85), rng.uniform(25, 65), rng.uniform(8, 60), rot_deg=rng.uniform(0, 360))
            pc = _poly(f"piece{idx}", rng.randint(2, 5), v)
            if pc:
                pieces.append(pc)
                idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_dpv_many_types_nfp_explosion(rng: random.Random) -> dict[str, Any]:
    """18-23 distinct complex polygon/circle types -> 64-88 kinds -> >4,000 NFP pairs exploding Phase-1 12s cutoff."""
    pieces = []
    n_types = rng.randint(18, 23)
    for i in range(n_types):
        rot = rng.uniform(11, 79)
        qty = rng.randint(1, 2)
        kind = i % 7
        if kind == 0:
            v = make_serrated_gear(rng.randint(12, 24), rng.uniform(55, 105), rng.uniform(36, 68), rot_deg=rot)
        elif kind == 1:
            v = make_fourier_curve(rng, rng.uniform(48, 95), rng.randint(48, 96), harmonics=5, wobble=0.28, rot_deg=rot)
        elif kind == 2:
            r_out = rng.uniform(60, 110)
            v = make_c_ring(r_out, r_out * 0.62, rng.uniform(60, 110), segs=22, rot_deg=rot)
        elif kind == 3:
            v = make_thin_comb(rng.uniform(110, 195), rng.uniform(100, 185), rng.uniform(16, 26), teeth=rng.randint(3, 4), rot_deg=rot)
        elif kind == 4:
            v = make_asymmetric_boomerang(rng.uniform(115, 210), rng.uniform(95, 180), rng.uniform(20, 36), rng.uniform(52, 128), rot_deg=rot)
        elif kind == 5:
            v = make_star(rng.randint(5, 9), rng.uniform(55, 100), rng.uniform(24, 46), rot_deg=rot)
        else:
            if rng.random() < 0.5:
                pieces.append(_circle(f"piece{i}", rng.randint(1, 3), rng.uniform(15, 58)))
                continue
            v = make_serrated_blade(rng.uniform(170, 340), rng.uniform(22, 42), rng.uniform(16, 32), rng.randint(5, 9), rot_deg=rot)
        pc = _poly(f"piece{i}", qty, v)
        if pc:
            pieces.append(pc)
    return {"L": L, "W": W, "pieces": pieces}


PLAN = [
    ("lnk", "LNK_82PCT_DENSITY_CLIFF", 250, build_lnk_82pct_cliff),
    ("lnk", "LNK_DIRECT_TRIG_HIGH_VERTEX", 250, build_lnk_direct_trig_high_vertex),
    ("lnk", "LNK_MULTI_SCALE_CIRCLES_CONCAVE", 250, build_lnk_circles_concave),
    ("lnk", "LNK_LONG_THIN_SWARM_360", 250, build_lnk_long_thin_swarm),
    ("dpv", "DPV_NON_90_ANGLE_TRAP", 250, build_dpv_non90_angle_trap),
    ("dpv", "DPV_OUTWARD_SIMPLIFY_SERRATION", 250, build_dpv_serration_anti_simplify),
    ("dpv", "DPV_POLYLABEL_THIN_CAVITY_TRAP", 250, build_dpv_polylabel_thin_cavity),
    ("dpv", "DPV_MANY_TYPES_NFP_EXPLOSION", 250, build_dpv_many_types_nfp_explosion),
]


def main() -> None:
    t0 = time.monotonic()
    rng = random.Random(20261214)
    manifest: list[dict[str, Any]] = []
    class_stats: dict[str, dict[str, Any]] = {}
    prefix_counters = {"lnk": 0, "dpv": 0}
    total_retries = 0

    for prefix, cls_name, count, builder in PLAN:
        u_vals, v_vals, q_vals, t_vals, c_vals = [], [], [], [], []
        cls_retries = 0
        for _ in range(count):
            while True:
                cand = builder(rng)
                ok, errs, metrics = ov.validate_test(cand)
                if ok:
                    idx = prefix_counters[prefix]
                    prefix_counters[prefix] += 1
                    fname = f"{prefix}_{idx:04d}.json"
                    (HERE / fname).write_text(json.dumps(cand, separators=(",", ":")), encoding="utf-8")
                    manifest.append({"file": fname, "target": prefix, "class": cls_name, **metrics})
                    u_vals.append(metrics["U"])
                    v_vals.append(metrics["max_verts"])
                    q_vals.append(metrics["total_qty"])
                    t_vals.append(metrics["types"])
                    c_vals.append(metrics["num_circles"])
                    break
                cls_retries += 1
                total_retries += 1
                if cls_retries > count * 50:
                    raise RuntimeError(f"Too many retries in {cls_name}: last errs={errs}")

        class_stats[cls_name] = {
            "target": prefix,
            "count": count,
            "retries_filtered_by_overfit": cls_retries,
            "avg_U": round(statistics.mean(u_vals), 2),
            "avg_types": round(statistics.mean(t_vals), 1),
            "max_verts": max(v_vals),
            "avg_pieces_per_set": round(statistics.mean(q_vals), 1),
            "tests_with_circles": sum(1 for x in c_vals if x > 0),
        }
        print(
            f"[Gen2] {cls_name:32s}: {count:3d} OK (filtered {cls_retries:4d}) | "
            f"avg_U={class_stats[cls_name]['avg_U']:5.2f} | types={class_stats[cls_name]['avg_types']:4.1f} | "
            f"max_v={class_stats[cls_name]['max_verts']:3d} | avg_qty={class_stats[cls_name]['avg_pieces_per_set']:4.1f} | "
            f"circles={class_stats[cls_name]['tests_with_circles']:3d}",
            flush=True,
        )

    total = prefix_counters["lnk"] + prefix_counters["dpv"]
    summary = {
        "total_tests": total,
        "lenamkhanh_tests": prefix_counters["lnk"],
        "dpvinh_tests": prefix_counters["dpv"],
        "total_filtered_by_overfit": total_retries,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "classes": class_stats,
    }
    (HERE / "manifest.json").write_text(
        json.dumps({"summary": summary, "tests": manifest}, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"\n[DONE] Generated & overfit-verified {total} tests ({prefix_counters['lnk']} lnk + {prefix_counters['dpv']} dpv) "
        f"in {summary['elapsed_s']}s (rejected {total_retries} invalid drafts).",
        flush=True,
    )


if __name__ == "__main__":
    main()
