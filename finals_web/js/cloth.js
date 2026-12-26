// Cảnh 3D của bàn cắt: vải denim, mảnh rập, thước dây và ánh sáng.
// Mọi thứ trong `stage.table` dùng mm của đề: x theo chiều dài, y theo khổ vải, z hướng lên.

import * as THREE from "three";
import { RoomEnvironment } from "../vendor/RoomEnvironment.js";
import { TILE, denim } from "./fabric.js";

const INK = "#141C3A", TAPE = "#F5C53D", CHALK = "#F08A7B";
const THICKNESS = 9;  // Dày hơn vải thật để nhìn rõ cạnh mảnh.
const REST = 2;
const CORE = 105;  // Bán kính lõi cuộn vải.
export const TOP = REST + THICKNESS;

export const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
export const lerp = (a, b, t) => a + (b - a) * t;
export const span = (value, from, to) => clamp((value - from) / (to - from));
export const ease = (t) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
export const easeOut = (t) => 1 - (1 - t) ** 3;

export class Stage {
  constructor(canvas) {
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFShadowMap;
    this.renderer.toneMapping = THREE.NeutralToneMapping;
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(30, 1, 0.02, 60);
    const generator = new THREE.PMREMGenerator(this.renderer);
    this.scene.environment = generator.fromScene(new RoomEnvironment(), 0.04).texture;
    this.scene.environmentIntensity = 0.55;
    generator.dispose();

    this.sun = new THREE.DirectionalLight("#fff6e6", 2.3);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.004;
    this.sun.shadow.radius = 4;
    this.scene.add(this.sun, this.sun.target);
    this.lightArea(0, 3.6);

    const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.ShadowMaterial({ color: INK, opacity: 0.2 }));
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -0.004;
    floor.receiveShadow = true;
    this.scene.add(floor);

    this.table = new THREE.Group();
    this.table.rotation.x = -Math.PI / 2;
    this.table.scale.setScalar(0.001);
    this.scene.add(this.table);
    this.setFabric(6000, 1500);
  }

  setFabric(length, width) {
    this.length = length;
    this.width = width;
    this.table.position.set(-length / 2000, 0, width / 2000);
  }

  /** Đặt vùng đổ bóng quanh x (m) với bán kính cho trước; vùng nhỏ cho bóng nét hơn. */
  lightArea(x, radius) {
    this.sun.shadow.normalBias = Math.min(0.004, radius * 0.002);
    this.sun.position.set(x - 2.6, 5.5, 2.4);
    this.sun.target.position.set(x, 0, 0);
    const camera = this.sun.shadow.camera;
    Object.assign(camera, { left: -radius, right: radius, top: radius, bottom: -radius, near: 0.5, far: 14 });
    camera.updateProjectionMatrix();
  }

  /** Vị trí (m) của một điểm trên mặt vải. */
  world(x, y, z = 0) {
    return new THREE.Vector3((x - this.length / 2) / 1000, z / 1000, (this.width / 2 - y) / 1000);
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.renderer.domElement;
    if (!width || !height) return;
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 1.75));
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
  }

  render() {
    this.renderer.render(this.scene, this.camera);
  }
}

function canvasTexture(width, height, draw, repeat = false) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  draw(canvas.getContext("2d"), width, height);
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 8;
  texture.colorSpace = THREE.SRGBColorSpace;
  if (repeat) texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

/** Vân chéo denim bằng ảnh xám, để nhân với màu vải. */
function drawTwill(context, size, contrast) {
  const image = context.createImageData(size, size);
  const rib = size / 32;
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const streak = Array.from({ length: size }, () => random() * 0.12);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const yarn = Math.sin((((x + y * 2) % rib) / rib) * Math.PI);
      const value = 255 * (1 - contrast * (0.75 - 0.75 * yarn + streak[x] + random() * 0.22));
      image.data.set([value, value, value, 255], (y * size + x) * 4);
    }
  }
  context.putImageData(image, 0, 0);
}

/**
 * Tấm denim có thể cuộn lại. `shape({ open, wave, time })`: `open` là số mm đã trải phẳng,
 * phần còn lại quấn thành lõi ở đầu phải; `wave` cho phần đã trải gợn sóng.
 */
