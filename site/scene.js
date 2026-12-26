// Draws one bend from the driver's seat. The road's shape is the mapped one; bank, trees and vehicles are made up.
import * as T from "./vendor/three/three.module.min.js";
import { pointOn, LANE, EYE } from "./bend.js";

const HAZE = 0xcfdcdf;
const random = (seed) => () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
const world = (p, up = 0) => new T.Vector3(p.x, up, -p.y);

export function createStage(canvas) {
  const small = innerWidth <= 820;
  const renderer = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, small ? 2 : 1.75));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  const camera = new T.PerspectiveCamera(46, 1, 0.1, 1800);
  let scene, sun, bend, lorry, car, yellow, dashes;

  function build(newBend, bank, seed) {
    if (scene) scene.traverse((o) => { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); });
    bend = newBend;
    const rnd = random(seed);
    scene = new T.Scene();
    scene.background = sky();
    scene.fog = new T.Fog(HAZE, 45, 420);
    scene.add(new T.HemisphereLight(0xe4f0f5, 0x6b5b3e, 1.9));
    sun = new T.DirectionalLight(0xffedc9, 3.1);
    sun.castShadow = renderer.shadowMap.enabled;
    sun.shadow.mapSize.setScalar(small ? 1024 : 2048);
    Object.assign(sun.shadow.camera, { left: -46, right: 46, top: 46, bottom: -46, near: 1, far: 190 });
    sun.shadow.bias = -0.0006;
    sun.shadow.normalBias = 0.06;
    scene.add(sun, sun.target);
    hills(scene, rnd);
    road(rnd, bank);
    ground(rnd, bank);
    scene.add(lorry = makeLorry(), car = makeCar());
  }

  const flat = (options = {}) => new T.MeshLambertMaterial({ vertexColors: true, flatShading: true, side: T.DoubleSide, ...options });

  // A strip along the road. profile: [offset, height, colour] across it.
  function ribbon(profile, { skip, wobble, material = flat() } = {}) {
    const pos = [], col = [], c = new T.Color(), rows = [];
    for (let s = 0; s < bend.pts.length; s++) rows.push(profile.map(([o, h, color], k) => {
      const [dx, dy, shade] = wobble ? wobble(s, k) : [0, 0, 1];
      return [world(pointOn(bend, s, o + dx), h + dy), color, shade];
    }));
    for (let r = 1; r < rows.length; r++) for (let k = 1; k < profile.length && !skip?.(r); k++) {
      const quad = [rows[r - 1][k - 1], rows[r - 1][k], rows[r][k], rows[r - 1][k - 1], rows[r][k], rows[r][k - 1]];
      const shade = rows[r][k][2];
      for (const [p, , ] of quad) { pos.push(p.x, p.y, p.z); c.set(rows[r][k][1]).multiplyScalar(shade); col.push(c.r, c.g, c.b); }
    }
    const mesh = new T.Mesh(geometry(pos, col), material);
    mesh.receiveShadow = true;
    scene.add(mesh);
    return mesh;
  }

  function road(rnd, bank) {
    const patch = Array.from({ length: bend.pts.length + 1 }, () => 0.94 + rnd() * 0.1);
    ribbon([[-3.5, 0.02, 0], [-1.75, 0.03, 0x50555a], [0, 0.04, 0x565b60], [1.75, 0.03, 0x50555a], [3.5, 0.02, 0x565b60]], { wobble: (s) => [0, 0, patch[s]] });
    const verge = (s, k) => [0, 0, 0.88 + ((s * 7 + k * 5) % 9) * 0.025];
    ribbon([[3.5, 0.02, 0], [4.2, 0, 0x9c7a55], [bank + 0.1, 0, 0x8a7a48]], { wobble: verge });
    ribbon([[-6.2, -0.3, 0], [-4.4, 0, 0x7f7f48], [-3.5, 0.02, 0x9c7a55]], { wobble: verge });
    const paint = (color) => new T.MeshLambertMaterial({ color, side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2 });
    const line = (o, w, options) => ribbon([[o - w / 2, 0.055, 0xffffff], [o + w / 2, 0.055, 0xffffff]], options);
    line(-3.25, 0.12, { material: paint(0xe9e9e2) });
    line(3.25, 0.12, { material: paint(0xe9e9e2) });
    dashes = line(0, 0.13, { skip: (s) => s % 7 > 3 || s % 7 === 0, material: paint(0xf2f2ec) });
    yellow = new T.Group();
    yellow.add(line(-0.13, 0.12, { material: paint(0xf5b50a) }), line(0.13, 0.12, { material: paint(0xf5b50a) }));
    scene.add(yellow);

    // The cut bank: its foot is where the view ends. Everything rough leans away from the road.
    const rough = Array.from({ length: bend.pts.length + 1 }, () => Array.from({ length: 8 }, rnd));
    ribbon([[bank, -0.1, 0], [bank + 0.04, 0.55, 0x8f4a2b], [bank + 0.08, 1.25, 0xa95a34], [bank + 0.16, 1.9, 0xb9683d], [bank + 0.6, 2.7, 0xa85c36],
      [bank + 1.1, 3.3, 0x7d6a35], [bank + 2.4, 3.8, 0x55752f], [bank + 4.5, 4.1, 0x4c6d2c]], {
      wobble: (s, k) => [k > 3 ? rough[s][k] * 0.5 : k ? rough[s][k] * 0.05 : 0, k > 3 ? (rough[s][k] - 0.5) * 0.5 : 0, 0.84 + rough[s][k] * 0.28],
    }).castShadow = true;

    const stones = [], c = new T.Matrix4();
    for (let s = 2; s < bend.pts.length; s += 5) stones.push(world(pointOn(bend, s, -4.3), 0.32));
    for (const [size, up, color] of [[[0.26, 0.42, 0.26], -0.1, 0x1d1f21], [[0.26, 0.24, 0.26], 0.23, 0xf4f1e6]]) {
      const mesh = new T.InstancedMesh(new T.BoxGeometry(...size), new T.MeshLambertMaterial({ color }), stones.length);
      stones.forEach((p, i) => mesh.setMatrixAt(i, c.makeTranslation(p.x, p.y + up, p.z)));
      mesh.castShadow = true;
      scene.add(mesh);
    }
  }

  // Everything off the road: hillside on the driver's right, valley on the left.
  function ground(rnd, bank) {
    const near = (x, y) => {
      let best = Infinity, at = 0;
      for (let i = 0; i < bend.pts.length; i += 3) {
        const d = (bend.pts[i].x - x) ** 2 + (bend.pts[i].y - y) ** 2;
        if (d < best) { best = d; at = i; }
      }
      const p = pointOn(bend, at), q = pointOn(bend, at, 1);
      return { d: Math.sqrt(best), right: (q.x - p.x) * (x - p.x) + (q.y - p.y) * (y - p.y) > 0 };
    };
    const height = ({ d, right }) => right
      ? (d < bank + 4 ? -1.5 : Math.min(14, 3.6 + (d - bank - 4) * 0.34))
      : (d < 6 ? -1.2 : -0.4 - Math.min(24, (d - 6) * 0.42));
    const cell = 4, n = 100, centre = bend.pts[bend.at], grid = [];
    for (let i = 0; i <= n; i++) for (let j = 0; j <= n; j++) {
      const x = centre.x + (i - n / 2) * cell, y = centre.y + (j - n / 2) * cell, at = near(x, y);
      grid.push([x, height(at) + (at.d > 14 ? rnd() * 0.9 : 0), -y]);
    }
    const pos = [], col = [], c = new T.Color();
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) {
      const [a, b, e, f] = [grid[i * (n + 1) + j], grid[(i + 1) * (n + 1) + j], grid[(i + 1) * (n + 1) + j + 1], grid[i * (n + 1) + j + 1]];
      for (const tri of [[a, b, e], [a, e, f]]) {
        c.set(0x55752f).multiplyScalar(0.8 + rnd() * 0.3);
        for (const p of tri) { pos.push(...p); col.push(c.r, c.g, c.b); }
      }
    }
    const land = new T.Mesh(geometry(pos, col), flat());
    land.receiveShadow = true;
    scene.add(land);

    const spots = { palm: [], tree: [], bush: [], farPalm: [], farTree: [] }; // far plants throw no shadow
    for (let k = 0; k < (small ? 1700 : 2600); k++) {
      const x = centre.x + (rnd() - 0.5) * 330, y = centre.y + (rnd() - 0.5) * 330, at = near(x, y), roll = rnd();
      if (at.right ? at.d < bank + 3.6 : at.d < 9) continue;
      const kind = roll < 0.16 ? "palm" : roll < 0.62 ? "tree" : "bush";
      if (kind !== "bush" && at.right && at.d < bank + 5) continue;
      if (at.d > (kind === "bush" ? 28 : 110)) continue;
      spots[at.d > 28 ? { palm: "farPalm", tree: "farTree" }[kind] : kind].push([x, height(at) - 0.3, -y, (kind === "bush" ? 0.7 : 0.85) + rnd() * 0.6]);
    }
    for (let s = 0; s < bend.pts.length; s += 0.8) { // growth along the top of the bank and the valley edge
      const top = pointOn(bend, s, bank + 2 + rnd() * 1.6), low = pointOn(bend, s, -6.4 - rnd() * 2);
      if (near(top.x, top.y).d > bank + 1.2) spots.bush.push([top.x, 3.5, -top.y, 0.45 + rnd() * 0.6]);
      if (rnd() < 0.7 && near(low.x, low.y).d > 6) spots.bush.push([low.x, -0.9, -low.y, 0.4 + rnd() * 0.5]);
    }
    const shapes = { palm: palm(rnd), tree: tree(rnd), bush: blob(rnd, 1.1, 0x4b7a2c, 0.75) };
    shapes.farPalm = shapes.palm; shapes.farTree = shapes.tree;
    const m = new T.Matrix4(), q = new T.Quaternion(), up = new T.Vector3(0, 1, 0);
    for (const [kind, list] of Object.entries(spots)) {
      const mesh = new T.InstancedMesh(shapes[kind], flat(), list.length);
      list.forEach(([x, y, z, size], i) => {
        mesh.setMatrixAt(i, m.compose(new T.Vector3(x, y, z), q.setFromAxisAngle(up, rnd() * 6.28), new T.Vector3(size, size, size)));
        mesh.setColorAt(i, c.setHSL(0.24 + rnd() * 0.06, 0.12, 0.72 + rnd() * 0.24));
      });
      mesh.castShadow = mesh.receiveShadow = !kind.startsWith("far");
      mesh.frustumCulled = false;
      scene.add(mesh);
    }
  }

  function put(object, s, offset) {
    const p = pointOn(bend, s, offset);
    object.position.set(p.x, 0, -p.y);
    object.rotation.y = p.h;
  }

  // eye and vehicles: { s, offset }. The car comes towards the driver, its front at car.s.
  function draw({ eye, truck, other, fix }) {
    const at = pointOn(bend, eye.s, eye.offset + EYE);
    const a = pointOn(bend, eye.s + 9, eye.offset + EYE), b = pointOn(bend, eye.s + 20, eye.offset + EYE);
    camera.position.set(at.x, 1.24 + Math.sin(eye.s * 1.7) * 0.008, -at.y);
    camera.lookAt((a.x + b.x) / 2, 1.12, -(a.y + b.y) / 2);
    put(lorry, truck.s, -LANE);
    put(car, other.s, LANE);
    car.rotation.y += Math.PI;
    yellow.visible = fix; dashes.visible = !fix;
    const f = pointOn(bend, eye.s + 26);
    sun.target.position.set(f.x, 0, -f.y);
    sun.position.set(f.x - Math.cos(at.h) * 34 - Math.sin(at.h) * 38, 74, -f.y + Math.sin(at.h) * 34 - Math.cos(at.h) * 38);
    renderer.render(scene, camera);
  }

  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.fov = Math.min(66, Math.max(42, 84 / camera.aspect ** 0.85));
    // The lower part of the picture is the dashboard, so the road is drawn a little higher.
    camera.setViewOffset(w, h * 1.16, 0, h * 0.16, w, h);
  }
  // For a slow graphics chip: fewer pixels, no shadows.
  function lighter() {
    renderer.setPixelRatio(1);
    sun.castShadow = false;
    renderer.shadowMap.enabled = false;
    scene.traverse((o) => { if (o.material) o.material.needsUpdate = true; });
    resize();
  }
  return { build, draw, resize, lighter, info: renderer.info };
}

