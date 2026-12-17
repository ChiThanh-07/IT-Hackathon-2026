"""nest9/solver.py — Multi-Paradigm Cross-Domain 2D Irregular Nesting Optimizer (nest9, based on v8.22).

Kiến trúc tối ưu hóa đa mô hình (đóng gói độc lập trong nest9/):
  1. Geometric Feature Classifier + Minimum-Rotated-Rectangle (MRR) Grain-Line Alignment (Garment CAD)
  2. Unified Fast Warm-Start (0 tranh chấp CPU):
       - 2D FFT Raster No-Fit Polygon (Minkowski Sum via fftconvolve, binary search 1..U) trên mọi lớp bài
       - Tự động kích hoạt C++17 nest8 (4 luồng: 64-bit Bitboard + UCB1 + Direct O(1) Cavity Fill)
         khi mật độ khởi tạo < 68% U hoặc hình khối gần vuông (axis_ratio >= 0.85)
  3. Multi-Worker Tight-Separation Collision-Guided Strip Packing (spyrrow, num_workers=4, gap=1.006mm)
  4. Periodic Strip Tiling (m = 2, 3) + Hybrid Tile-and-Tail (Sheet-Metal Progressive Die) + Transposed Strip
  5. Mọi nghiệm đều qua kiểm duyệt độc lập nest9/verify.py (đảm bảo 0 lỗi Checker).
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
_STARTED=time.monotonic()

os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import numpy as np
import front,disks,oblique,contacts,specialize
from scipy.signal import fftconvolve
from shapely import box as shp_box, Point, Polygon, intersects_xy
from shapely.affinity import rotate as shp_rotate, translate as shp_translate
from shapely.ops import unary_union
import spyrrow

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import conv  # noqa: E402
import verify  # noqa: E402

NEST8_SRC = HERE / "nest8.cpp"
NEST8_BIN = HERE / ("nest8.exe" if os.name == "nt" else "nest8")
GAP_TILE = 1.012


def ensure_nest8_binary() -> Path | None:
    if NEST8_BIN.is_file():
        return NEST8_BIN
    if not NEST8_SRC.is_file():
        return None
    compiler = shutil.which("g++")
    if not compiler and os.name == "nt":
        fb = Path("C:/msys64/ucrt64/bin/g++.exe")
        if fb.is_file():
            compiler = str(fb)
    if not compiler:
        return None
    try:
        subprocess.run(
            [compiler, "-std=c++17", "-O3", "-march=native", "-pthread", str(NEST8_SRC), "-o", str(NEST8_BIN)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return NEST8_BIN if NEST8_BIN.is_file() else None
    except Exception:
        return None


def analyze_problem(problem: dict) -> dict:
    """Trích xuất đặc trưng hình học (< 8ms) để phân loại bài toán, căn chỉnh MRR và đo độ lõm."""
    L = float(problem["L"])
    W = float(problem["W"])
    pieces = problem["pieces"]
    a_set = 0.0
    has_circles = False
    max_verts = 0
    total_perim = 0.0
    axis_perim = 0.0
    poly_area_sum = 0.0
    hull_area_sum = 0.0
    mrr_shifts: dict[str, float] = {}

    for p in pieces:
        pid = p["id"]
        qty = int(p["quantity"])
        if "radius" in p:
            r = float(p["radius"])
            has_circles = True
            a_set += qty * math.pi * r * r
            mrr_shifts[pid] = 0.0
        else:
            verts = [(float(x), float(y)) for x, y in p["vertices"]]
            m = len(verts)
            max_verts = max(max_verts, m)
            poly = Polygon(verts)
            pa = float(poly.area)
            ha = float(poly.convex_hull.area)
            a_set += qty * pa
            poly_area_sum += qty * pa
            hull_area_sum += qty * max(pa, ha)
            for k in range(m):
                x1, y1 = verts[k]
                x2, y2 = verts[(k + 1) % m]
                el = math.hypot(x2 - x1, y2 - y1)
                ang = math.atan2(y2 - y1, x2 - x1)
                da = abs(math.fmod(ang + 8 * math.pi, math.pi / 2))
                da = min(da, math.pi / 2 - da)
                total_perim += el
                if da < 0.08:
                    axis_perim += el
            shift = 0.0
            try:
                rect = poly.minimum_rotated_rectangle
                if rect.geom_type == "Polygon":
                    coords = list(rect.exterior.coords)
                    best_el, best_ang = -1.0, 0.0
                    for k in range(min(4, len(coords) - 1)):
                        dx = coords[k + 1][0] - coords[k][0]
                        dy = coords[k + 1][1] - coords[k][1]
                        el = math.hypot(dx, dy)
                        if el > best_el:
                            best_el, best_ang = el, math.degrees(math.atan2(dy, dx))
                    shift = (-best_ang) % 180.0
                    if shift > 90.0:
                        shift -= 180.0
            except Exception:
                shift = 0.0
            mrr_shifts[pid] = round(shift, 4)

    axis_ratio = (axis_perim / total_perim) if total_perim > 1e-6 else 0.0
    avg_solidity = (poly_area_sum / hull_area_sum) if hull_area_sum > 1e-6 else 1.0
    u_bound = int(math.floor((L * W) / a_set + 1e-9)) if a_set > 0 else 0

    if has_circles and max_verts >= 12:
        pclass = "MIXED_CIRCLES"
    elif max_verts >= 110 or axis_ratio < 0.32:
        pclass = "HIGH_POLY_CURVED"
    else:
        pclass = "GARMENT_ORTH"

    return {
        "L": L,
        "W": W,
        "U": u_bound,
        "a_set": a_set,
        "has_circles": has_circles,
        "max_verts": max_verts,
        "axis_ratio": axis_ratio,
        "avg_solidity": avg_solidity,
        "mrr_shifts": mrr_shifts,
        "pclass": pclass,
    }


# ======================= ENGINE 1: 2D FFT RASTER NFP (MINKOWSKI SUM) =======================
class _RVariant:
    __slots__ = ("pid", "qty", "area", "radius", "verts", "w", "h", "mask", "pad")

    def __init__(self, pid, qty, area, radius, verts, w, h, mask, pad):
        self.pid = pid
        self.qty = qty
        self.area = area
        self.radius = radius
        self.verts = verts
        self.w = w
        self.h = h
        self.mask = mask
        self.pad = pad


def _build_raster_groups(problem: dict, meta: dict, step: float, turns: tuple[float, ...], use_mrr: bool) -> list[list[_RVariant]]:
    pad = 2
    margin = (step / math.sqrt(2.0) + 0.5005) / math.cos(math.pi / 32.0)
    groups = []
    for p in problem["pieces"]:
        pid = p["id"]
        qty = int(p["quantity"])
        is_circ = "radius" in p
        r = float(p["radius"]) if is_circ else 0.0
        area = math.pi * r * r if is_circ else float(Polygon(p["vertices"]).area)
        sh = meta["mrr_shifts"].get(pid, 0.0) if (use_mrr and not is_circ) else 0.0
        angles = (0.0,) if is_circ else tuple((a + sh) % 360.0 for a in turns)

        variants: list[_RVariant] = []
        for ang in angles:
            if is_circ:
                bw = bh = 2.0 * r
                verts = ()
                shape = Point(r, r).buffer(r + margin, quad_segs=8)
            else:
                rad = math.radians(ang)
                c, s = round(math.cos(rad), 15), round(math.sin(rad), 15)
                rot = [(vx * c - vy * s, vx * s + vy * c) for vx, vy in p["vertices"]]
                xs = [pt[0] for pt in rot]
                ys = [pt[1] for pt in rot]
                lx, by = min(xs), min(ys)
                verts = tuple((vx - lx, vy - by) for vx, vy in rot)
                bw, bh = max(xs) - lx, max(ys) - by
                shape = Polygon(verts).buffer(margin, quad_segs=8)
            gx = step * np.arange(-pad, math.ceil(bw / step) + pad + 1)
            gy = step * np.arange(-pad, math.ceil(bh / step) + pad + 1)
            mask = intersects_xy(shape, gx[:, None], gy[None, :]).astype(np.float32)
            if any(abs(bw - old.w) < 1e-6 and abs(bh - old.h) < 1e-6 and np.array_equal(mask, old.mask) for old in variants):
                continue
            variants.append(_RVariant(pid, qty, area, r, verts, bw, bh, mask, pad))
        if variants:
            groups.append(variants)
    return groups


def _paint_nfp(blocked: np.ndarray, fixed: _RVariant, moving: _RVariant, gx: int, gy: int, cache: dict) -> None:
    key = (fixed, moving)
    nfp = cache.get(key)
    if nfp is None:
        nfp = fftconvolve(fixed.mask, moving.mask[::-1, ::-1]) > 0.5
        cache[key] = nfp
    x0 = gx - moving.mask.shape[0] + 1
    y0 = gy - moving.mask.shape[1] + 1
    l, r = max(x0, 0), min(x0 + nfp.shape[0], blocked.shape[0])
    b, t = max(y0, 0), min(y0 + nfp.shape[1], blocked.shape[1])
    if l < r and b < t:
        blocked[l:r, b:t] |= nfp[l - x0 : r - x0, b - y0 : t - y0]


def _pack_fft_raster(
    span: float,
    depth: float,
    groups: list[list[_RVariant]],
    step: float,
    target: int,
    cache: dict,
    deadline: float,
    width_bias: float = 0.0,
    transposed: bool = False,
    fabric_L: float = 0.0,
) -> dict | None:
    occupied: list[tuple[_RVariant, int, int]] = []
    placements = []
    for group in groups:
        grids: dict[_RVariant, np.ndarray] = {}
        for var in group:
            xs = 1 + math.floor((span - var.w + 1e-8) / step)
            ys = 1 + math.floor((depth - var.h + 1e-8) / step)
            if xs <= 0 or ys <= 0:
                continue
            grid = np.zeros((xs, ys), dtype=bool)
            for fx, fgx, fgy in occupied:
                if time.monotonic() >= deadline:
                    return None
                _paint_nfp(grid, fx, var, fgx, fgy, cache)
            grids[var] = grid
        if not grids:
            return None
        qty = group[0].qty
        x_start = 0
        frontiers = dict.fromkeys(grids, 0) if width_bias else {}
        for copy_idx in range(qty * target):
            if time.monotonic() >= deadline:
                return None
            best = None
            best_score = (math.inf, math.inf)
            for var, grid in grids.items():
                start = frontiers[var] if width_bias else x_start
                pen = width_bias * var.w / step if width_bias else 0.0
                if best is None:
                    x_end = grid.shape[0]
                elif width_bias:
                    x_end = math.floor(best_score[0] - pen) + 1
                else:
                    x_end = best[0] + 1
                if x_end <= start:
                    continue
                win = grid[start:x_end]
                if win.size:
                    idx = int(np.argmin(win))
                    if not win.flat[idx]:
                        dx, gy = divmod(idx, grid.shape[1])
                        if width_bias:
                            frontiers[var] = dx + start
                        sc = (dx + start + pen, gy)
                        if sc < best_score:
                            best = (dx + start, gy, var)
                            best_score = sc
                    elif width_bias:
                        frontiers[var] = min(x_end, grid.shape[0])
            if best is None:
                return None
            bgx, bgy, bvar = best
            if not width_bias:
                x_start = bgx
            occupied.append((bvar, bgx, bgy))
            for other_var, other_grid in grids.items():
                _paint_nfp(other_grid, bvar, other_var, bgx, bgy, cache)
            px, py = bgx * step, bgy * step
            sid = copy_idx // qty + 1
            if bvar.radius > 0:
                cx, cy = px + bvar.radius, py + bvar.radius
                if transposed:
                    cx, cy = fabric_L - cy, cx
                placements.append({"set_id": sid, "piece_id": bvar.pid, "center": [round(cx, 9), round(cy, 9)]})
            else:
                pts = []
                for vx, vy in bvar.verts:
                    rx, ry = px + vx, py + vy
                    if transposed:
                        rx, ry = fabric_L - ry, rx
                    pts.append([round(rx, 9), round(ry, 9)])
                placements.append({"set_id": sid, "piece_id": bvar.pid, "vertices": pts})
    return {"placements": placements}


def _run_fft_raster_stage(
    inp_path: Path,
    problem: dict,
    meta: dict,
    best_n: int,
    deadline: float,
    tmp_dir: Path,
    save_fn,
) -> int:
    L, W, U = meta["L"], meta["W"], meta["U"]
    if best_n >= U or time.monotonic() >= deadline:
        return best_n
    base_step = max(6.0, round(min(L, W) / 115.0, 1))
    fine_step = max(4.5, round(min(L, W) / 155.0, 1))
    has_mrr_tilt = any(abs(v) >= 1.5 for v in meta["mrr_shifts"].values())
    configs = [
        (base_step, (0.0, 180.0), False, False, 0.0, "FFT-horiz"),
        (base_step, (0.0, 90.0, 180.0, 270.0), False, False, 0.5, "FFT-orth4"),
        (base_step, (0.0, 90.0, 180.0, 270.0), False, True, 0.0, "FFT-trans"),
        (fine_step, (0.0, 180.0), False, False, 0.0, "FFT-fineH"),
        (fine_step, (0.0, 90.0, 180.0, 270.0), False, False, 0.5, "FFT-fine4"),
    ]
    if has_mrr_tilt:
        configs.insert(2, (base_step, (0.0, 180.0), True, False, 0.0, "FFT-mrrH"))
    for step, turns, use_mrr, transposed, wbias, tag in configs:
        if time.monotonic() >= deadline or best_n >= U:
            break
        groups = _build_raster_groups(problem, meta, step, turns, use_mrr)
        if not groups:
            continue
        groups.sort(key=lambda g: g[0].area, reverse=True)
        span, depth = (W, L) if transposed else (L, W)
        cache: dict = {}
        if best_n < int(U * 0.72):
            lo, hi = max(1, best_n + 1), U
            while lo <= hi and time.monotonic() < deadline:
                mid = (lo + hi) // 2
                sol = _pack_fft_raster(span, depth, groups, step, mid, cache, deadline, wbias, transposed, L)
                if sol is not None:
                    chk = _verify_in_memory(inp_path, sol, tmp_dir)
                    if chk["valid"] and chk["n"] == mid:
                        save_fn(sol, chk, tag)
                        best_n = max(best_n, mid)
                        lo = mid + 1
                        continue
                hi = mid - 1
        else:
            while best_n < U and time.monotonic() < deadline:
                target = best_n + 1
                sol = _pack_fft_raster(span, depth, groups, step, target, cache, deadline, wbias, transposed, L)
                if sol is None:
                    break
                chk = _verify_in_memory(inp_path, sol, tmp_dir)
                if chk["valid"] and chk["n"] == target:
                    save_fn(sol, chk, tag)
                    best_n = target
                else:
                    break
    return best_n


# ======================= ENGINE 2A: 2-PHASE HOST-FIRST TILING + 2D FFT CAVITY INJECTION =======================
def _inject_guests_fft(
    problem: dict,
    host_sol: dict,
    tile_len: float,
    strip_h: float,
    k_sets: int,
    guest_ids: list[str],
    gap: float = 1.035,
    step: float = 3.0,
) -> tuple[dict | None, str | None]:
    """Inject k_sets copies of guest pieces into empty cavities/gaps of host_sol within [0, tile_len] x [0, strip_h].

    Uses 2D FFT Raster convolution for fast polygon placement + exact Shapely verification, and exact
    Minkowski erosion for circle guests. Returns (full_sol, None) on success or (None, failed_pid) on miss.
    """
    pmap = {p["id"]: p for p in problem["pieces"]}
    occ_bufs = []
    for pl in host_sol["placements"]:
        if "center" in pl:
            cx, cy = pl["center"]
            r = float(pmap[pl["piece_id"]]["radius"])
            occ_bufs.append(Point(cx, cy).buffer(r + gap, quad_segs=32))
        else:
            occ_bufs.append(Polygon(pl["vertices"]).buffer(gap, quad_segs=16))
    occ_buf = unary_union(occ_bufs)
    fabric_box = shp_box(0.0, 0.0, tile_len, strip_h)
    free_space = fabric_box.difference(occ_buf)
    if free_space.is_empty:
        return None, guest_ids[0] if guest_ids else None

    nx = int(math.floor(tile_len / step)) + 1
    ny = int(math.floor(strip_h / step)) + 1
    gx = np.arange(nx, dtype=np.float64) * step
    gy = np.arange(ny, dtype=np.float64) * step
    blocked = intersects_xy(occ_buf, gx[:, None], gy[None, :]).astype(np.float32)

    # Place guests with largest convex-hull footprint FIRST so bulky/concave guests claim wide cavities
    guest_list = []
    for pid in guest_ids:
        p = pmap[pid]
        is_c = "radius" in p
        if is_c:
            r = float(p["radius"])
            hull_a = math.pi * r * r
        else:
            hull_a = float(Polygon(p["vertices"]).convex_hull.area)
        guest_list.append((hull_a, pid, p, is_c))
    guest_list.sort(key=lambda x: x[0], reverse=True)

    new_placements = list(host_sol["placements"])
    for _hull_a, pid, p, is_c in guest_list:
        qty = int(p["quantity"])
        total_copies = qty * k_sets
        if is_c:
            r = float(p["radius"])
            for idx in range(total_copies):
                sid = idx // qty + 1
                cand_region = free_space.buffer(-(r + 0.03), quad_segs=32)
                if cand_region.is_empty:
                    return None, pid
                polys = (
                    [cand_region]
                    if cand_region.geom_type == "Polygon"
                    else [g for g in cand_region.geoms if g.geom_type == "Polygon"]
                )
                if not polys:
                    pt = cand_region.representative_point()
                else:
                    polys.sort(key=lambda g: g.area)
                    g = polys[0]
                    pt = g.representative_point()
                    best_c = min(list(g.exterior.coords), key=lambda c: (c[0], c[1]))
                    dx, dy = pt.x - best_c[0], pt.y - best_c[1]
                    d = math.hypot(dx, dy)
                    if d > 1e-4:
                        cand_pt = Point(best_c[0] + dx * min(0.5, 0.2 / d), best_c[1] + dy * min(0.5, 0.2 / d))
                        if g.contains(cand_pt):
                            pt = cand_pt
                cx, cy = float(pt.x), float(pt.y)
                gp_buf = Point(cx, cy).buffer(r + gap, quad_segs=32)
                new_placements.append({"set_id": sid, "piece_id": pid, "center": [round(cx, 9), round(cy, 9)]})
                free_space = free_space.difference(gp_buf)
                bx0, by0, bx1, by1 = gp_buf.bounds
                ix0, ix1 = max(0, int(bx0 // step)), min(nx, int(bx1 // step) + 2)
                iy0, iy1 = max(0, int(by0 // step)), min(ny, int(by1 // step) + 2)
                if ix0 < ix1 and iy0 < iy1:
                    blocked[ix0:ix1, iy0:iy1] = np.maximum(
                        blocked[ix0:ix1, iy0:iy1],
                        intersects_xy(gp_buf, gx[ix0:ix1, None], gy[None, iy0:iy1]).astype(np.float32),
                    )
        else:
            verts = [(float(x), float(y)) for x, y in p["vertices"]]
            base_poly = Polygon(verts)
            cx0, cy0 = float(base_poly.centroid.x), float(base_poly.centroid.y)
            variants = []
            for k_ang in range(16):
                deg = k_ang * 22.5
                rad = math.radians(deg)
                cc, ss = math.cos(rad), math.sin(rad)
                rv_raw = [((vx - cx0) * cc - (vy - cy0) * ss, (vx - cx0) * ss + (vy - cy0) * cc) for vx, vy in verts]
                lx = min(v[0] for v in rv_raw)
                ly = min(v[1] for v in rv_raw)
                rv = [(v[0] - lx, v[1] - ly) for v in rv_raw]
                rp0 = Polygon(rv)
                bw, bh = float(rp0.bounds[2]), float(rp0.bounds[3])
                mx = int(math.ceil(bw / step)) + 1
                my = int(math.ceil(bh / step)) + 1
                if mx >= nx or my >= ny:
                    continue
                mgx = np.arange(mx, dtype=np.float64) * step
                mgy = np.arange(my, dtype=np.float64) * step
                mask = intersects_xy(rp0.buffer(step * 0.25, quad_segs=4), mgx[:, None], mgy[None, :]).astype(np.float32)
                variants.append((rp0, rv, bw, bh, mask[::-1, ::-1]))

            for idx in range(total_copies):
                sid = idx // qty + 1
                placed = None
                for rp0, rv, bw, bh, mask_rev in variants:
                    conv_map = fftconvolve(blocked, mask_rev, mode="valid")
                    max_ix = int(math.floor((tile_len - bw - 0.05) / step))
                    max_iy = int(math.floor((strip_h - bh - 0.05) / step))
                    if max_ix < 0 or max_iy < 0:
                        continue
                    sub = conv_map[: max_ix + 1, : max_iy + 1]
                    zeros = np.argwhere(sub < 0.5)
                    if len(zeros) == 0:
                        continue
                    step_z = max(1, len(zeros) // 14)
                    for zi in range(0, len(zeros), step_z):
                        ix, iy = int(zeros[zi, 0]), int(zeros[zi, 1])
                        fx, fy = ix * step, iy * step
                        cand = shp_translate(rp0, fx, fy)
                        if free_space.contains(cand):
                            placed = (cand, [[round(fx + vx, 9), round(fy + vy, 9)] for vx, vy in rv])
                            break
                    if placed is not None:
                        break
                if placed is None:
                    return None, pid
                gp, gpts = placed
                gp_buf = gp.buffer(gap, quad_segs=16)
                new_placements.append({"set_id": sid, "piece_id": pid, "vertices": gpts})
                free_space = free_space.difference(gp_buf)
                bx0, by0, bx1, by1 = gp_buf.bounds
                ix0, ix1 = max(0, int(bx0 // step)), min(nx, int(bx1 // step) + 2)
                iy0, iy1 = max(0, int(by0 // step)), min(ny, int(by1 // step) + 2)
                if ix0 < ix1 and iy0 < iy1:
                    blocked[ix0:ix1, iy0:iy1] = np.maximum(
                        blocked[ix0:ix1, iy0:iy1],
                        intersects_xy(gp_buf, gx[ix0:ix1, None], gy[None, iy0:iy1]).astype(np.float32),
                    )
    return {"placements": new_placements}, None


def _run_host_guest_2phase_stage(
    inp_path: Path,
    problem: dict,
    meta: dict,
    best_n: int,
    stage_deadline: float,
    tmp_dir: Path,
    n_workers: int,
    seed: int,
    save_fn,
) -> int:
    """2-Phase Host-First Periodic Tiling + 2D FFT Cavity Injection for deep concave Host-Guest problems.

    Phase 1 packs a small k-set tile (k=2..4) of ONLY the large concave Hosts so spyrrow discovers deep
    Host-Host interlocking without distraction from tiny guests. Phase 2 injects all small Guests into the
    resulting cavities/gaps via 2D FFT Raster convolution (<0.5s) and tiles the unit m times (+ optional tail).
    """
    if meta.get("avg_solidity", 1.0) >= 0.78 or best_n >= meta["U"] or time.monotonic() >= stage_deadline - 4.0:
        return best_n
    L, W, U = meta["L"], meta["W"], meta["U"]

    p_stats = []
    for p in problem["pieces"]:
        if "radius" in p:
            r = float(p["radius"])
            a = math.pi * r * r
            ha = a
        else:
            poly = Polygon(p["vertices"])
            a = float(poly.area)
            ha = float(poly.convex_hull.area)
        p_stats.append((p["id"], int(p["quantity"]), a, ha))
    if len(p_stats) < 2:
        return best_n
    max_a = max(x[2] for x in p_stats)
    max_ha = max(x[3] for x in p_stats)

    host_ids = {pid for pid, _q, a, ha in p_stats if a >= 0.25 * max_a or ha >= 0.25 * max_ha}
    guest_ids = [pid for pid, _q, a, ha in p_stats if pid not in host_ids]
    guest_qty_set = sum(q for pid, q, _a, _ha in p_stats if pid in guest_ids)
    guest_area_set = sum(q * a for pid, q, a, _ha in p_stats if pid in guest_ids)
    if not host_ids or not guest_ids or guest_qty_set < 2 or guest_area_set >= 0.35 * meta["a_set"]:
        return best_n

    promoted: set[str] = set()
    schedule = [(2, "free"), (3, "free"), (2, "step45"), (3, "step45")]
    if U >= 18:
        schedule.append((4, "free"))

    run_idx = 0
    for k, mode in schedule:
        rem = stage_deadline - time.monotonic()
        if rem < 4.5 or best_n >= U or not guest_ids:
            break
        if k > U:
            continue
        cur_host_prob = {"L": L, "W": W, "pieces": [p for p in problem["pieces"] if p["id"] in host_ids]}
        cur_host_meta = analyze_problem(cur_host_prob)
        bud = max(5, min(10, int(rem - 2.0)))
        try:
            inst = _build_spyrrow_instance(cur_host_prob, cur_host_meta, k, W - 0.008, mode, 32)
            cfg = spyrrow.StripPackingConfig(
                early_termination=True,
                total_computation_time=bud,
                num_workers=n_workers,
                min_items_separation=1.006,
                poly_simpl_tolerance=0.001,
                seed=int(seed * 733 + run_idx * 41 + 7),
            )
            res = inst.solve(cfg)
        except Exception:
            run_idx += 1
            continue
        run_idx += 1
        hsol, hlen = _export_spyrrow_layout(res.placed_items, cur_host_prob)
        if hsol is None or hlen <= 10.0:
            continue

        m = int((L + GAP_TILE) // (hlen + GAP_TILE))
        if m < 1:
            continue
        base_n = m * k
        base_used = m * hlen + (m - 1) * GAP_TILE
        rem_tail = L - base_used - GAP_TILE
        est_tail = int(rem_tail // max(1.0, (hlen / k) * 0.90)) if rem_tail > 40.0 else 0
        if base_n + est_tail <= best_n:
            continue

        full_tile, fail_pid = _inject_guests_fft(problem, hsol, hlen, W, k, guest_ids, gap=1.035, step=3.0)
        if full_tile is None:
            # Adaptive guest promotion: if a bulky guest failed, move it into host_ids for subsequent runs
            if fail_pid and fail_pid not in promoted and len(guest_ids) >= 2:
                promoted.add(fail_pid)
                host_ids.add(fail_pid)
                guest_ids = [pid for pid in guest_ids if pid != fail_pid]
                # Immediately retry this (k, mode) once if time permits
                if (stage_deadline - time.monotonic()) >= 6.0:
                    cur_host_prob = {"L": L, "W": W, "pieces": [p for p in problem["pieces"] if p["id"] in host_ids]}
                    cur_host_meta = analyze_problem(cur_host_prob)
                    try:
                        inst2 = _build_spyrrow_instance(cur_host_prob, cur_host_meta, k, W - 0.008, mode, 32)
                        cfg2 = spyrrow.StripPackingConfig(
                            early_termination=True,
                            total_computation_time=max(5, min(9, int(stage_deadline - time.monotonic() - 2.0))),
                            num_workers=n_workers,
                            min_items_separation=1.006,
                            poly_simpl_tolerance=0.001,
                            seed=int(seed * 733 + run_idx * 41 + 99),
                        )
                        res2 = inst2.solve(cfg2)
                        hsol2, hlen2 = _export_spyrrow_layout(res2.placed_items, cur_host_prob)
                        if hsol2 is not None and hlen2 > 10.0:
                            m2 = int((L + GAP_TILE) // (hlen2 + GAP_TILE))
                            if m2 >= 1 and m2 * k > best_n:
                                ft2, _ = _inject_guests_fft(problem, hsol2, hlen2, W, k, guest_ids, gap=1.035, step=3.0)
                                if ft2 is not None:
                                    tiled2 = _tile_layout(ft2, k, hlen2, m2)
                                    chk2 = _verify_in_memory(inp_path, tiled2, tmp_dir)
                                    if save_fn(tiled2, chk2, f"HG2P-{m2}x{k}-{mode}"):
                                        best_n = max(best_n, chk2["n"])
                    except Exception:
                        pass
            continue

        tiled = _tile_layout(full_tile, k, hlen, m)
        if base_n > best_n:
            chk = _verify_in_memory(inp_path, tiled, tmp_dir)
            if save_fn(tiled, chk, f"HG2P-{m}x{k}-{mode}"):
                best_n = max(best_n, chk["n"])

        # Optional Host-Guest Tile-and-Tail if leftover strip length can fit >= 1 extra set
        if rem_tail >= 0.72 * (hlen / k) and base_n < U and (stage_deadline - time.monotonic()) >= 4.0:
            max_tk = min(k - 1, U - base_n)
            for tail_k in range(max_tk, 0, -1):
                if base_n + tail_k <= best_n or (stage_deadline - time.monotonic()) < 3.5:
                    break
                try:
                    t_inst = _build_spyrrow_instance(cur_host_prob, cur_host_meta, tail_k, W - 0.008, mode, 32)
                    t_cfg = spyrrow.StripPackingConfig(
                        early_termination=True,
                        total_computation_time=3,
                        num_workers=n_workers,
                        min_items_separation=1.006,
                        poly_simpl_tolerance=0.001,
                        seed=int(seed * 733 + run_idx * 17 + tail_k),
                    )
                    t_res = t_inst.solve(t_cfg)
                except Exception:
                    continue
                tsol, tlen = _export_spyrrow_layout(t_res.placed_items, cur_host_prob)
                if tsol is not None and tlen <= rem_tail + 0.02:
                    ft_tail, _ = _inject_guests_fft(problem, tsol, tlen, W, tail_k, guest_ids, gap=1.035, step=3.0)
                    if ft_tail is not None:
                        merged = _merge_tile_and_tail(tiled, base_n, base_used, ft_tail)
                        chk_m = _verify_in_memory(inp_path, merged, tmp_dir)
                        if save_fn(merged, chk_m, f"HG2P-{m}x{k}+{tail_k}"):
                            best_n = max(best_n, chk_m["n"])
                            break
    return best_n


# ======================= ENGINE 2 & 3: MULTI-WORKER SPYRROW + PERIODIC TILING =======================
def _build_spyrrow_instance(
    problem: dict,
    meta: dict,
    target_sets: int,
    strip_height: float,
    angle_mode: str,
    circle_segs: int = 32,
) -> spyrrow.StripPackingInstance:
    items = []
    for p in problem["pieces"]:
        pid = p["id"]
        qty = int(p["quantity"]) * target_sets
        if "radius" in p:
            r = float(p["radius"])
            segs = 16 if r <= 22.0 else (64 if r >= 100.0 else circle_segs)
            r_out = r / math.cos(math.pi / segs)
            contour = [
                (r_out * math.cos((i+.5) * math.tau / segs), r_out * math.sin((i+.5) * math.tau / segs))
                for i in range(segs)
            ]
            angles = [0.0]
        else:
            contour = [(float(x), float(y)) for x, y in p["vertices"]]
            sh = meta["mrr_shifts"].get(pid, 0.0)
            if angle_mode == "fit":
                cache=meta.setdefault("fit_angles",{})
                key=pid,strip_height
                if key not in cache:
                    a=(oblique.orientations(contour,strip_height) if len(contour)<=64 else front.angles(contour,strip_height))
                    cache[key]=sorted({round((math.degrees(t)+b)%360,11) for t in a for b in (0,180)})
                angles=cache[key]
            elif angle_mode == "horiz":
                angles = [0.0, 180.0]
            elif angle_mode == "mrr_horiz":
                angles = sorted({round((a + sh) % 360.0, 3) for a in (0.0, 180.0)})
            elif angle_mode == "orth4":
                angles = [0.0, 90.0, 180.0, 270.0]
            elif angle_mode == "mrr4":
                angles = sorted({round((a + sh) % 360.0, 3) for a in (0.0, 90.0, 180.0, 270.0)})
            elif angle_mode == "step45":
                angles = [float(a) for a in range(0, 360, 45)]
            elif angle_mode == "step30":
                angles = [float(a) for a in range(0, 360, 30)]
            elif angle_mode == "free":
                angles = None
            else:
                angles = [0.0, 90.0, 180.0, 270.0]
        items.append(spyrrow.Item(pid, contour, qty, angles))
    return spyrrow.StripPackingInstance("v8", strip_height, items)


def _export_spyrrow_layout(
    placed_items,
    problem: dict,
    transposed: bool = False,
    fabric_L: float = 0.0,
    max_strip_h: float | None = None,
) -> tuple[dict | None, float]:
    pmap = {p["id"]: p for p in problem["pieces"]}
    counts = Counter()
    raw = []
    min_x, min_y, max_x, max_y = math.inf, math.inf, -math.inf, -math.inf

    for item in placed_items:
        if item.reflected:
            return None, math.inf
        p = pmap[item.id]
        rad = math.radians(item.rotation)
        c, s = math.cos(rad), math.sin(rad)
        tx, ty = item.translation
        sid = counts[item.id] // int(p["quantity"]) + 1
        counts[item.id] += 1
        entry = {"set_id": sid, "piece_id": item.id}
        if "radius" in p:
            r = float(p["radius"])
            entry["center"] = [tx, ty]
            min_x = min(min_x, tx - r)
            min_y = min(min_y, ty - r)
            max_x = max(max_x, tx + r)
            max_y = max(max_y, ty + r)
        else:
            pts = [[tx + vx * c - vy * s, ty + vx * s + vy * c] for vx, vy in p["vertices"]]
            entry["vertices"] = pts
            for px, py in pts:
                if px < min_x:
                    min_x = px
                if py < min_y:
                    min_y = py
                if px > max_x:
                    max_x = px
                if py > max_y:
                    max_y = py
        raw.append(entry)

    if not raw:
        return {"placements": []}, 0.0
    if max_strip_h is not None and (max_y - min_y) > max_strip_h + 1e-6:
        return None, math.inf

    for entry in raw:
        if "center" in entry:
            x = entry["center"][0] - min_x
            y = entry["center"][1] - min_y
            if transposed:
                x, y = fabric_L - y, x
            entry["center"] = [round(x, 9), round(y, 9)]
        else:
            new_pts = []
            for px, py in entry["vertices"]:
                x = px - min_x
                y = py - min_y
                if transposed:
                    x, y = fabric_L - y, x
                new_pts.append([round(x, 9), round(y, 9)])
            entry["vertices"] = new_pts

    return {"placements": raw}, (max_x - min_x)


def _tile_layout(tile_sol: dict, k_sets: int, tile_len: float, m: int) -> dict:
    stride = tile_len + GAP_TILE
    out = []
    for c in range(m):
        dx = c * stride
        for pl in tile_sol["placements"]:
            item = {"set_id": int(pl["set_id"]) + c * k_sets, "piece_id": pl["piece_id"]}
            if "center" in pl:
                item["center"] = [round(pl["center"][0] + dx, 9), round(pl["center"][1], 9)]
            else:
                item["vertices"] = [[round(x + dx, 9), round(y, 9)] for x, y in pl["vertices"]]
            out.append(item)
    return {"placements": out}


def _merge_tile_and_tail(tile_sol: dict, base_n: int, base_len: float, tail_sol: dict) -> dict:
    dx = base_len + GAP_TILE
    out = list(tile_sol["placements"])
    for pl in tail_sol["placements"]:
        item = {"set_id": int(pl["set_id"]) + base_n, "piece_id": pl["piece_id"]}
        if "center" in pl:
            item["center"] = [round(pl["center"][0] + dx, 9), round(pl["center"][1], 9)]
        else:
            item["vertices"] = [[round(x + dx, 9), round(y, 9)] for x, y in pl["vertices"]]
        out.append(item)
    return {"placements": out}


def _flip180_layout(sol: dict, ulen: float, W: float) -> dict:
    out = []
    for pl in sol["placements"]:
        it = {"set_id": pl["set_id"], "piece_id": pl["piece_id"]}
        if "center" in pl:
            it["center"] = [round(ulen - pl["center"][0], 9), round(W - pl["center"][1], 9)]
        else:
            it["vertices"] = [[round(ulen - x, 9), round(W - y, 9)] for x, y in pl["vertices"]]
        out.append(it)
    return {"placements": out}


def _compute_block_profiles(
    problem: dict,
    sol: dict,
    ulen: float,
    W: float,
    dy: float = 0.5,
    pad: float = 0.54,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute conservative left/right x-profiles on a 0.5mm y-grid for fast 0/180 seam nesting."""
    pmap = {p["id"]: p for p in problem["pieces"]}
    ny = int(math.ceil(W / dy)) + 1
    lprof = np.full(ny, math.inf, dtype=np.float64)
    rprof = np.full(ny, -math.inf, dtype=np.float64)
    for pl in sol["placements"]:
        if "center" in pl:
            cx, cy = pl["center"]
            r = float(pmap[pl["piece_id"]]["radius"]) + pad
            i0 = max(0, int(math.floor((cy - r) / dy)))
            i1 = min(ny - 1, int(math.ceil((cy + r) / dy)))
            if i0 <= i1:
                ys = np.arange(i0, i1 + 1, dtype=np.float64) * dy
                dx = np.sqrt(np.maximum(0.0, r * r - (ys - cy) ** 2))
                lprof[i0 : i1 + 1] = np.minimum(lprof[i0 : i1 + 1], cx - dx)
                rprof[i0 : i1 + 1] = np.maximum(rprof[i0 : i1 + 1], cx + dx)
        else:
            verts = pl["vertices"]
            nv = len(verts)
            for i in range(nv):
                x1, y1 = verts[i]
                x2, y2 = verts[(i + 1) % nv]
                ymin, ymax = (y1, y2) if y1 <= y2 else (y2, y1)
                i0 = max(0, int(math.floor((ymin - pad) / dy)))
                i1 = min(ny - 1, int(math.ceil((ymax + pad) / dy)))
                if i0 > i1:
                    continue
                if abs(y2 - y1) < 1e-9:
                    xmin, xmax = min(x1, x2) - pad, max(x1, x2) + pad
                    lprof[i0 : i1 + 1] = np.minimum(lprof[i0 : i1 + 1], xmin)
                    rprof[i0 : i1 + 1] = np.maximum(rprof[i0 : i1 + 1], xmax)
                else:
                    ys = np.arange(i0, i1 + 1, dtype=np.float64) * dy
                    t_lo = np.clip((ys - pad - y1) / (y2 - y1), 0.0, 1.0)
                    t_hi = np.clip((ys + pad - y1) / (y2 - y1), 0.0, 1.0)
                    xa = x1 + t_lo * (x2 - x1)
                    xb = x1 + t_hi * (x2 - x1)
                    lprof[i0 : i1 + 1] = np.minimum(lprof[i0 : i1 + 1], np.minimum(xa, xb) - pad)
                    rprof[i0 : i1 + 1] = np.maximum(rprof[i0 : i1 + 1], np.maximum(xa, xb) + pad)
    return lprof, rprof


