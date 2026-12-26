// Chất liệu vẽ hoàn toàn bằng mã: denim dệt chéo 3/1, biên vải, bìa rập, phấn may, da, chỉ và đinh tán đồng.
// Kích thước theo mm thật, nên nhìn gần thấy từng sợi, nhìn xa chỉ còn thớ vải đậm nhạt.

import * as THREE from "three";

export const TILE = 36;  // mm vải trong một ô ảnh dệt: 64 sợi dọc
const SLUB = 1500;  // mm vải trong một ô ảnh đậm nhạt
const INK = "#141C3A";

const mix = (a, b, t) => a + (b - a) * t;
const smooth = (t) => t * t * (3 - 2 * t);

/** Bộ sinh số ngẫu nhiên cố định, để lần mở nào vải cũng giống nhau. */
function dice(seed) {
  let state = seed;
  return () => (state = (state * 16807) % 2147483647) / 2147483647;
}

/** Nhiễu mềm lặp lại theo chu kỳ `w` × `h` ô. */
function noise(seed, w, h) {
  const random = dice(seed), grid = Float32Array.from({ length: w * h }, random);
  return (x, y) => {
    const i = Math.floor(x), j = Math.floor(y), u = smooth(x - i), v = smooth(y - j);
    const at = (a, b) => grid[(((b % h) + h) % h) * w + (((a % w) + w) % w)];
    return mix(mix(at(i, j), at(i + 1, j), u), mix(at(i, j + 1), at(i + 1, j + 1), u), v);
  };
}

export function paint(width, height, draw, { color = true, repeat = false } = {}) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  draw(canvas.getContext("2d"), width, height);
  const texture = new THREE.CanvasTexture(canvas);
  texture.anisotropy = 16;
  if (color) texture.colorSpace = THREE.SRGBColorSpace;
  if (repeat) texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  return texture;
}

