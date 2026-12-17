import * as T from "./three.js";
const canvas = document.querySelector("#space"),
  stage = document.querySelector("#stage");
const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true });
const scene = new T.Scene(),
  camera = new T.OrthographicCamera(-5, 5, 5, -5, 0.1, 100);
const sun = new T.DirectionalLight(0xfff4da, 2.7);
sun.position.set(5, 9, 4);
scene.add(new T.HemisphereLight(0xf6faff, 0x839aca, 2), sun);
const V = (...p) => new T.Vector3(...p),
  PI = Math.PI,
  { sin, cos } = Math;
const ice = 0xd3e2ec,
  ink = 0x233750,
  blue = 0x1d69ac,
  mint = 0x18d9c4,
  gold = 0xff9942,
  red = 0xe34f55;
let root, animate, az, el, zoom, drag, previous;
function render() {
  if (stage.hidden || !canvas.clientWidth) return;
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    s = Math.min(2, devicePixelRatio);
  if (canvas.width !== Math.floor(w * s) || canvas.height !== Math.floor(h * s))
    renderer.setSize(w * s, h * s, false);
  const r = 4.45 / zoom,
    ratio = w / h;
  camera.right = r * Math.max(1, ratio);
  camera.left = -camera.right;
  camera.top = r * Math.max(1, 1 / ratio);
  camera.bottom = -camera.top;
  camera.position.set(
    20 * sin(az) * cos(el),
    20 * sin(el),
    20 * cos(az) * cos(el),
  );
  camera.lookAt(0, 0, 0);
  camera.updateProjectionMatrix();
  renderer.render(scene, camera);
}
function reset() {
  az = 0.45;
  el = 0.52;
  zoom = 1;
  render();
}
new ResizeObserver(render).observe(canvas);
canvas.onpointerdown = (e) => {
  canvas.setPointerCapture(e.pointerId);
  drag = [e.clientX, e.clientY, az, el];
};
canvas.onpointermove = (e) => {
  if (!drag || !canvas.hasPointerCapture(e.pointerId)) return;
  az = drag[2] - (e.clientX - drag[0]) * 0.012;
  el = Math.max(-1.54, Math.min(1.54, drag[3] + (e.clientY - drag[1]) * 0.012));
  render();
};
canvas.onkeydown = (e) => {
  const n = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].indexOf(e.key);
  if (n < 0) return;
  e.preventDefault();
  az += [-0.15, 0.15, 0, 0][n];
  el = Math.max(-1.54, Math.min(1.54, el + [0, 0, 0.15, -0.15][n]));
  render();
};
document.querySelector("#home3").onclick = reset;
document.querySelector("#plus").onclick = () => {
  zoom = Math.min(4, zoom * 1.25);
  render();
};
document.querySelector("#minus").onclick = () => {
  zoom = Math.max(0.55, zoom / 1.25);
  render();
};
function group(parent = root) {
  const o = new T.Group();
  parent.add(o);
  return o;
}
function mesh(geometry, color, x, y, z, parent = root) {
  const m = new T.Mesh(
    geometry,
    new T.MeshStandardMaterial({ color, metalness: 0.24, roughness: 0.46 }),
  );
  m.position.set(x, y, z);
  parent.add(m);
  return m;
}
const box = (w, h, d, ...args) => mesh(new T.BoxGeometry(w, h, d), ...args);
const cyl = (r, h, ...args) =>
  mesh(new T.CylinderGeometry(r, r, h, 32), ...args);
