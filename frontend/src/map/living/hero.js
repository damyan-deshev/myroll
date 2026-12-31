// A little cork, scrap cloth, carved wood and brass. All the cuts are baked
// into a single mesh so the table, case and close-up use the same sculpture.
import * as T from "three";
import { Batch, tau } from "./downfall/craft.js";

const { sin, cos, PI } = Math;
const cord = 0xd7b376,
  thread = 0xf0d49a,
  boot = 0x523329,
  oak = 0x965630,
  metal = 0xadb5ac,
  brass = 0xd8a54b;
const shade = (color, power) => new T.Color(color).multiplyScalar(power);
const sides = [-1, 1];

// Non-concentric horizontal cuts, with a folded or chipped edge.
function turn(b, color, rows, folds = 0, n = 18) {
  const pos = [],
    index = [];
  for (const [j, [y, rx, rz, x = 0, z = 0]] of rows.entries()) {
    for (let i = 0; i < n; i++) {
      const a = (i * tau) / n,
        swell = 1 + 0.022 * sin(7 * a + j * 0.31) + folds * (0.65 * cos(6 * a) + 0.35 * sin(9 * a));
      pos.push(
        x + rx * swell * sin(a),
        y + Math.min(rx, 0.18) * (0.028 * sin(a * 3 + 0.4) + folds * 0.46 * cos(a * 5)),
        z + rz * swell * cos(a)
      );
      if (j) {
        const p = (j - 1) * n + i,
          q = (j - 1) * n + ((i + 1) % n);
        index.push(p, q, p + n, q, q + n, p + n);
      }
    }
  }
  const last = (rows.length - 1) * n;
  for (let i = 1; i < n - 1; i++) index.push(0, i + 1, i, last, last + i, last + i + 1);
  const g = new T.BufferGeometry();
  g.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
  g.setIndex(index);
  g.computeVertexNormals();
  b.add(g, color, 0, 0, 0);
  g.dispose();
}

