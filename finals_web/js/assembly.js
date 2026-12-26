// Mô-đun trực quan hóa ghép mảnh rập thực tế thành áo/quần (ES module, không phụ thuộc ngoài).
// Export: createAssemblyPanel(container) -> { setProblem(problem, meta) }

const SVG_NS = "http://www.w3.org/2000/svg";
let panelSeq = 0;
const VB_W = 960, VB_H = 440;
const PAD = { l: 32, r: 32, t: 44, b: 22 };
const SIZE_COLORS = { S: "#F08A7B", M: "#8FB3E8", L: "#7CC6B5", XL: "#B7A2E3" };
const CAT_LABELS = {
  jeans: "Quần Jeans", pants: "Quần Dài", shorts: "Quần Short",
  shirt: "Áo Sơ Mi", tshirt: "Áo Thun", jacket: "Áo Khoác / Blazer",
  vest: "Áo Ghi-lê", dress: "Đầm / Váy", hat: "Mũ / Nón", generic: "Trang Phục",
};

const lerp = (a, b, t) => a + (b - a) * t;
const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const el = (tag, attrs = {}, ns = null) => {
  const node = ns ? document.createElementNS(ns, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "text") node.textContent = v;
    else if (k === "class") node.setAttribute("class", v);
    else if (v != null) node.setAttribute(k, String(v));
  }
  return node;
};

/* ------------------------------------------------------------------ CSS nội bộ (scoped .asm-*) */

function injectStyles() {
  if (document.querySelector("style[data-assembly-styles]")) return;
  const style = el("style", { "data-assembly-styles": "1" });
  style.textContent = `
.asm-card {
  background: var(--paper, #F4F7FB);
  border: 1.5px solid var(--line, rgba(20, 28, 58, .16));
  border-radius: 20px;
  padding: 16px 18px 14px;
  display: grid;
  gap: 12px;
  color: var(--ink, #141C3A);
}
.asm-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
}
.asm-title-wrap {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  min-width: 0;
}
.asm-title {
  font: 400 21px/1.2 var(--display, "Shrikhand VN", system-ui, sans-serif);
  color: var(--ink, #141C3A);
}
.asm-badge {
  display: inline-flex;
  align-items: center;
  padding: 3px 10px;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 600;
  background: rgba(43, 63, 134, .11);
  color: var(--denim, #2B3F86);
  white-space: nowrap;
}
.asm-badge.src {
  background: rgba(245, 197, 61, .35);
  color: var(--ink, #141C3A);
}
.asm-controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
}
.asm-sizes {
  display: inline-flex;
  background: var(--chalk, #E4EAF3);
  border-radius: 99px;
  padding: 3px;
  gap: 2px;
}
.asm-size-btn {
  min-width: 34px;
  height: 30px;
  padding: 0 10px;
  border-radius: 99px;
  font-size: 13px;
  font-weight: 600;
  color: var(--muted, #4A5578);
  transition: background .18s, color .18s;
}
.asm-size-btn[aria-pressed="true"] {
  background: var(--ink, #141C3A);
  color: var(--paper, #F4F7FB);
}
.asm-play {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  padding: 0 16px;
  border-radius: 99px;
  background: var(--denim, #2B3F86);
  color: #fff;
  font-size: 13.5px;
  font-weight: 600;
  transition: background .18s, transform .15s;
}
.asm-play:hover { background: var(--ink, #141C3A); }
.asm-play:active { transform: scale(.97); }
.asm-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 18px;
  padding: 8px 12px;
  border-radius: 12px;
  background: rgba(228, 234, 243, .65);
}
.asm-slider-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1 1 280px;
  min-width: 220px;
}
.asm-slider-lbl {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--muted, #4A5578);
  white-space: nowrap;
}
.asm-slider {
  flex: 1;
  accent-color: var(--denim, #2B3F86);
  cursor: pointer;
  height: 6px;
}
.asm-pct {
  min-width: 42px;
  text-align: right;
  font-size: 13px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--denim, #2B3F86);
}
.asm-checks {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  font-size: 13px;
  font-weight: 500;
  color: var(--ink, #141C3A);
}
.asm-checks label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  user-select: none;
}
.asm-checks input {
  width: 15px;
  height: 15px;
  accent-color: var(--denim, #2B3F86);
  cursor: pointer;
}
.asm-stage {
  position: relative;
  border-radius: 14px;
  overflow: hidden;
  background: linear-gradient(180deg, #E8EEF7 0%, #F7F9FD 100%);
  border: 1px solid rgba(20, 28, 58, .1);
}
.asm-svg {
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 960 / 440;
  user-select: none;
}
.asm-piece {
  cursor: pointer;
  transition: filter .15s;
}
.asm-piece polygon {
  vector-effect: non-scaling-stroke;
  transition: stroke-width .15s, fill-opacity .15s;
}
.asm-piece:hover polygon,
.asm-piece.is-hot polygon {
  stroke: #141C3A;
  stroke-width: 2.4;
  fill-opacity: .96;
}
.asm-piece-lbl {
  font-size: 10.5px;
  font-weight: 700;
  fill: #141C3A;
  text-anchor: middle;
  dominant-baseline: central;
  pointer-events: none;
  paint-order: stroke;
  stroke: rgba(255, 255, 255, .88);
  stroke-width: 3px;
  stroke-linejoin: round;
}
.asm-sec-title {
  font-size: 13px;
  font-weight: 700;
  fill: #2B3F86;
  text-anchor: middle;
  letter-spacing: .03em;
  pointer-events: none;
}
.asm-seam {
  fill: none;
  stroke: #2B3F86;
  stroke-width: 1.6;
  stroke-dasharray: 5 4;
  stroke-linecap: round;
  pointer-events: none;
}
.asm-seam-stitch {
  fill: none;
  stroke: rgba(20, 28, 58, .48);
  stroke-width: 1.25;
  stroke-dasharray: 3.5 3.5;
  pointer-events: none;
}
.asm-tip {
  position: absolute;
  left: 12px;
  top: 12px;
  z-index: 4;
  padding: 6px 11px;
  border-radius: 10px;
  background: rgba(20, 28, 58, .92);
  color: #F4F7FB;
  font-size: 12.5px;
  line-height: 1.35;
  pointer-events: none;
  white-space: nowrap;
  opacity: 0;
  transform: translateY(-2px);
  transition: opacity .14s, transform .14s;
  font-variant-numeric: tabular-nums;
}
.asm-tip.show {
  opacity: 1;
  transform: translateY(0);
}
.asm-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  font-size: 13px;
  color: var(--muted, #4A5578);
  font-variant-numeric: tabular-nums;
}
.asm-foot strong { color: var(--ink, #141C3A); }
.asm-empty {
  padding: 40px 20px;
  text-align: center;
  color: var(--muted, #4A5578);
  font-size: 14px;
}
`;
  document.head.appendChild(style);
}

/* ------------------------------------------------------------------ hình học & suy luận loại trang phục */

function transformPts(pts, deg, sx = 1) {
  const rad = (deg * Math.PI) / 180;
  const c = Math.cos(rad), s = Math.sin(rad);
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  const out = pts.map(([px, py]) => {
    const rx = (px * c - py * s) * sx;
    const ry = px * s + py * c;
    if (rx < x0) x0 = rx;
    if (rx > x1) x1 = rx;
    if (ry < y0) y0 = ry;
    if (ry > y1) y1 = ry;
    return [rx, ry];
  });
  return { out, x0, y0, x1, y1, w: x1 - x0, h: y1 - y0 };
}

