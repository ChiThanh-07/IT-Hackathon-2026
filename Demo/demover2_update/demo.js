const $ = id => document.getElementById(id);
const fmt = (value, max = 2) => value.toLocaleString('vi-VN', {maximumFractionDigits: max});
const ns = 'http://www.w3.org/2000/svg';
const empty = () => ({placements: []});

let data, name, solution = empty(), score, running = false, locked = false, polling, version = 0, pollId = 0;
let highlightPieceId = null;
let viewBox = {x: 0, y: 0, w: 6000, h: 1500};
let dragging = false, dragStart = null;

async function api(path, payload) {
  const options = payload === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function updateControls() {
  for (const id of ['preset', 'test-id', 'load-id', 'input', 'seconds', 'seed', 'mode', 'workers', 'samples', 'submission'])
    $(id).disabled = running || locked;
  $('run').disabled = running || locked || !data;
  $('stop').disabled = !running || locked;
}

function color(i) {
  return 'hsl(' + ((i * 137.5 + 155) % 360) + ' 48% 55%)';
}

function applyViewBox() {
  const svg = $('cloth');
  svg.setAttribute('viewBox', `${viewBox.x} ${viewBox.y} ${viewBox.w} ${viewBox.h}`);
  if (data) {
    const zoomPct = Math.round((data.L / viewBox.w) * 100);
    $('zoom-info').textContent = zoomPct + '%';
  }
}

function resetViewBox() {
  if (!data) return;
  viewBox = {x: 0, y: 0, w: data.L, h: data.W};
  applyViewBox();
}

function zoomBy(factor, cxRatio = 0.5, cyRatio = 0.5) {
  if (!data) return;
  const newW = Math.max(data.L * 0.08, Math.min(data.L, viewBox.w * factor));
  const newH = Math.max(data.W * 0.08, Math.min(data.W, viewBox.h * factor));
  const cx = viewBox.x + viewBox.w * cxRatio;
  const cy = viewBox.y + viewBox.h * cyRatio;
  viewBox.w = newW;
  viewBox.h = newH;
  viewBox.x = Math.max(0, Math.min(data.L - newW, cx - newW * cxRatio));
  viewBox.y = Math.max(0, Math.min(data.W - newH, cy - newH * cyRatio));
  applyViewBox();
}

function pieceCentroid(p) {
  if (p.center) return [p.center[0], data.W - p.center[1]];
  let sx = 0, sy = 0;
  for (const [x, y] of p.vertices) { sx += x; sy += data.W - y; }
  return [sx / p.vertices.length, sy / p.vertices.length];
}

function rebuildSetFilter(nSets) {
  const sel = $('set-filter');
  const prev = sel.value;
  sel.replaceChildren(new Option('Hiển thị tất cả bộ', 'all'));
  for (let s = 1; s <= nSets; s++) sel.add(new Option('Bộ #' + s, String(s)));
  if (prev !== 'all' && Number(prev) <= nSets) sel.value = prev;
  else sel.value = 'all';
}

function draw() {
  const svg = $('cloth');
  applyViewBox();
  svg.replaceChildren();
  $('legend').replaceChildren();

  const types = new Map(data.pieces.map((piece, i) => [piece.id, {piece, color: color(i)}]));
  for (const [id, t] of types) {
    const btn = document.createElement('button');
    btn.type = 'button';
    if (highlightPieceId === id) btn.className = 'active';
    const mark = document.createElement('i');
    mark.className = 'swatch';
    mark.style.backgroundColor = t.color;
    btn.append(mark, id + ' (×' + t.piece.quantity + ')');
    btn.onclick = () => {
      highlightPieceId = highlightPieceId === id ? null : id;
      draw();
    };
    $('legend').append(btn);
  }

  const filterSet = $('set-filter').value;
  const showLabels = $('show-labels').checked;

  for (const p of solution.placements) {
    const t = types.get(p.piece_id);
    const shape = document.createElementNS(ns, p.center ? 'circle' : 'polygon');
    if (p.center) {
      shape.setAttribute('cx', p.center[0]);
      shape.setAttribute('cy', data.W - p.center[1]);
      shape.setAttribute('r', t.piece.radius);
    } else {
      shape.setAttribute('points', p.vertices.map(([x, y]) => x + ',' + (data.W - y)).join(' '));
    }
    const setMatch = filterSet === 'all' || String(p.set_id) === filterSet;
    const typeMatch = !highlightPieceId || highlightPieceId === p.piece_id;
    const active = setMatch && typeMatch;

    shape.setAttribute('fill', t.color);
    shape.setAttribute('fill-opacity', active ? '0.92' : '0.16');
    shape.setAttribute('stroke', active ? '#284b40' : '#96a89f');
    shape.setAttribute('stroke-width', active ? '.7' : '.35');
    shape.setAttribute('vector-effect', 'non-scaling-stroke');

    const infoText = `${p.piece_id} · Bộ #${p.set_id} · Diện tích: ${fmt(area(t.piece), 1)} mm²`;
    const title = document.createElementNS(ns, 'title');
    title.textContent = infoText;
    shape.append(title);
    shape.onmouseenter = () => { $('hover-info').textContent = infoText; };
    svg.append(shape);

    if (showLabels && active) {
      const [lx, ly] = pieceCentroid(p);
      const txt = document.createElementNS(ns, 'text');
      txt.setAttribute('x', lx);
      txt.setAttribute('y', ly);
      txt.setAttribute('text-anchor', 'middle');
      txt.setAttribute('dominant-baseline', 'central');
      txt.setAttribute('font-size', '34');
      txt.setAttribute('font-weight', '700');
      txt.setAttribute('fill', '#102922');
      txt.setAttribute('pointer-events', 'none');
      txt.textContent = p.set_id;
      svg.append(txt);
    }
  }

  const upper = Math.floor((data.L * data.W) / score.setArea);
  const pct = score.usage * 100;
  $('sets').textContent = score.n;
  $('set-status').textContent = score.n > 0 ? (score.valid ? 'Hợp lệ · ' + solution.placements.length + ' mảnh' : 'Không hợp lệ') : 'Chưa có lời giải';
  $('upper').textContent = Number.isFinite(upper) ? fmt(upper) : '—';
  $('set-area').textContent = fmt(score.setArea);
  $('wa').textContent = fmt(score.WA);
  $('util').textContent = fmt(pct) + '%';
  $('util-bar').style.width = Math.min(100, Math.max(0, pct)).toFixed(1) + '%';
  $('min-gap').textContent = score.minGap !== null ? fmt(score.minGap, 4) + ' mm' : '—';
  $('empty').hidden = score.n > 0;
  $('download').disabled = !score.n;
  $('download-svg').disabled = !score.n;
}

function load(value, testName) {
  if (!Number.isFinite(value.L) || !Number.isFinite(value.W) || value.L <= 0 || value.W <= 0 ||
      !Array.isArray(value.pieces) || !value.pieces.length || !value.pieces.every(p =>
        p && typeof p.id === 'string' && Number.isInteger(p.quantity) && p.quantity > 0 &&
        (('radius' in p && Number.isFinite(p.radius) && p.radius > 0) ||
         (Array.isArray(p.vertices) && p.vertices.length >= 3 &&
          p.vertices.every(v => Array.isArray(v) && v.length === 2 && v.every(Number.isFinite)))))) {
    throw new Error('File đề không đúng định dạng.');
  }
  data = value;
  name = testName;
  highlightPieceId = null;
  solution = empty();
  score = grade(data, solution);
  resetViewBox();
  rebuildSetFilter(0);
  $('meta').textContent = name + ' · ' + fmt(data.L) + ' × ' + fmt(data.W) + ' mm · ' + data.pieces.length + ' loại mảnh';
  $('status').textContent = 'Sẵn sàng chạy';
  $('worker-pills').replaceChildren();
  for (const id of ['elapsed', 'log', 'report']) $(id).textContent = '';
  draw();
}

async function loadTestFile(filename) {
  locked = true;
  updateControls();
  try { load(await api('/tests/' + filename), filename); }
  catch (error) { $('status').textContent = error.message; }
  finally { locked = false; updateControls(); }
}

function renderProgress(progress) {
  version = progress.version;
  $('elapsed').textContent = fmt(progress.elapsed, 1) + ' giây';
  $('log').textContent = (progress.log || []).join('\n');

  if (Array.isArray(progress.worker_summary)) {
    const pills = progress.worker_summary.map(txt => {
      const span = document.createElement('span');
      span.className = 'wpill' + (txt.includes('seed=' + progress.best_seed + ')') ? ' best' : '');
      span.textContent = txt;
      return span;
    });
    $('worker-pills').replaceChildren(...pills);
  }

  if (progress.layout) {
    const mark = grade(data, progress.layout);
    if (mark.valid && (mark.n > score.n || (mark.n === score.n && mark.WA < score.WA - 0.01))) {
      score = mark;
      solution = progress.layout;
      rebuildSetFilter(score.n);
      draw();
    } else if (!mark.valid) {
      $('report').textContent = 'Bố cục thử bị loại · ' + mark.errors.join(' · ');
    }
  }
  running = !progress.done;
  const eng = progress.best_engine ? `${progress.best_engine}, ` : '';
  $('status').textContent = progress.done
    ? `Lượt chạy ${progress.reason} · ${score.n} bộ hợp lệ (${eng}seed=${progress.best_seed})`
    : `Đang chạy (${progress.workers_alive}/${progress.workers_total} luồng) · Tốt nhất: ${score.n} bộ`;
}

async function poll(id) {
  try {
    const progress = await api('/api/status?' + version);
    if (id !== pollId) return;
    renderProgress(progress);
    if (running) polling = setTimeout(() => poll(id), 500);
  } catch (error) {
    if (id !== pollId) return;
    $('status').textContent = error.message + ' · Đang thử kết nối lại';
    if (running) polling = setTimeout(() => poll(id), 1000);
  }
  updateControls();
}

$('mode').onchange = () => {
  const m = $('mode').value;
  if (m === 'unified') {
    $('samples').value = 100;
    $('mode-hint').textContent = 'Mô hình mới nest7 (1 file C++ duy nhất): tự thích ứng cho đa giác train/, hình tròn tổ ong, hốc lõm (nudgeFreeIdx), tách đồng thời kiểu ILSQN và UCB1 Bandit.';
  } else if (m === 'hybrid') {
    $('samples').value = 0;
    $('mode-hint').textContent = 'Demo v2 nâng cấp (nest): K=0 để tự tăng K khi kẹt, kết hợp co dải GLS.';
  } else {
    $('samples').value = 0;
    $('mode-hint').textContent = 'Chỉ OCC: dựng bố cục có trật tự, không chạy bước nén GLS.';
  }
};

$('run').onclick = async () => {
  if (!$('seconds').reportValidity() || !$('seed').reportValidity() || !$('samples').reportValidity() || !$('workers').reportValidity()) return;
  locked = true;
  updateControls();
  try {
    await api('/api/run', {
      data,
      seconds: $('seconds').valueAsNumber,
      seed: $('seed').valueAsNumber,
      mode: $('mode').value,
      samples: $('samples').valueAsNumber,
      workers: $('workers').valueAsNumber,
    });
    solution = empty();
    score = grade(data, solution);
    rebuildSetFilter(0);
    version = 0;
    running = true;
    $('report').textContent = '';
    $('status').textContent = 'Đang khởi chạy các luồng tìm kiếm…';
    draw();
    const id = ++pollId;
    polling = setTimeout(() => poll(id), 250);
  } catch (error) { $('status').textContent = error.message; }
  finally { locked = false; updateControls(); }
};

$('stop').onclick = async () => {
  const id = ++pollId;
  clearTimeout(polling);
  locked = true;
  updateControls();
  try { renderProgress(await api('/api/stop', {})); }
  catch (error) {
    $('status').textContent = error.message;
    if (running) polling = setTimeout(() => poll(id), 1000);
  }
  finally { locked = false; updateControls(); }
};

$('preset').onchange = () => loadTestFile($('preset').value);
$('load-id').onclick = () => {
  const v = $('test-id').valueAsNumber;
  if (!Number.isInteger(v) || v < 0 || v > 999) {
    $('status').textContent = 'Nhập số test từ 0 đến 999.';
    return;
  }
  const fname = 'set_' + String(v).padStart(6, '0') + '.json';
  $('preset').selectedIndex = -1;
  loadTestFile(fname);
};

$('input').onchange = async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    load(JSON.parse(await file.text()), file.name);
    $('preset').selectedIndex = -1;
  } catch (error) { $('status').textContent = error.message; }
  event.target.value = '';
};

