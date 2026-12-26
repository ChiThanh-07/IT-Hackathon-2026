// Hình SVG của sơ đồ, bảng tám chỉ tiêu và báo cáo Cutting Plan dạng một tệp HTML tự chứa.

import { MODES, SIZES, SIZE_COLORS, markerLength, outline } from "./plan.js";

export const vi = (value, digits = 0) => value.toLocaleString("vi-VN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const metres = (mm, digits = 3) => vi(mm / 1000, digits);
export const percent = (ratio) => `${vi(ratio * 100, 2)}%`;
export const escape = (text) => String(text).replace(/[&<>"']/g, (char) => `&#${char.charCodeAt(0)};`);

/** Gộp các bàn cùng số lớp: [80, 80, 20] → "2 × 80 + 20". */
export const spreadText = (spreads) => [...new Set(spreads)].map((layers) => {
  const times = spreads.filter((item) => item === layers).length;
  return times > 1 ? `${times} × ${layers}` : `${layers}`;
}).join(" + ");

export const ratioText = (counts) => SIZES.filter((size) => counts[size]).map((size) => `${counts[size]}${size}`).join(" + ");

export function pieceSvg(type) {
  const { x0, y1, w, h } = type.box, pad = Math.max(w, h) * 0.05;
  const points = type.points.map(([x, y]) => `${(x - x0).toFixed(1)},${(y1 - y).toFixed(1)}`).join(" ");
  return `<svg viewBox="${-pad} ${-pad} ${w + 2 * pad} ${h + 2 * pad}" aria-hidden="true"><polygon points="${points}" fill="${type.color}" stroke="#141C3A" stroke-width="1.5" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>`;
}

/** Sơ đồ nhìn từ trên, gốc ở góc dưới trái như đề. `labels` in mã chi tiết và mũi tên chỉ chiều. */
export function markerSvg(problem, marker, { labels = false } = {}) {
  const { W } = problem, length = Math.max(1, markerLength(problem, marker.placed));
  const shapes = marker.placed.map((piece) => {
    const type = problem.types[piece.type];
    const points = outline(problem, piece).map(([x, y]) => `${x.toFixed(1)},${(W - y).toFixed(1)}`).join(" ");
    let label = "";
    if (labels) {
      const sign = piece.turned ? -1 : 1, x = piece.x + sign * type.core[0], y = W - piece.y - sign * type.core[1];
      const upright = type.box.h > type.box.w * 1.25;
      const size = Math.max(9, Math.min(30, (upright ? type.box.h : type.box.w) / 8, (upright ? type.box.w : type.box.h) / 2.5));
      label = `<text transform="translate(${x.toFixed(1)} ${y.toFixed(1)})${upright ? " rotate(-90)" : ""}" font-size="${size.toFixed(1)}">${escape(type.id)} ${type.size}${piece.set} ${piece.turned ? "180°" : "0°"}</text>`;
    }
    return `<polygon points="${points}" fill="${type.color}"/>${label}`;
  }).join("");
  return `<svg viewBox="0 0 ${length.toFixed(1)} ${W}" role="img" aria-label="Hình sơ đồ ${marker.id}"><rect width="${length.toFixed(1)}" height="${W}" fill="#fff"/>` +
    `<g stroke="#141C3A" stroke-width="1" vector-effect="non-scaling-stroke" stroke-linejoin="round">${shapes}</g>` +
    `<rect width="${length.toFixed(1)}" height="${W}" fill="none" stroke="#141C3A" stroke-width="4"/></svg>`;
}

/** Tám chỉ tiêu ở mục 3.2 của đề: [tên, đơn vị, giá trị]. */
export function indicators(report, seconds) {
  const each = (value) => report.rows.map((row) => `Sơ đồ ${row.id}: ${value(row)}`).join(" · ");
  return [
    ["Số lượng sơ đồ", "Sơ đồ", vi(report.rows.length)],
    ["Số bàn trải", "Bàn", vi(report.spreads)],
    ["Chiều dài từng sơ đồ", "m", each((row) => metres(row.length))],
    ["Hiệu suất giác sơ đồ", "%", each((row) => vi(row.efficiency * 100, 2))],
    ["Tổng lượng vải sử dụng", "m", metres(report.fabric)],
    ["Định mức bình quân và từng cỡ", "m/sản phẩm", [`Bình quân: ${metres(report.average)}`, ...Object.entries(report.bySize).map(([size, value]) => `${size}: ${metres(value)}`)].join(" · ")],
    ["Lượng vải thừa", "m", metres(report.waste)],
    ["Thời gian xử lý", "Phút", seconds == null ? "Không có trong tệp kết quả" : `${vi(seconds / 60, 3)} (${vi(seconds, 1)} giây)`],
  ];
}

const row = (cells, tag = "td") => `<tr>${cells.map((cell) => `<${tag}>${cell}</${tag}>`).join("")}</tr>`;

export const indicatorRows = (report, seconds) => `<thead>${row(["", "Chỉ tiêu", "Đơn vị", "Giá trị"], "th")}</thead><tbody>${
  indicators(report, seconds).map((cells, i) => row([i + 1, ...cells])).join("")}</tbody>`;

/** Bảng số bộ, số lớp của từng sơ đồ; `wholeOrder` thêm hàng cuối đối chiếu đơn hàng. */
export function cutRows(problem, report, wholeOrder) {
  return `<thead>${row(["Sơ đồ", ...SIZES, "Bàn trải (lớp)", "Tổng lớp", "Dài (m)", "Hiệu suất"], "th")}</thead><tbody>${
    report.rows.map((item) => row([item.id, ...SIZES.map((size) => item.counts[size]), spreadText(item.spreads), vi(item.layers), metres(item.length), percent(item.efficiency)])).join("")
  }${wholeOrder ? row(["<b>Cắt được / đơn hàng</b>", ...SIZES.map((size) => `<b>${report.made[size]} / ${problem.order[size] ?? 0}</b>`), "", "", "", ""]) : ""}</tbody>`;
}

/** Báo cáo Cutting Plan, mở được ngoại tuyến và in ra PDF từ trình duyệt. */
export function reportHtml({ name, problem, plan, settings, seconds, proposed, plans, wholeOrder }) {
  const { report, markers } = plan;
  const limit = (key, unit) => (settings[key] ? `${vi(settings[key])} ${unit} (người dùng nhập)` : `${vi(proposed[key])} ${unit} (phần mềm đề xuất)`);
  return `<!DOCTYPE html><html lang="vi"><meta charset="utf-8"><title>Cutting Plan ${escape(name)}</title><style>
body{font:15px/1.5 system-ui,sans-serif;color:#141C3A;max-width:1100px;margin:32px auto;padding:0 20px}h1{font-size:28px}h2{font-size:20px;margin:30px 0 8px}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{padding:7px 9px;border:1px solid #C5CCDB;text-align:left}th{background:#E4EAF3}
svg{display:block;width:100%;height:auto;max-height:420px}text{font-family:system-ui,sans-serif;text-anchor:middle;dominant-baseline:middle;stroke:none;fill:#141C3A}
figure{margin:0 0 26px;break-inside:avoid}figcaption{margin-bottom:6px}.bad{color:#9B2C20;font-weight:700}.key i{display:inline-block;width:12px;height:12px;margin:0 5px 0 14px;border:1px solid}
button{padding:9px 18px;border:0;border-radius:99px;background:#141C3A;color:#fff;font:inherit;cursor:pointer}@media print{button{display:none}body{margin:0;max-width:none}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
</style><button onclick="print()">In hoặc lưu PDF</button>
<h1>Kế hoạch cắt ${escape(name)}</h1>
<p>${vi(report.products)} sản phẩm, khổ vải ${vi(problem.W)} mm. Chiều hướng: ${MODES[settings.mode]}. Phương án: ${escape(plan.name)}.</p>
<p>${report.valid ? `Đạt các điều kiện ở mục 6 của đề${wholeOrder ? "" : ", chưa xét đơn hàng"}.` : `<span class="bad">Chưa hợp lệ:</span> ${report.errors.map(escape).join(" ")}`}</p>
<p>Số lớp tối đa: ${limit("maxLayers", "lớp")}. Số bộ tối đa: ${limit("maxSets", "bộ")}. Bàn cắt: ${limit("tableLength", "mm")}.</p>
<h2>Bảng chỉ tiêu</h2><p>Hiệu suất sử dụng vải toàn đơn: <b>${percent(report.efficiency)}</b></p><table>${indicatorRows(report, seconds)}</table>
<h2>Các sơ đồ</h2><table>${cutRows(problem, report, wholeOrder)}</table>
${plans.length > 1 ? `<h2>So sánh phương án</h2><table>${row(["Phương án", "Sơ đồ", "Bàn trải", "Tổng vải (m)", "Hiệu suất", "Kiểm tra"], "th")}${
    plans.map((item) => row([escape(item.name) + (item === plan ? " (đang dùng)" : ""), item.report.rows.length, item.report.spreads, metres(item.report.fabric), percent(item.report.efficiency), item.report.valid ? "Hợp lệ" : "Chưa hợp lệ"])).join("")}</table>` : ""}
<h2>Hình sơ đồ</h2><p class="key">Mỗi nhãn gồm mã chi tiết, cỡ kèm số thứ tự bộ, góc xoay.${problem.sizes.map((size) => `<i style="background:${SIZE_COLORS[size]}"></i>${size}`).join("")}</p>
${markers.map((marker, i) => `<figure><figcaption><b>Sơ đồ ${marker.id}</b>: ${ratioText(report.rows[i].counts)}, ${spreadText(marker.spreads)} lớp, dài ${metres(report.rows[i].length)} m, hiệu suất ${percent(report.rows[i].efficiency)}</figcaption>${markerSvg(problem, marker, { labels: true })}</figure>`).join("")}
</html>`;
}