/** Xác định góc xoay để mảnh đứng dọc; wideAtTop=true đặt đầu rộng ở trên (hông/vai). */
function verticalAngle(pts, box, wideAtTop = true) {
  const candidates = box.w > box.h * 1.15 ? [90, -90] : [0];
  if (candidates.length === 1) return 0;
  let bestDeg = 90, bestScore = -Infinity;
  for (const deg of candidates) {
    const t = transformPts(pts, deg, 1);
    const yTop = t.y0 + t.h * 0.34;
    const yBot = t.y1 - t.h * 0.34;
    let tMin = Infinity, tMax = -Infinity, bMin = Infinity, bMax = -Infinity;
    for (const [x, y] of t.out) {
      if (y <= yTop) { if (x < tMin) tMin = x; if (x > tMax) tMax = x; }
      if (y >= yBot) { if (x < bMin) bMin = x; if (x > bMax) bMax = x; }
    }
    const topW = tMax > tMin ? tMax - tMin : 0;
    const botW = bMax > bMin ? bMax - bMin : 0;
    const score = wideAtTop ? topW - botW : botW - topW;
    if (score > bestScore) { bestScore = score; bestDeg = deg; }
  }
  return bestDeg;
}

/** Với ống quần đứng dọc, kiểm tra phần đũng (nhô ra ở nửa trên) nghiêng trái hay phải so với gấu. */
function legCrotchSide(pts, deg) {
  const t = transformPts(pts, deg, 1);
  const yMid = t.y0 + t.h * 0.48;
  const yBot = t.y1 - t.h * 0.25;
  let botSum = 0, botN = 0, upMin = Infinity, upMax = -Infinity;
  for (const [x, y] of t.out) {
    if (y >= yBot) { botSum += x; botN++; }
    if (y <= yMid) { if (x < upMin) upMin = x; if (x > upMax) upMax = x; }
  }
  const ankleX = botN ? botSum / botN : 0;
  const rightReach = upMax - ankleX;
  const leftReach = ankleX - upMin;
  // Trả +1 nếu đũng hướng sang +X (hợp làm ống trái), -1 nếu đũng hướng sang -X.
  return rightReach >= leftReach ? 1 : -1;
}

function horizontalAngle(box) {
  return box.h > box.w * 1.15 ? 90 : 0;
}

function inferCategory(types, meta) {
  if (meta?.category && CAT_LABELS[meta.category]) return meta.category;
  const ids = types.map((t) => t.id.toUpperCase()).join(" ");
  if (/\b(SLV|SLEEVE|TAY|COL|COLLAR)\b/.test(ids)) return "shirt";
  const expanded = expandPieces(types);
  const byArea = [...expanded].sort((a, b) => b.area - a.area);
  const top4 = byArea.slice(0, 4);
  const longLegs = top4.filter((p) => {
    const hi = Math.max(p.box.w, p.box.h), lo = Math.min(p.box.w, p.box.h);
    return hi >= 720 && hi / (lo || 1) >= 2.0;
  });
  if (longLegs.length >= 4) return "jeans";
  const roundCrown = expanded.find((p) => {
    const ar = p.box.w / (p.box.h || 1);
    return ar >= 0.85 && ar <= 1.18 && p.points.length >= 40 && expanded.length <= 8;
  });
  if (roundCrown) return "hat";
  if (top4.length >= 2 && top4.every((p) => Math.max(p.box.w, p.box.h) >= 420 && Math.max(p.box.w, p.box.h) <= 720)) {
    return "shirt";
  }
  if (longLegs.length >= 2) return "pants";
  return "generic";
}

function expandPieces(types) {
  const out = [];
  for (const type of types) {
    const pts = type.points.map(([x, y]) => [x - type.box.cx, y - type.box.cy]);
    for (let c = 0; c < type.quantity; c++) {
      out.push({
        key: `${type.index}_${c}`,
        type,
        copy: c,
        id: type.id,
        label: type.quantity > 1 ? `${type.id}·${c + 1}` : type.id,
        size: type.size,
        quantity: type.quantity,
        area: type.area,
        box: type.box,
        points: type.points,
        pts,
        color: type.color || SIZE_COLORS[type.size] || "#8FB3E8",
      });
    }
  }
  return out;
}

/* ------------------------------------------------------------------ trạng thái 0%: rập rời (flat-lay) */

function layoutFlat(pieces) {
  const sorted = [...pieces].sort((a, b) => b.box.h - a.box.h || b.area - a.area);
  const totalArea = sorted.reduce((s, p) => s + p.box.w * p.box.h, 0);
  const targetRatio = (VB_W - PAD.l - PAD.r) / (VB_H - PAD.t - PAD.b);
  const maxW = Math.max(...sorted.map((p) => p.box.w));
  const rowMaxW = Math.max(maxW * 1.08, Math.sqrt(totalArea * targetRatio) * 1.24);
  const gap = Math.max(24, Math.sqrt(totalArea) * 0.032);

  const rows = [];
  let row = [], rowW = 0, rowH = 0;
  for (const p of sorted) {
    if (row.length && rowW + gap + p.box.w > rowMaxW) {
      rows.push({ items: row, w: rowW, h: rowH });
      row = []; rowW = 0; rowH = 0;
    }
    row.push(p);
    rowW += (row.length > 1 ? gap : 0) + p.box.w;
    if (p.box.h > rowH) rowH = p.box.h;
  }
  if (row.length) rows.push({ items: row, w: rowW, h: rowH });

  const totalW = Math.max(...rows.map((r) => r.w));
  const poses = new Map();
  let curY = 0;
  for (const r of rows) {
    let curX = (totalW - r.w) / 2;
    for (const p of r.items) {
      poses.set(p.key, { x: curX + p.box.w / 2, y: curY + r.h / 2, rot: 0, sx: 1, z: 1, role: "Mảnh rập" });
      curX += p.box.w + gap;
    }
    curY += r.h + gap;
  }
  return poses;
}

/* ------------------------------------------------------------------ trạng thái 100%: ghép trang phục thực tế */

function isStrip(p, refMax) {
  const hi = Math.max(p.box.w, p.box.h), lo = Math.min(p.box.w, p.box.h);
  return hi / (lo || 1) >= 3.8 && hi >= refMax * 0.22;
}

