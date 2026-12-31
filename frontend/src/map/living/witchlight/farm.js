import * as T from "three";
import { Batch, bucket, random, tau } from "../downfall/craft.js";
import { cloud } from "../downfall/marsh.js";

const { sin, cos, hypot, abs, PI } = Math;
const oak = 0x613528,
  bark = 0x3c2c31,
  flax = 0xe7bd74,
  cream = 0xffe6bc;
const tint = (color, k) => new T.Color(color).multiplyScalar(k);

// Clearings at the garden, the threshold and the roadside gate.
const pumpkins = [
  [-13.48, -1.84, 2.58],
  [-7.87, -1.82, 2.02],
  [-14.14, 4.7, 1.25],
  [-12.3, 9.42, 1.64],
  [-6.02, 7.63, 1.38],
  [-5.34, 9.89, 0.84],
  [-9.72, -5.03, 1.24],
  [-13.11, -7.14, 2.12],
  [-7.82, -8.51, 1.47],
  [9.18, -4.68, 2.8],
  [13.71, -3.1, 1.82],
  [11.77, -0.75, 1.24],
  [7.28, 0.48, 1.11],
  [14.61, 0.7, 0.91],
  [4.67, 8.9, 1.46],
  [2.26, 9.89, 0.74],
  [7, 10.51, 0.97],
  [-11.74, 1.43, 0.69],
  [-10.62, 1.59, 0.444]
];
const track = (x) => (x < 0 ? 2.42 + 1.65 * sin(-x * 0.154) : 2.42 + x * 0.35 - 0.94 * sin(0.224 * x));
function trail(x, z) {
  return Math.min(hypot(Math.min(0, x + 10), z - track(x)), hypot(x, z - 2.42));
}

function meadow(b, r, w, h, earth, path) {
  // Vertex colour lets the worn edges feather continuously over the grid.
  const start = b.pos.length / 3,
    n = w * 4,
    m = h * 4;
  const shade = new T.Color(earth),
    moss = new T.Color(0x779857),
    soil = new T.Color(0x372929),
    lane = new T.Color(path);
  for (let j = 0; j <= m; j++)
    for (let i = 0; i <= n; i++) {
      const x = i / 4 - w / 2 + (i && i < n ? r() * 0.19 - 0.095 : 0),
        z = j / 4 - h / 2 + (j && j < m ? r() * 0.19 - 0.095 : 0);
      const d = trail(x, z),
        f = 0.42 + 0.21 * cos(0.57 * x + 0.61 * z) + 0.27 * sin(z - 0.68 * x) + r() * 0.1;
      const c = shade.clone().lerp(moss, f);
      let under = 1.38;
      for (const [u, v, s] of pumpkins) under = Math.min(under, hypot(x - u, z - v) / s);
      c.lerp(soil, Math.min(1, (1.38 - under) * 1.57));
      if (abs(x) < 6 && z > -8.2 && z < 2) c.multiplyScalar(0.47);
      c.lerp(lane, 1 - T.MathUtils.smoothstep(d, 0.68, 1.46));
      c.multiplyScalar((0.73 + r() * 0.42) * (1 - 0.45 * T.MathUtils.smoothstep(hypot(x, z), 9.2, 17)));
      b.pos.push(x, -0.008 + r() * 0.005, z);
      b.colors.push(c.r, c.g, c.b);
      b.normals.push(0, 1, 0);
      if (i && j) {
        const k = start + j * (n + 1) + i;
        b.indices.push(k, k - n - 1, k - 1, k - n - 1, k - n - 2, k - 1);
      }
    }
  for (let i = 0; i < 1450; i++) {
    const x = (r() - 0.5) * (w - 0.44),
      z = (r() - 0.5) * (h - 0.44);
    if ((abs(x) < 5.55 && z > -7.65 && z < 1.6) || hypot(x + 10, z - 5.67) < 1.17) continue;
    if (trail(x, z) < 1.17) {
      b.chip(r() < 0.45 ? 0x74503a : 0xe9ba79, x, 0.003, z, 0.036 + r() * 0.143, 0.017, 0.041 + r() * 0.06, [
        0,
        r(),
        0
      ]);
      continue;
    }
    const flower = r() < 0.14;
    const c = [0x467855, 0x597c38, 0x95ac50, 0x9ca85f, 0x50736b][i % 5];
    for (let j = 0; j < 4; j++) {
      const a = j * 2.39 + x,
        u = x + 0.15 * sin(a),
        v = z + 0.15 * cos(a);
      b.chip(c, u, 0.056, v, 0.042, 0.083 + r() * 0.104, 0.027, [0.28 + r() * 0.82, a, 0.17]);
      if (flower && j % 2) b.chip(i % 2 ? 0xffbe41 : cream, u, 0.18, v, 0.062, 0.054, 0.064);
    }
  }
  for (let i = -9; i < 11; i++) {
    const x = i * 0.75;
    b.drum(
      tint(0xd0ab7c, 0.71 + r() * 0.32),
      x,
      0.004,
      track(x) + r() * 0.38 - 0.19,
      0.28 + r() * 0.16,
      0.033,
      0.31,
      6,
      [0, r(), 0]
    );
  }
}