/** Vẽ từng điểm ảnh; `pixel(x, y)` trả [r, g, b]. */
function pixels(context, width, height, pixel) {
  const image = context.createImageData(width, height);
  for (let y = 0, k = 0; y < height; y++) {
    for (let x = 0; x < width; x++, k += 4) {
      const [r, g, b] = pixel(x, y);
      image.data[k] = r;
      image.data[k + 1] = g;
      image.data[k + 2] = b;
      image.data[k + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
}

/** Đổi bản đồ độ cao (lặp được) thành ảnh pháp tuyến. */
function normals(context, size, height, strength) {
  const at = (x, y) => height[((y + size) % size) * size + ((x + size) % size)];
  pixels(context, size, size, (x, y) => {
    const dx = (at(x - 1, y) - at(x + 1, y)) * strength, dy = (at(x, y + 1) - at(x, y - 1)) * strength;
    const length = Math.hypot(dx, dy, 1);
    return [(dx / length) * 127 + 128, (dy / length) * 127 + 128, 127 / length + 128];
  });
}

/* ------------------------------------------------------------------ denim */

/**
 * Dệt một ô denim. Sợi dọc nhuộm chàm chạy theo chiều dài cây vải, nổi trên ba sợi ngang mộc rồi lặn dưới một,
 * mỗi hàng lệch một sợi nên thành đường chéo. `back` là mặt trái, nơi sợi mộc nổi lên.
 */
function weave(back) {
  const size = 1024, yarns = 64, yarn = size / yarns, random = dice(back ? 91 : 17);
  const warp = Array.from({ length: yarns }, () => 0.72 + random() * 0.5), weft = Array.from({ length: yarns }, () => 0.94 + random() * 0.06);
  const fibre = noise(5, 256, 256), fuzz = noise(23, 512, 512);
  const height = new Float32Array(size * size), colors = new Array(size * size);
  const indigo = [29, 46, 100], ecru = back ? [188, 194, 208] : [168, 176, 200];
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const i = Math.floor(y / yarn), j = Math.floor(x / yarn);
      const across = (y % yarn) / yarn * 2 - 1, along = (x % yarn) / yarn * 2 - 1;
      const step = (i + j) % 4, warpUp = back ? step === 0 : step !== 0;
      let h, tone;
      if (warpUp) {
        // Sợi dọc cong xuống ở hai đầu đoạn nổi, nơi nó sắp lặn dưới sợi ngang.
        const edge = back ? Math.abs(along) : step === 1 ? Math.max(0, -along) : step === 3 ? Math.max(0, along) : 0;
        h = Math.sqrt(Math.max(0, 1 - across * across)) * (1 - 0.45 * edge ** 3);
        // Các xơ xoắn quanh thân sợi.
        const twist = 0.86 + 0.2 * Math.sin((x * 0.5 + y * 1.1) * 0.9 + i) * fibre(x / 6, y / 2);
        tone = indigo.map((channel, c) => channel * warp[i] * twist * (0.5 + 0.62 * h) + (h > 0.9 ? [10, 12, 16][c] : 0));
      } else {
        h = 0.62 * Math.sqrt(Math.max(0, 1 - along * along)) * (1 - 0.3 * Math.abs(across) ** 3);
        const twist = 0.9 + 0.14 * Math.sin((y * 0.5 + x * 1.1) * 0.9 + j);
        tone = ecru.map((channel) => channel * weft[j] * twist * (0.36 + 0.9 * h));
      }
      const lint = fuzz(x / 2, y / 2) - 0.5;
      height[y * size + x] = h + lint * 0.16;
      colors[y * size + x] = tone.map((channel) => channel + lint * 16);
    }
  }
  return {
    map: paint(size, size, (context) => pixels(context, size, size, (x, y) => colors[y * size + x]), { repeat: true }),
    normalMap: paint(size, size, (context) => normals(context, size, height, 2.1), { color: false, repeat: true }),
  };
}

/** Sợi to nhỏ không đều và chỗ nhuộm đậm nhạt: các vệt dài theo sợi dọc, nhìn xa mới thấy. */
function slubs() {
  const width = 512, height = 1024, streak = noise(41, 6, 512), fine = noise(43, 14, 1024), cloud = noise(47, 5, 5);
  return paint(width, height, (context) => pixels(context, width, height, (x, y) => {
    const value = 0.8 + 0.2 * streak((x / width) * 6, y / 2) + 0.14 * fine((x / width) * 14, y) ** 2 + 0.1 * (cloud((x / width) * 5, (y / height) * 5) - 0.5);
    return [value * 218, value * 221, value * 226];
  }), { color: false, repeat: true });
}

const cache = {};
const once = (key, make) => (cache[key] ??= make());

/**
 * Vật liệu denim. UV của hình tính bằng số ô `TILE`; `repeat` dùng khi UV chạy từ 0 tới 1.
 * Các bản vải dùng chung ảnh nên thêm vật liệu gần như không tốn bộ nhớ.
 */
export function denim({ back = false, repeat, side = THREE.FrontSide, color = "#ffffff" } = {}) {
  const base = once(back ? "back" : "face", () => weave(back)), slub = once("slub", slubs);
  const own = (texture) => {
    if (!repeat) return texture;
    const copy = texture.clone();
    copy.repeat.set(...repeat);
    return copy;
  };
  const material = new THREE.MeshPhysicalMaterial({
    color, map: own(base.map), normalMap: own(base.normalMap), normalScale: new THREE.Vector2(0.9, 0.9), roughness: 0.94, side,
    sheen: 0.14, sheenColor: new THREE.Color(back ? "#C3D0EA" : "#5F7CCB"), sheenRoughness: 0.6,
  });
  material.onBeforeCompile = (shader) => {
    shader.uniforms.uSlub = { value: slub };
    // Lấy ảnh mờ hơn một nấc khi nhìn xa, để sợi vải không tạo vân nhiễu với điểm ảnh màn hình.
    const { map_fragment: mapped, normal_fragment_maps: bumped } = THREE.ShaderChunk;
    shader.fragmentShader = "uniform sampler2D uSlub;\n" + shader.fragmentShader
      .replace("#include <normal_fragment_maps>", bumped.replaceAll("vNormalMapUv )", "vNormalMapUv, 1.0 )"))
      .replace("#include <map_fragment>", `${mapped.replaceAll("vMapUv )", "vMapUv, 1.0 )")}\n  diffuseColor.rgb *= texture2D(uSlub, vMapUv * ${(TILE / SLUB).toFixed(5)}).rgb * 1.2;`);
  };
  return material;
}

/** Mép các lớp vải xếp chồng: mỗi lớp một vạch, xơ mộc lấm tấm vì vừa bị cắt. Một ô ảnh là `plies` lớp. */
export const pliesTexture = (plies) => paint(1024, plies * 16, (context, width, height) => {
  const fray = noise(61, 512, plies * 4), run = noise(67, 64, plies);
  pixels(context, width, height, (x, y) => {
    const ply = Math.floor(y / 16), inside = (y % 16) / 16, dark = inside < 0.2 ? 0.32 : 0.75 + 0.3 * Math.sin(inside * Math.PI);
    const thread = fray(x / 2, y / 4) > 0.62 ? 1 : 0, shade = dark * (0.85 + 0.3 * run(x / 16, ply));
    return thread ? [168 * shade, 172 * shade, 180 * shade] : [44 * shade, 60 * shade, 112 * shade];
  });
}, { repeat: true });

/* ------------------------------------------------------------------ cây vải */

const CORE = 52;  // Bán kính lõi giấy, mm.
const LAYER = 7.5;  // Khoảng cách giữa hai vòng vải.
const SELVEDGE = 24;

/** Biên vải: sợi mộc dệt dày, một đường chỉ đỏ, tua ngắn ở mép ngoài. */
const selvedgeTexture = () => paint(1024, 96, (context, width, height) => {
  const fibre = noise(71, 256, 48);
  pixels(context, width, height, (x, y) => {
    const red = y > 40 && y < 52, thread = 0.8 + 0.2 * Math.sin((x + (y % 12 < 6 ? 0 : 5)) * 0.62) * Math.sin(y * 1.04);
    const value = thread * (0.86 + 0.2 * fibre(x / 4, y / 2));
    return (red ? [196, 40, 38] : [236, 232, 222]).map((channel) => channel * value);
  });
}, { repeat: true });

/** Cây denim: phần đầu trải phẳng `open` mm, phần còn lại quấn quanh lõi giấy. Cùng tọa độ mm với Stage.table. */
export class Bolt {
  constructor(stage) {
    this.length = stage.length;
    this.width = stage.width;
    this.group = new THREE.Group();
    stage.table.add(this.group);
    this.sheets = [];
    this.sheet(0, this.width, 18, [denim(), denim({ back: true, side: THREE.BackSide })], (s, y) => [s / TILE, y / TILE]);
    const selvedge = new THREE.MeshStandardMaterial({ map: selvedgeTexture(), roughness: 0.95, side: THREE.DoubleSide });
    this.sheet(-SELVEDGE, 0, 1, [selvedge], (s, y) => [s / 170, -y / SELVEDGE]);
    this.sheet(this.width, this.width + SELVEDGE, 1, [selvedge], (s, y) => [s / 170, (y - this.width) / SELVEDGE]);

    const paper = new THREE.MeshStandardMaterial({ color: "#B08A5E", roughness: 0.9, side: THREE.DoubleSide });
    this.core = new THREE.Mesh(new THREE.CylinderGeometry(CORE - 5, CORE - 5, this.width + 150, 48, 1, true), paper);
    this.core.castShadow = true;
    // Hai đầu cây vải: các vòng quấn nhìn từ cạnh.
    const rings = paint(1024, 1024, (context) => {
      const wobble = noise(83, 24, 64);
      pixels(context, 1024, 1024, (x, y) => {
        const dx = x - 512, dy = y - 512, turn = (Math.atan2(dy, dx) / Math.PI + 1) / 2;
        const ring = Math.hypot(dx, dy) / 11 + turn + wobble(turn * 24, 3) * 0.5, inside = ring % 1;
        const value = inside < 0.22 ? 0.28 : 0.85 + 0.25 * wobble(turn * 24, ring);
        return [214 * value, 211 * value, 202 * value];
      });
    });
    this.ends = [-SELVEDGE, this.width + SELVEDGE].map((y, i) => {
      const disc = new THREE.Mesh(new THREE.RingGeometry(0.2, 1, 72, 1), new THREE.MeshStandardMaterial({ map: rings, roughness: 1 }));
      disc.rotation.x = i ? -Math.PI / 2 : Math.PI / 2;
      disc.userData.y = y;
      return disc;
    });
    this.group.add(this.core, ...this.ends);
    this.shape({ open: this.length });
  }

  sheet(y0, y1, rows, materials, uvAt) {
    const segments = 460, uv = [], index = [], ys = Array.from({ length: rows + 1 }, (_, r) => mix(y0, y1, r / rows));
    for (let i = 0; i <= segments; i++) {
      for (const y of ys) uv.push(...uvAt((i / segments) * this.length, y));
      if (i === segments) break;
      for (let r = 0; r < rows; r++) {
        const a = i * (rows + 1) + r, b = a + rows + 1;
        index.push(a, b, a + 1, a + 1, b, b + 1);
      }
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", new THREE.BufferAttribute(new Float32Array((segments + 1) * (rows + 1) * 3), 3));
    geometry.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    geometry.setIndex(index);
    materials.forEach((material, i) => {
      const mesh = new THREE.Mesh(geometry, material);
      mesh.castShadow = i === 0;
      mesh.receiveShadow = true;
      mesh.frustumCulled = false;
      this.group.add(mesh);
    });
    this.sheets.push({ geometry, segments, ys });
  }

  /** `wave` từ 0 tới 1: phần vải đã buông rủ thành nếp; mép dưới xòe hơn mép trên. */
  shape({ open, wave = 0, time = 0 }) {
    // Chiều dài xoắn ốc từ bán kính CORE tới R là π(R² − CORE²) / LAYER.
    const radius = Math.sqrt(CORE ** 2 + (Math.max(0, this.length - open) * LAYER) / Math.PI);
    const rolled = open < this.length - 1;
    this.core.visible = rolled;
    this.core.position.set(open, this.width / 2, radius);
    for (const disc of this.ends) {
      disc.visible = rolled;
      disc.position.set(open, disc.userData.y, radius);
      disc.scale.setScalar(radius - 2);
    }
    for (const { geometry, segments, ys } of this.sheets) {
      const { position } = geometry.attributes;
      for (let i = 0, k = 0; i <= segments; i++) {
        const s = (i / segments) * this.length;
        if (s > open) {
          const rest = Math.sqrt(Math.max(CORE ** 2, radius ** 2 - ((s - open) * LAYER) / Math.PI)), theta = ((radius - rest) * 2 * Math.PI) / LAYER;
          const x = open + rest * Math.sin(theta), z = radius - rest * Math.cos(theta);
          for (const y of ys) position.setXYZ(k++, x, y, z);
          continue;
        }
        const away = open - s, loose = wave * Math.min(1, away / 380);
        for (const y of ys) {
          const low = 1 - y / this.width;  // 1 ở mép chạm sàn khi cây vải đứng
          const fold = Math.sin(away / 43 - time * 0.6 + low * 0.9) * (17 + 30 * low) + Math.sin(away / 21 + low * 2.6 + time * 0.4) * 6 * low;
          position.setXYZ(k++, s + loose * 14 * Math.sin(away / 41 + low), y, loose * (fold + 24));
        }
      }
      position.needsUpdate = true;
      geometry.computeVertexNormals();
    }
  }
}

/** Các lớp vải trải chồng, mép so le như trải tay. `fall(t)` kéo dần từng lớp ra từ cuối bàn. */
export class Plies {
  constructor(stage, length, count, thickness) {
    Object.assign(this, { count, thickness, height: count * thickness });
    const geometry = new THREE.BoxGeometry(length, stage.width, thickness);
    const { uv, position, normal } = geometry.attributes;
    for (let i = 0; i < uv.count; i++) {
      const across = Math.abs(normal.getX(i)) > 0.5 ? position.getY(i) : position.getX(i);
      uv.setXY(i, across / TILE, (Math.abs(normal.getZ(i)) > 0.5 ? position.getY(i) : position.getZ(i)) / TILE);
    }
    const fray = new THREE.MeshStandardMaterial({ map: pliesTexture(1), roughness: 1 });
    fray.map.repeat.set(0.3, TILE / thickness);
    fray.map.offset.y = 0.5;
    this.mesh = new THREE.InstancedMesh(geometry, [fray, fray, fray, fray, denim(), fray], count);
    this.mesh.castShadow = this.mesh.receiveShadow = true;
    this.mesh.frustumCulled = false;
    const random = dice(29), color = new THREE.Color();
    // Lớp trên cùng vẽ trước: các lớp bị che bên dưới được bỏ qua, không phải tô 80 lần một điểm ảnh.
    this.spots = Array.from({ length: count }, (_, i) => {
      this.mesh.setColorAt(i, color.setScalar(0.86 + random() * 0.2));
      return { x: length / 2 + (random() - 0.5) * 9, y: stage.width / 2 + (random() - 0.5) * 7, z: (count - i - 0.5) * thickness };
    });
    stage.table.add(this.mesh);
    this.fall(0);
  }

  /** Làm mờ dần khi phần vải vụn được dọn đi. */
  fade(opacity) {
    for (const material of new Set(this.mesh.material)) {
      if (material.transparent !== opacity < 1) material.needsUpdate = true;
      Object.assign(material, { opacity, transparent: opacity < 1 });
    }
  }

  fall(t, sink = 0) {
    const matrix = new THREE.Matrix4();
    this.spots.forEach(({ x, y, z }, i) => {
      const u = Math.min(1, Math.max(0, t * (this.count + 7) - (this.count - 1 - i)) / 7);
      this.mesh.setMatrixAt(i, matrix.makeTranslation(x + (1 - u) ** 2 * 3200, y, z + (1 - u) * 70 - sink));
      if (!u) this.mesh.setMatrixAt(i, matrix.makeScale(0, 0, 0));
    });
    this.mesh.instanceMatrix.needsUpdate = true;
  }
}

/* ------------------------------------------------------------------ bìa rập và phấn may */

/** Mặt bìa rập: giấy bồi nhuộm nhạt theo cỡ, đường may bút chì, dấu bấm, lỗ treo, mã và mũi tên canh sợi. */
export function cardFace({ box, points, color, id, size }) {
  const scale = Math.min(1.8, 1024 / Math.max(box.w, box.h)), width = Math.max(16, Math.ceil(box.w * scale)), height = Math.max(16, Math.ceil(box.h * scale));
  return paint(width, height, (context) => {
    const random = dice(id.length * 97 + Math.round(box.w));
    context.fillStyle = "#DCC9A3";
    context.fillRect(0, 0, width, height);
    context.globalAlpha = 0.44;
    context.fillStyle = color;
    context.fillRect(0, 0, width, height);
    // Xơ giấy: các sợi ngắn sáng tối nằm lộn xộn.
    for (let i = 0, count = Math.min(9000, (width * height) / 70); i < count; i++) {
      const x = random() * width, y = random() * height, angle = random() * Math.PI, reach = 2 + random() * 7;
      context.globalAlpha = 0.05 + random() * 0.13;
      context.strokeStyle = random() > 0.45 ? "#FFF8E8" : "#5B4326";
      context.lineWidth = 0.6 + random() * 0.7;
      context.beginPath();
      context.moveTo(x, y);
      context.quadraticCurveTo(x + Math.cos(angle) * reach * 0.5 + random() * 2, y + Math.sin(angle) * reach * 0.5, x + Math.cos(angle) * reach, y + Math.sin(angle) * reach);
      context.stroke();
    }
    const path = new Path2D(), place = ([x, y]) => [(x - box.x0) * scale, (box.y1 - y) * scale];
    points.forEach((point, i) => path[i ? "lineTo" : "moveTo"](...place(point)));
    path.closePath();
    context.save();
    context.clip(path);
    // Mép bìa sẫm vì tay cầm nhiều lần.
    Object.assign(context, { globalAlpha: 0.12, strokeStyle: "#4A3418", lineJoin: "round" });
    for (const wide of [26, 14, 6]) { context.lineWidth = wide * scale; context.stroke(path); }
    // Đường may: kẻ dày rồi phủ lõi trong suốt là không được trên nền vân, nên vẽ nét đứt của đa giác thu nhỏ.
    if (Math.min(box.w, box.h) > 45) {
      const shrink = (extent) => Math.max(0.6, 1 - 20 / extent), kx = shrink(box.w), ky = shrink(box.h);
      context.globalAlpha = 0.5;
      context.strokeStyle = INK;
      context.lineWidth = 1.3;
      context.setLineDash([9, 6]);
      context.beginPath();
      points.forEach(([x, y], i) => context[i ? "lineTo" : "moveTo"](...place([box.cx + (x - box.cx) * kx, box.cy + (y - box.cy) * ky])));
      context.closePath();
      context.stroke();
      context.setLineDash([]);
    }
    context.restore();
    if (Math.min(width, height) < 46 || !context.isPointInPath(path, width / 2, height / 2)) return;
    context.translate(width / 2, height / 2);
    if (height > width * 1.25) context.rotate(-Math.PI / 2);
    const long = Math.max(width, height), font = Math.max(14, Math.min(44, Math.min(width, height) * 0.2)), arm = Math.min(long * 0.3, font * 4.5);
    Object.assign(context, { globalAlpha: 0.82, fillStyle: INK, strokeStyle: INK, lineWidth: 1.8, textAlign: "center", font: `700 ${font}px 'Bricolage Grotesque'` });
    context.fillText(`${id} ${size}`, 0, -font * 0.4, long * 0.6);
    context.beginPath();
    context.moveTo(-arm, font * 0.5);
    context.lineTo(arm, font * 0.5);
    context.moveTo(arm - 10, font * 0.5 - 6);
    context.lineTo(arm, font * 0.5);
    context.lineTo(arm - 10, font * 0.5 + 6);
    context.stroke();
  });
}

/** Hình dạng cho Pieces: bìa cứng dày 2,4 mm. */
export const CARD = {
  depth: 2.4,
  materials: (type) => [
    new THREE.MeshPhysicalMaterial({ map: cardFace(type), roughness: 0.72, clearcoat: 0.12, clearcoatRoughness: 0.55, side: THREE.DoubleSide }),
    new THREE.MeshStandardMaterial({ color: "#E9DABA", roughness: 0.95 }),
  ],
};

/** Hình dạng cho Pieces: chồng chi tiết đã cắt, mặt trên là denim, cạnh là mép từng lớp. */
export const bundle = (plies, height) => {
  const top = denim(), edge = new THREE.MeshStandardMaterial({ map: pliesTexture(16), roughness: 1 });
  edge.map.repeat.set(1, plies / 16);
  return { depth: height, materials: () => [top, edge], uv: ([x, y, z], side) => (side ? [(x + y) / 300, z / height] : [x / TILE, y / TILE]) };
};

/** Nét phấn quanh từng chi tiết, vẽ lên một tấm trong suốt; `reveal(t)` kẻ dần từ đầu vải. */
export class Chalk {
  constructor(stage, outlines, length) {
    const scale = 4096 / length, random = dice(53), wipe = this.wipe = { value: 0 };
    const map = paint(4096, Math.ceil(stage.width * scale), (context, width, height) => {
      context.fillStyle = context.strokeStyle = "#FFFDF4";
      for (const points of outlines) {
        points.forEach(([x0, y0], i) => {
          const [x1, y1] = points[(i + 1) % points.length], reach = Math.hypot(x1 - x0, y1 - y0) * scale;
          // Rải hạt phấn dọc nét: thưa ở chỗ tay nhấc, bụi văng sang hai bên.
          for (let d = 0; d < reach; d += 0.55) {
            const t = d / reach, spread = (random() + random() + random() - 1.5) * 2.1;
            const x = mix(x0, x1, t) * scale, y = height - mix(y0, y1, t) * scale;
            context.globalAlpha = 0.25 + random() * 0.6;
            context.fillRect(x + spread, y + (random() + random() + random() - 1.5) * 2.1, 1 + random(), 1 + random());
          }
        });
      }
    });
    const material = new THREE.MeshStandardMaterial({ map, transparent: true, roughness: 1, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4 });
    material.onBeforeCompile = (shader) => {
      shader.uniforms.uWipe = wipe;
      shader.fragmentShader = "uniform float uWipe;\n" + shader.fragmentShader.replace("#include <map_fragment>", "#include <map_fragment>\n  if (vMapUv.x > uWipe) discard;");
    };
    this.mesh = new THREE.Mesh(new THREE.PlaneGeometry(length, stage.width), material);
    this.mesh.position.set(length / 2, stage.width / 2, 0);
    stage.table.add(this.mesh);
  }

  reveal(t, z) {
    this.wipe.value = t;
    this.mesh.visible = t > 0;
    this.mesh.position.z = z;
  }
}

/* ------------------------------------------------------------------ miếng da */

/** Miếng da sau lưng quần: da bò thuộc, chữ ép chìm, viền khâu chỉ và hai đinh tán đồng. Rộng 104 mm. */
export function leatherPatch(title, names) {
  const w = 104, h = 70, scale = 14, width = w * scale, height = h * scale, group = new THREE.Group();
  const lettering = (context, color) => {
    context.fillStyle = color;
    context.textAlign = "center";
    context.font = `400 ${10 * scale}px 'Shrikhand VN'`;
    context.fillText(title, width / 2, 21 * scale, width * 0.6);
    context.fillRect(width * 0.16, 28.5 * scale, width * 0.68, 0.45 * scale);
    context.font = `600 ${5.3 * scale}px 'Bricolage Grotesque'`;
    names.forEach((name, i) => context.fillText(name, width / 2, (37.5 + i * 7.6) * scale, width * 0.8));
  };
  // Vân da: khoảng cách tới hạt gần nhất, lỗ chân lông là chỗ xa mọi hạt.
  const random = dice(101), cell = 13, cols = Math.ceil(width / cell) + 2, rows = Math.ceil(height / cell) + 2;
  const seeds = Array.from({ length: cols * rows }, () => [random(), random()]), stain = noise(103, 9, 7), scuff = noise(107, 90, 60);
  const grain = (x, y) => {
    const i = Math.floor(x / cell), j = Math.floor(y / cell);
    let first = 9, second = 9;
    for (let b = j - 1; b <= j + 1; b++) {
      for (let a = i - 1; a <= i + 1; a++) {
        const [u, v] = seeds[((b + rows) % rows) * cols + ((a + cols) % cols)], d = Math.hypot(a + u - x / cell, b + v - y / cell);
        if (d < first) { second = first; first = d; } else if (d < second) second = d;
      }
    }
    return Math.min(1, (second - first) * 2.4);
  };
  const cells = new Float32Array(width * height);
  for (let y = 0; y < height; y++) for (let x = 0; x < width; x++) cells[y * width + x] = grain(x, y);
  const map = paint(width, height, (context) => {
    pixels(context, width, height, (x, y) => {
      const value = 0.76 + 0.12 * cells[y * width + x] + 0.24 * stain(x / 170, y / 160) + 0.08 * scuff(x / 16, y / 16);
      const rim = Math.min(x, y, width - x, height - y) / scale, worn = rim < 5 ? 0.72 + rim * 0.056 : 1;
      return [158 * value * worn, 98 * value * worn, 57 * value * worn];
    });
    context.globalAlpha = 0.74;
    lettering(context, "#2E1408");
  });
  const bumpMap = paint(width, height, (context) => {
    pixels(context, width, height, (x, y) => { const value = 150 + 62 * cells[y * width + x] + 26 * scuff(x / 16, y / 16); return [value, value, value]; });
    context.globalAlpha = 0.92;
    context.filter = "blur(2px)";
    lettering(context, "#000");
  }, { color: false });

  const r = 5, shape = new THREE.Shape();
  shape.moveTo(-w / 2 + r, -h / 2);
  for (const [cx, cy, from] of [[1, -1, -0.5], [1, 1, 0], [-1, 1, 0.5], [-1, -1, 1]]) shape.absarc(cx * (w / 2 - r), cy * (h / 2 - r), r, from * Math.PI, (from + 0.5) * Math.PI);
  const geometry = new THREE.ExtrudeGeometry(shape, { depth: 1.5, bevelSize: 0.5, bevelThickness: 0.5, bevelSegments: 4, curveSegments: 10 });
  const { position, uv } = geometry.attributes;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, position.getX(i) / (w + 1) + 0.5, position.getY(i) / (h + 1) + 0.5);
  const hide = new THREE.Mesh(geometry, [
    new THREE.MeshPhysicalMaterial({ map, bumpMap, bumpScale: 5, roughness: 0.64, clearcoat: 0.12, clearcoatRoughness: 0.5 }),
    new THREE.MeshStandardMaterial({ color: "#6B3B1C", roughness: 0.85 })]);
  hide.position.z = 0.5;
  group.add(hide);

  // Mũi chỉ dài 3,6 mm, hai đầu chúi xuống lỗ kim.
  const twist = paint(64, 64, (context) => pixels(context, 64, 64, (x, y) => { const value = 150 + 100 * Math.sin(((x + y) / 64) * Math.PI * 8); return [value, value, value]; }), { color: false, repeat: true });
  const thread = new THREE.CapsuleGeometry(0.42, 2.7, 6, 12), points = thread.attributes.position;
  for (let i = 0; i < points.count; i++) points.setZ(i, points.getZ(i) - (points.getY(i) / 1.75) ** 2 * 0.42);
  thread.computeVertexNormals();
  const spots = [], inset = 4, pitch = 4;
  for (const [along, side, vertical] of [[w, -1, 0], [w, 1, 0], [h, -1, 1], [h, 1, 1]]) {
    const run = along - 2 * inset - 4, count = Math.round(run / pitch);
    for (let i = 0; i < count; i++) {
      const t = -run / 2 + ((i + 0.5) * run) / count, off = side * ((vertical ? w : h) / 2 - inset);
      spots.push(vertical ? [off, t, 0] : [t, off, Math.PI / 2]);
    }
  }
  const seam = new THREE.InstancedMesh(thread, new THREE.MeshStandardMaterial({ color: "#E3A13A", bumpMap: twist, bumpScale: 3, roughness: 0.62 }), spots.length);
  spots.forEach(([x, y, angle], i) => seam.setMatrixAt(i, new THREE.Matrix4().makeRotationZ(angle + Math.sin(i * 7.3) * 0.035).setPosition(x, y, 2.72)));

  const profile = [[0, 1.5], [1.3, 1.45], [1.7, 1.05], [2.1, 1], [3.1, 1.25], [3.9, 0.95], [4.3, 0.35], [4.4, 0]].map(([x, y]) => new THREE.Vector2(x, y));
  const copper = new THREE.MeshPhysicalMaterial({ color: "#C77B4B", metalness: 1, roughness: 0.3, clearcoat: 0.2 });
  for (const x of [-1, 1]) {
    const rivet = new THREE.Mesh(new THREE.LatheGeometry(profile.toReversed(), 48), copper);
    rivet.rotation.x = Math.PI / 2;
    rivet.position.set(x * (w / 2 - 11), h / 2 - 11, 2.5);
    group.add(rivet);
  }
  group.add(seam);
  group.traverse((node) => { if (node.isMesh) node.castShadow = node.receiveShadow = true; });
  return group;
}