function layoutAssembled(pieces, category) {
  const poses = new Map();
  const seams = [];
  const sections = [];
  const used = new Set();

  const place = (p, x, y, rot, sx, z, role) => {
    poses.set(p.key, { x, y, rot, sx, z, role });
    used.add(p.key);
  };
  const placeTopAligned = (p, cx, topY, rot, sx, z, role) => {
    const tb = transformPts(p.pts, rot, sx);
    place(p, cx - (tb.x0 + tb.x1) / 2, topY - tb.y0, rot, sx, z, role);
    return { tb, cx, topY, botY: topY + tb.h, w: tb.w, h: tb.h };
  };
  const placeCenter = (p, cx, cy, rot, sx, z, role) => {
    const tb = transformPts(p.pts, rot, sx);
    place(p, cx - (tb.x0 + tb.x1) / 2, cy - (tb.y0 + tb.y1) / 2, rot, sx, z, role);
    return { tb, cx, cy, topY: cy - tb.h / 2, botY: cy + tb.h / 2, w: tb.w, h: tb.h };
  };

  // Nhóm mảnh có cùng type (quantity=2) để ghép cặp trái-phải chuẩn
  const byArea = [...pieces].sort((a, b) => b.area - a.area);
  const maxArea = byArea[0]?.area || 1;
  const maxDim = Math.max(...pieces.map((p) => Math.max(p.box.w, p.box.h)), 1);

  /** Đặt các chi tiết nhỏ (túi, đỉa, nẹp...) gọn gàng lên vùng thân hoặc khay phụ. */
  const placeTrims = (trims, slots, fallbackOrigin) => {
    let idx = 0;
    for (const p of trims) {
      if (idx < slots.length) {
        const s = slots[idx++];
        const rot = s.horizontal ? horizontalAngle(p.box) : 0;
        const sx = s.sx ?? (p.copy === 1 ? -1 : 1);
        const res = placeCenter(p, s.x, s.y, rot, sx, 4, s.role || "Túi / Chi tiết");
        seams.push({ kind: "box", x: s.x - res.w / 2, y: s.y - res.h / 2, w: res.w, h: res.h });
      } else {
        const k = idx++ - slots.length;
        const col = k % 4, row = Math.floor(k / 4);
        const rot = horizontalAngle(p.box);
        const tb = transformPts(p.pts, rot, 1);
        const fx = fallbackOrigin.x + (col - 1.5) * Math.max(110, tb.w + 26);
        const fy = fallbackOrigin.y + row * Math.max(75, tb.h + 22);
        placeCenter(p, fx, fy, rot, 1, 4, "Phụ kiện / Chi tiết");
      }
    }
  };

  if (category === "jeans" || category === "pants" || category === "shorts") {
    const strips = byArea.filter((p) => isStrip(p, maxDim) && p.area < maxArea * 0.45);
    const stripKeys = new Set(strips.map((p) => p.key));
    const nonStrips = byArea.filter((p) => !stripKeys.has(p.key));
    const legs = nonStrips.filter((p) => p.area >= maxArea * 0.28).slice(0, 4);
    const legKeys = new Set(legs.map((p) => p.key));
    const smalls = nonStrips.filter((p) => !legKeys.has(p.key));

    // Sắp xếp legs theo cặp type để cùng 1 cặp ống đứng cạnh nhau
    const groupedLegs = [];
    const seenL = new Set();
    for (const p of legs) {
      if (seenL.has(p.key)) continue;
      const twin = legs.find((q) => q !== p && !seenL.has(q.key) && q.type.index === p.type.index);
      groupedLegs.push(p); seenL.add(p.key);
      if (twin) { groupedLegs.push(twin); seenL.add(twin.key); }
    }

    const frontLegs = groupedLegs.slice(0, 2);
    const backLegs = groupedLegs.slice(2, 4);
    const placeLegPair = (pair, centerX, labelPrefix) => {
      if (!pair.length) return null;
      const rot0 = verticalAngle(pair[0].pts, pair[0].box, true);
      const rot1 = pair[1] ? verticalAngle(pair[1].pts, pair[1].box, true) : rot0;
      const sameType = pair[1] && pair[0].type.index === pair[1].type.index;
      const cSide = legCrotchSide(pair[0].pts, rot0);
      const sxL = sameType ? cSide : 1;
      const sxR = sameType ? -cSide : 1;
      const tb0 = transformPts(pair[0].pts, rot0, sxL);
      const tb1 = pair[1] ? transformPts(pair[1].pts, rot1, sxR) : null;
      const gap = 8;
      if (!pair[1]) {
        const r = placeTopAligned(pair[0], centerX, 0, rot0, sxL, 1, `${labelPrefix}`);
        return { cx: centerX, w: r.w, h: r.h, topY: 0, botY: r.botY };
      }
      const totalW = tb0.w + tb1.w + gap;
      const lx = centerX - totalW / 2 + tb0.w / 2;
      const rx = centerX + totalW / 2 - tb1.w / 2;
      const rL = placeTopAligned(pair[0], lx, 0, rot0, sxL, 1, `${labelPrefix} trái`);
      const rR = placeTopAligned(pair[1], rx, 0, rot1, sxR, 1, `${labelPrefix} phải`);
      const h = Math.max(rL.h, rR.h);
      const seamX = centerX - totalW / 2 + tb0.w + gap / 2;
      seams.push({ kind: "line", x1: seamX, y1: 6, x2: seamX, y2: h * 0.36 });
      seams.push({ kind: "line", x1: centerX - totalW * 0.45, y1: 4, x2: centerX + totalW * 0.45, y2: 4 });
      return { cx: centerX, w: totalW, h, topY: 0, botY: h };
    };

    const estW = frontLegs.reduce((s, p) => s + Math.min(p.box.w, p.box.h), 0) || 420;
    const sep = Math.max(150, estW * 0.34);
    const fX = backLegs.length ? -(estW * 0.52 + sep / 2) : 0;
    const bX = backLegs.length ? +(estW * 0.52 + sep / 2) : 0;
    const fInfo = placeLegPair(frontLegs, fX, "Ống trước");
    const bInfo = placeLegPair(backLegs, bX, "Ống sau");

    if (fInfo) sections.push({ x: fInfo.cx, y: -Math.max(48, fInfo.h * 0.13), text: backLegs.length ? "Mặt trước" : "Quần hoàn chỉnh" });
    if (bInfo) sections.push({ x: bInfo.cx, y: -Math.max(48, bInfo.h * 0.13), text: "Mặt sau" });

    // Cạp quần (waistband) nằm ngang trên đỉnh lưng
    let wbIdx = 0;
    for (const st of strips) {
      const target = wbIdx % 2 === 0 || !bInfo ? fInfo : bInfo;
      if (!target) continue;
      const rot = horizontalAngle(st.box);
      const tb = transformPts(st.pts, rot, 1);
      const wy = -tb.h * 0.42 - Math.floor(wbIdx / 2) * (tb.h + 12);
      placeCenter(st, target.cx, wy, rot, 1, 3, "Cạp quần / Lưng");
      seams.push({ kind: "line", x1: target.cx - tb.w * 0.46, y1: wy + tb.h * 0.45, x2: target.cx + tb.w * 0.46, y2: wy + tb.h * 0.45 });
      wbIdx++;
    }

    // Túi trước / túi sau / đáp quần đặt lên vùng hông
    const slots = [];
    if (fInfo) {
      slots.push({ x: fInfo.cx - fInfo.w * 0.28, y: fInfo.h * 0.16, sx: 1, role: "Túi trước trái" });
      slots.push({ x: fInfo.cx + fInfo.w * 0.28, y: fInfo.h * 0.16, sx: -1, role: "Túi trước phải" });
      slots.push({ x: fInfo.cx, y: fInfo.h * 0.15, sx: 1, role: "Đáp khóa / Fly" });
    }
    if (bInfo) {
      slots.push({ x: bInfo.cx - bInfo.w * 0.26, y: bInfo.h * 0.18, sx: 1, role: "Túi sau trái" });
      slots.push({ x: bInfo.cx + bInfo.w * 0.26, y: bInfo.h * 0.18, sx: -1, role: "Túi sau phải" });
      slots.push({ x: bInfo.cx, y: bInfo.h * 0.07, horizontal: true, sx: 1, role: "Đô sau (Yoke)" });
    }
    if (fInfo) {
      slots.push({ x: fInfo.cx - fInfo.w * 0.28, y: fInfo.h * 0.42, sx: 1, role: "Túi hộp / Chi tiết" });
      slots.push({ x: fInfo.cx + fInfo.w * 0.28, y: fInfo.h * 0.42, sx: -1, role: "Túi hộp / Chi tiết" });
    }
    if (bInfo) {
      slots.push({ x: bInfo.cx - bInfo.w * 0.26, y: bInfo.h * 0.38, sx: 1, role: "Chi tiết sau" });
      slots.push({ x: bInfo.cx + bInfo.w * 0.26, y: bInfo.h * 0.38, sx: -1, role: "Chi tiết sau" });
    }
    const maxH = Math.max(fInfo?.h || 400, bInfo?.h || 400);
    placeTrims(smalls, slots, { x: 0, y: maxH + 70 });

  } else if (category === "shirt" || category === "tshirt" || category === "jacket" || category === "vest") {
    const strips = byArea.filter((p) => isStrip(p, maxDim) && p.area < maxArea * 0.42);
    const stripKeys = new Set(strips.map((p) => p.key));
    const pool = byArea.filter((p) => !stripKeys.has(p.key));

    // Tìm cặp tay áo (nếu không phải vest)
    let sleeves = [];
    if (category !== "vest" && pool.length >= 3) {
      // Ưu tiên ID có SLV/TAY, sau đó ưu tiên cặp quantity=2 cỡ trung bình
      const byIdSlv = pool.filter((p) => /SLV|SLEEVE|TAY/i.test(p.id));
      if (byIdSlv.length >= 2) {
        sleeves = byIdSlv.slice(0, 2);
      } else {
        const pairedTypes = [];
        const seenT = new Set();
        for (const p of pool) {
          if (p.quantity === 2 && !seenT.has(p.type.index)) {
            seenT.add(p.type.index);
            pairedTypes.push(p.type.index);
          }
        }
        // Nếu có nhiều loại thân+tay, chọn cặp lớn thứ 2 (hoặc cặp đầu tiên nếu có thân qty=1 lớn hơn)
        const hasSingleBodice = pool.some((p) => p.quantity === 1 && p.area >= maxArea * 0.45);
        const pickType = hasSingleBodice ? pairedTypes[0] : (pairedTypes[1] ?? pairedTypes[pairedTypes.length - 1]);
        if (pickType != null && pool.filter((p) => p.type.index !== pickType).length >= 1) {
          sleeves = pool.filter((p) => p.type.index === pickType).slice(0, 2);
        }
      }
    }
    const slvKeys = new Set(sleeves.map((p) => p.key));
    const rest = pool.filter((p) => !slvKeys.has(p.key));
    const bodyPanels = rest.filter((p) => p.area >= maxArea * 0.25).slice(0, 4);
    const bodyKeys = new Set(bodyPanels.map((p) => p.key));
    const trims = rest.filter((p) => !bodyKeys.has(p.key));

    // Phân chia Mặt trước / Mặt sau
    let frontPanels = [], backPanels = [];
    const singles = bodyPanels.filter((p) => p.quantity === 1);
    const pairs = bodyPanels.filter((p) => p.quantity === 2);
    if (singles.length >= 2) {
      frontPanels = [singles[0]];
      backPanels = [singles[1]];
      if (pairs.length >= 2 && frontPanels.length === 1 && bodyPanels.length >= 4) {
        frontPanels = pairs.slice(0, 2);
        backPanels = [singles[0]];
      }
    } else if (pairs.length >= 2 && singles.length === 1) {
      frontPanels = pairs.slice(0, 2);
      backPanels = [singles[0]];
    } else if (pairs.length >= 4) {
      frontPanels = pairs.slice(0, 2);
      backPanels = pairs.slice(2, 4);
    } else if (bodyPanels.length >= 2) {
      frontPanels = [bodyPanels[0]];
      backPanels = [bodyPanels[1]];
    } else {
      frontPanels = bodyPanels;
    }

    const placeBody = (panels, cx, label) => {
      if (!panels.length) return null;
      if (panels.length === 1) {
        const rot = verticalAngle(panels[0].pts, panels[0].box, true);
        const r = placeTopAligned(panels[0], cx, 0, rot, 1, 1, label);
        return { cx, w: r.w, h: r.h, topY: 0, botY: r.botY };
      }
      const rot0 = verticalAngle(panels[0].pts, panels[0].box, true);
      const rot1 = verticalAngle(panels[1].pts, panels[1].box, true);
      const same = panels[0].type.index === panels[1].type.index;
      const tb0 = transformPts(panels[0].pts, rot0, 1);
      const tb1 = transformPts(panels[1].pts, rot1, same ? -1 : 1);
      const gap = 8;
      const totalW = tb0.w + tb1.w + gap;
      const rL = placeTopAligned(panels[0], cx - totalW / 2 + tb0.w / 2, 0, rot0, 1, 1, `${label} trái`);
      const rR = placeTopAligned(panels[1], cx + totalW / 2 - tb1.w / 2, 0, rot1, same ? -1 : 1, 1, `${label} phải`);
      const h = Math.max(rL.h, rR.h);
      seams.push({ kind: "line", x1: cx, y1: 10, x2: cx, y2: h - 10 });
      return { cx, w: totalW, h, topY: 0, botY: h };
    };

    const slvPad = sleeves.length ? Math.min(260, maxDim * 0.42) : 0;
    const estBodyW = frontPanels.reduce((s, p) => s + Math.min(p.box.w, p.box.h), 0) || 400;
    const fCx = backPanels.length ? -(estBodyW * 0.55 + slvPad * 0.45 + 90) : 0;
    const bCx = backPanels.length ? +(estBodyW * 0.55 + slvPad * 0.35 + 90) : 0;
    const fInfo = placeBody(frontPanels, fCx, "Thân trước");
    const bInfo = placeBody(backPanels, bCx, "Thân sau");

    if (fInfo) sections.push({ x: fInfo.cx, y: -Math.max(46, fInfo.h * 0.14), text: backPanels.length ? "Mặt trước" : "Thân áo" });
    if (bInfo) sections.push({ x: bInfo.cx, y: -Math.max(46, bInfo.h * 0.14), text: "Mặt sau" });

    // Tay áo nghiêng ±26° nối vào cầu vai thân trước
    if (sleeves.length && fInfo) {
      const s0 = sleeves[0], s1 = sleeves[1];
      const baseRot = verticalAngle(s0.pts, s0.box, true);
      const angle = 26;
      const tbL = transformPts(s0.pts, baseRot + angle, 1);
      const sxL = fInfo.cx - fInfo.w / 2 - tbL.w * 0.36;
      const sy = fInfo.h * 0.08 + tbL.h * 0.46;
      placeCenter(s0, sxL, sy, baseRot + angle, 1, 2, "Tay trái");
      seams.push({ kind: "line", x1: fInfo.cx - fInfo.w / 2, y1: fInfo.h * 0.05, x2: fInfo.cx - fInfo.w / 2, y2: fInfo.h * 0.34 });
      if (s1) {
        const same = s1.type.index === s0.type.index;
        const rotR = same ? baseRot + angle : verticalAngle(s1.pts, s1.box, true) - angle;
        const sxRVal = same ? -1 : 1;
        const tbR = transformPts(s1.pts, rotR, sxRVal);
        const sxR = fInfo.cx + fInfo.w / 2 + tbR.w * 0.36;
        placeCenter(s1, sxR, sy, rotR, sxRVal, 2, "Tay phải");
        seams.push({ kind: "line", x1: fInfo.cx + fInfo.w / 2, y1: fInfo.h * 0.05, x2: fInfo.cx + fInfo.w / 2, y2: fInfo.h * 0.34 });
      }
    }

    // Cổ áo & măng-séc (strips)
    if (strips.length && fInfo) {
      const collar = strips[0];
      const cRot = horizontalAngle(collar.box);
      const cTb = transformPts(collar.pts, cRot, 1);
      placeCenter(collar, fInfo.cx, -cTb.h * 0.45, cRot, 1, 3, "Cổ áo");
      seams.push({ kind: "line", x1: fInfo.cx - cTb.w * 0.42, y1: 4, x2: fInfo.cx + cTb.w * 0.42, y2: 4 });
      // Các dải còn lại (măng-séc / nẹp)
      const extraStrips = strips.slice(1);
      const sSlots = [
        { x: fInfo.cx - fInfo.w * 0.65, y: fInfo.h * 0.68, horizontal: true, role: "Măng-séc trái" },
        { x: fInfo.cx + fInfo.w * 0.65, y: fInfo.h * 0.68, horizontal: true, role: "Măng-séc phải" },
        { x: fInfo.cx, y: fInfo.h * 0.5, horizontal: false, role: "Nẹp áo" },
      ];
      if (bInfo) sSlots.push({ x: bInfo.cx, y: bInfo.h * 0.08, horizontal: true, role: "Đô vai sau" });
      placeTrims(extraStrips, sSlots, { x: fInfo.cx, y: fInfo.h + 64 });
    }

    // Túi ngực / chi tiết nhỏ
    const tSlots = [];
    if (fInfo) {
      tSlots.push({ x: fInfo.cx + fInfo.w * 0.22, y: fInfo.h * 0.28, role: "Túi ngực" });
      tSlots.push({ x: fInfo.cx - fInfo.w * 0.22, y: fInfo.h * 0.28, role: "Túi ngực" });
      tSlots.push({ x: fInfo.cx - fInfo.w * 0.22, y: fInfo.h * 0.66, role: "Túi dưới" });
      tSlots.push({ x: fInfo.cx + fInfo.w * 0.22, y: fInfo.h * 0.66, role: "Túi dưới" });
    }
    if (bInfo) {
      tSlots.push({ x: bInfo.cx, y: bInfo.h * 0.14, horizontal: true, role: "Đô sau" });
      tSlots.push({ x: bInfo.cx, y: bInfo.h * 0.5, role: "Chi tiết sau" });
    }
    const maxH = Math.max(fInfo?.h || 420, bInfo?.h || 420);
    placeTrims(trims, tSlots, { x: 0, y: maxH + 72 });

  } else if (category === "dress") {
    const main = byArea.filter((p) => p.area >= maxArea * 0.35);
    const medium = byArea.filter((p) => p.area < maxArea * 0.35 && p.area >= maxArea * 0.18);
    const smalls = byArea.filter((p) => p.area < maxArea * 0.18);

    const half = Math.ceil(main.length / 2);
    const frontM = main.slice(0, half);
    const backM = main.slice(half);

    const placeDressHalf = (panels, cx, label) => {
      if (!panels.length) return null;
      const items = panels.map((p, i) => {
        const rot = verticalAngle(p.pts, p.box, false); // xòe rộng về gấu váy
        const sx = p.copy === 1 ? -1 : 1;
        const tb = transformPts(p.pts, rot, sx);
        return { p, rot, sx, tb, i };
      });
      const gap = 6;
      const totalW = items.reduce((s, it) => s + it.tb.w, 0) + gap * Math.max(0, items.length - 1);
      let curX = cx - totalW / 2;
      let maxH = 0;
      items.forEach((it, idx) => {
        const tilt = items.length >= 3 ? (idx === 0 ? 5 : idx === items.length - 1 ? -5 : 0) : 0;
        const r = placeTopAligned(it.p, curX + it.tb.w / 2, 0, it.rot + tilt * it.sx, it.sx, 1, `${label} ${idx + 1}`);
        if (r.h > maxH) maxH = r.h;
        if (idx > 0) seams.push({ kind: "line", x1: curX - gap / 2, y1: 12, x2: curX - gap / 2, y2: r.h - 12 });
        curX += it.tb.w + gap;
      });
      // Đường eo ngang đầm
      seams.push({ kind: "line", x1: cx - totalW * 0.44, y1: maxH * 0.34, x2: cx + totalW * 0.44, y2: maxH * 0.34 });
      return { cx, w: totalW, h: maxH };
    };

    const estW = frontM.reduce((s, p) => s + Math.min(p.box.w, p.box.h), 0) || 420;
    const fInfo = placeDressHalf(frontM, backM.length ? -(estW * 0.56 + 110) : 0, "Thân trước đầm");
    const bInfo = placeDressHalf(backM, backM.length ? +(estW * 0.56 + 110) : 0, "Thân sau đầm");
    if (fInfo) sections.push({ x: fInfo.cx, y: -44, text: backM.length ? "Mặt trước" : "Đầm liền thân" });
    if (bInfo) sections.push({ x: bInfo.cx, y: -44, text: "Mặt sau" });

    // Tay áo ngắn (nếu có mảnh cỡ vừa đi cặp)
    if (medium.length >= 2 && fInfo) {
      const [m0, m1] = medium;
      const r0 = verticalAngle(m0.pts, m0.box, true);
      const tb0 = transformPts(m0.pts, r0 + 26, 1);
      placeCenter(m0, fInfo.cx - fInfo.w / 2 - tb0.w * 0.34, fInfo.h * 0.14, r0 + 26, 1, 2, "Tay trái");
      placeCenter(m1, fInfo.cx + fInfo.w / 2 + tb0.w * 0.34, fInfo.h * 0.14, r0 + 26, -1, 2, "Tay phải");
      seams.push({ kind: "line", x1: fInfo.cx - fInfo.w / 2, y1: fInfo.h * 0.04, x2: fInfo.cx - fInfo.w / 2, y2: fInfo.h * 0.24 });
      seams.push({ kind: "line", x1: fInfo.cx + fInfo.w / 2, y1: fInfo.h * 0.04, x2: fInfo.cx + fInfo.w / 2, y2: fInfo.h * 0.24 });
    }
    const extra = [...medium.slice(2), ...smalls];
    const dSlots = fInfo ? [
      { x: fInfo.cx, y: -14, horizontal: true, role: "Viền cổ" },
      { x: fInfo.cx, y: fInfo.h * 0.34, horizontal: true, role: "Đai eo" },
      { x: fInfo.cx - fInfo.w * 0.22, y: fInfo.h * 0.48, role: "Túi hông" },
      { x: fInfo.cx + fInfo.w * 0.22, y: fInfo.h * 0.48, role: "Túi hông" },
    ] : [];
    placeTrims(extra, dSlots, { x: 0, y: Math.max(fInfo?.h || 500, bInfo?.h || 500) + 60 });

  } else if (category === "hat") {
    // Chóp tròn (crown): tỷ lệ w/h gần 1 nhất & nhiều đỉnh
    const crownScore = (p) => -Math.abs(1 - p.box.w / (p.box.h || 1)) * 100 + p.points.length * 0.3 + (p.quantity === 1 ? 25 : 0);
    const sortedHat = [...pieces].sort((a, b) => crownScore(b) - crownScore(a));
    const crown = sortedHat[0];
    const rest = sortedHat.slice(1);
    const byType = new Map();
    for (const p of rest) {
      if (!byType.has(p.type.index)) byType.set(p.type.index, []);
      byType.get(p.type.index).push(p);
    }
    const groups = [...byType.values()];
    const sideBand = groups[0] || [];
    const brim = groups.slice(1).flat();

    const cRes = placeCenter(crown, 0, 0, 0, 1, 2, "Chóp mũ (Crown)");
    sections.push({ x: 0, y: -cRes.h / 2 - 42, text: "Mũ hoàn chỉnh (Chóp · Thân · Vành)" });
    let curY = cRes.h / 2 + 24;

    const placeHatRow = (rowItems, roleName, z) => {
      if (!rowItems.length) return;
      const rot = horizontalAngle(rowItems[0].box);
      const tbs = rowItems.map((p, i) => ({ p, sx: i === 1 && p.copy === 1 ? -1 : 1, tb: transformPts(p.pts, rot, i === 1 && p.copy === 1 ? -1 : 1) }));
      const gap = 8;
      const totalW = tbs.reduce((s, t) => s + t.tb.w, 0) + gap * (tbs.length - 1);
      const maxH = Math.max(...tbs.map((t) => t.tb.h));
      let x = -totalW / 2;
      seams.push({ kind: "line", x1: -totalW * 0.42, y1: curY - 12, x2: totalW * 0.42, y2: curY - 12 });
      for (const it of tbs) {
        placeTopAligned(it.p, x + it.tb.w / 2, curY, rot, it.sx, z, roleName);
        x += it.tb.w + gap;
      }
      curY += maxH + 24;
    };
    placeHatRow(sideBand, "Thân mũ (Side Band)", 2);
    placeHatRow(brim, "Vành mũ (Brim)", 1);

  } else {
    // Fallback chung cho bộ rập không rõ danh mục
    const big = byArea.filter((p) => p.area >= maxArea * 0.35).slice(0, 4);
    const bigKeys = new Set(big.map((p) => p.key));
    const rem = byArea.filter((p) => !bigKeys.has(p.key));
    const wings = rem.filter((p) => p.area >= maxArea * 0.16).slice(0, 2);
    const wingKeys = new Set(wings.map((p) => p.key));
    const trims = rem.filter((p) => !wingKeys.has(p.key));

    const fPanels = big.slice(0, Math.min(2, big.length));
    const bPanels = big.slice(2, 4);
    const placeGroup = (grp, cx, lbl) => {
      if (!grp.length) return null;
      const items = grp.map((p, i) => {
        const rot = verticalAngle(p.pts, p.box, true);
        const sx = i === 1 && p.copy === 1 ? -1 : 1;
        return { p, rot, sx, tb: transformPts(p.pts, rot, sx) };
      });
      const gap = 8;
      const totalW = items.reduce((s, it) => s + it.tb.w, 0) + gap * (items.length - 1);
      let x = cx - totalW / 2, maxH = 0;
      for (const it of items) {
        const r = placeTopAligned(it.p, x + it.tb.w / 2, 0, it.rot, it.sx, 1, lbl);
        if (r.h > maxH) maxH = r.h;
        x += it.tb.w + gap;
      }
      if (items.length === 2) seams.push({ kind: "line", x1: cx, y1: 8, x2: cx, y2: maxH - 8 });
      return { cx, w: totalW, h: maxH };
    };
    const estW = fPanels.reduce((s, p) => s + Math.min(p.box.w, p.box.h), 0) || 400;
    const fInfo = placeGroup(fPanels, bPanels.length ? -(estW * 0.56 + 110) : 0, "Thân chính");
    const bInfo = placeGroup(bPanels, bPanels.length ? +(estW * 0.56 + 110) : 0, "Mặt sau");
    if (fInfo) sections.push({ x: fInfo.cx, y: -44, text: bPanels.length ? "Mặt trước" : "Bố cục ghép mảnh" });
    if (bInfo) sections.push({ x: bInfo.cx, y: -44, text: "Mặt sau" });

    if (wings.length && fInfo) {
      const r0 = verticalAngle(wings[0].pts, wings[0].box, true);
      const tb0 = transformPts(wings[0].pts, r0 + 22, 1);
      placeCenter(wings[0], fInfo.cx - fInfo.w / 2 - tb0.w * 0.38, fInfo.h * 0.28, r0 + 22, 1, 2, "Chi tiết bên trái");
      if (wings[1]) {
        const sx1 = wings[1].copy === 1 ? -1 : 1;
        placeCenter(wings[1], fInfo.cx + fInfo.w / 2 + tb0.w * 0.38, fInfo.h * 0.28, r0 + (sx1 === -1 ? 22 : -22), sx1, 2, "Chi tiết bên phải");
      }
    }
    const gSlots = fInfo ? [
      { x: fInfo.cx, y: -20, horizontal: true, role: "Viền trên" },
      { x: fInfo.cx - fInfo.w * 0.22, y: fInfo.h * 0.24, role: "Chi tiết phụ" },
      { x: fInfo.cx + fInfo.w * 0.22, y: fInfo.h * 0.24, role: "Chi tiết phụ" },
      ...(bInfo ? [{ x: bInfo.cx, y: bInfo.h * 0.22, role: "Chi tiết sau" }] : []),
    ] : [];
    placeTrims(trims, gSlots, { x: 0, y: Math.max(fInfo?.h || 420, bInfo?.h || 420) + 64 });
  }

  // Đảm bảo 100% mảnh đều có vị trí (an toàn tuyệt đối)
  const unplaced = pieces.filter((p) => !used.has(p.key));
  unplaced.forEach((p, i) => placeCenter(p, (i - unplaced.length / 2) * 140, -140, 0, 1, 4, "Chi tiết"));

  return { poses, seams, sections };
}