// Sculpt the furrows into one continuous squash, dimpled at the stem.
function pumpkin(b, r, x, z, s, base = 0) {
  const shape = new T.SphereGeometry(1, 48, 16);
  const p = shape.attributes.position;
  const h = s * (0.71 + r() * 0.2),
    yaw = r() * tau;
  for (let i = 0; i < p.count; i++) {
    const y = p.getY(i),
      a = ((i % 49) * tau) / 48,
      rib = cos(8 * a + 0.54 * y);
    const k = 1.006 - 0.124 * ((1 + rib) * 0.5) ** 2 + 0.027 * sin(a * 3);
    p.setXYZ(i, p.getX(i) * k, y * (1.09 - 0.22 * y ** 8 - 0.047 * rib * (1 - y * y)), p.getZ(i) * k);
  }
  shape.computeVertexNormals();
  const first = b.colors.length;
  b.add(
    shape,
    [0xf5791c, 0xec5b15, 0xd8611c, 0xff9632][Math.floor(r() * 4)],
    x,
    base + 0.907 * h,
    z,
    s,
    h,
    s,
    [0, yaw, 0]
  );
  for (let i = 0; i < p.count; i++) {
    const j = first + i * 3,
      y = p.getY(i);
    const k = (0.89 + 0.31 * y) * (1 - 0.26 * cos((8 * (i % 49) * tau) / 48 + 0.54 * y));
    for (let f = 0; f < 3; f++) b.colors[j + f] *= k;
  }
  const point = (u, y, v) => [
    x + s * (u * cos(yaw) + v * sin(yaw)),
    base + h * y,
    z + s * (v * cos(yaw) - u * sin(yaw))
  ];
  b.beam(0x52632d, point(0, 1.73, 0), point(0.03, 2.1, 0), s * 0.17, s * 0.085);
  b.beam(0x645027, point(0.03, 2.08, 0), point(-0.19, 2.26, 0.08), s * 0.094, s * 0.068);
  b.chip(0x50672b, ...point(-0.18, 2.026, 0.018), s * 0.27, s * 0.037, s * 0.13, [0, yaw, 0.24]);
  const loop = [point(0, 2.04, 0)];
  for (let i = 0; i <= 18; i++) {
    const a = (2.38 * PI * i) / 18,
      k = 0.244 - 0.011 * i;
    loop.push(point(0.52 - k * cos(a), 2.02 + k * sin(a), 0.12 + i * 0.002));
  }
  b.cord(0x546836, loop, s * 0.021, 22);
  shape.dispose();
}

function patch(b, r) {
  for (const [x, z, s] of pumpkins) {
    pumpkin(b, r, x, z, s);
    for (let i = 0; i < 3; i++) {
      const angle = r() * tau,
        vine = [];
      for (let j = 0; j < 10; j++) {
        const a = angle + j * 0.22,
          d = s * 0.86 + j * 0.133;
        const u = x + d * sin(a),
          v = z + d * cos(a);
        if (abs(u) > 16.1 || abs(v) > 12.2 || (abs(u) < 5.7 && v < 1.6) || trail(u, v) < 1) break;
        const y = 0.126 + 0.091 * sin(j);
        vine.push([u, y, v]);
        if (j % 2) {
          const size = 0.24 + r() * 0.24;
          for (let k = -1; k <= 1; k++) {
            const t = a + k * 0.67;
            b.chip(
              k ? 0x497132 : 0x68873c,
              u + 0.16 * sin(t),
              y + 0.08,
              v + 0.16 * cos(t),
              size * 0.55,
              0.074,
              size,
              [-0.39, t, 0.27 * k]
            );
          }
          if (j === 5) b.drum(0xffad29, u, y + 0.21, v, 0.047, 0.22, 0.179, 5, [0.53, a, 0.2]);
        }
      }
      if (vine.length > 2) b.cord(0x354629, vine, 0.057, 12);
    }
  }
}