def _seam_stride(r_prev: np.ndarray, l_next: np.ndarray, fallback: float) -> float:
    mask = np.isfinite(r_prev) & np.isfinite(l_next)
    if not np.any(mask):
        return fallback
    st = float(np.max(r_prev[mask] - l_next[mask]))
    return max(0.0, min(fallback, st))


def _assemble_block_sequence(
    seq_items: list[tuple[int, float, dict, dict, tuple, tuple]],
    L: float,
    gap: float = GAP_TILE,
    use_seams: bool = True,
) -> tuple[float, dict | None]:
    """Assemble a sequence of blocks using optimal 0/180 orientation DP + seam sliding (or straight gap)."""
    m = len(seq_items)
    if m == 0:
        return 0.0, None
    # Each item: (k, ulen, sol0, sol180, (lp0, rp0), (lp1, rp1))
    if use_seams and m >= 2:
        # 2-state DP over orientations ori in {0, 1} to minimize total span
        dp_x = [[0.0, 0.0] for _ in range(m)]
        parent = [[0, 0] for _ in range(m)]
        dp_x[0][0] = 0.0
        dp_x[0][1] = 0.0
        for i in range(1, m):
            prev_ulen = seq_items[i - 1][1]
            p_profs = (seq_items[i - 1][4], seq_items[i - 1][5])
            c_profs = (seq_items[i][4], seq_items[i][5])
            fb = prev_ulen + gap
            for co in (0, 1):
                best_val = math.inf
                best_po = 0
                for po in (0, 1):
                    st = _seam_stride(p_profs[po][1], c_profs[co][0], fb)
                    cand = dp_x[i - 1][po] + st
                    if cand < best_val:
                        best_val = cand
                        best_po = po
                dp_x[i][co] = best_val
                parent[i][co] = best_po
        last_ulen = seq_items[-1][1]
        end_ori = 0 if dp_x[-1][0] <= dp_x[-1][1] else 1
        total_len = dp_x[-1][end_ori] + last_ulen
        if total_len <= L + 1e-6:
            oris = [0] * m
            oris[-1] = end_ori
            for i in range(m - 1, 0, -1):
                oris[i - 1] = parent[i][oris[i]]
            out = []
            set_off = 0
            for i in range(m):
                k, _ulen, sol0, sol180, _p0, _p1 = seq_items[i]
                sol = sol0 if oris[i] == 0 else sol180
                dx = dp_x[i][oris[i]]
                for pl in sol["placements"]:
                    item = {"set_id": int(pl["set_id"]) + set_off, "piece_id": pl["piece_id"]}
                    if "center" in pl:
                        item["center"] = [round(pl["center"][0] + dx, 9), round(pl["center"][1], 9)]
                    else:
                        item["vertices"] = [[round(x + dx, 9), round(y, 9)] for x, y in pl["vertices"]]
                    out.append(item)
                set_off += k
            return total_len, {"placements": out}

    # Straight-wall fallback
    out = []
    cur_x = 0.0
    set_off = 0
    for pos, (k, ulen, sol0, _sol180, _p0, _p1) in enumerate(seq_items):
        if pos > 0:
            cur_x += gap
        for pl in sol0["placements"]:
            item = {"set_id": int(pl["set_id"]) + set_off, "piece_id": pl["piece_id"]}
            if "center" in pl:
                item["center"] = [round(pl["center"][0] + cur_x, 9), round(pl["center"][1], 9)]
            else:
                item["vertices"] = [[round(x + cur_x, 9), round(y, 9)] for x, y in pl["vertices"]]
            out.append(item)
        cur_x += ulen
        set_off += k
    if cur_x > L + 1e-6:
        return math.inf, None
    return cur_x, {"placements": out}


