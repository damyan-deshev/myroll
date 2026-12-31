import { carveHero } from "../hero.js";
import { carve, journeyRoles } from "../witchlight/carve.js";
import * as T from "three";
import { Batch, bucket, random, tau } from "./craft.js";
import { tree } from "./lake.js";
import { release } from "../scenery.js";

const twig = 0x5d3828,
  hemp = 0xd6ac6c,
  brass = 0xcb963e,
  flax = 0xefe1b9;
const pick = (r, colors) => colors[Math.floor(r() * colors.length)];

function cork(b, r) {
  b.drum(0x39271f, 0, 0.026, 0, 0.47, 0.05, 0.485, 24);
  b.drum(0xad7147, 0, 0.086, 0, 0.48, 0.085, 0.455, 24);
  b.drum(0xc49356, 0, 0.135, 0, 0.46, 0.017, 0.455, 24);
  for (let i = 0; i < 42; i++) {
    const a = r() * tau,
      d = r() * 0.22 + 0.21;
    b.chip(
      i % 2 ? 0x67472d : 0xdec179,
      Math.cos(a) * d,
      0.142,
      Math.sin(a) * d,
      0.009 + r() * 0.02,
      0.008,
      0.015
    );
  }
}
function knot(b, x, y, z, w) {
  for (let i = -1; i <= 1; i++)
    b.ring(i ? hemp : flax, x, y + 0.027 * i, z, w, 0.016, [1.55 + i * 0.13, 0, 0.05], 12);
}
function frog(b, r, h, skin, royal) {
  // A pair of unpainted beads and a single bean. Leave the expression to the table.
  b.seed(skin, 0, h, 0, 0.357, 0.199, 0.265, [0.04, 0, r() * 0.12 - 0.06]);
  b.seed(0xc5ac71, 0, h - 0.065, 0.062, 0.312, 0.126, 0.225);
  for (const x of [-0.203, 0.203]) {
    b.seed(skin, x, h + 0.113, 0.063, 0.12, 0.121, 0.11);
    b.seed(twig, x, h + 0.142, 0.111, 0.084, 0.085, 0.083);
    b.seed(0xcca55f, x, h + 0.156, 0.124, 0.078, 0.079, 0.077);
  }
  if (!royal) return;
  b.ring(royal === "gullop" ? 0x638445 : brass, 0, h + 0.197, -0.04, 0.219, 0.033);
  for (let i = 0; i < 7; i++) {
    const a = (i * tau) / 7,
      x = 0.21 * Math.sin(a),
      z = -0.04 + 0.21 * Math.cos(a);
    if (royal === "gullop") {
      for (let j = 0; j < 5; j++)
        b.seed(
          flax,
          x + 0.045 * Math.cos((j * tau) / 5),
          h + 0.249,
          z + 0.045 * Math.sin((j * tau) / 5),
          0.041,
          0.057,
          0.032
        );
      b.seed(0xfbb339, x, h + 0.29, z, 0.036, 0.035, 0.035);
    } else b.chip(brass, x, h + 0.225, z, 0.061, 0.061 + r() * 0.114, 0.048, [0.25, a, 0]);
  }
}
function court(b, r, role) {
  const skin = pick(r, [0x93a45e, 0x829250, 0x709384, 0xb09d51, 0x588775]);
  if (role === "old-king") {
    const h = 1.36 + r() * 0.75;
    b.beam(twig, [0, 0.13, 0], [0.03, h + 0.17, 0], 0.081, 0.04);
    knot(b, 0, 0.27, 0, 0.078);
    knot(b, 0.02, h - 0.24, 0, 0.062);
    b.beam(twig, [0, 0.19, 0], [-0.13, 0.53, 0.025], 0.045, 0.012);
    frog(b, r, h, skin, role);
    return;
  }
  const seated = ["gullop", "courtier", "harpist"].includes(role);
  const cloth =
    role === "knight"
      ? 0x266264
      : role === "gullop"
        ? 0x962c37
        : role === "ickrind"
          ? 0x824626
          : pick(r, [0xcb7360, 0x758cb4, 0xc09841, 0x914f77, 0x669381]);
  if (seated) b.seed(0x713945, 0, 0.192, -0.02, 0.428, 0.108, 0.384);
  const y = seated ? 0.238 : 0.373;
  for (let s of [-1, 1]) {
    b.seed(skin, 0.232 * s, seated ? 0.322 : 0.19, 0.08, 0.113, 0.055, 0.195, [0, s * 0.38, 0]);
    b.beam(twig, [0.214 * s, 0.192, 0.03], [s * 0.14, 0.49, 0], 0.05);
    b.seed(skin, 0.236 * s, y + 0.076, 0.023, 0.099, 0.176, 0.121, [0.33, 0, s * 0.5]);
    b.beam(twig, [s * 0.204, y + 0.27, 0], [s * 0.31, y + 0.115, 0.21], 0.046);
    knot(b, 0.297 * s, y + 0.145, 0.193, 0.047);
  }
  b.drum(cloth, 0, y + 0.151, 0, 0.292, 0.399, 0.164, 9);
  b.seed(cloth, 0, y + 0.135, 0, 0.288, 0.237, 0.263);
  knot(b, 0, y + 0.35, 0, 0.19);
  const h = y + 0.558;
  frog(b, r, h, skin, role === "gullop" ? role : null);
  if (role === "knight") {
    b.beam(twig, [0.335, 0.15, 0.25], [0.372, 1.48, 0.21], 0.026);
    b.chip(0xc7bc97, 0.372, 1.54, 0.21, 0.066, 0.19, 0.046);
    b.seed(0x234d4e, -0.242, 0.532, 0.286, 0.19, 0.236, 0.065);
    b.ring(brass, -0.242, 0.561, 0.337, 0.15, 0.014, [0, 0, 0]);
    b.chip(brass, -0.242, 0.566, 0.352, 0.057, 0.083, 0.025);
    b.drum(0x6a6255, 0, h + 0.19, -0.04, 0.234, 0.144, 0.105);
    b.chip(0xae3824, 0.04, h + 0.327, -0.119, 0.046, 0.169, 0.079, [0.61, 0, 0]);
  } else if (role === "gullop") {
    for (const s of [-1, 1]) {
      b.box(0x542619, 0.155 * s, 0.445, 0.323, 0.32, 0.052, 0.242, [0.47, 0, 0.23 * s]);
      b.box(flax, 0.151 * s, 0.476, 0.335, 0.288, 0.045, 0.211, [0.47, 0, 0.23 * s]);
    }
  } else if (role === "ickrind") {
    b.box(0xb37238, 0, 0.515, 0.257, 0.293, 0.276, 0.046);
    bucket(b, 0.26, 0.216, 0.272, 0.289, true);
  } else if (role === "harpist") {
    b.cord(
      0xd19a46,
      [
        [-0.217, 0.343, 0.337],
        [0.24, 0.961, 0.377],
        [0.26, 0.354, 0.339],
        [-0.217, 0.343, 0.337]
      ],
      0.034
    );
    for (let i = 0; i < 6; i++)
      b.beam(flax, [i * 0.058 - 0.112, 0.344, 0.35], [i * 0.058 - 0.112, 0.475 + 0.077 * i, 0.36], 0.007);
  } else {
    b.seed(cloth, 0.064, h + 0.195, -0.04, 0.221, 0.073, 0.182, [0, 0, 0.18]);
    b.chip(hemp, 0.18, h + 0.287, -0.061, 0.055, 0.144, 0.045, [0, 0, -0.55]);
    b.seed(0xb58947, 0, 0.395, 0.33, 0.23, 0.041, 0.141);
    for (let i = -1; i <= 1; i++) b.seed(twig, 0.1 * i, 0.446, 0.306 + r() * 0.055, 0.034, 0.027, 0.049);
  }
}
function snoodle(b) {
  b.seed(0x678550, 0, 0.315, 0, 0.213, 0.141, 0.403);
  b.cord(
    0x607b45,
    [
      [0, 0.289, -0.197],
      [0.158, 0.23, -0.436],
      [0.391, 0.225, -0.16]
    ],
    0.066
  );
  b.seed(0x87a65b, 0, 0.428, 0.233, 0.237, 0.148, 0.194);
  b.seed(0xd6bc7e, 0, 0.352, 0.431, 0.164, 0.063, 0.261);
  b.seed(0x7f9b4a, 0, 0.416, 0.43, 0.185, 0.066, 0.261);
  for (const s of [-1, 1]) {
    b.seed(brass, s * 0.119, 0.542, 0.284, 0.062, 0.065, 0.058);
    for (const z of [-0.19, 0.166]) b.chip(0x779050, s * 0.223, 0.191, z, 0.126, 0.059, 0.084);
    for (let i = 0; i < 3; i++) b.chip(flax, s * 0.146, 0.38, 0.453 + i * 0.061, 0.018, 0.036, 0.019);
  }
  for (let i = 0; i < 6; i++) b.chip(0x405e36, 0, 0.444, -0.349 + i * 0.088, 0.047, 0.061, 0.064);
}