function copse(b, r) {
  for (const [x, z, h] of [
    [-14.71, -10, 5.6],
    [-11.3, -10.9, 4.76],
    [-7.6, -10.97, 6],
    [-4.8, -10.6, 4.3],
    [1.32, -10.91, 5.09],
    [5.3, -10.77, 6.42],
    [8.65, -9.91, 5],
    [12.33, -10.24, 6.15],
    [14.7, -8.11, 4.9],
    [15.07, 11.31, 3.21],
    [-15.17, 10.36, 3.35]
  ]) {
    const t = x + r() * 0.62 - 0.31;
    b.beam(0x463537, [x, 0, z], [t, h, z], 0.41, 0.148, 9);
    for (let j = 0; j < 5; j++) {
      const a = j * 2.4 + x,
        u = t + 1.23 * sin(a),
        v = z + 1.28 * cos(a),
        y = h * (0.66 + r() * 0.29);
      b.beam(bark, [x, 0.61, z], [x + 0.83 * sin(a), 0.04, v], 0.23, 0.025);
      b.beam(bark, [x, h * 0.45, z], [u, y, v], 0.139, 0.059);
      b.chip(j % 2 ? 0x275557 : 0x41695b, u, y + 0.37, v, 1.22, 0.96, 1.24, [0, a, 0.15]);
      b.chip(j % 2 ? 0x4f7757 : 0x6a8a57, u, y + 0.97, v, 0.92, 0.61, 0.89, [0.3, a, 0.27]);
      b.chip(0x214946, u, 0.27, v, 0.76, 0.59, 0.78);
    }
    b.chip(0x437067, t, h + 0.82, z, 1.54, 1.47, 1.51);
  }
}

const posts = [
  [13.46, 4.5],
  [11.6, 8.12]
];
const bunting = Array.from({ length: 10 }, (_, i) => [
  T.MathUtils.lerp(posts[0][0], posts[1][0], i / 9),
  2.15 - 0.42 * sin((i * PI) / 9),
  T.MathUtils.lerp(posts[0][1], posts[1][1], i / 9)
]);

function gate(b, fire, r) {
  function fence(x, z, u, v, count) {
    for (let i = 0; i <= count; i++) {
      const a = x + ((u - x) * i) / count,
        d = z + ((v - z) * i) / count;
      b.box(0x754836, a, 0.49, d, 0.16, 1.04 + r() * 0.13, 0.16, [0.04, r() * 0.28, 0.062 * r()]);
      if (i)
        for (const y of [0.35, 0.76]) {
          b.beam(0x90603a, [a - (u - x) / count, y, d - (v - z) / count], [a, y + 0.043, d], 0.084, 0.075, 5);
        }
    }
  }
  fence(-15.27, 5.64, -15.08, 11.02, 3);
  fence(-15.87, 0.13, -15.27, 5.64, 3);
  fence(-15.08, 11.02, -4.13, 11.59, 6);
  fence(...posts[0], 14.49, 2.4, 2);
  fence(...posts[1], 9.97, 11.9, 3);
  for (const [x, z] of posts) {
    b.box(oak, x, 1.02, z, 0.234, 2.11, 0.234);
    b.box(flax, x, 1.92, z, 0.27, 0.11, 0.27);
    b.drum(bark, x, 2.18, z, 0.263, 0.36, 0.01, 4, [0, PI / 4, 0]);
    b.beam(bark, [x, 1.87, z], [x - 0.72, 1.87, z], 0.05);
    b.beam(oak, [x, 1.39, z], [x - 0.49, 1.87, z], 0.061);
    b.drum(bark, x - 0.65, 1.69, z, 0.127, 0.29, 0.012, 6);
    b.drum(bark, x - 0.65, 1.18, z, 0.137, 0.087, 0.164, 6);
    fire.drum(cream, x - 0.65, 1.4, z, 0.143, 0.354, 0.126, 6);
    for (const k of [-1, 1]) b.box(bark, x - 0.65 + 0.127 * k, 1.38, z, 0.023, 0.34, 0.031);
  }
  b.cord(0x62492b, bunting, 0.021);
  // A laden barrow resting on the two rear legs.
  const x = 7.21,
    z = 5.56;
  for (const s of [-1, 1]) {
    b.box(oak, x + 0.39 * s, 0.48, z, 0.11, 0.11, 2.82, [0.16, 0, 0]);
    b.box(oak, x + 0.35 * s, 0.27, z - 0.59, 0.108, 0.54, 0.11);
    for (let j = 0; j < 3; j++)
      b.box(0x9d5733, x + s * (0.48 + j * 0.044), 0.537 + j * 0.14, z, 0.096, 0.129, 1.57, [
        0.16,
        0,
        -s * 0.2
      ]);
    b.box(oak, x, 0.68 - s * 0.114, z + s * 0.73, 1.06, 0.41, 0.097, [0.16, 0, 0]);
  }
  b.box(0xb87541, x, 0.465, z, 1.04, 0.096, 1.47, [0.16, 0, 0]);
  b.ring(bark, x, 0.365, z + 1.092, 0.303, 0.066, [0, PI / 2, 0]);
  for (let i = 0; i < 4; i++) b.box(flax, x, 0.365, z + 1.092, 0.073, 0.624, 0.042, [(i * PI) / 4, 0, 0]);
  b.beam(bark, [x - 0.41, 0.365, z + 1.092], [x + 0.41, 0.365, z + 1.092], 0.066);
  pumpkin(b, r, x, z - 0.27, 0.43, 0.603);
  pumpkin(b, r, x + 0.09, z + 0.37, 0.306, 0.486);
  bucket(b, 6.34, 0, 5.1, 0.52, true);
}

