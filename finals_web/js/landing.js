// Trang giới thiệu: một cảnh 3D chạy theo thanh cuộn, từ cây vải tới chồng chi tiết đã cắt.
// Sơ đồ và số liệu là kết quả thật của phần mềm, lưu trong story.json (xem tools/story.js).

import * as THREE from "three";
import { Pieces, Stage, Tape, clamp, ease, easeOut, hidden, lerp, span } from "./cloth.js";
import { Bolt, CARD, Chalk, Plies, bundle, cardFace, leatherPatch } from "./fabric.js";
import { SIZES, outline, readProblem } from "./plan.js";
import { metres, percent, pieceSvg, ratioText, vi } from "./report.js";

const ORDERS = ["228", "232161", "282626", "44720", "54304", "9968", "IN51", "PPJ-QJM-002-100CT", "V3207-BLUE", "Z80252"];
const SECTIONS = ["cay", "sodo", "lop", "cat", "nhom"];
const STANDING = 760;  // Số mm vải buông ra khi cây vải còn đứng.
const PLY = 1.5;  // Bề dày một lớp vải, mm.

const $ = (id) => document.getElementById(id);
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const load = async (path) => {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
};

/* ------------------------------------------------------------------ tiến độ cuộn */

let tracks = {};
function measure() {
  tracks = Object.fromEntries([...SECTIONS, "chon"].map((id) => [id, { top: $(id).offsetTop, length: $(id).offsetHeight - innerHeight }]));
}
/** 0–1 khi phần ghim của nhịp đang giữ màn hình. */
const progress = (id, y) => clamp((y - tracks[id].top) / Math.max(1, tracks[id].length));
/** 0–1 trong lúc nhịp trượt vào màn hình. */
const entering = (id, y) => clamp((y - tracks[id].top + innerHeight) / innerHeight);

function place(node, opacity, transform = "none") {
  node.style.opacity = opacity;
  node.style.transform = transform;
  node.style.visibility = opacity > 0.005 ? "visible" : "hidden";
}

let story = null, film = null;

function drawText(y) {
  const p = progress("cay", y), away = easeOut(span(p, 0.04, 0.36));
  place($("wLeft"), 1 - span(p, 0.12, 0.34), `translateX(${-away * 24}vw)`);
  place($("wRight"), 1 - span(p, 0.12, 0.34), `translateX(${away * 24}vw)`);
  place($("intro"), 1 - span(p, 0.04, 0.22));
  place($("aside"), 1 - span(p, 0.04, 0.22));
  const next = { sodo: "lop", lop: "cat", cat: "nhom" };
  for (const id of Object.keys(next)) {
    const seen = span(entering(id, y), 0.6, 0.95) * (1 - span(entering(next[id], y), 0.05, 0.4));
    place($(`${id}Text`), seen);
    if ($(`${id}Score`)) place($(`${id}Score`), seen);
  }
  document.body.classList.toggle("on-denim", Boolean(film) && entering("nhom", y) > 0.6 && entering("chon", y) < 0.95);
  if (!story) return;
  const laid = laying(y), layers = Math.round(spreading(y) * story.spreads[0]);
  $("length").textContent = `${metres(story.length * laid, 2)} m`;
  $("layers").textContent = `${layers} lớp`;
  $("products").textContent = `${vi(layers * story.sets)} sản phẩm`;
}

// Hai tiến độ dùng chung cho chữ và cảnh 3D, để con số luôn khớp với hình.
const laying = (y) => span(entering("sodo", y) + progress("sodo", y), 0.75, 1.6);
const spreading = (y) => span(progress("lop", y), 0.04, 0.66);

/* ------------------------------------------------------------------ cảnh 3D */

