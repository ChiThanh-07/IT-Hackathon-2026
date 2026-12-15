"""Kiểm file input theo đúng đề chính thức IT Hackathon 2026 (bản 02/12/2026).

Không phụ thuộc code khác ngoài shapely. Kiểm:
  - JSON hợp lệ, không trùng khóa, chỉ có L, W, pieces;
  - L, W nguyên dương (cảnh báo nếu khác 6000 x 1500);
  - 1..30 loại mảnh, id là chuỗi không rỗng và không trùng, quantity nguyên dương;
  - tổng số mảnh một bộ (tổng quantity) <= 40;
  - mỗi mảnh có đúng một trong hai: vertices hoặc radius;
  - radius là số nguyên >= 1;
  - đa giác 3..256 đỉnh, số hữu hạn, tối đa 6 chữ số thập phân, hai đỉnh liên tiếp không trùng,
    đa giác đơn, diện tích > 0, ngược chiều kim đồng hồ;
  - mỗi mảnh vừa tấm ở ít nhất một góc xoay; diện tích bộ <= diện tích tấm;
  - không có file trùng nội dung.
Không chứng minh xếp được cả bộ với khe 1 mm: generator phải tự kèm witness.

Chạy:  python handoff_khanh/validate_inputs.py <thư mục hoặc file...> [--csv report.csv]
Mã thoát 0 = mọi file hợp lệ và không trùng.
"""
import argparse
import collections
import csv
import glob
import hashlib
import json
import math
import os
import sys

from shapely import affinity
from shapely.geometry import Polygon

OFFICIAL_L, OFFICIAL_W = 6000, 1500


def _no_dup_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("trùng khóa JSON")
    return dict(pairs)


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _decimals(v):
    s = repr(float(v))
    if "e" in s or "E" in s:
        return 99
    return len(s.split(".")[1].rstrip("0")) if "." in s else 0


def piece_fits(piece, L, W):
    if "radius" in piece:
        return 2 * piece["radius"] <= min(L, W)
    poly = Polygon(piece["vertices"])
    for a in range(0, 180):
        x0, y0, x1, y1 = affinity.rotate(poly, a, origin="centroid").bounds
        if x1 - x0 <= L and y1 - y0 <= W:
            return True
    return False


