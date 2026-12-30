import * as T from "three";
import { tau } from "./craft.js";
import { setDress } from "./patina.js";

// The independent D4–6 board and the district share these very same pilings.
export function drownedCourt(root, kit) {
  const { b, put, r, light, flies, fumes, puddle, cord, finish } = setDress(root, kit, "mildewed velvet");
  for (let j = 0; j < 28; j++) {
    const a = 2.4 * j,
      x = -10 + 5.12 * Math.cos(a),
      z = 1 + 5.12 * Math.sin(a);
    put(j % 3 ? "Tangle" : "Beard", x, 1.128, z, 0.412 + r() * 0.77, Math.PI / 2 - a);
    if (j % 4 === 0) put("Conks", x, 0.487, z, 0.82 + r(), Math.PI / 2 - a);
    if (z < -0.8) {
      put("Beard", -10 + 3.74 * Math.cos(a), 3.49, 1 + 3.74 * Math.sin(a), 0.77 + r(), -a - Math.PI / 2);
    }
  }
  for (const [x, z] of [
    [-12.47, 1.54],
    [-9.14, 3],
    [-8.37, -0.75]
  ]) {
    puddle(x, 1.223, z, 0.85, 0.66, 0x211c16);
    fumes(x, 1.24, z, 2.1, 0x645b48);
    light(x, 1.524, z, 1.04, 0xff6822);
  }
  // The factory crew left the last length of cable beside its tarred end.
  put("Hawser", -8.66, 1.214, 4.14, 1.26, 0.34);
  put("Brine", -12.184, 1.232, -1.62, 1.17);
  for (const side of [-1, 1]) {
    for (let i = 0; i < 34; i++) {
      const x = -4.85 + r() * 9.7;
      const z = side * (0.57 + r() * 0.097);
      if (i % 3 === 0)
        put(i % 2 ? "Tangle" : "Beard", x, 0.778, z, 0.29 + r() * 0.479, side === 1 ? 0 : Math.PI);
      b.chip(i % 2 ? 0x65582a : 0x293d27, x, 0.739, z, 0.107 + r() * 0.25, r() * 0.12, 0.105, [
        0.165,
        r(),
        0.172
      ]);
    }
    for (let i = -5; i <= 5; i += 2) {
      put(i % 3 ? "Gill" : "Conks", i, 0.186, 0.71 * side, 0.61 + r() * 0.58, r() * tau);
      if (i !== 5)
        cord(
          [i, 0.68, 0.674 * side],
          [i + 1, 0.262 + r() * 0.23, 0.712 * side],
          [i + 2, 0.65, 0.66 * side],
          0.028
        );
    }
  }
  for (const x of [-3.61, 0.39, 3.519]) {
    puddle(x, 0.812, -0.06, 0.541, 0.287);
    flies(x, 0.99, -0.911, 0.493, 17);
    fumes(x, 0.16, -1.35, 1.58, 0xb7bd84);
    put("Sedge", x, -0.06, -2.631, 0.72 + r() * 0.82, r() * tau);
  }
  // Old victory standards hang from the rear columns. The silt marks the
  // height of the last flood, regardless of the angle of the ruined dome.
  const posts = [
    [6, -2],
    [7, -4],
    [10, -5],
    [13, -4],
    [14, -1],
    [13, 2],
    [10, 3],
    [7, 2]
  ];
  for (const [i, [x, z]] of posts.entries()) {
    const y = 4.893 - 0.062 * (x - 10) + 0.027 * (z + 1);
    put(i % 2 ? "Conks" : "Gill", x - 0.13, 1.442, z + 0.163, 0.817 + r() * 0.545, -r());
    put("Beard", x, y - 0.134, z + 0.212, 0.96 + r(), r() * tau);
    if (z <= -4) put("Livery", x - 0.01, y - 2.517, z + 0.42, [1.34, 1.564, 1.2], 0.1, 0.09, 0.052 * (i - 2));
    if (i === 1 || i === 3) {
      b.beam(0x584029, [x, y - 0.32, z], [x, y - 0.38, z + 0.921], 0.053);
      b.beam(0x363020, [x, y - 0.38, z + 0.921], [x, y - 1.07, z + 0.921], 0.019);
      put("Lamp", x, y - 1.721, z + 0.921, 1.14);
      light(x, y - 1.389, z + 1.052, 1.586, 0xffb042, 5.44);
    }
    for (let j = 0; j < 13; j++) {
      const a = tau * r(),
        h = 0.18 + r() * 0.843;
      b.beam(
        0x697336,
        [x + 0.252 * Math.sin(a), 1.571, z + 0.252 * Math.cos(a)],
        [x + 0.241 * Math.sin(a), 1.53 + h, z + 0.241 * Math.cos(a)],
        0.038,
        0.004
      );
    }
  }
  for (let i = 0; i < 35; i++) {
    const a = i * 2.39,
      x = Math.sin(a),
      z = Math.cos(a);
    if (i % 3) put("Tangle", 10 + x * 5.381, 0.82, -1 + z * 5.381, 0.681 + r() * 0.82, a);
    if (i % 4 === 0) put("Sedge", 10 + x * 5.775, -0.113, -1 + z * 5.775, 1.52 + r() * 0.86, a);
    puddle(10 + x * 3.756, 1.21, -1 + z * 3.756, 0.14 + r() * 0.44, 0.15 + r() * 0.42, 0x494427, 5);
  }
  for (const x of [8.74, 11.27]) {
    put("Tallow", x, 1.624, -3.068, 1.31, r());
    light(x, 2.213, -3.068, 1.044);
  }
  for (const [x, z] of [
    [-6.1, 4.71],
    [-3.8, 2.63],
    [2.7, 2.7],
    [5.3, -4.79],
    [6.373, 4.678]
  ]) {
    put("Sedge", x, -0.09, z, 0.71 + r(), r() * tau);
  }
  return finish();
}