class Film {
  constructor(problem) {
    const stage = this.stage = new Stage($("film"));
    stage.scene.environmentIntensity = 0.42;
    this.bolt = new Bolt(stage);
    this.tape = new Tape(stage);

    const count = (placed) => problem.types.map((type) => placed.filter((piece) => piece.type === type.index).length);
    const used = count(story.placed);
    this.cards = new Pieces(stage, problem.types, used, CARD);
    this.lone = problem.types.filter((type) => type.size === problem.sizes[0]).flatMap((type) => Array.from({ length: type.quantity }, (_, i) => this.cards.meshes[type.index].userData.first + i));
    const spawn = (type, target) => ({ ...hidden(target.x + 300, target.y + 300, 900), a: target.a + 0.7, tx: 0.8 });
    this.marker = this.cards.arrange(this.cards.current, story.placed, spawn)[1];

    const layers = story.spreads[0];
    this.plies = new Plies(stage, story.length + 40, layers, PLY);
    this.chalk = new Chalk(stage, story.placed.map((piece) => outline(problem, piece)), story.length + 40);
    this.stacks = new Pieces(stage, problem.types, used, bundle(layers, this.plies.height));
    this.whole = this.stacks.arrange(this.stacks.current, story.placed, spawn)[1].map((state) => (state.s ? { ...state, z: 0 } : state));
    // Sau khi cắt, các chồng tách khỏi nhau từ giữa bàn ra và nhấc lên so le.
    this.apart = this.whole.map((state, i) => (state.s ? {
      ...state, x: story.length / 2 + (state.x - story.length / 2) * 1.13, y: 750 + (state.y - 750) * 1.42, z: 20 + ((i * 37) % 11) * 21, a: state.a + Math.sin(i * 5.1) * 0.05,
    } : state));

    this.patch = leatherPatch("Khô Gà Xé Sợi", [...$("members").children].map((node) => node.textContent));
    this.patch.position.set(3000, 750, 0.4);
    this.patch.rotation.z = -0.035;
    stage.table.add(this.patch);

    this.light = { x: 0, y: 0, toX: 0, toY: 0 };
    this.resize();
  }

  resize() {
    this.stage.resize();
    this.frame = this.keyframes();
  }

  /** Ngắm `target` theo hướng `dir`, đủ thấy `wide` × `tall` mét, dời hình đi `shift` phần màn hình. */
  keyframes() {
    const { stage } = this, { camera } = stage;
    const portrait = camera.aspect < 0.85, stacked = camera.aspect <= 1.2;
    const slope = 2 * Math.tan((camera.fov * Math.PI) / 360);
    const shot = (target, dir, wide, tall, shift = [0, 0]) => ({
      target, shift, position: target.clone().addScaledVector(new THREE.Vector3(...dir).normalize(), Math.max(tall / slope, wide / (slope * camera.aspect))),
    });
    const roll = new THREE.Vector3(-0.12, 0.76, 0), middle = stage.world(2800, 750), along = [-0.75, 1, 0.12];
    const over = portrait ? shot(middle, along, 3, 9.4, [0, 0.07]) : shot(middle, [0, 1, 1.05], 6.5, 3.5, [0, 0.13]);
    return {
      hero: shot(roll, [0.05, 0.13, 1], 1.4, stacked ? 4.3 : 2.5, stacked ? [0, 0.03] : [0.02, 0]),
      burst: shot(roll, [0.3, 0.2, 1], stacked ? 1.5 : 2, stacked ? 4.1 : 2.9),
      over,
      // Góc bàn, máy quay thấp: thấy rõ mép từng lớp vải.
      corner: shot(stage.world(portrait ? 170 : 330, 90, 70), [-0.6, 0.5, 1], portrait ? 0.62 : 1.05, 0.86, portrait ? [0, 0.15] : [0.04, 0.31]),
      cut: portrait ? over : shot(stage.world(1500, 700, 90), [-0.42, 0.62, 1], 3.6, 2.1, [0.05, 0.16]),
      patch: shot(stage.world(3000, 750), [0.05, 1, 0.42], 0.13, portrait ? 0.2 : 0.105, [0, 0.01]),
      drift: shot(stage.world(3000, 748), [-0.22, 1, 0.3], 0.118, portrait ? 0.19 : 0.094, [0, 0.01]),
    };
  }

  look(a, b, t) {
    const { camera, renderer } = this.stage, u = ease(clamp(t));
    camera.position.lerpVectors(a.position, b.position, u);
    camera.lookAt(new THREE.Vector3().lerpVectors(a.target, b.target, u));
    const { clientWidth: width, clientHeight: height } = renderer.domElement;
    camera.setViewOffset(width, height, -lerp(a.shift[0], b.shift[0], u) * width, -lerp(a.shift[1], b.shift[1], u) * height, width, height);
  }