def check(path):
    errs, warns = [], []
    try:
        data = json.loads(open(path, encoding="utf-8-sig").read(), object_pairs_hook=_no_dup_keys)
    except Exception as exc:
        return None, [f"JSON lỗi: {exc}"], warns
    if not isinstance(data, dict):
        return None, ["gốc JSON phải là object"], warns
    extra = set(data) - {"L", "W", "pieces"}
    if extra:
        errs.append(f"khóa lạ ở gốc {sorted(extra)}")
    L, W = data.get("L"), data.get("W")
    if not (_is_int(L) and _is_int(W) and L > 0 and W > 0):
        return None, errs + ["L, W phải là số nguyên dương"], warns
    if (L, W) != (OFFICIAL_L, OFFICIAL_W):
        warns.append(f"L,W={L},{W} (đề: 6000 x 1500)")
    pieces = data.get("pieces")
    if not isinstance(pieces, list) or not 1 <= len(pieces) <= 30:
        return None, errs + ["phải có 1..30 loại mảnh"], warns
    ids, total, kit_area = set(), 0, 0.0
    for p in pieces:
        pid = p.get("id") if isinstance(p, dict) else None
        tag = f"mảnh {pid!r}"
        if not isinstance(p, dict) or not isinstance(pid, str) or not pid or pid in ids:
            errs.append(f"{tag}: id phải là chuỗi không rỗng, không trùng")
            continue
        ids.add(pid)
        if set(p) - {"id", "quantity", "vertices", "radius"}:
            errs.append(f"{tag}: khóa lạ {sorted(set(p) - {'id', 'quantity', 'vertices', 'radius'})}")
        q = p.get("quantity")
        if not _is_int(q) or q <= 0:
            errs.append(f"{tag}: quantity phải nguyên dương")
            continue
        total += q
        if ("vertices" in p) == ("radius" in p):
            errs.append(f"{tag}: phải có đúng một trong vertices / radius")
            continue
        if "radius" in p:
            r = p["radius"]
            if not _is_int(r) or r < 1:
                errs.append(f"{tag}: radius phải là số nguyên >= 1 (đang là {r!r})")
                continue
            area = math.pi * r * r
        else:
            v = p["vertices"]
            if not isinstance(v, list) or not 3 <= len(v) <= 256:
                errs.append(f"{tag}: cần 3..256 đỉnh")
                continue
            try:
                pts = [(float(a), float(b)) for a, b in v]
            except Exception:
                errs.append(f"{tag}: đỉnh phải là cặp số")
                continue
            if not all(math.isfinite(c) for pt in pts for c in pt):
                errs.append(f"{tag}: tọa độ không hữu hạn")
                continue
            if max(_decimals(c) for pt in pts for c in pt) > 6:
                errs.append(f"{tag}: quá 6 chữ số thập phân")
            if any(pts[i] == pts[(i + 1) % len(pts)] for i in range(len(pts))):
                errs.append(f"{tag}: hai đỉnh liên tiếp trùng nhau")
                continue
            poly = Polygon(pts)
            if not poly.is_valid or poly.area <= 0 or not poly.exterior.is_ccw:
                errs.append(f"{tag}: phải là đa giác đơn, diện tích > 0, ngược chiều kim đồng hồ")
                continue
            area = poly.area
        kit_area += q * area
        if not piece_fits(p, L, W):
            errs.append(f"{tag}: không vừa tấm ở góc nào")
    if total > 40:
        errs.append(f"tổng số mảnh một bộ = {total} > 40")
    if kit_area > L * W:
        errs.append("diện tích một bộ lớn hơn tấm")
    feats = {
        "types": len(pieces),
        "pieces": total,
        "max_vertices": max((len(p.get("vertices", [])) for p in pieces if isinstance(p, dict)), default=0),
        "circles": sum(1 for p in pieces if isinstance(p, dict) and "radius" in p),
        "U": math.floor(L * W / kit_area) if kit_area > 0 else 0,
        "sha1": hashlib.sha1(json.dumps(data, sort_keys=True).encode()).hexdigest(),
    }
    return feats, errs, warns


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--csv")
    a = ap.parse_args()
    files = []
    for p in a.paths:
        files += sorted(glob.glob(os.path.join(p, "*.json"))) if os.path.isdir(p) else [p]
    files = [f for f in files if os.path.basename(f) != "manifest.json"]
    rows, reasons, hashes = [], collections.Counter(), collections.Counter()
    for f in files:
        feats, errs, warns = check(f)
        if feats:
            hashes[feats["sha1"]] += 1
        for e in errs:
            reasons[e.split(": ", 1)[-1].split(" (")[0] if e.startswith("mảnh") else e.split(" = ")[0]] += 1
        rows.append({"file": os.path.basename(f), "valid": not errs, "errors": " | ".join(errs),
                     "warnings": " | ".join(warns), **(feats or {})})
    dups = sum(c - 1 for c in hashes.values() if c > 1)
    ok = sum(r["valid"] for r in rows)
    print(f"file {len(rows)}  hợp lệ {ok}  lỗi {len(rows) - ok}  trùng {dups}")
    for k, v in reasons.most_common():
        print(f"  {v:5d}  {k}")
    for r in [r for r in rows if not r["valid"]][:8]:
        print(f"  vd {r['file']}: {r['errors'][:140]}")
    good = [r for r in rows if r["valid"]]
    for key in ("types", "pieces", "max_vertices", "circles", "U"):
        if good:
            vals = sorted(r[key] for r in good)
            print(f"  {key:12s} min {vals[0]}  trung vị {vals[len(vals) // 2]}  max {vals[-1]}")
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=sorted({k for r in rows for k in r}))
            w.writeheader()
            w.writerows(rows)
    sys.exit(0 if ok == len(rows) and dups == 0 else 1)


if __name__ == "__main__":
    main()