const lakeRoles = ["mender", "toad", "boulder", "merrow", "merchant", "sentry", "barkless", "sprite", "elf"];
function lakePiece(b, r, role) {
  if (role === "boulder") b.chip(0x75796a, 0, 0.204, 0, 0.64, 0.34, 0.64);
  else if (role === "barkless") {
    tree(b, r, 0, 0, 7.56, true);
    b.beam(0x8a7863, [0, 3.8, 0], [-1.5, 5.8, -1.5], 0.32, 0.081);
    for (let i = 0; i < 4; i++)
      b.seed(0x38281c, 0.2 + Math.sin(i) * 0.56, 1.96 + i * 0.49, 0.57, 0.147, 0.206, 0.091);
  } else if (role === "toad") {
    frog(b, r, 0.39, 0x597545, false);
    for (const s of [-1, 1]) b.seed(0x719348, 0.29 * s, 0.26, -0.088, 0.154, 0.133, 0.226);
  } else if (role === "sentry" || role === "mender") {
    court(b, r, "courtier");
    b.beam(twig, [0.41, 0.148, 0], [0.41, 1.26, 0], 0.024);
    if (role === "sentry") b.chip(0xb4bdaf, 0.41, 1.32, 0, 0.095, 0.21, 0.076);
    else b.ring(flax, 0.41, 1.19, 0, 0.066, 0.015, [0, 0, 0]);
  } else {
    const tone =
      role === "merchant" ? 0x413041 : role === "elf" ? 0x82b4ba : role === "sprite" ? 0xbac876 : 0x3e7367;
    b.drum(tone, 0, 0.43, 0, 0.32, 0.56, 0.14);
    b.seed(tone, 0, 0.78, 0, 0.206, 0.237, 0.18);
    if (role === "sprite")
      for (const s of [-1, 1]) b.seed(flax, 0.32 * s, 0.64, -0.1, 0.143, 0.4, 0.059, [0, 0, -s * 0.59]);
    if (role === "merchant") b.drum(0x382638, 0, 0.99, -0.045, 0.324, 0.36, 0.034);
    if (role === "elf")
      for (const s of [0, 0.068]) b.beam(flax, [s, 0.76, 0.16], [s + 0.28, 0.5, 0.46], 0.028);
    if (role === "merrow")
      for (const s of [-1, 0, 1]) b.beam(hemp, [0.29, 0.21, 0], [0.29 + s * 0.115, 1.35, 0], 0.019);
  }
}
const houseRoles = [
  "hat",
  "ooze",
  "pad",
  "flies",
  "wasps",
  "dragon",
  "frogs",
  "bavlorna",
  "charm",
  "lornling",
  "fallen",
  "gloam",
  "bird",
  "chef",
  "vulture",
  "satyr",
  "campestri",
  "wisp",
  "twig",
  "shadow",
  "mannequin",
  "skull"
];
function housePiece(b, r, role) {
  const trim = 0x39251f,
    oak = 0x996140,
    dark = 0x2d2330,
    green = 0x778944,
    chalk = 0xd4c59b,
    red = 0xac3825;
  if (role === "fallen") {
    // At the statue's feet. A single loose string on a crumpled coat.
    b.seed(0x71404e, -0.126, 0.224, 0.031, 0.297, 0.132, 0.197, [0.21, 0.09, -0.08]);
    b.seed(green, 0.158, 0.295, -0.045, 0.211, 0.161, 0.241, [0, -0.4, -0.4]);
    b.seed(0xbdaa69, 0.202, 0.273, 0.087, 0.155, 0.09, 0.134);
    for (const s of [-1, 1]) {
      b.seed(green, 0.175 + s * 0.111, 0.387 - s * 0.046, 0.068, 0.064, 0.042, 0.071);
      b.beam(
        trim,
        [0.14 + s * 0.111, 0.39 - s * 0.046, 0.13],
        [0.21 + s * 0.111, 0.372 - s * 0.046, 0.129],
        0.009
      );
      b.cord(
        0x9a975a,
        [
          [0, 0.227, s * 0.123],
          [-0.133, 0.19, s * 0.26],
          [-0.025, 0.165, s * 0.361]
        ],
        0.041
      );
    }
    b.cord(
      hemp,
      [
        [-0.063, 0.338, 0.113],
        [-0.236, 0.259, 0.198],
        [-0.298, 0.168, 0.286]
      ],
      0.014
    );
  } else if (role === "bavlorna" || role === "lornling") {
    b.drum(0x71404e, 0, 0.343, 0, 0.442, 0.409, 0.272);
    b.seed(0x664854, 0, 0.575, 0, 0.387, 0.324, 0.27);
    frog(b, r, 0.846, green, false);
    for (const s of [-1, 1]) {
      b.seed(0x9a975a, s * 0.271, 0.377, 0.216, 0.121, 0.137, 0.177);
      b.beam(hemp, [s * 0.233, 0.579, 0.241], [s * 0.153, 0.284, 0.319], 0.018);
    }
    for (let j = 0; j < 4; j++)
      b.chip(hemp, -0.134 + j * 0.048, 0.845 - j * 0.011, 0.262, 0.015, 0.037, 0.023);
    if (role === "bavlorna") {
      b.ring(brass, -0.282, 0.599, 0.313, 0.057, 0.018, [0, 0, 0]);
      b.beam(brass, [-0.28, 0.564, 0.319], [-0.268, 0.376, 0.348], 0.019);
      b.box(brass, -0.233, 0.392, 0.348, 0.09, 0.04, 0.027);
    }
  } else if (role === "hat") {
    b.drum(dark, 0, 0.246, 0, 0.417, 0.093);
    b.drum(dark, 0, 0.565, 0, 0.283, 0.616, 0.055);
    b.chip(dark, 0.082, 0.909, 0, 0.065, 0.185, 0.06, [0, 0, -0.83]);
    knot(b, 0, 0.372, 0, 0.262);
  } else if (role === "ooze") {
    b.drum(0x709a83, 0, 0.576, 0, 0.481, 0.836, 0.471, 14);
    for (let i = 0; i < 17; i++)
      b.seed(0xaccaaa, Math.sin(i) * 0.461, 0.21 + r() * 0.73, Math.cos(i) * 0.46, 0.036, 0.048, 0.036);
  } else if (role === "flies" || role === "wasps") {
    for (let i = 0; i < 11; i++) {
      const x = 0.3 * Math.sin(i),
        z = 0.276 * Math.cos(i),
        h = 0.322 + r() * 0.671;
      b.beam(twig, [0, 0.15, 0], [x, h, z], 0.007);
      b.seed(dark, x, h, z, 0.078, 0.073, 0.131);
      if (role === "wasps") b.ring(brass, x, h, z, 0.078, 0.027, [0, 0, 0]);
      for (const s of [-1, 1])
        b.seed(flax, x + 0.08 * s, h + 0.075, z, 0.089, 0.036, 0.096, [0, 0.58, s * 0.54]);
    }
  } else if (role === "pad" || role === "frogs") {
    for (let j = 0; j < 10; j++)
      b.chip(green, 0.256 * Math.sin(j * 0.558), 0.183, 0.256 * Math.cos(j * 0.558), 0.148, 0.039, 0.249, [
        0,
        j * 0.558,
        0
      ]);
    if (role === "frogs")
      for (let j = 0; j < 4; j++) {
        const x = 0.19 * Math.sin(j * 1.65),
          z = 0.19 * Math.cos(j * 1.65);
        b.seed(0x5c732e, x, 0.329, z, 0.144, 0.123, 0.149);
        for (const s of [-1, 1]) b.seed(brass, x + s * 0.07, 0.431, z + 0.064, 0.044, 0.052, 0.045);
      }
  } else if (role === "twig") {
    b.drum(0xa34b2c, 0, 0.332, 0, 0.211, 0.37, 0.31);
    b.ring(0xe19354, 0, 0.514, 0, 0.308, 0.038);
    for (let i = 0; i < 5; i++) {
      const x = 0.31 * Math.sin(i),
        z = 0.276 * Math.cos(i);
      b.cord(
        twig,
        [
          [0, 0.451, 0],
          [x * 0.69, 0.755, z * 0.61],
          [x, 0.917 + r() * 0.293, z]
        ],
        0.031
      );
      b.beam(twig, [x * 0.69, 0.755, z * 0.61], [x + 0.132, 0.922, z + 0.066], 0.021, 0.009);
    }
  } else if (role === "wisp") {
    b.cord(
      0x699693,
      [
        [0, 0.151, 0],
        [0.112, 0.483, -0.156],
        [0, 0.91, 0]
      ],
      0.042
    );
    b.seed(0x92efe1, 0, 1.003, 0, 0.266, 0.272, 0.256);
    b.chip(0xe0ffcd, 0.071, 1.263, 0, 0.123, 0.261, 0.143, [0, 0, -0.35]);
  } else if (role === "campestri") {
    b.drum(chalk, 0, 0.394, 0, 0.18, 0.548, 0.132);
    b.seed(red, 0, 0.684, 0, 0.411, 0.235, 0.42);
    for (let j = 0; j < 7; j++)
      b.seed(flax, 0.27 * Math.sin(j), 0.863, 0.268 * Math.cos(j), 0.042, 0.042, 0.042);
  } else if (role === "gloam") {
    b.seed(0x757260, 0, 0.395, 0, 0.207, 0.273, 0.273);
    b.seed(0xcab980, 0, 0.675, 0.132, 0.247, 0.194, 0.211);
    for (const s of [-1, 1]) b.chip(twig, s * 0.163, 0.866, 0.119, 0.101, 0.163, 0.093, [0, 0, -s * 0.286]);
    b.cord(
      0x71694b,
      [
        [0, 0.28, -0.163],
        [0.303, 0.288, -0.263],
        [0.363, 0.566, -0.186],
        [0.279, 0.742, -0.219]
      ],
      0.046
    );
    for (let i = 0; i < 5; i++) b.box(flax, 0, 0.316 + i * 0.07, 0.273, 0.104, 0.023, 0.025, [0, 0, 0.28]);
  } else if (["bird", "vulture", "dragon"].includes(role)) {
    const v = role === "vulture",
      d = role === "dragon",
      color = v ? 0x513932 : d ? 0x699aa3 : pick(r, [0x64828d, 0x964727, 0x699358]);
    b.seed(color, 0, 0.471, 0, 0.228, 0.329, 0.297);
    b.cord(
      v ? 0xb68568 : color,
      [
        [0, 0.591, 0.055],
        [0, 0.965, 0.134],
        [0, 0.984, 0.266]
      ],
      0.081
    );
    b.seed(v ? flax : color, 0, 0.978, 0.198, 0.179, 0.171, 0.165);
    b.chip(brass, 0, 0.931, 0.389, 0.072, 0.077, 0.155, [-0.257, 0, 0]);
    for (const s of [-1, 1])
      b.chip(
        d ? 0x9bc7ba : v ? dark : brass,
        s * 0.243,
        d ? 0.73 : 0.525,
        -0.095,
        0.138,
        d ? 0.48 : 0.189,
        0.365,
        [d ? 0.37 : 0.55, 0, -s * 0.39]
      );
    if (d)
      b.cord(
        color,
        [
          [0, 0.281, 0],
          [0, 0.195, -0.342],
          [0.286, 0.19, -0.268],
          [0.397, 0.326, 0.047]
        ],
        0.037
      );
  } else if (role === "skull") {
    b.seed(chalk, 0, 0.434, 0, 0.195, 0.311, 0.148, [0.2, 0, 0]);
    for (const s of [-1, 1]) {
      b.seed(trim, s * 0.11, 0.511, 0.12, 0.064, 0.073, 0.043);
      b.cord(
        hemp,
        [
          [s * 0.113, 0.61, 0],
          [s * 0.334, 0.798, 0],
          [s * 0.437, 1.071, 0],
          [s * 0.37, 1.215, 0]
        ],
        0.035
      );
      for (let j = 0; j < 2; j++)
        b.beam(
          hemp,
          [s * (0.312 + j * 0.08), 0.77 + j * 0.132, 0],
          [s * (0.145 + j * 0.096), 1.004 + j * 0.128, 0],
          0.033,
          0.009
        );
    }
  } else {
    const shadow = role === "shadow",
      hat = shadow || role === "charm",
      skin = shadow ? 0x282133 : hat ? 0xa9a399 : hemp;
    const fabric = hat ? dark : role === "chef" ? flax : role === "satyr" ? 0x886141 : oak;
    b.drum(fabric, 0, 0.474, 0, 0.272, 0.649, 0.164);
    b.seed(skin, 0, 0.935, 0.025, 0.201, 0.226, 0.189);
    for (const s of [-1, 1]) b.beam(fabric, [s * 0.139, 0.71, 0], [s * 0.309, 0.438, 0.181], 0.079);
    if (hat) {
      b.drum(dark, 0, 1.062, 0, 0.448, 0.065);
      b.drum(dark, 0, 1.2, 0, 0.216, 0.246, 0.153);
      b.ring(shadow ? 0x352742 : brass, 0, 1.099, 0, 0.207, 0.027);
      if (shadow) b.drum(0xb46770, 0.24, 0.566, 0.24, 0.13, 0.224);
      else b.drum(flax, 0.276, 0.563, 0.241, 0.069, 0.112, 0.103);
    } else if (role === "satyr") {
      for (const s of [-1, 1])
        b.cord(
          0x4a2f28,
          [
            [s * 0.143, 1, 0],
            [s * 0.24, 1.19, 0],
            [s * 0.186, 1.312, -0.096],
            [s * 0.086, 1.247, -0.14]
          ],
          0.054
        );
      b.chip(twig, 0, 0.763, 0.156, 0.118, 0.15, 0.076);
    } else if (role === "chef") {
      b.drum(red, 0, 1.221, 0, 0.257, 0.41, 0.035);
      b.box(0x73706b, 0.414, 0.741, 0.192, 0.204, 0.295, 0.052);
      b.beam(twig, [0.281, 0.343, 0.18], [0.319, 0.848, 0.18], 0.035);
    } else {
      b.drum(0x747673, 0, 1.076, 0, 0.236, 0.253, 0.152);
      b.ring(brass, 0, 0.957, 0, 0.228, 0.028);
    }
  }
}

