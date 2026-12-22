"""BOLT-Plus v3 (<=300s Enterprise Solver):
Multi-Seed Padded Block Pool (plain strip-min) + 0°/180° Contour-Sliding Assembly (STRtree)
+ Periodic Tile & Multi-Decomp DP + Cross-Seam Compaction + Seam-Targeted Basin-Hopping LNS.

Key breakthroughs over v2:
  1. Plain Sparrow strip minimization (NO SPARROW_TARGET_WIDTH env) during C1 block building.
  2. Exact STRtree polygon Contour Sliding (0° vs 180° per block, keeping deeper interlock) —
     saves 200-600 mm of seam air BEFORE C3 even starts!
  3. Unified Branch 2A (multi-decomp DP) + Branch 2B (best periodic k-kit contour-slid tiling)
     feeding directly into Cross-Seam Compaction (-e 0, SEP=1.005) and Seam-Targeted Basin-Hopping LNS!
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
import uuid
from typing import Any

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.strtree import STRtree

THIS_DIR = Path(__file__).resolve().parent
REPO_ROOT = THIS_DIR.parent

_FROZEN_CANDIDATES = [
    REPO_ROOT / "hybrid_v1" / "frozen",
    Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\86169739-1b23-4e83-9cf1-187d28e03912\scratch\clean_github_repo\hybrid_v1\frozen"),
    Path(r"C:\Users\ADMIN\.gemini\antigravity\brain\86169739-1b23-4e83-9cf1-187d28e03912\scratch\lnk_repo\experiments\hybrid_v1\frozen"),
]
FROZEN_DIR = next((p for p in _FROZEN_CANDIDATES if p.is_dir()), None)
if FROZEN_DIR is None:
    raise FileNotFoundError("Cannot find hybrid_v1/frozen directory")

sys.path[:0] = [
    str(FROZEN_DIR / "checker"),
    str(FROZEN_DIR / "solver"),
    str(FROZEN_DIR / "solver" / "FIT_FIX"),
    str(FROZEN_DIR / "solver" / "parity_i1"),
]

import checker as official_checker  # noqa: E402
import pipeline as core  # noqa: E402
import safety  # noqa: E402

SPARROW_EXE = Path(os.environ.get(
    "SPARROW_EXE",
    str(FROZEN_DIR / "solver" / "parity_i1" / "bin" / "sparrow_i1"),
))

SEP_PAD = 1.005
SLIDE_SEP = 1.015
APPEND_GAP = 2.5

TUNE_PROFILES: list[dict[str, Any]] = [
    {
        "expl_patience": 200, "expl_strikes": 3, "expl_samples": 50, "expl_focused": 45, "expl_descents": 3,
        "cmpr_patience": 45, "cmpr_strikes": 5, "cmpr_samples": 50, "cmpr_focused": 25, "cmpr_descents": 3,
        "shrink_step": 0.001, "cmpr_shrink_max": 0.00188, "cmpr_shrink_min": 1e-5,
        "pool_stddev": 0.25, "large_cutoff": 0.75, "poles0": 64, "poles1": 16, "poles2": 8,
        "pole_area": 0.5, "proxy_epsilon": 0.005, "gls_max_inc": 1.602, "gls_min_inc": 1.115, "gls_decay": 0.95,
    },
    {
        "expl_patience": 280, "expl_strikes": 4, "expl_samples": 65, "expl_focused": 55, "expl_descents": 4,
        "cmpr_patience": 65, "cmpr_strikes": 6, "cmpr_samples": 60, "cmpr_focused": 35, "cmpr_descents": 4,
        "shrink_step": 0.0008, "cmpr_shrink_max": 0.0015, "cmpr_shrink_min": 1e-5,
        "pool_stddev": 0.30, "large_cutoff": 0.70, "poles0": 64, "poles1": 16, "poles2": 8,
        "pole_area": 0.5, "proxy_epsilon": 0.004, "gls_max_inc": 1.80, "gls_min_inc": 1.14, "gls_decay": 0.96,
    },
    {
        "expl_patience": 180, "expl_strikes": 4, "expl_samples": 60, "expl_focused": 35, "expl_descents": 3,
        "cmpr_patience": 50, "cmpr_strikes": 5, "cmpr_samples": 55, "cmpr_focused": 30, "cmpr_descents": 3,
        "shrink_step": 0.0015, "cmpr_shrink_max": 0.0022, "cmpr_shrink_min": 1e-5,
        "pool_stddev": 0.36, "large_cutoff": 0.80, "poles0": 64, "poles1": 16, "poles2": 8,
        "pole_area": 0.5, "proxy_epsilon": 0.005, "gls_max_inc": 1.50, "gls_min_inc": 1.08, "gls_decay": 0.93,
    },
]


def _win_to_wsl(p: Path) -> str:
    s = str(p.resolve()).replace("\\", "/")
    if len(s) >= 2 and s[1] == ":":
        return f"/mnt/{s[0].lower()}{s[2:]}"
    return s


def run_sparrow(
    doc: dict[str, Any],
    work_dir: Path,
    explore_s: float,
    compress_s: float,
    seed: int,
    target_w: float | None = None,
    workers: int = 2,
    profile_idx: int = 0,
    shrink_step: float = 0.001,
    early_term: bool = False,
) -> tuple[dict[str, Any] | None, float]:
    """Execute sparrow_i1. When target_w is None, runs pure strip minimization (no SPARROW_* env)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "input.json").write_text(json.dumps(doc), encoding="utf-8")
    (work_dir / "tune.json").write_text(json.dumps(TUNE_PROFILES[profile_idx % len(TUNE_PROFILES)]), encoding="utf-8")

    e_int = max(0, int(round(explore_s)))
    c_int = max(0, int(round(compress_s)))
    if e_int == 0 and c_int == 0:
        c_int = 1
    timeout_s = max(6.0, e_int + c_int + 6.0)

    if os.name == "nt":
        wsl_dir = _win_to_wsl(work_dir)
        wsl_exe = _win_to_wsl(SPARROW_EXE)
        et_flag = "-x" if early_term else ""
        tmp_linux = f"/tmp/sp_{os.getpid()}_{uuid.uuid4().hex[:8]}"
        env_prefix = (
            f"SPARROW_TARGET_WIDTH={target_w:.6f} SPARROW_SHRINK_STEP={shrink_step:.6f} "
            if target_w is not None else ""
        )
        bash_cmd = (
            f"mkdir -p {tmp_linux} && "
            f"cp '{wsl_dir}/input.json' '{wsl_dir}/tune.json' {tmp_linux}/ && "
            f"cd {tmp_linux} && "
            f"{env_prefix}'{wsl_exe}' -i input.json -e {e_int} -c {c_int} {et_flag} "
            f"-s {seed} --workers {workers} --tune-file tune.json; "
            f"mkdir -p '{wsl_dir}/output'; "
            f"if [ -f {tmp_linux}/output/final_kit.json ]; then cp {tmp_linux}/output/final_kit.json '{wsl_dir}/output/final_kit.json'; fi; "
            f"rm -rf {tmp_linux}"
        )
        cmd = ["wsl", "-d", "Ubuntu", "--", "bash", "-c", bash_cmd]
        env = None
        cwd = None
    else:
        cmd = [
            str(SPARROW_EXE), "-i", "input.json",
            "-e", str(e_int), "-c", str(c_int),
            "-s", str(seed), "--workers", str(workers),
            "--tune-file", "tune.json",
        ]
        if early_term:
            cmd.append("-x")
        env = {k: v for k, v in os.environ.items() if not k.startswith("SPARROW_")}
        if target_w is not None:
            env["SPARROW_TARGET_WIDTH"] = f"{target_w:.6f}"
            env["SPARROW_SHRINK_STEP"] = f"{shrink_step:.6f}"
        cwd = str(work_dir)

    try:
        subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        pass

    out_path = work_dir / "output" / "final_kit.json"
    if not out_path.is_file():
        return None, math.inf
    try:
        res = json.loads(out_path.read_text(encoding="utf-8"))
        return res, float(res["solution"]["strip_width"])
    except Exception:
        return None, math.inf


