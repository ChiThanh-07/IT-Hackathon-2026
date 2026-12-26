import { createAssemblyPanel } from "./assembly.js";
import { SIZES, SIZE_COLORS, check, fromResult, missingPieces, overlappingPairs, placedBox, readProblem, toResult } from "./plan.js";
import { cutRows, indicatorRows, markerSvg, metres, percent, pieceSvg, ratioText, reportHtml, spreadText, vi } from "./report.js";
import { proposedLimits, setsFrom, suggestCounts } from "./solver.js";
import { Table } from "./table.js";

const SAMPLES = ["228", "232161", "282626", "44720", "54304", "9968", "IN51", "PPJ-QJM-002-100CT", "V3207-BLUE", "Z80252"];
const BTC_W1390 = new Set(["9968"]);
const LIMITS = { maxLayers: "Số lớp tối đa", maxSets: "Số bộ mỗi sơ đồ", tableLength: "Chiều dài bàn cắt" };

const $ = (id) => document.getElementById(id);
const sum = (values) => values.reduce((total, value) => total + value, 0);
const fold = (text) => String(text ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/gi, "d").toLowerCase();

// run = { settings, plans: [{ name, markers, report }], plan, seconds, wholeOrder }; marker.history giữ các bước để hoàn tác.
const state = { name: "", meta: null, sampleValue: "", input: null, problem: null, angles: {}, size: "S", run: null, marker: null, editing: false, job: null };
let manifest = [];
let sampleFilter = "all";
const assembly = createAssemblyPanel($("assemblySection"));
let table = null;
try {
  table = new Table($("canvas"));
} catch (error) {
  console.warn(error);
  $("canvas").hidden = true;
  $("flat").hidden = false;
}

function element(tag, text, attributes = {}) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

function showError(id, message = "") {
  $(id).textContent = message;
  $(id).hidden = !message;
}

async function guarded(errorId, action) {
  showError(errorId);
  try {
    await action();
  } catch (error) {
    showError(errorId, error.message);
  }
}

const setStatus = (text) => { $("status").textContent = text; };
const typeOf = (piece) => state.problem.types[piece.type];

/* ------------------------------------------------------------------ đầu vào */

function parseJson(text) {
  try {
    return JSON.parse(text.replace(/^\uFEFF/, ""));
  } catch {
    throw new Error("Tệp này không phải JSON hợp lệ.");
  }
}

function syncSampleSelect() {
  const select = $("sample");
  select.value = [...select.options].some((option) => option.value === state.sampleValue) ? state.sampleValue : "";
}

function renderSampleSelect() {
  const query = fold($("sampleSearch").value.trim());
  const groups = [];

  const btcItems = SAMPLES.filter((name) => {
    if (sampleFilter === "fg") return false;
    if (sampleFilter === "w1390" && !BTC_W1390.has(name)) return false;
    return !query || fold(name).includes(query);
  });
  if (btcItems.length) {
    const group = element("optgroup", undefined, { label: "10 bộ mẫu của BTC" });
    group.append(...btcItems.map((name) => element("option", name, { value: name })));
    groups.push(group);
  }

  const fgItems = manifest.filter((entry) => {
    if (sampleFilter === "btc") return false;
    if (sampleFilter === "w1390" && entry.W !== 1390) return false;
    if (!query) return true;
    const hay = `#${String(entry.idx).padStart(3, "0")} ${entry.label_vi} ${entry.category} ${entry.stem} W${entry.W} ${entry.archetype ?? ""}`;
    return fold(hay).includes(query);
  });
  if (fgItems.length) {
    const group = element("optgroup", undefined, { label: "100 bộ rập thật — FinalGarment-100 (28 ảnh thật)" });
    group.append(...fgItems.map((entry) => {
      const code = String(entry.idx).padStart(3, "0");
      const label = `#${code} ${entry.label_vi} — W${entry.W} (${vi(entry.total_order)} SP)`;
      return element("option", label, { value: `fg:${entry.stem}` });
    }));
    groups.push(group);
  }

  if (!groups.length) {
    const empty = element("option", "Không tìm thấy mã hàng phù hợp", { value: "" });
    empty.disabled = true;
    groups.push(empty);
  }
  $("sample").replaceChildren(...groups);
  syncSampleSelect();
}

