"""demo_ver_7/solver_v8.py — Multi-Paradigm Cross-Domain 2D Irregular Nesting Optimizer (v8.12).

Kiến trúc tối ưu hóa đa mô hình (đóng gói độc lập trong demo_ver_7/):
  1. Geometric Feature Classifier + Minimum-Rotated-Rectangle (MRR) Grain-Line Alignment (Garment CAD)
  2. Unified Fast Warm-Start (0 tranh chấp CPU):
       - 2D FFT Raster No-Fit Polygon (Minkowski Sum via fftconvolve, binary search 1..U) trên mọi lớp bài
       - Tự động kích hoạt C++17 nest8 (4 luồng: 64-bit Bitboard + UCB1 + Direct O(1) Cavity Fill)
         khi mật độ khởi tạo < 68% U hoặc hình khối gần vuông (axis_ratio >= 0.85)
  3. Multi-Worker Tight-Separation Collision-Guided Strip Packing (spyrrow, num_workers=4, gap=1.006mm)
  4. Periodic Strip Tiling (m = 2, 3) + Hybrid Tile-and-Tail (Sheet-Metal Progressive Die) + Transposed Strip
  5. Mọi nghiệm đều qua kiểm duyệt độc lập demo_ver_7/verify.py (đảm bảo 0 lỗi Checker).
"""
from __future__ import annotations

import argparse
from collections import Counter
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

import numpy as np
from scipy.signal import fftconvolve
from shapely import Point, Polygon, intersects_xy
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
    """Trích xuất đặc trưng hình học (< 5ms) để phân loại bài toán và căn chỉnh MRR."""
    L = float(problem["L"])
    W = float(problem["W"])
    pieces = problem["pieces"]
    a_set = 0.0
    has_circles = False
    max_verts = 0
    total_perim = 0.0
    axis_perim = 0.0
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
            a_set += qty * float(poly.area)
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
            segs = 16 if r <= 22.0 else circle_segs
            r_out = r / math.cos(math.pi / segs)
            contour = [
                (r_out * math.cos(i * math.tau / segs), r_out * math.sin(i * math.tau / segs))
                for i in range(segs)
            ]
            angles = [0.0]
        else:
            contour = [(float(x), float(y)) for x, y in p["vertices"]]
            sh = meta["mrr_shifts"].get(pid, 0.0)
            if angle_mode == "horiz":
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
) -> tuple[dict | None, float]:
    pmap = {p["id"]: p for p in problem["pieces"]}
    counts = Counter()
    raw = []
    min_x, min_y, max_x = math.inf, math.inf, -math.inf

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
        raw.append(entry)

    if not raw:
        return {"placements": []}, 0.0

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