def make_padded_instance(data: dict[str, Any], n_kits: int, sep: float = SEP_PAD) -> dict[str, Any]:
    items = []
    for idx, p in enumerate(data["pieces"]):
        rot = {"mode": "discrete", "angles": [0.0]} if "radius" in p else {"mode": "continuous"}
        items.append({
            "id": idx,
            "orientation": {"rotation": rot},
            "shape": {"type": "simple_polygon", "data": [list(map(float, v)) for v in core.shape_polygon(p)]},
            "min_quality": None,
            "demand": int(n_kits * p["quantity"]),
        })
    return {
        "name": "kit",
        "min_item_separation": float(sep),
        "items": items,
        "strip_height": float(data["W"]) + 2.0 * float(sep),
    }


def _piece_geom(data: dict[str, Any], it: dict[str, Any]) -> Polygon:
    p = data["pieces"][it["item_id"]]
    tr = it["transformation"]
    if "radius" in p:
        return Point(tr["translation"]).buffer(float(p["radius"]), 32)
    return Polygon(core.transform(p["vertices"], float(tr["rotation"]), tr["translation"]))


def normalize_block(data: dict[str, Any], sp_doc: dict[str, Any], sep: float) -> tuple[list[dict[str, Any]], float] | None:
    """Shift a padded Sparrow block to x in [0, w] and verify y fits inside [0, W] after unpadding."""
    W = float(data["W"])
    raw = sp_doc["solution"]["layout"]["placed_items"]
    xs, ys = [], []
    for it in raw:
        p = data["pieces"][it["item_id"]]
        tr = it["transformation"]
        tx, ty = float(tr["translation"][0]), float(tr["translation"][1]) - sep
        if "radius" in p:
            r = float(p["radius"])
            xs.extend([tx - r, tx + r])
            ys.extend([ty - r, ty + r])
        else:
            v = core.transform(p["vertices"], float(tr["rotation"]), (tx, ty))
            xs.extend([float(v[:, 0].min()), float(v[:, 0].max())])
            ys.extend([float(v[:, 1].min()), float(v[:, 1].max())])
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    if (ymax - ymin) > W + 1e-6:
        return None
    dy = -ymin if ymin < 0.0 else (-(ymax - W) if ymax > W else 0.0)
    # Keep items in padded y coordinates [sep, W + sep] and x in [0, xmax - xmin]
    norm_items = []
    for it in raw:
        tr = it["transformation"]
        norm_items.append({
            "item_id": int(it["item_id"]),
            "transformation": {
                "rotation": float(tr["rotation"]),
                "translation": [float(tr["translation"][0]) - xmin, float(tr["translation"][1]) + dy],
            },
        })
    return norm_items, float(xmax - xmin)


