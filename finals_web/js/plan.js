// Luật của đề chung kết: đọc đầu vào, đổi qua lại JSON kết quả, kiểm tra hợp lệ và tính chỉ tiêu.
// Tệp này không đụng tới giao diện, nên chạy được trong trang, trong worker và trong Node.
//
// Chi tiết đã đặt có dạng { type, set, turned, x, y, locked }:
//   turned = false: đỉnh vải = (x + px, y + py);  turned = true (180°): đỉnh vải = (x − px, y − py).

export const SIZES = ["S", "M", "L", "XL"];
export const SIZE_COLORS = { S: "#F08A7B", M: "#8FB3E8", L: "#7CC6B5", XL: "#B7A2E3" };
export const MODES = { one: "Tất cả 1 chiều", set: "Mỗi bộ 1 chiều", free: "Tự do (xoay 180°)" };
export const TOLERANCE = 0.01;  // mm, mục 6 của đề

const sum = (values) => values.reduce((total, value) => total + value, 0);
const isPoint = (point) => Array.isArray(point) && point.length === 2 && point.every(Number.isFinite);

export function bounds(points) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of points) {
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  return { x0, y0, x1, y1, w: x1 - x0, h: y1 - y0, cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
}

function polygonArea(points) {
  return Math.abs(sum(points.map(([x, y], i) => {
    const [u, v] = points[(i + 1) % points.length];
    return x * v - u * y;
  }))) / 2;
}

/* ------------------------------------------------------------------ đầu vào */

/** Kiểm tra JSON đề và trả { W, order, sizes, types }. Báo lỗi bằng câu người dùng đọc được. */
export function readProblem(data) {
  const fail = (message) => { throw new Error(message); };
  if (!data || typeof data !== "object" || Array.isArray(data)) fail("Đầu vào phải là một đối tượng JSON.");
  if (!(Number.isFinite(data.W) && data.W > 0)) fail("Thiếu khổ vải W, hoặc W không phải số dương.");
  if (!data.order || typeof data.order !== "object") fail("Thiếu đơn hàng `order`.");
  if (!Array.isArray(data.pieces) || !data.pieces.length) fail("Thiếu danh sách chi tiết `pieces`.");
  for (const [size, count] of Object.entries(data.order)) {
    if (!SIZES.includes(size)) fail(`Đơn hàng có cỡ lạ: ${size}. Đề chỉ dùng S, M, L, XL.`);
    if (!Number.isInteger(count) || count < 0) fail(`Số lượng cỡ ${size} phải là số nguyên không âm.`);
  }
  const seen = new Set();
  const types = data.pieces.map((piece, index) => {
    const name = `Chi tiết ${piece?.id ?? `thứ ${index + 1}`} cỡ ${piece?.size ?? "?"}`;
    if (typeof piece?.id !== "string" || !piece.id) fail(`${name}: thiếu id.`);
    if (!SIZES.includes(piece.size)) fail(`${name}: cỡ phải là S, M, L hoặc XL.`);
    if (!Number.isInteger(piece.quantity) || piece.quantity < 1) fail(`${name}: quantity phải là số nguyên dương.`);
    if (!Array.isArray(piece.vertices) || piece.vertices.length < 3 || !piece.vertices.every(isPoint)) fail(`${name}: vertices phải có ít nhất 3 đỉnh [x, y].`);
    const key = JSON.stringify([piece.size, piece.id]);
    if (seen.has(key)) fail(`${name}: bị khai báo hai lần.`);
    seen.add(key);
    const points = piece.vertices, box = bounds(points), area = polygonArea(points);
    if (!(area > 0)) fail(`${name}: diện tích bằng 0.`);
    if (box.h > data.W + TOLERANCE) fail(`${name}: cao ${box.h.toFixed(1)} mm, lớn hơn khổ vải.`);
    return { index, id: piece.id, size: piece.size, quantity: piece.quantity, points, box, area, core: interiorPoint(points, box), color: SIZE_COLORS[piece.size] };
  });
  const sizes = SIZES.filter((size) => data.order[size] > 0);
  if (!sizes.length) fail("Đơn hàng không có sản phẩm nào.");
  for (const size of sizes) if (!types.some((type) => type.size === size)) fail(`Đơn hàng có cỡ ${size} nhưng không có chi tiết cỡ ${size}.`);
  return { W: data.W, order: data.order, sizes, types };
}

/** Một điểm chắc chắn nằm trong đa giác: giữa đoạn trong dài nhất của vài đường ngang. */
function interiorPoint(points, box) {
  let best = { width: -1, point: points[0] };
  for (const part of [0.5, 0.31, 0.69, 0.13, 0.87]) {
    const y = box.y0 + box.h * part;
    const cuts = points.flatMap(([x0, y0], i) => {
      const [x1, y1] = points[(i + 1) % points.length];
      return y0 > y !== y1 > y ? [x0 + ((x1 - x0) * (y - y0)) / (y1 - y0)] : [];
    }).sort((a, b) => a - b);
    for (let i = 0; i + 1 < cuts.length; i += 2) {
      const width = cuts[i + 1] - cuts[i];
      if (width > best.width) best = { width, point: [(cuts[i] + cuts[i + 1]) / 2, y] };
    }
  }
  return best.point;
}

/* ------------------------------------------------------------------ hình học */

export const at = (piece, [x, y]) => (piece.turned ? [piece.x - x, piece.y - y] : [piece.x + x, piece.y + y]);
export const outline = (problem, piece) => problem.types[piece.type].points.map((point) => at(piece, point));

export function placedBox(problem, piece) {
  const { x0, y0, x1, y1 } = problem.types[piece.type].box;
  return piece.turned
    ? { x0: piece.x - x1, y0: piece.y - y1, x1: piece.x - x0, y1: piece.y - y0 }
    : { x0: piece.x + x0, y0: piece.y + y0, x1: piece.x + x1, y1: piece.y + y1 };
}

/** Dài sơ đồ: từ x = 0 tới điểm xa nhất của các chi tiết. */
export const markerLength = (problem, placed) => Math.max(0, ...placed.map((piece) => placedBox(problem, piece).x1));

/** Điểm nằm trong đa giác và cách đường viền hơn dung sai. */
function deepInside([x, y], polygon) {
  let hit = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [x0, y0] = polygon[j], [x1, y1] = polygon[i];
    if (y0 > y !== y1 > y && x < ((x1 - x0) * (y - y0)) / (y1 - y0) + x0) hit = !hit;
  }
  if (!hit) return false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [x0, y0] = polygon[j], dx = polygon[i][0] - x0, dy = polygon[i][1] - y0;
    const t = Math.max(0, Math.min(1, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy || 1)));
    if (Math.hypot(x - x0 - t * dx, y - y0 - t * dy) <= TOLERANCE) return false;
  }
  return true;
}

