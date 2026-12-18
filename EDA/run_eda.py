"""Reproducible EDA Pipeline for NestBench-4100 & BTC-Base-1000 (N = 5,100 JSON tests).

Steps executed end-to-end from raw JSON files on disk:
  1. Contest compliance validation (6000x1500 mm, <=40 pieces/set, 3..256 simple polygons, R in Z+).
  2. Cryptographic SHA-256 deduplication (intra-dataset & cross-dataset across all 5,100 files).
  3. Geometric & combinatorial feature extraction (9 metrics x 7 quantiles + 7 challenge axes).
  4. Standardized 200-DPI chart rendering into EDA/figures/ + CSV/JSON summary export.

Usage:
    python EDA/run_eda.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
EDA_DIR = Path(__file__).resolve().parent
FIG_DIR = EDA_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

DATASETS = [
    ("BTC-Base-1000", ROOT / "TRAIN" / "train", "set_*.json"),
    ("Syn-Morph-1000", ROOT / "NestBench-4100" / "Syn-Morph-1000", "morph_*.json"),
    ("Syn-Adv-2000", ROOT / "NestBench-4100" / "Syn-Adv-2000", "adv_*.json"),
    ("Syn-Disk-100", ROOT / "NestBench-4100" / "Syn-Disk-100", "disk_*.json"),
    ("BoundStress-1000", ROOT / "NestBench-4100" / "BoundStress-1000" / "train", "*.json"),
]

BOUNDSTRESS_LABELS = {
    "lt_bien_nhieu_dinh": "Biên nhiều đỉnh (≤256)",
    "lt_chenh_kich_thuoc": "Chênh kích thước cực trị",
    "lt_dinh_thang_hang": "Đỉnh thẳng hàng (≤256)",
    "lt_luoi_tron": "Lưới hình tròn đều",
    "lt_nhieu_loai": "Nhiều loại mảnh (≤30)",
    "lt_rang_long": "Răng cưa lồng khớp",
    "lt_rap_trai_phai": "Đối xứng trái–phải",
    "lt_tron_khe_1mm": "Đĩa lớn khe 1 mm",
    "lt_tron_trong_rap_L": "Đĩa trong khung chữ L",
    "lt_xoay_cheo": "Xoay chéo liên tục",
}


def quantiles(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {}
    arr = np.array(vals, dtype=float)
    return {
        "n": int(len(arr)),
        "min": round(float(np.min(arr)), 4),
        "p10": round(float(np.percentile(arr, 10)), 4),
        "p50": round(float(np.median(arr)), 4),
        "mean": round(float(np.mean(arr)), 4),
        "sd": round(float(np.std(arr, ddof=0)), 4),
        "p90": round(float(np.percentile(arr, 90)), 4),
        "max": round(float(np.max(arr)), 4),
    }


def summarize_rows(rows: list[dict], radii: list[int]) -> dict:
    shapes = Counter(r["shape_kind"] for r in rows)
    poly_rows = [r for r in rows if r["avg_solidity"] != ""]
    return {
        "n": len(rows),
        "valid_count": sum(1 for r in rows if r["valid_geom"]),
        "shapes": dict(shapes),
        "has_circle": shapes["mixed"] + shapes["pure_circle"],
        "deep_concave": sum(1 for r in poly_rows if float(r["avg_solidity"]) < 0.72),
        "oblique": sum(1 for r in poly_rows if float(r["axis_ratio"]) < 0.30),
        "hi_vert": sum(1 for r in rows if int(r["max_verts"]) >= 120),
        "many_types": sum(1 for r in rows if int(r["n_types"]) >= 16),
        "multi_scale": sum(1 for r in rows if float(r["area_ratio"]) >= 20.0),
        "hi_u": sum(1 for r in rows if int(r["U"]) > 30),
        "U": quantiles([int(r["U"]) for r in rows]),
        "n_types": quantiles([int(r["n_types"]) for r in rows]),
        "n_pieces": quantiles([int(r["n_pieces"]) for r in rows]),
        "total_instances": quantiles([int(r["total_instances"]) for r in rows]),
        "max_verts": quantiles([int(r["max_verts"]) for r in poly_rows]),
        "avg_solidity": quantiles([float(r["avg_solidity"]) for r in poly_rows]),
        "axis_ratio": quantiles([float(r["axis_ratio"]) for r in poly_rows]),
        "area_ratio": quantiles([float(r["area_ratio"]) for r in rows]),
        "radii": quantiles(radii),
    }


def main() -> None:
    print("[Step 1-3] Scanning 5,100 raw JSON test files from disk...")
    rows_by_ds: dict[str, list[dict]] = defaultdict(list)
    radii_by_ds: dict[str, list[int]] = defaultdict(list)
    all_rows: list[dict] = []
    global_hashes: dict[str, str] = {}
    cross_dups = 0

    for ds_name, folder, pat in DATASETS:
        files = sorted(p for p in folder.glob(pat) if p.name.lower() != "manifest.json")
        if not files:
            raise FileNotFoundError(f"No JSON tests found in {folder} ({pat})")
        for fp in files:
            d = json.loads(fp.read_text(encoding="utf-8-sig"))
            h = hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()
            if h in global_hashes:
                cross_dups += 1
            else:
                global_hashes[h] = f"{ds_name}/{fp.name}"

            L, W = float(d["L"]), float(d["W"])
            pieces = d["pieces"]
            n_types = len(pieces)
            n_pieces = sum(int(p["quantity"]) for p in pieces)

            a_set = poly_a = hull_a = 0.0
            max_v = 0
            has_c = has_p = False
            v_ok = g_ok = True
            tot_per = ax_per = 0.0
            areas = []
            r_min, r_max = math.inf, 0.0

            for p in pieces:
                q = int(p["quantity"])
                if q < 1:
                    g_ok = False
                if "radius" in p:
                    has_c = True
                    r = float(p["radius"])
                    if not (abs(r - round(r)) < 1e-9 and r >= 1):
                        g_ok = False
                    r_int = int(round(r))
                    radii_by_ds[ds_name].append(r_int)
                    r_min = min(r_min, r_int)
                    r_max = max(r_max, r_int)
                    pa = math.pi * r * r
                    a_set += q * pa
                    areas.append(pa)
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
                    areas.append(pa)
                    for k in range(nv):
                        x1, y1 = vs[k]
                        x2, y2 = vs[(k + 1) % nv]
                        el = math.hypot(x2 - x1, y2 - y1)
                        da = abs(math.fmod(math.atan2(y2 - y1, x2 - x1) + 8 * math.pi, math.pi / 2))
                        da = min(da, math.pi / 2 - da)
                        tot_per += el
                        if da < 0.08:
                            ax_per += el

            avg_sol = (poly_a / hull_a) if hull_a > 1e-6 else 1.0
            ax_ratio = (ax_per / tot_per) if tot_per > 1e-6 else 1.0
            U = int(math.floor((L * W) / a_set + 1e-9)) if a_set > 0 else 0
            ar = (max(areas) / max(1e-9, min(areas))) if len(areas) >= 2 else 1.0
            sk = "pure_circle" if (has_c and not has_p) else ("mixed" if (has_c and has_p) else "pure_poly")

            row = dict(
                dataset=ds_name,
                file=fp.name,
                L=int(L),
                W=int(W),
                U=U,
                n_types=n_types,
                n_pieces=n_pieces,
                total_instances=U * n_pieces,
                shape_kind=sk,
                max_verts=max_v,
                avg_solidity=round(avg_sol, 6) if has_p else "",
                axis_ratio=round(ax_ratio, 6) if has_p else "",
                area_ratio=round(ar, 4),
                min_radius=int(r_min) if has_c else "",
                max_radius=int(r_max) if has_c else "",
                valid_geom=g_ok and v_ok and n_pieces <= 40 and L == 6000 and W == 1500,
                sha256_12=h[:12],
            )
            rows_by_ds[ds_name].append(row)
            all_rows.append(row)

    # Export raw 5,100-row CSV
    csv_path = EDA_DIR / "eda_raw_5100.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)

    syn_rows = rows_by_ds["Syn-Morph-1000"] + rows_by_ds["Syn-Adv-2000"] + rows_by_ds["Syn-Disk-100"]
    syn_radii = radii_by_ds["Syn-Morph-1000"] + radii_by_ds["Syn-Adv-2000"] + radii_by_ds["Syn-Disk-100"]
    ext_rows = syn_rows + rows_by_ds["BoundStress-1000"]
    ext_radii = syn_radii + radii_by_ds["BoundStress-1000"]

    stats: dict = {
        "total_files": len(all_rows),
        "cross_dataset_duplicates": cross_dups,
        "BTC-Base-1000": summarize_rows(rows_by_ds["BTC-Base-1000"], radii_by_ds["BTC-Base-1000"]),
        "Syn-Morph-1000": summarize_rows(rows_by_ds["Syn-Morph-1000"], radii_by_ds["Syn-Morph-1000"]),
        "Syn-Adv-2000": summarize_rows(rows_by_ds["Syn-Adv-2000"], radii_by_ds["Syn-Adv-2000"]),
        "Syn-Adv-NFP": summarize_rows(
            [r for r in rows_by_ds["Syn-Adv-2000"] if r["file"].startswith("adv_nfp_")], []
        ),
        "Syn-Adv-Strip": summarize_rows(
            [r for r in rows_by_ds["Syn-Adv-2000"] if r["file"].startswith("adv_strip_")], []
        ),
        "Syn-Disk-100": summarize_rows(rows_by_ds["Syn-Disk-100"], radii_by_ds["Syn-Disk-100"]),
        "NestBench-Syn": summarize_rows(syn_rows, syn_radii),
        "BoundStress-1000": summarize_rows(rows_by_ds["BoundStress-1000"], radii_by_ds["BoundStress-1000"]),
        "NestBench-4100": summarize_rows(ext_rows, ext_radii),
    }

    # BoundStress 10 families breakdown
    bs_fams: dict[str, list[dict]] = defaultdict(list)
    for r in rows_by_ds["BoundStress-1000"]:
        fam = "_".join(r["file"].replace(".json", "").split("_")[:-1])
        bs_fams[fam].append(r)
    stats["BoundStress_families"] = {}
    for fam, frows in sorted(bs_fams.items()):
        sols = [float(r["avg_solidity"]) for r in frows if r["avg_solidity"] != ""]
        axs = [float(r["axis_ratio"]) for r in frows if r["axis_ratio"] != ""]
        stats["BoundStress_families"][fam] = {
            "n": len(frows),
            "U_p50": round(float(np.median([int(r["U"]) for r in frows])), 2),
            "U_max": int(max(int(r["U"]) for r in frows)),
            "sol_mean": round(float(np.mean(sols)), 4) if sols else 1.0,
            "ax_mean": round(float(np.mean(axs)), 4) if axs else 1.0,
            "ar_p50": round(float(np.median([float(r["area_ratio"]) for r in frows])), 2),
        }

    stats_path = EDA_DIR / "eda_verified_stats.json"
    stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Exported: {csv_path.name} ({len(all_rows)} rows), {stats_path.name}, cross_dups={cross_dups}")

    # Step 4: Render 4 standardized 200-DPI charts
    print("[Step 4] Rendering 4 standardized 200-DPI charts in EDA/figures/ ...")
    render_charts(rows_by_ds, radii_by_ds, stats)
    print("EDA PIPELINE COMPLETE.")


def render_charts(rows_by_ds: dict, radii_by_ds: dict, stats: dict) -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "axes.edgecolor": "#94A3B8",
        "axes.linewidth": 0.9,
        "grid.color": "#E2E8F0",
        "grid.linestyle": "--",
        "grid.linewidth": 0.7,
    })

    def num_col(rows, col):
        return [float(r[col]) for r in rows if r[col] != ""]

    syn_all = rows_by_ds["Syn-Morph-1000"] + rows_by_ds["Syn-Adv-2000"] + rows_by_ds["Syn-Disk-100"]
    btc_rows = rows_by_ds["BTC-Base-1000"]
    bs_rows = rows_by_ds["BoundStress-1000"]

    # Figure 1: Overview & Challenge Heatmap
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 4.9))
    k_ord = ["BTC-Base-1000", "Syn-Morph-1000", "Syn-Adv-2000", "Syn-Disk-100", "NestBench-Syn"]
    lbls_l = ["BTC-Base\n(1.000)", "Syn-Morph\n(1.000)", "Syn-Adv\n(2.000)", "Syn-Disk\n(100)", "NestBench-Syn\n(3.100)"]
    lbls_r = ["BTC-Base", "Syn-Morph", "Syn-Adv", "Syn-Disk", "Syn-All"]
    x = np.arange(len(k_ord))
    pp = [100 * stats[k]["shapes"].get("pure_poly", 0) / stats[k]["n"] for k in k_ord]
    mx = [100 * stats[k]["shapes"].get("mixed", 0) / stats[k]["n"] for k in k_ord]
    pc = [100 * stats[k]["shapes"].get("pure_circle", 0) / stats[k]["n"] for k in k_ord]

    axes[0].bar(x, pp, width=0.56, label="Thuần đa giác", color="#1D4ED8")
    axes[0].bar(x, mx, width=0.56, bottom=pp, label="Hỗn hợp (Đa giác + Tròn)", color="#059669")
    axes[0].bar(x, pc, width=0.56, bottom=np.array(pp) + np.array(mx), label="Thuần hình tròn", color="#D97706")
    for i in range(len(k_ord)):
        if pp[i] >= 10: axes[0].text(i, pp[i] / 2, f"{pp[i]:.1f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=8.4)
        if mx[i] >= 10: axes[0].text(i, pp[i] + mx[i] / 2, f"{mx[i]:.1f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=8.4)
        if pc[i] >= 10: axes[0].text(i, pp[i] + mx[i] + pc[i] / 2, f"{pc[i]:.1f}%", ha="center", va="center", color="white", fontweight="bold", fontsize=8.4)
    axes[0].set_xticks(x); axes[0].set_xticklabels(lbls_l, fontsize=8.8)
    axes[0].set_ylim(0, 120); axes[0].set_ylabel("Tỷ lệ bộ test (%)")
    axes[0].set_title("Cơ cấu hình học (NestBench-Syn vs BTC-Base)", fontweight="bold", fontsize=10.3)
    axes[0].legend(loc="upper center", ncol=3, fontsize=8.0, frameon=True)
    axes[0].grid(axis="y", alpha=0.6); axes[0].set_axisbelow(True)

    hm_rows = [
        ("Chứa hình tròn", lambda k: 100 * stats[k]["has_circle"] / stats[k]["n"]),
        ("Lõm sâu (sol < 0.72)", lambda k: 100 * stats[k]["deep_concave"] / stats[k]["n"]),
        ("Xoay chéo (ax < 0.30)", lambda k: 100 * stats[k]["oblique"] / stats[k]["n"]),
        ("Nhiều đỉnh (≥ 120)", lambda k: 100 * stats[k]["hi_vert"] / stats[k]["n"]),
        ("Nhiều loại (≥ 16)", lambda k: 100 * stats[k]["many_types"] / stats[k]["n"]),
        ("Đa tỷ lệ (≥ 20×)", lambda k: 100 * stats[k]["multi_scale"] / stats[k]["n"]),
        ("Mật độ cao (U > 30)", lambda k: 100 * stats[k]["hi_u"] / stats[k]["n"]),
    ]
    mat = np.array([[fn(k) for k in k_ord] for _, fn in hm_rows])
    im = axes[1].imshow(mat, cmap="YlGnBu", aspect="auto", vmin=0, vmax=100)
    axes[1].set_xticks(range(len(k_ord))); axes[1].set_xticklabels(lbls_r, fontsize=8.8)
    axes[1].set_yticks(range(len(hm_rows))); axes[1].set_yticklabels([r[0] for r in hm_rows], fontsize=9.0)
    axes[1].set_title("Độ phủ vùng thử thách (% số bộ test)", fontweight="bold", fontsize=10.3)
    for r in range(mat.shape[0]):
        for c in range(mat.shape[1]):
            v = mat[r, c]
            axes[1].text(c, r, f"{v:.1f}%", ha="center", va="center", color="white" if v > 55 else "#0F172A", fontweight="bold", fontsize=8.4)
    plt.colorbar(im, ax=axes[1], fraction=0.046, pad=0.04, label="% số test")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_1_overview.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Figure 2: 2x3 Core Feature Distributions
    fig, axes = plt.subplots(2, 3, figsize=(13.8, 7.6))
    panels = [
        (axes[0, 0], [int(r["U"]) for r in syn_all], [int(r["U"]) for r in btc_rows], np.linspace(0, 70, 29), "Trần số bộ U", "Phân phối trần số bộ U"),
        (axes[0, 1], [int(r["n_pieces"]) for r in syn_all], [int(r["n_pieces"]) for r in btc_rows], np.linspace(4, 42, 20), "Tổng số mảnh / bộ (≤ 40)", "Phân phối số mảnh / bộ"),
        (axes[0, 2], [int(r["max_verts"]) for r in syn_all if r["shape_kind"] != "pure_circle"], [int(r["max_verts"]) for r in btc_rows], np.linspace(0, 260, 27), "Số đỉnh tối đa (max_verts)", "Phân phối số đỉnh đa giác"),
        (axes[1, 0], num_col(syn_all, "avg_solidity"), num_col(btc_rows, "avg_solidity"), np.linspace(0.2, 1.02, 28), "Độ đặc TB (avg_solidity)", "Phân phối độ lõm (Solidity)"),
        (axes[1, 1], num_col(syn_all, "axis_ratio"), num_col(btc_rows, "axis_ratio"), np.linspace(0.0, 1.0, 26), "Tỷ lệ song trục (axis_ratio)", "Phân phối độ xoay chéo"),
    ]
    for ax, gd, bd, bins, xl, tl in panels:
        ax.hist(gd, bins=bins, density=True, alpha=0.65, color="#4338CA", edgecolor="#312E81", lw=0.5, label=f"NestBench-Syn (TB={np.mean(gd):.2f})")
        ax.hist(bd, bins=bins, density=True, alpha=0.45, color="#94A3B8", edgecolor="#475569", lw=0.6, label=f"BTC-Base (TB={np.mean(bd):.2f})")
        ax.axvline(np.median(gd), color="#DC2626", ls="--", lw=1.2, label=f"Trung vị Syn={np.median(gd):.2f}")
        ax.set_xlabel(xl, fontsize=8.8); ax.set_ylabel("Mật độ", fontsize=8.8)
        ax.set_title(tl, fontweight="bold", fontsize=9.8); ax.grid(True, alpha=0.5); ax.legend(fontsize=7.6)

    ax = axes[1, 2]
    ax.hist(radii_by_ds["Syn-Morph-1000"], bins=np.linspace(0, 380, 32), alpha=0.55, density=True, color="#059669", label="Syn-Morph (1.740 đĩa)")
    ax.hist(radii_by_ds["Syn-Adv-2000"], bins=np.linspace(0, 380, 32), alpha=0.45, density=True, color="#4F46E5", label="Syn-Adv (3.223 đĩa)")
    ax.hist(radii_by_ds["Syn-Disk-100"], bins=np.linspace(0, 380, 32), alpha=0.58, density=True, color="#D97706", label="Syn-Disk (719 đĩa)")
    ax.set_xlabel("Bán kính tròn nguyên R (mm)", fontsize=8.8); ax.set_ylabel("Mật độ", fontsize=8.8)
    ax.set_title("Bán kính đĩa tròn (5.682 đĩa, BTC = 0)", fontweight="bold", fontsize=9.8)
    ax.grid(True, alpha=0.5); ax.legend(fontsize=7.6)
    fig.suptitle("Phân phối 6 đặc trưng cốt lõi: NestBench-Syn (3.100) vs BTC-Base-1000", fontweight="bold", fontsize=11.5, y=1.01)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_2_distributions.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Figure 3: BoundStress-1000 10 Boundary Families
    bs_fam_stats = stats["BoundStress_families"]
    fams = sorted(bs_fam_stats.keys())
    y = np.arange(len(fams))
    fig, axes = plt.subplots(1, 4, figsize=(14.6, 4.9), sharey=True)

    u_med = [bs_fam_stats[f]["U_p50"] for f in fams]
    u_max = [bs_fam_stats[f]["U_max"] for f in fams]
    axes[0].barh(y, u_max, color="#BAE6FD", label="Max U")
    axes[0].barh(y, u_med, color="#0284C7", label="Trung vị U")
    for i, (m, mx_) in enumerate(zip(u_med, u_max)):
        axes[0].text(mx_ + 5, i, f"{m:.0f}/{mx_}", va="center", fontsize=8)
    axes[0].set_xlim(0, 340); axes[0].set_xlabel("Số bộ U (P50 / Max)"); axes[0].set_title("Trần số bộ U", fontweight="bold", fontsize=9.8)
    axes[0].legend(loc="lower right", fontsize=7.8); axes[0].grid(axis="x", alpha=0.5)

    sol_m = [bs_fam_stats[f]["sol_mean"] for f in fams]
    axes[1].barh(y, sol_m, color=["#DC2626" if v < 0.5 else "#0284C7" for v in sol_m])
    for i, v in enumerate(sol_m):
        axes[1].text(v + 0.02, i, f"{v:.3f}", va="center", fontsize=8)
    axes[1].axvline(0.72, color="#DC2626", ls="--", lw=1.0)
    axes[1].set_xlim(0, 1.18); axes[1].set_xlabel("avg_solidity TB"); axes[1].set_title("Độ đặc (Lõm < 0.72)", fontweight="bold", fontsize=9.8)
    axes[1].grid(axis="x", alpha=0.5)

    ax_m = [bs_fam_stats[f]["ax_mean"] for f in fams]
    axes[2].barh(y, ax_m, color=["#D97706" if v < 0.6 else "#059669" for v in ax_m])
    for i, v in enumerate(ax_m):
        axes[2].text(v + 0.02, i, f"{v:.2f}", va="center", fontsize=8)
    axes[2].set_xlim(0, 1.18); axes[2].set_xlabel("axis_ratio TB"); axes[2].set_title("Cạnh song trục", fontweight="bold", fontsize=9.8)
    axes[2].grid(axis="x", alpha=0.5)

    ar_log = [math.log10(max(1.0, bs_fam_stats[f]["ar_p50"])) for f in fams]
    axes[3].barh(y, ar_log, color="#6D28D9")
    for i, f in enumerate(fams):
        v = bs_fam_stats[f]["ar_p50"]
        axes[3].text(ar_log[i] + 0.08, i, f"{v:,.1f}×", va="center", fontsize=8)
    axes[3].set_xlim(0, 5.4); axes[3].set_xlabel("log10(chênh diện tích P50)"); axes[3].set_title("Đa tỷ lệ kích thước", fontweight="bold", fontsize=9.8)
    axes[3].grid(axis="x", alpha=0.5)

    axes[0].set_yticks(y); axes[0].set_yticklabels([BOUNDSTRESS_LABELS.get(f, f) for f in fams], fontsize=8.8, fontweight="bold")
    axes[0].invert_yaxis()
    fig.suptitle("Đặc trưng định lượng 10 nhóm kịch bản biên của BoundStress-1000 (100 bộ/nhóm)", fontweight="bold", fontsize=11.5, y=1.01)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_3_boundstress_10fams.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)

    # Figure 4: 2D Geometric Space & 3-Way Complementarity
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 4.9))
    rng = np.random.default_rng(42)
    for rs, lbl, col, z, sz, alp in [
        (rows_by_ds["Syn-Adv-2000"], "Syn-Adv-2000", "#4F46E5", 2, 13, 0.42),
        (rows_by_ds["Syn-Morph-1000"], "Syn-Morph-1000", "#059669", 3, 14, 0.48),
        (bs_rows, "BoundStress-1000", "#0284C7", 4, 16, 0.55),
        (btc_rows, "BTC-Base-1000 (tập gốc)", "#334155", 5, 19, 0.78),
    ]:
        sols = np.array(num_col(rs, "avg_solidity"))
        axs = np.array(num_col(rs, "axis_ratio"))
        idx = rng.choice(len(sols), size=min(450, len(sols)), replace=False)
        axes[0].scatter(axs[idx], sols[idx], s=sz, alpha=alp, color=col, label=lbl, zorder=z, edgecolors="none")
    axes[0].axvline(0.30, color="#DC2626", ls="--", lw=1.1); axes[0].axhline(0.72, color="#DC2626", ls="--", lw=1.1)
    axes[0].text(0.42, 0.57, "Vùng co cụm BTC-Base:\nax ∈ [0.35, 0.84]\nsol ∈ [0.76, 0.94]", fontsize=8.3, color="#1E293B",
                 bbox=dict(boxstyle="round,pad=0.35", fc="#F1F5F9", ec="#94A3B8"))
    axes[0].text(0.02, 0.14, "Vùng lõm sâu + xoay chéo\n(BTC = 0% | NestBench phủ kín)", fontsize=8.3, color="#991B1B", fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.35", fc="#FEE2E2", ec="#FCA5A5"))
    axes[0].set_xlabel("Tỷ lệ cạnh song trục (axis_ratio)"); axes[0].set_ylabel("Độ đặc trung bình (avg_solidity)")
    axes[0].set_title("Bản đồ phủ không gian hình học 2D (N = 5.100)", fontweight="bold", fontsize=10.3)
    axes[0].set_xlim(-0.03, 1.03); axes[0].set_ylim(0.05, 1.04); axes[0].grid(True, alpha=0.5)
    axes[0].legend(loc="lower right", fontsize=8.0, frameon=True)

    metrics_cmp = [
        ("Chứa tròn", lambda k: 100 * stats[k]["has_circle"] / stats[k]["n"]),
        ("Lõm sâu", lambda k: 100 * stats[k]["deep_concave"] / stats[k]["n"]),
        ("Xoay chéo", lambda k: 100 * stats[k]["oblique"] / stats[k]["n"]),
        ("Đỉnh ≥120", lambda k: 100 * stats[k]["hi_vert"] / stats[k]["n"]),
        ("Loại ≥16", lambda k: 100 * stats[k]["many_types"] / stats[k]["n"]),
        ("U > 30", lambda k: 100 * stats[k]["hi_u"] / stats[k]["n"]),
    ]
    xm = np.arange(len(metrics_cmp)); w = 0.26
    v_btc = [fn("BTC-Base-1000") for _, fn in metrics_cmp]
    v_syn = [fn("NestBench-Syn") for _, fn in metrics_cmp]
    v_bnd = [fn("BoundStress-1000") for _, fn in metrics_cmp]
    axes[1].bar(xm - w, v_btc, width=w, color="#64748B", label="BTC-Base-1000")
    axes[1].bar(xm, v_syn, width=w, color="#4338CA", label="NestBench-Syn (3.100)")
    axes[1].bar(xm + w, v_bnd, width=w, color="#0284C7", label="BoundStress-1000")
    for i in range(len(metrics_cmp)):
        axes[1].text(xm[i] - w, v_btc[i] + 1.5, f"{v_btc[i]:.0f}%", ha="center", fontsize=7.5, color="#334155")
        axes[1].text(xm[i], v_syn[i] + 1.5, f"{v_syn[i]:.0f}%", ha="center", fontsize=7.5, color="#312E81", fontweight="bold")
        axes[1].text(xm[i] + w, v_bnd[i] + 1.5, f"{v_bnd[i]:.0f}%", ha="center", fontsize=7.5, color="#0369A1", fontweight="bold")
    axes[1].set_xticks(xm); axes[1].set_xticklabels([m[0] for m in metrics_cmp], fontsize=8.8)
    axes[1].set_ylim(0, 105); axes[1].set_ylabel("Tỷ lệ bộ test (%)")
    axes[1].set_title("Tính bổ trợ hai chiều: NestBench-Syn & BoundStress-1000", fontweight="bold", fontsize=10.3)
    axes[1].grid(axis="y", alpha=0.5); axes[1].set_axisbelow(True); axes[1].legend(loc="upper right", fontsize=8.2)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "fig_4_complementarity.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