  /** Một bộ rập bay quanh cây vải đứng; `out` đẩy các tấm bìa ra xa. */
  orbit(time, out) {
    const states = this.marker.map((state) => ({ ...state, z: 1500, s: 0 }));
    this.lone.forEach((index, k) => {
      const turn = (k / this.lone.length) * Math.PI * 2 + time * 0.13 + out * 0.9, reach = lerp(640, 1050, out) + (k % 3) * 130;
      states[index] = {
        x: 2950 + Math.cos(turn) * reach, y: 750 + Math.sin(turn) * reach * 0.8, z: lerp(190, 130, out) + ((k * 5) % this.lone.length) * lerp(86, 108, out) + Math.sin(time * 0.7 + k * 1.9) * 22,
        a: Math.sin(k * 2.3) * 0.5 + Math.sin(time * 0.4 + k) * 0.1, tx: Math.PI / 2 - 0.25 + Math.sin(k) * 0.2, ty: Math.cos(turn) * 0.5, s: 0.92, set: 1,
      };
    });
    return states;
  }

  /** Cây vải đứng (lay = 0) ngả xuống bàn rồi trải ra. */
  roll(lay, open, time) {
    const key = `${lay}|${open}|${lay < 1 ? time : 0}`;
    if (key === this.rollKey) return;
    this.rollKey = key;
    const { group } = this.bolt;
    group.rotation.x = (1 - lay) * (Math.PI / 2);
    group.position.set((1 - lay) * (3000 - open), (1 - lay) * 850, (1 - lay) * 46 + Math.sin(lay * Math.PI) * 120);
    this.bolt.shape({ open, wave: 1 - lay, time });
  }

  sun(x, radius) {
    if (this.area !== `${x}/${radius}`) {
      this.area = `${x}/${radius}`;
      this.stage.lightArea(x, radius);
      this.home = this.stage.sun.position.clone();
    }
    // Đèn lướt theo con trỏ, để thớ vải và vân da bắt sáng khác đi.
    const { light } = this;
    light.x = lerp(light.x, light.toX, 0.08);
    light.y = lerp(light.y, light.toY, 0.08);
    this.stage.sun.position.set(this.home.x + light.x * 3.4, this.home.y - Math.abs(light.x) * 1.6, this.home.z + light.y * 2.4);
  }

  draw(y, time) {
    const { stage, frame: shots, cards, stacks, plies } = this;
    const p = progress("cay", y), toMarker = entering("sodo", y), toPlies = entering("lop", y), toCut = entering("cat", y), toPatch = entering("nhom", y);
    const patching = toPatch > 0.5;

    const lay = ease(span(p, 0.36, 0.66));
    this.roll(lay, lerp(STANDING, stage.length, ease(span(p, 0.56, 0.98))), time);
    this.bolt.group.visible = patching || toCut < 0.2;
    this.tape.group.visible = !patching && p > 0.9 && toCut < 0.2;
    this.patch.visible = patching;

    // Bìa rập: bay quanh cây vải, xếp thành sơ đồ, rồi nhấc đi để trải vải.
    cards.group.visible = toPlies < 0.98;
    if (toPlies > 0) cards.blend(this.marker, this.lifted ??= this.marker.map((state) => ({ ...state, z: 1500, s: 0 })), span(toPlies, 0, 0.75), { stagger: 0.4, arc: 0 });
    else {
      const laid = laying(y), from = this.orbit(time, easeOut(span(p, 0.04, 0.5)));
      // Trong lúc cây vải ngả xuống, bộ rập lui lên cao để không cắt qua vải.
      const up = ease(span(p, 0.4, 0.7));
      if (up) for (const index of this.lone) from[index].z += up * 900;
      cards.blend(from, this.marker, laid, { stagger: 0.7, arc: 180 });
    }

    // Các lớp vải, nét phấn, rồi các chồng chi tiết.
    const cutting = progress("cat", y), split = toCut > 0.2;
    plies.mesh.visible = toPlies > 0.7 && cutting < 0.3 && !patching;
    if (plies.mesh.visible) {
      // Cắt xong, phần vải vụn quanh các chồng chìm xuống và mờ đi.
      plies.fall(toCut > 0 ? 1 : spreading(y), split ? ease(span(cutting, 0.02, 0.28)) * (plies.height + 30) : 0);
      plies.fade(split ? 1 - span(cutting, 0.06, 0.26) : 1);
    }
    this.chalk.reveal(split || toPlies < 1 ? 0 : span(progress("lop", y), 0.7, 0.98), plies.height + 0.4);
    stacks.group.visible = split && !patching;
    if (stacks.group.visible) stacks.blend(this.whole, this.apart, span(cutting, 0.18, 0.9), { stagger: 0.45, arc: 0 });

    if (patching) this.look(shots.patch, shots.drift, progress("nhom", y));
    else if (toCut > 0) this.look(shots.corner, shots.cut, toCut);
    else if (toPlies > 0) this.look(shots.over, shots.corner, toPlies);
    else if (p < 0.4) this.look(shots.hero, shots.burst, span(p, 0, 0.4));
    else this.look(shots.burst, shots.over, span(p, 0.4, 0.95));

    if (patching) this.sun(0, 0.16);
    else if (toMarker === 0 && p < 0.5) this.sun(0, 2);
    else if (toPlies > 0.6 && toCut < 0.4) this.sun(-2.4, 1.1);
    else this.sun(-0.2, 3.6);

    // Nhòe đi để đổi từ bàn cắt sang miếng da.
    const blur = still ? 0 : (1 - Math.abs(toPatch - 0.5) * 2) * 18;
    $("film").style.filter = blur > 0.3 ? `blur(${blur.toFixed(1)}px)` : "none";
    stage.render();
  }
}

