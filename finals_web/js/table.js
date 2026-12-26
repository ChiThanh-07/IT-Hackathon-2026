// Bàn cắt 3D: máy quay, tấm vải của sơ đồ đang mở và việc chọn, kéo chi tiết.

import * as THREE from "three";
import { OrbitControls } from "../vendor/OrbitControls.js";
import { Cloth, Lines, Pieces, Stage, Tape, TOP, clamp, ease, hidden } from "./cloth.js";
import { markerLength, outline } from "./plan.js";

const IDLE_LENGTH = 3000;  // Chiều dài vải (mm) khi chưa có sơ đồ.
const SPARE = 300;  // Phần vải chừa sau sơ đồ, để thấy mép cuối và kéo chi tiết ra.
const still = matchMedia("(prefers-reduced-motion: reduce)");
const raycaster = new THREE.Raycaster();

export class Table {
  constructor(canvas) {
    this.canvas = canvas;
    this.stage = new Stage(canvas);
    this.controls = new OrbitControls(this.stage.camera, canvas);
    Object.assign(this.controls, { zoomToCursor: true, minDistance: 0.08, maxDistance: 45, maxPolarAngle: 1.45, rotateSpeed: 0.6 });
    this.controls.addEventListener("change", () => { this.dirty = true; });
    this.controls.addEventListener("start", () => { this.flight = null; });
    this.top = false;
    this.placed = [];
    this.bad = new Set();
    new ResizeObserver(() => { this.stage.resize(); this.fit(true); }).observe(canvas);
    const loop = (now) => { this.tick(now); requestAnimationFrame(loop); };
    requestAnimationFrame(loop);
  }

  /** Dựng rập của đề mới; `counts[loại]` là số chi tiết nhiều nhất trên một sơ đồ. */
  setProblem(problem, counts) {
    this.problem = problem;
    this.counts = counts;
    this.reset();
    this.pieces?.dispose();
    this.setCloth(IDLE_LENGTH);
    this.pieces = new Pieces(this.stage, problem.types, counts);
    this.animate(this.pieces.current, this.pieces.floating(problem.W, problem.sizes[0]), { duration: 1100, stagger: 0.4 });
    this.fit(true);
  }

  setCloth(length) {
    if (this.cloth && this.stage.length === length && this.stage.width === this.problem.W) return false;
    this.cloth?.dispose();
    this.tape?.dispose();
    this.stage.setFabric(length, this.problem.W);
    this.stage.lightArea(0, Math.max(0.6, (Math.hypot(length, this.problem.W) / 2000) * 1.15));
    this.cloth = new Cloth(this.stage);
    this.tape = new Tape(this.stage);
    if (this.pieces) this.pieces.length = length;
    this.cloth.showWaste(this.waste);
    return true;
  }

  animate(start, end, { duration, ...options }) {
    this.motion = { start, end, options, duration: still.matches ? 1 : duration, from: performance.now() };
  }

  reset() {
    this.selected = null;
    this.bad = new Set();
    this.placed = [];
    this.endLine?.dispose();
    this.picks?.dispose();
    this.endLine = this.picks = null;
    this.setWaste(false);
  }

  /** Cho chi tiết bay từ chỗ đang đứng sang các vị trí trong `placed`. */
  show(placed, duration = 1800) {
    const need = this.counts.slice().fill(0);
    for (const piece of placed) need[piece.type]++;
    if (need.some((count, type) => count > this.counts[type])) this.setProblem(this.problem, this.counts.map((count, type) => Math.max(count, need[type])));
    this.placed = placed;
    this.selected = null;
    const resized = this.measure();
    const { length, width } = this.stage;
    const [start, end] = this.pieces.arrange(this.pieces.current, placed, (type, target) => ({
      ...hidden(target.x + 260, width + 520, 620), a: target.a, tx: 0.9, ty: -0.4,
    }));
    this.animate(start, end, { duration, stagger: 0.55, order: (a, b) => (b.s ? b.x : a.x) / length });
    this.paint();
    if (resized) this.fit(false);
  }

  /** Cắt lại vải theo chiều dài sơ đồ và vẽ vạch cuối. Trả true khi khổ vải trên bàn đổi. */
  measure() {
    const end = markerLength(this.problem, this.placed);
    const resized = this.setCloth(Math.max(600, Math.ceil((end + SPARE) / 100) * 100));
    this.endLine?.dispose();
    this.endLine = new Lines(this.stage, [[[end, -40], [end, this.problem.W + 40]]], { color: "#D8483F", front: true });
    return resized;
  }

