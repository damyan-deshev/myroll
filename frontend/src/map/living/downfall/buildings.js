import { bucket, random, tau } from "./craft.js";

const rope = 0xbd905b,
  char = 0x342321,
  wood = 0x5c3a2c,
  edge = 0x74472e,
  brass = 0xcb964d;
const timber = [0x865337, 0x765040, 0x9e6740, 0x744832, 0x955d3b, 0x895337];
const choose = (r, items = timber) => items[Math.floor(r() * items.length)];
function piling(b, x, z, h, r) {
  b.drum(wood, x, h / 2 - 0.08, z, 0.103, h + 0.2, 0.081, 8);
  b.drum(edge, x, h + 0.034, z, 0.078, 0.015);
  for (let i = 0; i < 3; i++)
    b.ring(i ? rope : edge, x, h - 0.115 - 0.034 * i, z, 0.095, 0.019, [1.52 + r() * 0.16, 0, 0], 9);
}
function planks(b, x, y, z, width, depth, r, black = false) {
  b.box(black ? char : choose(r), x, y - 0.054, z, width, 0.103, depth);
  for (let i = 0; i < 5; i++) {
    const len = width * (0.05 + 0.28 * r());
    b.box(
      i % 3 === 0 ? 0xbb8660 : 0x402a26,
      x + (r() - 0.5) * (width - len),
      y - 0.001,
      z + depth * (r() - 0.5) * 0.81,
      len,
      0.006,
      0.008 + r() * 0.011
    );
  }
}
export function bridge(b) {
  const r = random("chattering");
  for (const s of [-1, 1]) {
    b.box(wood, 0, 0.605, s * 0.39, 11.46, 0.182, 0.128);
    for (let i = -5; i <= 5; i += 2) {
      piling(b, i, 0.684 * s, 1.14 + r() * 0.23, r);
      b.beam(edge, [i, 0.129, 0.684 * s], [i + (i === 5 ? -0.79 : 0.79), 0.63, 0.43 * s], 0.074);
    }
  }
  for (let i = -18; i <= 18; i++) {
    const x = i * 0.302,
      h = 0.8 + Math.max(0, -x - 4.45) * 0.38;
    b.box(choose(r), x, h - 0.052, r() * 0.065 - 0.032, 0.282, 0.1, 1.212 + r() * 0.146, [
      0,
      (r() - 0.5) * 0.047,
      x < -4.45 ? -0.32 : 0
    ]);
    for (const s of [-1, 1]) {
      b.drum(char, x, h, s * 0.435, 0.026, 0.013, 0.022, 6);
      b.box(i % 3 ? wood : 0xcb9b6b, x + r() * 0.175 - 0.09, h, s * 0.377, 0.009, 0.006, 0.125 + r() * 0.429);
    }
  }
  for (let i = 0; i < 94; i++) {
    const x = r() * 10 - 5,
      z = i % 2 ? 0.621 : -0.621,
      h = 0.085 + r() * 0.291;
    b.chip(i % 3 ? 0x5f7829 : 0x839838, x, 0.775, z, 0.091, 0.044, 0.05);
    if (r() > 0.55) b.beam(0x697832, [x, 0.793, z], [x + 0.01, 0.793 - h, z], 0.018, 0.003);
  }
  for (const s of [-1, 1]) {
    b.box(wood, 16.9, 0.61, -1 + s * 0.53, 3.8, 0.18, 0.142);
    piling(b, 16.67, -1 + s * 0.677, 1.257, r);
  }
  for (let i = 0; i < 10; i++) planks(b, 15.19 + i * 0.343, 0.8, -1, 0.321, 1.45, r);
}
export function factory(b, roof, laundry = b) {
  const r = random("balloon");
  // Radial understructure, broken floorboards and bleached outer gallery.
  for (let i = 0; i < 20; i++) {
    const a = (i * tau) / 20,
      x = -10 + Math.sin(a) * 5.02,
      z = 1 + Math.cos(a) * 5.02;
    if ((x > -7 && Math.abs(z) < 1) || (z > 4 && Math.abs(x + 10) < 1.76)) continue;
    const h = 1.285 + r() * 0.67;
    piling(b, x, z, h, r);
    b.beam(wood, [x, 0.14, z], [-10 + Math.sin(a) * 4, 1.07, 1 + Math.cos(a) * 4], 0.104);
    if (i >= 7 && i < 15)
      b.cord(
        rope,
        [
          [x, h - 0.125, z],
          [-10 + Math.sin(a + 0.157) * 4.91, 1.432, 1 + Math.cos(a + 0.157) * 4.91],
          [-10 + Math.sin(a + 0.314) * 5.02, 1.55, 1 + Math.cos(a + 0.314) * 5.02]
        ],
        0.028
      );
  }
  b.drum(char, -10, 1, 1, 5.156, 0.184, 5.16, 52);
  for (let i = -16; i <= 16; i++) {
    const z = i * 0.317,
      xmax = Math.sqrt(5.24 ** 2 - z ** 2);
    for (let x = -xmax; x < xmax; ) {
      const len = Math.min(xmax - x, 1.21 + 2.49 * r());
      planks(
        b,
        -10 + x + len / 2,
        1.2,
        z + 1,
        Math.max(len - 0.017, 0.018),
        0.3,
        r,
        Math.abs(z) < 3 && r() < 0.28
      );
      x += len;
    }
  }
  for (const x of [-12.29, -10.78, -10.41, -9.6]) {
    const stairs = x < -10.5;
    b.beam(wood, [x, 1.121, 5], [x, stairs ? 0.042 : -0.31, 8.52], 0.124);
    b.drum(wood, x, 0.288, 7, 0.081, 0.838);
  }
  for (let i = 0; i < 4; i++) planks(b, -11.5, 1.2 - i * 0.3, 5 + i, 1.91, 0.982, r);
  for (let i = 0; i < 10; i++) planks(b, -10, 1.2 - i * 0.117, 5 + i * 0.293, 1.19, 0.281, r);
  for (let i = 0; i < 4; i++) planks(b, -10, 0.055, 7.937 + i * 0.303, 1.19, 0.276, r);
  // The near wall lifts off with the roof. Leave a low charred sill at the cut.
  for (let i = 0; i < 72; i++) {
    const a = (i * tau) / 72,
      dx = Math.sin(a),
      dz = Math.cos(a),
      x = -10 + 3.98 * dx,
      z = 1 + 3.98 * dz;
    if ((x > -8 && Math.abs(z) < 0.79) || (z > 3 && Math.abs(x + 10) < 0.77)) continue;
    const near = dz > -0.39,
      h = near ? 0.26 + r() * 0.17 : 2.33 + r() * 0.229;
    const window = i % 9 >= 3 && i % 9 <= 6;
    b.box(choose(r), x, 1.2 + h / 2, z, 0.337, h, 0.19, [0, a, 0]);
    if (near) roof.box(choose(r), x, 2.64, z, 0.337, 2.02, 0.191, [0, a, 0]);
    const t = near ? roof : b;
    if (window)
      for (const s of [-1, 1]) {
        t.box(0x201c1a, x + s * 0.108 * dx, 2.51, z + s * 0.108 * dz, 0.354, 1.07, 0.04, [0, a, 0]);
        for (const y of [1.961, 3.057])
          t.box(edge, x + s * 0.13 * dx, y, z + s * 0.13 * dz, 0.358, 0.074, 0.129, [0, a, 0]);
        t.box(wood, x + s * 0.15 * dx, 2.51, z + s * 0.15 * dz, 0.032, 1.062, 0.062, [0, a, 0]);
      }
    if (i % 4 === 0) {
      t.drum(wood, x, 2.468, z, 0.152, 2.612, 0.13, 7);
      for (let k = 0; k < 3; k++) t.ring(rope, x, 3.39 + k * 0.048, z, 0.143, 0.029);
    }
    if (!near) for (const y of [1.47, 3.471]) b.box(char, x, y, z, 0.361, 0.114, 0.28, [0, a, 0]);
  }
  for (let j = 0; j < 7; j++) {
    const w = 4.61 - 0.599 * j,
      h = 3.63 + 0.537 * j;
    roof.drum(0x876037, -10, h + 0.279, 1, w, 0.643, w - 0.78, 50);
    for (let i = 0; i < Math.floor(w * 28); i++) {
      const a = (tau * i) / Math.floor(w * 28);
      roof.beam(
        choose(r, [0xb88541, 0x866032, 0x996733, 0x725031, 0xbd904a]),
        [-10 + w * Math.sin(a), h - 0.128 * r(), 1 + w * Math.cos(a)],
        [-10 + (w - 0.75) * Math.sin(a), h + 0.634, 1 + (w - 0.75) * Math.cos(a)],
        0.139,
        0.081,
        5
      );
    }
  }
  roof.drum(char, -10, 7.408, 1, 0.528, 0.393, 0.431);
  roof.ring(rope, -10, 7.593, 1, 0.434, 0.059);
  b.box(edge, -11, 1.698, -1, 2.9, 0.13, 0.846);
  for (const x of [-12.18, -9.821])
    for (const z of [-1.25, -0.75]) b.box(wood, x, 1.432, z, 0.129, 0.461, 0.128);
  for (let i = 0; i < 3; i++) bucket(b, -11.96 + i * 0.897, 1.766, -1, 0.413, i !== 2);
  for (const [x, z] of [
    [-13, 0],
    [-11, 3.77],
    [-7.55, 1],
    [-9, -1.69]
  ]) {
    for (let k = 0; k < 18; k++) {
      b.box(
        k % 3 ? char : 0x241e1b,
        x + r() * 0.57 - 0.29,
        1.242 + r() * 0.159,
        z + r() * 0.49 - 0.27,
        0.076 + r() * 0.16,
        0.094,
        0.36 + r() * 0.67,
        [0.15, r() * tau, 0.13]
      );
    }
  }
  b.beam(wood, [-6.93, 1.239, 3.66], [-6.93, 3.45, 3.66], 0.078);
  b = laundry;
  const line = [
    [-6.93, 3.45, 3.66],
    [-4.5, 2.81, 6.03],
    [-0.65, 2.94, 9.78],
    [2, 3.37, 12.37]
  ];
  b.cord(rope, line, 0.024);
  for (let i = 0; i < 7; i++) {
    const x = -6.66 + i * 0.792,
      z = 3.66 + (x + 6.93) * 0.974,
      y = 2.587 + 0.046 * (x + 3.04) ** 2,
      h = 0.49 + r() * 0.525;
    const cloth = [0xb8573a, 0xe7ce97, 0x546d58, 0x6a3647, 0xb7924a];
    b.beam(wood, [x, y - 0.021, z], [x, y + 0.24, z], 0.026);
    b.box(choose(r, cloth), x, y - h * 0.47, z, 0.687, h, 0.037, [0.11, -0.773, 0.04]);
    b.box(choose(r, cloth), x - 0.094, y - h * 0.52, z + 0.038, 0.19, 0.225, 0.052, [0.11, -0.773, 0.18]);
    for (let j = 0; j < 6; j++)
      b.box(
        cloth[i % 5],
        x - 0.172 + j * 0.063,
        y - h + 0.028,
        z - 0.17 + j * 0.063,
        0.058,
        r() * 0.22,
        0.032,
        [0.11, -0.773, 0.04]
      );
  }
}