function cottage(b, fire, r) {
  const plaster = 0xecc79e;
  b.box(bark, 0, -0.021, -3, 11, 0.05, 9);
  for (let j = 0; j < 24; j++) {
    const offset = -3.47 + r() * 1.08,
      z = -7.3125 + 0.375 * j;
    for (const x of [offset - 3.98, offset, offset + 3.98, offset + 7.96]) {
      const left = Math.max(x, -5.5),
        right = Math.min(x + 3.98, 5.5);
      if (right <= left) continue;
      b.box(
        tint(0xb57140, 0.71 + r() * 0.52),
        (right + left) / 2,
        0.009,
        z,
        right - left - 0.018,
        0.018,
        0.361
      );
      for (const end of [left + 0.094, right - 0.094]) b.chip(oak, end, 0.019, z, 0.026, 0.008, 0.025);
    }
  }
  // Cutaway at the eaves. A short thatched vault leaves the room open in plan.
  b.box(plaster, 0, 0.918, -7.41, 10.94, 1.83, 0.24);
  for (const [x, w, h] of [
    [-1.91, 3.69, 1.77],
    [3.62, 1.99, 0.86]
  ]) {
    const points = [];
    for (let i = 0; i <= 36; i++) {
      const a = (i / 36 - 0.5) * PI,
        u = x + w * sin(a),
        v = 1.79 + h * cos(a);
      points.push([u, v, -7.18]);
      if (i === 36) break;
      const t = a + PI / 36,
        span = w * (sin(t) - sin(a)),
        height = h * cos(a + PI / 72);
      b.box(plaster, u + span / 2, 1.78 + height / 2, -7.42, span + 0.007, height, 0.254);
      const pitch = Math.atan2(h * cos(t) - h * cos(a), span);
      b.box(
        tint(0xc28843, 0.78 + r() * 0.43),
        u + span / 2,
        2.03 + height,
        -7.65,
        hypot(span, h * cos(t) - h * cos(a)) + 0.038,
        0.44,
        1.39 + r() * 0.14,
        [0, 0, pitch]
      );
      for (let j = 0; j < 3; j++) {
        b.chip(
          tint(0xe4b65d, 0.78 + r() * 0.39),
          u + (span * j) / 3,
          v + 0.27,
          -7.69,
          0.16,
          0.26,
          0.88 + r() * 0.103,
          [0.059, 0, pitch]
        );
      }
    }
    b.cord(oak, points, 0.112, 32);
  }
  b.box(oak, 0, 1.84, -7.26, 11, 0.159, 0.3);
  for (const x of [-5.37, -3.69, -0.61, 1.74, 4.35, 5.37]) {
    b.box(oak, x, 0.951, -7.31, 0.148, 1.92, 0.403);
  }
  for (const s of [-1, 1]) {
    b.beam(oak, [-2, 1.84, -7.25], [-2 + s * 1.71, 3.35, -7.25], 0.104);
    const x = 5.42 * s;
    for (let j = 0; j < 4; j++) {
      const z = -6.32 + j * 2.18,
        h = [1.43, 0.94, 0.64, 0.43][j];
      b.box(plaster, x, h * 0.5, z, 0.197, h, 2.2);
      b.box(oak, x, h, z, 0.261, 0.115, 2.23);
      b.box(oak, x, h * 0.5, z + 1.05, 0.271, h + 0.21, 0.225);
    }
    b.box(oak, s * 3.57, 0.14, 1.42, 3.8, 0.26, 0.211);
    b.box(0x995430, s * 3.57, 0.31, 1.42, 3.88, 0.085, 0.257);
    b.box(oak, s * 1.74, 0.45, 1.42, 0.253, 0.91, 0.26);
    b.box(bark, s * 1.74, 0.911, 1.42, 0.337, 0.1, 0.325);
    fire.seed(flax, s * 1.74, 1.09, 1.42, 0.146, 0.204, 0.149);
    b.drum(oak, s * 1.74, 1.325, 1.42, 0.223, 0.201, 0.022, 6);
  }
  for (const x of [-4.56, 0.54, 3.07]) {
    b.box(oak, x, 1.09, -7.405, 1.325, 1.17, 0.348);
    fire.box(flax, x, 1.09, -7.405, 1.144, 1.023, 0.375);
    b.box(bark, x, 1.09, -7.405, 0.076, 1.107, 0.4);
    b.box(bark, x, 1.136, -7.405, 1.21, 0.067, 0.41);
    b.box(oak, x, 0.52, -7.14, 1.52, 0.14, 0.53);
    for (const sign of [-1, 1])
      b.box(0x32756d, x + 0.723 * sign, 1.11, -7.04, 0.295, 1.142, 0.077, [0, -sign * 0.62, 0]);
    flowers(b, x + 0.25, 0.59, -7.029, 0.56);
  }
  for (const s of [-1, 1]) {
    flowers(b, s * 2.52, 0, 1.75, 1.09);
    for (let i = 0; i < 5; i++) {
      const x = s * (2.9 + i * 0.536);
      b.chip(i % 2 ? 0x4d7041 : 0x37513c, x, 0.146, 1.662, 0.46, 0.257, 0.231);
      for (let j = 0; j < 4; j++)
        b.chip(
          j % 2 ? 0xffba39 : 0xdf435b,
          x + r() * 0.476 - 0.21,
          0.27 + r() * 0.193,
          1.67,
          0.08,
          0.096,
          0.067
        );
    }
  }
}