function useInput(input, name, meta = null) {
  const problem = readProblem(input);
  stopJob();
  setEditing(false);
  const resolvedMeta = meta ?? manifest.find((entry) => entry.stem === name) ?? null;
  const sampleValue = resolvedMeta ? `fg:${resolvedMeta.stem}` : SAMPLES.includes(name) ? name : "";
  Object.assign(state, { input, problem, name, meta: resolvedMeta, sampleValue, angles: {}, size: problem.sizes[0], run: null, marker: null });
  syncSampleSelect();
  const { types, order, sizes } = problem;
  const ids = new Set(types.map((type) => type.id));
  $("facts").replaceChildren(...[["Khổ vải", `${vi(problem.W)} mm`], ["Chi tiết mỗi bộ", `${sum(types.filter((type) => type.size === sizes[0]).map((type) => type.quantity))} (${ids.size} loại)`]]
    .flatMap(([term, value]) => [element("dt", term), element("dd", value)]));
  $("order").innerHTML = `<tr><th>Cỡ</th>${sizes.map((size) => `<th>${dot(size)}${size}</th>`).join("")}<th>Tổng</th></tr>` +
    `<tr><th>Số lượng</th>${sizes.map((size) => `<td>${vi(order[size])}</td>`).join("")}<td>${vi(sum(sizes.map((size) => order[size])))}</td></tr>`;
  $("legend").innerHTML = sizes.map((size) => `<li>${dot(size)}${size}</li>`).join("");
  $("ratio").replaceChildren(...SIZES.map((size) => {
    const label = element("label", size), field = element("input", undefined, { type: "number", min: 0, step: 1, value: sizes.includes(size) ? 1 : 0, id: `ratio${size}` });
    field.disabled = !types.some((type) => type.size === size);
    label.append(field);
    return label;
  }));
  $("pieceSizes").replaceChildren(...sizes.map((size) => {
    const label = element("label", size), radio = element("input", undefined, { type: "radio", name: "pieceSize", value: size });
    radio.checked = size === state.size;
    label.prepend(radio);
    return label;
  }));
  for (const id of ["solveError", "ratioError", "resultError"]) showError(id);
  renderTypes();
  assembly?.setProblem(problem, resolvedMeta);
  table?.setProblem(problem, types.map((type) => type.quantity * 2));
  $("flat").replaceChildren();
  setStatus(`${resolvedMeta ? `${name} (${resolvedMeta.label_vi})` : name}: chưa có sơ đồ`);
  render();
}

const dot = (size) => `<i class="dot" style="background:${SIZE_COLORS[size]}"></i>`;
const currentMode = () => document.querySelector("[name=mode]:checked").value;

/** Danh sách chi tiết của cỡ đang xem; ở chế độ tự do có nút đặt góc, áp cho chi tiết đó ở mọi cỡ. */
function renderTypes() {
  const free = currentMode() === "free";
  $("angleNote").hidden = !free;
  $("types").replaceChildren(...state.problem.types.filter((type) => type.size === state.size).sort((a, b) => b.area - a.area).map((type) => {
    const item = element("li");
    item.innerHTML = pieceSvg(type);
    item.append(element("strong", type.id, { title: type.id }), element("span", `× ${type.quantity}`));
    if (free) {
      const angle = state.angles[type.id];
      const button = element("button", angle === undefined ? "Tự chọn" : `${angle}°`, { type: "button", "data-angle": angle ?? "", "aria-label": `Góc của ${type.id}: ${angle === undefined ? "phần mềm tự chọn" : `${angle} độ`}` });
      button.addEventListener("click", () => {
        if (angle === undefined) state.angles[type.id] = 0;
        else if (angle === 0) state.angles[type.id] = 180;
        else delete state.angles[type.id];
        const { scrollTop } = $("types");
        renderTypes();
        $("types").scrollTop = scrollTop;
        [...$("types").querySelectorAll("li")].find((node) => node.querySelector("strong").textContent === type.id)?.querySelector("button").focus();
      });
      item.append(button);
    }
    return item;
  }));
}