def _verify_in_memory(inp_path: Path, sol: dict, tmp_dir: Path) -> dict:
    js = tmp_dir / "cand.json"
    js.write_text(json.dumps(sol, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return verify.check(str(inp_path), str(js))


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


def solve_v8(
    inp_path: Path,
    out_path: Path,
    seconds: float = 110.0,
    seed: int = 1,
    hard_exit: bool = False,
) -> dict:
    t0 = time.monotonic()
    # Hard safety cap: target <= 112s normal finish, and absolute watchdog <= 114.5s (NEVER exceed 120s!)
    eff_limit = min(float(seconds), 112.0) if seconds <= 125.0 else float(seconds)
    safety_margin = 5.5 if eff_limit >= 60.0 else (2.5 if eff_limit >= 25.0 else 1.8)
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
        hard_cap = min(float(seconds) - 4.0, 114.5) if seconds <= 125.0 else float(seconds) + 2.0

        def _force_exit() -> None:
            with io_lock:
                el = time.monotonic() - t0
                print(
                    f"[v8] HARD_CAP n={best_chk['n']}/{U} util={best_chk['util']*100:.2f}% time={el:.2f}s valid={best_chk['valid']}",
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
                f"[v8:{tag}] t={el:.2f}s n={chk['n']}/{U} util={chk['util']*100:.2f}% gap={chk.get('min_gap', 0):.3f}",
                flush=True,
            )
            return True
        return False

    with tempfile.TemporaryDirectory(prefix="v8-") as td:
        tmp_dir = Path(td)
        pclass = meta["pclass"]

        # ---- STAGE 1: Golden Unified Warm-Start (FFT incl. fine4 + conditional C++ nest8) ----
        fft_dl = min(deadline, t0 + min(4.8, max(2.2, seconds * 0.22)))
        _run_fft_raster_stage(inp_path, problem, meta, best_chk["n"], fft_dl, tmp_dir, save_if_better)

        # Trigger 4-thread C++17 nest8.exe when FFT < 68% U OR near-rectangular grid (axis_ratio >= 0.85)
        if (best_chk["n"] < int(U * 0.68) or meta["axis_ratio"] >= 0.85) and best_chk["n"] < U and (deadline - time.monotonic()) > 4.5:
            ws_sol, ws_chk = _run_nest8_warmstart(inp_path, min(3.0, max(2.0, seconds * 0.14)), tmp_dir)
            if ws_sol is not None and ws_chk is not None:
                save_if_better(ws_sol, ws_chk, "nest8-C++")

        if best_chk["n"] >= U or time.monotonic() >= deadline:
            if watchdog is not None:
                watchdog.cancel()
            with io_lock:
                _atomic_write_best()
            return best_chk

        # ---- STAGE 2: High-Throughput Multi-Worker Spyrrow (up to 4 workers) + Periodic Tiling ----
        hw = os.cpu_count() or 4
        n_workers = max(2, min(4, hw))
        sep = 1.006 if not meta["has_circles"] else 1.010
        circle_segs = 32
        has_mrr_tilt = any(abs(v) >= 1.5 for v in meta["mrr_shifts"].values())
        max_overshoot = 1.5

        def run_strip_probe(
            target: int,
            strip_len: float,
            strip_h: float,
            angle_mode: str,
            bud_sec: int,
            run_seed: int,
            transposed: bool = False,
            early_term: bool = True,
        ) -> tuple[dict | None, float]:
            nonlocal max_overshoot
            if bud_sec < 1 or time.monotonic() >= deadline:
                return None, math.inf
            pt0 = time.monotonic()
            try:
                inst = _build_spyrrow_instance(problem, meta, target, strip_h - 0.008, angle_mode, circle_segs)
                cfg = spyrrow.StripPackingConfig(
                    total_computation_time=int(bud_sec),
                    min_items_separation=sep,
                    num_workers=n_workers,
                    seed=int(run_seed),
                    early_termination=early_term,
                )
                res = inst.solve(cfg)
            except Exception:
                return None, math.inf
            finally:
                pdt = time.monotonic() - pt0
                if pdt > bud_sec:
                    max_overshoot = min(12.0, max(max_overshoot, pdt - bud_sec))
            if res.width > strip_len + 0.05:
                return None, float(res.width)
            return _export_spyrrow_layout(res.placed_items, problem, transposed=transposed, fabric_L=L)

        if pclass == "GARMENT_ORTH":
            arms = [
                ("orth4", False, 2),
                ("horiz", False, 1),
                ("orth4", False, 1),
                ("horiz", False, 2),
                ("orth4", True, 1),
                ("step45", False, 2),
                ("orth4", False, 3),
                ("free", False, 2),
                ("free", False, 1),
            ]
            if has_mrr_tilt:
                arms.insert(4, ("mrr4", False, 1))
        elif pclass == "MIXED_CIRCLES":
            arms = [
                ("free", False, 2),
                ("free", False, 1),
                ("step30", False, 2),
                ("orth4", False, 2),
                ("step45", False, 1),
                ("free", True, 1),
                ("free", False, 3),
            ]
        else:
            arms = [
                ("orth4", False, 1),
                ("orth4", False, 2),
                ("step45", False, 2),
                ("free", False, 2),
                ("step45", False, 1),
                ("free", False, 1),
                ("orth4", False, 3),
                ("free", True, 1),
            ]

        attempt = 0
        while best_chk["n"] < U and time.monotonic() < deadline - 2.0:
            angle_mode, transposed, tile_m = arms[attempt % len(arms)]
            round_idx = attempt // len(arms)
            run_seed = seed * 1009 + attempt * 37 + 13

            # Reserve extra buffer for heavy angle modes (free/step45/step30) so spyrrow never overshoots 115s
            heavy_arm = angle_mode in ("free", "step45", "step30")
            est_overhead = min(8.0, max_overshoot) + (3.5 if (heavy_arm and tile_m == 1) else (1.5 if heavy_arm else 0.5))
            rem_int = int(deadline - time.monotonic() - est_overhead)
            if rem_int < 2:
                if heavy_arm and (deadline - time.monotonic()) >= 4.0:
                    # Fallback to fast orth4 instead of launching a heavy free/step45 probe near deadline
                    angle_mode = "orth4"
                    rem_int = int(deadline - time.monotonic() - min(4.0, max_overshoot) - 0.5)
                if rem_int < 2:
                    break

            if eff_limit <= 25:
                bud = min(4 if round_idx == 0 else 6, rem_int)
            elif eff_limit <= 50:
                bud = min(6 if round_idx == 0 else 10, rem_int)
            else:
                # 4-worker spyrrow converges ~1.8x faster: fast sweep (6s) then deep squeeze (14s -> 20s) right up to <=115s!
                bud = min(6 if round_idx == 0 else (14 if round_idx == 1 else 20), rem_int)
            if bud < 2:
                break

            target = best_chk["n"] + 1
            early_t = True
            if tile_m == 1:
                strip_len = W if transposed else L
                strip_h = L if transposed else W
                sol, used = run_strip_probe(target, strip_len, strip_h, angle_mode, bud, run_seed, transposed=transposed, early_term=early_t)
                if sol is not None:
                    chk = _verify_in_memory(inp_path, sol, tmp_dir)
                    tag = f"{angle_mode}{'-T' if transposed else ''}"
                    if save_if_better(sol, chk, tag):
                        rem2 = int(deadline - time.monotonic() - 1.5)
                        if used < strip_len * 0.965 and best_chk["n"] + 2 <= U and rem2 >= 3:
                            sol2, _ = run_strip_probe(
                                best_chk["n"] + 2, strip_len, strip_h, angle_mode, min(bud, rem2), run_seed + 7, transposed=transposed
                            )
                            if sol2 is not None:
                                chk2 = _verify_in_memory(inp_path, sol2, tmp_dir)
                                save_if_better(sol2, chk2, f"{tag}+2")
                        continue
            else:
                # Skip Tile m on small odd targets (< 12) or when m*k overshoots feasible density (> 83%)
                if target < tile_m or (target < 12 and target % tile_m != 0):
                    attempt += 1
                    continue
                k = (target + tile_m - 1) // tile_m
                if target % tile_m != 0 and (k * tile_m * meta["a_set"]) / (L * W) > 0.83:
                    attempt += 1
                    continue
                if k * tile_m > U:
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

                sol_tile, tile_used = run_strip_probe(k, sub_len, W, angle_mode, bud, run_seed, transposed=False, early_term=early_t)
                if sol_tile is not None and tile_used <= sub_len + 0.02:
                    total_n = tile_m * k
                    full_sol = _tile_layout(sol_tile, k, tile_used, tile_m)
                    total_used = tile_m * tile_used + (tile_m - 1) * GAP_TILE
                    if total_n > best_chk["n"]:
                        chk = _verify_in_memory(inp_path, full_sol, tmp_dir)
                        save_if_better(full_sol, chk, f"Tile{tile_m}x{k}-{angle_mode}")
                    rem_tail = L - total_used - GAP_TILE
                    rem_t = int(deadline - time.monotonic() - 1.5)
                    if rem_tail > 40.0 and total_n < U and rem_t >= 2:
                        max_extra = min(U - total_n, max(1, int((rem_tail * W) // max(1.0, meta["a_set"]))))
                        for extra in range(max_extra, 0, -1):
                            if total_n + extra <= best_chk["n"]:
                                break
                            rem_t = int(deadline - time.monotonic() - 1.5)
                            if rem_t < 2:
                                break
                            tail_bud = min(3, rem_t)
                            sol_tail, tail_used = run_strip_probe(extra, rem_tail, W, angle_mode, tail_bud, run_seed + 19, transposed=False)
                            if sol_tail is not None and tail_used <= rem_tail + 0.02:
                                merged = _merge_tile_and_tail(full_sol, total_n, total_used, sol_tail)
                                chk_m = _verify_in_memory(inp_path, merged, tmp_dir)
                                if save_if_better(merged, chk_m, f"Tile{tile_m}x{k}+{extra}"):
                                    break

            attempt += 1

    if watchdog is not None:
        watchdog.cancel()
    with io_lock:
        _atomic_write_best()
    el = time.monotonic() - t0
    print(f"[v8] FINAL n={best_chk['n']}/{U} util={best_chk['util']*100:.2f}% time={el:.2f}s valid={best_chk['valid']}", flush=True)
    return best_chk


def main() -> None:
    ap = argparse.ArgumentParser(description="demo_ver_7 / solver_v8.py — Multi-Paradigm 2D Nesting Optimizer")
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--seconds", type=float, default=105.0)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    solve_v8(args.input, args.output, seconds=args.seconds, seed=args.seed, hard_exit=True)


if __name__ == "__main__":
    main()
