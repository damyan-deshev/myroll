export const journeyRoles = [
  "elder",
  "mouse",
  "ape",
  "bard",
  "can",
  "cat",
  "child",
  "flower",
  "goblin",
  "guard",
  "hag",
  "hand",
  "harengon",
  "horse",
  "light",
  "lion",
  "mask",
  "mime",
  "miner",
  "owl",
  "queen",
  "seer",
  "siren",
  "snail",
  "snake",
  "soldier",
  "stag",
  "swan",
  "treefolk",
  "unicorn",
  "watch",
  "witch",
  "wyrm"
];
const oak = 0x875338,
  soot = 0x382831,
  twine = 0xd6ac6c,
  wire = 0xb48447,
  milk = 0xe6d6ba;
export function carve(b, r, role, color) {
  const paint = color ?? 0x92745f;
  const peg = (x, y, z, rad, h, c = oak) => b.drum(c, x, y, z, rad, h, rad * 0.83, 8);
  if (role === "elder") {
    // Folded charcoal felt, a pewter clasp and a knobbly walking stick.
    const felt = 0x343043,
      collar = 0x221f2a,
      wood = 0xc98d5d;
    for (const s of [-1, 1]) {
      peg(0.095 * s, 0.265, -0.018, 0.071, 0.26, 0x512e31);
      b.seed(0x563034, s * 0.104, 0.173, 0.024, 0.075, 0.061, 0.123);
    }
    b.drum(felt, 0, 0.616, 0, 0.288, 0.596, 0.192, 11, [0.105, 0, 0]);
    b.seed(felt, 0, 0.897, -0.021, 0.239, 0.2, 0.207);
    b.ring(collar, 0, 0.925, 0.058, 0.191, 0.064, [1.18, 0, 0]);
    b.seed(wood, 0, 1.08, 0.136, 0.164, 0.186, 0.157, [0.21, 0, 0]);
    b.seed(milk, 0, 1.201, 0.067, 0.175, 0.094, 0.156);
    for (const s of [-1, 1]) {
      b.seed(milk, s * 0.138, 1.134, 0.057, 0.058, 0.115, 0.098);
      b.beam(collar, [s * 0.165, 0.94, 0.06], [0, 0.792, 0.221], 0.041);
      b.beam(felt, [s * 0.18, 0.869, 0.008], [s * 0.282, 0.617, s < 0 ? 0.248 : -0.081], 0.093, 0.076);
    }
    b.chip(0xccbfa9, 0, 0.786, 0.222, 0.052, 0.059, 0.03);
    b.beam(soot, [-0.347, 0.125, 0.273], [-0.293, 0.63, 0.235], 0.027);
    for (let i = 0; i < 3; i++)
      b.seed(soot, -0.339 + i * 0.017, 0.205 + 0.164 * i, 0.266 - 0.012 * i, 0.041, 0.046, 0.039);
    b.seed(wood, -0.285, 0.647, 0.25, 0.079, 0.065, 0.074);
    return;
  }
  if (role === "mouse") {
    // Two felt ears on an acorn, tail made of waxed thread.
    const fur = 0x937360;
    b.seed(fur, 0, 0.341, -0.066, 0.181, 0.22, 0.255);
    b.seed(0xb28c69, 0, 0.467, 0.116, 0.147, 0.152, 0.162);
    for (const s of [-1, 1]) {
      b.seed(fur, s * 0.129, 0.587, 0.068, 0.104, 0.116, 0.055, [0, s * 0.26, 0]);
      b.seed(0xd99783, s * 0.137, 0.589, 0.109, 0.068, 0.077, 0.022, [0, s * 0.26, 0]);
      b.seed(oak, s * 0.094, 0.198, 0.151, 0.062, 0.047, 0.097);
    }
    b.seed(soot, 0, 0.423, 0.271, 0.034, 0.029, 0.035);
    b.cord(
      0xb6856c,
      [
        [0, 0.31, -0.224],
        [0.062, 0.193, -0.321],
        [0.259, 0.154, -0.254],
        [0.313, 0.161, -0.029],
        [0.248, 0.196, 0.073]
      ],
      0.023
    );
    return;
  }
  if (role === "snail") {
    b.seed(twine, 0, 0.26, 0.01, 0.216, 0.127, 0.477);
    b.seed(oak, 0, 0.537, -0.055, 0.292, 0.307, 0.317);
    b.seed(paint, 0, 0.622, -0.046, 0.309, 0.242, 0.292);
    for (const s of [-1, 1]) {
      b.ring(twine, s * 0.29, 0.599, -0.02, 0.101, 0.027, [0, 1.571, 0]);
      b.beam(soot, [s * 0.04, 0.29, 0.31], [s * 0.108, 0.526, 0.42], 0.025);
      b.seed(soot, s * 0.108, 0.526, 0.42, 0.043, 0.039, 0.037);
    }
    return;
  }
  if (["horse", "cat", "stag", "unicorn", "lion"].includes(role)) {
    b.seed(oak, 0, 0.5, 0, 0.207, 0.173, 0.35);
    for (const s of [-1, 1]) for (const j of [-1, 1]) peg(0.115 * s, 0.32, 0.196 * j, 0.057, 0.342);
    b.seed(role === "unicorn" ? milk : twine, 0, 0.722, 0.21, 0.157, 0.243, 0.139, [0.31, 0, 0]);
    for (const s of [-1, 1]) {
      b.chip(oak, s * 0.128, 0.904, 0.21, 0.068, 0.122, 0.057);
      if (role === "stag") b.beam(wire, [0, 0.82, 0.22], [0.36 * s, 1.22, 0.13], 0.042, 0.02);
      if (role === "cat")
        b.cord(
          soot,
          [
            [0, 0.44, -0.26],
            [s * 0.36, 0.56, -0.39],
            [s * 0.31, 0.91, -0.24]
          ],
          0.031
        );
    }
    if (role === "unicorn") b.drum(wire, 0, 1.095, 0.291, 0.052, 0.39, 0.002, 7, [0.33, 0, 0]);
    if (role === "lion") b.ring(soot, 0, 0.719, 0.206, 0.182, 0.098, [0, 0, 0]);
    return;
  }
  if (["wyrm", "owl", "snake", "swan"].includes(role)) {
    const c = role === "swan" ? milk : role === "wyrm" ? 0x556045 : oak;
    b.seed(c, 0, 0.38, 0, 0.33, 0.239, 0.39);
    b.cord(
      c,
      [
        [0, 0.31, 0.16],
        [0, 0.58, 0.33],
        [0.026, 0.85, 0.16],
        [0, 0.97, 0.33]
      ],
      0.084
    );
    b.chip(wire, 0, 0.96, 0.41, 0.067, 0.041, 0.117);
    if (role === "owl") b.seed(oak, 0, 0.788, 0.094, 0.283, 0.301, 0.238);
    for (const s of [-1, 1]) {
      if (role === "owl") b.ring(twine, s * 0.119, 0.85, 0.318, 0.08, 0.022, [0, 0, 0]);
      if (role !== "snake") b.chip(c, s * 0.32, 0.562, 0, 0.116, 0.346, 0.204, [-0.39, 0, -s * 0.34]);
    }
    return;
  }
  if (role === "can") {
    peg(0, 0.419, 0, 0.27, 0.54, wire);
    b.ring(oak, -0.22, 0.45, 0, 0.16, 0.039, [0, 0, 0]);
    b.beam(wire, [0, 0.47, 0], [0.42, 0.84, 0], 0.091, 0.02);
    return;
  }
  const tall = ["light", "watch", "queen", "seer", "guard", "soldier"].includes(role);
  const y = tall ? 1 : role === "child" ? 0.63 : 0.793;
  const robe =
    {
      queen: milk,
      light: 0x9c4357,
      hag: 0x7f5838,
      watch: soot,
      seer: soot,
      soldier: 0x8c9794,
      mime: 0x755d65,
      harengon: oak,
      siren: 0x46837b
    }[role] ?? paint;
  b.drum(robe, 0, (y + 0.11) / 2, 0, 0.234, y - 0.22, 0.123, 9);
  b.seed(role === "mime" || role === "mask" ? milk : twine, 0, y, 0, 0.189, 0.214, 0.171, [
    0,
    0,
    0.18 * (r() - 0.5)
  ]);
  for (const s of [-1, 1]) {
    b.beam(oak, [s * 0.12, y - 0.2, 0], [s * 0.251, y - 0.376, 0.119], 0.065, 0.047);
    if (["goblin", "harengon"].includes(role))
      b.chip(oak, 0.18 * s, y + 0.089, 0, 0.076, role === "harengon" ? 0.351 : 0.209, 0.045, [
        0,
        0,
        -s * (role === "harengon" ? 0.26 : 1.22)
      ]);
    if (role === "treefolk" || role === "seer")
      b.beam(soot, [s * 0.149, y - 0.25, 0], [s * 0.39, y + 0.37, 0], 0.042, 0.012);
    if (role === "queen" || role === "seer") b.chip(wire, s * 0.127, y + 0.23, 0, 0.069, 0.17, 0.052);
  }
  b.ring(role === "harengon" ? 0x377baf : wire, 0, y - 0.113, 0, 0.158, 0.039);
  if (role === "harengon")
    b.cord(
      0x377baf,
      [
        [0, y - 0.11, -0.14],
        [0.381, y - 0.13, -0.25],
        [0.52, y - 0.24, -0.36]
      ],
      0.052
    );
  if (["watch", "light", "soldier", "guard"].includes(role)) {
    peg(0, y + 0.142, 0, 0.26, 0.034, soot);
    peg(0, y + 0.28, 0, 0.172, 0.252, robe);
    b.beam(wire, [0.291, 0.159, 0.082], [0.291, y + 0.25, 0.074], 0.029);
    if (role === "light") b.chip(0x348e89, 0.171, y + 0.41, 0, 0.069, 0.239, 0.031, [0, 0, -0.52]);
  } else if (["hag", "witch", "bard"].includes(role)) {
    b.drum(soot, 0, y + 0.287, 0, 0.286, 0.376, 0, 8, [0, 0, 0.27]);
    if (role === "hag")
      for (const s of [-1, 1]) b.ring(wire, 0.101 * s, y + 0.081, -0.23, 0.103, 0.026, [0, 0, 0]);
  } else if (role === "flower")
    for (let i = 0; i < 13; i++) b.chip(0xe4b249, sin(i) * 0.212, y + cos(i) * 0.21, 0, 0.083, 0.086, 0.07);
}
const { sin, cos } = Math;