export function court(b, roof) {
  const chalk = 0xd4c9a9,
    wet = 0x8e9982,
    moss = 0x526132,
    mellow = 0xb7af8d,
    r = random("Soggy Court");
  b.drum(0x483e30, 10, 0.23, -1, 5.673, 0.741, 5.18, 49);
  for (let i = 0; i < 118; i++) {
    const a = (i * tau) / 118,
      x = 10 + Math.sin(a) * 5.293,
      z = -1 + Math.cos(a) * 5.293;
    b.chip(
      choose(r, [moss, 0x443c2e, 0x727748, 0x313d30]),
      x,
      0.298,
      z,
      0.315 + r() * 0.227,
      0.34 + r() * 0.252,
      0.43,
      [0.1, a, 0]
    );
  }
  for (const [w, y] of [
    [5.429, 0.8],
    [4.883, 1],
    [4.221, 1.2]
  ]) {
    b.drum(wet, 10, y - 0.116, -1, w - 0.042, 0.218, w, 72);
    b.drum(chalk, 10, y - 0.034, -1, w, 0.067, w, 72);
    for (let i = 0; i < 48; i++) {
      const a = (tau * i) / 48;
      b.box(wet, 10 + Math.sin(a) * (w - 0.324), y, -1 + Math.cos(a) * (w - 0.324), 0.019, 0.005, 0.639, [
        0,
        a,
        0
      ]);
      b.chip(
        choose(r, [moss, wet, mellow]),
        10 + Math.sin(a) * w,
        y - 0.094,
        -1 + Math.cos(a) * w,
        0.109 + r() * 0.161,
        0.085,
        0.044,
        [0, a, 0]
      );
    }
  }
  for (const w of [1.71, 1.82, 3.271, 3.35, 3.52, 4.031])
    b.ring(w === 3.35 ? brass : 0x72816b, 10, 1.19, -1, w, 0.023, undefined, 96);
  for (let i = 0; i < 32; i++) {
    const a = (i * tau) / 32;
    b.chip(i % 2 ? wet : mellow, 10 + 2.55 * Math.sin(a), 1.2, -1 + 2.55 * Math.cos(a), 0.219, 0.013, 0.708, [
      0,
      a,
      0
    ]);
    b.chip(brass, 10 + 3.44 * Math.sin(a), 1.2, -1 + 3.44 * Math.cos(a), 0.067, 0.023, 0.088, [0, a, 0]);
  }
  for (let i = 0; i < 8; i++) {
    const a = (i * tau) / 8;
    b.chip(0x7d9887, 10 + 0.806 * Math.sin(a), 1.2, -1 + 0.806 * Math.cos(a), 0.264, 0.015, 0.792, [0, a, 0]);
  }
  for (const [x, z] of [
    [6, -2],
    [7, -4],
    [10, -5],
    [13, -4],
    [14, -1],
    [13, 2],
    [10, 3],
    [7, 2]
  ]) {
    const y = 4.893 - 0.062 * (x - 10) + 0.027 * (z + 1);
    for (const [h, w, col, d] of [
      [1.292, 0.406, wet, 0.19],
      [1.428, 0.343, chalk, 0.115],
      [1.517, 0.288, mellow, 0.069],
      [y - 0.39, 0.246, mellow, 0.104],
      [y - 0.178, 0.345, chalk, 0.281],
      [y, 0.419, wet, 0.123]
    ]) {
      b.drum(col, x, h, z, w, d, w, 12);
    }
    b.drum(chalk, x, (1.48 + y - 0.303) * 0.5, z, 0.248, y - 0.303 - 1.48, 0.199, 12);
    for (let i = 0; i < 12; i++) {
      const a = (tau * i) / 12,
        s = Math.sin(a),
        c = Math.cos(a);
      b.beam(
        i % 4 ? mellow : wet,
        [x + 0.242 * s, 1.49, z + 0.242 * c],
        [x + 0.194 * s, y - 0.38, z + 0.194 * c],
        0.023
      );
      b.beam(
        i % 2 ? moss : wet,
        [x + 0.25 * s, 1.49, z + 0.25 * c],
        [x + 0.231 * s, 1.69 + r() * 1.353, z + 0.231 * c],
        0.036,
        0.003
      );
      b.chip(0x83a075, x + 0.234 * s, y - 0.333, z + 0.234 * c, 0.071, 0.213, 0.079, [0.37, a, 0]);
    }
    for (const h of [1.625, y - 0.49, y - 0.324]) b.ring(brass, x, h, z, h === 1.625 ? 0.25 : 0.221, 0.029);
    for (let i = 0; i < 11; i++) {
      const a = r() * tau,
        s = Math.sin(a),
        c = Math.cos(a),
        d = r() * 0.89;
      b.beam(moss, [x + 0.351 * s, y, z + 0.351 * c], [x + 0.384 * s, y - d, z + 0.384 * c], 0.028, 0.002);
    }
  }
  // The tilted copper dome is separate from the playable stonework.
  const cap = 0x448476;
  for (let i = 0; i < 43; i++) {
    const a = (i * tau) / 43,
      x = Math.sin(a),
      z = Math.cos(a);
    const p = (w, h) => [10 + w * x, h - 0.062 * w * x + 0.027 * w * z, -1 + w * z];
    roof.cord(
      i % 4 ? cap : brass,
      [p(4.641, 5.16), p(3.783, 5.78), p(2.443, 6.937), p(0.169, 7.44)],
      0.092,
      16
    );
    roof.chip(brass, ...p(4.53, 5.081), 0.196, 0.329, 0.143, [0, a, 0]);
  }
  for (const [w, top, y, h, c] of [
    [4.39, 4.68, 5.056, 0.283, mellow],
    [4.68, 3.854, 5.51, 0.635, cap],
    [3.854, 2.526, 6.382, 1.155, 0x386f63],
    [2.526, 1.321, 7.142, 0.464, cap],
    [1.321, 0.152, 7.428, 0.176, 0x386f63]
  ]) {
    roof.drum(c, 10, y, -1, w, h, top, 56, [0.027, 0, -0.062]);
  }
  roof.drum(brass, 10, 7.838, -1, 0.274, 0.829, 0.049);
  roof.seed(brass, 10, 8.243, -1, 0.188, 0.264, 0.188);
  // The dais and empty chair remain when the monarch is picked up.
  b.box(wet, 10, 1.3, -3.471, 3.63, 0.196, 2.313);
  b.box(mellow, 10, 1.493, -3.511, 3.074, 0.211, 2.232);
  b.box(0x803440, 10, 1.596, -3.45, 1.237, 0.022, 2.22);
  b.box(0x553328, 10, 2.207, -4.271, 1.09, 1.201, 0.176);
  b.seed(0x7e2834, 10, 2.349, -4.144, 0.517, 0.625, 0.166);
  b.box(0x762d35, 10, 1.817, -3.964, 1.075, 0.405, 0.738);
  for (let i = -4; i <= 4; i++) {
    const h = 3.258 - 0.082 * Math.abs(i);
    b.beam(brass, [10, 2.409, -4.206], [10 + i * 0.144, h, -4.186], 0.027);
    b.chip(brass, 10 + i * 0.144, h, -4.186, 0.097, 0.14, 0.08);
  }
  for (const s of [-1, 1]) {
    const x = 10 + s * 0.56;
    b.drum(brass, x, 2.222, -4.24, 0.074, 1.27);
    b.box(edge, x, 2.037, -3.92, 0.109, 0.133, 0.776);
    b.seed(brass, x, 2.059, -3.52, 0.118, 0.098, 0.107);
  }
}