function geometry(pos, col) {
  const g = new T.BufferGeometry();
  g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
  g.setAttribute("color", new T.Float32BufferAttribute(col, 3));
  g.computeVertexNormals();
  return g;
}

// Several shapes in one, each with its own colour, so that a whole plant is one draw.
function join(parts) {
  const pos = [], col = [], c = new T.Color();
  for (const [shape, color] of parts) {
    const g = shape.index ? shape.toNonIndexed() : shape, p = g.attributes.position;
    c.set(color);
    for (let i = 0; i < p.count; i++) { pos.push(p.getX(i), p.getY(i), p.getZ(i)); col.push(c.r, c.g, c.b); }
  }
  return geometry(pos, col);
}
function ball(rnd, r, squash = 1) {
  const g = new T.IcosahedronGeometry(r, 1), p = g.attributes.position, seen = {};
  for (let i = 0; i < p.count; i++) {
    const key = [p.getX(i), p.getY(i), p.getZ(i)].map((v) => v.toFixed(2)).join();
    const k = (seen[key] ??= 0.82 + rnd() * 0.36);
    p.setXYZ(i, p.getX(i) * k, p.getY(i) * k * squash, p.getZ(i) * k);
  }
  return g;
}
const blob = (rnd, r, color, squash) => join([[ball(rnd, r, squash).translate(0, r * 0.4, 0), color], [ball(rnd, r * 0.7, squash).translate(r * 0.8, r * 0.3, r * 0.3), 0x5d8c35]]);
const tree = (rnd) => join([
  [new T.CylinderGeometry(0.14, 0.26, 5, 6).translate(0, 2.5, 0), 0x6a5a45],
  [ball(rnd, 2.3).translate(0, 6, 0), 0x3f6b29], [ball(rnd, 1.8).translate(1.5, 5, 0.6), 0x4d7a2f],
  [ball(rnd, 1.7).translate(-1.3, 5.2, -0.8), 0x456f2b], [ball(rnd, 1.5).translate(0.2, 7.6, 0.3), 0x5a8a36]]);