function plinth(b) {
  turn(
    b,
    0x68412a,
    [
      [0.005, 0.415, 0.418],
      [0.019, 0.464, 0.463],
      [0.064, 0.46, 0.462]
    ],
    0,
    26
  );
  turn(
    b,
    0xb98551,
    [
      [0.044, 0.465, 0.462],
      [0.103, 0.46, 0.462],
      [0.122, 0.44, 0.44]
    ],
    0,
    26
  );
  for (let i = 0; i < 88; i++) {
    const a = 2.4 * i,
      r = i % 3 ? 0.236 + 0.2 * (0.5 + 0.5 * cos(i * 24.4)) : 0.457;
    b.chip(
      [0x724022, 0xd19c63, 0x905632, 0xcdab7d, 0x805136][i % 5],
      r * cos(a),
      i % 3 ? 0.121 : 0.078 + 0.016 * sin(14 * i),
      r * sin(a),
      0.006 + 0.01 * (1 + sin(i)),
      i % 3 ? 0.003 : 0.009,
      0.009,
      [0, i, 0.14]
    );
  }
}
function wrap(b, x, y, z, r) {
  for (const i of [-1, 0, 1])
    b.ring(i ? cord : thread, x, y + i * 0.019, z, r, 0.011, [1.52 + i * 0.06, 0, 0.07 * i], 12);
}
function flower(b, x, y, z, c) {
  for (let i = 0; i < 5; i++) {
    const a = (tau * i) / 5;
    b.seed(c, x + 0.036 * cos(a), y + 0.036 * sin(a), z, 0.037, 0.023, 0.016, [0, 0, a]);
  }
  b.seed(brass, x, y, z + 0.016, 0.023, 0.024, 0.021);
}
function shield(b, x, y, z, dye, trim) {
  for (const [r, d, c] of [
    [0.228, 0, boot],
    [0.214, 0.019, brass],
    [0.188, 0.034, dye]
  ]) {
    b.drum(c, x, y, z + d, r, 0.038, r, 14, [PI / 2, 0, 0]);
  }
  for (const s of sides) b.box(trim, x, y, z + 0.057, 0.029, 0.348, 0.016, [0, 0, s * 0.62]);
  b.seed(brass, x, y, z + 0.061, 0.067, 0.067, 0.036);
}
function body(b, d) {
  const { cloth: c, accent: a, timber: w, coat, hand, back } = d;
  const long = coat === "robe",
    iron = coat === "armor",
    wide = coat === "cloak" || back === "cape";
  if (wide) {
    turn(
      b,
      shade(c, 0.74),
      [
        [0.22, 0.321, 0.132, -0.039, -0.193],
        [0.29, 0.303, 0.121, -0.037, -0.18],
        [0.77, 0.25, 0.104, 0, -0.139],
        [0.94, 0.101, 0.05, 0, -0.074]
      ],
      0.15,
      32
    );
    turn(
      b,
      a,
      [
        [0.244, 0.321, 0.133, -0.038, -0.189],
        [0.277, 0.311, 0.131, -0.036, -0.184]
      ],
      0.15,
      32
    );
  }
  for (const s of sides) {
    const x = s * 0.112,
      z = s * 0.052;
    b.seed(boot, x, 0.183, z + 0.044, 0.087, 0.069, 0.136, [0, s * 0.19, 0]);
    b.beam(boot, [x, 0.163, z], [s * 0.084, 0.525, 0], 0.068, 0.079);
    wrap(b, x * 0.94, 0.296, z * 0.75, 0.068);
  }
  const hem = long ? 0.215 : coat === "jacket" ? 0.354 : 0.425,
    r = long ? 0.288 : 0.219;
  turn(
    b,
    c,
    [
      [hem, r, 0.74 * r],
      [hem + 0.06, r * 0.97, r * 0.73],
      [0.625, 0.163, 0.136],
      [0.803, 0.219, 0.154],
      [0.867, 0.197, 0.137],
      [0.914, 0.103, 0.096]
    ],
    0.073,
    28
  );
  turn(
    b,
    a,
    [
      [hem + 0.021, r + 0.002, r * 0.75],
      [hem + 0.045, r, r * 0.75]
    ],
    0.073,
    28
  );
  if (iron) {
    for (let i = 0; i < 3; i++) {
      const t = 0.634 + 0.072 * i;
      turn(b, i % 2 ? 0x738281 : 0x858f8b, [
        [t, 0.196 + i * 0.014, 0.166],
        [t + 0.079, 0.209 + i * 0.014, 0.168]
      ]);
    }
  }
  for (const s of sides) {
    const x = s * 0.292;
    const handZ = s === 1 ? 0.193 : 0.13;
    b.beam(c, [s * 0.162, 0.818, 0], [x, 0.59, 0.071], 0.098, 0.069);
    b.beam(iron ? 0x647171 : shade(c, 0.91), [x, 0.594, 0.063], [x, 0.637, handZ], 0.071, 0.058);
    b.seed(iron ? metal : c, 0.215 * s, 0.795, 0.008, 0.102, 0.107, 0.099, [0, 0, s * 0.46]);
    b.seed(w, x, 0.64, handZ, 0.069, 0.077, 0.071);
    for (let i = 0; i < 2; i++)
      b.ring(i ? cord : a, x, 0.614 + i * 0.013, handZ - 0.053 + i * 0.018, 0.063, 0.012, [0.49, 0, 0], 13);
  }
  b.cord(
    boot,
    [
      [-0.183, 0.856, 0.068],
      [-0.12, 0.816, 0.153],
      [0.129, 0.584, 0.141]
    ],
    0.033,
    6
  );
  for (let i = 0; i < 3; i++)
    b.ring(i === 1 ? oak : boot, 0, 0.596 + 0.024 * i, 0, 0.18, 0.018, [1.57, 0, -0.055], 19);
  b.box(brass, 0.043, 0.614, 0.188, 0.071, 0.058, 0.022, [0, 0.15, -0.09]);
  b.box(boot, 0.043, 0.615, 0.199, 0.043, 0.029, 0.012);
  b.seed(oak, -0.134, 0.55, 0.135, 0.079, 0.077, 0.054);
  b.chip(brass, -0.133, 0.562, 0.193, 0.018, 0.017, 0.013);
  b.beam(w, [0, 0.854, 0], [0, 1.14, 0], 0.083);
  // A loose loop of thread and the cut ends of the knot.
  for (let i = 0; i < 3; i++)
    b.ring(
      d.detail === "scarf" ? a : i === 1 ? thread : cord,
      0,
      0.869 + 0.03 * i,
      0,
      0.165 - 0.018 * i,
      d.detail === "scarf" ? 0.037 : 0.02,
      [1.59, 0, i * 0.155 - 0.17],
      19
    );
  b.seed(a, -0.117, 0.874, 0.129, 0.039, 0.037, 0.04);
  for (let i = 0; i < 2; i++)
    b.cord(
      a,
      [
        [-0.12, 0.88, 0.134],
        [-0.145 + i * 0.04, 0.826, 0.165],
        [-0.178 + i * 0.1, 0.764 - 0.05 * i, 0.184]
      ],
      d.detail === "scarf" ? 0.027 : 0.012,
      5
    );
  if (d.detail === "pendant") b.chip(brass, 0.046, 0.795, 0.184, 0.049, 0.068, 0.018);
  if (back === "pack") {
    b.box(boot, 0, 0.692, -0.182, 0.329, 0.381, 0.21, [0.06, 0, 0.07]);
    b.drum(a, 0, 0.87, -0.221, 0.084, 0.42, 0.085, 11, [0, 0, 1.62]);
    for (const s of sides) b.ring(cord, s * 0.118, 0.864, -0.22, 0.085, 0.014, [0, PI / 2, 0]);
  }
  if (back === "wings") {
    for (const s of sides)
      for (let i = 0; i < 5; i++) {
        b.seed(
          i % 2 ? a : thread,
          s * (0.184 + 0.04 * i),
          0.71 + i * 0.061,
          -0.19 - 0.018 * i,
          0.057,
          0.27,
          0.049,
          [-0.27, 0, s * (-0.87 + i * 0.137)]
        );
      }
  }
  if (back === "shield") shield(b, -0.206, 0.638, 0.199, c, a);
  if (back === "quiver") {
    b.beam(boot, [0.04, 0.427, -0.183], [-0.256, 0.964, -0.191], 0.064, 0.081);
    for (let i = 0; i < 3; i++) {
      b.beam(cord, [-0.23, 0.877, -0.193], [-0.305 - 0.037 * i, 1.15 - 0.042 * i, -0.192], 0.012);
      b.chip(a, -0.29 - 0.037 * i, 1.136 - 0.042 * i, -0.192, 0.02, 0.061, 0.022, [0, 0, 0.47]);
    }
  }
  if (back === "tail") {
    b.cord(
      d.hair_color,
      [
        [0, 0.44, -0.079],
        [-0.174, 0.299, -0.21],
        [-0.326, 0.391, -0.166],
        [-0.39, 0.622, -0.13]
      ],
      0.048
    );
    b.seed(a, -0.39, 0.622, -0.13, 0.052, 0.09, 0.052);
  }
  tool(b, hand, c, a);
}
function tool(b, hand, c, a) {
  const x = 0.301,
    z = 0.222;
  if (hand === "none") return;
  if (hand === "shield") {
    shield(b, 0.244, 0.648, 0.24, c, a);
    return;
  }
  if (hand === "bow") {
    const foot = [0.11, 0.196, 0.309],
      tip = [0.124, 1.236, 0.314];
    b.cord(
      oak,
      [
        foot,
        [0.226, 0.254, 0.293],
        [0.304, 0.427, 0.258],
        [0.31, 0.637, 0.249],
        [0.337, 0.983, 0.251],
        [0.244, 1.17, 0.289],
        tip
      ],
      0.025,
      23
    );
    b.beam(thread, foot, tip, 0.007);
    for (const s of sides) b.ring(cord, 0.313, 0.65 + 0.093 * s, 0.25, 0.029, 0.012);
    return;
  }
  if (hand === "book") {
    b.box(thread, 0.24, 0.698, 0.25, 0.219, 0.268, 0.065, [0, 0.24, 0.24]);
    for (const i of [-1, 1])
      b.box(boot, 0.24 + i * 0.008, 0.698, 0.25 + i * 0.042, 0.228, 0.282, 0.018, [0, 0.24, 0.24]);
    b.chip(brass, 0.245, 0.7, 0.308, 0.038, 0.058, 0.011, [0, 0, 0.24]);
    return;
  }
  if (hand === "lute") {
    b.seed(oak, 0.219, 0.526, 0.242, 0.155, 0.209, 0.081, [0, 0, -0.334]);
    b.seed(0xe4b970, 0.225, 0.521, 0.264, 0.14, 0.192, 0.07, [0, 0, -0.334]);
    b.beam(boot, [0.251, 0.574, 0.271], [0.395, 1.075, 0.209], 0.041, 0.033);
    b.seed(0x39211b, 0.243, 0.568, 0.336, 0.043, 0.045, 0.009);
    for (const s of sides)
      b.beam(thread, [0.197 + s * 0.012, 0.403, 0.34], [0.39 + s * 0.012, 1.072, 0.246], 0.004);
    for (let i = 0; i < 3; i++)
      b.box(brass, 0.38 + i * 0.011, 0.991 + i * 0.031, 0.225, 0.115, 0.016, 0.018, [0, 0, -0.29]);
    return;
  }
  if (hand === "lantern") {
    b.ring(boot, x, 0.569, z, 0.065, 0.012, [0, 0, 0]);
    b.drum(0xffc054, x, 0.422, z, 0.079, 0.153, 0.079, 6);
    for (let i = 0; i < 4; i++)
      b.drum(boot, x + 0.074 * sin(i * 1.57), 0.418, z + 0.074 * cos(i * 1.57), 0.011, 0.168);
    b.drum(brass, x, 0.522, z, 0.106, 0.064, 0.043, 8);
    b.drum(brass, x, 0.338, z, 0.09, 0.024);
    return;
  }
  if (hand === "sword" || hand === "daggers") {
    for (const s of hand === "sword" ? [1] : [-1, 1]) {
      const px = x * s,
        pz = s > 0 ? z : 0.168,
        height = hand === "sword" ? 0.57 : 0.229;
      b.drum(boot, px, 0.636, pz, 0.026, 0.26);
      b.seed(brass, px, 0.507, pz, 0.039, 0.037, 0.039);
      b.box(brass, px, 0.756, pz, 0.186, 0.036, 0.048);
      turn(
        b,
        metal,
        [
          [0.77, 0.044, 0.023, px, pz],
          [0.77 + 0.78 * height, 0.034, 0.023, px, pz],
          [0.77 + height, 0.002, 0.003, px, pz]
        ],
        0,
        4
      );
    }
    return;
  }
  const y = hand === "wand" ? 1.07 : hand === "spear" ? 1.464 : hand === "staff" ? 1.318 : 1.034;
  b.beam(
    oak,
    [x, hand === "wand" ? 0.55 : 0.115, z],
    [x + 0.026, y, z],
    0.026,
    hand === "wand" ? 0.009 : 0.029
  );
  wrap(b, x + 0.023, y - 0.061, z, 0.029);
  if (hand === "hammer") b.box(metal, 0.325, y, z, 0.265, 0.133, 0.132, [0, 0.36, 0]);
  if (hand === "axe") {
    b.box(0x6d7167, 0.341, y, z, 0.129, 0.114, 0.06);
    b.chip(metal, 0.397, y, z - 0.006, 0.088, 0.166, 0.05, [0, 0, -0.09]);
  }
  if (hand === "spear") b.chip(metal, 0.327, y + 0.074, z, 0.054, 0.145, 0.04);
  if (hand === "staff") {
    b.cord(
      oak,
      [
        [0.323, y - 0.16, z],
        [0.377, y + 0.013, z],
        [0.321, y + 0.136, z],
        [0.257, y + 0.096, z]
      ],
      0.023
    );
    b.seed(a, 0.313, y + 0.048, z, 0.05, 0.058, 0.055);
  }
}

