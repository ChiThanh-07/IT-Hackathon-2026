"""Independent Finals-rule cross-checker and 3-mode A/B benchmark harness.

Does NOT import check.py. Independently validates official IT Hackathon 2026
Finals rules (Muc 4, 5, 6) via Shapely + NumPy and runs parallel A/B benchmarks
across free / fixed / set modes with pooled BTC efficiency and baseline deltas.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import json
from math import isfinite
from numbers import Integral, Real
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import shapely as sh

TOL = 0.01        # Official tolerance: 0.01 mm (vertex, bounds, overlap depth)
NUM_EPS = 1e-9
MODES = ("free", "fixed", "set")
VALID_SIZES = ("S", "M", "L", "XL")

ALL10 = (
    "228", "232161", "282626", "44720", "54304",
    "9968", "IN51", "PPJ-QJM-002-100CT", "V3207-BLUE", "Z80252",
)
HARD3 = ("9968", "V3207-BLUE", "228")

ROOT = Path(__file__).resolve().parent


def _is_int(v) -> bool:
    return isinstance(v, Integral) and not isinstance(v, bool)


def _is_pos_int(v) -> bool:
    return _is_int(v) and v > 0


def _is_nonneg_int(v) -> bool:
    return _is_int(v) and v >= 0


def _is_pos_real(v) -> bool:
    return isinstance(v, Real) and not isinstance(v, bool) and isfinite(float(v)) and float(v) > 0.0


def _is_id(v) -> bool:
    return _is_int(v) or (isinstance(v, str) and bool(v.strip()))


def _load_json(obj_or_path) -> dict:
    if isinstance(obj_or_path, dict):
        return obj_or_path
    return json.loads(Path(obj_or_path).read_text(encoding="utf-8-sig"))


def _parse_vertices(raw) -> np.ndarray | None:
    try:
        arr = np.asarray(raw, dtype=float)
    except (TypeError, ValueError):
        return None
    if arr.ndim != 2 or arr.shape[1] != 2 or arr.shape[0] < 3 or not np.isfinite(arr).all():
        return None
    return arr


def _fits_translation(offsets: np.ndarray) -> bool:
    """True iff exists T=(tx,ty) with max_k ||offsets[k] - T||_2 <= TOL."""
    span = np.ptp(offsets, axis=0)
    if span.max() > 2.0 * TOL + NUM_EPS:
        return False
    mid = 0.5 * (offsets.min(axis=0) + offsets.max(axis=0))
    if np.linalg.norm(offsets - mid, axis=1).max() <= TOL + NUM_EPS:
        return True
    return float(sh.minimum_bounding_radius(sh.multipoints(offsets))) <= TOL + NUM_EPS


def _signed_area(pts: np.ndarray) -> float:
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def audit_plan(
    input_json,
    output_json,
    mode: str,
    max_layers: int | None = None,
    max_sets: int | None = None,
    max_len: float | None = None,
) -> dict:
    """Independently audit a cutting plan against all official Finals rules.

    Accepts file paths or parsed dicts for input_json and output_json.
    Returns a dict with valid (bool), errors (list[str]), and exact BTC metrics.
    """
    errors: list[str] = []

    def fail(msg: str) -> dict:
        errors.append(msg)
        return {"valid": False, "errors": errors}

    if mode not in MODES:
        return fail(f"Invalid mode: {mode!r}")
    if max_layers is not None and not _is_pos_int(max_layers):
        return fail(f"Invalid max_layers: {max_layers!r}")
    if max_sets is not None and not _is_pos_int(max_sets):
        return fail(f"Invalid max_sets: {max_sets!r}")
    if max_len is not None and not _is_pos_real(max_len):
        return fail(f"Invalid max_len: {max_len!r}")

    try:
        inp = _load_json(input_json)
        out = _load_json(output_json)
    except Exception as exc:
        return fail(f"JSON load error: {exc}")

    if not isinstance(inp, dict) or not isinstance(out, dict):
        return fail("Input and output JSON must be objects")

    # 1. Parse input specification
    W_raw = inp.get("W")
    if not _is_pos_real(W_raw):
        return fail(f"Invalid input W: {W_raw!r}")
    W = float(W_raw)

    order_raw = inp.get("order")
    if not isinstance(order_raw, dict) or not order_raw:
        return fail("Invalid or empty input order")
    active_order: dict[str, int] = {}
    for s, n in order_raw.items():
        if s not in VALID_SIZES or not _is_nonneg_int(n):
            return fail(f"Invalid order entry: {s!r}: {n!r}")
        if n > 0:
            active_order[s] = int(n)
    if not active_order:
        return fail("Input order has zero total demand")

    pieces_raw = inp.get("pieces")
    if not isinstance(pieces_raw, list) or not pieces_raw:
        return fail("Invalid or empty input pieces")

    templates: dict[tuple[str, object], np.ndarray] = {}
    template_sign: dict[tuple[str, object], int] = {}
    expected_qty: dict[str, Counter] = defaultdict(Counter)
    size_area_mm2: Counter = Counter()

    for idx, p in enumerate(pieces_raw):
        if not isinstance(p, dict):
            return fail(f"Input piece[{idx}] is not an object")
        s, pid, qty = p.get("size"), p.get("id"), p.get("quantity")
        if s not in VALID_SIZES or not _is_id(pid) or not _is_pos_int(qty):
            return fail(f"Invalid input piece[{idx}] metadata")
        key = (s, pid)
        if key in templates:
            return fail(f"Duplicate input piece template: {key}")
        verts = _parse_vertices(p.get("vertices"))
        if verts is None:
            return fail(f"Invalid vertices on input piece {key}")
        poly = sh.Polygon(verts)
        if not poly.is_valid or poly.area <= 0.0:
            return fail(f"Invalid input polygon {key}")
        templates[key] = verts
        sa = _signed_area(verts)
        template_sign[key] = 1 if sa > 0 else (-1 if sa < 0 else 0)
        expected_qty[s][pid] = int(qty)
        size_area_mm2[s] += int(qty) * float(poly.area)

    for s in active_order:
        if s not in expected_qty:
            return fail(f"Missing input templates for ordered size {s}")

    # 2. Validate output top-level schema
    markers_raw = out.get("markers")
    placements_raw = out.get("placements")
    if not isinstance(markers_raw, list) or not markers_raw:
        return fail("Output 'markers' must be a non-empty list")
    if not isinstance(placements_raw, list) or not placements_raw:
        return fail("Output 'placements' must be a non-empty list")

    markers_by_id: dict[object, list[int]] = {}
    marker_order: list[object] = []
    for idx, m in enumerate(markers_raw):
        if not isinstance(m, dict):
            errors.append(f"markers[{idx}] is not an object")
            continue
        mid = m.get("marker_id")
        spreads = m.get("spreads")
        if not _is_id(mid):
            errors.append(f"markers[{idx}] invalid marker_id: {mid!r}")
            continue
        if mid in markers_by_id:
            errors.append(f"Duplicate marker_id: {mid!r}")
            continue
        if not isinstance(spreads, list) or not spreads:
            errors.append(f"Marker {mid}: 'spreads' must be a non-empty list")
            continue
        bad_spread = False
        for k in spreads:
            if not _is_pos_int(k):
                errors.append(f"Marker {mid}: non-positive/non-int spread {k!r}")
                bad_spread = True
            elif max_layers is not None and k > max_layers:
                errors.append(f"Marker {mid}: spread {k} exceeds max_layers={max_layers}")
                bad_spread = True
        if not bad_spread:
            markers_by_id[mid] = [int(k) for k in spreads]
            marker_order.append(mid)

    by_marker: dict[object, list[dict]] = defaultdict(list)
    for idx, pl in enumerate(placements_raw):
        if not isinstance(pl, dict):
            errors.append(f"placements[{idx}] is not an object")
            continue
        mid = pl.get("marker_id")
        if not _is_id(mid) or mid not in markers_by_id:
            errors.append(f"placements[{idx}] references unknown marker_id: {mid!r}")
            continue
        by_marker[mid].append(pl)

    if errors:
        return {"valid": False, "errors": errors}

    # 3. Validate each marker geometrically & combinatorially
    produced: Counter = Counter()
    total_fabric_mm = 0.0
    total_area_mm2 = 0.0
    max_layers_used = 0
    max_sets_used = 0
    max_len_mm_used = 0.0
    max_overlap_area = 0.0
    marker_metrics: list[dict] = []

    for mid in marker_order:
        pls = by_marker.get(mid)
        if not pls:
            errors.append(f"Marker {mid}: has no placements")
            continue

        set_size: dict[object, str] = {}
        set_orient_mask: dict[object, int] = {}
        set_counts: dict[object, Counter] = defaultdict(Counter)
        polys: list[sh.Polygon] = []
        marker_max_x = -float("inf")
        marker_ok = True

        for idx, pl in enumerate(pls):
            sid = pl.get("set_id")
            s = pl.get("size")
            pid = pl.get("piece_id")
            if not _is_id(sid):
                errors.append(f"Marker {mid} placement[{idx}]: invalid set_id {sid!r}")
                marker_ok = False
                continue
            if s not in active_order:
                errors.append(f"Marker {mid} placement[{idx}]: size {s!r} not in active order")
                marker_ok = False
                continue
            key = (s, pid)
            if not _is_id(pid) or key not in templates:
                errors.append(f"Marker {mid} placement[{idx}]: unknown piece {key!r}")
                marker_ok = False
                continue
            if sid in set_size and set_size[sid] != s:
                errors.append(f"Marker {mid} set {sid}: mixed sizes {set_size[sid]} and {s}")
                marker_ok = False
                continue
            set_size[sid] = s
            set_counts[sid][pid] += 1

            q = _parse_vertices(pl.get("vertices"))
            if q is None:
                errors.append(f"Marker {mid} placement[{idx}] ({s}/{pid}): invalid vertices")
                marker_ok = False
                continue
            p = templates[key]
            if q.shape != p.shape:
                errors.append(
                    f"Marker {mid} placement[{idx}] ({s}/{pid}): vertex count {len(q)} != {len(p)}"
                )
                marker_ok = False
                continue

            # Rigid 0° / 180° check in exact vertex order (forbids reflection & arbitrary angles)
            fit0 = _fits_translation(q - p)
            fit180 = False if mode == "fixed" else _fits_translation(q + p)
            bits = (1 if fit0 else 0) | (2 if fit180 else 0)

            # Orientation (signed area) guard against mirror reflections
            q_sa = _signed_area(q)
            q_sign = 1 if q_sa > 0 else (-1 if q_sa < 0 else 0)
            if bits == 0 or q_sign != template_sign[key]:
                errors.append(
                    f"Marker {mid} placement[{idx}] ({s}/{pid}): invalid rigid {mode} transform"
                )
                marker_ok = False
                continue

            if mode == "set":
                new_mask = set_orient_mask.get(sid, 3) & bits
                if new_mask == 0:
                    errors.append(f"Marker {mid} set {sid}: mixed 0/180 angles in 'set' mode")
                    marker_ok = False
                    continue
                set_orient_mask[sid] = new_mask

            # Bounds check
            xmin = float(q[:, 0].min())
            xmax = float(q[:, 0].max())
            ymin = float(q[:, 1].min())
            ymax = float(q[:, 1].max())
            if xmin < -TOL - NUM_EPS or ymin < -TOL - NUM_EPS or ymax > W + TOL + NUM_EPS:
                errors.append(
                    f"Marker {mid} placement[{idx}] ({s}/{pid}): out of bounds "
                    f"x=[{xmin:.4f},{xmax:.4f}], y=[{ymin:.4f},{ymax:.4f}] (W={W})"
                )
                marker_ok = False
                continue
            if xmax > marker_max_x:
                marker_max_x = xmax

            poly = sh.Polygon(q)
            if not poly.is_valid or poly.area <= 0.0:
                errors.append(f"Marker {mid} placement[{idx}] ({s}/{pid}): invalid polygon")
                marker_ok = False
                continue
            polys.append(poly)

        # Set count & piece quantity completeness
        if max_sets is not None and len(set_size) > max_sets:
            errors.append(f"Marker {mid}: {len(set_size)} sets exceeds max_sets={max_sets}")
            marker_ok = False
        for sid, s in set_size.items():
            if set_counts[sid] != expected_qty[s]:
                errors.append(f"Marker {mid} set {sid} ({s}): piece quantity mismatch")
                marker_ok = False

        # Length check (measured from x = 0)
        if marker_max_x <= 0.0:
            errors.append(f"Marker {mid}: non-positive length {marker_max_x}")
            marker_ok = False
        elif max_len is not None and marker_max_x > float(max_len) + TOL + NUM_EPS:
            errors.append(
                f"Marker {mid}: length {marker_max_x:.4f} mm exceeds max_len={max_len}"
            )
            marker_ok = False

        # Pairwise polygon overlap check via Shapely STRtree
        if marker_ok and len(polys) > 1:
            tree = sh.STRtree(polys)
            idx_i, idx_j = tree.query(polys, predicate="intersects")
            mask = idx_i < idx_j
            for i, j in zip(idx_i[mask], idx_j[mask]):
                pi, pj = polys[int(i)], polys[int(j)]
                inter = pi.intersection(pj)
                iarea = float(inter.area)
                if iarea <= 1e-10:
                    continue
                if iarea > max_overlap_area:
                    max_overlap_area = iarea
                if pi.covers(pj) or pj.covers(pi):
                    errors.append(
                        f"Marker {mid}: containment overlap between pieces {i} & {j} "
                        f"(area={iarea:.4f} mm2)"
                    )
                    marker_ok = False
                    break
                eroded = inter.buffer(-(TOL / 2.0 + NUM_EPS))
                eroded_area = 0.0 if eroded.is_empty else float(eroded.area)
                if not eroded.is_empty or eroded_area > 1e-4:
                    errors.append(
                        f"Marker {mid}: overlap > {TOL}mm between pieces {i} & {j} "
                        f"(area={iarea:.4f} mm2, eroded={eroded_area:.6f} mm2)"
                    )
                    marker_ok = False
                    break

        spreads = markers_by_id[mid]
        layers = sum(spreads)
        ratio = Counter(set_size.values())
        for s, cnt in ratio.items():
            produced[s] += cnt * layers

        marker_area_mm2 = sum(size_area_mm2[s] * cnt for s, cnt in ratio.items())
        if marker_max_x > 0.0:
            total_fabric_mm += marker_max_x * layers
            total_area_mm2 += marker_area_mm2 * layers
            max_len_mm_used = max(max_len_mm_used, marker_max_x)
        max_layers_used = max(max_layers_used, max(spreads))
        max_sets_used = max(max_sets_used, len(set_size))

        marker_metrics.append({
            "marker_id": mid,
            "ratio": dict(ratio),
            "layers": layers,
            "spreads": spreads,
            "length_m": marker_max_x / 1000.0 if marker_max_x > 0.0 else 0.0,
            "efficiency_pct": (
                100.0 * marker_area_mm2 / (marker_max_x * W) if marker_max_x > 0.0 else 0.0
            ),
        })

    # 4. Exact order verification across S, M, L, XL (zero surplus, zero shortage)
    for s in VALID_SIZES:
        req = active_order.get(s, 0)
        got = produced.get(s, 0)
        if got != req:
            errors.append(f"Order mismatch for size {s}: got {got}, expected {req}")

    if total_fabric_mm <= 0.0 or not isfinite(total_fabric_mm):
        errors.append(f"Invalid total fabric length: {total_fabric_mm}")

    order_area_m2 = sum(active_order[s] * size_area_mm2[s] for s in active_order) / 1e6
    fabric_m = total_fabric_mm / 1000.0
    W_m = W / 1000.0
    used_area_m2 = fabric_m * W_m
    eta_pct = 100.0 * order_area_m2 / used_area_m2 if used_area_m2 > 0.0 else 0.0
    waste_m = max(0.0, fabric_m - order_area_m2 / W_m) if W_m > 0.0 else 0.0

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "fabric_m": fabric_m,
        "order_area_m2": order_area_m2,
        "used_area_m2": used_area_m2,
        "waste_m": waste_m,
        "eta_pct": eta_pct,
        "W_mm": W,
        "marker_count": len(marker_metrics),
        "spread_count": sum(len(m["spreads"]) for m in marker_metrics),
        "max_layers_used": max_layers_used,
        "max_sets_used": max_sets_used,
        "max_len_mm": max_len_mm_used,
        "max_overlap_area_mm2": max_overlap_area,
        "order_produced": {s: produced.get(s, 0) for s in active_order},
        "markers": marker_metrics,
    }


def _find_default_data() -> Path:
    candidates = [
        Path.home() / "Downloads" / "dataset-FinalHackathon",
        ROOT.parent.parent / "dataset-FinalHackathon",
        ROOT.parent / "dataset-FinalHackathon",
    ]
    for p in candidates:
        if p.is_dir():
            return p
    return candidates[0]


def _resolve_cases(spec: str, data_dir: Path) -> list[tuple[str, Path]]:
    low = spec.strip().lower()
    if low == "all10":
        stems = list(ALL10)
    elif low == "hard3":
        stems = list(HARD3)
    else:
        stems = [x.strip() for x in spec.split(",") if x.strip()]
    out = []
    for item in stems:
        p = Path(item)
        if p.is_file():
            out.append((p.stem, p))
        else:
            stem = p.stem if item.lower().endswith(".json") else item
            out.append((stem, data_dir / f"{stem}.json"))
    return out


def _resolve_modes(modes_arg: str | None, mode_arg: str | None) -> list[str]:
    raw = mode_arg if mode_arg is not None else (modes_arg or "free,fixed,set")
    if raw.strip().lower() == "all":
        return list(MODES)
    out = [m.strip().lower() for m in raw.split(",") if m.strip()]
    for m in out:
        if m not in MODES:
            raise ValueError(f"Unknown mode: {m!r}")
    return list(dict.fromkeys(out))


def _audit_case_dir(
    case_name: str,
    input_path: Path,
    case_dir: Path,
    mode: str,
    max_layers: int | None,
    max_sets: int | None,
    max_len: float | None,
    wall_s: float | None = None,
) -> dict:
    """Audit plan_1.json, plan_2.json, plan_3.json and cross-check report.json."""
    rec: dict = {
        "mode": mode,
        "case": case_name,
        "valid": False,
        "plan1_valid": False,
        "plans_valid": 0,
        "plans_expected": 3,
        "all3_valid": False,
        "eta_pct": None,
        "fabric_m": None,
        "order_area_m2": None,
        "used_area_m2": None,
        "waste_m": None,
        "W_mm": None,
        "markers": None,
        "spreads": None,
        "wall_s": wall_s,
        "report_match": None,
        "report_diffs": [],
        "errors": [],
    }
    if not input_path.is_file():
        rec["errors"].append(f"Input file not found: {input_path}")
        return rec

    inp = _load_json(input_path)
    report = None
    report_path = case_dir / "report.json"
    if report_path.is_file():
        try:
            report = _load_json(report_path)
            if rec["wall_s"] is None and isinstance(report.get("elapsed_s"), Real):
                rec["wall_s"] = float(report["elapsed_s"])
        except Exception as exc:
            rec["errors"].append(f"report.json parse error: {exc}")

    audits: list[dict | None] = []
    for k in (1, 2, 3):
        pfile = case_dir / f"plan_{k}.json"
        if not pfile.is_file():
            rec["errors"].append(f"Missing {pfile.name}")
            audits.append(None)
            continue
        res = audit_plan(inp, pfile, mode, max_layers, max_sets, max_len)
        audits.append(res)
        if res["valid"]:
            rec["plans_valid"] += 1
        else:
            rec["errors"].extend(f"plan_{k}: {e}" for e in res["errors"][:3])

    a1 = audits[0]
    if a1 is not None:
        rec["plan1_valid"] = a1["valid"]
        rec["valid"] = a1["valid"]
        if a1["valid"]:
            rec.update(
                eta_pct=a1["eta_pct"],
                fabric_m=a1["fabric_m"],
                order_area_m2=a1["order_area_m2"],
                used_area_m2=a1["used_area_m2"],
                waste_m=a1["waste_m"],
                W_mm=a1["W_mm"],
                markers=a1["marker_count"],
                spreads=a1["spread_count"],
            )

    rec["all3_valid"] = rec["plans_valid"] == 3

    # Cross-check against report.json if present
    if report is not None and isinstance(report.get("plans"), list):
        diffs: list[str] = []
        rplans = report["plans"]
        for idx, a in enumerate(audits):
            if a is None or idx >= len(rplans):
                continue
            rp = rplans[idx]
            if bool(rp.get("valid")) != a["valid"]:
                diffs.append(f"plan_{idx+1} valid mismatch: report={rp.get('valid')} audit={a['valid']}")
            elif a["valid"]:
                df = abs(float(rp["fabric_m"]) - a["fabric_m"])
                de = abs(float(rp["efficiency_pct"]) - a["eta_pct"])
                if df > 1e-6:
                    diffs.append(f"plan_{idx+1} fabric_m diff={df:.2e}")
                if de > 1e-6:
                    diffs.append(f"plan_{idx+1} eta_pct diff={de:.2e}")
                if int(rp["marker_count"]) != a["marker_count"]:
                    diffs.append(f"plan_{idx+1} markers {rp['marker_count']} != {a['marker_count']}")
                if int(rp["spread_count"]) != a["spread_count"]:
                    diffs.append(f"plan_{idx+1} spreads {rp['spread_count']} != {a['spread_count']}")
        rec["report_diffs"] = diffs
        rec["report_match"] = len(diffs) == 0

    return rec


def _run_one(
    solver_script: Path,
    case_name: str,
    input_path: Path,
    case_out: Path,
    mode: str,
    seconds: float,
    threads: int,
    seed: int,
    max_layers: int | None,
    max_sets: int | None,
    max_len: float | None,
    columns: int | None,
) -> dict:
    case_out.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable, str(solver_script), str(input_path),
        "--mode", mode,
        "--seconds", str(seconds),
        "--seed", str(seed),
        "--out", str(case_out),
    ]
    if max_layers is not None:
        cmd += ["--layers", str(max_layers)]
    if max_sets is not None:
        cmd += ["--sets", str(max_sets)]
    if max_len is not None:
        cmd += ["--length", str(max_len)]
    if columns is not None:
        cmd += ["--columns", str(columns)]

    env = os.environ.copy()
    env["BOLT_THREADS"] = str(threads)

    t0 = time.monotonic()
    proc = subprocess.run(
        cmd,
        cwd=str(solver_script.parent),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    wall_s = time.monotonic() - t0
    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        return {
            "mode": mode,
            "case": case_name,
            "valid": False,
            "plan1_valid": False,
            "plans_valid": 0,
            "plans_expected": 3,
            "all3_valid": False,
            "eta_pct": None,
            "fabric_m": None,
            "order_area_m2": None,
            "used_area_m2": None,
            "waste_m": None,
            "W_mm": None,
            "markers": None,
            "spreads": None,
            "wall_s": wall_s,
            "report_match": None,
            "report_diffs": [],
            "errors": [f"solve.py exit {proc.returncode}: {' | '.join(err_tail)}"],
        }
    return _audit_case_dir(
        case_name, input_path, case_out, mode, max_layers, max_sets, max_len, wall_s=wall_s
    )


def _pool_stats(rows: list[dict]) -> dict:
    valid_rows = [r for r in rows if r["valid"]]
    tot_order = sum(r["order_area_m2"] for r in valid_rows)
    tot_used = sum(r["used_area_m2"] for r in valid_rows)
    tot_fab = sum(r["fabric_m"] for r in valid_rows)
    tot_wall = sum(r["wall_s"] for r in rows if r["wall_s"] is not None)
    return {
        "cases": len(rows),
        "valid_cases": len(valid_rows),
        "all3_valid_cases": sum(1 for r in rows if r["all3_valid"]),
        "eta_all_pct": 100.0 * tot_order / tot_used if tot_used > 0.0 else None,
        "total_fabric_m": tot_fab if valid_rows else None,
        "total_order_area_m2": tot_order,
        "total_used_area_m2": tot_used,
        "total_wall_s": tot_wall,
    }


def _print_report(summary: dict, baseline: dict | None = None) -> None:
    base_map: dict[tuple[str, str], dict] = {}
    if baseline is not None:
        for r in baseline.get("cases", []):
            base_map[(r["mode"], r["case"])] = r

    cmp = baseline is not None
    hdr = (
        f"{'Mode':<6} {'Case':<18} {'Valid':<6} {'Plans':<5} "
        f"{'Eta %':>8} {'Fabric m':>10} {'Mk':>3} {'Sp':>3} {'Wall s':>7}"
    )
    if cmp:
        hdr += f" {'dEta pp':>9} {'Saved m':>9}"
    sep = "-" * len(hdr)
    print(sep)
    print(hdr)
    print(sep)

    modes_present = list(dict.fromkeys(r["mode"] for r in summary["cases"]))
    for m in modes_present:
        m_rows = [r for r in summary["cases"] if r["mode"] == m]
        for r in m_rows:
            v_str = "PASS" if r["valid"] else "FAIL"
            p_str = f"{r['plans_valid']}/{r['plans_expected']}"
            e_str = f"{r['eta_pct']:.4f}" if r["eta_pct"] is not None else "-"
            f_str = f"{r['fabric_m']:.3f}" if r["fabric_m"] is not None else "-"
            mk_str = str(r["markers"]) if r["markers"] is not None else "-"
            sp_str = str(r["spreads"]) if r["spreads"] is not None else "-"
            w_str = f"{r['wall_s']:.1f}" if r["wall_s"] is not None else "-"
            line = (
                f"{r['mode']:<6} {r['case']:<18} {v_str:<6} {p_str:<5} "
                f"{e_str:>8} {f_str:>10} {mk_str:>3} {sp_str:>3} {w_str:>7}"
            )
            if cmp:
                b = base_map.get((r["mode"], r["case"]))
                if b and b["valid"] and r["valid"]:
                    de = r["eta_pct"] - b["eta_pct"]
                    sm = b["fabric_m"] - r["fabric_m"]
                    line += f" {de:+9.4f} {sm:+9.3f}"
                else:
                    line += f" {'-':>9} {'-':>9}"
            print(line)
            if not r["valid"] or r["report_match"] is False or not r["all3_valid"]:
                for err in r["errors"][:3]:
                    print(f"    ! {err}")
                for diff in r.get("report_diffs", [])[:3]:
                    print(f"    ! report.json: {diff}")

        st = summary["by_mode"][m]
        pe = f"{st['eta_all_pct']:.4f}" if st["eta_all_pct"] is not None else "-"
        pf = f"{st['total_fabric_m']:.3f}" if st["total_fabric_m"] is not None else "-"
        pw = f"{st['total_wall_s']:.1f}"
        mline = (
            f"{m:<6} {'POOLED (' + m + ')':<18} "
            f"{st['valid_cases']}/{st['cases']:<4} {st['all3_valid_cases']}/{st['cases']:<3} "
            f"{pe:>8} {pf:>10} {'':>3} {'':>3} {pw:>7}"
        )
        if cmp:
            common = [
                (r, base_map[(r["mode"], r["case"])])
                for r in m_rows
                if r["valid"] and (r["mode"], r["case"]) in base_map and base_map[(r["mode"], r["case"])]["valid"]
            ]
            if common:
                n_eta = 100.0 * sum(r["order_area_m2"] for r, _ in common) / sum(r["used_area_m2"] for r, _ in common)
                b_eta = 100.0 * sum(b["order_area_m2"] for _, b in common) / sum(b["used_area_m2"] for _, b in common)
                saved = sum(b["fabric_m"] - r["fabric_m"] for r, b in common)
                mline += f" {n_eta - b_eta:+9.4f} {saved:+9.3f}"
            else:
                mline += f" {'-':>9} {'-':>9}"
        print(sep)
        print(mline)
        print(sep)

    if len(modes_present) > 1:
        ov = summary["overall"]
        oe = f"{ov['eta_all_pct']:.4f}" if ov["eta_all_pct"] is not None else "-"
        of = f"{ov['total_fabric_m']:.3f}" if ov["total_fabric_m"] is not None else "-"
        ow = f"{ov['total_wall_s']:.1f}"
        oline = (
            f"{'ALL':<6} {'POOLED OVERALL':<18} "
            f"{ov['valid_cases']}/{ov['cases']:<4} {ov['all3_valid_cases']}/{ov['cases']:<3} "
            f"{oe:>8} {of:>10} {'':>3} {'':>3} {ow:>7}"
        )
        if cmp:
            common = [
                (r, base_map[(r["mode"], r["case"])])
                for r in summary["cases"]
                if r["valid"] and (r["mode"], r["case"]) in base_map and base_map[(r["mode"], r["case"])]["valid"]
            ]
            if common:
                n_eta = 100.0 * sum(r["order_area_m2"] for r, _ in common) / sum(r["used_area_m2"] for r, _ in common)
                b_eta = 100.0 * sum(b["order_area_m2"] for _, b in common) / sum(b["used_area_m2"] for _, b in common)
                saved = sum(b["fabric_m"] - r["fabric_m"] for r, b in common)
                oline += f" {n_eta - b_eta:+9.4f} {saved:+9.3f}"
            else:
                oline += f" {'-':>9} {'-':>9}"
        print(oline)
        print(sep)

    # Report cross-check tally
    checked_reports = [r for r in summary["cases"] if r["report_match"] is not None]
    if checked_reports:
        matched = sum(1 for r in checked_reports if r["report_match"])
        print(f"report.json cross-check: {matched}/{len(checked_reports)} exact matches (tol 1e-6)")


def _discover_audit_targets(audit_dir: Path, default_mode: str) -> list[tuple[str, str, Path]]:
    """Support both <dir>/<case>/plan_1.json and <dir>/<mode>/<case>/plan_1.json."""
    targets: list[tuple[str, str, Path]] = []
    if not audit_dir.is_dir():
        raise FileNotFoundError(f"Audit directory not found: {audit_dir}")
    for child in sorted(audit_dir.iterdir()):
        if not child.is_dir():
            continue
        if (child / "plan_1.json").is_file() or (child / "report.json").is_file():
            targets.append((default_mode, child.name, child))
        elif child.name in MODES:
            for sub in sorted(child.iterdir()):
                if sub.is_dir() and ((sub / "plan_1.json").is_file() or (sub / "report.json").is_file()):
                    targets.append((child.name, sub.name, sub))
    return targets


def _write_outputs(out_path: Path, summary: dict) -> None:
    if out_path.suffix.lower() == ".json":
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return
    out_path.mkdir(parents=True, exist_ok=True)
    (out_path / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    fields = [
        "mode", "case", "valid", "plans_valid", "all3_valid",
        "eta_pct", "fabric_m", "order_area_m2", "used_area_m2",
        "waste_m", "W_mm", "markers", "spreads", "wall_s", "report_match",
    ]
    with (out_path / "summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in summary["cases"]:
            w.writerow(r)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Independent 3-Mode Finals Auditor & A/B Benchmark")
    ap.add_argument("--audit-dir", type=Path, help="Audit existing output folder without running solver")
    ap.add_argument("--solver", type=Path, default=ROOT, help="Solver directory (containing solve.py)")
    ap.add_argument("--data", type=Path, default=_find_default_data(), help="Dataset JSON directory")
    ap.add_argument("--cases", default="hard3", help="Comma-separated stems, 'hard3', or 'all10'")
    ap.add_argument("--modes", default="free,fixed,set", help="Comma-separated modes or 'all'")
    ap.add_argument("--mode", choices=MODES, help="Single mode override (handy with --audit-dir)")
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--threads", type=int, default=4, help="BOLT_THREADS per solve.py worker")
    ap.add_argument("--parallel", type=int, default=3, help="Max concurrent solve.py processes")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--layers", type=int, default=None, help="max_layers limit")
    ap.add_argument("--sets", type=int, default=None, help="max_sets limit")
    ap.add_argument("--length", type=float, default=None, help="max_len limit (mm)")
    ap.add_argument("--columns", type=int, default=None)
    ap.add_argument("--out", type=Path, default=None, help="Output folder (or .json path in audit mode)")
    ap.add_argument("--compare", type=Path, default=None, help="Baseline summary.json to diff against")
    args = ap.parse_args(argv)

    baseline = _load_json(args.compare) if args.compare else None
    rows: list[dict] = []

    if args.audit_dir is not None:
        default_mode = args.mode or _resolve_modes(args.modes, None)[0]
        targets = _discover_audit_targets(args.audit_dir, default_mode)
        if not targets:
            print(f"No case directories found in {args.audit_dir}", file=sys.stderr)
            return 2
        for mode, case_name, case_dir in targets:
            rows.append(_audit_case_dir(
                case_name, args.data / f"{case_name}.json", case_dir,
                mode, args.layers, args.sets, args.length,
            ))
        summary = {
            "audit_dir": str(args.audit_dir.resolve()),
            "data": str(args.data.resolve()),
            "limits": {"max_layers": args.layers, "max_sets": args.sets, "max_len": args.length},
            "cases": rows,
            "by_mode": {m: _pool_stats([r for r in rows if r["mode"] == m])
                        for m in dict.fromkeys(r["mode"] for r in rows)},
            "overall": _pool_stats(rows),
        }
        _print_report(summary, baseline)
        if args.out is not None:
            _write_outputs(args.out, summary)
        return 0 if summary["overall"]["valid_cases"] == summary["overall"]["cases"] else 1

    # Runner mode
    solver_script = args.solver if args.solver.is_file() else (args.solver / "solve.py")
    if not solver_script.is_file():
        print(f"Solver script not found: {solver_script}", file=sys.stderr)
        return 2
    modes = _resolve_modes(args.modes, args.mode)
    cases = _resolve_cases(args.cases, args.data)
    out_dir = args.out or (ROOT / "runs" / f"ab_{int(time.time())}")
    out_dir.mkdir(parents=True, exist_ok=True)

    jobs = [
        (mode, name, inp_path, out_dir / mode / name)
        for mode in modes
        for name, inp_path in cases
    ]
    print(
        f"Running {len(jobs)} jobs | solver={solver_script.parent} | modes={','.join(modes)} "
        f"| seconds={args.seconds} | threads={args.threads} | parallel={args.parallel}",
        flush=True,
    )

    results_by_key: dict[tuple[str, str], dict] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.parallel)) as ex:
        fut_map = {
            ex.submit(
                _run_one, solver_script, name, inp_path, case_out,
                mode, args.seconds, args.threads, args.seed,
                args.layers, args.sets, args.length, args.columns,
            ): (mode, name)
            for mode, name, inp_path, case_out in jobs
        }
        for fut in as_completed(fut_map):
            key = fut_map[fut]
            rec = fut.result()
            results_by_key[key] = rec
            tag = "PASS" if rec["valid"] else "FAIL"
            eta_s = f"{rec['eta_pct']:.4f}%" if rec["eta_pct"] is not None else "-"
            fab_s = f"{rec['fabric_m']:.3f}m" if rec["fabric_m"] is not None else "-"
            print(
                f"  done [{rec['mode']:<5}] {rec['case']:<18} {tag} "
                f"plans={rec['plans_valid']}/3 eta={eta_s} fabric={fab_s} ({rec['wall_s']:.1f}s)",
                flush=True,
            )

    # Deterministic display order matching (modes x cases)
    rows = [results_by_key[(m, name)] for m in modes for name, _ in cases]
    summary = {
        "solver": str(solver_script.parent.resolve()),
        "data": str(args.data.resolve()),
        "seconds": args.seconds,
        "threads": args.threads,
        "parallel": args.parallel,
        "seed": args.seed,
        "limits": {"max_layers": args.layers, "max_sets": args.sets, "max_len": args.length},
        "cases": rows,
        "by_mode": {m: _pool_stats([r for r in rows if r["mode"] == m]) for m in modes},
        "overall": _pool_stats(rows),
    }
    _write_outputs(out_dir, summary)
    _print_report(summary, baseline)
    print(f"Saved summary: {(out_dir / 'summary.json').resolve()}")
    return 0 if summary["overall"]["valid_cases"] == summary["overall"]["cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