// Everything attached to the cottage, down to its lamps, disappears together
// when the GM leaves the D12/line view. No luminous hints in the lake fog.
export function saggingHouse(root, kit) {
  const { b, put, r, cord, lamp, light, flies, fumes, finish } = setDress(root, kit, "stilts");
  for (const i of [-1, 0, 1])
    for (const j of [-1, 0, 1]) {
      if (!(i || j)) continue;
      const x = 16 + i * 4.6,
        z = 20 + j * 4.6;
      for (let k = 0; k < 6; k++) {
        const y = 0.32 + r() * 5.04;
        put(
          k % 3 ? "Gill" : "Conks",
          x + i * (0.94 - y * 0.127),
          y,
          z + j * (0.76 - y * 0.1),
          1.34 + r(),
          r() * tau
        );
      }
      put("Tangle", x, 6.53, z, 2.72, r() * tau);
      b.beam(0x443423, [x, 3.427, z], [x + j * 2.61, 6.822, z + i * 2.468], 0.186);
    }
  for (let side = 0; side < 4; side++) {
    const a = (side * Math.PI) / 2,
      dx = Math.sin(a),
      dz = Math.cos(a);
    for (let j = 0; j < 18; j++) {
      const v = -4.94 + j * 0.582;
      const x = 16 + dx * 5.486 + dz * v,
        z = 20 + dz * 5.486 - dx * v;
      put(j % 3 ? "Beard" : "Tangle", x, 6.942, z, 1.14 + r() * 1.97, a);
      if (j % 3 === 0) put("Conks", x, 6.463, z, 1.38 + r() * 1.56, a);
    }
    for (const sign of [-1, 1]) {
      const x = 16 + dx * 5.14 + dz * 3 * sign,
        z = 20 + dz * 5.14 - dx * 3 * sign;
      for (const s of [-1, 1])
        b.box(0x271f19, x + dz * s * 0.207, 8.231, z - dx * s * 0.207, 0.063, 1.21, 0.055, [0, a, 0.13]);
      b.box(0x2a2119, x, 8.273, z, 1.034, 0.077, 0.068, [0, a, 0]);
      light(x + dx * 0.145, 8.26, z + dz * 0.145, 2.77, 0xffa758, side % 2 ? 7.4 : 2.86);
      put("Beard", x + dx * 0.07, 9.174, z + dz * 0.07, 1.22, a);
    }
  }
  for (let i = 0; i < 6; i++)
    b.box(0x5b3822, 15.284 - 0.106 * i, 8.027, 24.864 + 0.123 * i, 0.187, 2.03, 0.115, [0, -0.791, 0]);
  for (let j = 0; j < 4; j++) b.box(0x4e301e, 16, 7.36 + 0.495 * j, 23.434, 1.762, 0.48, 0.116);
  lamp(16.158, 7.011, 23.942, 1.69, 9.73);
  for (const s of [-1, 1]) {
    if (s === -1) lamp(16 + s * 1.193, 7.061, 25.126, 1.58, 6.213);
    if (s === 1) put("Gill", 17.97, 7.13, 25.872, 1.13);
    cord([16 + s * 0.056, 9.6, 25.23], [16 + s * 0.62, 9.053, 25.35], [16 + s * 1.62, 8.217, 25.093], 0.143);
  }
  put("Tangle", 15.066, 9.366, 25.214, 0.87, 0.333);
  flies(16, 7.148, 26, 1.214);
  fumes(15.684, 0.62, 24.33, 4.448);
  return finish();
}