function palm(rnd) {
  const trunk = new T.CylinderGeometry(0.12, 0.2, 9.8, 7, 8).translate(0, 4.9, 0), at = trunk.attributes.position;
  for (let i = 0; i < at.count; i++) at.setX(i, at.getX(i) + 1.15 * (at.getY(i) / 9.8) ** 2);
  const parts = [[trunk, 0x8a7a63]];
  for (let k = 0; k < 11; k++) {
    const leaf = new T.PlaneGeometry(3.6, 0.75, 5, 1).translate(1.8, 0, 0).rotateX(-Math.PI / 2), p = leaf.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i) / 3.6;
      p.setXYZ(i, p.getX(i), 0.9 * x - 2.6 * x * x - Math.abs(p.getZ(i)) * 0.5, p.getZ(i) * (1.15 - x));
    }
    parts.push([leaf.rotateZ((rnd() - 0.3) * 0.5).rotateY((k / 11) * 6.28 + rnd() * 0.3).translate(1.15, 9.7, 0), k % 2 ? 0x5b8a33 : 0x47752b]);
  }
  return join(parts);
}

function sky() {
  const c = document.createElement("canvas"), g = c.getContext("2d");
  c.width = 4; c.height = 256;
  const fade = g.createLinearGradient(0, 0, 0, 256);
  fade.addColorStop(0, "#5f93b8"); fade.addColorStop(0.35, "#a5c5d4"); fade.addColorStop(0.62, "#e6e6d8"); fade.addColorStop(1, "#cfdcdf");
  g.fillStyle = fade; g.fillRect(0, 0, 4, 256);
  const t = new T.CanvasTexture(c);
  t.colorSpace = T.SRGBColorSpace;
  return t;
}