export function figurine(kit, scarecrow, unit) {
  return (token) => {
    const role = token.miniature;
    if (
      ![
        ...journeyRoles,
        ...lakeRoles,
        ...houseRoles,
        "hero",
        "clapperclaw",
        "snoodle",
        "ember",
        "gullop",
        "ickrind",
        "old-king",
        "harpist",
        "courtier",
        "knight"
      ].includes(role)
    )
      return kit.create(token);
    const piece = new T.Group(),
      r = random(token.id);
    let animate;
    if (role === "hero" && token.carving) {
      piece.add(carveHero(token.carving));
    } else if (role === "clapperclaw") {
      const doll = scarecrow.clone(true);
      doll.scale.setScalar(1 / 0.0228);
      doll.traverse((m) => {
        if (m.isMesh) {
          m.castShadow = m.receiveShadow = true;
          m.material = m.material.clone();
        }
      });
      piece.add(doll);
    } else {
      const b = new Batch();
      cork(b, r);
      if (journeyRoles.includes(role)) carve(b, r, role, token.style.color);
      else if (houseRoles.includes(role)) housePiece(b, r, role);
      else if (lakeRoles.includes(role)) lakePiece(b, r, role);
      else if (role === "snoodle") snoodle(b);
      else if (role === "ember") {
        const glow = new Batch();
        for (let i = 0; i < 8; i++) {
          const a = (i * tau) / 8,
            x = Math.sin(a) * 0.247,
            z = Math.cos(a) * 0.247;
          b.chip(i % 2 ? 0x422523 : 0x26171b, x, 0.35, z, 0.182, 0.194 + r() * 0.24, 0.171, [0, a, 0.185]);
          glow.chip(0xff9a22, x * 0.86, 0.367, z * 0.86, 0.126, 0.231 + r() * 0.249, 0.116, [
            0,
            a + 0.3,
            0.55
          ]);
        }
        glow.seed(0xffb03a, 0, 0.388, 0, 0.328, 0.315, 0.325);
        const fire = glow.mesh({ emissive: 0xff3603 }),
          phase = r() * tau,
          freq = r() * 2.2 + 3.1;
        piece.add(fire);
        animate = (t) => {
          fire.material.emissiveIntensity =
            1.88 + 1.12 * Math.sin(phase + t * freq) + 0.38 * Math.cos(3 * t * freq + phase);
        };
      } else court(b, r, role);
      piece.add(b.mesh());
    }
    piece.scale.setScalar(Math.min(token.width, token.height) / unit);
    if (token.style.opacity < 1)
      piece.traverse((m) => {
        if (m.isMesh) {
          m.material.transparent = true;
          m.material.opacity *= token.style.opacity;
          if (!token.style.opacity) m.visible = false;
        }
      });
    return {
      piece,
      animate,
      dispose() {
        if (role === "clapperclaw")
          piece.traverse((m) => {
            if (m.isMesh) m.material.dispose();
          });
        else release(piece);
      }
    };
  };
}