export function eaves(root, kit) {
  const { b, r, put, light, fumes, finish } = setDress(root, kit, "eaves");
  // The missing shingles expose sodden rafters and the black attic behind them.
  b.box(0x150f0b, 13.68, 13.05, 23.41, 4.78, 0.11, 4.25, [0.743, 0, 0]);
  for (const [x, y, z, len] of [
    [12.72, 13.5, 23.4, 4.71],
    [13.46, 12.88, 24.27, 2.52],
    [13.73, 14.55, 22.58, 1.98],
    [14.65, 13.58, 23.48, 4.19]
  ]) {
    b.box(0x805037, x, y, z, 0.11, 0.13, len, [0.729, 0.121, -0.09]);
  }
  b.beam(0x7d4827, [11.57, 13.02, 24.16], [13.45, 13.34, 24.22], 0.074);
  b.beam(0x9b6236, [13.99, 13.95, 23.956], [15.6, 13.904, 23.25], 0.082);
  b.beam(0x8e5732, [11.79, 13.921, 23.164], [15.32, 14.023, 23.014], 0.07);
  for (const [x, y, z, s] of [
    [12.46, 12.89, 24.941, 1.86],
    [12.109, 12.437, 25.39, 1.36],
    [12.41, 12.25, 25.67, 1.431],
    [13.08, 12.39, 25.528, 0.968],
    [14.871, 14.428, 23.048, 1.321],
    [15.088, 14.142, 23.487, 0.73]
  ]) {
    put("Conks", x, y, z, s, 0.45, 0.51);
  }
  fumes(12.32, 18.166, 21.23, 3.951, 0x948365, 9);
  for (const side of [-1, 1]) {
    for (let j = 0; j < 32; j++) {
      const x = 9.232 + j * 0.44,
        z = 20 + side * 6.37;
      put(j % 4 ? "Beard" : "Tangle", x, 11.446, z, 0.38 + r() * 1.876, side === 1 ? 0 : Math.PI);
      if (j % 3 === 0) b.beam(0x33231e, [x, 11.25, z], [x, 11.034, z - 0.898 * side], 0.091);
    }
    for (let i = 0; i < 22; i++) {
      const x = 16 + side * 6.996,
        z = 13.93 + i * 0.574;
      const y = 17.19 - Math.abs(20 - z) * 0.93;
      put(i % 4 ? "Tangle" : "Beard", x, y, z, 1 + r() * 1.682, (Math.PI / 2) * side);
    }
    // A peaked, split dormer with a crooked finial.
    const x = 16 + side * 2.892,
      z = 20 + side * 5.487;
    for (let i = -4; i <= 4; i++)
      b.box(0x492f20, x + i * 0.32, 12.24, z, 0.326, 3.29 - Math.abs(i) * 0.437, 1.932);
    for (const sign of [-1, 1]) {
      b.box(0x252424, x + sign * 0.82, 13.13, z, 2.621, 0.218, 2.43, [0, 0, -sign * 0.796]);
      b.box(0xcf8c42, x + sign * 0.231, 12.06, z + side * 0.999, 0.342, 1.09, 0.111);
    }
    light(x, 12.181, z + side * 1.164, 2.74, 0xff933c, 8.63);
    b.beam(0x3e3022, [x, 13.117, z], [x + 0.12, 15.019, z], 0.081);
  }
  return finish();
}
export function outerMarsh(root, kit, data) {
  const { b, r, put, lamp, light, flies, fumes, puddle, cord, finish } = setDress(root, kit, "brackish");
  // D1–3. What is left in the boats, rigging shed and stepping stones.
  for (const [x, z] of data.boats) {
    if (x === -10) put("Hawser", x, 0.371, z, 0.851, -0.68);
    put("Tangle", x - 0.634, 0.453, z, 0.62, 1.37);
    lamp(x + 0.137, 0.389, z + 1.24, 1.17, 4.14);
    put("Sedge", x - 1.11, -0.129, z + 2, 1.51);
  }
  for (const x of [-10.844, -3.17]) {
    lamp(x, 0.917, 17.92, 1.461, 6.11);
    put("Tangle", x, 0.919, 19.291, 1.043);
    put("Brine", x, 0.891, 14.618, 1.31);
    if (x < -6) put("Hawser", x, 0.897, 17.065, 1.084, 0.342);
  }
  for (const [x, z] of data.stones) {
    if (x === -17) continue;
    put("Sedge", x + 0.863, -0.19, z - 0.48, 0.864 + r(), r() * tau);
    put("Gill", x - 0.546, 0.126, z - 0.02, 0.882, 1.44);
  }
  for (const [x, z] of [
    [-7, 16],
    [51, -3]
  ]) {
    for (let i = 0; i < 15; i++) {
      const a = (tau * i) / 15;
      if (x === 51 && Math.cos(a) > 0.58) continue;
      put("Tangle", x + Math.sin(a) * 2.65, 5.95, z + Math.cos(a) * 2.65, 0.716 + r() * 1.44, a);
    }
  }
  // D7. Leaf rafts caught against dead rushes.
  for (const [x, z] of data.pads) {
    put("Sedge", x - 1.525, -0.132, z + 0.56, 1.028 + r(), r() * tau);
    if (x === 5 || x === 22) {
      flies(x, 0.19, z, 1.117, 7);
      fumes(x, 0.14, z, 2.78);
    }
  }
  for (const poly of data.banks)
    for (const [i, [x, z]] of poly.entries()) {
      const [X, Z] = poly[(i + 1) % poly.length];
      const n = Math.ceil(Math.hypot(X - x, Z - z) / 1.74);
      for (let j = 0; j < n; j++) {
        const t = (j + r()) / n;
        const u = x + t * (X - x),
          v = z + t * (Z - z);
        if (j % 3 === 0) put("Sedge", u, 0.31, v, 0.51 + r() * 1.71, r() * tau);
        if (r() < 0.093) put("Spawn", u, 0.561, v, 0.36 + r() * 0.421, r() * tau);
      }
    }
  // D8 prison, D15 empty quarters, D16 conspiracy, D17 mount.
  for (const [i, [x, z, w]] of data.huts.entries()) {
    for (let j = 0; j < 21; j++) {
      const a = (j * tau) / 21;
      if (Math.cos(a) > 0.91) continue;
      put(j % 3 ? "Beard" : "Tangle", x + w * Math.sin(a), 3.22, z + w * Math.cos(a), 0.647 + r() * 1.42, a);
      if (j === 3 + i || j === 4 + i || j === 16 - i)
        put(
          "Gill",
          x + (w - 0.12) * Math.sin(a),
          1.109,
          z + (w - 0.12) * Math.cos(a),
          0.53 + 0.67 * r(),
          a + Math.PI
        );
    }
    if (i !== 1) lamp(x + w * 0.548, 1.013, z + w * 0.461, 1.223, 8.24);
    else {
      b.beam(0x4e3723, [x - w, 3.271, z - 1.013], [x + w, 3.27, z - 1.013], 0.081);
      for (const s of [-1, 1])
        b.beam(0x39271d, [x, 3.271, z - 1.013], [x + s * 0.364, 2.182, z - 1.013], 0.023);
      b.drum(0x4b3529, x, 2.08, z - 1.013, 0.191, 0.287, 0.417);
      for (let j = 0; j < 13; j++)
        b.chip(
          j % 3 ? 0xe37c23 : 0x463222,
          x + 0.296 * Math.cos(j),
          2.213,
          z - 1 + 0.252 * Math.sin(j),
          0.088,
          0.158,
          0.085
        );
      light(x, 2.341, z - 1, 2.132, 0xff8a31, 11.42);
      fumes(x, 2.254, z - 1.039, 1.371);
    }
    puddle(x, 1.021, z, w * 0.67, w * 0.49);
    if (i === 0) {
      // Polished wood where the same bar has been gripped over and over.
      for (let j = 0; j < 3; j++)
        b.drum(0x876140, x - 0.76 + j * 0.24, 1.698 + j * 0.047, z + 1.52, 0.059, 0.213, 0.061, 8);
    } else if (i === 1) {
      put("Brine", x - 0.118, 1.539, z, 0.912);
    } else if (i === 2) {
      put("Livery", x, 1.226, z - 2.377, 1.311, 0.123);
      put("Tallow", x, 1.61, z, 0.821);
      light(x, 2.093, z, 1.047);
    } else {
      put("Hawser", x + 0.076, 1.039, z + 1.339, 0.941, 0.463);
      cord([x, 1.56, z], [x + 0.145, 1.09, z + 0.672], [x + 0.118, 1.081, z + 1.35], 0.031);
    }
    if (i === 0) flies(x - 0.94, 1.15, z, 0.449, 7);
  }
  // D9. The tide has turned the arena into a midden.
  for (let i = 0; i < 24; i++) {
    const a = i * 2.4,
      radius = 2.19 + r() * 0.69;
    if (r() > 0.3)
      put("Sedge", 36 + radius * Math.sin(a), 0.62, 2 + radius * Math.cos(a), 0.48 + r() * 0.991, a);
    if (i % 5 === 0) put("Conks", 36 + 0.456 * Math.sin(a), 1.247 + r(), 2 + 0.663 * Math.cos(a), 1.34, a);
  }
  puddle(35.578, 0.721, 2.71, 1.24, 1.01, 0x423923);
  for (const s of [-1, 1]) {
    const x = 36 + s * 1.993;
    b.ring(0x9a6849, x, 0.757, 2, 0.19, 0.035);
    b.box(0x716450, x, 0.755, 2.597, 0.126, 0.041, 0.927, [0, s * 0.377, 0]);
    b.beam(0x714124, [x - 0.221, 0.782, 2.874], [x + 0.198, 0.782, 2.874], 0.058);
    b.drum(0x49392a, x - s * 0.543, 0.771, 1.119, 0.291, 0.125, 0.253);
    b.ring(0x875b2a, x - s * 0.543, 0.837, 1.119, 0.249, 0.029);
  }
  lamp(36.276, 0.754, 2.971, 1.05, 3.966);
  // D10. A pewter mug, a pie missing a bite and a little sheaf of kindling.
  lamp(49, 1.976, -1.84, 1.058, 5.854);
  for (const s of [-1, 1]) {
    const x = 51 + s * 2.158;
    b.beam(0x302223, [x, 1.82, -1.942], [x, 3.737, -1.942], 0.04);
    put("Beard", 51 + s * 1.91, 3.131, -4.238, 1.129);
  }
  b.beam(0x302223, [48.803, 3.725, -1.942], [53.196, 3.725, -1.942], 0.061);
  b.beam(0x392622, [51.28, 3.73, -1.942], [51.28, 3.439, -1.942], 0.015);
  lamp(51.28, 2.835, -1.942, 0.873, 6.24);
  b.drum(0x867969, 49.683, 2.156, -1.82, 0.149, 0.36, 0.15, 15);
  b.drum(0x352017, 49.683, 2.338, -1.82, 0.132, 0.007);
  b.ring(0xad945e, 49.683, 2.337, -1.82, 0.148, 0.019);
  b.ring(0x9e8755, 49.84, 2.172, -1.82, 0.106, 0.022, [0, 0, 0]);
  b.drum(0x778163, 50.836, 1.994, -1.798, 0.313, 0.039, 0.384, 22);
  for (let i = 0; i < 24; i++) {
    const a = (tau * i) / 27,
      dx = Math.sin(a),
      dz = Math.cos(a);
    b.box(0x815122, 50.836 + 0.153 * dx, 2.094, -1.798 + 0.153 * dz, 0.078, 0.152, 0.298, [0, a, 0]);
    b.seed(0xd09955, 50.836 + 0.275 * dx, 2.145, -1.798 + 0.275 * dz, 0.044, 0.042, 0.044);
  }
  for (let i = 0; i < 12; i++) {
    const y = 2.024 + 0.038 * Math.cos(i * 1.624) + 0.011 * i,
      z = -1.786 + 0.109 * Math.sin(i * 1.822);
    b.beam(
      i % 2 ? 0x704126 : 0x49332a,
      [51.698 + 0.073 * Math.cos(i), y, z],
      [52.304 + 0.054 * Math.sin(i), y + 0.082, z + 0.056],
      0.034,
      0.029
    );
  }
  for (const x of [51.83, 52.095]) b.ring(0x94743e, x, 2.135, -1.767, 0.138, 0.016, [0, Math.PI * 0.5, 0]);
  // D11. A sinking audience hall still dressed for a coronation.
  for (const [x, z] of [
    [30, 6],
    [35, 6],
    [33, 10]
  ]) {
    for (let i = 0; i < 6; i++) {
      const a = (tau * i) / 6,
        w = x === 30 ? 2.5 : x === 35 ? 3 : 3.1;
      const X = x + w * Math.sin(a),
        Z = z + w * Math.cos(a);
      put("Beard", X, 4.369, Z, 1.248 + r() * 1.389, a);
      if (i % 2 === 0) put("Livery", X, 1.611, Z, [1.113, 1.679, 1.1], a, 0, 0.104);
      put("Gill", X, 1.432, Z, 1.363, a);
    }
  }
  for (const x of [29.344, 36.69]) lamp(x, 2.445, 6.96, 1.836, 9.3);
  // D13. The tree itself can be lifted away. Only the detritus remains.
  for (let i = 0; i < 19; i++) {
    const a = (tau * i) / 19,
      rad = 1.727 + r() * 0.94;
    if (r() > 0.56) put("Spawn", 32 + rad * Math.sin(a), 0.654, 33 + rad * Math.cos(a), 0.39 + r() * 0.36, a);
  }
  // D14. Fruiting bodies around the old stalks.
  for (let i = 0; i < 44; i++) {
    const a = i * 2.4,
      d = 1 + Math.sqrt(i) * 0.63;
    put(i % 4 ? "Spawn" : "Gill", 46 + d * Math.sin(a), 0.641, 45 + d * Math.cos(a), 0.771 + r() * 1.467, a);
  }
  fumes(46, 0.851, 45, 3.23);
  // D18–19. The lid stays shut. Smoke escapes between the coals.
  for (let i = 0; i < 9; i++) {
    const a = (i * tau) / 9;
    put(i % 2 ? "Sedge" : "Spawn", 17 + 2.09 * Math.sin(a), 0.647, 39 + 2.109 * Math.cos(a), 0.91 + r(), a);
  }
  light(17, 1.046, 39, 2.41, 0xff6a24, 8.53);
  fumes(17, 1.115, 39, 3.53, 0xa69574, 7);
  flies(17, 2.04, 39, 1.962, 37);
  for (let j = 0; j < 14; j++) {
    const x = -2.284 + j * 0.337;
    put("Tangle", x, 3.934, 46.286, 1.057 + r(), 0.62);
    if (j % 6 === 0) put("Livery", x, 1.871, 46.364, 1.243, 0.02);
  }
  lamp(-1.88, 4.066, 43.32, 1.173, 7.3);
  // Sagging ropes at the edge of the landings.
  for (const [[a, c], [x, z]] of data.paths) {
    const len = Math.hypot(x - a, z - c),
      n = Math.ceil(len / 3.2);
    for (let j = 0; j < n; j++) {
      const p = (t) => [
        a + (x - a) * t - (0.721 * (z - c)) / len,
        0.996,
        z * t + c * (1 - t) + (0.721 * (x - a)) / len
      ];
      const start = p(j / n),
        end = p((j + 1) / n),
        middle = p((j + 0.5) / n);
      middle[1] = 0.616;
      b.beam(0x52342a, [start[0], 0.081, start[2]], start, 0.056, 0.043);
      cord(start, middle, end, 0.029);
      if (j === 0) lamp(...start, 0.911);
    }
  }
  return finish();
}

export function cottageLayers(parent, kit) {
  const house = new T.Group(),
    roof = new T.Group();
  parent.add(house, roof);
  const a = saggingHouse(house, kit),
    b = eaves(roof, kit);
  return {
    house,
    roof,
    advance(t) {
      a(t);
      b(t);
    }
  };
}