/* ------------------------------------------------------------------ thẻ mã hàng */

function renderTickets(problems) {
  const card = cardFace({ box: { x0: 0, y0: 0, x1: 200, y1: 200, w: 200, h: 200, cx: 100, cy: 100 }, points: [[-90, -90], [-80, -90], [-80, -80]], color: "#E9DBBB", id: "", size: "" });
  document.documentElement.style.setProperty("--card", `url(${card.image.toDataURL("image/jpeg", 0.85)})`);
  $("tickets").replaceChildren(...problems.map((problem, i) => {
    const first = problem.types.filter((type) => type.size === problem.sizes[0]).sort((a, b) => b.area - a.area);
    const item = document.createElement("li"), link = document.createElement("a");
    link.className = "ticket";
    link.href = `ban-cat.html?set=${encodeURIComponent(ORDERS[i])}`;
    link.innerHTML = `<span class="bits">${first.slice(0, 6).map(pieceSvg).join("")}</span><strong>${ORDERS[i]}</strong>` +
      `<span>${vi(SIZES.reduce((total, size) => total + (problem.order[size] ?? 0), 0))} sản phẩm, ${first.reduce((total, type) => total + type.quantity, 0)} chi tiết mỗi bộ</span>`;
    item.append(link);
    return item;
  }));
}

/* ------------------------------------------------------------------ khởi động */

measure();
let shown = scrollY;
const started = performance.now();
function loop(now) {
  // Làm mượt vị trí cuộn; người bật giảm chuyển động thì theo đúng thanh cuộn.
  shown = still || Math.abs(scrollY - shown) < 0.4 ? scrollY : lerp(shown, scrollY, 0.13);
  drawText(shown);
  if (film && entering("chon", shown) < 1) film.draw(shown, still ? 0 : (now - started) / 1000);
  requestAnimationFrame(loop);
}
addEventListener("resize", () => { measure(); film?.resize(); });
addEventListener("pointermove", (event) => {
  if (film && !still) Object.assign(film.light, { toX: (event.clientX / innerWidth) * 2 - 1, toY: (event.clientY / innerHeight) * 2 - 1 });
});

const [data, ...inputs] = await Promise.all([load("js/story.json"), ...ORDERS.map((name) => load(`data/${name}.json`)),
  document.fonts.load("400 60px 'Shrikhand VN'", "Giác"), document.fonts.load("700 20px 'Bricolage Grotesque'")]);
const problems = inputs.slice(0, ORDERS.length).map(readProblem);
story = { ...data, sets: Object.values(data.counts).reduce((a, b) => a + b, 0) };
const words = {
  sets: story.sets, name: story.name, ratio: ratioText(story.counts), use: percent(story.efficiency), layers: story.spreads[0],
  first: vi(story.sets * story.spreads[0]), products: vi(story.order.products), spreads: story.order.spreads,
};
document.querySelectorAll("[data-story]").forEach((node) => { node.textContent = words[node.dataset.story]; });
renderTickets(problems);
measure();
requestAnimationFrame(loop);

try {
  film = new Film(problems[ORDERS.indexOf(story.name)]);
  document.body.classList.add("has-film");
} catch (error) {
  console.warn("Không mở được WebGL, trang chỉ hiện phần chữ.", error);
}