function flowers(b, x, y, z, s) {
  b.drum(0x94432b, x, y + s * 0.17, z, 0.131 * s, 0.34 * s, 0.218 * s, 9);
  b.ring(0xea8b4e, x, y + s * 0.31, z, 0.217 * s, 0.029 * s);
  for (let i = 0; i < 7; i++) {
    const a = 2.4 * i,
      u = x + 0.19 * sin(a) * s,
      v = z + 0.19 * cos(a) * s;
    b.chip(0x577541, u, y + 0.392 * s, v, 0.071 * s, 0.246 * s, 0.079 * s, [1.26, a, 0]);
    b.beam(0x5c772c, [x, y + 0.251 * s, z], [u, y + s * (0.54 + i * 0.044), v], s * 0.016);
    b.chip(i % 2 ? 0xb15b91 : 0xe798bb, u, y + s * (0.54 + i * 0.044), v, 0.083 * s, 0.126 * s, 0.081 * s);
  }
}
const hearthX = -2.14;
function hearth(b, r) {
  const x = hearthX;
  b.box(0x443131, x, 0.093, -6.61, 2.82, 0.18, 1.54);
  b.box(0x211926, x, 0.86, -7.13, 2.05, 1.51, 0.207);
  for (let j = 0; j < 6; j++) {
    for (const d of [-1, 1])
      b.box(tint(0x9d7970, 0.76 + r() * 0.37), x + d * 0.98, j * 0.23 + 0.12, -6.82, 0.423, 0.216, 0.96);
  }
  for (let i = 0; i < 9; i++) {
    const a = (PI * (i + 0.5)) / 9;
    b.box(
      tint(0xc39873, 0.77 + r() * 0.41),
      x + 0.937 * cos(a),
      0.83 + 0.73 * sin(a),
      -6.78,
      0.347,
      0.46,
      0.88,
      [0, 0, a - PI * 0.5]
    );
  }
  b.box(oak, x, 1.751, -6.8, 2.825, 0.202, 1.02);
  b.box(0xb97f52, x, 1.878, -6.8, 2.9, 0.091, 1.112);
  for (const d of [-1, 1]) {
    const u = x + d * 0.967;
    b.seed(0x266759, u, 2.082, -6.72, 0.181, 0.218, 0.173);
    b.drum(0x286758, u, 2.29, -6.72, 0.1, 0.132, 0.093);
    b.ring(flax, u, 2.36, -6.72, 0.09, 0.019);
  }
  b.box(0x73534f, x, 3.13, -6.98, 1.31, 2.64, 0.72);
  for (let i = 0; i < 10; i++) {
    for (let j = 0; j < 3; j++) {
      const n = j + (i % 2) * 0.34 - 0.18;
      b.box(
        tint(0x96594b, 0.69 + r() * 0.6),
        x + (n - 1) * 0.44,
        2.08 + i * 0.249,
        -6.624,
        0.425,
        0.228,
        0.097
      );
    }
  }
  b.box(bark, x, 4.54, -6.96, 1.48, 0.21, 0.94);
  b.drum(0x914531, x, 4.824, -6.96, 0.325, 0.392, 0.263, 9);
  b.drum(0x311f25, x, 5.026, -6.96, 0.219, 0.036);
  b.ring(0xb65a31, x, 5.024, -6.96, 0.284, 0.071);
  for (let j = 0; j < 7; j++) {
    const d = j * 0.188 - 0.564;
    b.beam(bark, [x + d, 0.21, -6.07], [x - d * 0.64, 0.453, -6.73], 0.105);
  }
  for (let j = 0; j < 4; j++)
    for (let i = 0; i < 4 - j; i++) {
      const u = -4.12 + (i + j * 0.5) * 0.24,
        y = 0.117 + j * 0.21;
      b.beam(oak, [u, y, -6.99], [u, y, -6.02], 0.126);
      b.drum(flax, u, y, -6, 0.104, 0.035, 0.109, 9, [PI / 2, 0, 0]);
    }
}