export class Cloth {
  constructor(stage) {
    this.group = new THREE.Group();
    stage.table.add(this.group);
    this.length = stage.length;
    this.width = stage.width;
    const repeat = [this.length / TILE, this.width / TILE];
    this.front = denim({ repeat });
    this.weave = this.front.map;
    // Khi soi vải thừa: nền trắng để màu hồng phấn không bị chàm át.
    this.plain = canvasTexture(4, 4, (context) => { context.fillStyle = "#fff"; context.fillRect(0, 0, 4, 4); }, true);
    const back = denim({ repeat, back: true, side: THREE.BackSide });
    const edge = new THREE.MeshStandardMaterial({ color: "#F4F1EA", roughness: 0.9, side: THREE.DoubleSide });
    const thread = new THREE.MeshStandardMaterial({ color: "#D8483F", roughness: 0.9, side: THREE.DoubleSide });
    this.strips = [];
    this.strip(0, this.width, [this.front, back]);
    // Biên vải trắng chỉ đỏ nằm ngoài khổ dùng được, như vải bò dệt khổ hẹp.
    for (const [low, high] of [[-26, 0], [this.width, this.width + 26]]) {
      this.strip(low, high, [edge]);
      this.strip((low + high) / 2 - 3, (low + high) / 2 + 3, [thread], 1.2);
    }
    // Ống lõi giữa cuộn vải, chỉ hiện khi vải còn quấn.
    this.core = new THREE.Mesh(new THREE.CylinderGeometry(CORE - 4, CORE - 4, this.width + 90, 40),
      new THREE.MeshStandardMaterial({ color: "#D9B48A", roughness: 0.85 }));
    this.core.castShadow = true;
    this.group.add(this.core);
    this.shape({ open: this.length });
  }

  strip(y0, y1, materials, lift = 0) {
    const segments = 460;
    const geometry = new THREE.BufferGeometry();
    const uv = [], index = [];
    for (let i = 0; i <= segments; i++) {
      uv.push(i / segments, y0 / this.width, i / segments, y1 / this.width);
      if (i < segments) index.push(2 * i, 2 * i + 2, 2 * i + 1, 2 * i + 1, 2 * i + 2, 2 * i + 3);
    }
    for (const name of ["position", "normal"]) {
      geometry.setAttribute(name, new THREE.BufferAttribute(new Float32Array((segments + 1) * 6), 3));
    }
    geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    geometry.setIndex(index);
    materials.forEach((material, i) => {
      const mesh = new THREE.Mesh(geometry, material);
      mesh.receiveShadow = true;
      mesh.castShadow = i === 0;
      mesh.frustumCulled = false;
      this.group.add(mesh);
    });
    this.strips.push({ geometry, segments, y0, y1, lift });
  }

  shape({ open, wave = 0, time = 0 }) {
    const layer = 7.5;  // Khoảng cách giữa hai lớp vải quanh lõi.
    // Chiều dài xoắn ốc từ bán kính CORE tới R là π(R² − CORE²)/layer.
    const radius = Math.sqrt(CORE ** 2 + (Math.max(0, this.length - open) * layer) / Math.PI);
    this.core.visible = open < this.length - 1;
    this.core.position.set(open, this.width / 2, radius);
    const point = (s) => {
      if (s <= open) {
        const away = open - s;
        const swing = wave * Math.min(1, away / 420) * 52, phase = away / 190 - time * 1.1;
        return [s, swing * Math.sin(phase), (swing * Math.cos(phase)) / 190, 1];
      }
      const rest = Math.sqrt(Math.max(CORE ** 2, radius ** 2 - ((s - open) * layer) / Math.PI));
      const theta = ((radius - rest) * 2 * Math.PI) / layer;
      return [open + rest * Math.sin(theta), radius - rest * Math.cos(theta), -Math.sin(theta), Math.cos(theta)];
    };
    for (const { geometry, segments, y0, y1, lift } of this.strips) {
      const { position, normal } = geometry.attributes;
      for (let i = 0; i <= segments; i++) {
        const [x, z, nx, nz] = point((i / segments) * this.length);
        const size = Math.hypot(nx, nz), ux = nx / size, uz = nz / size;
        [y0, y1].forEach((y, side) => {
          position.setXYZ(2 * i + side, x + ux * lift, y, z + uz * lift);
          normal.setXYZ(2 * i + side, ux, 0, uz);
        });
      }
      position.needsUpdate = normal.needsUpdate = true;
    }
  }