function head(b, d) {
  const { head: kind, cloth: c, accent: a, hat, hair, detail, timber: w, hair_color: h } = d;
  const isHood = hat === "hood";
  if (isHood)
    turn(
      b,
      c,
      [
        [0.87, 0.23, 0.157, 0, -0.08],
        [1.09, 0.269, 0.211, 0, -0.048],
        [1.305, 0.236, 0.192, -0.014, -0.047],
        [1.41, 0.138, 0.14, -0.051, -0.079],
        [1.448, 0.044, 0.09, -0.09, -0.104]
      ],
      0.042
    );
  // A turned bead, with an unpainted face.
  turn(
    b,
    w,
    [
      [0.943, 0.099, 0.098, 0, 0.024],
      [0.983, 0.171, 0.172, 0, 0.03],
      [1.142, 0.22, 0.209, 0, 0.019],
      [1.27, 0.211, 0.17, 0, 0.01],
      [1.341, 0.14, 0.132],
      [1.367, 0.078, 0.073]
    ],
    0,
    14
  );
  if (isHood) {
    const hood = [
      [-0.157, 0.917, 0.108],
      [-0.219, 1.064, 0.132],
      [-0.201, 1.271, 0.144],
      [-0.074, 1.369, 0.16],
      [0.096, 1.343, 0.176],
      [0.21, 1.244, 0.143],
      [0.211, 1.031, 0.126],
      [0.114, 0.903, 0.119]
    ];
    b.cord(c, hood, 0.051, 25);
    b.cord(
      a,
      hood.map(([x, y, z]) => [x, y, z + 0.045]),
      0.012,
      25
    );
  } else if (hair !== "bare") {
    b.seed(h, 0, 1.243, -0.065, 0.233, 0.154, 0.201);
    b.seed(h, -0.087, 1.289, 0.108, 0.154, 0.055, 0.091, [0.07, 0.13, 0.376]);
    b.seed(shade(h, 0.83), 0.124, 1.29, 0.116, 0.122, 0.048, 0.077, [0.12, 0, -0.42]);
    if (hair === "bun") {
      b.seed(h, 0.024, 1.381, -0.135, 0.121, 0.133, 0.123);
      b.ring(a, 0.024, 1.332, -0.135, 0.115, 0.016, [1.72, 0.1, 0]);
    }
    if (hair === "crest") {
      for (let i = 0; i < 6; i++)
        b.chip(h, 0, 1.405 - 0.015 * i, 0.113 - i * 0.059, 0.06, 0.139, 0.076, [-0.14 * i, 0, 0]);
    }
    if (hair === "bob" || hair === "mane") {
      for (let i = -4; i <= 4; i++) {
        const t = i * 0.46;
        b.seed(
          i % 2 ? h : shade(h, 0.83),
          0.208 * sin(t),
          hair === "mane" ? 1.04 : 1.139,
          -0.173 * cos(t),
          0.063,
          hair === "mane" ? 0.296 : 0.174,
          0.076,
          [-0.093, 0, 0.12 * sin(t)]
        );
      }
    }
  }
  if (hair === "braid" || hair === "braids") {
    for (const s of hair === "braid" ? [-1] : sides) {
      for (let i = 0; i < 12; i++) {
        const u = i / 11;
        b.seed(
          i % 2 ? h : shade(h, 0.79),
          s * (0.193 + 0.036 * sin(PI * u) + (i % 2 ? 0.014 : -0.014)),
          1.221 - 0.486 * u,
          0.052 + 0.16 * u,
          0.048 - 0.014 * u,
          0.069 - 0.021 * u,
          0.051,
          [-0.35, 0, i % 2 ? -0.49 : 0.49]
        );
      }
      wrap(b, 0.195 * s, 0.724, 0.218, 0.033);
      b.chip(h, 0.195 * s, 0.682, 0.217, 0.048, 0.065, 0.039);
    }
  }
  for (const s of sides) {
    if (kind === "elf" || kind === "tusks") {
      b.chip(w, 0.232 * s, 1.147, 0, 0.069, 0.154, 0.043, [0, 0, -s * 0.984]);
      if (s === -1) b.ring(brass, -0.254, 1.093, 0.012, 0.033, 0.01, [0, 0, 0], 12);
    }
    if (kind === "horns" || kind === "dragon") {
      const points = [
        [s * 0.164, 1.243, 0],
        [s * 0.276, 1.347, -0.044],
        [s * 0.316, 1.48, -0.079],
        [s * 0.25, 1.596, -0.091]
      ];
      for (let i = 0; i < 3; i++)
        b.beam(
          i === 1 ? 0x9c6a43 : 0x75452e,
          points[i],
          points[i + 1],
          0.079 - 0.024 * i,
          0.056 - 0.026 * i,
          9
        );
      b.ring(brass, s * 0.307, 1.447, -0.073, 0.043, 0.012, [1.61, 0, -0.186 * s]);
    }
    if (kind === "antlers") {
      b.cord(
        oak,
        [
          [s * 0.113, 1.26, 0],
          [s * 0.284, 1.407, 0.026],
          [s * 0.35, 1.59, 0]
        ],
        0.03
      );
      for (let i = 0; i < 2; i++)
        b.beam(
          oak,
          [s * (0.25 + i * 0.053), 1.378 + i * 0.078, 0],
          [s * (0.194 + i * 0.196), 1.533 + i * 0.063, 0.027],
          0.028,
          0.009
        );
    }
    if (kind === "mouse" || kind === "rabbit") {
      let long = kind === "rabbit",
        y = long ? 1.494 : 1.323,
        z = -0.044;
      b.seed(w, 0.174 * s, y, z, long ? 0.082 : 0.112, long ? 0.283 : 0.124, 0.063, [
        -0.14,
        0,
        -s * (s === 1 ? 0.4 : 0.18)
      ]);
      b.seed(shade(w, 0.57), 0.174 * s, y, z + 0.04, long ? 0.047 : 0.079, long ? 0.21 : 0.082, 0.028, [
        -0.14,
        0,
        -s * (s === 1 ? 0.4 : 0.18)
      ]);
    }
    if (kind === "cat" || kind === "wolf") {
      turn(
        b,
        w,
        [
          [1.242, 0.1, 0.079, s * 0.144, 0],
          [1.336, 0.08, 0.063, s * 0.163, 0],
          [1.49, 0.004, 0.008, s * 0.201, -0.047]
        ],
        0,
        6
      );
      b.chip(shade(w, 0.58), 0.174 * s, 1.35, 0.052, 0.04, 0.084, 0.013, [0, 0, -s * 0.213]);
    }
    if (kind === "tusks") b.beam(thread, [s * 0.116, 1.022, 0.18], [s * 0.131, 1.123, 0.207], 0.037, 0.003);
    if (kind === "frog") {
      b.seed(w, s * 0.14, 1.256, 0.08, 0.109, 0.116, 0.093);
      b.seed(brass, s * 0.14, 1.297, 0.14, 0.069, 0.067, 0.039);
    }
  }
  if (kind === "bird") b.chip(brass, 0, 1.106, 0.227, 0.098, 0.103, 0.124, [0.44, 0, 0]);
  if (["cat", "wolf", "dragon", "mouse", "frog"].includes(kind)) {
    b.seed(w, 0, 1.077, 0.203, kind === "frog" ? 0.225 : 0.128, 0.089, kind === "cat" ? 0.066 : 0.106);
    if (kind !== "frog") b.chip(boot, 0, 1.115, kind === "cat" ? 0.268 : 0.297, 0.036, 0.023, 0.023);
  }
  if (hat === "brim" || hat === "point") {
    b.drum(shade(c, 0.65), 0, 1.297, 0, 0.365, 0.037, 0.357, 23, [0.086, 0, -0.126]);
    const crown = [
      [1.278, 0.244, 0.222],
      [1.387, 0.223, 0.201, -0.018, 0]
    ];
    turn(
      b,
      c,
      crown.concat(
        hat === "point"
          ? [
              [1.582, 0.144, 0.139, -0.05, -0.042],
              [1.671, 0.08, 0.088, -0.131, -0.065],
              [1.651, 0.019, 0.016, -0.277, -0.074]
            ]
          : [[1.46, 0.199, 0.182, -0.034, 0]]
      ),
      0.049
    );
    b.ring(a, -0.008, 1.353, 0, 0.221, 0.026, [1.634, 0, -0.091]);
  } else if (hat === "helm") {
    b.seed(0x788480, 0, 1.259, -0.011, 0.257, 0.199, 0.235);
    b.ring(brass, 0, 1.226, 0, 0.237, 0.026);
    b.box(0x788480, 0, 1.202, 0.226, 0.047, 0.147, 0.044);
  } else if (hat === "turban") {
    for (let i = 0; i < 4; i++)
      b.ring(i === 1 ? a : c, 0, 1.275 + i * 0.044, 0, 0.218 - 0.009 * i, 0.059, [
        1.56,
        0,
        i % 2 ? 0.162 : -0.162
      ]);
  } else if (hat === "crown") {
    b.ring(brass, 0, 1.33, 0, 0.207, 0.03);
    for (let i = 0; i < 7; i++)
      b.chip(
        brass,
        0.196 * sin((tau * i) / 7),
        1.386,
        0.196 * cos((tau * i) / 7),
        0.051,
        i === 0 ? 0.146 : 0.108,
        0.051
      );
  }
  if (detail === "flower") flower(b, -0.183, 1.273, 0.164, a);
  if (detail === "plume") b.chip(a, -0.239, 1.404, 0.013, 0.072, 0.237, 0.055, [0.32, 0, 0.423]);
  if (detail === "beard") {
    for (let i = -3; i <= 3; i++)
      b.chip(
        h,
        i * 0.048,
        1.008 + Math.abs(i) * 0.027,
        0.192 - Math.abs(i) * 0.014,
        0.06,
        0.216 - 0.025 * Math.abs(i),
        0.079,
        [0.266, 0, -0.13 * i]
      );
  } else if (detail === "mask") b.seed(shade(c, 0.46), 0, 1.074, 0.146, 0.218, 0.105, 0.112);
  else if (detail === "glasses" || detail === "patch") {
    if (detail === "patch") {
      b.cord(
        boot,
        [
          [-0.201, 1.21, 0.062],
          [-0.082, 1.147, 0.225],
          [0.082, 1.109, 0.222],
          [0.209, 1.078, 0.054]
        ],
        0.014
      );
      b.seed(boot, -0.081, 1.137, 0.22, 0.069, 0.063, 0.025);
    } else {
      for (const s of sides) b.ring(brass, 0.085 * s, 1.145, 0.223, 0.064, 0.012, [0, 0, 0], 15);
      b.box(brass, 0, 1.158, 0.236, 0.046, 0.013, 0.018);
    }
  }
}