function supper(b, fire, r) {
  const jade = 0x25615c,
    red = 0x983044;
  // A woven rosette. Keep its relief beneath the bevel of a playing piece.
  b.drum(red, 0, 0.026, -2.59, 2.77, 0.013, 2.77, 48);
  for (const [rad, c] of [
    [2.66, flax],
    [2.46, jade],
    [2.27, flax],
    [1.68, jade],
    [1.58, flax],
    [0.84, jade]
  ]) {
    b.add(new T.TorusGeometry(rad, 0.045, 4, 52), c, 0, 0.032, -2.59, 1, 1, 0.19, [PI / 2, 0, 0]);
  }
  for (let i = 0; i < 32; i++) {
    const a = (tau * i) / 32;
    b.chip(i % 2 ? flax : jade, 1.98 * sin(a), 0.035, -2.59 + 1.98 * cos(a), 0.13, 0.006, 0.264, [0, a, 0]);
    if (i % 4 === 0) b.chip(flax, sin(a), 0.034, -2.59 + cos(a), 0.112, 0.005, 0.432, [0, a, 0]);
  }
  // Bread, teapot, cups and an open book on a scrubbed plank table.
  const x = 0.25,
    z = -4.06;
  for (let j = 0; j < 5; j++)
    b.box(tint(0xa25834, 0.89 + r() * 0.32), x, 0.71, z + (j - 2) * 0.333, 3.54, 0.136, 0.325);
  for (const s of [-1, 1]) {
    for (const t of [-1, 1]) b.box(oak, x + s * 1.41, 0.349, z + t * 0.565, 0.166, 0.639, 0.17);
    const u = x + s * 2.15;
    b.box(oak, u, 0.36, z, 0.758, 0.126, 0.754);
    b.box(jade, u, 0.46, z, 0.654, 0.101, 0.664);
    for (const t of [-1, 1]) {
      b.box(oak, u + s * 0.302, 0.55, z + t * 0.294, 0.086, 1.08, 0.086);
      b.box(oak, u - s * 0.302, 0.191, z + t * 0.294, 0.086, 0.36, 0.086);
    }
    b.box(0x865834, u + s * 0.302, 0.92, z, 0.095, 0.152, 0.59);
    b.drum(cream, x + s * 0.84, 0.868, z + 0.45, 0.104, 0.158, 0.121, 9);
    b.drum(0x672c1f, x + s * 0.84, 0.952, z + 0.45, 0.091, 0.022);
    b.ring(cream, x + s * 0.959, 0.895, z + 0.45, 0.057, 0.024, [0, 0, 0]);
    b.box(oak, x + s * 0.162, 0.825, z + 0.264, 0.351, 0.044, 0.48, [0, 0, s * 0.14]);
    b.box(cream, x + s * 0.162, 0.866, z + 0.264, 0.331, 0.056, 0.446, [0, 0, s * 0.14]);
    for (let i = 0; i < 5; i++)
      b.box(0x8c5636, x + s * 0.173, 0.901, z + 0.12 + i * 0.069, 0.234, 0.006, 0.017, [0, 0, s * 0.14]);
  }
  b.drum(cream, x + 0.971, 0.811, z - 0.18, 0.396, 0.076, 0.411, 18);
  b.seed(0xd67a2e, x + 0.97, 0.948, z - 0.18, 0.361, 0.196, 0.236);
  for (let k = -1; k <= 1; k++)
    b.chip(flax, x + 0.97 + k * 0.146, 1.124 - abs(k) * 0.018, z - 0.18, 0.04, 0.031, 0.113, [0, 0.36, 0]);
  b.seed(jade, x - 0.87, 0.976, z - 0.247, 0.259, 0.211, 0.242);
  b.ring(jade, x - 1.11, 1.04, z - 0.247, 0.127, 0.039, [0, 0, 0]);
  b.drum(flax, x - 0.87, 1.165, z - 0.247, 0.171, 0.061, 0.071);
  b.beam(jade, [x - 0.71, 0.964, z - 0.247], [x - 0.497, 1.244, z - 0.247], 0.09, 0.043);
  b.drum(cream, x + 0.081, 1.02, z - 0.477, 0.084, 0.473);
  fire.chip(flax, x + 0.081, 1.315, z - 0.477, 0.061, 0.111, 0.062);
  // Bookcase and a patchwork quilt in the side alcove.
  const shelf = b.pos.length;
  b.box(oak, 0.23, 0.921, 0, 0.154, 1.84, 2.74);
  for (const s of [-1, 1]) b.box(oak, 0, 0.921, s * 1.396, 0.683, 1.84, 0.113);
  const binding = [0x903947, 0x296768, 0xb86633, 0x81633a, 0x335278];
  for (let j = 0; j < 4; j++) {
    const y = 0.18 + 0.51 * j;
    b.box(0x895032, 0, y, 0, 0.692, 0.1, 2.85);
    for (let i = 0; i < (j < 3 ? 15 : 4); i++) {
      const h = 0.29 + r() * 0.125;
      b.box(binding[Math.floor(r() * 5)], -0.043, y + 0.047 + h * 0.5, -1.226 + i * 0.17, 0.431, h, 0.157);
      b.box(flax, -0.262, y + 0.119, -1.226 + i * 0.17, 0.018, 0.024, 0.153);
    }
  }
  flowers(b, -0.052, 1.781, 0.992, 0.882);
  const angle = 0.795;
  for (let i = shelf; i < b.pos.length; i += 3) {
    for (const v of [b.pos, b.normals]) {
      const u = v[i],
        d = v[i + 2];
      v[i] = u * cos(angle) + d * sin(angle);
      v[i + 2] = d * cos(angle) - u * sin(angle);
    }
    b.pos[i] += 4.038;
    b.pos[i + 2] -= 4.787;
  }
  b.box(oak, -4.18, 0.236, -2.32, 1.596, 0.435, 3.385);
  b.box(cream, -4.18, 0.476, -2.32, 1.546, 0.171, 3.274);
  b.seed(cream, -4.206, 0.621, -3.548, 0.696, 0.142, 0.38);
  for (let j = 0; j < 6; j++)
    for (let i = 0; i < 4; i++) {
      b.box(
        [red, jade, flax, jade][(i + j) % 4],
        -4.775 + i * 0.399,
        0.601,
        -2.936 + j * 0.413,
        0.405,
        0.107,
        0.416
      );
    }
  for (const t of [-1, 1]) b.box(oak, -4.18, 0.453, -2.32 + t * 1.649, 1.669, 0.793, 0.133);
  bucket(b, 4.38, 0.016, -1.03, 0.557, true);
  pumpkin(b, r, 3.756, -0.614, 0.372, 0.025);
  pumpkin(b, r, 4.42, 0.202, 0.542, 0.025);
}

