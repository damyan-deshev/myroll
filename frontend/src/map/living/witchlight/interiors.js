import { Batch, tau } from "../downfall/craft.js";
import { lookingGlass } from "./fair.js";
import { turret } from "./country.js";
const { sin, cos, PI } = Math;
const gold = 0xc99343,
  bronze = 0x875137,
  dark = 0x3c2330,
  cream = 0xeed6aa,
  moss = 0x53704b,
  ruby = 0x88223e,
  ice = 0x87a9b9;
function gear(b, R) {
  b.ring(gold, 0, 0, 0, R, 0.08, [0, 0, 0]);
  for (let i = 0; i < 24; i++) {
    const a = (tau * i) / 24;
    b.box(gold, sin(a) * R, cos(a) * R, 0, R * 0.135, 0.27, 0.11, [0, 0, -a]);
    if (i % 4 === 0) b.beam(bronze, [0, 0, 0], [sin(a) * R, cos(a) * R, 0], 0.047);
  }
  b.drum(gold, 0, 0, 0, 0.131, 0.32, 0.13, 10, [1.57, 0, 0]);
}
function seat(b, x, z, h, color) {
  b.box(color, x, 0.47, z, 0.75, 0.19, 0.72);
  b.box(color, x, h * 0.53, z - 0.34, 0.75, h, 0.16);
  for (const s of [-1, 1]) b.drum(gold, x + s * 0.36, h * 0.5, z - 0.32, 0.052, h, 0.052);
}
export function room({ b, p, r, motion, bulb, style }) {
  const R = p.r,
    D = p.d ?? R;
  const pale = style === "palace" || style === "spire",
    tone = pale ? 0xcfbfa1 : style === "drama" ? 0x665873 : 0x815037;
  const w = Math.min(R, 2.4),
    back = 0.72 - D;
  function table(x, z, width, depth) {
    b.box(bronze, x, 0.63, z, width, 0.14, depth);
    for (const a of [-1, 1])
      for (const s of [-1, 1])
        b.box(dark, x + a * width * 0.41, 0.3, z + s * depth * 0.37, 0.116, 0.62, 0.116);
  }
  switch (p.prop) {
    case "wheel":
    case "heart":
    case "gears":
    case "loomwork":
    case "toys":
    case "cloth": {
      for (let j = -1; j <= 1; j++) {
        const g = new Batch();
        gear(g, j ? 0.55 : 0.85);
        motion(g, (o, t) => {
          o.position.set(j * 1.25, j ? 0.98 : 1.75, back);
          o.rotation.z = t * (j ? -0.34 : 0.22);
        });
      }
      if (p.prop === "toys") {
        for (let i = 0; i < 5; i++) {
          const x = 1.36 * Math.sin(i * 2.39),
            z = 2.93 * Math.cos(i * 2.39);
          b.box(i % 2 ? ruby : moss, x, 0.19, z, 0.43, 0.32, 0.54, [0, i, 0]);
          for (let s of [-1, 1]) b.drum(gold, x + s * 0.22, 0.13, z, 0.131, 0.086, 0.117, 8, [0, 0, 1.57]);
        }
      }
      if (p.prop === "heart") {
        b.seed(ruby, 0, 1.63, back + 0.12, 0.37, 0.53, 0.27);
        bulb(0, 1.44, back + 0.42, 0.12);
        for (let i = -3; i <= 3; i++)
          b.cord(
            0x563320,
            [
              [i * 0.24, 1.7, back],
              [i * 0.31, 1, back + 0.6],
              [i * 0.63, 0, 1.34]
            ],
            0.086
          );
      } else if (p.prop === "loomwork" || p.prop === "cloth") {
        for (let i = -1; i <= 1; i++) {
          const x = i * 1.45;
          for (const s of [-1, 1]) b.box(bronze, x + s * 0.61, 0.91, 0, 0.09, 1.87, 0.15);
          for (let j = 0; j < 13; j++)
            b.box(
              [cream, ruby, moss][(j + 2) % 3],
              x + j * 0.087 - 0.52,
              0.92,
              0,
              0.076,
              1.57,
              0.037,
              [0.28, 0, 0]
            );
          for (const s of [-1, 1]) b.box(gold, x, 0.91 + s * 0.79, s * 0.23, 1.29, 0.17, 0.18);
        }
      } else {
        table(0, 0, 2.83, 1.1);
        for (let i = -3; i <= 3; i++) {
          b.drum(ice, i * 0.355, 0.91, 0, 0.114, 0.45, 0.088);
          b.drum(gold, i * 0.355, 1.16, 0, 0.079, 0.11);
          bulb(i * 0.355, 0.88, 0.094, 0.069);
        }
      }
      break;
    }
    case "orrery":
    case "stars":
    case "vortex": {
      const storm = p.prop === "vortex";
      b.drum(dark, 0, 0.24, 0, 1.36, 0.41, 1.19);
      b.drum(gold, 0, 1.32, 0, 0.15, 2.68, 0.083);
      for (let i = 0; i < 5; i++) {
        const orbit = new Batch(),
          R = storm ? 2.54 : i * 0.39 + 0.65;
        orbit.ring(i % 2 ? ice : gold, 0, 0, 0, R, 0.044, [1.22 + i * 0.34, 0, 0.25 * i], 52);
        orbit.beam(gold, [-R, 0, 0], [R, 0, 0], 0.046);
        orbit.seed(i % 2 ? ruby : cream, R, 0, 0, 0.23, 0.23, 0.23);
        motion(orbit, (o, t) => {
          o.position.y = 2;
          o.rotation.set(0.25 * cos(i), i * 1.28 + t * (0.069 + 0.06 * i), sin(i) * 0.45);
        });
      }
      bulb(0, 2, 0, 0.52);
      break;
    }
    case "stage":
    case "shadowstage":
    case "curtain":
    case "balcony": {
      const stage = p.prop === "stage";
      b.drum(dark, 0, 0.12, 0, R, 0.23, R, 36);
      b.drum(ruby, 0, 0.24, 0, R * 0.68, 0.03, R * 0.68, 32);
      for (let i = 0; i < 17; i++) {
        const a = PI * (i / 16 - 0.5);
        for (let j = 0; j < (stage ? 4 : 2); j++) {
          const rad = R * (0.69 + j * 0.094),
            x = sin(a) * rad,
            z = -cos(a) * rad;
          b.box(j % 2 ? tone : bronze, x, 0.32 + j * 0.123, z, rad * 0.203, 0.2 + j * 0.24, 0.097 * R, [
            0,
            -a,
            0
          ]);
          if (i % 2 === 0) b.seed(ruby, x, 0.53 + j * 0.244, z, R * 0.065, 0.124, R * 0.057);
        }
      }
      for (const s of [-1, 1]) {
        for (let i = 0; i < 6; i++)
          b.seed(i % 2 ? ruby : 0x702433, s * (0.42 * R + i * 0.134), 1.98, -0.25 * R, 0.19, 2, 0.22);
        b.box(gold, s * R * 0.49, 3.8, -0.25 * R, R, 0.13, 0.14);
        bulb(s * R * 0.48, 3.93, -0.25 * R, 0.17);
      }
      break;
    }
    case "cauldron": {
      for (let i = 0; i < 15; i++) {
        const a = i * 2.39,
          y = r() * 3 + 0.6;
        b.chip(i % 2 ? cream : ice, sin(a) * 2.12, y, cos(a) * 1.84, 0.047, 0.119, 0.074, [a, 0, a]);
      }
      b.seed(dark, 0, 0.81, 0, 1.13, 0.74, 1.13);
      b.drum(0x5ca896, 0, 1.56, 0, 0.89, 0.035);
      b.ring(gold, 0, 1.54, 0, 0.94, 0.096);
      for (const s of [-1, 1]) b.ring(bronze, s * 1.13, 1.28, 0, 0.25, 0.047, [0, 0, 0]);
      for (let i = 0; i < 3; i++)
        b.drum(bronze, 0.76 * sin((i * tau) / 3), 0.25, 0.76 * cos((i * tau) / 3), 0.119, 0.61);
      break;
    }
    case "books":
    case "papers":
    case "flasks":
    case "jars":
    case "masks":
    case "cupboard": {
      const jars = ["jars", "flasks"].includes(p.prop);
      for (let i = 0; i < 4; i++) {
        const y = 0.18 + 0.49 * i;
        b.box(bronze, 0, y, back, w * 1.94, 0.09, 0.43);
        for (let j = -3; j <= 3; j++) {
          const x = j * w * 0.261;
          if (jars) {
            b.seed(ice, x, y + 0.22, back, 0.143, 0.213, 0.143);
            bulb(x, y + 0.22, back + 0.12, 0.06);
          } else if (p.prop === "masks") {
            b.seed(cream, x, y + 0.21, back, 0.165, 0.194, 0.126);
            for (const s of [-1, 1]) b.seed(dark, x + 0.062 * s, y + 0.23, back + 0.114, 0.047, 0.043, 0.015);
          } else
            b.box(
              [ruby, dark, moss, gold][Math.floor(r() * 4)],
              x,
              y + 0.22,
              back,
              w * 0.22,
              0.24 + r() * 0.19,
              0.28,
              [0, 0, 0.1 * r()]
            );
        }
      }
      for (const s of [-1, 1]) b.box(dark, s * w, 0.93, back, 0.11, 1.89, 0.51);
      break;
    }
    case "stalk": {
      for (let j = 0; j < 5; j++) {
        const points = [];
        for (let i = 0; i < 18; i++) {
          const a = i * 0.45 + j * 1.26,
            x = sin(a) * 0.59,
            z = cos(a) * 0.59;
          points.push([x, i * 0.38, z]);
          if (i % 3 === 0) b.chip(moss, x * 1.89, i * 0.38, z * 1.89, 0.45, 0.14, 0.93, [0.26, a, 0]);
        }
        b.cord(j % 2 ? 0x405e39 : 0x809447, points, 0.24, 26);
      }
      break;
    }
    case "mirror":
      lookingGlass(b, 0, -0.55, 0);
      break;
    case "bed":
    case "beds":
    case "doll": {
      for (const s of p.prop === "beds" ? [-1, 1] : [0]) {
        b.box(bronze, s * w * 0.62, 0.3, -0.24, 1.12, 0.52, 1.91);
        b.box(ruby, s * w * 0.62, 0.63, -0.24, 1.12, 0.24, 1.89);
        b.seed(cream, s * w * 0.62, 0.78, -0.91, 0.47, 0.168, 0.251);
      }
      if (p.prop === "doll") turret(b, 0.31, -0.42, 0.89, ruby, dark);
      break;
    }
    case "aviary":
    case "cage":
    case "cages":
    case "nest":
    case "bells": {
      const radius = w * 0.74;
      for (let i = 0; i < 16; i++)
        b.drum(gold, sin((i * tau) / 16) * radius, 1, cos((i * tau) / 16) * radius, 0.034, 2);
      for (const y of [0.11, 1.91]) b.ring(bronze, 0, y, 0, radius, 0.06);
      b.drum(tone, 0, 2.37, 0, radius * 1.1, 0.81, 0);
      break;
    }
    case "stairs":
    case "turret":
    case "hatches": {
      for (let i = 0; i < 13; i++)
        b.box(tone, 0.53 * sin(i * 0.43), 0.09 + i * 0.084, 0.53 * cos(i * 0.43), 0.26, 0.08, 0.72, [
          0,
          i * 0.43,
          0
        ]);
      b.drum(gold, 0, 0.71, 0, 0.113, 1.42);
      break;
    }
    case "throne":
    case "rug":
    case "gallery": {
      b.box(ruby, 0, 0.042, 0, w * 1.22, 0.057, D * 1.5);
      seat(b, 0, back + 0.52, 2.41, gold);
      for (let i = -3; i <= 3; i++)
        b.drum(gold, i * 0.13, 2.14, back + 0.22, 0.093, 1.56 - 0.24 * Math.abs(i), 0);
      break;
    }
    case "arch":
    case "door":
    case "gate":
    case "gazebo":
    case "liontower":
    case "stagtower": {
      for (const s of [-1, 1]) turret(b, s * w * 0.72, 0, 2.5, tone, 0x405a68);
      b.cord(
        gold,
        [
          [-w * 0.72, 1.89, 0],
          [0, 2.83, 0],
          [w * 0.72, 1.89, 0]
        ],
        0.12
      );
      break;
    }
    case "banquet":
    case "round":
    case "tea":
    case "black":
    case "vault": {
      const feast = p.prop === "banquet",
        black = p.prop === "black";
      if (feast) table(0, 0, 1.14, 7);
      else b.drum(bronze, 0, 0.51, 0, 0.51, 0.73, 1.25, 28);
      for (let i = 0; i < 8; i++) {
        const a = (i * PI) / 4,
          x = feast ? 0.43 * (i % 2 ? 1 : -1) : sin(a),
          z = feast ? Math.floor(i / 2) * 1.76 - 2.65 : cos(a);
        b.drum(cream, x, feast ? 0.74 : 0.93, z, 0.176, 0.039);
        if (!black) seat(b, x * (feast ? 3 : 1.55), feast ? z : z * 1.55, 1, ruby);
      }
      if (black) b.box(0x19131d, 0, 1, 0, 0.91, 0.26, 1.23, [0, 0.21, 0]);
      else bulb(0, 1.17, 0, 0.125);
      break;
    }
    case "crystal":
    case "ruins":
    case "ruin":
    case "props":
    case "crates":
    case "swords": {
      for (let i = 0; i < 14; i++) {
        const x = (r() - 0.5) * R * 1.48,
          z = (r() - 0.5) * D * 1.52;
        if (p.prop === "crystal" || p.prop === "swords")
          b.chip(ice, x, 0.99, z, 0.25, 1.23, 0.25, [0, r(), 0.18]);
        else b.box(tone, x, 0.27, z, 0.74, 0.54, 0.62, [0, r(), 0.32 * r()]);
      }
      break;
    }
    case "hearth":
    case "fountain":
    case "bath":
    case "sludge": {
      b.drum(tone, 0, 0.23, 0, w * 0.84, 0.46, w * 0.89, 28);
      b.drum(p.prop === "sludge" ? 0x4e6041 : ice, 0, 0.47, 0, w * 0.82, 0.04, w * 0.82, 28);
      if (p.prop === "hearth") {
        b.box(dark, 0, 0.64, -0.71, 1.16, 1.19, 1);
        bulb(0, 0.61, -0.14, 0.28);
      }
      if (p.prop === "fountain") b.drum(gold, 0, 1, 0, 0.17, 1.33, 0.68);
      break;
    }
    case "coach":
    case "saddle":
    case "axe":
    case "drum": {
      if (p.prop === "axe") {
        b.drum(bronze, 0, 0.31, 0, 0.65, 0.62);
        b.box(ice, 0, 0.82, 0, 0.54, 0.46, 0.12);
        b.beam(bronze, [0.1, 0.87, 0], [1, 1.48, 0], 0.07);
      } else {
        b.drum(ruby, 0, 0.52, 0, 0.65, 0.93);
        b.drum(cream, 0, 1, 0, 0.68, 0.08);
        for (const s of [-1, 1]) b.ring(gold, s * 0.72, 0.46, 0, 0.43, 0.075, [0, 0, 0]);
      }
      break;
    }
    default:
      throw Error("Unknown set " + p.prop);
  }
}