const ball = (r, ...args) => mesh(new T.SphereGeometry(r, 24, 16), ...args);
function rod(m, a, b) {
  const v = b.clone().sub(a);
  m.scale.y = v.length();
  m.position.lerpVectors(a, b, 0.5);
  m.quaternion.setFromUnitVectors(V(0, 1, 0), v.normalize());
  return m;
}
function path(points, color) {
  const l = new T.Line(
    new T.BufferGeometry().setFromPoints(points),
    new T.LineBasicMaterial({ color }),
  );
  root.add(l);
  return l;
}
function board([w, d, parts, traces]) {
  const pcb = group();
  pcb.scale.setScalar(7 / w);
  pcb.position.set(-3.5, 0, (-3.5 * d) / w);
  box(w, 1.6, d, 0x086357, w / 2, 0, d / 2, pcb);
  for (const [x, y, u, v, t, side] of traces) {
    const h = side === "F" ? 0.81 : -0.81;
    box(
      Math.hypot(u - x, v - y),
      0.04,
      t,
      0x44a98e,
      (x + u) / 2 - 100,
      h,
      (y + v) / 2 - 60,
      pcb,
    ).rotation.y = -Math.atan2(v - y, u - x);
  }
  for (const [ref, x, y, angle, pads] of parts) {
    const g = group(pcb);
    g.position.set(x - 100, 0.85, y - 60);
    g.rotation.y = (angle * PI) / 180;
    for (const p of pads)
      box(p.at(-2), 0.19, p.at(-1), 0xe7ba68, p[0], 0.1, p[1], g).rotation.y =
        (((p.length === 5 ? p[2] : 0) - angle) * PI) / 180;
    const xx = pads.map((p) => p[0]),
      zz = pads.map((p) => p[1]);
    const a = Math.min(...xx),
      b = Math.max(...xx),
      c = Math.min(...zz),
      e = Math.max(...zz);
    const X = (a + b) / 2,
      Z = (c + e) / 2;
    if (/^H|^TP/.test(ref)) {
      cyl(1.4, 0.3, ink, X, 0.25, Z, g);
      continue;
    }
    if (ref.startsWith("C") && b - a >= 3.49 && pads[0].at(-1) > 1.5) {
      cyl(4, 10, ink, X, 5, Z, g);
      cyl(3.8, 0.25, ice, X, 10, Z, g);
      continue;
    }
    const h = ref.startsWith("J")
      ? 5
      : ref.startsWith("L")
        ? 4
        : ref.startsWith("U")
          ? 2
          : 0.7;
    box(
      Math.max(1.1, b - a),
      h,
      Math.max(0.8, e - c),
      ref.startsWith("J") ? blue : ref.startsWith("C") ? gold : ink,
      X,
      h / 2 + 0.22,
      Z,
      g,
    );
  }
  return () => {};
}
function build(id, [x, y, z], cases, key, geo, a, b) {
  const norm = (v, l, h) => Math.max(0, Math.min(1, (v - l) / (h - l)));
  const scale = limits(z ? [...y, ...z] : y);
  function shade(m, value) {
    const s = norm(value, ...scale);
    m.material.color
      .setHex(blue)
      .lerp(new T.Color(mint), Math.min(1, 2 * s))
      .lerp(new T.Color(gold), Math.max(0, 2 * s - 1));
  }
  if (id === "104") {
    const [nodes, edges] = geo[id];
    const point = (k) =>
      V(nodes[k].x_um * 0.0017 - 3.4, -1, (1500 - nodes[k].y_um) * 0.0017);
    box(6.8, 0.24, 5.1, ink, 0, -1.2, 0);
    for (const [from, to] of edges) {
      const a = point(from),
        b = point(to);
      path([a, V(b.x, a.y, a.z), b], mint);
    }
    const pins = x.map((n, i) => {
      const h = 0.3 + 2.4 * norm(y[i], ...scale);
      return cyl(0.17, h, ice, ...point("sink:S" + n).setY(h / 2 - 1));
    });
    return (i) =>
      pins.forEach((m, j) => m.material.color.setHex(i === j ? gold : mint));
  }
  if (["164", "166", "168"].includes(id)) {
    const trains = [mint, gold].map((c, k) => {
      const v = k ? 1 : -1;
      for (const s of [-1, 1]) box(7.6, 0.1, 0.08, ice, 0, -0.18, v + 0.3 * s);
      for (let j = 0; j < 21; j++)
        box(0.12, 0.12, 0.94, ink, j * 0.36 - 3.6, -0.28, v);
      const g = group();
      g.position.z = v;
      box(1.45, 0.55, 0.65, c, 0, 0.31, 0, g);
      box(1.5, 0.12, 0.66, ice, 0, 0.63, 0, g);
      for (const s of [-1, 1]) {
        cyl(0.18, 0.8, ink, s * 0.43, 0, 0, g).rotation.x = PI / 2;
        box(0.41, 0.19, 0.67, ink, s * 0.36, 0.39, 0, g);
      }
      return [g, box(1, 0.12, 0.4, ice, 0, 0.8, 0, g)];
    });
    return (i) =>
      trains.forEach(([g, l], k) => {
        if (id !== "168") g.position.x = 6 * (geo[id][i][k] - 0.5);
        const value = k ? z[i] : y[i];
        l.material.color.setHex(value < 0 ? mint : value > 0 ? gold : ink);
        l.scale.x = Math.max(
          0.06,
          Math.abs(value) / Math.max(...scale.map(Math.abs)),
        );
      });
  }
  if (id === "192" || id === "200") {
    cyl(2.37, 0.31, ink, 0, -2.1, 0);
    const rods = Array.from({ length: 4 }, (_, k) => {
      const u = k % 2 ? 1 : -1,
        v = k < 2 ? -1 : 1;
      cyl(0.53, 2.28, blue, u, -0.83, v);
      cyl(0.58, 0.15, ice, u, 0.31, v);
      return cyl(0.22, 2.84, gold, u, 1.53, v);
    });
    return (i, t) =>
      rods.forEach((r, k) => {
        if (id === "192") r.position.y = 1.53 + geo[id][i] * 8;
        else {
          const [times, vs] = cases.channel_enable;
          r.material.color.setHex(
            vs[times.findLastIndex((v) => v <= t)] & (1 << k) ? mint : ink,
          );
        }
      });
  }
  if (id === "20") {
    const panels = [-1.79, 1.79].map((u) => {
      const g = group();
      g.position.x = u;
      g.rotation.x = 0.48;
      cyl(0.14, 1.85, ice, u, -1, 0);
      box(2.9, 0.18, 3.9, ice, 0, 0, 0, g);
      const cells = [];
      for (let j = 0; j < 4; j++)
        for (let k = 0; k < 6; k++)
          cells.push(
            box(
              0.64,
              0.1,
              0.58,
              blue,
              (j - 1.5) * 0.7,
              0.13,
              (k - 2.5) * 0.63,
              g,
            ),
          );
      return cells;
    });
    return (i) =>
      panels.forEach((c, k) => c.forEach((m) => shade(m, k ? z[i] : y[i])));
  }
  if (id === "26" || id === "186") {
    for (const s of [-1, 1]) box(4.7, 0.54, 1.4, ink, 0, s * 1.7, 0);
    const windings = [-1.52, 1.52].map((u) => {
      box(1, 3.5, 1, ink, u, 0, 0);
      return Array.from({ length: 10 }, (_, j) =>
        mesh(
          new T.TorusGeometry(0.89, 0.124, 8, 32),
          gold,
          u,
          j * 0.28 - 1.26,
          0,
        ).rotateX(PI / 2),
      );
    });
    return (i) =>
      windings.forEach((w, k) => w.forEach((m) => shade(m, k ? z[i] : y[i])));
  }
  if (id === "106") {
    box(6, 0.53, 3.1, ink, 0, -1, 0);
    box(5.8, 1, 0.46, mint, 0, -0.24, 0);
    for (const s of [-1, 1]) box(0.85, 1.57, 1.05, gold, s * 2.53, 0, 0);
    const gate = box(1, 1.77, 2.85, blue, 0, 0.2, 0);
    return (i) => {
      gate.scale.x = 0.44 * x[i];
      shade(gate, y[i]);
    };
  }
  if (id === "156") {
    box(4, 0.14, 4, ink, -1, -1.25, 0);
    box(4, 2.5, 0.15, ice, -1, 0, -2);
    box(0.15, 2.5, 4, ice, -3, 0, 0);
    for (const s of [-1, 1]) box(0.15, 2.5, 1.6, ice, 1, 0, s * 1.2);
    const probes = [ball(0.42, mint, -1, 0, 0), ball(0.42, gold, 2.4, 0, 0)];
    return (i) =>
      probes.forEach((m, k) => {
        const data = k ? z : y;
        m.scale.setScalar(
          0.23 + Math.abs(data[i]) / Math.max(...data.map(Math.abs)),
        );
        m.material.color.setHex(data[i] < 0 ? gold : mint);
      });
  }
  if (["55", "68", "78", "182", "62"].includes(id)) {
    if (id === "68") {
      const bars = [-1, 1].map((v) => box(6.4, 0.54, 0.58, gold, 0, 0, v));
      for (const u of [-2, 0, 2]) box(0.35, 0.4, 3.1, ice, u, -0.45, 0);
      return (i) => bars.forEach((m, k) => shade(m, k ? z[i] : y[i]));
    }
    if (id === "55" || id === "78") {
      box(5, 0.41, 4, ink, 0, -0.7, 0);
      const fins = Array.from({ length: 13 }, (_, j) =>
        box(0.17, 1.36, 3.45, ice, (j - 6) * 0.36, 0.1, 0),
      );
      const chip = box(2.2, 0.48, 2, gold, 0, 1, 0);
      return (i) => {
        shade(chip, y[i]);
        if (z) fins.forEach((m) => shade(m, z[i]));
      };
    }
    const racks = [-1.47, 1.47].map((u) => {
      box(2.1, 4.55, 2, ink, u, 0, 0);
      return Array.from({ length: 10 }, (_, k) =>
        box(1.8, 0.29, 0.14, blue, u, k * 0.42 - 1.89, 1),
      );
    });
    return (i) =>
      racks.forEach((r, k) => r.forEach((m) => shade(m, k ? z[i] : y[i])));
  }
  if (["23", "128", "160", "38", "87", "89", "130", "136"].includes(id)) {
    if (["23", "128", "130"].includes(id)) {
      for (const s of [-1, 1]) {
        cyl(0.16, 3, ice, s * 2.7, -0.15, 0);
        box(0.37, 0.17, 2, ink, s * 2.7, 1, 0);
      }
      for (const s of [-1, 1])
        path(
          Array.from({ length: 30 }, (_, j) =>
            V((j * 5.4) / 29 - 2.7, 1 - 0.66 * sin((j * PI) / 29), s * 0.8),
          ),
          gold,
        );
    } else {
      const layers = ["87", "160"].includes(id)
        ? [0.95, 0.73, 0.52, 0.19]
        : [0.56, 0.22];
      layers.forEach((r, k) =>
        cyl(
          r,
          4.3 + k * 0.72,
          [ink, gold, ice, gold][k],
          0.36 * k - 1,
          0,
          0,
        ).rotateZ(PI / 2),
      );
    }
    const pair = [-2.7, 2.7].map((u) => ball(0.39, mint, u, 1.3, 0));
    return (i) =>
      pair.forEach((m, k) => {
        const v = k && z ? z[i] : y[i];
        shade(m, v);
        m.scale.setScalar(0.42 + norm(v, ...scale));
      });
  }
  if (["52", "54", "79", "80"].includes(id)) {
    box(5.7, 0.27, 3.4, 0x075e59, 0, -1.2, 0);
    const blocks = [-1.44, 1.44].map((u) => {
      box(2, 1.4, 2.35, ink, u, -0.33, 0);
      for (const v of [-0.6, 0.6]) cyl(0.21, 0.28, ice, u, 0.48, v);
      return box(1.65, 0.4, 0.12, blue, u, -0.25, 1.21);
    });
    return (i) =>
      blocks.forEach((m, k) => {
        const v = k ? z[i] : y[i];
        shade(m, v);
        m.scale.x = 0.05 + 0.95 * norm(v, ...scale);
      });
  }
  if (["01", "02"].includes(id)) return board(geo[id]);
  if (id === "94" || id === "92") {
    const tip = (i) =>
      V(
        -1.7 + 3.5 * cos(y[i]) + 2.5 * cos(y[i] + z[i]),
        0,
        -3.5 * sin(y[i]) - 2.5 * sin(y[i] + z[i]),
      );
    if (id === "92") root.scale.setScalar(0.74);
    const slide = (t) =>
      t < 1.2
        ? 1 + (0.7 * t) / 1.2
        : t < 2.2
          ? 1.7 - 1.2 * (t - 1.2)
          : 0.5 + (0.5 * (t - 2.2)) / 1.5;
    const height = (i) => (id === "94" ? slide(x[i]) : 0.5);
    const points = x.map((_, i) => tip(i).setY(height(i) - 1.7));
    path(points, mint);
    cyl(0.97, 0.28, ink, -1.7, -2, 0);
    cyl(0.55, 2.45, blue, -1.7, -0.72, 0);
    cyl(0.66, 0.23, gold, -1.7, 0.53, 0);
    const one = group(),
      two = group();
    one.position.set(-1.7, 0.9, 0);
    box(3.5, 0.52, 0.76, ice, 1.75, 0, 0, one);
    cyl(0.47, 0.75, ink, 3.5, 0, 0, one);
    box(2.5, 0.5, 0.65, mint, 1.25, 0, 0, two);
    cyl(0.42, 0.64, mint, 0, 0, 0, two);
    cyl(0.38, 0.72, ink, 2.5, 0, 0, two);
    const shaft = cyl(0.11, 1, ice, 0, 0, 0),
      head = ball(0.18, gold, 0, 0, 0);
    return (i) => {
      one.rotation.y = y[i];
      two.rotation.y = y[i] + z[i];
      two.position.set(-1.7 + 3.5 * cos(y[i]), 1.52, -3.5 * sin(y[i]));
      head.position.copy(points[i]);
      rod(shaft, points[i], points[i].clone().setY(2.1 + height(i)));
    };
  }
  if (id === "204") {
    const rows = geo[id][key],
      point = ([u, v, w]) => V(u * 8, 2 + w * 8, -v * 8);
    path(rows.map(point), mint);
    cyl(1.56, 0.23, ink, 0, 2.18, 0);
    const end = cyl(0.42, 0.35, gold, 0, 0, 0);
    const arms = [0, 1, 2].map((k) => {
      const dir = V(cos((k * 2 * PI) / 3), 0, -sin((k * 2 * PI) / 3)),
        base = dir.clone().multiplyScalar(1.44).setY(2);
      ball(0.28, ice, ...base);
      const upper = cyl(0.15, 1, mint, 0, 0, 0),
        lower = cyl(0.075, 1, ice, 0, 0, 0),
        joint = ball(0.2, blue, 0, 0, 0);
      return (row) => {
        let q = row[3 + k],
          p = base.clone().addScaledVector(dir, 2 * cos(q));
        p.y -= 2 * sin(q);
        joint.position.copy(p);
        rod(upper, base, p);
        rod(lower, p, point(row).addScaledVector(dir, 0.32));
      };
    });
    return (i) => {
      end.position.copy(point(rows[i]));
      arms.forEach((f) => f(rows[i]));
    };
  }
  if (id === "150" || id === "100" || id === "210") {
    const pulses = (k) =>
      cases["step_" + k][0].filter((_, j) => cases["step_" + k][1][j] === 1);
    const steps = ["x", "y", "z"].map((k) => (id === "210" ? pulses(k) : []));
    const pts = (
      id === "210"
        ? [...new Set([0, ...steps.flat()])].sort((a, b) => a - b)
        : x
    ).map((t, i) => {
      if (id === "150") return V(y[i] / 7, (geo[id][i] - 23) / 7, -z[i] / 7);
      if (id === "100") return V((y[i] - 85) / 23, 0, (48 - z[i]) / 23);
      const [u, v, w] = steps.map((s) => s.filter((r) => r <= t).length);
      return V(u * 0.7 - 2, w * 0.7 - 1, 1 - v * 0.7);
    });
    if (id !== "150") box(7, 0.28, 4.3, ink, 0, id === "100" ? -0.2 : -1.3, 0);
    path(pts, blue);
    const line = path(pts, mint),
      marker = ball(0.16, gold, 0, 0, 0);
    const spindle = id === "100" ? cyl(0.23, 1.6, ice, 0, 0, 0) : null;
    return (i, t) => {
      let j =
        id === "210" ? new Set(steps.flat().filter((v) => v <= t)).size : i;
      line.geometry.setDrawRange(0, j + 1);
      marker.position.copy(pts[j]);
      if (spindle) spindle.position.copy(pts[j]).setY(1);
    };
  }
  if (id === "141" || id === "70" || id === "216") {
    const grid = Object.values(cases),
      all = grid.flatMap((r) => r[1]),
      lo = Math.min(...all),
      hi = Math.max(...all);
    const pt = (i, j) =>
      V(
        (6 * i) / (x.length - 1) - 3,
        3 * norm(grid[j][1][i], lo, hi) - 1.6,
        (4 * j) / (grid.length - 1) - 2,
      );
    grid.forEach((r, j) =>
      path(
        x.map((_, i) => pt(i, j)),
        Object.keys(cases)[j] === key ? gold : mint,
      ),
    );
    x.forEach((_, i) =>
      path(
        grid.map((r, j) => pt(i, j)),
        blue,
      ),
    );
    const dot = ball(0.13, gold, 0, 0, 0);
    return (i) => dot.position.copy(pt(i, Object.keys(cases).indexOf(key)));
  }
  if (id === "82") {
    box(6.8, 0.22, 0.9, ink, 0, -1.6, 0);
    for (let k = 0; k < b; k++)
      cyl(0.038, 0.54, ice, (k - (b - 1) / 2) * 0.1, -1.25, 0);
    const pts = x.map((t, i) => {
      const r = 4.3 * Math.max(0.02, 1 + y[i] / 45);
      return V(r * sin((t * PI) / 180), r * cos((t * PI) / 180) - 0.98, 0);
    });
    path(pts, mint);
    const dot = ball(0.1, gold, 0, 0, 0);
    return (i) => dot.position.copy(pts[i]);
  }
  if (id === "86") {
    box(7, 0.16, 3, ink, 0, -0.3, 0);
    box(0.38, 1, 0.9, ice, -3, 0.25, 0);
    const rays = [a, 52].map((v, k) => {
      const c = k ? gold : mint,
        p = V(v * 0.09 - 3, 0.38, k ? 1 : -1);
      box(0.4, 1, 0.5, c, ...p);
      path([V(-3, 0.38, 0), p], c);
      const wave = ball(0.11, ice, 0, 0, 0);
      return (t) =>
        wave.position.lerpVectors(V(-3, 0.38, 0), p, 1 - Math.abs(1 - (t % 2)));
    });
    return (i) => rays.forEach((f) => f((i / (x.length - 1)) * 6));
  }
  if (
    id === "04" ||
    id === "17" ||
    id === "30" ||
    id === "59" ||
    id === "56" ||
    id === "194"
  ) {
    const values =
      geo[id] || x.map((_, i) => [y[i], z?.[i]].filter((v) => v !== undefined));
    const n = values[0].length,
      lo = Math.min(...values.flat()),
      hi = Math.max(...values.flat());
    box(n * 1.65, 0.3, 2, ink, 0, -1.9, 0);
    const bars = values[0].map((_, k) => {
      const u = 1.65 * (k - (n - 1) / 2);
      cyl(0.32, 0.25, ice, u, 1.82, 0);
      cyl(0.68, 0.15, ink, u, 1.68, 0);
      const shell = cyl(0.68, 3.35, ice, u, 0, 0);
      shell.material.transparent = true;
      shell.material.opacity = 0.22;
      shell.material.depthWrite = false;
      return cyl(0.62, 1, k % 2 ? gold : mint, u, 0, 0);
    });
    return (i) =>
      bars.forEach((o, k) => {
        o.scale.y = 0.25 + 3 * norm(values[i][k], lo, hi);
        o.position.y = -1.67 + o.scale.y / 2;
      });
  }
  if (id === "98") {
    box(6, 0.26, 2.6, ink, 0, -2.2, 0);
    const tanks = [-1.55, 1.55].map((u, k) => {
      const tank = cyl(1.15, 4.3, ice, u, 0.08, 0);
      tank.material.transparent = true;
      tank.material.opacity = 0.19;
      tank.material.depthWrite = false;
      cyl(1.2, 0.16, ink, u, 2.25, 0);
      return cyl(1.09, 1, k ? gold : mint, u, 0, 0);
    });
    box(1, 0.25, 0.25, ice, 0, -1.72, 0);
    return (i) =>
      tanks.forEach((o, k) => {
        o.scale.y = 5 * (k ? z[i] : y[i]);
        o.position.y = o.scale.y / 2 - 2;
      });
  }
  if (id === "57") {
    const pair = [mint, gold].map((c) => {
      const g = group();
      for (let k = 0; k < 7; k++)
        mesh(
          new T.TorusGeometry(0.72 + 0.23 * k, 0.09, 10, 64),
          c,
          0,
          0,
          0,
          g,
        ).rotation.x = PI / 2;
      return g;
    });
    return (i) =>
      pair.forEach((o, k) => (o.position.y = (k ? 1 : -1) * (2 - 3 * x[i])));
  }
  if (
    id === "90" ||
    id === "158" ||
    id === "102" ||
    id === "83" ||
    id === "218" ||
    id === "85"
  ) {
    box(6.6, 0.48, 4.2, 0x095968, 0, -0.32, 0);
    box(6.6, 0.08, 4.2, gold, 0, -0.58, 0);
    if (id === "158") {
      box(3, 0.6, 2.6, ink, 0, 0.4, 0);
      const pins = Array.from({ length: 8 }, (_, k) =>
        cyl(0.17, 1.24, gold, ((k % 4) - 1.5) * 1.31, 0, k < 4 ? 1.64 : -1.64),
      );
      return (i) => pins.forEach((m, k) => (m.visible = k < x[i]));
    }
    if (id === "90") {
      const pairs = [-1.63, 1.63].map((u, k) => [
        box(1, 0.16, 4, k ? gold : mint, u, 0, 0),
        ...[-1, 1].map(() => box(1, 0.16, 4, ice, u, 0, 0)),
      ]);
      return (i) =>
        pairs.forEach(([c, l, r], k) => {
          c.scale.x = x[i];
          const w = 1.49 - x[i] / 2 - (k ? 0.2 : 0.12);
          l.scale.x = r.scale.x = w;
          l.position.x = c.position.x - 1.49 + w / 2;
          r.position.x = c.position.x + 1.49 - w / 2;
        });
    }
    if (id === "85") {
      for (const sign of [-1, 1])
        path(
          [
            [-3, 0],
            [-2, 0],
            [-1, sign],
            [1, sign],
            [2, 0],
            [3, 0],
          ].map(([u, v]) => V(u, 0.2, v)),
          mint,
        );
      const port = ball(0.35, gold, 3, 0.2, 0);
      return (i) => port.scale.setScalar(0.18 + y[i]);
    }
    const strips = [mint, gold].map((c, k) =>
      box(6, 0.18, 0.55, c, 0, 0.1, k ? 0.54 : -0.54),
    );
    return (i) =>
      strips.forEach((s, k) =>
        s.material.emissive
          .setHex(k ? gold : mint)
          .multiplyScalar(norm(k ? z[i] : y[i], ...limits(k ? z : y))),
      );
  }
  if (id === "50" || id === "170" || id === "91") {
    const value = (k, t) => {
      const [times, vs] = cases[k];
      return vs[
        Math.max(
          0,
          times.findLastIndex((v) => v <= t),
        )
      ];
    };
    if (id === "50") {
      const lights = ["ns", "ew"].map((d, k) => {
        const u = k ? 1.4 : -1.4;
        box(1.6, 4.4, 0.9, ink, u, 0, 0);
        cyl(0.14, 1, ice, u, -2.7, 0);
        return ["red", "yellow", "green"].map((name, j) => {
          const c = [red, 0xffbf00, mint][j],
            m = cyl(0.52, 0.3, ink, u, 1.32 - 1.32 * j, 0.5);
          m.rotation.x = PI / 2;
          return (t) =>
            m.material.color.setHex(value(d + "_" + name, t) ? c : 0x354453);
        });
      });
      return (i, t) => lights.flat().forEach((f) => f(t));
    }
    for (let k = 0; k < 11; k++) box(0.29, 0.18, 3, ink, k * 0.6 - 3, -0.4, 0);
    for (const s of [-1, 1]) box(6.8, 0.18, 0.2, ice, 0, -0.2, s);
    const sensors = (
      id === "91"
        ? ["sensor", "gate"]
        : ["entry_a", "entry_b", "exit_a", "exit_b"]
    ).map((name, k) => {
      const m = box(
        0.34,
        0.76,
        0.36,
        ink,
        (k % 2) * 0.7 + (k < 2 ? -2.6 : 1.9),
        0.27,
        1,
      );
      return (i, t) =>
        m.material.color.setHex(
          (id === "91" ? (k ? z[i] : y[i]) : value(name, t)) ? gold : blue,
        );
    });
    if (id === "91") {
      const gate = box(0.28, 0.45, 2, mint, 1.8, 0.4, 0);
      sensors.push((i) => (gate.position.z = z[i] ? 0 : -2));
    }
    return (i, t) => sensors.forEach((f) => f(i, t));
  }
  if (id === "71" || id === "74" || id === "76") {
    function satellite(color) {
      const g = group();
      box(1, 1.35, 1, ice, 0, 0, 0, g);
      cyl(0.42, 0.25, color, 0, 0.76, 0, g);
      for (const s of [-1, 1]) {
        box(0.35, 0.1, 0.12, gold, s * 0.6, 0, 0, g);
        for (let k = 0; k < 3; k++)
          for (let j = 0; j < 3; j++)
            box(0.39, 0.42, 0.09, color, s * (0.95 + 0.42 * k), j * 0.45, 0, g);
      }
      return g;
    }
    if (id === "76") {
      ball(1.68, blue, 0, 0, 0);
      mesh(new T.TorusGeometry(3, 0.014, 8, 100), ice, 0, 0, 0).rotation.x =
        PI / 2;
      const g = satellite(mint);
      g.scale.setScalar(0.41);
      const light = ball(0.32, gold, 0, 0, 0);
      return (i) => {
        const [deg, eclipse] = geo[id][i],
          q = (deg * PI) / 180;
        g.position.set(3 * cos(q), 0, 3 * sin(q));
        g.rotation.y = -q;
        light.visible = !eclipse;
        light.position.copy(g.position).setY(0.8);
      };
    }
    const sats = [mint, gold].map((c, k) => {
      const g = satellite(c);
      g.scale.setScalar(0.74);
      g.position.x = k ? 1.8 : -1.8;
      return g;
    });
    const angles = [y, z].map((arr) => {
      let sum = 0;
      return arr.map(
        (v, i) => (sum += i ? (x[i] - x[i - 1]) * (v + arr[i - 1]) * 1.5 : 0),
      );
    });
    return (i) =>
      sats.forEach((g, k) => {
        if (id === "71") g.rotation.y = angles[k][i];
        else g.scale.x = 0.74 * (1 - [y, z][k][i]);
      });
  }
  if (id === "75" || id === "222") {
    const pair = [mint, gold].map((c, k) => {
      const g = group();
      g.position.x = k ? 1.82 : -1.82;
      if (id === "75") {
        cyl(0.45, 3.8, ice, 0, 0, 0, g);
        mesh(new T.CylinderGeometry(0, 0.45, 1, 28), c, 0, 2.4, 0, g);
        cyl(0.5, 0.45, c, 0, -1.7, 0, g);
      } else {
        box(3, 0.18, 1.85, c, 0, 0, 0, g);
        box(0.96, 0.26, 0.96, ink, 0, 0.19, 0, g);
        for (let n = 0; n < 8; n++)
          cyl(0.08, 0.26, ice, n * 0.35 - 1.22, 0, 0.71, g);
      }
      return g;
    });
    return (i) =>
      pair.forEach(
        (g, k) =>
          (g.rotation.z = (k ? z[i] : y[i]) * (id === "75" ? 1 : PI / 180)),
      );
  }
  if (id === "97" || id === "162") {
    box(5.4, 0.52, 2, blue, 0, 0, 0);
    box(2, 0.65, 1.85, ice, -0.6, 0.55, 0);
    const wheels = [];
    for (const s of [-1, 1])
      for (const r of [-1, 1]) {
        const g = group();
        g.position.set(1.8 * s, -0.25, 1.28 * r);
        cyl(0.76, 0.46, ink, 0, 0, 0, g).rotation.x = PI / 2;
        box(0.12, 1.25, 0.5, s > 0 ? mint : gold, 0, 0, 0, g);
        wheels.push(g);
      }
    let sum = 0;
    const rotation = z.map(
      (v, i) => (sum += i ? (x[i] - x[i - 1]) * (v + z[i - 1]) * 1.5 : 0),
    );
    return (i) =>
      wheels.forEach((g) => {
        if (id === "97" && g.position.x > 0) g.rotation.y = (z[i] * PI) / 180;
        else if (id === "162") g.rotation.z = -rotation[i];
      });
  }
  if (id === "148" || id === "208" || id === "202" || id === "206") {
    const lo = Math.min(...y, ...z),
      hi = Math.max(...y, ...z);
    const pair = [mint, gold].map((c, k) => {
      const u = k ? 1 : -1;
      box(6.5, 0.3, 0.4, ink, 0, 0, u);
      const g = group();
      g.position.z = u;
      box(1, 0.64, 0.86, c, 0, 0, 0, g);
      cyl(0.26, 0.82, ice, 0, 0.66, 0, g);
      return g;
    });
    return (i) =>
      pair.forEach(
        (g, k) => (g.position.x = 5 * norm(k ? z[i] : y[i], lo, hi) - 2.5),
      );
  }
  if (
    id === "05" ||
    id === "58" ||
    id === "99" ||
    id === "66" ||
    id === "172"
  ) {
    cyl(1.42, 0.95, ink, 0, 0, 0);
    cyl(0.42, 2.65, ice, 0, 0.3, 0);
    const coils = Array.from({ length: 12 }, (_, k) => {
      let q = (k * PI) / 6;
      const g = group();
      g.position.set(2.27 * cos(q), 0, 2.27 * sin(q));
      g.rotation.y = -q;
      box(1.25, 1.2, 0.52, ink, 0, 0, 0, g);
      return box(0.85, 1.4, 0.85, gold, 0, 0, 0, g);
    });
    const rangeA = limits(y),
      rangeB = z ? limits(z) : rangeA;
    const pointer = group();
    pointer.visible = id === "05";
    box(1.4, 0.18, 0.18, mint, 0.98, 0.77, 0, pointer);
    return (i) => {
      let v = y[i],
        w = z?.[i] ?? 0;
      const vals = [v, w, -v - w],
        peak = Math.max(Math.abs(v), Math.abs(w), Math.abs(v + w), 0.00001);
      pointer.rotation.y = Math.atan2((v + 2 * w) / Math.sqrt(3), v);
      coils.forEach((m, k) => {
        const s =
          id === "05"
            ? vals[k % 3] / peak
            : norm(k % 2 && z ? w : v, ...(k % 2 ? rangeB : rangeA));
        m.material.color
          .setHex(ink)
          .lerp(
            new T.Color(s < 0 ? red : k % 2 && id !== "05" ? gold : mint),
            Math.abs(s),
          );
      });
    };
  }
}
const limits = (arr) => [Math.min(...arr), Math.max(...arr)];
export function clear() {
  animate = null;
  if (root) {
    root.traverse((o) => {
      o.geometry?.dispose();
      o.material?.dispose();
    });
    scene.remove(root);
    root = null;
  }
  stage.hidden = true;
}
export function setup(...args) {
  clear();
  root = group(scene);
  animate = build(...args);
  stage.hidden = !animate;
  if (previous !== args[0]) reset();
  previous = args[0];
}
export function update(i, t) {
  if (animate) {
    animate(i, t);
    render();
  }
}