// Three rings of far hills, each paler than the one before.
function hills(scene, rnd) {
  [[330, 40, 0x6f8f77], [520, 85, 0x8fa9a0], [800, 150, 0xafc2c1]].forEach(([r, top, color]) => {
    const pos = [], n = 120, a = rnd() * 6, b = rnd() * 6;
    const at = (i) => {
      const t = (i / n) * Math.PI * 2;
      return [Math.cos(t) * r, top * (0.55 + 0.25 * Math.sin(t * 5 + a) + 0.14 * Math.sin(t * 11 + b) + 0.06 * Math.sin(t * 29)), Math.sin(t) * r];
    };
    for (let i = 0; i < n; i++) {
      const p = at(i), q = at(i + 1), low = (v) => [v[0], -60, v[2]];
      pos.push(...low(p), ...low(q), ...q, ...low(p), ...q, ...p);
    }
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
    scene.add(new T.Mesh(g, new T.MeshBasicMaterial({ color, fog: false, side: T.DoubleSide })));
  });
}

const part = (group, shape, color, x, y, z, glow) => {
  const mesh = new T.Mesh(shape, color.isMaterial ? color : new T.MeshStandardMaterial({ color, roughness: 0.55, ...(glow ? { emissive: glow, emissiveIntensity: 1.6 } : {}) }));
  mesh.position.set(x, y, z);
  mesh.castShadow = mesh.receiveShadow = true;
  group.add(mesh);
  return mesh;
};
const box = (x, y, z) => new T.BoxGeometry(x, y, z);
function wheels(group, places, r, w) {
  for (const [x, z] of places) {
    part(group, new T.CylinderGeometry(r, r, w, 20).rotateX(Math.PI / 2), 0x17191b, x, r, z);
    part(group, new T.CylinderGeometry(r * 0.55, r * 0.55, w + 0.02, 12).rotateX(Math.PI / 2), 0xa7adb2, x, r, z);
  }
}