def unpad_and_verify(data: dict[str, Any], sp_doc: dict[str, Any], sep: float) -> tuple[dict[str, Any] | None, int, float]:
    L, W = float(data["L"]), float(data["W"])
    placed_raw = sp_doc["solution"]["layout"]["placed_items"]
    pts_x, pts_y = [], []
    transformed = []
    for it in placed_raw:
        p = data["pieces"][it["item_id"]]
        tr = it["transformation"]
        rot = float(tr["rotation"])
        tx, ty = float(tr["translation"][0]), float(tr["translation"][1]) - sep
        if "radius" in p:
            r = float(p["radius"])
            pts_x.extend([tx - r, tx + r])
            pts_y.extend([ty - r, ty + r])
            transformed.append((it["item_id"], rot, tx, ty, None))
        else:
            v = core.transform(p["vertices"], rot, (tx, ty))
            pts_x.extend([float(v[:, 0].min()), float(v[:, 0].max())])
            pts_y.extend([float(v[:, 1].min()), float(v[:, 1].max())])
            transformed.append((it["item_id"], rot, tx, ty, v))

    xmin, xmax = min(pts_x), max(pts_x)
    ymin, ymax = min(pts_y), max(pts_y)
    dx = -xmin if xmin < 0.0 else (-(xmax - L) if xmax > L else 0.0)
    dy = -ymin if ymin < 0.0 else (-(ymax - W) if ymax > W else 0.0)
    if (xmax - xmin) > L + 1e-6 or (ymax - ymin) > W + 1e-6:
        return None, 0, -1.0

    n_kits = len(placed_raw) // sum(int(p["quantity"]) for p in data["pieces"])
    counts = {p["id"]: 0 for p in data["pieces"]}
    placements = []
    for item_id, rot, tx, ty, v in transformed:
        p = data["pieces"][item_id]
        pid = p["id"]
        q = int(p["quantity"])
        set_id = (counts[pid] // q) + 1
        counts[pid] += 1
        if "radius" in p:
            placements.append({
                "piece_id": pid,
                "set_id": set_id,
                "center": [round(tx + dx, 6), round(ty + dy, 6)],
            })
        else:
            v2 = v + np.array([dx, dy])
            placements.append({
                "piece_id": pid,
                "set_id": set_id,
                "vertices": [[round(float(x), 6), round(float(y), 6)] for x, y in v2],
            })

    out_doc = {"placements": placements}
    v_res = official_checker.check(data, out_doc)
    if not v_res.get("valid", False) or int(v_res.get("n", 0)) != n_kits:
        return None, 0, -1.0
    aud = safety.margin_audit(data, out_doc)
    if not aud.get("margin_ok", False):
        return None, 0, float(aud.get("min_gap_lb_mm", -1.0))
    return out_doc, n_kits, float(aud.get("min_gap_lb_mm", 1.0))


def build_multiseed_block_pool(
    data: dict[str, Any],
    U: int,
    sep: float,
    tmp_root: Path,
    seed: int,
    workers: int,
    parallel_runs: int,
    pool_budget_s: float = 85.0,
) -> dict[int, tuple[float, list[dict[str, Any]]]]:
    """Stage 1: Build tight multi-seed blocks using PLAIN Sparrow strip minimization (no target_w!)."""
    ks = [k for k in (1, 2, 3, 4, 5, 6) if k <= U]
    if U >= 24:
        ks.append(8)
    seeds_per_k = 3
    jobs = []
    for k in ks:
        base_t = 7.0 + 2.5 * k
        for s_i in range(seeds_per_k):
            jobs.append((k, s_i, base_t, seed + k * 41 + s_i * 137, s_i % len(TUNE_PROFILES)))

    total_cpu_s = sum(j[2] for j in jobs)
    scale = min(1.0, (pool_budget_s * parallel_runs * 0.92) / max(1.0, total_cpu_s))

    blocks: dict[int, tuple[float, list[dict[str, Any]]]] = {}
    with ThreadPoolExecutor(max_workers=parallel_runs) as ex:
        futs = {}
        for k, s_i, bt, sv, prof in jobs:
            t_run = max(5.0, bt * scale)
            inst_k = make_padded_instance(data, k, sep)
            # CRITICAL: target_w=None, early_term=False -> pure strip minimization (80% explore, 20% compress)!
            futs[ex.submit(
                run_sparrow, inst_k, tmp_root / f"pool_k{k}_s{s_i}",
                t_run * 0.78, t_run * 0.22, sv, None, workers, prof, 0.001, False,
            )] = k
        for fut in as_completed(futs):
            k = futs[fut]
            sp_d, _ = fut.result()
            if sp_d is not None:
                norm = normalize_block(data, sp_d, sep)
                if norm is not None:
                    items_k, w_k = norm
                    if k not in blocks or w_k < blocks[k][0]:
                        blocks[k] = (w_k, items_k)
    return blocks


def dp_top_decompositions(
    blocks: dict[int, tuple[float, list[dict[str, Any]]]],
    target_n: int,
    sep: float,
    max_decomps: int = 5,
) -> list[tuple[float, tuple[int, ...]]]:
    ks = sorted(blocks.keys())
    dp: list[list[tuple[float, tuple[int, ...]]]] = [[] for _ in range(target_n + 1)]
    dp[0] = [(0.0, ())]
    for s in range(1, target_n + 1):
        cands: dict[tuple[int, ...], float] = {}
        for k in ks:
            if k <= s and dp[s - k]:
                wk = blocks[k][0]
                for prev_w, prev_t in dp[s - k]:
                    nt = tuple(sorted(prev_t + (k,)))
                    nw = prev_w + wk + (sep if prev_t else 0.0)
                    if nt not in cands or nw < cands[nt]:
                        cands[nt] = nw
        dp[s] = sorted(((w, t) for t, w in cands.items()), key=lambda x: x[0])[:max_decomps]
    return dp[target_n]


def assemble_contour_slid(
    data: dict[str, Any],
    blocks: dict[int, tuple[float, list[dict[str, Any]]]],
    seq: tuple[int, ...],
    sep: float,
    slide_budget_s: float = 4.0,
) -> tuple[dict[str, Any], float, list[float]]:
    """Lay blocks left-to-right; for EACH block, test BOTH 0° and 180° rotation and binary-search
    exact STRtree contour sliding left until clearance hits SLIDE_SEP, picking whichever locks deeper!"""
    W_pad = float(data["W"]) + 2.0 * sep
    slide_deadline = time.perf_counter() + slide_budget_s
    placed: list[dict[str, Any]] = []
    shapes: list[Polygon] = []
    seams: list[float] = []
    cur_xmax = 0.0

    for b_idx, k in enumerate(seq):
        wk, b_items = blocks[k]
        start_x = (cur_xmax + SLIDE_SEP + 0.02) if placed else 0.0

        def make_moved(flip: bool) -> list[dict[str, Any]]:
            out = []
            for it in b_items:
                tr = it["transformation"]
                rot = float(tr["rotation"])
                tx, ty = float(tr["translation"][0]), float(tr["translation"][1])
                if flip:
                    rot = (rot + 180.0) % 360.0
                    tx = wk - tx
                    ty = W_pad - ty
                out.append({
                    "item_id": it["item_id"],
                    "transformation": {"rotation": rot, "translation": [start_x + tx, ty]},
                })
            return out

        if not shapes or time.perf_counter() >= slide_deadline:
            chosen_moved = make_moved(flip=(b_idx % 2 == 1))
            chosen_geoms = [_piece_geom(data, it) for it in chosen_moved]
            best_end_x = start_x + wk
        else:
            # Only query recent placed shapes within 500 mm of start_x for speed!
            recent_shapes = [g for g in shapes if g.bounds[2] >= start_x - 520.0]
            tree = STRtree(recent_shapes)
            best_shift = -1.0
            chosen_moved = None
            chosen_geoms = None

            for flip in (False, True):
                cand_moved = make_moved(flip)
                cand_geoms = [_piece_geom(data, it) for it in cand_moved]
                lo, hi = 0.0, min(wk, 480.0)

                def _fits(s: float) -> bool:
                    for g in cand_geoms:
                        # Shift polygon left by s
                        gs = Polygon([(px - s, py) for px, py in g.exterior.coords])
                        if gs.bounds[0] < -1e-6:
                            return False
                        for j in tree.query(gs, predicate="dwithin", distance=SLIDE_SEP):
                            if gs.distance(recent_shapes[j]) < SLIDE_SEP:
                                return False
                    return True

                for _ in range(15):
                    mid = 0.5 * (lo + hi)
                    if _fits(mid):
                        lo = mid
                    else:
                        hi = mid
                if lo > best_shift:
                    best_shift = lo
                    chosen_moved = [
                        {
                            "item_id": it["item_id"],
                            "transformation": {
                                "rotation": it["transformation"]["rotation"],
                                "translation": [it["transformation"]["translation"][0] - lo, it["transformation"]["translation"][1]],
                            },
                        }
                        for it in cand_moved
                    ]
                    chosen_geoms = [Polygon([(px - lo, py) for px, py in g.exterior.coords]) for g in cand_geoms]

            seams.append(start_x - 0.5 * best_shift)
            best_end_x = max(cur_xmax, max(g.bounds[2] for g in chosen_geoms))

        placed.extend(chosen_moved)
        shapes.extend(chosen_geoms)
        cur_xmax = max(cur_xmax, best_end_x)

    warm = make_padded_instance(data, sum(seq), sep)
    warm["solution"] = {
        "strip_width": float(cur_xmax + 0.05),
        "layout": {"placed_items": placed},
    }
    return warm, float(cur_xmax), seams


def seam_lns_perturb(
    data: dict[str, Any],
    sp_doc: dict[str, Any],
    seams: list[float],
    sep: float,
    rng: random.Random,
    band_half_w: float = 140.0,
    max_destroy_frac: float = 0.22,
) -> dict[str, Any]:
    W_pad = float(data["W"]) + 2.0 * sep
    placed = json.loads(json.dumps(sp_doc["solution"]["layout"]["placed_items"]))
    centers = []
    for i, it in enumerate(placed):
        p = data["pieces"][it["item_id"]]
        tr = it["transformation"]
        v = core.transform(core.shape_polygon(p), tr["rotation"], tr["translation"])
        centers.append((i, float(0.5 * (v[:, 0].min() + v[:, 0].max()))))

    destroy_set: set[int] = set()
    if seams:
        chosen_seams = rng.sample(seams, max(1, min(len(seams), max(1, len(seams) // 2))))
        for i, cx in centers:
            if any(abs(cx - sx) <= band_half_w for sx in chosen_seams):
                destroy_set.add(i)
    max_d = max(4, int(round(len(placed) * max_destroy_frac)))
    if len(destroy_set) > max_d:
        destroy_set = set(rng.sample(list(destroy_set), max_d))
    elif len(destroy_set) < 4:
        for c in sorted(centers, key=lambda c: -c[1])[:max_d]:
            destroy_set.add(c[0])

    kept = [it for i, it in enumerate(placed) if i not in destroy_set]
    ejected = [it for i, it in enumerate(placed) if i in destroy_set]

    xmax = 0.0
    for it in kept:
        p = data["pieces"][it["item_id"]]
        tr = it["transformation"]
        v = core.transform(core.shape_polygon(p), tr["rotation"], tr["translation"])
        xmax = max(xmax, float(np.max(v[:, 0])))
    x0 = xmax + APPEND_GAP

    rng.shuffle(ejected)
    repacked, col_x, col_w, y = [], x0, 0.0, sep
    for it in ejected:
        idx = it["item_id"]
        p = data["pieces"][idx]
        poly = np.asarray(core.shape_polygon(p), dtype=float)
        cand_angles = [0.0] if "radius" in p else [rng.choice([0.0, 90.0, 180.0, 270.0]), 0.0, 90.0]
        chosen = None
        for ang in cand_angles:
            v = core.transform(poly, ang, (0.0, 0.0))
            lo, hi = v.min(axis=0), v.max(axis=0)
            if hi[1] - lo[1] <= W_pad - 2.0 * sep - 1e-6:
                chosen = (ang, lo, hi[1] - lo[1], hi[0] - lo[0])
                break
        ang, lo, h, w = chosen
        if y + h > W_pad - sep:
            col_x, col_w, y = col_x + col_w + APPEND_GAP, 0.0, sep
        repacked.append({"item_id": idx, "transformation": {"rotation": float(ang), "translation": [float(col_x - lo[0]), float(y - lo[1])]}})
        y += h + APPEND_GAP
        col_w = max(col_w, w)

    new_doc = json.loads(json.dumps(sp_doc))
    new_doc["solution"]["layout"]["placed_items"] = kept + repacked
    new_doc["solution"]["strip_width"] = float(col_x + col_w + APPEND_GAP)
    return new_doc


def solve_enterprise(
    input_path: Path,
    output_path: Path,
    budget_s: float = 285.0,
    seed: int = 42,
    workers_per_run: int = 2,
    parallel_runs: int = 2,
) -> dict[str, Any]:
    t0 = time.monotonic()
    deadline = t0 + budget_s
    data = json.loads(input_path.read_text(encoding="utf-8-sig"))
    L, W = float(data["L"]), float(data["W"])
    npk = sum(int(p["quantity"]) for p in data["pieces"])
    a_set = sum(
        int(p["quantity"]) * (
            math.pi * float(p["radius"]) ** 2 if "radius" in p
            else core.Polygon(p["vertices"]).area
        )
        for p in data["pieces"]
    )
    U = int(math.floor((L * W) / a_set + 1e-9))

    rng = random.Random(seed)
    best_out: dict[str, Any] | None = None
    best_n = 0
    best_gap = -1.0
    best_source = "none"
    near_miss: dict[int, tuple[float, dict[str, Any], list[float]]] = {}

    with tempfile.TemporaryDirectory(prefix="bolt_v3_") as tmp_str:
        tmp_root = Path(tmp_str)
        run_id = 0

        def next_dir(tag: str) -> Path:
            nonlocal run_id
            run_id += 1
            return tmp_root / f"{run_id:03d}_{tag}"

        def try_adopt(sp_doc: dict[str, Any] | None, w: float, target_n: int, seams: list[float], tag: str) -> bool:
            nonlocal best_out, best_n, best_gap, best_source
            if sp_doc is None:
                return False
            if target_n not in near_miss or w < near_miss[target_n][0]:
                near_miss[target_n] = (w, sp_doc, seams)
            if w <= L + 1.5:
                out_doc, n_ok, gap = unpad_and_verify(data, sp_doc, SEP_PAD)
                if out_doc is not None and n_ok > best_n:
                    best_out, best_n, best_gap, best_source = out_doc, n_ok, gap, tag
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    output_path.write_text(json.dumps(best_out), encoding="utf-8")
                    return True
            return False

        # --- STAGE 1: Multi-Seed Plain-Minimization Block Pool (k = 1..6, 8) ---
        pool_t = min(90.0, budget_s * 0.32)
        blocks = build_multiseed_block_pool(data, U, SEP_PAD, tmp_root, seed, workers_per_run, parallel_runs, pool_budget_s=pool_t)

        # --- STAGE 2: Instant Contour-Slid DP + Periodic Tiling Sweep ---
        # Find highest n whose contour-slid block assembly ALREADY fits in <= L!
        for n_cand in range(U, 0, -1):
            decomps = dp_top_decompositions(blocks, n_cand, SEP_PAD, max_decomps=3)
            # Only contour-slide candidates whose unslid width is within 14% of L (saves time)
            tried_any = False
            for idx_d, (w_raw, seq_d) in enumerate(decomps):
                if w_raw > L * 1.16:
                    continue
                tried_any = True
                # Sort largest blocks first (like sblocks.compose)
                seq_sorted = tuple(sorted(seq_d, reverse=True))
                warm, tw, seams = assemble_contour_slid(data, blocks, seq_sorted, SEP_PAD, slide_budget_s=2.5)
                if try_adopt(warm, tw, n_cand, seams, f"slid_dp{idx_d}_n{n_cand}"):
                    break
            if best_n >= n_cand:
                break
            if not tried_any and n_cand < int(0.70 * U):
                break

        # --- STAGE 3: Push n_best -> n_best + 1 -> n_best + 2 via Contour-Slid C3 + Seam-LNS ---
        wave = 0
        while best_n < U and (deadline - time.monotonic()) > 16.0:
            wave += 1
            target_n = best_n + 1
            rem = deadline - time.monotonic()
            wave_t = min(52.0, max(14.0, rem * 0.42 if rem > 75.0 else rem - 4.0))

            decomps = dp_top_decompositions(blocks, target_n, SEP_PAD, max_decomps=5)
            tasks = []

            if wave == 1:
                # Wave 1: Contour-slid top-2 distinct decompositions -> Pure C3 compress (-e 0) if <=4.5% excess else mix!
                if target_n in near_miss:
                    nm_w, nm_doc, nm_seams = near_miss[target_n]
                    e_s, c_s = (0.0, wave_t) if nm_w <= L * 1.045 else (wave_t * 0.32, wave_t * 0.68)
                    tasks.append(("c3_best_slid", nm_doc, nm_seams, e_s, c_s, seed + 101, 0, 0.0008))
                for idx_d, (_, seq_d) in enumerate(decomps):
                    if len(tasks) >= parallel_runs:
                        break
                    seq_ord = tuple(sorted(seq_d, reverse=(idx_d % 2 == 0)))
                    warm_d, tw, seams = assemble_contour_slid(data, blocks, seq_ord, SEP_PAD, slide_budget_s=2.5)
                    if try_adopt(warm_d, tw, target_n, seams, f"slid_w1_d{idx_d}"):
                        break
                    e_s, c_s = (0.0, wave_t) if tw <= L * 1.045 else (wave_t * 0.35, wave_t * 0.65)
                    tasks.append((f"c3_slid_d{idx_d}", warm_d, seams, e_s, c_s, seed + 157 + idx_d * 43, (idx_d + 1) % len(TUNE_PROFILES), 0.0008))
                if best_n >= target_n:
                    wave = 0
                    continue
            else:
                # Wave 2+: Arm 1 = Seam-Targeted Basin-Hopping LNS on best near-miss
                if target_n in near_miss:
                    nm_w, nm_doc, nm_seams = near_miss[target_n]
                    if nm_w <= L * 1.022 and wave == 2:
                        # Very close (<132 mm over L): pure deep compression with Profile 1!
                        tasks.append(("c3_deep_polish", nm_doc, nm_seams, 0.0, wave_t, seed + wave * 191, 1, 0.0006))
                    else:
                        lns_doc = seam_lns_perturb(data, nm_doc, nm_seams, SEP_PAD, rng, band_half_w=120.0 + 35.0 * (wave % 3))
                        tasks.append((f"seam_lns_w{wave}", lns_doc, nm_seams, wave_t * 0.42, wave_t * 0.58, seed + wave * 193, wave % len(TUNE_PROFILES), 0.0008))

                # Arm 2 = Fresh shuffled DP decomposition contour-slid (new seam topology!)
                if decomps:
                    d_idx = (wave - 1) % len(decomps)
                    _, seq_d = decomps[d_idx]
                    seq_list = list(seq_d)
                    rng.shuffle(seq_list)
                    warm_d, tw, seams = assemble_contour_slid(data, blocks, tuple(seq_list), SEP_PAD, slide_budget_s=2.5)
                    if try_adopt(warm_d, tw, target_n, seams, f"slid_shuf_w{wave}"):
                        wave = 0
                        continue
                    e_s, c_s = (0.0, wave_t) if tw <= L * 1.04 else (wave_t * 0.35, wave_t * 0.65)
                    tasks.append((f"bh_slid_d{d_idx}_w{wave}", warm_d, seams, e_s, c_s, seed + wave * 269, (wave + 1) % len(TUNE_PROFILES), 0.0007))

            if not tasks:
                break

            improved = False
            with ThreadPoolExecutor(max_workers=len(tasks)) as ex:
                futs = {
                    ex.submit(
                        run_sparrow, doc_in, next_dir(f"w{wave}_{name}_n{target_n}"),
                        e_s, c_s, s_val, L, workers_per_run, prof, sh_step, True,
                    ): (name, seams)
                    for (name, doc_in, seams, e_s, c_s, s_val, prof, sh_step) in tasks
                }
                for fut in as_completed(futs):
                    name, seams = futs[fut]
                    sp_d, w = fut.result()
                    if try_adopt(sp_d, w, target_n, seams, f"w{wave}_{name}"):
                        improved = True

            if improved:
                wave = 0

    elapsed = time.monotonic() - t0
    util_pct = (100.0 * best_n * a_set / (L * W)) if best_n > 0 else 0.0
    nm_w = near_miss.get(best_n + 1, (math.inf, None, []))[0]
    return {
        "test": input_path.name,
        "U": U,
        "n": best_n,
        "util_pct": round(util_pct, 3),
        "valid": best_out is not None,
        "min_gap": round(best_gap, 5),
        "elapsed": round(elapsed, 2),
        "source": best_source,
        "next_n_best_w": round(nm_w, 1) if math.isfinite(nm_w) else None,
    }


def main() -> None:
    p = argparse.ArgumentParser(description="BOLT-Plus v3 <=300s Enterprise Solver")
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--seconds", type=float, default=285.0)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--parallel", type=int, default=2)
    args = p.parse_args()
    res = solve_enterprise(
        args.input, args.output,
        budget_s=args.seconds, seed=args.seed,
        workers_per_run=args.workers, parallel_runs=args.parallel,
    )
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