/** Có đoạn nào của `a` đi sâu vào trong `b` không. Mỗi cạnh được chia tại các giao điểm rồi thử giữa từng đoạn. */
function enters(a, b, window) {
  for (let i = 0; i < a.length; i++) {
    const p = a[i], q = a[(i + 1) % a.length];
    if (Math.max(p[0], q[0]) < window.x0 || Math.min(p[0], q[0]) > window.x1 ||
      Math.max(p[1], q[1]) < window.y0 || Math.min(p[1], q[1]) > window.y1) continue;
    if (deepInside(p, b)) return true;
    const rx = q[0] - p[0], ry = q[1] - p[1], cuts = [0, 1];
    for (let j = 0; j < b.length; j++) {
      const u = b[j], v = b[(j + 1) % b.length], sx = v[0] - u[0], sy = v[1] - u[1];
      const cross = rx * sy - ry * sx;
      if (Math.abs(cross) < 1e-12) continue;
      const t = ((u[0] - p[0]) * sy - (u[1] - p[1]) * sx) / cross;
      const s = ((u[0] - p[0]) * ry - (u[1] - p[1]) * rx) / cross;
      if (t > 0 && t < 1 && s >= 0 && s <= 1) cuts.push(t);
    }
    cuts.sort((x, y) => x - y);
    for (let k = 1; k < cuts.length; k++) {
      const t = (cuts[k - 1] + cuts[k]) / 2;
      if (deepInside([p[0] + t * rx, p[1] + t * ry], b)) return true;
    }
  }
  return false;
}

/** Hai chi tiết đã đặt có chồng nhau quá 0,01 mm không. Chạm nhau thì được. */
export function overlaps(problem, first, second) {
  const a = placedBox(problem, first), b = placedBox(problem, second);
  const window = { x0: Math.max(a.x0, b.x0), y0: Math.max(a.y0, b.y0), x1: Math.min(a.x1, b.x1), y1: Math.min(a.y1, b.y1) };
  if (window.x1 - window.x0 <= TOLERANCE || window.y1 - window.y0 <= TOLERANCE) return false;
  const p = outline(problem, first), q = outline(problem, second);
  return deepInside(at(first, problem.types[first.type].core), q) || deepInside(at(second, problem.types[second.type].core), p) ||
    enters(p, q, window) || enters(q, p, window);
}