// Origin at the tail, facing +x.
function makeLorry() {
  const g = new T.Group(), c = document.createElement("canvas"), k = c.getContext("2d");
  c.width = 460; c.height = 400;
  k.fillStyle = "#c8641b"; k.fillRect(0, 0, 460, 400);
  k.fillStyle = "#9d4a12"; for (let y = 60; y < 400; y += 68) k.fillRect(0, y, 460, 7);
  k.fillStyle = "#f3c12f"; k.fillRect(0, 0, 460, 34); k.fillRect(0, 366, 460, 34);
  k.fillStyle = "#1f6a4c"; for (let x = 12; x < 460; x += 46) { k.beginPath(); k.moveTo(x, 6); k.lineTo(x + 24, 6); k.lineTo(x + 12, 28); k.fill(); }
  k.fillStyle = "#2a2d30"; k.fillRect(226, 34, 8, 332);
  k.fillStyle = "#fff3d0"; k.font = "800 46px Overpass, sans-serif"; k.textAlign = "center"; k.fillText("KEEP", 113, 214); k.fillText("DISTANCE", 346, 214, 200);
  const rear = new T.CanvasTexture(c);
  rear.colorSpace = T.SRGBColorSpace;
  const side = new T.MeshStandardMaterial({ color: 0xb95a18, roughness: 0.8 }), back = new T.MeshStandardMaterial({ map: rear, roughness: 0.8 });
  part(g, box(5.1, 1.9, 2.25), side, 2.6, 1.95, 0);
  part(g, new T.PlaneGeometry(2.25, 1.9).rotateY(-Math.PI / 2), back, 0.03, 1.95, 0);
  part(g, box(5, 0.45, 2.1), 0x5b6146, 2.6, 3.05, 0); // tarpaulin
  part(g, box(6.9, 0.22, 1), 0x26292c, 3.5, 0.85, 0);
  part(g, box(0.12, 0.18, 2.1), 0x33373a, 0.02, 0.62, 0);
  for (const z of [-0.9, 0.9]) part(g, box(0.06, 0.14, 0.24), 0xb01212, -0.06, 0.8, z, 0x9a0d0d);
  part(g, box(1.7, 1.9, 2.15), 0xe0a92a, 6.2, 1.75, 0);
  part(g, box(0.9, 0.6, 2.18), 0x1c262d, 6.4, 2.15, 0);
  wheels(g, [[1.2, -0.95], [1.2, 0.95], [2.3, -0.95], [2.3, 0.95], [6.1, -0.95], [6.1, 0.95]], 0.48, 0.3);
  return g;
}

// Origin at the front bumper, facing +x.
function makeCar() {
  const g = new T.Group(), paint = new T.MeshStandardMaterial({ color: 0xd21f26, roughness: 0.28, metalness: 0.15 });
  const glass = new T.MeshStandardMaterial({ color: 0x18222a, roughness: 0.12 });
  const profile = (points, width, material, bevel) => {
    const shape = new T.Shape(points.map(([x, y]) => new T.Vector2(x, y)));
    const e = new T.ExtrudeGeometry(shape, { depth: width - bevel * 2, bevelThickness: bevel, bevelSize: bevel, bevelSegments: 3 });
    part(g, e.translate(0, 0, -width / 2 + bevel), material, 0, 0, 0);
  };
  profile([[-0.1, 0.32], [-0.08, 0.68], [-0.35, 0.86], [-1.1, 0.96], [-3.75, 0.98], [-3.8, 0.4], [-3.7, 0.32]], 1.7, paint, 0.08);
  profile([[-1.05, 0.95], [-1.75, 1.42], [-3.2, 1.44], [-3.7, 0.95]], 1.5, glass, 0.06);
  profile([[-1.72, 1.45], [-1.85, 1.52], [-3.1, 1.53], [-3.25, 1.45]], 1.46, paint, 0.03);
  part(g, box(0.08, 0.2, 0.9), 0x15181a, -0.01, 0.5, 0);
  part(g, box(0.03, 0.13, 0.5), 0xf4f4ef, 0.04, 0.4, 0);
  for (const z of [-0.62, 0.62]) {
    part(g, box(0.12, 0.16, 0.36), 0xffffff, -0.04, 0.7, z, 0xfff2c4);
    part(g, box(0.16, 0.13, 0.2), paint, -1.35, 1.03, z * 1.52);
  }
  wheels(g, [[-0.78, -0.76], [-0.78, 0.76], [-3.1, -0.76], [-3.1, 0.76]], 0.31, 0.2);
  return g;
}