/** Tính hệ số tỉ lệ & dịch chuyển để vừa khít khung SVG viewBox 960x440. */
function fitToViewport(pieces, poses, sections = []) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const p of pieces) {
    const pose = poses.get(p.key);
    const tb = transformPts(p.pts, pose.rot, pose.sx);
    if (pose.x + tb.x0 < x0) x0 = pose.x + tb.x0;
    if (pose.x + tb.x1 > x1) x1 = pose.x + tb.x1;
    if (pose.y + tb.y0 < y0) y0 = pose.y + tb.y0;
    if (pose.y + tb.y1 > y1) y1 = pose.y + tb.y1;
  }
  for (const sec of sections) {
    if (sec.y - 14 < y0) y0 = sec.y - 14;
  }
  const w = Math.max(1, x1 - x0), h = Math.max(1, y1 - y0);
  const availW = VB_W - PAD.l - PAD.r;
  const availH = VB_H - PAD.t - PAD.b;
  const sc = Math.min(availW / w, availH / h);
  const ox = PAD.l + (availW - w * sc) / 2 - x0 * sc;
  const oy = PAD.t + (availH - h * sc) / 2 - y0 * sc;
  return { sc, ox, oy };
}

/* ------------------------------------------------------------------ component chính */

export function createAssemblyPanel(container) {
  injectStyles();
  container.innerHTML = "";

  const card = el("div", { class: "asm-card" });

  // Header
  const head = el("div", { class: "asm-head" });
  const titleWrap = el("div", { class: "asm-title-wrap" });
  const titleEl = el("h3", { class: "asm-title", text: "Ghép mảnh thành áo/quần thực tế" });
  const catBadge = el("span", { class: "asm-badge", hidden: "" });
  const srcBadge = el("span", { class: "asm-badge src", hidden: "" });
  titleWrap.append(titleEl, catBadge, srcBadge);

  const controls = el("div", { class: "asm-controls" });
  const sizesWrap = el("div", { class: "asm-sizes", role: "group", "aria-label": "Chọn cỡ rập" });
  const playBtn = el("button", { type: "button", class: "asm-play", text: "Ghép mảnh → Áo/Quần" });
  controls.append(sizesWrap, playBtn);
  head.append(titleWrap, controls);

  // Thanh trượt + checkbox
  const toolbar = el("div", { class: "asm-toolbar" });
  const sliderWrap = el("div", { class: "asm-slider-wrap" });
  const lblLeft = el("span", { class: "asm-slider-lbl", text: "Rập rời" });
  const slider = el("input", { type: "range", class: "asm-slider", min: "0", max: "1000", value: "0", "aria-label": "Tiến độ ghép mảnh" });
  const lblRight = el("span", { class: "asm-slider-lbl", text: "Áo/Quần" });
  const pctEl = el("span", { class: "asm-pct", text: "0%" });
  sliderWrap.append(lblLeft, slider, lblRight, pctEl);

  const checks = el("div", { class: "asm-checks" });
  const seamCk = el("input", { type: "checkbox", checked: "" });
  const seamLbl = el("label"); seamLbl.append(seamCk, document.createTextNode("Đường may"));
  const labelCk = el("input", { type: "checkbox", checked: "" });
  const labelLbl = el("label"); labelLbl.append(labelCk, document.createTextNode("Nhãn mảnh"));
  checks.append(seamLbl, labelLbl);
  toolbar.append(sliderWrap, checks);

  // Sân khấu SVG
  const stage = el("div", { class: "asm-stage" });
  const tip = el("div", { class: "asm-tip" });
  const svg = el("svg", { class: "asm-svg", viewBox: `0 0 ${VB_W} ${VB_H}`, role: "img", "aria-label": "Mô phỏng ghép mảnh rập thành trang phục" }, SVG_NS);

  // Defs: lưới cắt vải, vân dệt vải chéo nhẹ, đổ bóng mềm (ID riêng theo panel)
  const uid = `asm-${++panelSeq}`;
  const defs = el("defs", {}, SVG_NS);
  const gridPat = el("pattern", { id: `${uid}-grid`, width: "32", height: "32", patternUnits: "userSpaceOnUse" }, SVG_NS);
  gridPat.append(el("path", { d: "M 32 0 L 0 0 0 32", fill: "none", stroke: "rgba(43,63,134,0.075)", "stroke-width": "1" }, SVG_NS));
  const weavePat = el("pattern", { id: `${uid}-weave`, width: "8", height: "8", patternUnits: "userSpaceOnUse", patternTransform: "rotate(35)" }, SVG_NS);
  weavePat.append(el("line", { x1: "0", y1: "0", x2: "0", y2: "8", stroke: "rgba(20,28,58,0.08)", "stroke-width": "1.6" }, SVG_NS));
  const shadow = el("filter", { id: `${uid}-shadow`, x: "-12%", y: "-12%", width: "124%", height: "124%" }, SVG_NS);
  shadow.append(el("feDropShadow", { dx: "0", dy: "2", stdDeviation: "2.2", "flood-color": "#141C3A", "flood-opacity": "0.14" }, SVG_NS));
  defs.append(gridPat, weavePat, shadow);

  const bgRect = el("rect", { width: VB_W, height: VB_H, fill: `url(#${uid}-grid)` }, SVG_NS);
  const flatTitle = el("text", { class: "asm-sec-title", x: VB_W / 2, y: 26, text: "Mảnh rập rời (0° sợi vải)" }, SVG_NS);
  const gSections = el("g", {}, SVG_NS);
  const gPieces = el("g", { filter: `url(#${uid}-shadow)` }, SVG_NS);
  const gSeams = el("g", {}, SVG_NS);
  const gLabels = el("g", {}, SVG_NS);
  svg.append(defs, bgRect, flatTitle, gSections, gPieces, gSeams, gLabels);
  stage.append(tip, svg);

  // Thanh trạng thái chân trang
  const foot = el("div", { class: "asm-foot" });
  const footLeft = el("span", { text: "Di chuột vào từng mảnh rập để xem kích thước & diện tích." });
  const footRight = el("span");
  foot.append(footLeft, footRight);

  card.append(head, toolbar, stage, foot);
  container.append(card);

  // State nội bộ
  const state = {
    problem: null,
    meta: null,
    size: null,
    category: "generic",
    progress: 0,
    raf: 0,
    items: [], // { inst, g, lbl, flatPose, asmPose, role }
    showSeams: true,
    showLabels: true,
  };

  function cancelAnim() {
    if (state.raf) { cancelAnimationFrame(state.raf); state.raf = 0; }
  }

  function updatePlayButton() {
    playBtn.textContent = state.progress >= 0.5 ? "↺ Tách thành rập rời" : "▶ Ghép mảnh → Áo/Quần";
  }

  function renderFrame(t) {
    state.progress = Math.max(0, Math.min(1, t));
    const e = easeInOutCubic(state.progress);
    slider.value = String(Math.round(state.progress * 1000));
    pctEl.textContent = `${Math.round(state.progress * 100)}%`;
    updatePlayButton();

    for (const item of state.items) {
      const a = item.flat, b = item.asm;
      const x = lerp(a.x, b.x, e);
      const y = lerp(a.y, b.y, e);
      const rot = lerp(a.rot, b.rot, e);
      const sc = lerp(a.sc, b.sc, e);
      let sx = lerp(a.sx, b.sx, e);
      if (Math.abs(sx) < 0.03) sx = sx < 0 ? -0.03 : 0.03;
      item.g.setAttribute("transform", `translate(${x.toFixed(2)},${y.toFixed(2)}) scale(${(sx * sc).toFixed(5)},${sc.toFixed(5)}) rotate(${rot.toFixed(2)})`);
      if (item.lbl) {
        item.lbl.setAttribute("x", x.toFixed(1));
        item.lbl.setAttribute("y", y.toFixed(1));
        item.lbl.style.display = state.showLabels ? "" : "none";
      }
    }

    flatTitle.setAttribute("opacity", String(Math.max(0, 1 - e * 2.4).toFixed(3)));
    const asmAlpha = Math.max(0, Math.min(1, (e - 0.45) / 0.45));
    gSections.setAttribute("opacity", asmAlpha.toFixed(3));
    gSeams.setAttribute("opacity", state.showSeams ? asmAlpha.toFixed(3) : "0");
  }

  function animateTo(target, duration = 900) {
    cancelAnim();
    const startVal = state.progress;
    if (Math.abs(target - startVal) < 0.001) { renderFrame(target); return; }
    const t0 = performance.now();
    const tick = (now) => {
      const u = Math.min(1, (now - t0) / duration);
      renderFrame(lerp(startVal, target, u));
      if (u < 1) state.raf = requestAnimationFrame(tick);
      else state.raf = 0;
    };
    state.raf = requestAnimationFrame(tick);
  }

  function buildScene(autoAnimate) {
    cancelAnim();
    gSections.innerHTML = "";
    gPieces.innerHTML = "";
    gSeams.innerHTML = "";
    gLabels.innerHTML = "";
    state.items = [];
    tip.classList.remove("show");

    if (!state.problem || !state.size) return;
    const types = state.problem.types.filter((t) => t.size === state.size);
    if (!types.length) return;

    const pieces = expandPieces(types);
    state.category = inferCategory(types, state.meta);
    catBadge.textContent = CAT_LABELS[state.category] || "Trang Phục";
    catBadge.hidden = false;

    const flatPoses = layoutFlat(pieces);
    const flatFit = fitToViewport(pieces, flatPoses);

    const asm = layoutAssembled(pieces, state.category);
    const asmFit = fitToViewport(pieces, asm.poses, asm.sections);

    // Sắp xếp z-order để túi / cạp / cổ luôn nằm trên thân chính
    const ordered = [...pieces].sort((a, b) => (asm.poses.get(a.key).z - asm.poses.get(b.key).z) || (b.area - a.area));

    const totalAreaCm2 = pieces.reduce((s, p) => s + p.area, 0) / 100;
    footRight.innerHTML = `Cỡ <strong>${state.size}</strong> · <strong>${pieces.length}</strong> mảnh (${types.length} loại) · Tổng diện tích <strong>${(totalAreaCm2 / 10000).toFixed(3)} m²</strong>`;
    footLeft.textContent = "Di chuột vào từng mảnh rập để xem kích thước & diện tích.";

    for (const inst of ordered) {
      const fp = flatPoses.get(inst.key);
      const ap = asm.poses.get(inst.key);
      const flat = { x: flatFit.ox + fp.x * flatFit.sc, y: flatFit.oy + fp.y * flatFit.sc, rot: fp.rot, sx: fp.sx, sc: flatFit.sc };
      const asmP = { x: asmFit.ox + ap.x * asmFit.sc, y: asmFit.oy + ap.y * asmFit.sc, rot: ap.rot, sx: ap.sx, sc: asmFit.sc };

      const ptsStr = inst.pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
      const g = el("g", { class: "asm-piece" }, SVG_NS);
      // Lớp nền màu cỡ + lớp vân vải nhẹ
      const poly = el("polygon", {
        points: ptsStr,
        fill: inst.color,
        "fill-opacity": "0.84",
        stroke: "#2B3F86",
        "stroke-width": "1.35",
        "stroke-linejoin": "round",
      }, SVG_NS);
      const weave = el("polygon", {
        points: ptsStr,
        fill: `url(#${uid}-weave)`,
        stroke: "none",
        "pointer-events": "none",
      }, SVG_NS);
      g.append(poly, weave);

      const showHover = () => {
        g.classList.add("is-hot");
        const wMm = inst.box.w.toFixed(0), hMm = inst.box.h.toFixed(0);
        const areaCm2 = (inst.area / 100).toFixed(1);
        const info = `${inst.id} (${ap.role}) · Cỡ ${inst.size} · SL ×${inst.quantity} · ${wMm} × ${hMm} mm · ${areaCm2} cm²`;
        tip.textContent = info;
        tip.classList.add("show");
        footLeft.textContent = "";
        footLeft.append(
          document.createTextNode("Đang chọn: "),
          el("strong", { text: inst.id }),
          document.createTextNode(` (${ap.role}) — ${wMm}×${hMm} mm, `),
          el("strong", { text: `${areaCm2} cm²` }),
          document.createTextNode(`, SL ×${inst.quantity}`),
        );
      };
      const hideHover = () => {
        g.classList.remove("is-hot");
        tip.classList.remove("show");
      };
      g.addEventListener("pointerenter", showHover);
      g.addEventListener("pointerleave", hideHover);
      g.addEventListener("click", showHover);

      gPieces.append(g);

      // Nhãn chữ tách lớp (không bị xoay ngược khi mirror sx = -1)
      const screenMin = Math.min(inst.box.w, inst.box.h) * Math.max(flat.sc, asmP.sc);
      const lbl = screenMin >= 16 ? el("text", { class: "asm-piece-lbl", text: inst.label }, SVG_NS) : null;
      if (lbl) gLabels.append(lbl);

      state.items.push({ inst, g, lbl, flat, asm: asmP });
    }

    // Tiêu đề vùng Mặt trước / Mặt sau
    for (const sec of asm.sections) {
      const sx = asmFit.ox + sec.x * asmFit.sc;
      const sy = Math.max(22, asmFit.oy + sec.y * asmFit.sc);
      gSections.append(el("text", { class: "asm-sec-title", x: sx.toFixed(1), y: sy.toFixed(1), text: sec.text }, SVG_NS));
    }

    // Đường may nét đứt
    for (const seam of asm.seams) {
      if (seam.kind === "line") {
        gSeams.append(el("line", {
          class: "asm-seam",
          x1: (asmFit.ox + seam.x1 * asmFit.sc).toFixed(1),
          y1: (asmFit.oy + seam.y1 * asmFit.sc).toFixed(1),
          x2: (asmFit.ox + seam.x2 * asmFit.sc).toFixed(1),
          y2: (asmFit.oy + seam.y2 * asmFit.sc).toFixed(1),
        }, SVG_NS));
      } else if (seam.kind === "box") {
        gSeams.append(el("rect", {
          class: "asm-seam-stitch",
          x: (asmFit.ox + seam.x * asmFit.sc - 2).toFixed(1),
          y: (asmFit.oy + seam.y * asmFit.sc - 2).toFixed(1),
          width: Math.max(4, seam.w * asmFit.sc + 4).toFixed(1),
          height: Math.max(4, seam.h * asmFit.sc + 4).toFixed(1),
          rx: "3",
        }, SVG_NS));
      }
    }

    if (autoAnimate) {
      renderFrame(0);
      animateTo(1, 900);
    } else {
      renderFrame(state.progress);
    }
  }

  function renderSizeButtons() {
    sizesWrap.innerHTML = "";
    if (!state.problem) return;
    for (const sz of state.problem.sizes) {
      const btn = el("button", {
        type: "button",
        class: "asm-size-btn",
        text: sz,
        "aria-pressed": String(sz === state.size),
      });
      btn.addEventListener("click", () => {
        if (state.size === sz) return;
        state.size = sz;
        renderSizeButtons();
        buildScene(false);
      });
      sizesWrap.append(btn);
    }
  }

  // Sự kiện điều khiển
  playBtn.addEventListener("click", () => {
    animateTo(state.progress >= 0.5 ? 0 : 1, 900);
  });
  slider.addEventListener("input", () => {
    cancelAnim();
    renderFrame(Number(slider.value) / 1000);
  });
  seamCk.addEventListener("change", () => {
    state.showSeams = seamCk.checked;
    renderFrame(state.progress);
  });
  labelCk.addEventListener("change", () => {
    state.showLabels = labelCk.checked;
    renderFrame(state.progress);
  });

  function setProblem(problem, meta = null) {
    cancelAnim();
    state.problem = problem || null;
    state.meta = meta || null;
    if (!problem || !problem.sizes?.length) {
      titleEl.textContent = "Bộ rập hiện tại";
      catBadge.hidden = true;
      srcBadge.hidden = true;
      sizesWrap.innerHTML = "";
      gSections.innerHTML = "";
      gPieces.innerHTML = "";
      gSeams.innerHTML = "";
      gLabels.innerHTML = "";
      footRight.textContent = "";
      return;
    }

    titleEl.textContent = meta?.label_vi || "Bộ rập hiện tại";
    if (meta?.source_img_idx != null) {
      srcBadge.textContent = `Ảnh thật #${String(meta.source_img_idx).padStart(2, "0")}`;
      srcBadge.title = meta.source_cad_file || "";
      srcBadge.hidden = false;
    } else {
      srcBadge.hidden = true;
    }

    state.size = problem.sizes.includes("M") ? "M" : problem.sizes[0];
    renderSizeButtons();
    buildScene(true);
  }

  return { setProblem };
}
