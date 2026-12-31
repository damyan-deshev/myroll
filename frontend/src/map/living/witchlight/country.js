import { tau } from "../downfall/craft.js";
const { sin, cos, PI } = Math;
const brass = 0xcb903e,
  wood = 0x613d2d,
  dark = 0x392937,
  bone = 0xe6cc9a,
  slate = 0x5c6279;
export function oak(b, r, x, y, z, h, leaf = 0x628059, bare = false) {
  b.drum(wood, x, y + h * 0.32, z, 0.145 * h, 0.64 * h, 0.056 * h, 8);
  for (let i = 0; i < 6; i++) {
    const a = i * 2.39,
      l = h * (0.23 + r() * 0.16),
      u = x + sin(a) * l,
      v = z + cos(a) * l,
      w = y + h * (0.48 + r() * 0.34);
    b.beam(wood, [x, y + h * 0.29, z], [u, w, v], h * 0.057, h * 0.021);
    b.beam(wood, [x, y + h * 0.18, z], [u, y, v], h * 0.066, 0.017);
    if (!bare)
      b.chip(i % 2 ? leaf : 0x435f4e, u, w, v, h * 0.281, h * (0.18 + r() * 0.11), h * 0.29, [0, a, 0.15]);
    else b.beam(wood, [u, w, v], [u + 0.27, w + 0.47, v - 0.36], 0.068, 0.011);
  }
  if (!bare) b.chip(leaf, x, y + h * 0.88, z, 0.29 * h, 0.29 * h, 0.29 * h);
}
export function turret(b, x, z, h, color, roof) {
  b.drum(color, x, h / 2, z, h * 0.21, h, h * 0.154, 14);
  for (let i = 0; i < 3; i++) b.ring(brass, x, h * (1 - i * 0.076), z, h * 0.165, 0.048);
  b.drum(roof, x, h * 1.24, z, h * 0.253, h * 0.54, 0.004, 12);
  b.seed(brass, x, h * 1.54, z, 0.098, 0.098, 0.098);
  for (let j = 0; j < 7; j++) {
    const a = (tau * j) / 7;
    b.box(dark, x + sin(a) * h * 0.18, h * 0.66, z + cos(a) * h * 0.18, 0.12, 0.19 * h, 0.063, [0, a, 0]);
  }
}
function hill(b, r, n, x, z, h) {
  for (let j = 0; j < 5; j++)
    b.chip(
      j % 2 ? slate : 0x3e445e,
      x + r() * n - n / 2,
      h * 0.2,
      z + r() * n - n / 2,
      n * 0.52,
      h * (0.45 + r() * 0.37),
      n * 0.48,
      [0.12, r(), 0.18]
    );
}
export function countryside({ b, p, r, motion, bulb, overview, night }) {
  const R = p.r;
  switch (p.prop) {
    case "oak":
    case "tree":
    case "orchard":
    case "seeds":
    case "rose":
    case "garden": {
      const tree = p.prop === "oak",
        rose = p.prop === "rose" || p.prop === "garden";
      if (tree || p.prop === "tree") {
        oak(b, r, 0, 0, -0.8, tree ? 5.8 : 3.34, 0x829444);
        if (tree && !overview) {
          b.drum(wood, 0, 2.1, -0.8, 2, 0.19);
          for (let i = 0; i < 12; i++) b.box(bone, -0.2, 0.17 * i, 1.66 - i * 0.055, 0.58, 0.055, 0.1);
          for (const i of [-1, 1]) {
            b.beam(bone, [i * 0.29 - 0.2, 0, 1.71], [i * 0.29 - 0.2, 2, 1.08], 0.035);
            bulb(i * 1.62, 2.4, 0.15, 0.13);
          }
        }
      } else
        for (let i = 0; i < 8; i++) {
          const a = (tau * i) / 8,
            x = sin(a) * R * 0.77,
            z = cos(a) * R * 0.77;
          if (p.prop === "orchard") oak(b, r, x, 0, z, r() + 1.47, 0x87904a);
          else b.chip(0x466144, x, 0.21, z, 0.74, 0.54, 0.67);
          for (let j = 0; j < 10; j++)
            b.chip(
              rose ? 0xbe3b54 : 0xed9637,
              x + r() - 0.5,
              p.prop === "orchard" ? 1.5 + r() * 0.42 : 0.65 + r() * 0.19,
              z + r() - 0.5,
              0.094,
              0.105,
              0.094
            );
        }
      break;
    }
    case "swamp":
    case "village":
    case "loom":
    case "theatre":
    case "castle": {
      const castle = p.prop === "castle",
        moor = p.prop === "theatre";
      for (let i = 0; i < 9; i++) {
        const a = i * 2.4,
          x = sin(a) * r() * R * 0.72,
          z = cos(a) * r() * R * 0.72,
          h = 1.6 + r() * 2;
        if (castle || moor) turret(b, x, z, h, castle ? bone : slate, castle ? 0x477378 : dark);
        else {
          b.drum(wood, x, h * 0.26, z, 0.18, h * 0.52);
          b.box(0x87674d, x, h * 0.54, z, 1.18, 0.92, 1.08);
          b.drum(p.prop === "loom" ? 0x9d542e : 0x483a37, x, h * 0.54 + 0.88, z, 1.08, 1.12, 0.07, 6);
          bulb(x, h * 0.54, z + 0.56, 0.082);
        }
      }
      break;
    }
    case "cairn": {
      for (let j = 0; j < 4; j++)
        for (let i = 0; i < 13 - j * 3; i++) {
          const a = i * 2.39996,
            u = 1.03 - j * 0.24;
          b.chip(i % 2 ? 0x787268 : 0x9b997d, sin(a) * u, 0.19 + j * 0.32, cos(a) * u, 0.431, 0.289, 0.339, [
            0.16,
            a,
            r() * 0.31
          ]);
        }
      b.chip(0xc8be9f, 0, 1.65, 0, 0.53, 0.73, 0.291);
      break;
    }
    case "viaduct":
    case "roots":
    case "jetty":
    case "stump": {
      if (p.prop === "stump") {
        b.drum(wood, 0, 0.57, -0.6, 2.53, 1.15, 2.18, 13);
        for (let i = 0; i < 7; i++) b.ring(0x392519, 0, 1.149, -0.6, 0.27 * (i + 1), 0.027);
        for (let i = 0; i < 3; i++) b.drum(0x9d5a39, i * 1.44 - 1.42, 1.72, -0.48, 0.93, 1.25, 0, 7);
      } else if (p.prop === "roots") {
        for (let i = -1; i <= 1; i++)
          b.cord(
            wood,
            [
              [i * 0.41 - 0.5, 0.02, 3],
              [i * 0.39, 0.51, -0.1],
              [i * 0.28 + 1, 0.083, -3]
            ],
            0.22
          );
      } else {
        for (let i = -4; i <= 4; i++)
          b.box(p.prop === "jetty" ? wood : 0x88816a, i * 0.85, -0.07, 0, 0.82, 0.16, 2.21, [
            0,
            0,
            r() * 0.03
          ]);
        for (const s of [-1, 1])
          for (let i = -3; i < 5; i += 2) {
            if (i == -1 && s === 1) continue;
            b.drum(0x938469, i, 0.28, s, 0.14, 0.53);
            b.box(0xa1977d, i, 0.58, s, 0.45, 0.12, 0.37);
          }
      }
      break;
    }
    case "tower": {
      const start = b.pos.length;
      turret(b, 0, 0, 4.7, 0xa68c73, 0x487272);
      for (let i = start; i < b.pos.length; i += 3) {
        b.pos[i] += b.pos[i + 1] * 0.29 - 0.8;
        b.pos[i + 2] -= 0.66;
      }
      b.cord(
        wood,
        [
          [-2, 0, 0],
          [-1.11, 2.19, 0],
          [0.73, 5.51, 0]
        ],
        0.097
      );
      for (let i = 0; i < 8; i++)
        b.box(brass, 1.57 + 0.26 * cos((i * PI) / 4), 3.76, 0.25 * sin((i * PI) / 4), 0.036, 0.76, 0.045);
      break;
    }
    case "balloon": {
      b.seed(0x954034, 0.22, 1.45, -0.58, 1.43, 1.71, 1.49, [0, 0, 0.65]);
      b.ring(brass, 0.22, 1.55, -0.58, 1.45, 0.055);
      for (let i = -2; i <= 2; i++)
        b.cord(
          bone,
          [
            [i * 0.41, 2.9, -0.6],
            [i * 0.7, 1.67, 0.76],
            [i * 0.19 - 0.8, 0.36, 1.21]
          ],
          0.018
        );
      b.box(wood, -0.8, 0.36, 1.21, 0.92, 0.72, 0.76);
      break;
    }
    case "keys":
    case "mine":
    case "cave": {
      for (let j = -5; j <= 5; j++) {
        const a = (PI * j) / 10;
        b.chip(
          p.prop === "keys" ? 0x637441 : slate,
          2.31 * sin(a),
          2.44 * cos(a),
          -1,
          0.88,
          0.81 + r(),
          1.44,
          [0, 0, -a]
        );
      }
      b.box(0x211c23, 0, 1.14, -1.34, 3.54, 2.28, 0.32);
      if (p.prop === "keys") {
        for (let i = -3; i <= 3; i++) {
          const y = 1.67 + r() * 0.61;
          b.ring(brass, 0.41 * i, y, 0.45, 0.129, 0.033, [0, 0, 0]);
          b.box(brass, 0.41 * i, y - 0.29, 0.46, 0.046, 0.42, 0.051);
          b.box(brass, 0.41 * i + 0.061, y - 0.46, 0.46, 0.14, 0.066, 0.059);
        }
      } else if (p.prop === "mine") {
        for (let i = -1; i <= 1; i += 2) b.box(wood, i * 1.4, 1, 0.41, 0.19, 2, 0.2);
        b.box(wood, 0, 2, 0.41, 3.41, 0.23, 0.27);
        for (let j = 0; j < 7; j++) b.box(wood, 0, 0.068, 0.37 * j, 1.26, 0.105, 0.18);
        for (const s of [-1, 1]) b.box(slate, s * 0.39, 0.16, 1.1, 0.07, 0.07, 2.83);
      }
      bulb(-1.38, 1.61, 0.58, 0.12);
      break;
    }
    case "reeds":
    case "boat":
    case "pool": {
      b.drum(0x295a62, 0, 0.014, 0, R, 0.026, R, 40);
      for (let i = 0; i < 72; i++) {
        const a = r() * tau,
          x = sin(a) * R * 0.89,
          z = cos(a) * R * 0.89;
        b.beam(i % 2 ? 0xa9a052 : 0x687334, [x, 0, z], [x + 0.11, 0.12 + r() * 0.65, z - 0.16], 0.038, 0.006);
      }
      if (p.prop === "boat")
        for (let j = 0; j < 8; j++) b.box(wood, j * 0.23 - 0.84, 0.12, 0, 0.201, 0.21, 2.71);
      if (p.prop === "pool") for (let i = 1; i < 5; i++) b.ring(0x669a92, 0, 0.024, 0, i * 0.53, 0.013);
      break;
    }
    case "peaks":
    case "stone":
    case "henge":
    case "rod":
    case "beacon": {
      if (p.prop === "peaks") hill(b, r, R, 0, 0, 5);
      else if (p.prop === "rod") {
        b.drum(brass, 0, 2.02, 0, 0.14, 4.04, 0.01);
        for (let i = -2; i <= 2; i++) b.ring(brass, 0, 3.14 + i * 0.19, 0, 0.26, 0.042);
      } else if (p.prop === "beacon") {
        b.drum(slate, 0, 0.64, 0, 1.21, 1.28, 0.7, 8);
        b.drum(wood, 0, 1.53, 0, 0.47, 0.59, 1.03, 9);
        for (let j = 0; j < 6; j++) {
          const a = j * 2.4;
          b.beam(wood, [sin(a), 1.84, cos(a)], [-sin(a), 2.31, -cos(a)], 0.108);
        }
      } else
        for (let i = 0; i < 9; i++) {
          const a = (tau * i) / 9;
          b.chip(slate, sin(a) * R * 0.79, 0.94, cos(a) * R * 0.79, 0.56, 1.38 + r() * 0.53, 0.6, [
            0,
            a,
            0.09
          ]);
          if (i % 3 === 0)
            b.box(0x88838c, sin(a + 0.35) * R * 0.77, 2.21, cos(a + 0.35) * R * 0.77, 0.65 * R, 0.34, 0.62, [
              0,
              a + 0.35,
              0
            ]);
        }
      break;
    }
    case "mushroom":
    case "circle": {
      for (let j = 0; j < 12; j++) {
        const a = (j * tau) / 12,
          h = p.prop === "circle" ? 0.33 + r() * 0.27 : 0.5 + r() * 1.28,
          x = sin(a) * R * 0.82,
          z = cos(a) * R * 0.82;
        b.drum(bone, x, h * 0.4, z, h * 0.135, h * 0.78, h * 0.09);
        b.seed(j % 2 ? 0xb94136 : 0xd08b4c, x, h * 0.82, z, h * 0.48, h * 0.26, h * 0.48);
        bulb(x, h * 1.09, z, 0.035);
      }
      break;
    }
    case "gold":
    case "gems": {
      for (let i = 0; i < 120; i++)
        b.chip(
          p.prop === "gold" ? brass : [0x987ac3, 0x56b5b4, bone][i % 3],
          (r() - 0.5) * R,
          0.45 * r(),
          (r() - 0.5) * R,
          0.17,
          0.19 + r() * 0.42,
          0.16,
          [r(), 0, r()]
        );
      break;
    }
    default:
      return false;
  }
  return true;
}