def _compose_block_pool(
    block_pool: dict[int, dict],
    L: float,
    U: int,
    gap: float = GAP_TILE,
) -> tuple[int, float, list[int], dict | None, dict | None]:
    """Unbounded knapsack DP over verified k-kit blocks + 0/180 edge-profile seam nesting.

    Returns (best_kits, total_used_len, seq_ks, seam_sol, straight_sol).
    """
    if not block_pool:
        return 0, 0.0, [], None, None
    scale = 2  # 0.5 mm quantization
    cap = int(math.floor((L + gap) * scale))
    items = []
    for k, blk in block_pool.items():
        ulen = blk["ulen"]
        if k < 1 or ulen <= 0.0 or ulen > L:
            continue
        # Use effective self-seam stride as optimistic DP cost so seam-compressed n+1 is discovered!
        eff_stride = blk.get("self_stride", ulen + gap)
        cost = max(1, int(math.ceil(eff_stride * scale)))
        if cost <= cap:
            items.append((k, cost, blk))
    if not items:
        return 0, 0.0, [], None, None

    # Allow slight slack (+60mm) in DP so seam sliding between different blocks can pull n+1 under L
    slack_cap = cap + int(60 * scale)
    dp_n = [-1] * (slack_cap + 1)
    prev = [None] * (slack_cap + 1)
    dp_n[0] = 0
    for c in range(slack_cap + 1):
        cur = dp_n[c]
        if cur < 0:
            continue
        for idx, (k, cost, _blk) in enumerate(items):
            nc = c + cost
            nk = cur + k
            if nc <= slack_cap and nk <= U and nk > dp_n[nc]:
                dp_n[nc] = nk
                prev[nc] = (c, idx)

    # Try top distinct kit totals from highest down to find highest verified fit <= L
    best_by_kits: dict[int, int] = {}
    for c in range(slack_cap + 1):
        nk = dp_n[c]
        if nk > 0 and (nk not in best_by_kits or c < best_by_kits[nk]):
            best_by_kits[nk] = c

    for nk in sorted(best_by_kits.keys(), reverse=True):
        c = best_by_kits[nk]
        seq_idx = []
        cur_c = c
        while cur_c > 0 and prev[cur_c] is not None:
            pc, idx = prev[cur_c]
            seq_idx.append(idx)
            cur_c = pc
        seq_idx.sort(key=lambda idx: -items[idx][0])
        seq_items = [
            (items[idx][0], items[idx][2]["ulen"], items[idx][2]["sol0"], items[idx][2]["sol180"], items[idx][2]["p0"], items[idx][2]["p1"])
            for idx in seq_idx
        ]
        seq_ks = [items[idx][0] for idx in seq_idx]
        seam_len, seam_sol = _assemble_block_sequence(seq_items, L, gap=gap, use_seams=True)
        straight_len, straight_sol = _assemble_block_sequence(seq_items, L, gap=gap, use_seams=False)
        if seam_sol is not None or straight_sol is not None:
            used = seam_len if seam_sol is not None else straight_len
            return nk, used, seq_ks, seam_sol, straight_sol
    return 0, 0.0, [], None, None