  /** Vẽ lại sau khi sửa tọa độ tại chỗ, không có hoạt cảnh. */
  refresh() {
    this.pieces.sync();
    this.paint();
  }

  setWaste(on) {
    this.waste = on;
    this.cloth?.showWaste(on);
    this.paint();
  }

  /** Vàng: đang chọn hoặc đã khóa. Đỏ: đang chồng nhau. */
  paint() {
    this.picks?.dispose();
    this.picks = null;
    if (this.pieces) {
      this.pieces.tint(({ pose }) => {
        if (this.waste) return "#343c5c";
        if (pose && this.bad.has(pose)) return "#ff6a55";
        if (pose && pose === this.selected) return "#fff2b8";
        return pose?.locked ? "#a9b0c8" : "#ffffff";
      });
      const marked = this.placed.filter((piece) => piece === this.selected || piece.locked);
      if (marked.length && !this.waste) this.picks = new Lines(this.stage, marked.map((piece) => outline(this.problem, piece)), { front: true });
    }
    this.dirty = true;
  }

  /** Đặt máy quay vừa đủ thấy tấm vải. */
  fit(instant) {
    const { stage } = this;
    const tilt = this.top ? 0.0005 : 0.62, low = -130;
    const direction = new THREE.Vector3(0, Math.cos(tilt), Math.sin(tilt));
    const corners = [[-110, low], [stage.length + 30, low], [-110, stage.width + 60], [stage.length + 30, stage.width + 60]].map(([x, y]) => stage.world(x, y));
    const target = stage.world(stage.length / 2, (stage.width + low) / 2);
    const probe = stage.camera.clone();
    const fits = (distance) => {
      probe.position.copy(target).addScaledVector(direction, distance);
      probe.lookAt(target);
      probe.updateMatrixWorld();
      return corners.every((corner) => {
        const { x, y } = corner.clone().project(probe);
        return Math.abs(x) < 0.95 && Math.abs(y) < 0.72;
      });
    };
    let near = 0.05, far = 44;
    for (let i = 0; i < 24; i++) {
      const middle = (near + far) / 2;
      if (fits(middle)) far = middle; else near = middle;
    }
    this.controls.mouseButtons.LEFT = this.top ? THREE.MOUSE.PAN : THREE.MOUSE.ROTATE;
    this.flight = {
      from: performance.now(), duration: instant || still.matches ? 0 : 900, position: target.clone().addScaledVector(direction, far), target,
      start: stage.camera.position.clone(), aim: this.controls.target.clone(),
    };
  }

  setTop(on) {
    this.top = on;
    this.fit(false);
  }

  aim(event) {
    const box = this.canvas.getBoundingClientRect();
    raycaster.setFromCamera(new THREE.Vector2(((event.clientX - box.left) / box.width) * 2 - 1, 1 - ((event.clientY - box.top) / box.height) * 2), this.stage.camera);
  }

  /** Chi tiết dưới con trỏ, hoặc null. */
  pieceAt(event) {
    if (!this.pieces || this.motion || !this.placed.length) return null;
    this.aim(event);
    const index = this.pieces.pick(raycaster);
    return index < 0 ? null : this.pieces.current[index].pose ?? null;
  }

  /** Điểm (mm) trên mặt vải dưới con trỏ. */
  pointAt(event) {
    this.aim(event);
    const hit = raycaster.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -TOP / 1000), new THREE.Vector3());
    return hit && [hit.x * 1000 + this.stage.length / 2, this.stage.width / 2 - hit.z * 1000];
  }

  tick(now) {
    if (this.motion) {
      const { start, end, from, duration, options } = this.motion;
      const t = clamp((now - from) / duration);
      this.pieces.blend(start, end, t, options);
      this.dirty = true;
      if (t === 1) {
        this.motion = null;
        this.paint();
      }
    }
    if (this.flight) {
      const { from, duration, position, target, start, aim } = this.flight;
      const t = duration ? ease(clamp((now - from) / duration)) : 1;
      this.stage.camera.position.lerpVectors(start, position, t);
      this.controls.target.lerpVectors(aim, target, t);
      if (t === 1) this.flight = null;
      this.controls.update();
      this.dirty = true;
    }
    if (this.dirty) {
      this.dirty = false;
      this.stage.render();
    }
  }
}
