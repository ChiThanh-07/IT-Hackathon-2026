"""Generate 100 pure-circle 2D Irregular Nesting tests in gen_circle_test/ (circle_0000.json .. circle_0099.json).

5 pure-circle challenge classes (20 tests each = 100 tests):
  1. UNIFORM_HEX_PACKING   (20): similar medium/large radii testing dense hexagonal packing
  2. BIMODAL_LARGE_TINY    (20): huge discs (160-320mm) + tiny interstitial micro-circles (8-32mm)
  3. MULTI_SCALE_APOLLONIAN(20): 6-12 distinct radii spanning 10..240mm
  4. NEAR_W_GAP_TRAPS      (20): radii near W/4=374.5mm or W/6=249.5mm forcing staggered hex packing
  5. MICRO_SWARM_HIGH_QTY  (20): 30-60 circles/set (high U -> 500-1500+ circles on sheet)

Every test strictly passes `Gen_test/overfit_validator.validate_test()` AND pure-circle verification.
"""
from __future__ import annotations

import json
from pathlib import Path
import random
import statistics
import sys
import time
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "Gen_test"))

import overfit_validator as ov  # noqa: E402

L = 6000
W = 1500


def _circle(idx: int, qty: int, r: float) -> dict[str, Any]:
    return {"id": f"circle{idx}", "quantity": int(qty), "radius": round(float(r), 3)}


def build_uniform_hex(rng: random.Random) -> dict[str, Any]:
    base_r = rng.uniform(85.0, 200.0)
    n_types = rng.randint(3, 6)
    pieces = [
        _circle(i, rng.randint(1, 3), base_r * rng.uniform(0.82, 1.18))
        for i in range(n_types)
    ]
    return {"L": L, "W": W, "pieces": pieces}


def build_bimodal_large_tiny(rng: random.Random) -> dict[str, Any]:
    pieces = []
    idx = 0
    for _ in range(rng.randint(2, 3)):
        pieces.append(_circle(idx, rng.randint(1, 2), rng.uniform(165.0, 310.0)))
        idx += 1
    for _ in range(rng.randint(3, 6)):
        pieces.append(_circle(idx, rng.randint(3, 10), rng.uniform(8.0, 34.0)))
        idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_multi_scale_apollonian(rng: random.Random) -> dict[str, Any]:
    n_types = rng.randint(6, 12)
    # Geometric progression of radii from small to large
    r_min = rng.uniform(9.0, 18.0)
    r_max = rng.uniform(155.0, 250.0)
    ratio = (r_max / r_min) ** (1.0 / max(1, n_types - 1))
    pieces = []
    for i in range(n_types):
        r = r_min * (ratio ** i) * rng.uniform(0.90, 1.10)
        qty = rng.randint(1, 2) if r > 110 else (rng.randint(2, 4) if r > 45 else rng.randint(3, 7))
        pieces.append(_circle(i, qty, r))
    return {"L": L, "W": W, "pieces": pieces}


def build_near_w_gap_traps(rng: random.Random) -> dict[str, Any]:
    pieces = []
    idx = 0
    # Trap radii: 2*D = 1498..1499.6 mm (r ~ 374.5) or 3*D = 1496..1499 mm (r ~ 249.5) or 4*D ~ 1497 (r ~ 187.1)
    trap_r = rng.choice([
        rng.uniform(373.5, 374.9),
        rng.uniform(248.8, 249.8),
        rng.uniform(186.5, 187.4),
    ])
    pieces.append(_circle(idx, rng.randint(1, 2), trap_r))
    idx += 1
    # Medium complement circles
    for _ in range(rng.randint(2, 3)):
        pieces.append(_circle(idx, rng.randint(1, 3), rng.uniform(65.0, 145.0)))
        idx += 1
    # Tiny void fillers
    for _ in range(rng.randint(2, 4)):
        pieces.append(_circle(idx, rng.randint(3, 8), rng.uniform(10.0, 36.0)))
        idx += 1
    return {"L": L, "W": W, "pieces": pieces}