def _verify_in_memory(inp_path: Path, sol: dict, tmp_dir: Path) -> dict:
    return verify.evaluate(json.loads(inp_path.read_text(encoding="utf-8-sig")),sol)


def _run_nest8_warmstart(inp_path: Path, seconds: float, tmp_dir: Path) -> tuple[dict | None, dict | None]:
    bin_path = ensure_nest8_binary()
    if bin_path is None or seconds < 1.0:
        return None, None
    env = os.environ.copy()
    if os.name == "nt" and Path("C:/msys64/ucrt64/bin").is_dir():
        env["PATH"] = f"{env.get('PATH', '')};C:\\msys64\\ucrt64\\bin"
    txt = tmp_dir / "n8_in.txt"
    out = tmp_dir / "n8_out.txt"
    js = tmp_dir / "n8_out.json"
    conv.to_txt(str(inp_path), str(txt))
    try:
        subprocess.run(
            [str(NEST8_BIN), str(txt), str(out), str(max(2, int(round(seconds)))), "1", "100", "4"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=seconds + 6,
            check=False,
        )
        if not out.is_file():
            return None, None
        conv.to_json(str(inp_path), str(out), str(js))
        sol = json.loads(js.read_text(encoding="utf-8"))
        chk = verify.check(str(inp_path), str(js))
        if chk["valid"]:
            return sol, chk
    except Exception:
        pass
    return None, None


def solve_nest9(
    inp_path: Path,
    out_path: Path,
    seconds: float = 110.0,
    seed: int = 1,
    hard_exit: bool = False,
) -> dict:
    t0 = time.monotonic()
    # Leave room for imports and filesystem overhead while keeping full 110s budget.
    eff_limit = min(float(seconds), 110.0) if seconds <= 125.0 else float(seconds)
    if hard_exit:
        eff_limit = max(3.0, eff_limit - min(2.0, t0 - _STARTED))
    seconds = eff_limit
    safety_margin = 5.0 if eff_limit >= 60.0 else (2.5 if eff_limit >= 25.0 else 1.8)
    deadline = t0 + max(2.0, eff_limit - safety_margin)
    problem = json.loads(inp_path.read_text(encoding="utf-8-sig"))
    meta = analyze_problem(problem)
    L, W, U = meta["L"], meta["W"], meta["U"]

    best_sol: dict = {"placements": []}
    best_chk: dict = {"valid": True, "n": 0, "util": 0.0, "WA": L * W, "min_gap": -1.0, "errors": []}
    io_lock = threading.Lock()

    def _atomic_write_best() -> None:
        tmp_out = out_path.with_suffix(out_path.suffix + ".tmp")
        tmp_out.write_text(json.dumps(best_sol, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp_out, out_path)

    with io_lock:
        _atomic_write_best()

    watchdog: threading.Timer | None = None
    if hard_exit and seconds >= 15.0:
        hard_cap = min(float(seconds) + 3.5, 114.5) if seconds <= 125.0 else float(seconds) + 2.0

        def _force_exit() -> None:
            with io_lock:
                el = time.monotonic() - t0
                print(
                    f"[nest9] HARD_CAP n={best_chk['n']}/{U} util={best_chk['util']*100:.2f}% time={el:.2f}s valid={best_chk['valid']}",
                    flush=True,
                )
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(0)

        watchdog = threading.Timer(max(2.0, hard_cap), _force_exit)
        watchdog.daemon = True
        watchdog.start()

    def save_if_better(sol: dict, chk: dict, tag: str) -> bool:
        nonlocal best_sol, best_chk
        if not chk.get("valid"):
            return False
        if chk["n"] > best_chk["n"]:
            with io_lock:
                best_sol = sol
                best_chk = chk
                _atomic_write_best()
            el = time.monotonic() - t0
            print(
                f"[nest9:{tag}] t={el:.2f}s n={chk['n']}/{U} util={chk['util']*100:.2f}% gap={chk.get('min_gap', 0):.3f}",
                flush=True,
            )
            return True
        return False

    with tempfile.TemporaryDirectory(prefix="v8-") as td:
        tmp_dir = Path(td)
        pclass = meta["pclass"]

        # Always checkpoint a verified layout before spending remaining time on the portfolio.
        specialized=specialize.run(problem,meta,deadline,save_if_better)
        if specialized and (best_chk["n"]>=U or os.getenv("NEST_FAST_ONLY")=="1" or time.monotonic()>=deadline):
            if watchdog is not None:watchdog.cancel()
            return best_chk
        aligned=oblique.grid(problem)
        if aligned:
            layout,check,theta=aligned
            save_if_better(layout,check,f"grid-{theta:.10f}")
            if best_chk["n"]>=U:
                if watchdog is not None:watchdog.cancel()
                return best_chk
        complex_case=meta["max_verts"]>=150 or len(problem["pieces"])>=20
        tilted=meta["axis_ratio"]<0.32 and meta["max_verts"]<110
        slanted=(not meta["has_circles"] and meta["max_verts"]<=64
                 and meta["axis_ratio"]<.6 and len(problem["pieces"])>1)
        pure=all("radius" in p for p in problem["pieces"])
        try:
            first,chk,scores,idx,_=front.screen(problem)
            save_if_better(first,chk,f"front-{idx}-{scores}")
            if slanted and best_chk["n"]<U:
                improved=oblique.refine_front(problem,best_chk["n"],min(deadline,time.monotonic()+1.8))
                if improved:
                    layout,check,h=improved
                    save_if_better(layout,check,f"support-{h}")
        except OSError as ex:
            print("front library unavailable",ex,flush=True)
        if meta["has_circles"] and best_chk["n"]<U:
            try:
                if pure:
                    uniform=len({p["radius"] for p in problem["pieces"]})==1
                    if uniform:
                        disks.improve(problem,best_sol,U,min(deadline,time.monotonic()+1.5),save_if_better,seed)
                    before=best_chk["n"]
                    contacts.improve(problem,best_sol,U,min(deadline,time.monotonic()+min(12.0, seconds*0.18)),
                                     save_if_better,seed,120 if U<=12 else 14)
                    if best_chk["n"]>=U:
                        if watchdog is not None:watchdog.cancel()
                        return best_chk
                    # Give a second multi-seed contact burst if pure circles still below U
                    if time.monotonic() + 8.0 < deadline:
                        contacts.improve(problem,best_sol,U,min(deadline,time.monotonic()+min(18.0, seconds*0.25)),
                                         save_if_better,seed+17,120 if U<=12 else 20)
                        if best_chk["n"]>=U:
                            if watchdog is not None:watchdog.cancel()
                            return best_chk
                elif time.monotonic()<deadline:
                    contacts.near_circular(problem,best_sol,min(deadline,time.monotonic()+1.5),save_if_better,seed)
            except OSError as exc:
                print("Contact library unavailable:",exc,flush=True)
        if pure and best_chk["n"]<U:
            disks.improve(problem,best_sol,U,min(deadline,time.monotonic()+seconds*.32),save_if_better,seed)
        # ---- STAGE 1: Golden Unified Warm-Start (FFT incl. fine4 + conditional C++ nest8) ----
        fft_dl = min(deadline, t0 + min(4.8, max(2.2, seconds * 0.22)))
        if best_chk["n"]<U and not pure and (not complex_case or not best_chk["n"]):
            _run_fft_raster_stage(inp_path, problem, meta, best_chk["n"], fft_dl, tmp_dir, save_if_better)

        # Trigger 4-thread C++17 nest8.exe when FFT < threshold OR near-rectangular grid OR deeply concave Host-Guest
        is_deep_concave = meta.get("avg_solidity", 1.0) < 0.72
        nest8_thresh = 0.72 if is_deep_concave else 0.68
        if (best_chk["n"] < int(U * nest8_thresh) or meta["axis_ratio"] >= 0.85) and best_chk["n"] < U and (deadline - time.monotonic()) > 4.5:
            if meta["axis_ratio"] >= 0.85:
                nest8_bud = min(5.0, max(3.5, seconds * 0.18))
            elif is_deep_concave:
                nest8_bud = min(4.0, max(2.5, seconds * 0.14))
            else:
                nest8_bud = min(3.0, max(2.0, seconds * 0.14))
            ws_sol, ws_chk = _run_nest8_warmstart(inp_path, nest8_bud, tmp_dir)
            if ws_sol is not None and ws_chk is not None:
                save_if_better(ws_sol, ws_chk, "nest8-C++")

        if best_chk["n"] >= U or time.monotonic() >= deadline:
            if watchdog is not None:
                watchdog.cancel()
            with io_lock:
                _atomic_write_best()
            return best_chk

        # ---- STAGE 1B: 2-Phase Host-First Tiling + 2D FFT Cavity Injection (Deep Concave Host-Guest) ----
        hw = os.cpu_count() or 4
        n_workers = max(2, min(4, hw, int(os.getenv("NEST_THREADS","4"))))
        if is_deep_concave and best_chk["n"] < U and (deadline - time.monotonic()) > 16.0:
            hg_bud = min(38.0, max(12.0, (deadline - time.monotonic()) * 0.38))
            _run_host_guest_2phase_stage(
                inp_path, problem, meta, best_chk["n"], min(deadline - 4.0, time.monotonic() + hg_bud),
                tmp_dir, n_workers, seed, save_if_better,
            )

        if best_chk["n"] >= U or time.monotonic() >= deadline:
            if watchdog is not None:
                watchdog.cancel()
            with io_lock:
                _atomic_write_best()
            return best_chk

        # ---- STAGE 2: High-Throughput Multi-Worker Spyrrow + Parallel Small-Block Pool + Seam Knapsack + Deep Squeeze ----
        sep = 1.004 if not meta["has_circles"] else 1.006
        circle_segs = 32
        poly_tol = 0.001
        use_ncc = (0.01, 0.01) if (meta["max_verts"] >= 20 and meta.get("avg_solidity", 1.0) >= 0.72) else None
        has_mrr_tilt = any(abs(v) >= 1.5 for v in meta["mrr_shifts"].values())
        max_overshoot = 1.5

        # Unified Block-Pool: maps k_sets -> dict(ulen, sol0, sol180, p0, p1, self_stride, tag, mode, exact)
        block_pool: dict[int, dict] = {}
        pool_lock = threading.Lock()

        def _register_block(k_sets: int, used_len: float, sol: dict, tag: str, mode: str = "orth4", exact: bool = False) -> None:
            if k_sets < 1 or k_sets >= U or sol is None or not math.isfinite(used_len) or used_len <= 1.0 or used_len > L:
                return
            with pool_lock:
                prev_blk = block_pool.get(k_sets)
                if prev_blk is not None and used_len >= prev_blk["ulen"] - 0.15:
                    return
            sol180 = _flip180_layout(sol, used_len, W)
            p0 = _compute_block_profiles(problem, sol, used_len, W)
            p1 = _compute_block_profiles(problem, sol180, used_len, W)
            fb = used_len + GAP_TILE
            self_st = min(
                _seam_stride(p0[1], p0[0], fb),
                _seam_stride(p0[1], p1[0], fb),
                _seam_stride(p1[1], p0[0], fb),
            )
            entry = {
                "ulen": used_len,
                "sol0": sol,
                "sol180": sol180,
                "p0": p0,
                "p1": p1,
                "self_stride": self_st,
                "tag": tag,
                "mode": mode,
                "exact": exact,
            }
            with pool_lock:
                prev_blk = block_pool.get(k_sets)
                if prev_blk is not None and used_len >= prev_blk["ulen"] - 0.15:
                    return
                block_pool[k_sets] = entry
                pool_snap = dict(block_pool)
            kn_n, _kn_used, kn_seq, seam_sol, straight_sol = _compose_block_pool(pool_snap, L, U)
            if kn_n > best_chk["n"]:
                saved = False
                if seam_sol is not None:
                    chk_s = _verify_in_memory(inp_path, seam_sol, tmp_dir)
                    if save_if_better(seam_sol, chk_s, f"SeamKnap({'+'.join(map(str, kn_seq[:6]))})"):
                        saved = True
                if (not saved) and straight_sol is not None:
                    chk_st = _verify_in_memory(inp_path, straight_sol, tmp_dir)
                    save_if_better(straight_sol, chk_st, f"Knap({'+'.join(map(str, kn_seq[:6]))})")

        def run_strip_probe(
            target: int,
            strip_len: float,
            strip_h: float,
            angle_mode: str,
            bud_sec: int,
            run_seed: int,
            transposed: bool = False,
            early_term: bool = True,
            workers_override: int | None = None,
            exact_geom: bool = False,
            wall_pad: bool = True,
        ) -> tuple[dict | None, float]:
            nonlocal max_overshoot
            if bud_sec < 1 or time.monotonic() >= deadline:
                return None, math.inf
            pt0 = time.monotonic()
            # Reclaim ~2*sep boundary halo that spyrrow reserves against strip walls (0mm wall clearance allowed!)
            eff_strip_h = (strip_h + 2.0 * sep - 0.015) if (wall_pad and not meta["has_circles"]) else (strip_h - 0.005)
            nw = n_workers if workers_override is None else max(1, workers_override)
            tol_val = None if exact_geom else (0.0025 if complex_case and angle_mode == "fit" else poly_tol)
            ncc_val = None if exact_geom else use_ncc
            try:
                inst = _build_spyrrow_instance(problem, meta, target, eff_strip_h, angle_mode, circle_segs)
                exp_t = max(1, int(round(bud_sec * 0.80)))
                comp_t = max(1, int(bud_sec) - exp_t)
                cfg = spyrrow.StripPackingConfig(
                    total_computation_time=None,
                    exploration_time=exp_t,
                    compression_time=comp_t,
                    min_items_separation=sep,
                    num_workers=nw,
                    seed=int(run_seed),
                    early_termination=early_term,
                    poly_simpl_tolerance=tol_val,
                    narrow_concavity_cutoff=ncc_val,
                    n_container_samples=30 if complex_case else 50,
                    n_focussed_samples=15 if complex_case else 25,
                )
                res = inst.solve(cfg)
            except Exception:
                return None, math.inf
            finally:
                pdt = time.monotonic() - pt0
                if pdt > bud_sec and workers_override is None:
                    max_overshoot = min(12.0, max(max_overshoot, pdt - bud_sec))
            # Export with strict true-height guard (max_y - min_y <= strip_h) and wall-halo slack on width!
            width_slack = 2.0 * sep + 0.10
            if (not transposed) and res.width <= L + width_slack and target < U:
                exp_sol, exp_used = _export_spyrrow_layout(
                    res.placed_items, problem, transposed=False, fabric_L=L, max_strip_h=strip_h
                )
                if exp_sol is not None and exp_used <= L:
                    _register_block(target, exp_used, exp_sol, f"{angle_mode}-{target}", mode=angle_mode, exact=exact_geom)
                    if exp_used <= strip_len + 0.05:
                        return exp_sol, exp_used
                    return None, float(exp_used)
            if res.width > strip_len + width_slack:
                return None, float(max(0.0, res.width - 2.0 * sep))
            exp_sol, exp_used = _export_spyrrow_layout(
                res.placed_items, problem, transposed=transposed, fabric_L=L, max_strip_h=strip_h
            )
            if exp_sol is None or exp_used > strip_len + 0.05:
                return None, float(exp_used) if math.isfinite(exp_used) else float(res.width)
            return exp_sol, exp_used

        # ---- STAGE 2A: Parallel Multi-Scale Small-Block Pool Builder (GIL-free 4x throughput!) ----
        if (not pure) and U >= 8 and eff_limit >= 45.0 and best_chk["n"] < U and (deadline - time.monotonic()) > 26.0:
            if is_deep_concave:
                sb_primary, sb_alt = "step45", "free"
            elif pclass == "MIXED_CIRCLES":
                sb_primary, sb_alt = "step45", "free"
            elif complex_case or slanted or tilted:
                sb_primary, sb_alt = "fit", "orth4"
            elif has_mrr_tilt and meta["axis_ratio"] < 0.25:
                sb_primary, sb_alt = "mrr4", "orth4"
            else:
                sb_primary, sb_alt = "orth4", "mrr4"

            def _run_block_wave(specs: list[tuple[int, str, int, bool, int]]) -> None:
                valid_specs = [(k, m, b, ex, sd) for (k, m, b, ex, sd) in specs if 1 <= k < U and b >= 2]
                if not valid_specs or best_chk["n"] >= U:
                    return
                def _job(sp):
                    k, mode, bud, exact, sd = sp
                    if best_chk["n"] >= U or time.monotonic() >= deadline - 3.0:
                        return
                    run_strip_probe(
                        k, L, W, mode, bud, sd,
                        transposed=False, early_term=False, workers_override=1, exact_geom=exact, wall_pad=True,
                    )
                with ThreadPoolExecutor(max_workers=min(n_workers, len(valid_specs))) as ex_pool:
                    list(ex_pool.map(_job, valid_specs))

            if U >= 16:
                w1_bud = min(13, max(6, int((deadline - time.monotonic()) * 0.14)))
                _run_block_wave([
                    (3, sb_primary, w1_bud, False, seed * 311 + 11),
                    (4, sb_primary, w1_bud, False, seed * 311 + 23),
                    (5, sb_primary, w1_bud, False, seed * 311 + 37),
                    (6, sb_primary, w1_bud, False, seed * 311 + 53),
                ])
                if best_chk["n"] < U and (deadline - time.monotonic()) > 48.0:
                    w2_bud = min(14, max(6, int((deadline - time.monotonic()) * 0.16)))
                    # Thread 0 runs k=2 (8s) + k=1 (5s) sequentially (~13s) while threads 1..3 run k=3,4,6 (~14s): ZERO extra wall time!
                    def _run_k2_then_k1():
                        if best_chk["n"] < U and time.monotonic() < deadline - 3.0:
                            run_strip_probe(2, L, W, sb_primary, min(8, w2_bud), seed * 311 + 67,
                                            transposed=False, early_term=False, workers_override=1, exact_geom=False, wall_pad=True)
                        if best_chk["n"] < U and time.monotonic() < deadline - 3.0:
                            run_strip_probe(1, L, W, sb_primary, 5, seed * 311 + 71,
                                            transposed=False, early_term=False, workers_override=1, exact_geom=True, wall_pad=True)
                    w2_other = [
                        (3, sb_alt, w2_bud, True, seed * 311 + 79),
                        (4, sb_alt, w2_bud, True, seed * 311 + 97),
                        (6, sb_alt, w2_bud, False, seed * 311 + 113),
                    ]
                    def _job2(sp):
                        k, mode, bud, exact, sd = sp
                        if best_chk["n"] < U and time.monotonic() < deadline - 3.0:
                            run_strip_probe(k, L, W, mode, bud, sd,
                                            transposed=False, early_term=False, workers_override=1, exact_geom=exact, wall_pad=True)
                    with ThreadPoolExecutor(max_workers=min(n_workers, 4)) as ex_pool:
                        f0 = ex_pool.submit(_run_k2_then_k1)
                        fs = [ex_pool.submit(_job2, sp) for sp in w2_other if 1 <= sp[0] < U]
                        f0.result()
                        for ff in fs:
                            ff.result()
                if best_chk["n"] < U and (deadline - time.monotonic()) > 46.0 and block_pool:
                    # Wave 3: Adaptive refinement on Top-2 densest block sizes + remainder block for n+1!
                    ranked_blks = sorted(block_pool.items(), key=lambda kv: kv[1]["self_stride"] / kv[0])
                    top1_k, top1_b = ranked_blks[0]
                    top2_k, top2_b = ranked_blks[1] if len(ranked_blks) > 1 else ranked_blks[0]
                    need_n = best_chk["n"] + 1
                    rem_k = need_n % top1_k
                    if rem_k == 0 or rem_k == top1_k:
                        rem_k = 2 if top1_k != 2 else 3
                    w3_bud = min(16, max(8, int((deadline - time.monotonic()) * 0.22)))
                    _run_block_wave([
                        (top1_k, top1_b["mode"], w3_bud, top1_b["exact"], seed * 503 + 17),
                        (top1_k, top1_b["mode"], w3_bud, not top1_b["exact"], seed * 503 + 41),
                        (top2_k, top2_b["mode"], w3_bud, top2_b["exact"], seed * 503 + 73),
                        (rem_k, top1_b["mode"], min(12, w3_bud), True, seed * 503 + 109),
                    ])
            else:
                # Low-U (8..15): 1 fast parallel burst for k=2..min(5, U//2), leaving ~85s for full-strip deep squeeze!
                w1_bud = min(10, max(5, int((deadline - time.monotonic()) * 0.11)))
                cand_ks = [k for k in (2, 3, 4, 5) if k <= max(2, U // 2)]
                wave_specs = []
                for idx_k, k in enumerate(cand_ks[:2]):
                    wave_specs.append((k, sb_primary, w1_bud, False, seed * 311 + 11 + idx_k * 17))
                for idx_k, k in enumerate(cand_ks[:2]):
                    wave_specs.append((k, sb_alt, w1_bud, True, seed * 311 + 61 + idx_k * 19))
                if len(cand_ks) >= 3:
                    wave_specs[2] = (cand_ks[2], sb_primary, w1_bud, False, seed * 311 + 83)
                if len(cand_ks) >= 4:
                    wave_specs[3] = (cand_ks[3], sb_alt, w1_bud, False, seed * 311 + 97)
                _run_block_wave(wave_specs)

        if best_chk["n"] >= U or time.monotonic() >= deadline:
            if watchdog is not None:
                watchdog.cancel()
            with io_lock:
                _atomic_write_best()
            return best_chk

        if pclass == "GARMENT_ORTH":
            arms = [
                ("orth4", False, 3),
                ("orth4", False, 2),
                ("orth4", False, 1),
                ("mrr4", False, 1),
                ("step45", False, 2),
                ("free", False, 2),
                ("free", False, 1),
                ("orth4", True, 1),
                ("horiz", False, 1),
                ("step45", False, 1),
            ]
            if has_mrr_tilt and meta["axis_ratio"] < 0.25:
                arms = [("mrr4", False, 2), ("mrr4", False, 1)] + [a for a in arms if a not in (("mrr4", False, 2), ("mrr4", False, 1))]
        elif pclass == "MIXED_CIRCLES":
            arms = [
                ("step45", False, 2),
                ("free", False, 2),
                ("free", False, 1),
                ("step30", False, 2),
                ("orth4", False, 2),
                ("step45", False, 1),
                ("free", False, 3),
            ]
        else:
            arms = [
                ("step45", False, 2),
                ("step45", False, 1),
                ("orth4", False, 1),
                ("orth4", False, 2),
                ("free", False, 2),
                ("free", False, 1),
                ("orth4", False, 3),
            ]
            if has_mrr_tilt and meta["axis_ratio"] < 0.25:
                arms.insert(0, ("mrr4", False, 2))

        if is_deep_concave:
            # Proven on CONCAVE_HOST_GUEST: step45 beats both orth4 and free by >100mm!
            arms = [("step45", False, 2), ("step45", False, 1)] + [a for a in arms if a not in (("step45", False, 2), ("step45", False, 1))]
        if U >= 34:
            fast_mode = "step45" if is_deep_concave else ("free" if pclass == "MIXED_CIRCLES" else ("mrr4" if (has_mrr_tilt and meta["axis_ratio"] < 0.25) else "orth4"))
            arms.insert(0, (fast_mode, False, 4))

        profile=os.environ.get("NEST_PROFILE","auto")
        if slanted or (tilted and not pure) or complex_case:
            preferred=[("fit",False,2 if U<32 else 3),("fit",False,1),("free",False,2)]
            arms=preferred+[a for a in arms if a not in preferred]
        if profile=="continuous" and not pure:
            first=[("free",False,2),("free",False,1)]
            arms=first+[a for a in arms if a not in first]
        if profile=="compact" and not pure:
            first=[("fit",False,3 if U>=24 else 1),("mrr4",False,2)]
            arms=first+[a for a in arms if a not in first]
        if pure:
            arms=[("orth4",False,m) for m in (1,2,3)]+[("orth4",True,1)]
        elif block_pool:
            # Promote the winning angle mode discovered during Stage 2A small-block waves!
            best_pmode = min(block_pool.items(), key=lambda kv: kv[1]["self_stride"] / kv[0])[1]["mode"]
            promo = [(best_pmode, False, 2), (best_pmode, False, 1)]
            arms = promo + [a for a in arms if a not in promo]

        # Phase A (Fast Sweep) -> Phase B (Focused Deep Squeeze with early_termination=False on top arms)
        arm_best_ratio: dict[int, float] = {}
        ratio_target_n = best_chk["n"]
        deep_squeeze_idx = 0
        attempt = 0

        def _try_tail_fill(full_sol: dict, total_n: int, total_used: float, angle_mode: str, tile_m: int, k: int, run_seed: int, est_oh: float) -> None:
            rem_tail = L - total_used - GAP_TILE
            rem_t = int(deadline - time.monotonic() - est_oh)
            if rem_tail <= 40.0 or total_n >= U or rem_t < 2:
                return
            max_extra = min(U - total_n, max(1, int((rem_tail * W) // max(1.0, meta["a_set"]))))
            est_extra = max(1, min(max_extra, int(round(max_extra * 0.85))))
            cand_extras = sorted({max_extra, est_extra, max(1, est_extra - 1), 1}, reverse=True)
            for extra in cand_extras:
                if total_n + extra <= best_chk["n"]:
                    break
                rem_t = int(deadline - time.monotonic() - est_oh)
                if rem_t < 2:
                    break
                tail_bud = min(5 if extra >= 2 else 4, rem_t)
                sol_tail, tail_used = run_strip_probe(
                    extra, rem_tail, W, angle_mode, tail_bud, run_seed + 19 + extra,
                    transposed=False, early_term=True,
                )
                if sol_tail is not None and tail_used <= rem_tail + 0.02:
                    merged = _merge_tile_and_tail(full_sol, total_n, total_used, sol_tail)
                    chk_m = _verify_in_memory(inp_path, merged, tmp_dir)
                    if save_if_better(merged, chk_m, f"Tile{tile_m}x{k}+{extra}"):
                        break

        while best_chk["n"] < U and time.monotonic() < deadline - 2.0:
            # Reset stale arm ratios whenever incumbent n increases!
            if best_chk["n"] != ratio_target_n:
                arm_best_ratio.clear()
                ratio_target_n = best_chk["n"]
                deep_squeeze_idx = 0

            round_idx = attempt // len(arms)
            in_deep_phase = (round_idx >= 1 and bool(arm_best_ratio)) or (time.monotonic() - t0 >= eff_limit * 0.36 and len(arm_best_ratio) >= 3)
            if in_deep_phase and arm_best_ratio:
                # Focus on Top-3 tightest arms for current target (eliminates wasting 16s on dead arms!)
                ranked = sorted(arm_best_ratio.keys(), key=lambda i: arm_best_ratio[i])
                top_k = [i for i in ranked[:3] if arm_best_ratio[i] <= arm_best_ratio[ranked[0]] + 0.045] or [ranked[0]]
                arm_idx = top_k[deep_squeeze_idx % len(top_k)]
                deep_squeeze_idx += 1
            else:
                arm_idx = attempt % len(arms)

            angle_mode, transposed, tile_m = arms[arm_idx]
            run_seed = seed * 1009 + attempt * 37 + 13

            heavy_arm = angle_mode in ("free", "step45", "step30", "fit")
            est_overhead = min(6.0, max_overshoot) + (2.5 if (heavy_arm and tile_m == 1) else (1.5 if heavy_arm else 0.8))
            rem_int = int(deadline - time.monotonic() - est_overhead)
            if rem_int < 2:
                if heavy_arm and (deadline - time.monotonic()) >= 4.0:
                    angle_mode = "orth4"
                    rem_int = int(deadline - time.monotonic() - min(3.5, max_overshoot) - 0.5)
                if rem_int < 2:
                    break

            if eff_limit <= 25:
                bud = min(4 if not in_deep_phase else 7, rem_int)
                early_t = True
            elif eff_limit <= 50:
                bud = min(5 if not in_deep_phase else 12, rem_int)
                early_t = not in_deep_phase
            else:
                if not in_deep_phase:
                    bud = min(6, rem_int)
                    early_t = True
                else:
                    # Deep Continuous Compression: 24s -> 34s with early_termination=False (50/25 samples)
                    # Proven -160mm to -340mm tighter than 15s early_termination=True!
                    want_bud = 24 if deep_squeeze_idx <= 3 else 34
                    bud = min(want_bud, rem_int)
                    early_t = (bud < 12) or (rem_int < bud + 3)
            if bud < 2:
                break

            target = best_chk["n"] + 1
            if tile_m == 1:
                strip_len = W if transposed else L
                strip_h = L if transposed else W
                use_exact = in_deep_phase and deep_squeeze_idx >= 3 and arm_best_ratio.get(arm_idx, 9.0) <= 1.022
                sol, used = run_strip_probe(
                    target, strip_len, strip_h, angle_mode, bud, run_seed,
                    transposed=transposed, early_term=early_t, exact_geom=use_exact,
                )
                if math.isfinite(used):
                    ratio = used / max(1.0, strip_len)
                    arm_best_ratio[arm_idx] = min(arm_best_ratio.get(arm_idx, math.inf), ratio)
                if sol is not None:
                    chk = _verify_in_memory(inp_path, sol, tmp_dir)
                    tag = f"{angle_mode}{'-T' if transposed else ''}"
                    if save_if_better(sol, chk, tag):
                        cur_used = used
                        jump_step = 0
                        while best_chk["n"] < U and cur_used < strip_len * 0.965 and jump_step < 5:
                            rem_j = int(deadline - time.monotonic() - est_overhead)
                            if rem_j < 3:
                                break
                            est_n = min(U, int(math.floor(best_chk["n"] * (strip_len / max(1.0, cur_used)) * 0.97)))
                            if est_n <= best_chk["n"]:
                                est_n = min(U, best_chk["n"] + 2 if cur_used < strip_len * 0.94 else best_chk["n"] + 1)
                            if est_n <= best_chk["n"]:
                                break
                            sol_j, used_j = run_strip_probe(
                                est_n, strip_len, strip_h, angle_mode, min(max(6, bud // 2), rem_j),
                                run_seed + 7 + jump_step * 11, transposed=transposed, early_term=True,
                            )
                            if sol_j is not None:
                                chk_j = _verify_in_memory(inp_path, sol_j, tmp_dir)
                                if save_if_better(sol_j, chk_j, f"{tag}+J"):
                                    cur_used = used_j
                                    jump_step += 1
                                    continue
                            if est_n > best_chk["n"] + 1 and math.isfinite(used_j) and used_j > strip_len:
                                rem_b = int(deadline - time.monotonic() - est_overhead)
                                if rem_b >= 3:
                                    back_n = min(est_n - 1, max(best_chk["n"] + 1, int(math.floor(est_n * (strip_len / used_j) * 0.98))))
                                    sol_b, used_b = run_strip_probe(
                                        back_n, strip_len, strip_h, angle_mode, min(max(6, bud // 2), rem_b),
                                        run_seed + 97 + jump_step, transposed=transposed, early_term=True,
                                    )
                                    if sol_b is not None:
                                        chk_b = _verify_in_memory(inp_path, sol_b, tmp_dir)
                                        if save_if_better(sol_b, chk_b, f"{tag}+B"):
                                            cur_used = used_b
                                            jump_step += 1
                                            continue
                            break
                        continue
            else:
                if target < tile_m or (target < 10 and target % tile_m != 0):
                    attempt += 1
                    continue
                k = (target + tile_m - 1) // tile_m
                if target % tile_m != 0 and (k * tile_m * meta["a_set"]) / (L * W) > 0.85:
                    # Instead of skipping, try k_floor = target // tile_m + tail!
                    k = target // tile_m
                    if k < 1:
                        attempt += 1
                        continue
                    sub_len = (L - tile_m * GAP_TILE) * (k / target)
                elif k * tile_m > U:
                    k = target // tile_m
                    if k < 1:
                        attempt += 1
                        continue
                    sub_len = (L - tile_m * GAP_TILE) * (k / target)
                else:
                    sub_len = (L - (tile_m - 1) * GAP_TILE) / tile_m

                if sub_len < 40.0:
                    attempt += 1
                    continue

                sol_tile, tile_used = run_strip_probe(
                    k, sub_len, W, angle_mode, bud, run_seed,
                    transposed=False, early_term=early_t,
                )
                if math.isfinite(tile_used):
                    ratio = tile_used / max(1.0, sub_len)
                    arm_best_ratio[arm_idx] = min(arm_best_ratio.get(arm_idx, math.inf), ratio)
                if sol_tile is not None and tile_used <= sub_len + 0.02:
                    total_n = tile_m * k
                    full_sol = _tile_layout(sol_tile, k, tile_used, tile_m)
                    total_used = tile_m * tile_used + (tile_m - 1) * GAP_TILE
                    if total_n > best_chk["n"]:
                        chk = _verify_in_memory(inp_path, full_sol, tmp_dir)
                        save_if_better(full_sol, chk, f"Tile{tile_m}x{k}-{angle_mode}")
                    # FIX ROOT CAUSE #1: ALWAYS check tail BEFORE tile_jump overwrites full_sol!
                    _try_tail_fill(full_sol, total_n, total_used, angle_mode, tile_m, k, run_seed, est_overhead)

                    tile_jump = 0
                    max_k = U // tile_m
                    while k < max_k and tile_used < sub_len * 0.96 and tile_jump < 5:
                        rem_tj = int(deadline - time.monotonic() - est_overhead)
                        if rem_tj < 3:
                            break
                        k_est = min(max_k, max(k + 1, int(math.floor(k * (sub_len / max(1.0, tile_used)) * 0.96))))
                        if k_est <= k or k_est * tile_m <= best_chk["n"]:
                            break
                        sol_t2, u_t2 = run_strip_probe(
                            k_est, sub_len, W, angle_mode, min(max(6, bud // 2), rem_tj), run_seed + 31 + tile_jump * 13,
                            transposed=False, early_term=True,
                        )
                        if sol_t2 is not None and u_t2 <= sub_len + 0.02:
                            k = k_est
                            sol_tile, tile_used = sol_t2, u_t2
                            total_n = tile_m * k
                            full_sol = _tile_layout(sol_tile, k, tile_used, tile_m)
                            total_used = tile_m * tile_used + (tile_m - 1) * GAP_TILE
                            chk_t2 = _verify_in_memory(inp_path, full_sol, tmp_dir)
                            save_if_better(full_sol, chk_t2, f"Tile{tile_m}x{k}-{angle_mode}+J")
                            _try_tail_fill(full_sol, total_n, total_used, angle_mode, tile_m, k, run_seed + 41, est_overhead)
                            tile_jump += 1
                            continue
                        if k_est > k + 1 and math.isfinite(u_t2) and u_t2 > sub_len:
                            rem_tb = int(deadline - time.monotonic() - est_overhead)
                            if rem_tb >= 3:
                                k_back = min(k_est - 1, max(k + 1, int(math.floor(k_est * (sub_len / u_t2) * 0.97))))
                                sol_tb, u_tb = run_strip_probe(
                                    k_back, sub_len, W, angle_mode, min(max(6, bud // 2), rem_tb), run_seed + 71 + tile_jump,
                                    transposed=False, early_term=True,
                                )
                                if sol_tb is not None and u_tb <= sub_len + 0.02:
                                    k = k_back
                                    sol_tile, tile_used = sol_tb, u_tb
                                    total_n = tile_m * k
                                    full_sol = _tile_layout(sol_tile, k, tile_used, tile_m)
                                    total_used = tile_m * tile_used + (tile_m - 1) * GAP_TILE
                                    chk_tb = _verify_in_memory(inp_path, full_sol, tmp_dir)
                                    save_if_better(full_sol, chk_tb, f"Tile{tile_m}x{k}-{angle_mode}+B")
                                    _try_tail_fill(full_sol, total_n, total_used, angle_mode, tile_m, k, run_seed + 83, est_overhead)
                                    tile_jump += 1
                                    continue
                        break

            attempt += 1

    if watchdog is not None:
        watchdog.cancel()
    with io_lock:
        _atomic_write_best()
    el = time.monotonic() - t0
    print(f"[nest9] FINAL n={best_chk['n']}/{U} util={best_chk['util']*100:.2f}% time={el:.2f}s valid={best_chk['valid']}", flush=True)
    return best_chk


def main() -> None:
    ap = argparse.ArgumentParser(description="nest9 / solver.py — Multi-Paradigm 2D Nesting Optimizer")
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--seconds", type=float, default=110.0)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    solve_nest9(args.input, args.output, seconds=min(110.0, args.seconds), seed=args.seed, hard_exit=True)


if __name__ == "__main__":
    main()