/** Mọi cặp chồng nhau trong một sơ đồ, dạng cặp chỉ số. */
export function overlappingPairs(problem, placed) {
  const order = placed.map((piece, i) => ({ i, box: placedBox(problem, piece) })).sort((a, b) => a.box.x0 - b.box.x0);
  const pairs = [];
  order.forEach(({ i, box }, k) => {
    for (let next = k + 1; next < order.length && order[next].box.x0 < box.x1 - TOLERANCE; next++) {
      if (overlaps(problem, placed[i], placed[order[next].i])) pairs.push([i, order[next].i]);
    }
  });
  return pairs;
}

/* ------------------------------------------------------------------ đủ bộ */

/** Chi tiết còn thiếu của từng bộ: [{ set, size, type, count }]. `count` âm là thừa. */
export function missingPieces(problem, marker) {
  const have = new Map();
  for (const piece of marker.placed) {
    const key = `${piece.set}/${piece.type}`;
    have.set(key, (have.get(key) ?? 0) + 1);
  }
  return marker.sets.flatMap(({ id, size }) => problem.types.filter((type) => type.size === size)
    .map((type) => ({ set: id, size, type: type.index, count: type.quantity - (have.get(`${id}/${type.index}`) ?? 0) }))
    .filter(({ count }) => count));
}

export const countSizes = (sets) => Object.fromEntries(SIZES.map((size) => [size, sets.filter((set) => set.size === size).length]));

/* ------------------------------------------------------------------ JSON kết quả */

const round = (value) => Number(value.toFixed(6));

/** Đổi các sơ đồ sang đúng định dạng mục 3.2 của đề. */
export function toResult(problem, markers) {
  return {
    markers: markers.map(({ id, spreads }) => ({ marker_id: id, spreads })),
    placements: markers.flatMap((marker) => marker.placed.map((piece) => ({
      marker_id: marker.id, set_id: piece.set, size: problem.types[piece.type].size, piece_id: problem.types[piece.type].id,
      vertices: outline(problem, piece).map((point) => point.map(round)),
    }))),
  };
}

/** Khớp các đỉnh kết quả với rập gốc ở 0° hoặc 180°; null khi sai hình, sai góc hoặc bị lật. */
function fit(type, vertices) {
  const n = type.points.length;
  if (vertices.length !== n) return null;
  const mean = (points, axis) => sum(points.map((point) => point[axis])) / n;
  for (const turned of [false, true]) {
    const sign = turned ? -1 : 1;
    const x = mean(vertices, 0) - sign * mean(type.points, 0), y = mean(vertices, 1) - sign * mean(type.points, 1);
    if (type.points.every(([px, py], i) => Math.hypot(x + sign * px - vertices[i][0], y + sign * py - vertices[i][1]) <= TOLERANCE)) return { turned, x, y };
  }
  return null;
}

/** Đọc JSON kết quả thành các sơ đồ. Mục không đọc được nằm trong `errors`. */
export function fromResult(problem, result) {
  if (!Array.isArray(result?.markers) || !Array.isArray(result?.placements)) throw new Error("Kết quả phải có hai danh sách `markers` và `placements`.");
  const errors = [], markers = new Map();
  for (const item of result.markers) {
    const id = item?.marker_id;
    if (!Number.isInteger(id)) { errors.push("Có sơ đồ thiếu marker_id nguyên."); continue; }
    if (markers.has(id)) { errors.push(`Sơ đồ ${id} bị khai báo hai lần.`); continue; }
    const spreads = Array.isArray(item.spreads) ? item.spreads : [];
    if (!spreads.length || !spreads.every((layers) => Number.isInteger(layers) && layers > 0)) errors.push(`Sơ đồ ${id}: spreads phải gồm các số lớp nguyên dương.`);
    markers.set(id, { id, spreads: spreads.filter((layers) => Number.isInteger(layers) && layers > 0), sets: [], placed: [] });
  }
  const types = new Map(problem.types.map((type) => [JSON.stringify([type.size, type.id]), type]));
  result.placements.forEach((item, index) => {
    const label = `Mục placements thứ ${index + 1} (${item?.piece_id} cỡ ${item?.size})`;
    const marker = markers.get(item?.marker_id), type = types.get(JSON.stringify([item?.size, item?.piece_id]));
    if (!marker) return errors.push(`${label}: không có sơ đồ ${item?.marker_id}.`);
    if (!type) return errors.push(`${label}: không có chi tiết này trong rập.`);
    if (!Number.isInteger(item.set_id)) return errors.push(`${label}: set_id phải là số nguyên.`);
    const set = marker.sets.find(({ id }) => id === item.set_id);
    if (!set) marker.sets.push({ id: item.set_id, size: type.size });
    else if (set.size !== type.size) return errors.push(`Sơ đồ ${marker.id}, bộ ${item.set_id}: lẫn cỡ ${set.size} và ${type.size}.`);
    const pose = Array.isArray(item.vertices) && item.vertices.every(isPoint) ? fit(type, item.vertices) : null;
    if (!pose) return errors.push(`${label}: sai hình, bị lật, hoặc góc khác 0° và 180°.`);
    marker.placed.push({ type: type.index, set: item.set_id, locked: false, ...pose });
  });
  return { markers: [...markers.values()], errors };
}

