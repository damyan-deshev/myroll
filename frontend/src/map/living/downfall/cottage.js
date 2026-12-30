import * as T from "three";
import { Batch, bucket, random, tau } from "./craft.js";
import { cloud } from "./marsh.js";
import { figurine } from "./pieces.js";
import { miniatures, loadGeometry } from "../scenery.js";

const timber = 0x5a3428,
  trim = 0x39251f,
  oak = 0x996140,
  gold = 0xc39845,
  damask = 0x8c3743,
  flax = 0xddd2a4,
  jade = 0x477462,
  iron = 0x454239;
const boards = [0x93603c, 0x885635, 0x765030, 0x936141, 0x87513b, 0x765038];
const glass = [0x41837b, 0x936643, 0x758238, 0x773953, 0x4c5f7c];
// East and south edges are owned by the tile on their west or north.
const doors = new Set([
  "1/-5/-1/e",
  "1/6/-5/e",
  "1/6/-2/e",
  "1/6/2/e",
  "1/3/4/s",
  "2/-7/-3/s",
  "2/-5/-3/s",
  "2/-3/-3/e",
  "2/2/-3/e",
  "2/2/-1/s",
  "2/4/1/s",
  "2/7/1/s",
  "2/9/4/e",
  "2/1/3/e",
  "2/-4/3/s",
  "2/-3/6/e",
  "2/-9/1/e",
  "2/1/-1/s",
  "3/1/-1/e",
  "3/0/3/s"
]);
const windows = new Set([
  "1/-9/-3/e",
  "1/-9/1/e",
  "1/2/-7/s",
  "1/-5/-5/e",
  "1/8/-4/e",
  "1/8/2/e",
  "1/0/4/s",
  "2/-7/-8/s",
  "2/0/-8/s",
  "2/7/-7/s",
  "2/9/-5/e",
  "2/-7/7/s",
  "2/5/7/s",
  "2/-9/-6/e",
  "2/9/2/e",
  "2/-6/-2/s",
  "3/0/-5/s",
  "3/4/0/e",
  "3/-5/0/e"
]);
function structure(b, f, tiles, r) {
  const rooms = new Map(tiles.map(([, x, z, n]) => [x + "," + z, n]));
  const outside = (x, z, n) =>
    n === 6 ||
    n === 4 ||
    n === 14 ||
    (n === 11 && (x === 10 || z === -7)) ||
    (n === 16 && x === -9) ||
    (n === 18 && z === 4);
  function wall(x, z, dx, dz, room) {
    const other = rooms.get(x + dx + "," + (z + dz));
    if (other === room || (other && dx + dz < 0)) return;
    if (outside(x, z, room) && (!other || outside(x + dx, z + dz, other))) return;
    const edge = [f, Math.min(x, x + dx), Math.min(z, z + dz), dx ? "e" : "s"].join("/");
    const door = doors.has(edge),
      window = windows.has(edge);
    const u = x + dx * 0.5,
      v = z + dz * 0.5;
    const part = (col, t, y, w, h, d) => b.box(col, u + dz * t, y, v + dx * t, dx ? d : w, h, dx ? w : d);
    const h = door ? 0.18 : window ? 0.42 : other ? 0.76 : 1.04;
    for (let i = 0; i < 4; i++)
      part(i % 2 ? timber : 0x684032, 0, ((i + 0.5) * h) / 4, 1, h / 4 - 0.008, 0.118);
    part(door ? gold : 0x996948, 0, h + 0.025, 1.02, 0.054, 0.145);
    if ((!other && !door && r() < 0.32) || door || window) {
      for (const s of [-1, 1]) part(trim, s * 0.432, 0.58, 0.103, 1.2, 0.155);
    }
    if (window) {
      part(room === 17 ? 0x83a44c : 0x528888, 0, 0.756, 0.77, 0.58, 0.062);
      part(oak, 0, 0.76, 0.045, 0.66, 0.095);
      part(timber, 0, 0.765, 0.8, 0.046, 0.09);
      part(oak, 0, 1.07, 0.91, 0.068, 0.134);
    } else if (door) {
      // Low thresholds keep each opening readable from overhead.
      for (let j = 0; j < 5; j++) part(oak, 0.145 * (j - 2), 0.177, 0.135, 0.12, 0.166);
      for (const s of [-1, 1]) part(gold, s * 0.43, 0.97, 0.119, 0.074, 0.18);
    } else if (!other && r() < 0.53)
      for (let i = 0; i < 6; i++)
        b.chip(
          r() < 0.5 ? 0x777e39 : 0x465831,
          u + r() * 0.19 - 0.095 + dz * (r() - 0.5),
          1.039,
          v + r() * 0.19 - 0.095 + dx * (r() - 0.5),
          0.115,
          0.063 + r() * 0.081,
          0.093
        );
  }
  for (const [, x, z, n] of tiles) {
    const pool = f === 1 && x >= -2 && x <= 4 && z >= -4 && z <= 2;
    const height = pool
      ? -0.27
      : n === 4
        ? f === 1
          ? 0.18 + 0.32 * (z + 2)
          : -0.86 + 0.27 * (z + 2)
        : n === 14 && x === 11
          ? -0.4
          : 0;
    b.box(trim, x, height - 0.191, z, 1, 0.307, 1);
    for (let i = 0; i < 4; i++) {
      const c = pool ? [0x416456, 0x375c4f, 0x5b8262][(r() * 3) | 0] : boards[(r() * 6) | 0];
      b.box(c, x + (i - 1.5) * 0.25, height - 0.028, z, 0.242, 0.058, 0.993);
      if (!pool && r() < 0.47)
        b.box(0x543728, x + (i - 1.5) * 0.25, height + 0.002, z + 0.414, 0.026, 0.008, 0.022);
    }
    if (n === 4) {
      for (let j = 1; j <= 2; j++) b.box(oak, x, height + j * 0.096, z + j * 0.166, 0.96, 0.083, 0.162);
      b.box(timber, x + 0.45, height + 0.39, z, 0.08, 0.8, 0.084);
      b.box(oak, x + 0.45, height + 0.77, z, 0.089, 0.073, 1.12, [-0.3, 0, 0]);
    }
    for (const [dx, dz] of [
      [1, 0],
      [0, 1],
      [-1, 0],
      [0, -1]
    ])
      wall(x, z, dx, dz, n);
  }
}
function furnish(group, b, f, r, updates) {
  const box = (...args) => b.box(...args);
  function stool(x, z, y = 0.36) {
    b.drum(oak, x, y, z, 0.238, 0.091, 0.238, 10);
    for (let i = 0; i < 3; i++)
      b.beam(
        timber,
        [x + 0.181 * Math.cos(i * 2.094), 0.01, z + 0.18 * Math.sin(i * 2.094)],
        [x + 0.14 * Math.cos(i * 2.094), y, z + 0.14 * Math.sin(i * 2.094)],
        0.032
      );
  }
  function table(x, z, w, d, h = 0.54, col = oak) {
    box(timber, x, h - 0.093, z, w, 0.136, d);
    for (let j = 0; j < 4; j++)
      box(col, x, h - 0.014, z + (d * (j - 1.5)) / 4, w + 0.038, 0.032, d / 4 - 0.012);
    for (const i of [-1, 1])
      for (const j of [-1, 1])
        box(trim, x + i * (w * 0.5 - 0.096), h / 2, z + j * (d * 0.5 - 0.096), 0.087, h, 0.096);
  }
  function rug(x, z, w, d, col, a = 0.08) {
    for (const [i, t] of [trim, gold, col, 0xcb9b59, col].entries())
      box(t, x, 0.009 + i * 0.006, z, w - i * 0.085, 0.011, d - i * 0.085, [0, a, 0]);
    box(gold, x, 0.044, z, 0.42, 0.012, 0.42, [0, a + 0.785, 0]);
    box(col, x, 0.054, z, 0.3, 0.012, 0.3, [0, a + 0.785, 0]);
  }
  function jar(x, y, z, s = 0.1, col = glass[Math.floor(r() * 5)]) {
    b.drum(col, x, y + s, z, s, s * 1.95, s * 0.88, 9);
    b.drum(0xb79254, x, y + s * 2.06, z, s * 0.76, s * 0.24);
    b.ring(0xebd290, x, y + s * 1.7, z, s * 0.93, 0.009);
  }
  function cupboard(x, z, n = 5) {
    box(timber, x, 0.642, z, 0.34, 1.28, n * 0.29);
    for (let j = 0; j < 4; j++) {
      box(oak, x, j * 0.397 + 0.062, z, 0.53, 0.065, n * 0.29 + 0.05);
      if (j < 3)
        for (let k = 0; k < n; k++)
          jar(
            x + (x < 0 ? 0.149 : -0.149),
            j * 0.397 + 0.096,
            z + (k - (n - 1) / 2) * 0.288,
            0.085 + r() * 0.04
          );
    }
  }
  function dishes(x, z, h = 0.55) {
    for (let j = 0; j < 3; j++)
      b.drum(j === 1 ? jade : flax, x + j * 0.013, h + 0.036 * j, z, 0.14, 0.044, 0.19);
    for (let i = 0; i < 4; i++)
      b.seed(
        i % 2 ? 0xa95931 : 0x868032,
        x + r() * 0.19 - 0.09,
        h + 0.125,
        z + r() * 0.18 - 0.09,
        0.06,
        0.044,
        0.054
      );
  }
  function lantern(x, y, z, col = 0xffac55) {
    const lamp = new T.PointLight(col, 2.4, 4.35, 1.75);
    lamp.position.set(x, y + 0.22, z);
    group.add(lamp);
    b.drum(flax, x, y + 0.126, z, 0.058, 0.25);
    b.drum(gold, x, y + 0.024, z, 0.133, 0.05);
    const ember = new T.Mesh(
      new T.IcosahedronGeometry(0.069, 1),
      new T.MeshBasicMaterial({ color: 0xffe7a4 })
    );
    ember.position.set(x, y + 0.325, z);
    group.add(ember);
    const k = 3 + r() * 4,
      phase = r() * tau;
    updates.push((t) => {
      const s = 1 + 0.22 * Math.sin(k * t + phase) + 0.12 * Math.sin(13 * t + 3 * phase);
      ember.scale.y = s * 1.63;
      lamp.intensity = 2.18 * s;
    });
  }
  function bed(x, z, col) {
    box(timber, x, 0.22, z, 1.41, 0.4, 2.1);
    box(flax, x, 0.45, z, 1.32, 0.19, 2);
    for (let j = 0; j < 9; j++)
      box(j % 3 ? col : 0xb99365, x, 0.57 + r() * 0.045, z - 0.38 + j * 0.149, 1.34, 0.137, 0.16);
    b.seed(0xe4c992, x, 0.644, z - 0.68, 0.51, 0.156, 0.29);
    for (const s of [-1, 1]) box(oak, x + s * 0.68, 0.47, z - 0.993, 0.118, 0.98, 0.11);
  }
  function mirror(x, z, scale) {
    const m = new T.Mesh(
      new T.SphereGeometry(1, 22, 18),
      new T.MeshStandardMaterial({ color: 0x709a95, metalness: 0.63, roughness: 0.18 })
    );
    m.scale.set(0.4 * scale, 0.755 * scale, 0.057);
    m.position.set(x, 0.85 * scale, z);
    group.add(m);
    for (let j = 0; j < 27; j++) {
      const a = (j * tau) / 27;
      b.seed(
        j % 3 ? gold : oak,
        x + 0.412 * scale * Math.sin(a),
        (0.85 + 0.751 * Math.cos(a)) * scale,
        z,
        0.063,
        0.085,
        0.062
      );
    }
    box(trim, x, 0.062, z, 1, 0.122, 0.42);
  }
  function spiral(x, z) {
    b.drum(timber, x, 0.766, z, 0.086, 1.59);
    for (let j = 0; j < 15; j++) {
      const a = j * 0.34;
      box(
        j % 2 ? oak : 0x774530,
        x + Math.sin(a) * 0.5,
        0.04 + j * 0.083,
        z + Math.cos(a) * 0.5,
        0.282,
        0.076,
        0.892,
        [0, a, 0]
      );
    }
    b.ring(gold, x, 0.119, z, 0.888, 0.04);
  }
  function cage(x, z, y, s) {
    for (let j = 0; j < 9; j++) {
      const a = (tau * j) / 9;
      b.beam(
        iron,
        [x + s * Math.sin(a), y, z + s * Math.cos(a)],
        [x + s * Math.sin(a), y + s * 1.81, z + s * Math.cos(a)],
        0.019
      );
    }
    for (const j of [0, 1.81]) b.ring(iron, x, y + j * s, z, s, 0.03);
    b.ring(gold, x, y + s * 1.98, z, 0.082, 0.022, [0, 0, 0]);
  }

  const glow = cloud(group, false);
  function glint(x, y, z, color, size) {
    const puff = glow(color);
    puff.position.set(x, y, z);
    puff.scale.setScalar(size);
    puff.material.opacity = 0.32;
  }
  if (f === 1) {
    const pool = new T.Mesh(
      new T.PlaneGeometry(6.96, 6.96),
      new T.ShaderMaterial({
        uniforms: { time: { value: 0 } },
        vertexShader: `varying vec2 p;
      void main(){p=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
        fragmentShader: `varying vec2 p;uniform float time;
      void main(){
       vec2 q=p;float t=time*.36;
       for(int i=1;i<=4;i++){ q+=.18*sin(float(i)*q.yx*2.7+t*float(i))+ .08*cos(4.1*q.xy-t); }
       float light=sin(q.x*4.+q.y*2.+t)*.5+.5;
       float moss=smoothstep(2.45,3.54,max(abs(p.x),abs(p.y)));
       float ripple=sin(length(p)*21.-time*2.9+light)*.5+.5;
       vec3 c=mix(vec3(.073,.215,.193),vec3(.39,.54,.27),light*.39+.41*moss);
       gl_FragColor=vec4(c+vec3(.38,.47,.29)*pow(ripple,10.)*pow(light,4.),.87);
      }`,
        transparent: true
      })
    );
    pool.position.set(1, -0.185, -1);
    pool.rotation.x = -Math.PI * 0.5;
    group.add(pool);
    updates.push((t) => (pool.material.uniforms.time.value = t));
    for (let i = 0; i < 36; i++) {
      const a = (i * tau) / 12 + (i > 11 && i < 24 ? 0.26 : 0);
      box(
        i % 2 ? 0x676851 : 0x817b60,
        1 + 0.63 * Math.sin(a),
        -0.08 + 0.222 * Math.floor(i / 12),
        -1 + 0.63 * Math.cos(a),
        0.324,
        0.216,
        0.18,
        [0, a, 0]
      );
    }
    b.drum(0x102529, 1, 0.038, -1, 0.54, 0.072);
    for (let j = 0; j < 4; j++)
      box(oak, 4 - j * 0.16, -0.02 - j * 0.057, 2 - j * 0.16, 1.23, 0.1, 0.25, [0, 0.78, 0]);
    for (let j = 0; j < 55; j++) {
      const a = tau * r(),
        d = 1.28 + 2.01 * r();
      b.drum(
        j % 2 ? 0x97a854 : 0x64772c,
        1 + d * Math.cos(a),
        -0.174,
        -1 + d * Math.sin(a),
        r() * 0.096 + 0.02,
        0.011
      );
    }
    mirror(4, -3, 1);
    spiral(-3.5, -5.51);
    table(-0.49, -6, 2.1, 0.64);
    dishes(-1, -6);
    dishes(0.13, -6);
    lantern(-0.46, 0.55, -6);
    for (const x of [-1, 4]) {
      table(x, 4, 1.15, 0.61);
      dishes(x, 4);
      stool(x - 0.8, 4);
    }
    for (let j = 0; j < 7; j++) {
      const x = 3.68 + (j % 4) * 0.574,
        z = -6.16 + Math.floor(j / 4) * 0.68,
        h = j < 4 ? 0.87 : 0.55;
      b.drum(trim, x, 0.06, z, 0.18, 0.1);
      b.drum(oak, x, h / 2, z, 0.046, h);
      b.drum(j === 3 ? 0xab8357 : glass[j % 5], x, h * 0.72, z, 0.203, h * 0.57, 0.155);
      b.seed(0xb4986d, x, h + 0.065, z, 0.123, 0.16, 0.12);
      b.beam(oak, [x - 0.242, h * 0.87, z], [x + 0.242, h * 0.87, z], 0.05);
    }
    // A wall of irregular drawers, including a single unblinking wooden eye.
    const gaze = Array.from({ length: 11 }, () => new Batch());
    box(trim, -8.32, 1.024, -1.16, 0.306, 2.19, 3.76);
    for (let i = 0; i < 9; i++)
      for (let j = 0; j < 5; j++) {
        const y = 0.244 + j * 0.401,
          z = -2.79 + i * 0.412,
          w = 0.12 + r() * 0.038;
        const wood = i === 5 && j === 2;
        box(boards[(i * 3 + j) % 6], -8.129, y, z, 0.124, 0.377, 0.391);
        box(0x34211a, -8.054, y, z, 0.062, 0.293, 0.311);
        b.ring(j % 3 ? 0xaf8445 : 0x9b622f, -8.018, y, z, w + 0.012, 0.018, [0, Math.PI / 2, 0], 16);
        b.seed(wood ? 0xce8034 : 0xd9caad, -8.014, y, z, 0.112, w, w);
        const side = r() * 0.098 - 0.049,
          up = r() * 0.109 - 0.055;
        const iris = wood ? b : gaze[(i * 3 + j * 5) % gaze.length];
        iris.seed(
          wood ? 0x813819 : [0x489e88, 0x768ba2, 0x733018, 0xa8842b, 0x475637][(r() * 5) | 0],
          -7.914,
          y + up,
          z + side,
          0.033,
          0.081,
          0.081
        );
        iris.seed(0x1e1514, -7.89, y + up, z + side, 0.025, 0.048, 0.045);
        if (!wood) iris.seed(0xfff2d5, -7.87, y + up + 0.026, z + side - 0.017, 0.011, 0.014, 0.014);
        if (r() < 0.27)
          b.beam(0x813622, [-8.007, y - 0.085, z], [-8.042, y - 0.208, z + 0.021], 0.016, 0.005);
      }
    // Most drawers lie still at any given instant.
    gaze.forEach((batch, j) => {
      const irises = batch.mesh();
      group.add(irises);
      updates.push((t) => {
        const shift = Math.pow(Math.max(Math.sin((0.381 + j * 0.014) * t + j * 2.39), 0), 6);
        irises.position.z = 0.036 * shift * Math.tanh(9 * Math.sin(1.69 * t + j));
        irises.position.y = 0.019 * shift * Math.cos(0.689 * t + j);
      });
    });
    table(-7, 1, 1.8, 0.74);
    lantern(-7.63, 0.55, 0.99);
    box(0x797b7a, -6.8, 0.602, 1, 0.57, 0.035, 0.231, [0, 0.35, 0]);
    for (let j = 0; j < 7; j++)
      b.chip(0xbcb9a6, -7.1 + j * 0.067, 0.642, 1.03 - j * 0.028, 0.035, 0.01, 0.049);
    // Wicker specimen with eight bent wire legs, a horse skull and uneven teeth.
    const hx = -6.11,
      hz = -1.24;
    for (let j = 0; j < 5; j++)
      b.ring(oak, hx, 0.69, hz + (j - 2) * 0.178, 0.31 - j * 0.016, 0.035, [0, 0, 0]);
    for (const s of [-1, 1])
      for (let i = 0; i < 4; i++) {
        const z = hz + (i - 1.5) * 0.371;
        b.cord(
          0x593725,
          [
            [hx, 0.65, z],
            [hx + 0.43 * s, 0.971, z],
            [hx + 0.736 * s, 0.8, z + 0.13],
            [hx + s * 0.892, 0.086, z + 0.23]
          ],
          0.039
        );
      }
    b.seed(0xc5ac78, hx, 1.13, hz, 0.22, 0.38, 0.213);
    b.seed(0xdac99b, hx + 0.183, 1.486, hz, 0.49, 0.224, 0.183, [0, 0, -0.48]);
    b.seed(0x875235, hx + 0.531, 1.249, hz, 0.204, 0.123, 0.166);
    b.seed(0x362022, hx + 0.456, 1.174, hz, 0.23, 0.087, 0.141, [0, 0, -0.224]);
    b.seed(0xc89960, hx + 0.437, 1.021, hz, 0.235, 0.047, 0.124, [0, 0, -0.207]);
    for (const s of [-1, 1]) {
      b.chip(oak, hx - 0.07, 1.819, hz + s * 0.124, 0.072, 0.236, 0.065);
      b.seed(0x251313, hx + 0.611, 1.29, hz + s * 0.112, 0.039, 0.037, 0.03);
      b.seed(0x251313, hx + 0.106, 1.602, hz + s * 0.156, 0.067, 0.066, 0.065);
      b.seed(flax, hx + 0.126, 1.626, hz + s * 0.209, 0.016, 0.018, 0.014);
      for (let j = 0; j < 6; j++)
        b.chip(flax, hx + 0.306 + j * 0.048, 1.196 - 0.012 * j, hz + s * 0.127, 0.032, 0.084, 0.037);
    }
    for (let j = 0; j < 13; j++) {
      const x = 8.1 + 0.19 * Math.sin(j),
        z = -5.13 + (j % 3) * 0.45;
      b.drum(glass[j % 5], x, 0.117 + Math.floor(j / 3) * 0.188, z, 0.214, 0.181);
    }
    cupboard(8, 2, 4);
    b.ring(gold, 7.708, 0.74, 2, 0.259, 0.041, [0, Math.PI / 2, 0]);
    for (const s of [-1, 1])
      b.drum(gold, 7.705, 0.742 + 0.091 * s, 2, s === 1 ? 0.021 : 0.127, 0.164, s === 1 ? 0.127 : 0.021);
    for (let j = 0; j < 10; j++)
      b.drum(
        j % 2 ? 0x927547 : 0xb19c6e,
        7.34,
        1.51 + j * 0.079,
        -0.04,
        0.17 + 0.18 * Math.sin(0.335 * j),
        0.082
      );
    for (let i = 0; i < 147; i++) {
      const x = -3.43 + r() * 8.9,
        z = 4.62 + r() * 1.76;
      b.seed(0x535f28, x, 0.059, z, 0.068, 0.064, 0.109);
      for (const s of [-1, 1]) b.seed(0xa6a640, x + s * 0.043, 0.111, z + 0.046, 0.022, 0.025, 0.024);
    }
    for (const [x, z, dx, dz] of [
      [-4, -6, -2, -2],
      [8, -5, 2, -2],
      [5, 6, 2, 2],
      [-3, 6, -2, 2]
    ]) {
      const corner = [x, 0.56, z];
      b.drum(timber, x, 0.29, z, 0.081, 0.58);
      b.beam(0xb99163, corner, [x + dx, 0.236, z + dz], 0.023);
      for (let i = 1; i < 4; i++)
        box(glass[i], x + (dx * i) / 4, 0.34 - 0.087 * i, z + (dz * i) / 4, 0.354, 0.42, 0.029, [
          0,
          dx * dz > 0 ? -0.79 : 0.79,
          0.08
        ]);
    }
    box(iron, 0, 0.054, 4, 0.886, 0.042, 0.86);
    for (let j = 0; j < 5; j++) box(oak, j * 0.16 - 0.32, 0.089, 4, 0.142, 0.06, 0.77);
    b.ring(gold, 0.19, 0.138, 4, 0.093, 0.017);
  }

  if (f === 2) {
    spiral(-3.48, -4.53);
    bed(-7, -5.69, 0x897157);
    for (let i = 0; i < 11; i++) {
      const x = -8.28 + 0.67 * i;
      if (i === 2) continue;
      box(gold, x, 0.79, -1.558, 0.626, 0.735, 0.061);
      box(0x392732, x, 0.79, -1.602, 0.53, 0.643, 0.043);
      b.seed(glass[i % 5], x, 0.609, -1.635, 0.211, 0.125, 0.043);
      b.seed(0xcb9b69, x, 0.87, -1.65, 0.122, 0.161, 0.053);
      for (const s of [-1, 1]) b.seed(trim, x + 0.048 * s, 0.9, -1.706, 0.02, 0.03, 0.013);
    }
    mirror(-5, -1.85, 0.7);
    for (let i = 0; i < 4; i++) {
      const z = -3.67 - 0.78 * i;
      box(trim, -8.367, 0.928, z, 0.132, 0.702, 0.67);
      box(flax, -8.287, 0.928, z, 0.037, 0.611, 0.59);
      if (i === 2) continue;
      for (const s of [-1, 1])
        b.chip(glass[i], -8.231, 0.998, z + s * 0.108, 0.042, 0.14, 0.088, [-s * 0.52, 0, 0]);
      b.beam(0x34242b, [-8.23, 0.739, z], [-8.23, 1.14, z], 0.021);
    }
    rug(0.12, -3.96, 3.8, 3.28, damask, -0.23);
    cupboard(-2.2, -6.27, 5);
    for (const s of [-1, 1]) {
      box(s < 0 ? 0x637339 : damask, s * 1.41, 0.397, -4, 0.193, 0.804, 1.25);
      for (const side of [-1, 1])
        box(s < 0 ? 0x718445 : damask, s * 1.18, 0.236, -4 + side * 0.482, 0.613, 0.414, 0.153);
    }
    b.drum(trim, 0, 0.191, -4, 0.119, 0.377);
    b.drum(oak, 0, 0.406, -4, 0.478, 0.074);
    for (const s of [-1, 1]) {
      b.drum(flax, s * 0.264, 0.524, -4, 0.083, 0.15, 0.123);
      b.drum(trim, s * 0.264, 0.6, -4, 0.109, 0.008);
      b.ring(flax, s * 0.387, 0.54, -4, 0.058, 0.017, [0, 0, 0]);
    }
    lantern(0.024, 0.457, -4.23);
    dishes(2, -6, 0.026);
    for (let j = 0; j < 7; j++) box(oak, -2.16 + j * 0.242, 0.126 + j * 0.185, -0.83, 0.24, 0.14, 0.77);
    for (const [x, z] of [
      [4, -6],
      [7, -6],
      [9, -5],
      [8, -4],
      [6, -3],
      [4, -3],
      [5, -5]
    ]) {
      cage(x, z, 0.016, 0.454);
      b.drum(0x453440, x, 0.921, z, 0.474, 0.19, 0.119);
    }
    for (const z of [-1.33, -0.74, -0.08, 0.59, 1.16]) {
      for (const s of [-1, 1]) {
        const x = 4.5 + s * 1.638;
        b.beam(iron, [x, 0.61, z], [x, 1.401, z], 0.027);
        b.chip(0x905352, x, 0.51, z, 0.144, 0.362, 0.246);
        b.seed(0xddd8bb, x, 0.681, z, 0.069, 0.153, 0.201);
      }
    }
    box(0x83a6ae, 5, 0.219, 0, 0.704, 0.389, 0.55);
    box(0xbcd8d7, 5, 0.43, 0, 0.74, 0.075, 0.59);
    glint(5, 0.56, 0, 0x91e2fc, 2);
    const cold = new T.PointLight(0x86dffd, 4.36, 3.8, 1.57);
    cold.position.set(5, 0.88, 0);
    group.add(cold);
    updates.push((t) => (cold.intensity = 3.31 + Math.pow(Math.max(Math.sin(6 * t), 0), 8) * 1.12));
    table(6, 4, 3.12, 0.84, 0.59, 0x854531);
    for (let j = 0; j < 27; j++)
      b.seed(0x61242a, 5 + r() * 2, 0.604, 3.78 + r() * 0.464, 0.095 * r() + 0.053, 0.008, 0.075);
    b.drum(iron, 9, 0.284, 2, 0.411, 0.515, 0.334);
    b.drum(0xa3672c, 9, 0.555, 2, 0.287, 0.031);
    dishes(8, 2, 0.019);
    for (const z of [3, 5, 6]) {
      box(timber, 10.43, 1.16, z, 1.96, 0.122, 0.132);
      b.beam(iron, [11, 1.16, z], [11, 0.453, z], 0.037);
      cage(11, z, -0.38, 0.483);
    }
    cupboard(-2, 1.98, 9);
    cupboard(1.19, 2.77, 12);
    table(-5.5, 1, 3.95, 0.995, 0.54, 0x907146);
    for (let j = 0; j < 3; j++)
      for (const s of [-1, 1]) {
        const x = -6.66 + j * 1.14;
        stool(x, 1 + s * 0.889, 0.28 + 0.075 * r());
        dishes(x, 1 + s * 0.292);
      }
    for (const z of [-1.36, 3.38]) {
      const s = z < 0 ? 1 : -1;
      box(timber, -4, 1.212, z, 0.796, 0.91, 0.141);
      b.seed(0x6d8346, -4, 1.282, z + s * 0.161, 0.284, 0.319, 0.242);
      for (const d of [-1, 1]) {
        b.chip(0x91a055, -4 + d * 0.321, 1.357, z + s * 0.133, 0.21, 0.091, 0.081, [0, 0, d * 0.531]);
        b.seed(0xd5c18b, -4 + d * 0.118, 1.381, z + s * 0.352, 0.051, 0.041, 0.039);
        b.seed(trim, -4 + d * 0.118, 1.385, z + s * 0.38, 0.027, 0.014, 0.013);
      }
      b.seed(0x241315, -4, 1.164, z + s * 0.342, 0.143, 0.16, 0.065);
      for (const d of [-1, 1]) b.chip(flax, -4 + d * 0.119, 1.121, z + s * 0.392, 0.03, 0.058, 0.038);
    }
    b.ring(gold, -5.44, 1.41, 1, 0.43, 0.031);
    for (let j = 0; j < 4; j++)
      lantern(-5.44 + 0.43 * Math.cos(j * 1.57), 1.41, 1 + 0.43 * Math.sin(j * 1.57));
    b.seed(0xae6228, -6.58, 0.65, 5.55, 0.764, 0.734, 0.758);
    for (let j = 0; j < 12; j++) {
      const a = (j * tau) / 12,
        x = -6.58 + Math.cos(a) * 1.1,
        z = 5.55 + Math.sin(a) * 1.1;
      b.drum(0xae6b34, x, 0.468, z, 0.171, 0.798);
      b.cord(
        0xdf9241,
        [
          [-6.58, 1.269, 5.55],
          [x, 1.49 + r() * 0.363, z],
          [x, 0.892, z]
        ],
        0.044
      );
      if (j % 2 === 0) bucket(b, x + 0.315, 0.047, z, 0.342, false);
    }
    for (let j = 0; j < 4; j++) {
      b.drum(oak, -4 + (j % 2) * 0.696, 0.379, 6 + Math.floor(j / 2) * 0.713, 0.333, 0.77);
      b.ring(iron, -4 + (j % 2) * 0.696, 0.621, 6 + Math.floor(j / 2) * 0.713, 0.333, 0.028);
    }
  }
  if (f === 3) {
    rug(-1.33, 0.81, 3.73, 2.7, 0x49625b, -0.39);
    rug(-0.382, 1.675, 1.73, 2.53, damask, 0.2);
    bed(-2.743, 1.95, 0xb38a46);
    for (let i = 0; i < 42; i++) {
      const x = -3.281 + r() * 1.25;
      b.beam(0xbda354, [x, 0.601, 1 + r() * 1.79], [x + 0.173, 0.69, 1.13 + r() * 1.7], 0.011);
    }
    for (let j = 0; j < 7; j++) box(timber, -2 + j * 0.24, 0.046 + j * 0.067, -0.547, 0.236, 0.123, 0.93);
    table(1.153, -3.07, 0.63, 1.711, 0.685);
    b.drum(0x778776, 1.12, 0.891, -3, 0.244, 0.406, 0.19);
    b.ring(0x956039, 1.361, 0.925, -3, 0.212, 0.027, [0, 0, 0]);
    b.beam(0x827455, [1, 0.825, -3], [0.58, 1.18, -3.1], 0.078, 0.049);
    // Each knuckle follows the preceding phalanx. A pale shoot grows toward
    // the spout, with shorter little fingers and a thumb on alternating sides.
    box(0x5c3523, -1.47, 0.156, -3.747, 3.889, 0.313, 0.746);
    box(0x302722, -1.47, 0.332, -3.747, 3.761, 0.058, 0.674);
    for (let j = 0; j < 8; j++) {
      const x = -3.22 + j * 0.501,
        z = -3.73 + (j % 2 ? 0.127 : -0.126);
      const h = 0.47 + r() * 0.604 + (j === 2 ? -0.18 : j === 6 ? 0.19 : 0),
        lean = 0.14 + r() * 0.228,
        tone = [0xd5bd8c, 0xa39e71, 0xe3c68b, 0x9ca279][j % 4];
      const palm = [x + lean, 0.399 + h, z],
        s = j % 2 ? 1 : -1;
      b.cord(tone, [[x, 0.31, z], [x - 0.027, 0.545, z], palm], 0.081);
      b.seed(tone, ...palm, 0.148, 0.197, 0.082, [0.14 * s, 0, -0.24]);
      for (let d = 0; d < 5; d++) {
        let p = [palm[0] + s * (d - 1.6) * 0.056, palm[1] + (d === 4 ? 0 : 0.125), z];
        // A single finger curls at the knuckle while the rest of the bed stays still.
        const twitches = (j === 6 && d === 2) || (j === 1 && d === 0);
        const finger = twitches ? new Batch() : b;
        const pivot = p;
        const bend = r() * 0.59 + (j === 1 || j === 5 ? 0.56 : 0),
          extent = [0.277, 0.324, 0.307, 0.245, 0.224][d];
        for (let k = 0; k < 3; k++) {
          const a = 0.21 + s * (d - 1.42) * 0.214 + (d === 4 ? s * 0.51 : 0) + k * 0.055,
            len = extent * [0.45, 0.31, 0.24][k],
            v = k * bend;
          const q = [
            p[0] + Math.sin(a) * len,
            p[1] + len * Math.cos(a) * Math.cos(v),
            p[2] + len * Math.sin(v)
          ];
          finger.beam(tone, p, q, 0.032 - k * 0.004, 0.028 - k * 0.004);
          finger.seed(
            k === 2 ? 0xa57d50 : tone,
            ...q,
            0.031 - k * 0.005,
            0.035 - k * 0.004,
            0.03 - k * 0.004
          );
          p = q;
        }
        if (twitches) {
          const digit = finger.mesh();
          digit.position.set(...pivot);
          digit.geometry.translate(-pivot[0], -pivot[1], -pivot[2]);
          group.add(digit);
          updates.push((t) => {
            const reach = Math.pow(Math.max(0, Math.sin(j === 6 ? t * 0.68 - 0.61 : t * 0.411 - 2.03)), 14);
            digit.rotation.x = reach * (j === 6 ? 0.68 : 0.37);
            digit.rotation.z = -reach * 0.18;
          });
        }
      }
      for (let k = 0; k < 4; k++)
        b.chip(0x62733a, x + (r() - 0.5) * 0.24, 0.435, z, 0.083, 0.152, 0.036, [0.3, k, -0.58]);
    }
    lantern(0.386, 0.046, -2.8);
    box(trim, 1, 0.241, 3, 0.82, 0.473, 0.581);
    box(0xae8041, 1, 0.459, 3, 0.862, 0.09, 0.615);
    table(4, -2, 0.627, 1.23);
    b.seed(flax, 4, 0.875, -2, 0.184, 0.236, 0.199);
    for (const s of [-1, 1]) b.beam(gold, [4, 0.76, -2], [4 + 0.1 * s, 0.55, -1.912], 0.026);
    for (let i = 0; i < 37; i++) {
      const x = 2.39 + r() * 1.83,
        z = 3.13 + r() * 0.212;
      box(glass[i % 5], x, r() * 0.34, z, 0.217, 0.132, 0.237, [r(), r(), r()]);
    }
    lantern(2.31, 0.059, 3);
  }
  // Debris sits below the bases. Every room has its own residue.
  const scatter = random(f * 71);
  for (const [, x, z, n] of group.userData.tiles ?? []) {
    if ((n === 1 && x >= -2 && x <= 4 && z >= -4 && z <= 2) || [4, 14].includes(n)) continue;
    const messy = [1, 2, 10, 13, 17, 18, 19].includes(n);
    const stain = n === 13 ? 0x622827 : n === 12 ? 0x8dbbc3 : 0x45412a;
    const spots = messy ? 7 : 2;
    for (let i = 0; i < spots; i++) {
      const X = x + scatter() * 0.82 - 0.41,
        Z = z + scatter() * 0.82 - 0.41;
      b.chip(
        i ? (scatter() < 0.4 ? 0x463727 : 0xa48b54) : stain,
        X,
        0.004,
        Z,
        i ? 0.02 : 0.047 + scatter() * 0.091,
        0.006,
        i ? 0.043 : 0.064,
        [0, scatter() * 3, 0]
      );
    }
    if (n === 19 && z < 3 && (x === 4 || z === -4)) {
      for (let j = 0; j < 6; j++) {
        const s = scatter() * 0.13 + 0.065;
        box(
          [oak, jade, damask, flax][j % 4],
          x + scatter() * 0.56 - 0.29,
          j * 0.053 + 0.032,
          z + 0.4 * scatter() - 0.21,
          s * 2,
          0.088,
          s * 1.41,
          [scatter() * 0.32, scatter() * 4, 0]
        );
      }
    }
    if ((n === 18 && x === -4) || (n === 10 && z === -7 && x > 0) || (n === 2 && x === -6 && z === 2))
      dishes(x, z, 0.02);
  }
  if (f === 2) {
    // A needle bars the tiny door under the potion cabinet.
    box(0x261815, -2.473, 0.16, -6, 0.048, 0.314, 0.215);
    box(gold, -2.44, 0.152, -6, 0.02, 0.026, 0.29);
    for (let j = 0; j < 6; j++) bucket(b, -5.22 - j * 0.46, 0.02, 6.936, 0.288, false);
  }
  for (let i = 0; i < 21; i++) {
    const mote = glow(i % 4 ? 0xd4e799 : 0xffae6b),
      x = r() * 10 - 5,
      z = r() * 6 - 3,
      w = 0.02 + r() * 0.06;
    mote.scale.setScalar(w);
    const a = tau * r(),
      v = 0.25 + r() * 0.676;
    updates.push((t) => {
      mote.material.opacity = 0.62 + 0.34 * Math.sin(v * t + a);
      mote.position.set(
        x + 0.38 * Math.cos(v * t),
        0.94 + 0.49 * Math.sin(a + v * t),
        z + 0.21 * Math.sin(v * t * 0.37)
      );
    });
  }
}
export async function cottageWorld(scene, layout, signal, invalidate) {
  const unit = layout.grid.pxPerCell;
  const [kit, doll, bronze] = await Promise.all([
    miniatures(signal, invalidate, undefined, 1 / unit),
    loadGeometry("reeds", signal, "/terrain/downfall-v1/"),
    loadGeometry("bronze", signal, "/terrain/downfall-v1/")
  ]);
  const { offsets, heights, tiles } = layout.house,
    updates = [];
  const floors = offsets.map((z, i) => {
    const group = new T.Group(),
      b = new Batch(),
      r = random(913 + i);
    group.position.set(0, heights[i], z);
    group.userData.tiles = tiles.filter((t) => t[0] === i + 1);
    structure(b, i + 1, group.userData.tiles, r);
    furnish(group, b, i + 1, r, updates);
    group.add(b.mesh());
    scene.add(group);
    return group;
  });
  bronze.scene.position.set(4, 0, 2);
  bronze.scene.rotation.y = -0.83;
  bronze.scene.traverse((m) => {
    if (m.isMesh) m.castShadow = m.receiveShadow = true;
  });
  floors[2].add(bronze.scene);
  scene.background = new T.Color(0x192a2b);
  const key = scene.children.find((o) => o.isDirectionalLight && o.castShadow);
  const focus = (floor) => {
    floors.forEach((g, i) => (g.visible = !floor || floor === i + 1));
    const z = offsets[floor - 1] ?? 0;
    key.target.position.set(0, 0, z);
    key.target.updateMatrixWorld();
    key.position.set(-5.4, 14, z - 3.6);
    key.intensity = 2.36;
    const d = floor ? 16 : 31;
    Object.assign(key.shadow.camera, { left: -d, right: d, top: d, bottom: -d });
    key.shadow.camera.updateProjectionMatrix();
  };
  focus(0);
  return {
    focus,
    statics: floors,
    templates: [...Object.values(kit.pieces), doll.scene],
    create: figurine(kit, doll.scene, unit),
    sync() {},
    advance(t) {
      for (const update of updates) update(t);
    }
  };
}