// The first layer is always the same footprint and starts on the contact plane.
export function carveHero(design) {
  const b = new Batch();
  plinth(b);
  const start = b.pos.length;
  body(b, design);
  head(b, design);
  const [width, height] = { small: [0.87, 0.755], tall: [0.93, 1.125], stout: [1.08, 0.88] }[
    design.frame
  ] ?? [1, 1];
  let radius = 0;
  for (let i = start; i < b.pos.length; i += 3) radius = Math.max(radius, Math.hypot(b.pos[i], b.pos[i + 2]));
  const scale = Math.min(width, 0.543 / radius);
  for (let i = start; i < b.pos.length; i += 3) {
    b.pos[i] *= scale;
    b.pos[i + 2] *= scale;
    b.pos[i + 1] = 0.12 + height * (b.pos[i + 1] - 0.12);
    b.normals[i + 1] *= scale / height;
  }
  const mesh = b.mesh({ side: T.DoubleSide });
  // Streaks follow the turned wood and break up the dye on the cloth.
  const grain = mesh.material.onBeforeCompile;
  mesh.material.onBeforeCompile = (shader) => {
    grain(shader);
    shader.fragmentShader = shader.fragmentShader.replace(
      "#include <roughnessmap_fragment>",
      `
      #include <roughnessmap_fragment>
      float grainX = localPoint.x * 139. + localPoint.z * 57. + 2. * sin(localPoint.y * 13. + localPoint.z * 21.);
      float fibre = sin(grainX) * sin(grainX * .43 + localPoint.y * 9.);
      diffuseColor.rgb *= 1. + fibre * .106;
      float r = length(localPoint.xz);
      float y = localPoint.y;
      float contact = 1. - .47*(1.-smoothstep(.07,.38,r))*(1.-smoothstep(.12,.217,y));
      float shade = .24 * exp(-abs(y-.885)*10.) + .3*exp(-abs(y-.44)*11.)*(1.-smoothstep(.16,.27,r));
      diffuseColor.rgb *= contact*(1.-shade);
    `
    );
  };
  return mesh;
}