  /** Soi vải thừa: nhuộm hồng phần vải không bị mảnh nào che. */
  showWaste(on) {
    this.front.color.set(on ? CHALK : "#ffffff");
    this.front.map = on ? this.plain : this.weave;
  }

  dispose() {
    this.group.removeFromParent();
    this.group.children.forEach((mesh) => { mesh.geometry.dispose(); mesh.material.map?.dispose(); mesh.material.dispose(); });
  }
}

/** Thước dây vàng dọc mép dưới và mép trái, số tính bằng mm. */
export class Tape {
  constructor(stage) {
    this.group = new THREE.Group();
    stage.table.add(this.group);
    const size = 74, piece = 2000;
    for (const [total, vertical] of [[stage.length, false], [stage.width, true]]) {
      for (let start = 0; start < total; start += piece) {
        const extent = Math.min(piece, total - start);
        const mesh = new THREE.Mesh(new THREE.PlaneGeometry(extent, size),
          new THREE.MeshStandardMaterial({ map: this.texture(start, extent), roughness: 0.6 }));
        mesh.receiveShadow = true;
        const middle = start + extent / 2;
        if (vertical) {
          mesh.rotation.z = Math.PI / 2;
          mesh.position.set(-18 - size / 2, middle, 3);
        } else mesh.position.set(middle, -44 - size / 2, 3);
        this.group.add(mesh);
      }
    }
  }

  texture(start, extent) {
    return canvasTexture(Math.ceil((4096 * extent) / 2000), 152, (context, width, height) => {
      const unit = width / extent;
      context.fillStyle = TAPE;
      context.fillRect(0, 0, width, height);
      context.fillStyle = INK;
      for (let mm = 0; mm <= extent; mm += 10) {
        const major = mm % 100 === 0;
        context.fillRect(mm * unit - (major ? 2.5 : 1), 0, major ? 5 : 2, height * (major ? 0.42 : mm % 50 ? 0.17 : 0.3));
      }
      context.font = "700 62px 'Bricolage Grotesque'";
      context.textBaseline = "bottom";
      for (let mm = 0; mm < extent; mm += 100) {
        if ((start + mm) % 500 === 0) context.fillText((start + mm).toLocaleString("vi-VN"), mm * unit + 12, height - 4);
      }
    });
  }

  dispose() {
    this.group.removeFromParent();
    this.group.children.forEach((mesh) => { mesh.geometry.dispose(); mesh.material.map.dispose(); mesh.material.dispose(); });
  }
}

const shapeFrom = (points, cx, cy) => new THREE.Shape(points.map(([x, y]) => new THREE.Vector2(x - cx, y - cy)));

