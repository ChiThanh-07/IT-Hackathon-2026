"""Strict Contest Input Validator ('overfit' gate) for Gen_test/.

Every generated test MUST pass `validate_test(data)` before being written to Gen_test/.
Enforces 100% of the IT Hackathon 2026 contest input rules:
  1. Sheet: L = 6000, W = 1500.
  2. Pieces: non-empty list, unique string `id`, positive int `quantity`, strictly XOR (`vertices` vs `radius`).
  3. Polygons: 3..256 vertices, finite floats, no duplicate consecutive points, min edge >= 0.5 mm,
     simple & valid Shapely polygon, CCW positive area >= 25 mm^2, fits inside [0, L] x [0, W].
  4. Circles: STRICT positive integer `radius` (int, not bool/float) in [1, 750] mm (2*r <= min(L, W)).
  5. Set bounds: U >= 1, 1 <= total pieces/set <= 40 (official contest limit).
  6. Constructive feasibility proof: verifies at least 1 complete set packs inside 6000 x 1500
     with >= 1.05 mm gap using shelf-packing of rotated bounding boxes.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Any

import numpy as np
from shapely.geometry import Polygon

CONTEST_L = 6000.0
CONTEST_W = 1500.0
MIN_VERTS = 3
MAX_VERTS = 256
MIN_EDGE_LEN = 0.5
MIN_POLY_AREA = 25.0
MIN_RADIUS = 1
MAX_RADIUS = 750


def _signed_area(verts: list[list[float]]) -> float:
    n = len(verts)
    s = 0.0
    for i in range(n):
        x0, y0 = verts[i]
        x1, y1 = verts[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return 0.5 * s


def _bbox_of_piece(p: dict[str, Any]) -> tuple[float, float]:
    if "radius" in p:
        d = 2.0 * float(p["radius"])
        return d, d
    arr = np.asarray(p["vertices"], dtype=float)
    w = float(arr[:, 0].max() - arr[:, 0].min())
    h = float(arr[:, 1].max() - arr[:, 1].min())
    return w, h


def _can_pack_one_set_shelf(pieces: list[dict[str, Any]], L: float, W: float, gap: float = 1.05) -> bool:
    """Fast deterministic constructive proof that >= 1 complete set fits in [0, L] x [0, W]."""
    boxes: list[tuple[float, float]] = []
    for p in pieces:
        w, h = _bbox_of_piece(p)
        # Try oriented so shorter side is along W (if both fit, prefer smaller height)
        dims = []
        if w <= L and h <= W:
            dims.append((w, h))
        if h <= L and w <= W:
            dims.append((h, w))
        if not dims:
            return False
        bw, bh = min(dims, key=lambda d: d[1])
        for _ in range(int(p["quantity"])):
            boxes.append((bw, bh))

    # Sort descending by height (standard shelf FFDH)
    boxes.sort(key=lambda b: (-b[1], -b[0]))
    shelves: list[list[float]] = []  # [y_start, shelf_h, x_used]
    y_cursor = 0.0
    for bw, bh in boxes:
        placed = False
        for sh in shelves:
            if bh <= sh[1] and sh[2] + (gap if sh[2] > 0 else 0.0) + bw <= L:
                sh[2] += (gap if sh[2] > 0 else 0.0) + bw
                placed = True
                break
        if not placed:
            y_next = y_cursor + (gap if shelves else 0.0)
            if y_next + bh > W:
                return False
            shelves.append([y_next, bh, bw])
            y_cursor = y_next + bh
    return True


def validate_test(data: dict[str, Any]) -> tuple[bool, list[str], dict[str, Any]]:
    """Validate a single generated test dict. Returns (ok, errors, metrics)."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return False, ["Root must be a JSON object"], {}

    if set(data.keys()) != {"L", "W", "pieces"}:
        errors.append(f"Unexpected root keys: {sorted(data.keys())}")
    L = data.get("L")
    W = data.get("W")
    if L != CONTEST_L or W != CONTEST_W:
        errors.append(f"Sheet must be {CONTEST_L}x{CONTEST_W}, got {L}x{W}")

    pieces = data.get("pieces")
    if not isinstance(pieces, list) or not (1 <= len(pieces) <= 30):
        return False, errors + [f"pieces must be list of 1..30 types, got {len(pieces) if isinstance(pieces, list) else type(pieces).__name__}"], {}

    seen_ids: set[str] = set()
    total_qty = 0
    a_set = 0.0
    max_verts = 0
    num_circles = 0
    num_concave = 0

    for idx, p in enumerate(pieces):
        if not isinstance(p, dict):
            errors.append(f"piece[{idx}] is not dict")
            continue
        pid = p.get("id")
        if not isinstance(pid, str) or not pid or pid in seen_ids:
            errors.append(f"piece[{idx}] invalid or duplicate id={pid!r}")
        else:
            seen_ids.add(pid)

        qty = p.get("quantity")
        if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1 or qty > 30:
            errors.append(f"piece[{idx}] invalid quantity={qty!r}")
            continue
        total_qty += qty

        has_v = "vertices" in p
        has_r = "radius" in p
        if has_v == has_r:
            errors.append(f"piece[{idx}] must have exactly one of 'vertices' or 'radius'")
            continue
        allowed_keys = {"id", "quantity", "radius"} if has_r else {"id", "quantity", "vertices"}
        extra_keys = set(p.keys()) - allowed_keys
        if extra_keys:
            errors.append(f"piece[{idx}] unexpected keys: {sorted(extra_keys)}")
            continue

        if has_r:
            r = p["radius"]
            if not isinstance(r, int) or isinstance(r, bool):
                errors.append(f"piece[{idx}] radius={r!r} must be a positive integer (int)")
                continue
            if not (MIN_RADIUS <= r <= MAX_RADIUS) or (2 * r > min(CONTEST_L, CONTEST_W)):
                errors.append(f"piece[{idx}] integer radius={r} out of [{MIN_RADIUS}, {min(MAX_RADIUS, int(min(CONTEST_L, CONTEST_W)//2))}]")
                continue
            num_circles += 1
            a_set += qty * (math.pi * float(r) * float(r))
        else:
            verts = p["vertices"]
            if not isinstance(verts, list) or not (MIN_VERTS <= len(verts) <= MAX_VERTS):
                errors.append(f"piece[{idx}] vertex count {len(verts) if isinstance(verts, list) else -1} out of 3..256")
                continue
            max_verts = max(max_verts, len(verts))
            bad_pt = False
            for vi, pt in enumerate(verts):
                if (
                    not isinstance(pt, list)
                    or len(pt) != 2
                    or not all(isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) for c in pt)
                ):
                    errors.append(f"piece[{idx}] bad vertex[{vi}]")
                    bad_pt = True
                    break
            if bad_pt:
                continue

            # Check consecutive edges & signed area
            min_edge = math.inf
            n = len(verts)
            for i in range(n):
                x0, y0 = verts[i]
                x1, y1 = verts[(i + 1) % n]
                d = math.hypot(x1 - x0, y1 - y0)
                if d < min_edge:
                    min_edge = d
            if min_edge < MIN_EDGE_LEN:
                errors.append(f"piece[{idx}] min edge {min_edge:.4f} < {MIN_EDGE_LEN}")
                continue

            sa = _signed_area(verts)
            if sa <= MIN_POLY_AREA:
                errors.append(f"piece[{idx}] signed_area={sa:.2f} <= {MIN_POLY_AREA} (must be CCW & non-degenerate)")
                continue

            poly = Polygon(verts)
            if not poly.is_valid or not poly.is_simple or poly.area < MIN_POLY_AREA:
                errors.append(f"piece[{idx}] invalid/self-intersecting polygon")
                continue

            bw, bh = _bbox_of_piece(p)
            if not ((bw <= CONTEST_L - 2.0 and bh <= CONTEST_W - 2.0) or (bh <= CONTEST_L - 2.0 and bw <= CONTEST_W - 2.0)):
                errors.append(f"piece[{idx}] bbox {bw:.1f}x{bh:.1f} does not fit sheet")
                continue

            hull_area = poly.convex_hull.area
            if hull_area > 0 and (poly.area / hull_area) < 0.92:
                num_concave += 1
            a_set += qty * poly.area

    if total_qty < 1 or total_qty > 40:
        errors.append(f"total pieces/set={total_qty} out of [1, 40]")

    u_bound = int((CONTEST_L * CONTEST_W) // a_set) if a_set > 0 else 0
    if u_bound < 1:
        errors.append(f"U={u_bound} < 1 (kit_area > sheet)")

    if not errors and not _can_pack_one_set_shelf(pieces, CONTEST_L, CONTEST_W):
        errors.append("Failed constructive 1-set feasibility shelf-pack check")

    metrics = {
        "types": len(pieces),
        "total_qty": total_qty,
        "U": u_bound,
        "A_set": round(a_set, 2),
        "max_verts": max_verts,
        "num_circles": num_circles,
        "num_concave": num_concave,
    }
    return len(errors) == 0, errors, metrics


def validate_folder(folder: Path) -> dict[str, Any]:
    files = sorted(p for p in folder.glob("*.json") if p.name != "manifest.json")
    passed = 0
    failed: list[tuple[str, list[str]]] = []
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        ok, errs, _ = validate_test(data)
        if ok:
            passed += 1
        else:
            failed.append((f.name, errs[:3]))
    return {"total": len(files), "passed": passed, "failed": failed}


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
    res = validate_folder(target)
    print(f"[Overfit Validator] total={res['total']} | passed={res['passed']} | failed={len(res['failed'])}")
    for name, errs in res["failed"][:10]:
        print(f"  FAIL {name}: {errs}")
    sys.exit(0 if res["passed"] == res["total"] and res["total"] > 0 else 1)