$('submission').onchange = async event => {
  const file = event.target.files[0];
  if (!data || !file) return;
  try {
    const candidate = JSON.parse(await file.text());
    const result = grade(data, candidate);
    $('report').textContent = result.valid
      ? `Hợp lệ · ${result.n} bộ · Sử dụng ${fmt(result.usage * 100)}% · Min gap: ${fmt(result.minGap, 4)} mm`
      : result.errors.join(' · ');
    if (result.valid) {
      solution = candidate;
      score = result;
      rebuildSetFilter(score.n);
      draw();
    }
  } catch (error) { $('report').textContent = error.message; }
  event.target.value = '';
};

$('set-filter').onchange = draw;
$('show-labels').onchange = draw;
$('zoom-in').onclick = () => zoomBy(0.75);
$('zoom-out').onclick = () => zoomBy(1.33);
$('zoom-reset').onclick = resetViewBox;

$('cloth').addEventListener('wheel', event => {
  if (!data) return;
  event.preventDefault();
  const rect = $('cloth').getBoundingClientRect();
  const rx = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
  const ry = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
  zoomBy(event.deltaY < 0 ? 0.85 : 1.18, rx, ry);
}, {passive: false});

$('cloth').addEventListener('mousedown', event => {
  if (!data || viewBox.w >= data.L - 1) return;
  dragging = true;
  dragStart = {cx: event.clientX, cy: event.clientY, vx: viewBox.x, vy: viewBox.y};
  $('cloth').classList.add('dragging');
});