function readSettings() {
  const limits = Object.entries(LIMITS).map(([id, label]) => {
    const field = $(id);
    if (field.validity.badInput) throw new Error(`${label} phải là một số.`);
    if (!field.value) return [id, null];
    const value = Number(field.value);
    if (!(value > 0) || (id !== "tableLength" && !Number.isInteger(value))) throw new Error(`${label} phải là số ${id === "tableLength" ? "dương" : "nguyên dương"}.`);
    return [id, value];
  });
  return { ...Object.fromEntries(limits), mode: currentMode(), angles: { ...state.angles } };
}

/* ------------------------------------------------------------------ chạy thuật toán */

function stopJob() {
  state.job?.stop();
  state.job = null;
  renderBusy();
}

/** Gọi worker; mỗi lúc chỉ một việc. Trả null khi người dùng bấm Dừng. */
function runJob(message) {
  stopJob();
  return new Promise((resolve, reject) => {
    const worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
    const job = { stop: () => { worker.terminate(); resolve(null); } };
    const finish = (settle, value) => {
      worker.terminate();
      state.job = null;
      renderBusy();
      settle(value);
    };
    worker.onmessage = ({ data }) => {
      if (data.progress) setStatus(data.progress);
      else if (data.error) finish(reject, new Error(data.error));
      else finish(resolve, data.done);
    };
    worker.onerror = (event) => finish(reject, new Error(`Thuật toán dừng giữa chừng: ${event.message ?? "không tải được"}`));
    state.job = job;
    renderBusy();
    worker.postMessage({ input: state.input, ...message });
  });
}

function renderBusy() {
  const busy = Boolean(state.job);
  $("solve").hidden = busy;
  $("stop").hidden = !busy;
  for (const id of ["nestRatio", "renest"]) $(id).disabled = busy;
  for (const id of ["edit", "waste"]) $(id).disabled = busy || !state.marker;
  $("canvas").setAttribute("aria-busy", busy);
}

async function solve() {
  const settings = readSettings();
  setEditing(false);
  setStatus("Đang phối cỡ");
  const from = performance.now();
  const plans = await runJob({ task: "solve", settings });
  if (!plans) return setStatus("Đã dừng");
  const seconds = (performance.now() - from) / 1000;
  const ranked = [...plans].sort((a, b) => b.report.valid - a.report.valid || b.report.efficiency - a.report.efficiency);
  state.run = { settings, plans, plan: ranked[0], best: ranked[0], seconds, wholeOrder: true };
  openPlan(state.run.plan);
}

async function nestRatio() {
  const settings = readSettings();
  const counts = Object.fromEntries(SIZES.map((size) => {
    const field = $(`ratio${size}`), value = Number(field.value);
    if (field.validity.badInput || !Number.isInteger(value) || value < 0) throw new Error(`Số bộ cỡ ${size} phải là số nguyên không âm.`);
    return [size, value];
  }));
  const sets = setsFrom(counts);
  if (!sets.length) throw new Error("Nhập ít nhất một bộ.");
  setEditing(false);
  setStatus(`Đang giác ${ratioText(counts)}`);
  const from = performance.now();
  const placed = await runJob({ task: "nest", sets, settings, locked: [] });
  if (!placed) return setStatus("Đã dừng");
  const plan = { name: `Theo tỷ lệ ${ratioText(counts)}`, markers: [{ id: 1, spreads: [1], sets, placed }] };
  state.run = { settings, plans: [plan], plan, best: null, seconds: (performance.now() - from) / 1000, wholeOrder: false };
  recheck();
  openPlan(plan);
}