def build_micro_swarm_high_qty(rng: random.Random) -> dict[str, Any]:
    pieces = []
    idx = 0
    # 1-2 medium anchors
    for _ in range(rng.randint(1, 2)):
        pieces.append(_circle(idx, rng.randint(1, 2), rng.uniform(75.0, 130.0)))
        idx += 1
    # 6-10 high-qty micro/small circle types (32..62 circles/set!)
    for _ in range(rng.randint(6, 10)):
        pieces.append(_circle(idx, rng.randint(3, 9), rng.uniform(7.5, 42.0)))
        idx += 1
    return {"L": L, "W": W, "pieces": pieces}


CLASSES = [
    ("UNIFORM_HEX_PACKING", 20, build_uniform_hex),
    ("BIMODAL_LARGE_TINY", 20, build_bimodal_large_tiny),
    ("MULTI_SCALE_APOLLONIAN", 20, build_multi_scale_apollonian),
    ("NEAR_W_GAP_TRAPS", 20, build_near_w_gap_traps),
    ("MICRO_SWARM_HIGH_QTY", 20, build_micro_swarm_high_qty),
]


def main() -> None:
    t0 = time.monotonic()
    rng = random.Random(2026121499)
    manifest: list[dict[str, Any]] = []
    class_stats: dict[str, dict[str, Any]] = {}
    file_idx = 0
    total_retries = 0

    for cls_name, count, builder in CLASSES:
        u_vals, q_vals, r_min_vals, r_max_vals = [], [], [], []
        cls_retries = 0
        for _ in range(count):
            while True:
                cand = builder(rng)
                is_pure_circle = all("radius" in p and "vertices" not in p for p in cand["pieces"])
                ok, errs, metrics = ov.validate_test(cand)
                if ok and is_pure_circle:
                    fname = f"circle_{file_idx:04d}.json"
                    (HERE / fname).write_text(json.dumps(cand, separators=(",", ":")), encoding="utf-8")
                    radii = [p["radius"] for p in cand["pieces"]]
                    manifest.append({
                        "file": fname,
                        "class": cls_name,
                        "min_r": min(radii),
                        "max_r": max(radii),
                        **metrics,
                    })
                    u_vals.append(metrics["U"])
                    q_vals.append(metrics["total_qty"])
                    r_min_vals.append(min(radii))
                    r_max_vals.append(max(radii))
                    file_idx += 1
                    break
                cls_retries += 1
                total_retries += 1
                if cls_retries > count * 50:
                    raise RuntimeError(f"Too many retries in {cls_name}: last errs={errs}")

        class_stats[cls_name] = {
            "count": count,
            "retries_filtered_by_overfit": cls_retries,
            "avg_U": round(statistics.mean(u_vals), 2),
            "avg_circles_per_set": round(statistics.mean(q_vals), 1),
            "min_radius_mm": round(min(r_min_vals), 2),
            "max_radius_mm": round(max(r_max_vals), 2),
        }
        print(
            f"[CircleGen] {cls_name:24s}: {count:2d} OK (filtered {cls_retries:3d}) | "
            f"avg_U={class_stats[cls_name]['avg_U']:5.2f} | avg_qty={class_stats[cls_name]['avg_circles_per_set']:4.1f} | "
            f"r=[{class_stats[cls_name]['min_radius_mm']}..{class_stats[cls_name]['max_radius_mm']}]mm",
            flush=True,
        )

    summary = {
        "total_tests": file_idx,
        "pure_circle_only": True,
        "total_filtered_by_overfit": total_retries,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "classes": class_stats,
    }
    (HERE / "manifest.json").write_text(
        json.dumps({"summary": summary, "tests": manifest}, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n[DONE] Generated & overfit-verified {file_idx} pure-circle tests in {summary['elapsed_s']}s (rejected {total_retries} drafts).", flush=True)


if __name__ == "__main__":
    main()
