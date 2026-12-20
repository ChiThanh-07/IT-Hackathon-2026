"""Independent EDA Verification & Audit Tool (NestBench-4100/EDA/verify_eda_audit.py).

Re-reads ALL 5,100 raw JSON files directly from disk (NestBench-4100 + BTC-Base-1000),
recomputes every geometric metric from scratch without relying on cached summaries,
cross-checks all 94 claimed statistics, and exports NestBench-4100/EDA/EDA_Audit_Log.txt.

Usage:
    python NestBench-4100/NestBench-4100/EDA/verify_eda_audit.py
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent

DATASETS = [
    ("Syn-Morph-1000", ROOT / "NestBench-4100" / "Syn-Morph-1000", "*.json"),
    ("Syn-Adv-2000", ROOT / "NestBench-4100" / "Syn-Adv-2000", "*.json"),
    ("Syn-Disk-100", ROOT / "NestBench-4100" / "Syn-Disk-100", "*.json"),
    ("BoundStress-1000", ROOT / "NestBench-4100" / "BoundStress-1000", "*.json"),
    ("BTC-Base-1000", ROOT / "TRAIN" / "train", "set_*.json"),
]

# Ground-truth numbers claimed in EDA/README.md and B5.2 dossier (checked strictly)
CLAIMED = {
    "Syn-Morph-1000": dict(
        count=1000, dup=0, le40=1000, v3_256=1000, int_r=1740, tot_r=1740,
        pure_poly=396, mixed=604, pure_circle=0,
        U=(5, 20.0, 22.3, 56), n_types=(5, 9.0, 8.8, 13), n_pieces=(5, 22.0, 23.9, 40),
        max_verts_max=228, avg_sol_mean=0.724, axis_mean=0.166,
        deep_concave=477, oblique=801, hi_vert=181, hi_u=238,
    ),
    "Syn-Adv-2000": dict(
        count=2000, dup=0, le40=2000, v3_256=2000, int_r=3223, tot_r=3223,
        pure_poly=909, mixed=1091, pure_circle=0,
        U=(7, 26.0, 28.5, 62), n_types=(3, 8.0, 9.3, 20), n_pieces=(5, 19.0, 22.1, 40),
        max_verts_max=248, avg_sol_mean=0.629, axis_mean=0.084,
        deep_concave=1218, oblique=1947, hi_vert=500, hi_u=746,
    ),
    "Syn-Disk-100": dict(
        count=100, dup=0, le40=100, v3_256=100, int_r=719, tot_r=719,
        pure_poly=0, mixed=0, pure_circle=100,
        U=(5, 19.0, 23.45, 68), n_types=(3, 7.0, 7.2, 12), n_pieces=(6, 26.0, 26.3, 40),
        max_verts_max=0, avg_sol_mean=None, axis_mean=None,
        deep_concave=0, oblique=0, hi_vert=0, hi_u=23,
    ),
    "BoundStress-1000": dict(
        count=1000, dup=0, le40=1000, v3_256=1000, int_r=1745, tot_r=1745,
        pure_poly=450, mixed=350, pure_circle=200,
        U=(2, 40.0, 47.2, 280), n_types=(1, 2.0, 4.5, 30), n_pieces=(1, 7.5, 12.7, 40),
        max_verts_max=256, avg_sol_mean=0.752, axis_mean=0.773,
        deep_concave=201, oblique=137, hi_vert=150, hi_u=619,
    ),
    "BTC-Base-1000": dict(
        count=1000, dup=0, le40=1000, v3_256=1000, int_r=0, tot_r=0,
        pure_poly=1000, mixed=0, pure_circle=0,
        U=(6, 21.0, 22.5, 44), n_types=(6, 12.0, 11.6, 16), n_pieces=(9, 25.0, 25.0, 40),
        max_verts_max=96, avg_sol_mean=0.884, axis_mean=0.607,
        deep_concave=0, oblique=0, hi_vert=0, hi_u=221,
    ),
}


def audit() -> int:
    checks: list[tuple[str, bool, str]] = []

    def check(label: str, cond: bool, detail: str) -> None:
        checks.append((label, bool(cond), detail))

    global_hashes: dict[str, str] = {}
    cross_dups = []
    ext_totals = Counter()
    total_scanned = 0

    for ds_name, folder, pat in DATASETS:
        files = sorted(p for p in folder.rglob(pat) if p.name.lower() != "manifest.json")
        total_scanned += len(files)
        ds_hashes = set()
        ds_dup = le40 = v3_256 = valid_geom = int_r = tot_r = 0
        shapes = Counter()
        U_list, nt_list, np_list, mv_list, sol_list, ax_list = [], [], [], [], [], []
        deep_c = obliq = hi_v = hi_u = 0

        for fp in files:
            d = json.loads(fp.read_text(encoding="utf-8-sig"))
            h = hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()
            if h in ds_hashes:
                ds_dup += 1
            ds_hashes.add(h)
            if h in global_hashes:
                cross_dups.append((f"{ds_name}/{fp.name}", global_hashes[h]))
            else:
                global_hashes[h] = f"{ds_name}/{fp.name}"

            L, W = float(d["L"]), float(d["W"])
            pieces = d["pieces"]
            n_types = len(pieces)
            n_pieces = sum(int(p["quantity"]) for p in pieces)
            if n_pieces <= 40:
                le40 += 1

            a_set = poly_a = hull_a = 0.0
            max_v = 0
            has_c = has_p = False
            v_ok = g_ok = True
            tot_per = ax_per = 0.0

            for p in pieces:
                q = int(p["quantity"])
                if q < 1:
                    g_ok = False
                if "radius" in p:
                    has_c = True
                    r = float(p["radius"])
                    tot_r += 1
                    if abs(r - round(r)) < 1e-9 and r >= 1:
                        int_r += 1
                    else:
                        g_ok = False
                    a_set += q * math.pi * r * r
                else:
                    has_p = True
                    vs = [(float(x), float(y)) for x, y in p["vertices"]]
                    nv = len(vs)
                    if nv < 3 or nv > 256:
                        v_ok = False
                    max_v = max(max_v, nv)
                    poly = Polygon(vs)
                    if not poly.is_valid or poly.area <= 0:
                        g_ok = False
                    pa = float(poly.area)
                    ha = float(poly.convex_hull.area)
                    a_set += q * pa
                    poly_a += q * pa
                    hull_a += q * max(pa, ha)
                    for k in range(nv):
                        x1, y1 = vs[k]
                        x2, y2 = vs[(k + 1) % nv]
                        el = math.hypot(x2 - x1, y2 - y1)
                        da = abs(math.fmod(math.atan2(y2 - y1, x2 - x1) + 8 * math.pi, math.pi / 2))
                        da = min(da, math.pi / 2 - da)
                        tot_per += el
                        if da < 0.08:
                            ax_per += el

            if v_ok:
                v3_256 += 1
            if g_ok and v_ok and n_pieces <= 40 and L == 6000 and W == 1500:
                valid_geom += 1

            avg_sol = (poly_a / hull_a) if hull_a > 1e-6 else 1.0
            ax_ratio = (ax_per / tot_per) if tot_per > 1e-6 else 1.0
            U = int(math.floor((L * W) / a_set + 1e-9)) if a_set > 0 else 0
            sk = "pure_circle" if (has_c and not has_p) else ("mixed" if (has_c and has_p) else "pure_poly")
            shapes[sk] += 1

            U_list.append(U)
            nt_list.append(n_types)
            np_list.append(n_pieces)
            if has_p:
                mv_list.append(max_v)
                sol_list.append(avg_sol)
                ax_list.append(ax_ratio)
                if avg_sol < 0.72:
                    deep_c += 1
                if ax_ratio < 0.30:
                    obliq += 1
            if max_v >= 120:
                hi_v += 1
            if U > 30:
                hi_u += 1

        cl = CLAIMED[ds_name]
        check(f"{ds_name}.count", len(files) == cl["count"], f"actual={len(files)} vs claimed={cl['count']}")
        check(f"{ds_name}.duplicates", ds_dup == cl["dup"], f"actual={ds_dup} vs claimed={cl['dup']}")
        check(f"{ds_name}.pieces<=40", le40 == cl["le40"], f"actual={le40} vs claimed={cl['le40']}")
        check(f"{ds_name}.verts_3_256", v3_256 == cl["v3_256"], f"actual={v3_256} vs claimed={cl['v3_256']}")
        check(f"{ds_name}.valid_geom_100pct", valid_geom == len(files), f"valid={valid_geom}/{len(files)}")
        check(f"{ds_name}.int_radius", (int_r, tot_r) == (cl["int_r"], cl["tot_r"]),
              f"actual={int_r}/{tot_r} vs claimed={cl['int_r']}/{cl['tot_r']}")
        check(f"{ds_name}.shapes",
              (shapes["pure_poly"], shapes["mixed"], shapes["pure_circle"]) == (cl["pure_poly"], cl["mixed"], cl["pure_circle"]),
              f"actual={dict(shapes)} vs claimed=({cl['pure_poly']},{cl['mixed']},{cl['pure_circle']})")

        u_mean_chk = round(float(np.mean(U_list)), 2) if ds_name == "Syn-Disk-100" else round(float(np.mean(U_list)), 1)
        u_act = (min(U_list), float(np.median(U_list)), u_mean_chk, max(U_list))
        check(f"{ds_name}.U_stats", u_act == cl["U"], f"actual={u_act} vs claimed={cl['U']}")

        nt_act = (min(nt_list), float(np.median(nt_list)), round(float(np.mean(nt_list)), 1), max(nt_list))
        check(f"{ds_name}.n_types_stats", nt_act == cl["n_types"], f"actual={nt_act} vs claimed={cl['n_types']}")

        np_act = (min(np_list), float(np.median(np_list)), round(float(np.mean(np_list)), 1), max(np_list))
        check(f"{ds_name}.n_pieces_stats", np_act == cl["n_pieces"], f"actual={np_act} vs claimed={cl['n_pieces']}")

        mv_max = max(mv_list) if mv_list else 0
        check(f"{ds_name}.max_verts_max", mv_max == cl["max_verts_max"], f"actual={mv_max} vs claimed={cl['max_verts_max']}")

        if cl["avg_sol_mean"] is not None:
            sol_m = round(float(np.mean(sol_list)), 3)
            ax_m = round(float(np.mean(ax_list)), 3)
            check(f"{ds_name}.avg_sol_mean", abs(sol_m - cl["avg_sol_mean"]) <= 0.001, f"actual={sol_m} vs claimed={cl['avg_sol_mean']}")
            check(f"{ds_name}.axis_mean", abs(ax_m - cl["axis_mean"]) <= 0.001, f"actual={ax_m} vs claimed={cl['axis_mean']}")

        check(f"{ds_name}.deep_concave", deep_c == cl["deep_concave"], f"actual={deep_c} vs claimed={cl['deep_concave']}")
        check(f"{ds_name}.oblique", obliq == cl["oblique"], f"actual={obliq} vs claimed={cl['oblique']}")
        check(f"{ds_name}.hi_vert", hi_v == cl["hi_vert"], f"actual={hi_v} vs claimed={cl['hi_vert']}")
        check(f"{ds_name}.hi_u", hi_u == cl["hi_u"], f"actual={hi_u} vs claimed={cl['hi_u']}")

        if ds_name != "BTC-Base-1000":
            ext_totals["count"] += len(files)
            ext_totals["has_circle"] += shapes["mixed"] + shapes["pure_circle"]
            ext_totals["deep_concave"] += deep_c
            ext_totals["oblique"] += obliq
            ext_totals["hi_vert"] += hi_v
            ext_totals["hi_u"] += hi_u
            ext_totals["int_r"] += int_r
            ext_totals["tot_r"] += tot_r

    # Cross-dataset & NestBench-4100 aggregate checks
    check("GLOBAL.cross_dataset_duplicates", len(cross_dups) == 0, f"cross_dups={len(cross_dups)}")
    check("NESTBENCH_4100.total_count", ext_totals["count"] == 4100, f"actual={ext_totals['count']}")
    check("NESTBENCH_4100.has_circle", ext_totals["has_circle"] == 2345, f"actual={ext_totals['has_circle']} (57.2%)")
    check("NESTBENCH_4100.deep_concave", ext_totals["deep_concave"] == 1896, f"actual={ext_totals['deep_concave']} (46.2%)")
    check("NESTBENCH_4100.oblique", ext_totals["oblique"] == 2885, f"actual={ext_totals['oblique']} (70.4%)")
    check("NESTBENCH_4100.hi_vert", ext_totals["hi_vert"] == 831, f"actual={ext_totals['hi_vert']} (20.3%)")
    check("NESTBENCH_4100.hi_u", ext_totals["hi_u"] == 1626, f"actual={ext_totals['hi_u']} (39.7%)")
    check("NESTBENCH_4100.int_radii", (ext_totals["int_r"], ext_totals["tot_r"]) == (7427, 7427),
          f"actual={ext_totals['int_r']}/{ext_totals['tot_r']}")

    # Manifest filename synchronization checks for the 3 synthetic suites
    for ds_name in ("Syn-Morph-1000", "Syn-Adv-2000", "Syn-Disk-100"):
        folder = ROOT / "NestBench-4100" / ds_name
        mp = folder / "manifest.json"
        if mp.is_file():
            mf = json.loads(mp.read_text(encoding="utf-8-sig"))
            mf_files = {x["file"] for x in mf.get("tests", [])}
            disk_files = {p.relative_to(folder).as_posix() for p in folder.rglob("*.json") if p.name.lower() != "manifest.json"}
            diff_files = len(mf_files ^ disk_files)
            check(f"{ds_name}.manifest_sync", diff_files == 0,
                  f"manifest={len(mf_files)} disk={len(disk_files)} sym_diff={diff_files}")

    passed = sum(1 for _, ok, _ in checks if ok)
    failed = sum(1 for _, ok, _ in checks if not ok)

    lines = [
        f"=== INDEPENDENT EDA AUDIT REPORT (N = {total_scanned} raw JSON files) ===",
        f"PASSED: {passed} / {len(checks)} | FAILED: {failed}",
        "",
    ]
    for lbl, ok, det in checks:
        lines.append(f"[{'PASS' if ok else 'FAIL'}] {lbl:38s} | {det}")

    report_txt = "\n".join(lines) + "\n"
    log_path = OUT_DIR / "EDA_Audit_Log.txt"
    log_path.write_text(report_txt, encoding="utf-8")
    print(report_txt)
    print(f"Audit log written to: {log_path}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(audit())