function openResult(result) {
  const settings = readSettings(), { markers, errors } = fromResult(state.problem, result);
  if (!markers.length) throw new Error("Tệp không có sơ đồ nào.");
  setEditing(false);
  const plan = { name: "Tệp đã mở", markers, imported: errors };
  state.run = { settings, plans: [plan], plan, best: null, seconds: null, wholeOrder: true };
  recheck();
  openPlan(plan);
}

function recheck() {
  const { run } = state;
  run.plan.report = check(state.problem, run.plan.markers, run.settings, { wholeOrder: run.wholeOrder, errors: run.plan.imported });
}

/* ------------------------------------------------------------------ kết quả */

function openPlan(plan) {
  state.run.plan = plan;
  openMarker(plan.markers[0]);
}

function openMarker(marker) {
  state.marker = marker;
  drawMarker();
  render();
}

function drawMarker(duration) {
  if (table) table.show(state.marker.placed, duration);
  else $("flat").innerHTML = markerSvg(state.problem, state.marker, { labels: false });
  markOverlaps();
}

const markerReport = () => state.run.plan.report.rows[state.run.plan.markers.indexOf(state.marker)];

function markOverlaps() {
  if (!table) return;
  const { placed } = state.marker;
  table.bad = new Set(overlappingPairs(state.problem, placed).flat().map((i) => placed[i]));
  table.paint();
}

function describe() {
  const row = markerReport();
  setStatus(`Sơ đồ ${row.id}: ${ratioText(row.counts)}, dài ${metres(row.length)} m, hiệu suất ${percent(row.efficiency)}`);
}

/** Giá trị phần mềm đề xuất cho phương án đang mở; giới hạn người dùng đã nhập khi tính thì ghi lại số đó. */
function renderHints() {
  const { run, problem } = state;
  const proposed = run?.wholeOrder && run.seconds != null ? proposedLimits(problem, run.plan.markers) : null;
  for (const id of Object.keys(LIMITS)) {
    $(`${id}Hint`).textContent = !proposed ? "" : run.settings[id] ? `Đã theo: ${vi(run.settings[id])}` : `Đề xuất: ${vi(proposed[id])}`;
  }
}

function render() {
  const { run, problem } = state;
  renderHints();
  $("results").hidden = !run;
  $("empty").hidden = Boolean(run);
  renderBusy();
  renderEditor();
  $("waste").setAttribute("aria-pressed", Boolean(table?.waste));
  if (!run) return;
  const { plan, plans } = run, { report } = plan;
  describe();

  $("markers").replaceChildren(...plan.markers.map((marker, i) => {
    const row = report.rows[i];
    const card = element("button", undefined, { type: "button", class: "marker", "aria-pressed": marker === state.marker });
    card.innerHTML = markerSvg(problem, marker);
    card.append(element("b", `Sơ đồ ${row.id}: ${ratioText(row.counts)}`),
      element("span", `${run.wholeOrder ? `${spreadText(row.spreads)} lớp, ` : ""}dài ${metres(row.length)} m, ${percent(row.efficiency)}`));
    if (row.pairs.length || row.missing.length) card.append(element("span", row.missing.length ? "✕ Bộ chưa đủ chi tiết" : "✕ Có chi tiết chồng nhau", { class: "bad" }));
    card.addEventListener("click", () => { setEditing(false); openMarker(marker); });
    return card;
  }));

  $("nUse").textContent = percent(report.efficiency);
  $("nFabric").textContent = metres(report.fabric, 2);
  $("nWaste").textContent = metres(report.waste, 2);
  $("nAverage").textContent = metres(report.average);
  $("nCheck").textContent = report.valid ? "✓ Hợp lệ" : "✕ Chưa đạt";
  $("nCheckNote").textContent = report.valid ? (run.wholeOrder ? `Đúng ${vi(report.products)} sản phẩm` : "Chưa xét đơn hàng") : `${report.errors.length} điểm cần sửa`;
  $("nCheckBox").className = report.valid ? "" : "bad";
  const shown = report.errors.slice(0, 8);
  $("problems").hidden = report.valid;
  $("problems").replaceChildren(...shown.map((text) => element("li", text)), ...(report.errors.length > shown.length ? [element("li", `Và ${report.errors.length - shown.length} điểm khác.`)] : []));

  $("plansBox").hidden = plans.length < 2;
  $("plans").replaceChildren(...plans.map((item) => {
    const line = element("tr", undefined, item === plan ? { class: "current" } : {}), first = element("td"), open = element("button", item.name, { type: "button" });
    open.addEventListener("click", () => { setEditing(false); openPlan(item); });
    first.append(open);
    if (item === run.best) first.append(element("span", "Phần mềm chọn", { class: "best" }));
    line.append(first, ...[item.report.rows.length, item.report.spreads, metres(item.report.fabric, 2), percent(item.report.efficiency), item.report.valid ? "✓ Hợp lệ" : "✕ Chưa đạt"].map((value) => element("td", value)));
    return line;
  }));
  $("cutsBox").hidden = !run.wholeOrder;
  $("cuts").innerHTML = cutRows(problem, report, run.wholeOrder);
  $("indicators").innerHTML = indicatorRows(report, run.seconds);
}

