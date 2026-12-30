import * as T from "three";
import { Batch, bucket, random, tau } from "./craft.js";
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

export function figurine(kit, scarecrow, unit) {
  return (token) => {
    const role = token.miniature;
    if (
      ![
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
    if (role === "clapperclaw") {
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
      if (role === "snoodle") snoodle(b);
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