window.addEventListener('mousemove', event => {
  if (!dragging || !dragStart || !data) return;
  const rect = $('cloth').getBoundingClientRect();
  const dx = (event.clientX - dragStart.cx) * (viewBox.w / rect.width);
  const dy = (event.clientY - dragStart.cy) * (viewBox.h / rect.height);
  viewBox.x = Math.max(0, Math.min(data.L - viewBox.w, dragStart.vx - dx));
  viewBox.y = Math.max(0, Math.min(data.W - viewBox.h, dragStart.vy - dy));
  applyViewBox();
});

window.addEventListener('mouseup', () => {
  if (!dragging) return;
  dragging = false;
  dragStart = null;
  $('cloth').classList.remove('dragging');
});

$('download').onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(solution)], {type:'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = name.replace(/\.json$/i, '') + '-placements.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

$('download-svg').onclick = () => {
  const clone = $('cloth').cloneNode(true);
  clone.setAttribute('xmlns', ns);
  clone.setAttribute('viewBox', `0 0 ${data.L} ${data.W}`);
  clone.style.background = '#fffdf4';
  const url = URL.createObjectURL(new Blob([clone.outerHTML], {type:'image/svg+xml'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = name.replace(/\.json$/i, '') + '-layout.svg';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

(async () => {
  try {
    const [presets, info] = await Promise.all([api('/api/presets'), api('/api/info')]);
    $('workers').max = info.max_workers || 12;
    $('workers').value = Math.min(4, info.max_workers || 4);
    for (const file of presets) $('preset').add(new Option(file.replace(/\.json$/i, ''), file));
    $('preset').value = presets.includes('set_000836.json') ? 'set_000836.json' : presets[0];
    await loadTestFile($('preset').value);
  } catch (error) { $('status').textContent = error.message; updateControls(); }
})();

async function showBenchmark() {
  const info = $('bench-meta');
  try {
    const report = await api('/api/benchmark');
    const rows = report.rows;
    if (!rows.length) {
      info.textContent = 'Chưa có kết quả đo.';
      return;
    }
    const add = (target, values) => {
      const row = $(target).insertRow();
      for (const value of values) row.insertCell().textContent = value;
    };
    for (const r of rows)
      add('bench-rows', [r.test.replace(/\.json$/i, ''), r.seed, r.v2.n, r.occ.n, fmt(r.v2.WA), fmt(r.occ.WA)]);
    const average = (mode, key) => fmt(rows.reduce((sum, r) => sum + r[mode][key], 0) / rows.length);
    add('bench-summary', ['Trung bình', '—', average('v2', 'n'), average('occ', 'n'), average('v2', 'WA'), average('occ', 'WA')]);
    const wins = rows.filter(r => r.occ.n > r.v2.n).length;
    const ties = rows.filter(r => r.occ.n === r.v2.n).length;
    info.textContent = report.seconds + ' giây mỗi lượt · ' + rows.length
      + ' cặp · OCC thắng ' + wins + ', hòa ' + ties + ', thua ' + (rows.length - wins - ties);
    for (const r of report.spotChecks || []) {
      const p = document.createElement('p');
      p.textContent = 'Đo bổ sung ' + r.test.replace(/\.json$/i, '') + ' · seed ' + r.seed
        + ' · ' + r.seconds + ' giây · v2 ' + r.v2.n + ' bộ · OCC + GLS ' + r.occ.n + ' bộ';
      info.after(p);
    }
    $('bench-table').hidden = false;
  } catch (error) {
    info.textContent = 'Không tải được bảng đo: ' + error.message;
  }
}
showBenchmark();

let batchPolling = null;
const batchLayoutCache = new Map();

function renderMiniSvg(svgEl, item, layout) {
  svgEl.setAttribute('viewBox', `0 0 ${item.L} ${item.W}`);
  svgEl.replaceChildren();
  if (!layout || !layout.placements) return;
  const colorMap = new Map(item.piece_ids.map((id, idx) => [id, color(idx)]));
  const strokeW = Math.max(item.L, item.W) / 450;
  for (const p of layout.placements) {
    const fill = colorMap.get(p.piece_id) || '#3b82f6';
    if (p.center) {
      const c = document.createElementNS(ns, 'circle');
      c.setAttribute('cx', p.center[0]);
      c.setAttribute('cy', item.W - p.center[1]);
      c.setAttribute('r', p.radius);
      c.setAttribute('fill', fill);
      c.setAttribute('fill-opacity', '0.86');
      c.setAttribute('stroke', '#183f36');
      c.setAttribute('stroke-width', strokeW);
      svgEl.appendChild(c);
    } else if (p.vertices && p.vertices.length) {
      const poly = document.createElementNS(ns, 'polygon');
      poly.setAttribute('points', p.vertices.map(([x, y]) => `${x},${item.W - y}`).join(' '));
      poly.setAttribute('fill', fill);
      poly.setAttribute('fill-opacity', '0.86');
      poly.setAttribute('stroke', '#183f36');
      poly.setAttribute('stroke-width', strokeW);
      svgEl.appendChild(poly);
    }
  }
}

async function ensureBatchSvg(item, svgEl, btn) {
  if (batchLayoutCache.has(item.idx)) {
    const cached = batchLayoutCache.get(item.idx);
    if (!svgEl.dataset.drawn) {
      renderMiniSvg(svgEl, item, cached);
      svgEl.dataset.drawn = '1';
    }
    btn.hidden = false;
    return;
  }
  if (svgEl.dataset.fetching) return;
  svgEl.dataset.fetching = '1';
  try {
    const res = await api('/api/batch/layout/' + item.idx);
    batchLayoutCache.set(item.idx, res.layout);
    renderMiniSvg(svgEl, item, res.layout);
    svgEl.dataset.drawn = '1';
    btn.hidden = false;
  } catch (_) {}
  delete svgEl.dataset.fetching;
}

function renderBatch(st) {
  $('batch-run').disabled = st.running;
  $('batch-stop').disabled = !st.running;
  $('batch-source').disabled = st.running;
  $('batch-count').disabled = st.running;
  $('batch-seconds').disabled = st.running;

  $('b-progress').textContent = `${st.completed} / ${st.total}`;
  $('b-status').textContent = st.running ? 'Đang chạy song song…' : (st.total ? 'Đã hoàn thành' : 'Sẵn sàng');

  if (st.summary) {
    $('b-avg-n').textContent = fmt(st.summary.avg_n, 2) + ' bộ';
    $('b-avg-util').textContent = fmt(st.summary.avg_util_pct, 2) + '%';
    $('b-avg-wa').textContent = fmt(st.summary.avg_wa, 0);
    $('b-valid').textContent = `${st.summary.valid_count} / ${st.completed}`;
    $('b-avg-time').textContent = `TB thời gian: ${fmt(st.summary.avg_elapsed, 2)}s`;
  } else {
    $('b-avg-n').textContent = '—';
    $('b-avg-util').textContent = '—';
    $('b-avg-wa').textContent = '—';
    $('b-valid').textContent = '—';
    $('b-avg-time').textContent = 'TB thời gian: —';
  }

  const grid = $('batch-grid');
  const tests = st.tests || [];
  if (grid.children.length !== tests.length) {
    grid.replaceChildren();
    for (const item of tests) {
      const card = document.createElement('div');
      card.className = 'batch-card';
      card.dataset.idx = item.idx;

      const head = document.createElement('div');
      head.className = 'batch-card-head';
      const title = document.createElement('strong');
      title.textContent = item.name.replace(/\.json$/i, '');
      const pill = document.createElement('span');
      pill.className = 'batch-pill';
      head.append(title, pill);

      const svg = document.createElementNS(ns, 'svg');
      svg.setAttribute('class', 'batch-svg');
      svg.setAttribute('viewBox', `0 0 ${item.L} ${item.W}`);

      const stats = document.createElement('div');
      stats.className = 'batch-stats';

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'sm';
      btn.textContent = 'Mở sơ đồ lớn';
      btn.hidden = true;

      card.append(head, svg, stats, btn);
      grid.appendChild(card);
    }
  }

  for (const item of tests) {
    const card = grid.children[item.idx];
    if (!card) continue;
    const pill = card.querySelector('.batch-pill');
    const svg = card.querySelector('svg');
    const stats = card.querySelector('.batch-stats');
    const btn = card.querySelector('button');

    if (item.status === 'done') {
      pill.className = 'batch-pill ' + (item.valid ? 'ok' : 'err');
      pill.textContent = item.valid ? 'Hợp lệ' : 'Lỗi';
    } else if (item.status === 'running') {
      pill.className = 'batch-pill run';
      pill.textContent = 'Đang chạy…';
    } else if (item.status === 'error') {
      pill.className = 'batch-pill err';
      pill.textContent = 'Lỗi';
    } else {
      pill.className = 'batch-pill';
      pill.textContent = item.status === 'stopped' ? 'Đã dừng' : 'Đang chờ';
    }

    const nText = item.status === 'done' ? `${item.n} / ${item.U}` : '—';
    const uText = item.status === 'done' ? `${fmt(item.util_pct, 2)}%` : '—';
    const waText = item.status === 'done' ? fmt(item.wa, 0) : '—';
    const tText = item.status === 'done' ? `${fmt(item.elapsed, 1)}s` : '—';
    stats.innerHTML = `
      <div><span>Số bộ:</span> <strong>${nText}</strong></div>
      <div><span>Che phủ:</span> <strong>${uText}</strong></div>
      <div><span>WA:</span> <strong>${waText}</strong></div>
      <div><span>Thời gian:</span> <strong>${tText}</strong></div>
    `;

    if (item.status === 'done' && item.has_layout) {
      ensureBatchSvg(item, svg, btn);
      btn.onclick = async () => {
        try {
          const lay = batchLayoutCache.get(item.idx) || (await api('/api/batch/layout/' + item.idx)).layout;
          batchLayoutCache.set(item.idx, lay);
          const testData = await api('/tests/' + encodeURIComponent(item.name));
          load(testData, item.name);
          solution = lay;
          score = grade(data, solution);
          rebuildSetFilter(score.n);
          draw();
          $('status').textContent = `Đang xem ${item.name}: ${score.n} bộ · Che phủ ${fmt(score.usage * 100, 2)}%`;
          window.scrollTo({top: 0, behavior: 'smooth'});
        } catch (err) { $('status').textContent = err.message; }
      };
    }
  }
}

async function pollBatch() {
  clearTimeout(batchPolling);
  try {
    const st = await api('/api/batch/status');
    renderBatch(st);
    if (st.running) batchPolling = setTimeout(pollBatch, 1000);
  } catch (err) {
    $('b-status').textContent = err.message;
  }
}

$('batch-run').onclick = async () => {
  const source = $('batch-source').value;
  const count = Math.max(1, Math.min(50, $('batch-count').valueAsNumber || 10));
  const seconds = Math.max(1, Math.min(120, $('batch-seconds').valueAsNumber || 105));
  $('batch-run').textContent = `Chạy ${count} test`;
  batchLayoutCache.clear();
  $('batch-grid').replaceChildren();
  try {
    await api('/api/batch/start', {source, count, seconds, seed: $('seed').valueAsNumber || 1, samples: $('samples').valueAsNumber || 100});
    pollBatch();
  } catch (err) {
    $('b-status').textContent = err.message;
  }
};

$('batch-stop').onclick = async () => {
  clearTimeout(batchPolling);
  try {
    renderBatch(await api('/api/batch/stop', {}));
  } catch (err) {
    $('b-status').textContent = err.message;
  }
};

pollBatch();