/* ------------------------------------------------------------------ chỉnh tay */

function setEditing(on) {
  if (state.editing === on) return;
  state.editing = on;
  if (table) {
    table.selected = null;
    if (on) table.setWaste(false);
    if (on !== table.top) toggleTop(on);
    table.paint();
  }
  render();
}

function toggleTop(on) {
  table.setTop(on);
  $("view").setAttribute("aria-pressed", on);
}

const copy = (placed) => placed.map((piece) => ({ ...piece }));
const remember = () => { (state.marker.history ??= []).push(copy(state.marker.placed)); };

/** Sau mỗi lần sửa: kiểm tra lại, tính lại chỉ tiêu và vẽ. `moved` là sửa tại chỗ, không cần hoạt cảnh. */
function commit(moved) {
  recheck();
  if (moved && table) {
    if (table.measure()) table.fit(false);
    table.refresh();
    markOverlaps();
  } else drawMarker(600);
  render();
}

function renderEditor() {
  $("editor").hidden = !state.editing;
  $("edit").setAttribute("aria-pressed", state.editing);
  $("table").classList.toggle("editing", state.editing);
  if (!state.editing) return;
  const { marker, problem } = state, piece = table.selected, { mode } = state.run.settings;
  if (piece) {
    const type = typeOf(piece), box = placedBox(problem, piece);
    $("picked").textContent = `${type.id} cỡ ${type.size}, bộ ${piece.set}, góc ${piece.turned ? 180 : 0}°, cách đầu vải ${vi(box.x0, 1)} mm, cách biên dưới ${vi(box.y0, 1)} mm${piece.locked ? ", đã khóa" : ""}.`;
  } else $("picked").textContent = "Bấm một chi tiết để chọn rồi kéo. Phím mũi tên dời 1 mm, giữ Shift dời 10 mm.";
  $("lock").textContent = piece?.locked ? "Mở khóa" : "Khóa";
  $("turn").textContent = mode === "set" ? "Xoay cả bộ 180°" : "Xoay 180°";
  $("lock").disabled = !piece;
  $("turn").disabled = !piece || mode === "one" || targets(piece).some((item) => item.locked);
  $("remove").disabled = !piece || piece.locked;
  $("undo").disabled = !marker.history?.length;
  $("unlockAll").disabled = !marker.placed.some((item) => item.locked);

  const missing = missingPieces(problem, marker).filter((item) => item.count > 0);
  $("missing").className = missing.length ? "missing bad" : "missing";
  $("missing").replaceChildren(missing.length ? "✕ Bộ còn thiếu chi tiết. Bấm để đặt lại vào cuối sơ đồ:" : "✓ Mọi bộ trên sơ đồ đều đủ chi tiết.");
  if (!missing.length) return;
  const list = element("ul");
  list.append(...missing.map((item) => {
    const line = element("li"), button = element("button", `${problem.types[item.type].id}, bộ ${item.set} cỡ ${item.size}${item.count > 1 ? ` × ${item.count}` : ""}`, { type: "button" });
    button.addEventListener("click", () => putBack(item));
    line.append(button);
    return line;
  }));
  $("missing").append(list);
}