/** Mặt mảnh rập: vân vải, đường may lùi vào trong, mũi tên chỉ chiều, mã và cỡ. */
function pieceTexture({ box, points, color, id, size }) {
  const scale = Math.min(1.6, 480 / Math.max(box.w, box.h));
  const width = Math.max(8, Math.ceil(box.w * scale)), height = Math.max(8, Math.ceil(box.h * scale));
  return canvasTexture(width, height, (context) => {
    const twill = document.createElement("canvas");
    twill.width = twill.height = 128;
    const brush = twill.getContext("2d");
    drawTwill(brush, 128, 0.16);
    brush.globalCompositeOperation = "multiply";
    brush.fillStyle = color;
    brush.fillRect(0, 0, 128, 128);
    const cloth = context.createPattern(twill, "repeat");
    context.fillStyle = cloth;
    context.fillRect(0, 0, width, height);

    const path = new Path2D();
    points.forEach(([x, y], i) => path[i ? "lineTo" : "moveTo"]((x - box.x0) * scale, (box.y1 - y) * scale));
    path.closePath();
    const stroke = (style, lineWidth, alpha, dash = []) => {
      Object.assign(context, { strokeStyle: style, lineWidth, globalAlpha: alpha, lineJoin: "round" });
      context.setLineDash(dash);
      context.stroke(path);
    };
    // Nét đứt to bị nét màu vải nhỏ hơn phủ lên, còn lại đúng đường may cách mép `inset`.
    const inset = Math.min(11, Math.min(box.w, box.h) * 0.09) * scale;
    stroke(INK, 2 * inset + 2.4, 0.6, [inset * 0.9, inset * 0.6]);
    stroke(cloth, 2 * inset - 1, 1);
    stroke(INK, 2.4, 0.85);

    // Mã mảnh chỉ vẽ khi tâm khung bao nằm trong mảnh và còn đủ chỗ.
    if (Math.min(width, height) < 46 || !context.isPointInPath(path, width / 2, height / 2)) return;
    context.translate(width / 2, height / 2);
    if (height > width * 1.25) context.rotate(-Math.PI / 2);
    const long = Math.max(width, height), font = clamp(Math.min(width, height) * 0.2, 13, 34);
    Object.assign(context, { globalAlpha: 0.72, fillStyle: INK, strokeStyle: INK, lineWidth: 2, textAlign: "center" });
    context.font = `700 ${font}px 'Bricolage Grotesque'`;
    context.fillText(`${id} ${size}`, 0, -font * 0.35, long * 0.6);
    const arm = Math.min(long * 0.24, font * 3), y = font * 0.5;
    context.beginPath();
    context.moveTo(-arm, y);
    context.lineTo(arm, y);
    // Mũi tên một đầu: chỉ +x khi chi tiết ở 0°, chỉ -x khi xoay 180°.
    context.moveTo(arm - 9, y - 6);
    context.lineTo(arm, y);
    context.lineTo(arm - 9, y + 6);
    context.stroke();
  });
}

const scratch = { matrix: new THREE.Matrix4(), position: new THREE.Vector3(), turn: new THREE.Quaternion(), size: new THREE.Vector3(), euler: new THREE.Euler() };
const shortest = (angle) => Math.atan2(Math.sin(angle), Math.cos(angle));

export const hidden = (x, y, z = 300) => ({ x, y, z, a: 0, tx: 0, ty: 0, s: 0, set: 0 });

/** Chi tiết ở bàn cắt: màu rõ theo cỡ, in mã. Trang giới thiệu dùng CARD và bundle() trong fabric.js. */
const PRINTED = {
  depth: THICKNESS,
  materials: (type) => [
    new THREE.MeshStandardMaterial({ map: pieceTexture(type), roughness: 0.88 }),
    new THREE.MeshStandardMaterial({ color: new THREE.Color(type.color).multiplyScalar(0.62), roughness: 0.95 }),
  ],
};

/**
 * Toàn bộ mảnh rập, mỗi loại một InstancedMesh. Mỗi mảnh có một trạng thái
 * {x, y, z, a, tx, ty, s, set}: tâm khung bao, góc xoay, độ nghiêng, tỉ lệ và số bộ (s = 0 là ẩn).
 * `blend(A, B, t)` vẽ điểm giữa hai mảng trạng thái, nên cuộn trang hay đồng hồ đều điều khiển được.
 */
export class Pieces {
  constructor(stage, types, capacities, look = PRINTED) {
    this.types = types;
    this.length = stage.length;
    this.group = new THREE.Group();
    stage.table.add(this.group);
    this.items = [];
    this.meshes = types.map((type) => {
      const { box, index } = type;
      const geometry = new THREE.ExtrudeGeometry(shapeFrom(type.points, box.cx, box.cy), { depth: look.depth, bevelEnabled: false });
      const { position, uv } = geometry.attributes;
      const { start } = geometry.groups[1];  // Từ đây trở đi là các đỉnh của cạnh bên.
      for (let i = 0; i < position.count; i++) {
        const [x, y] = [position.getX(i), position.getY(i)];
        uv.setXY(i, ...(look.uv ? look.uv([x, y, position.getZ(i)], i >= start) : [x / box.w + 0.5, y / box.h + 0.5]));
      }
      const mesh = new THREE.InstancedMesh(geometry, look.materials(type), capacities[index]);
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.frustumCulled = false;
      mesh.userData.first = this.items.length;
      for (let slot = 0; slot < capacities[index]; slot++) {
        mesh.setColorAt(slot, new THREE.Color("#fff"));
        this.items.push({ type: index, slot });
      }
      this.group.add(mesh);
      return mesh;
    });
    this.current = this.items.map(() => hidden(0, 0));
  }