export function homestead(b, fire, r, w, h, earth, path) {
  meadow(b, r, w, h, earth, path);
  patch(b, r);
  copse(b, r);
  gate(b, fire, r);
  cottage(b, fire, r);
  hearth(b, r);
  supper(b, fire, r);
}

// Moving pieces stay out of the solid geometry used by the line-of-sight baker.
export function farmLife(scene, animate) {
  const r = random("hearth"),
    smoke = cloud(scene, true),
    glow = cloud(scene, false);
  const light = new T.PointLight(0xff6d1b, 7, 5.61);
  light.position.set(hearthX, 0.76, -5.93);
  scene.add(light);
  const bloom = glow(0xff9426);
  bloom.position.set(hearthX, 0.827, -6.037);
  const flames = new Batch();
  for (let i = 0; i < 9; i++) {
    const y = 0.27 + r() * 0.251;
    flames.drum(
      i % 2 ? 0xff6512 : 0xffc241,
      0.131 * i - 0.524,
      y,
      0.092 + r() * 0.292,
      0.167,
      y * 1.93,
      0.009,
      6,
      [0.21, 0, r() * 0.65 - 0.345]
    );
  }
  const fire = flames.mesh({ emissive: 0xff6f10, emissiveIntensity: 2 });
  fire.position.set(hearthX, 0.279, -6.632);
  fire.castShadow = false;
  scene.add(fire);
  animate.push((t) => {
    const f = 1 + 0.081 * sin(t * 13.4) + 0.176 * sin(5.1 * t) + 0.06 * cos(t * 28);
    light.intensity = 6 * f;
    bloom.scale.setScalar(2.77 + 0.572 * f);
    bloom.material.opacity = 0.58 * f;
    fire.scale.y = f;
    fire.rotation.z = 0.104 * sin(7 * t);
  });
  for (let i = 0; i < 7; i++) {
    const puff = smoke(0xe4cbb7, false);
    animate.push((t) => {
      const v = (i / 7 + t * 0.267) % 1;
      puff.position.set(
        hearthX - v * v * 1.26 + sin(t * 1.72 + v * 5) * 0.136,
        5.12 + v * 2.79,
        -6.95 + cos(t * 1.3 + v * 6) * 0.23
      );
      puff.scale.setScalar(0.69 + v * 1.84);
      puff.material.opacity = 0.28 * sin(v * PI);
    });
  }
  for (const [x, y, z, rad] of [
    [0.331, 1.304, -4.537, 0.84],
    [-1.74, 1.09, 1.42, 1.32],
    [1.74, 1.09, 1.42, 1.32],
    ...posts.map(([x, z]) => [x - 0.65, 1.4, z, 1.75])
  ]) {
    const halo = glow(0xff9f3c),
      phase = r() * tau;
    halo.position.set(x, y + 0.053, z + 0.042);
    halo.scale.setScalar(rad);
    animate.push((t) => {
      halo.material.opacity = 0.61 + 0.116 * sin(t * 4.2 + phase) + 0.08 * cos(t * 7.9 + phase);
    });
  }
  // A breeze travels down the line of pennants over the gate.
  const flag = new T.ConeGeometry(0.201, 0.44, 4).rotateZ(PI).translate(0, -0.22, 0);
  const line = new T.InstancedMesh(flag, new T.MeshStandardMaterial(), bunting.length - 2);
  const pose = new T.Object3D();
  for (let i = 0; i < line.count; i++)
    line.setColorAt(i, new T.Color([0xbc3357, 0xf5b047, 0x389487, 0x9d5287][i % 4]));
  line.frustumCulled = false;
  scene.add(line);
  animate.push((t) => {
    for (let i = 0; i < line.count; i++) {
      pose.position.set(...bunting[i + 1]);
      pose.rotation.set(0, -0.475, 0.42 + 0.217 * sin(3.21 * t - i * 0.6) + 0.141 * sin(6.83 * t - i * 0.98));
      pose.scale.set(0.133, 1, 1);
      pose.updateMatrix();
      line.setMatrixAt(i, pose.matrix);
    }
    line.instanceMatrix.needsUpdate = true;
  });
}