/** Ở chế độ mỗi bộ 1 chiều, xoay một chi tiết là xoay cả bộ. */
const targets = (piece) => (state.run.settings.mode === "set" ? state.marker.placed.filter((item) => item.set === piece.set) : [piece]);

function putBack({ set, type }) {
  remember();
  const { marker, problem, run } = state, { box, id } = problem.types[type];
  const mate = marker.placed.find((piece) => piece.set === set);
  const turned = run.settings.mode === "set" ? Boolean(mate?.turned) : run.settings.mode === "free" && run.settings.angles[id] === 180;
  const end = Math.max(0, ...marker.placed.map((piece) => placedBox(problem, piece).x1));
  marker.placed.push({ type, set, turned, locked: false, x: end + (turned ? box.x1 : -box.x0), y: turned ? box.y1 : -box.y0 });
  commit(false);
}

/** Dời chi tiết nhưng giữ nó trong khổ vải và không lùi quá x = 0. */
function moveTo(piece, x, y) {
  piece.x = x;
  piece.y = y;
  const box = placedBox(state.problem, piece);
  piece.x -= Math.min(0, box.x0);
  piece.y -= box.y0 < 0 ? box.y0 : Math.max(0, box.y1 - state.problem.W);
}

function turn() {
  remember();
  for (const piece of targets(table.selected)) {
    const { cx, cy } = typeOf(piece).box, sign = piece.turned ? -1 : 1;
    // Xoay quanh tâm khung bao nên chi tiết vẫn nằm đúng chỗ cũ.
    piece.x += 2 * sign * cx;
    piece.y += 2 * sign * cy;
    piece.turned = !piece.turned;
  }
  commit(true);
}

async function renest() {
  const { marker, run } = state;
  setStatus("Đang giác lại phần chưa khóa");
  const placed = await runJob({ task: "nest", sets: marker.sets, settings: run.settings, locked: marker.placed.filter((piece) => piece.locked) });
  if (!placed) return describe();
  remember();
  marker.placed = placed;
  commit(false);
}

if (table) {
  const canvas = $("canvas"), tag = $("tag");
  let drag = null;
  // Bắt ở pha capture để tắt máy quay trước khi OrbitControls nhận cú kéo.
  canvas.addEventListener("pointerdown", (event) => {
    if (!state.editing || state.job || event.button) return;
    const piece = table.pieceAt(event);
    table.selected = piece;
    table.paint();
    renderEditor();
    if (!piece || piece.locked) return;
    table.controls.enabled = false;
    drag = { piece, from: table.pointAt(event), x: piece.x, y: piece.y, before: copy(state.marker.placed), moved: false };
    canvas.setPointerCapture(event.pointerId);
  }, { capture: true });
  canvas.addEventListener("pointermove", (event) => {
    if (drag) {
      const point = table.pointAt(event);
      if (!point) return;
      moveTo(drag.piece, drag.x + point[0] - drag.from[0], drag.y + point[1] - drag.from[1]);
      drag.moved = true;
      table.bad = new Set(overlappingPairs(state.problem, state.marker.placed).flat().map((i) => state.marker.placed[i]));
      table.refresh();
      setStatus(table.bad.has(drag.piece) ? "Đang chồng lên chi tiết khác" : "Vị trí này đặt được");
      return;
    }
    const piece = event.buttons ? null : table.pieceAt(event);
    tag.hidden = !piece;
    if (!piece) return;
    const type = typeOf(piece);
    tag.textContent = `${type.id} cỡ ${type.size}, bộ ${piece.set}, góc ${piece.turned ? 180 : 0}°${piece.locked ? ", đã khóa" : ""}`;
    const left = event.clientX + 16 + tag.offsetWidth > innerWidth ? event.clientX - 16 - tag.offsetWidth : event.clientX + 16;
    tag.style.transform = `translate(${left}px, ${event.clientY + 16}px)`;
  });
  const drop = () => {
    if (!drag) return;
    const { moved, before } = drag;
    drag = null;
    table.controls.enabled = true;
    if (!moved) return;
    (state.marker.history ??= []).push(before);
    commit(true);
  };
  canvas.addEventListener("pointerup", drop);
  canvas.addEventListener("pointercancel", drop);
  canvas.addEventListener("pointerleave", () => { tag.hidden = true; });
  canvas.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[event.key];
    const piece = table.selected;
    if (!state.editing || state.job || drag || !step || !piece || piece.locked) return;
    event.preventDefault();
    remember();
    const size = event.shiftKey ? 10 : 1;
    moveTo(piece, piece.x + step[0] * size, piece.y + step[1] * size);
    commit(true);
  });
} else {
  for (const id of ["edit", "waste", "view", "fit"]) $(id).hidden = true;
}