  /** Xếp mỗi nhóm {type, count} thành hàng rộng tối đa `limit` mm, canh giữa; trả [{type, x, y}] và chiều cao đã dùng. */
  rows(list, limit, gap = 70) {
    const lines = [[]];
    let used = 0;
    for (const type of list) {
      const { w, h } = this.types[type].box;
      if (used && used + w > limit) { lines.push([]); used = 0; }
      lines.at(-1).push({ type, w, h, left: used });
      used += w + gap;
    }
    let y = 0;
    const spots = lines.flatMap((line) => {
      const tall = Math.max(...line.map((spot) => spot.h)), wide = line.at(-1).left + line.at(-1).w;
      const middle = y + tall / 2;
      y += tall + gap;
      return line.map((spot) => ({ type: spot.type, x: spot.left + spot.w / 2 - wide / 2, y: middle }));
    });
    return { spots, height: y - gap };
  }

  /** Một bộ của cỡ `size` lơ lửng trên mặt vải, hiện khi chưa có bố trí nào. */
  floating(width, size) {
    const list = this.types.filter((type) => type.size === size).flatMap((type) => Array(type.quantity).fill(type.index));
    const { spots, height } = this.rows(list, this.length * 0.72);
    const states = this.items.map(() => hidden(this.length / 2, width / 2));
    const next = this.meshes.map((mesh) => mesh.userData.first);
    const scale = Math.min(1, (width * 0.9) / height);
    spots.forEach((spot, i) => {
      states[next[spot.type]++] = {
        x: this.length / 2 + spot.x * scale, y: width / 2 + (height / 2 - spot.y) * scale, z: 190 + (i % 3) * 45,
        a: Math.sin(i * 2.4) * 0.1, tx: Math.sin(i * 1.7) * 0.16, ty: Math.cos(i * 2.1) * 0.16, s: scale, set: 1,
      };
    });
    return states;
  }

  /** Trạng thái nằm phẳng của một tư thế trong lời giải. */
  resting(pose) {
    const { cx, cy } = this.types[pose.type].box;
    const sign = pose.turned ? -1 : 1;
    return { x: pose.x + sign * cx, y: pose.y + sign * cy, z: REST, a: pose.turned ? Math.PI : 0, tx: 0, ty: 0, s: 1, set: pose.set, pose };
  }

  /**
   * Ghép mảnh đang có với tư thế mới cùng loại ở gần nhất. Mảnh thừa bay lên và biến mất,
   * mảnh thiếu xuất phát từ `spawn(type, target)`. Trả về [trạng thái đầu, trạng thái cuối].
   */
  arrange(from, poses, spawn) {
    const start = from.slice(), end = new Array(this.items.length);
    const waiting = this.types.map(() => []);
    for (const pose of poses) waiting[pose.type].push(this.resting(pose));
    this.meshes.forEach((mesh, type) => {
      const slots = Array.from({ length: mesh.instanceMatrix.count }, (_, i) => mesh.userData.first + i);
      const unused = slots.filter((i) => start[i].s === 0);
      const visible = slots.filter((i) => start[i].s > 0);
      const targets = waiting[type];
      let pairs = [];
      if (visible.length * targets.length > 150000) {
        // Hàng trăm mảnh cùng loại: ghép theo thứ tự x, đủ gần và không phải xét mọi cặp.
        visible.sort((a, b) => start[a].x - start[b].x);
        const order = targets.map((_, j) => j).sort((a, b) => targets[a].x - targets[b].x);
        pairs = order.slice(0, visible.length).map((j, k) => [0, visible[k], j]);
      } else {
        for (const i of visible) {
          targets.forEach((target, j) => pairs.push([(start[i].x - target.x) ** 2 + (start[i].y - target.y) ** 2, i, j]));
        }
        pairs.sort((a, b) => a[0] - b[0]);
      }
      const taken = new Set();
      for (const [, i, j] of pairs) {
        if (end[i] || taken.has(j)) continue;
        end[i] = waiting[type][j];
        taken.add(j);
      }
      waiting[type].forEach((target, j) => {
        if (taken.has(j)) return;
        const i = unused.shift();
        start[i] = { ...spawn(type, target), s: 0 };
        end[i] = target;
      });
      for (const i of slots) end[i] ??= { ...start[i], z: start[i].z + 260, s: 0, pose: null };
    });
    return [start, end];
  }