/* ------------------------------------------------------------------ kiểm tra và chỉ tiêu */

/**
 * Kiểm tra các điều kiện ở mục 6 và tính các chỉ tiêu ở mục 3.2.
 * settings: { mode, maxLayers, maxSets, tableLength } (null là không nhập).
 * `wholeOrder = false` khi chỉ giác một sơ đồ theo tỷ lệ cỡ, lúc đó không so với đơn hàng.
 * Độ dài trong báo cáo tính bằng mm, tỷ lệ từ 0 đến 1.
 */
export function check(problem, markers, settings, { wholeOrder = true, errors: known = [] } = {}) {
  const errors = [...known];
  const rows = markers.map((marker) => {
    const { id, placed, sets, spreads } = marker, name = `Sơ đồ ${id}`;
    const length = markerLength(problem, placed);
    const areas = Object.fromEntries(SIZES.map((size) => [size, 0]));
    let outside = 0, turned = 0;
    for (const piece of placed) {
      const type = problem.types[piece.type], box = placedBox(problem, piece);
      areas[type.size] += type.area;
      if (box.x0 < -TOLERANCE || box.y0 < -TOLERANCE || box.y1 > problem.W + TOLERANCE) outside++;
      if (piece.turned) turned++;
    }
    const pairs = overlappingPairs(problem, placed), missing = missingPieces(problem, marker);
    if (!placed.length) errors.push(`${name}: chưa có chi tiết nào.`);
    if (outside) errors.push(`${name}: ${outside} chi tiết nằm ngoài khổ vải.`);
    if (pairs.length) errors.push(`${name}: ${pairs.length} cặp chi tiết chồng nhau.`);
    for (const set of sets) {
      const lack = missing.filter((item) => item.set === set.id);
      if (lack.length) {
        const list = (sign) => lack.filter((item) => item.count * sign > 0).map((item) => `${Math.abs(item.count)} ${problem.types[item.type].id}`).join(", ");
        errors.push(`${name}, bộ ${set.id} cỡ ${set.size}: ${[list(1) && `thiếu ${list(1)}`, list(-1) && `thừa ${list(-1)}`].filter(Boolean).join("; ")}.`);
      }
      if (settings.mode === "set" && new Set(placed.filter((piece) => piece.set === set.id).map((piece) => piece.turned)).size > 1) {
        errors.push(`${name}, bộ ${set.id}: các chi tiết khác chiều nhau.`);
      }
    }
    if (settings.mode === "one" && turned) errors.push(`${name}: ${turned} chi tiết bị xoay 180° trong chế độ tất cả 1 chiều.`);
    if (settings.maxSets && sets.length > settings.maxSets) errors.push(`${name}: ${sets.length} bộ, quá giới hạn ${settings.maxSets}.`);
    if (settings.tableLength && length > settings.tableLength + TOLERANCE) errors.push(`${name}: dài ${length.toFixed(1)} mm, quá bàn cắt ${settings.tableLength} mm.`);
    if (settings.maxLayers && spreads.some((layers) => layers > settings.maxLayers)) errors.push(`${name}: có bàn trải quá ${settings.maxLayers} lớp.`);
    const area = sum(Object.values(areas)), layers = sum(spreads);
    return { id, length, area, areas, layers, spreads, counts: countSizes(sets), sets: sets.length, efficiency: length ? area / (length * problem.W) : 0, pairs, missing };
  });

  const made = Object.fromEntries(SIZES.map((size) => [size, sum(rows.map((row) => row.counts[size] * row.layers))]));
  if (wholeOrder) {
    for (const size of SIZES) {
      const want = problem.order[size] ?? 0;
      if (made[size] !== want) errors.push(`Cỡ ${size}: cắt được ${made[size]}, đơn hàng cần ${want}.`);
    }
  }
  const fabric = sum(rows.map((row) => row.length * row.layers)), used = sum(rows.map((row) => row.area * row.layers));
  const products = sum(Object.values(made));
  const bySize = Object.fromEntries(SIZES.filter((size) => made[size]).map((size) =>
    [size, sum(rows.map((row) => (row.area ? (row.length * row.layers * row.areas[size]) / row.area : 0))) / made[size]]));
  return {
    valid: !errors.length, errors, rows, made, products, fabric, bySize,
    spreads: sum(rows.map((row) => row.spreads.length)),
    efficiency: fabric ? used / (fabric * problem.W) : 0,
    average: products ? fabric / products : 0,
    waste: fabric - used / problem.W,
  };
}
