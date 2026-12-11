const $ = id => document.getElementById(id);
const fmt = value => value.toLocaleString('vi-VN', {maximumFractionDigits: 2});
const ns = 'http://www.w3.org/2000/svg';
const empty = () => ({placements: []});
let data, name, solution = empty(), score, running = false, locked = false, polling, version = 0, pollId = 0;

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
  for (const id of ['preset', 'input', 'seconds', 'seed', 'submission'])
    $(id).disabled = running || locked;
  $('run').disabled = running || locked || !data;
  $('stop').disabled = !running || locked;
}

function color(i) {
  return 'hsl(' + ((i * 137.5 + 155) % 360) + ' 45% 56%)';
}

function draw() {
  const svg = $('cloth');
  svg.setAttribute('viewBox', '0 0 ' + data.L + ' ' + data.W);
  svg.replaceChildren();
  $('legend').replaceChildren();
  const types = new Map(data.pieces.map((piece, i) => [piece.id, {piece, color: color(i)}]));
  for (const [id, t] of types) {
    const label = document.createElement('span'), mark = document.createElement('i');
    mark.className = 'swatch';
    mark.style.backgroundColor = t.color;
    label.append(mark, id);
    $('legend').append(label);
  }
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
    shape.setAttribute('fill', t.color);
    shape.setAttribute('stroke', '#284b40');
    shape.setAttribute('stroke-width', '.6');
    shape.setAttribute('vector-effect', 'non-scaling-stroke');
    const title = document.createElementNS(ns, 'title');
    title.textContent = p.piece_id + ' · bộ ' + p.set_id;
    shape.append(title);
    svg.append(shape);
  }
  $('sets').textContent = score.n;
  $('wa').textContent = fmt(score.WA);
  $('util').textContent = fmt(score.usage * 100) + '%';
  $('empty').hidden = score.n > 0;
  $('download').disabled = !score.n;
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
  solution = empty();
  score = grade(data, solution);
  $('meta').textContent = name + ' · ' + fmt(data.L) + ' × ' + fmt(data.W) + ' mm · ' + data.pieces.length + ' loại mảnh';
  $('status').textContent = 'Sẵn sàng chạy';
  for (const id of ['elapsed', 'log', 'report']) $(id).textContent = '';
  draw();
}

async function choosePreset() {
  locked = true;
  updateControls();
  try { load(await api('/tests/' + $('preset').value), $('preset').value); }
  catch (error) { $('status').textContent = error.message; }
  finally { locked = false; updateControls(); }
}

function renderProgress(progress) {
  version = progress.version;
  $('elapsed').textContent = fmt(progress.elapsed) + ' giây';
  $('log').textContent = progress.log.join('\n');
  if (progress.layout) {
    const mark = grade(data, progress.layout);
    if (mark.valid && mark.n >= score.n) {
      score = mark;
      solution = progress.layout;
      draw();
    } else if (!mark.valid) {
      $('report').textContent = 'Bố cục thử bị loại · ' + mark.errors.join(' · ');
    }
  }
  running = !progress.done;
  $('status').textContent = progress.done
    ? 'Lượt chạy ' + progress.reason + ' · ' + score.n + ' bộ hợp lệ'
    : 'Đang tìm kiếm · Đã lưu ' + score.n + ' bộ hợp lệ';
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

$('run').onclick = async () => {
  if (!$('seconds').reportValidity() || !$('seed').reportValidity()) return;
  locked = true;
  updateControls();
  try {
    await api('/api/run', {data, seconds: $('seconds').valueAsNumber, seed: $('seed').valueAsNumber});
    solution = empty();
    score = grade(data, solution);
    version = 0;
    running = true;
    $('report').textContent = '';
    $('status').textContent = 'Đang chạy bộ xếp v2…';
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

$('preset').onchange = choosePreset;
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
    $('report').textContent = result.valid ? 'Hợp lệ · ' + result.n + ' bộ' : result.errors.join(' · ');
    if (result.valid) { solution = candidate; score = result; draw(); }
  } catch (error) { $('report').textContent = error.message; }
  event.target.value = '';
};
$('download').onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(solution)], {type:'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = name.replace(/\.json$/i, '') + '-v2-placements.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

(async () => {
  try {
    for (const file of await api('/api/presets')) $('preset').add(new Option(file.replace(/\.json$/i, ''), file));
    $('preset').value = 'set_000499.json';
    await choosePreset();
  } catch (error) { $('status').textContent = error.message; updateControls(); }
})();