  /**
   * Vẽ giữa hai mảng trạng thái. `stagger` trải thời điểm khởi hành theo
   * `order(a, b)` từ 0 đến 1 (mặc định theo x), `arc` là độ cao đường bay (mm).
   */
  blend(start, end, t, { stagger = 0.5, arc = 260, order = (a, b) => (b.s ? b.x : a.x) / this.length } = {}) {
    const { matrix, position, turn, size, euler } = scratch;
    this.items.forEach((item, i) => {
      const a = start[i], b = end[i];
      let state = t <= 0 ? a : b;
      if (a !== b && t > 0 && t < 1) {
        const lead = clamp(order(a, b)) * stagger;
        const u = ease(span(t, lead, lead + 1 - stagger));
        const travel = Math.min(1, Math.hypot(b.x - a.x, b.y - a.y) / 500 + Math.abs(a.s - b.s));
        state = {
          x: lerp(a.x, b.x, u), y: lerp(a.y, b.y, u), z: lerp(a.z, b.z, u) + Math.sin(Math.PI * u) * arc * travel,
          a: a.a + shortest(b.a - a.a) * u, tx: lerp(a.tx, b.tx, u), ty: lerp(a.ty, b.ty, u),
          s: a.s && b.s ? lerp(a.s, b.s, u) : b.s ? b.s * clamp(u * 6) : a.s * (1 - clamp(u * 1.6)),
          set: b.s ? b.set : a.set, pose: b.s ? b.pose : a.pose,
        };
      }
      this.current[i] = state;
      position.set(state.x, state.y, state.z);
      turn.setFromEuler(euler.set(state.tx, state.ty, state.a, "XYZ"));
      size.setScalar(state.s || 1e-6);
      this.meshes[item.type].setMatrixAt(item.slot, matrix.compose(position, turn, size));
    });
    for (const mesh of this.meshes) {
      mesh.instanceMatrix.needsUpdate = true;
      mesh.boundingSphere = null;
    }
  }

  /** Vẽ lại mọi mảnh đúng theo `pose` hiện tại của nó, dùng khi kéo hoặc xoay tay. */
  sync() {
    const next = this.current.map((state) => (state.pose ? this.resting(state.pose) : state));
    this.blend(next, next, 1);
  }

  /** Nhân màu từng mảnh: `tone(state, index)` trả màu CSS, trắng là giữ nguyên. */
  tint(tone) {
    const color = new THREE.Color();
    this.items.forEach((item, i) => this.meshes[item.type].setColorAt(item.slot, color.set(tone(this.current[i], i))));
    for (const mesh of this.meshes) mesh.instanceColor.needsUpdate = true;
  }

  /** Chỉ số mảnh dưới con trỏ, hoặc -1. */
  pick(raycaster) {
    const hit = raycaster.intersectObjects(this.meshes, false)[0];
    return hit ? hit.object.userData.first + hit.instanceId : -1;
  }

  dispose() {
    this.group.removeFromParent();
    for (const mesh of this.meshes) {
      mesh.geometry.dispose();
      mesh.material.forEach((material) => { material.map?.dispose(); material.dispose(); });
      mesh.dispose();
    }
  }
}

/** Các đoạn thẳng trên mặt vải; `draw(t)` vẽ dần từ đoạn đầu. */
export class Lines {
  constructor(stage, outlines, { color = TAPE, z = TOP + 1.5, front = false } = {}) {
    const points = outlines.flatMap((polygon) => polygon.flatMap(([x, y], i) => {
      const [u, v] = polygon[(i + 1) % polygon.length];
      return [x, y, 0, u, v, 0];
    }));
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    this.segments = points.length / 6;
    this.mesh = new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({ color, depthTest: !front }));
    this.mesh.position.z = z;
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = front ? 5 : 0;
    stage.table.add(this.mesh);
  }

  draw(t) {
    this.mesh.geometry.setDrawRange(0, 2 * Math.round(t * this.segments));
  }

  dispose() {
    this.mesh.removeFromParent();
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}