/* ------------------------------------------------------------------ nút bấm */

function save(text, name, kind) {
  const link = element("a", undefined, { href: URL.createObjectURL(new Blob([text], { type: kind })), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/** Nút mở tệp: đọc nội dung rồi đưa cho `use(json, tên tệp)`. */
function fileButton(button, field, errorId, use) {
  $(button).addEventListener("click", () => $(field).click());
  $(field).addEventListener("change", ({ target }) => guarded(errorId, async () => {
    const [file] = target.files;
    if (!file) return;
    const text = await file.text();
    target.value = "";
    use(parseJson(text), file.name.replace(/\.json$/i, ""));
  }));
}

async function openSample(value) {
  if (!value) return;
  if (value.startsWith("fg:")) {
    const stem = value.slice(3);
    const meta = manifest.find((entry) => entry.stem === stem) ?? null;
    const response = await fetch(`data/finalgarment/${stem}.json`);
    if (!response.ok) throw new Error(`Không tải được data/finalgarment/${stem}.json.`);
    useInput(await response.json(), stem, meta);
    return;
  }
  const response = await fetch(`data/${value}.json`);
  if (!response.ok) throw new Error(`Không tải được data/${value}.json.`);
  useInput(await response.json(), value, null);
}

$("sample").addEventListener("change", ({ target }) => guarded("inputError", () => openSample(target.value)));
$("sampleSearch").addEventListener("input", renderSampleSelect);
$("sampleFilter").addEventListener("click", ({ target }) => {
  const button = target.closest("button[data-filter]");
  if (!button) return;
  sampleFilter = button.dataset.filter;
  for (const node of $("sampleFilter").querySelectorAll("button[data-filter]")) {
    node.setAttribute("aria-pressed", node === button);
  }
  renderSampleSelect();
});
$("toggleAssembly").addEventListener("click", () => {
  const show = $("assemblySection").hidden;
  $("assemblySection").hidden = !show;
  $("toggleAssembly").setAttribute("aria-pressed", show);
});
$("openEda").addEventListener("click", () => $("edaDialog").showModal());
$("closeEda").addEventListener("click", () => $("edaDialog").close());
$("edaDialog").addEventListener("click", (event) => {
  if (event.target === $("edaDialog")) $("edaDialog").close();
});
fileButton("openInput", "inputFile", "inputError", useInput);
fileButton("openResult", "resultFile", "resultError", openResult);
$("togglePaste").addEventListener("click", () => {
  $("pasteBox").hidden = !$("pasteBox").hidden;
  $("togglePaste").setAttribute("aria-expanded", !$("pasteBox").hidden);
  if (!$("pasteBox").hidden) $("pasteText").focus();
});
$("pasteBox").addEventListener("submit", (event) => {
  event.preventDefault();
  guarded("inputError", () => useInput(parseJson($("pasteText").value), "JSON đã dán"));
});
$("modes").addEventListener("change", renderTypes);
$("pieceSizes").addEventListener("change", ({ target }) => { state.size = target.value; renderTypes(); });

$("solve").addEventListener("click", () => guarded("solveError", async () => {
  try {
    await solve();
  } catch (error) {
    setStatus("Chưa lập được kế hoạch");
    throw error;
  }
}));
$("stop").addEventListener("click", stopJob);
$("nestRatio").addEventListener("click", () => guarded("ratioError", nestRatio));
$("suggest").addEventListener("click", () => guarded("ratioError", () => {
  const counts = suggestCounts(state.problem, readSettings());
  for (const size of SIZES) $(`ratio${size}`).value = counts[size] ?? 0;
}));

$("view").addEventListener("click", () => toggleTop(!table.top));
$("fit").addEventListener("click", () => table.fit(false));
$("edit").addEventListener("click", () => setEditing(!state.editing));
$("waste").addEventListener("click", () => {
  const on = !table.waste;
  setEditing(false);
  table.setWaste(on);
  $("waste").setAttribute("aria-pressed", on);
  if (on) setStatus(`Vùng hồng tới vạch đỏ là vải thừa, chiếm ${percent(1 - markerReport().efficiency)}`);
  else describe();
});

$("lock").addEventListener("click", () => { remember(); table.selected.locked = !table.selected.locked; commit(true); });
$("unlockAll").addEventListener("click", () => { remember(); state.marker.placed.forEach((piece) => { piece.locked = false; }); commit(true); });
$("turn").addEventListener("click", turn);
$("remove").addEventListener("click", () => {
  remember();
  state.marker.placed = state.marker.placed.filter((piece) => piece !== table.selected);
  commit(false);
});
$("undo").addEventListener("click", () => { state.marker.placed = state.marker.history.pop(); commit(false); });
$("renest").addEventListener("click", () => guarded("solveError", renest));

$("saveResult").addEventListener("click", () =>
  save(JSON.stringify(toResult(state.problem, state.run.plan.markers)), `${state.name}-ket-qua.json`, "application/json"));
$("saveReport").addEventListener("click", () => {
  const { run, problem, name } = state;
  save(reportHtml({ name, problem, ...run, proposed: proposedLimits(problem, run.plan.markers) }), `${name}-cutting-plan.html`, "text/html");
});

/* ------------------------------------------------------------------ mở trang */

async function loadManifest() {
  try {
    const response = await fetch("data/finalgarment_manifest.json");
    if (!response.ok) return [];
    const list = await response.json();
    return Array.isArray(list) ? list.map((item) => ({ ...item, stem: String(item.filename ?? "").replace(/\.json$/i, "") })) : [];
  } catch {
    return [];
  }
}

await guarded("inputError", async () => {
  [manifest] = await Promise.all([loadManifest(), document.fonts.load("700 40px 'Bricolage Grotesque'")]);
  const counts = { all: SAMPLES.length + manifest.length, btc: SAMPLES.length, fg: manifest.length };
  for (const [key, label] of [["all", "Tất cả"], ["btc", "BTC"], ["fg", "Rập thật"]]) {
    const button = $("sampleFilter").querySelector(`[data-filter="${key}"]`);
    if (button) button.textContent = `${label} (${counts[key]})`;
  }
  renderSampleSelect();
  const raw = new URLSearchParams(location.search).get("set");
  const wanted = raw?.replace(/^fg:/, "").replace(/\.json$/i, "") ?? "";
  let initial = SAMPLES[0];
  if (SAMPLES.includes(wanted)) initial = wanted;
  else if (wanted && (manifest.some((entry) => entry.stem === wanted) || wanted.startsWith("final_"))) initial = `fg:${wanted}`;
  await openSample(initial);
});
