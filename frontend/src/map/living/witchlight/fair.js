import * as T from "three";
import { Batch, tau } from "../downfall/craft.js";
const gold = 0xe6a43d,
  velvet = 0xa42941,
  ivory = 0xf5dfab,
  pine = 0x613526,
  ink = 0x223653;
const { sin, cos, PI } = Math;

// Alternating tapered gores, scalloped valance and a copper finial.
function canvas(b, x, y, z, r, h, c, night) {
  const n = 16,
    linen = night ? 0x716381 : ivory;
  for (let i = 0; i < n; i++) {
    const a = (tau * i) / n,
      color = i % 2 ? c : linen;
    const panel = (low, high, H, Y) =>
      b.add(new T.CylinderGeometry(high, low, H, 2, 1, true, a, tau / n + 0.002), color, x, y + Y, z);
    panel(r, 0.42 * r, 0.36 * h, 0.18 * h);
    panel(0.42 * r, 0.04 * r, 0.64 * h, 0.68 * h);
    const u = a + PI / n;
    b.seed(color, x + r * sin(u), y - 0.04, z + r * cos(u), r * 0.201, r * 0.165, 0.048, [0, u, 0]);
    b.chip(gold, x + r * sin(u), y - r * 0.19, z + r * cos(u), 0.05, 0.08, 0.05);
  }
  b.ring(gold, x, y, z, r, 0.042);
  b.drum(gold, x, y + h + 0.13, z, 0.045, 0.58);
  b.seed(gold, x, y + h + 0.43, z, 0.104, 0.11, 0.104);
  b.chip(c, x + 0.32, y + h + 0.27, z, 0.48, 0.12, 0.038, [0, 0, -0.17]);
}
function wagon(b, x, z, c) {
  b.box(c, x, 0.92, z, 1.66, 1.12, 1.26);
  b.box(gold, x, 0.45, z, 1.8, 0.11, 1.35);
  for (const dx of [-0.61, 0.61]) {
    b.ring(pine, x + dx, 0.34, z + 0.68, 0.3, 0.06, [0, 0, 0]);
    for (let i = 0; i < 5; i++) b.box(gold, x + dx, 0.34, z + 0.68, 0.55, 0.033, 0.05, [0, 0, (i * PI) / 5]);
  }
  b.box(ink, x, 1.01, z + 0.64, 1.15, 0.66, 0.05);
  for (const side of [-1, 1]) b.box(gold, x + side * 0.61, 1, z + 0.7, 0.065, 0.75, 0.07);
  b.box(pine, x, 0.7, z + 0.83, 1.72, 0.091, 0.47);
  b.add(new T.CylinderGeometry(0.79, 0.79, 1.91, 12, 1, false, 0, PI), ink, x, 1.45, z, 1, 1, 0.6, [
    0,
    0,
    PI / 2
  ]);
  for (let i = 0; i < 11; i++)
    b.box(i % 2 ? c : ivory, x - 0.85 + i * 0.17, 1.48, z + 0.63, 0.17, 0.08, 0.84, [0.34, 0, 0]);
}
export function lookingGlass(b, x, z, a) {
  const u = sin(a),
    v = cos(a);
  b.seed(0x779aad, x, 1.33, z, 0.77, 1.29, 0.079, [0, a, 0]);
  for (let j = 0; j < 2; j++)
    b.add(
      new T.TorusGeometry(1, 0.049, 6, 40),
      j ? gold : pine,
      x,
      1.33,
      z,
      0.8 + 0.11 * j,
      1.3 + 0.11 * j,
      1,
      [0, a, 0]
    );
  b.chip(0xfde49e, x - 0.16 * v, 1.53, z + 0.16 * u + 0.1, 0.036, 0.69, 0.01, [0, a, -0.4]);
  for (const s of [-1, 1]) b.drum(gold, x + s * 0.65 * v, 0.28, z - s * 0.65 * u, 0.16, 0.58, 0.073);
  b.chip(gold, x, 2.77, z, 0.21, 0.38, 0.16);
}
export function festival({ b, p, r, motion, bulb, night }) {
  const c = night ? 0x482c49 : velvet;
  const other = night ? 0x34304a : 0x148b89;
  switch (p.prop) {
    case "ticket":
    case "caravan":
    case "wagons":
    case "stalls":
    case "organ": {
      wagon(b, 0, -0.53, c);
      if (p.prop === "ticket") {
        canvas(b, 0, 1.8, -0.52, 1.32, 1.48, ink, night);
        const silver = 0x9cbbb8;
        b.seed(silver, 0, 3.54, -0.48, 0.082, 0.201, 0.076);
        b.seed(silver, 0, 3.79, -0.48, 0.116, 0.124, 0.103);
        for (const s of [-1, 1]) {
          b.beam(silver, [0, 3.62, -0.48], [s * 0.31, 3.73 + s * 0.16, -0.44], 0.038, 0.017);
          b.beam(silver, [0, 3.43, -0.48], [s * 0.12, 3.19 - 0.11 * s, -0.451], 0.046, 0.026);
        }
        for (let i = 0; i < 7; i++) {
          const wings = new Batch(),
            a = i * 2.41,
            u = r() * 0.48 + 0.48;
          for (const s of [-1, 1])
            wings.chip(i % 2 ? gold : 0x78b5c7, s * 0.063, 0, 0, 0.088, 0.112, 0.015, [
              0,
              s * 0.381,
              s * 0.4
            ]);
          motion(wings, (o, t) => {
            const v = t * u + a;
            o.position.set(sin(v) * 1.12, 3.47 + cos(v * 2.4) * 0.43, cos(v) * 0.72 - 0.43);
            o.scale.x = 0.22 + 0.78 * Math.abs(cos(t * (6 + u * 5) + a));
            o.rotation.y = v;
          });
        }
        for (const s of [-1, 1]) {
          b.box(pine, 1.78 * s, 1.43, 0.34, 0.12, 2.87, 0.12);
          b.seed(0x9ac5c7, s * 0.18, 3.54, -0.54, 0.18, 0.43, 0.042, [0, 0, -s * 0.55]);
          for (let i = 0; i < 5; i++)
            b.box(i % 2 ? gold : c, s * (1.15 + i * 0.13), 1.16, 0.63, 0.104, 0.055, 0.16, [0.31, 0, 0]);
        }
        for (let i = 0; i < 17; i++) {
          const a = (i * PI) / 16;
          bulb(cos(a) * 1.78, 2.76 + sin(a) * 1.32, 0.34, 0.077);
        }
        b.cord(
          gold,
          [
            [-1.78, 2.76, 0.34],
            [0, 4.08, 0.34],
            [1.78, 2.76, 0.34]
          ],
          0.06
        );
      }
      if (p.prop === "organ")
        for (let i = -5; i <= 5; i++) {
          const h = 1.19 - 0.12 * Math.abs(i);
          b.drum(gold, i * 0.12, 1.82 + h / 2, -0.44, 0.05, h, 0.043);
        }
      if (p.prop === "wagons" || p.prop === "stalls") {
        wagon(b, -2, 0.45, other);
        wagon(b, 2, 0.48, ink);
      }
      bulb(0, 1, 0.19, 0.12);
      break;
    }
    case "circus":
    case "carousel": {
      const big = p.prop === "circus",
        R = big ? 3.7 : 2.55,
        H = big ? 2.45 : 1.93;
      b.drum(pine, 0, 0.068, 0, R, 0.12, R, 40);
      b.drum(big ? c : other, 0, 0.14, 0, R * 0.9, 0.05, R * 0.9, 48);
      b.ring(gold, 0, 0.17, 0, R * 0.8, 0.034);
      for (let i = 0; i < 24; i++) {
        const a = (i * tau) / 24,
          x = sin(a) * R,
          z = cos(a) * R;
        if (i % 4 === 0 && (i || !big)) b.drum(gold, x, H / 2, z, 0.06, H, 0.04);
        if (big && z < 0.1) b.box(i % 2 ? ivory : c, x, H * 0.49, z, R * 0.274, H, 0.06, [0, a, 0]);
        bulb(x, H - 0.38, z, 0.074);
      }
      canvas(b, 0, H, 0, R + 0.14, big ? 3.74 : 2.22, big ? c : other, night);
      if (big) {
        for (const s of [-1, 1]) {
          canvas(b, s * 2.7, H, -1, 1.65, 2.8, ink, night);
          b.cord(
            gold,
            [
              [s * 2.7, H + 2.8, -1],
              [s * 3.4, 2.5, 1.7],
              [s * 4, 0, 3.1]
            ],
            0.026
          );
        }
      } else {
        const ride = new Batch();
        for (let i = 0; i < 8; i++) {
          const a = (i * PI) / 4,
            x = sin(a) * 1.78,
            z = cos(a) * 1.78,
            y = 0.88 + 0.16 * sin(a * 3);
          ride.drum(gold, x, 1, z, 0.026, 1.85);
          ride.seed(ivory, x, y, z, 0.48, 0.21, 0.14, [0, a, 0]);
          ride.chip(c, x, y + 0.19, z, 0.2, 0.08, 0.18, [0, a, 0]);
          ride.seed(ivory, x + 0.37 * cos(a), y + 0.24, z - 0.37 * sin(a), 0.118, 0.32, 0.13, [0, a, -0.31]);
          ride.drum(gold, x + 0.46 * cos(a), y + 0.64, z - 0.46 * sin(a), 0.055, 0.34, 0);
          for (const s of [-1, 1])
            ride.beam(
              ivory,
              [x + cos(a) * s * 0.23, y, z - sin(a) * s * 0.23],
              [x + cos(a) * s * 0.41, y - 0.35, z - sin(a) * s * 0.41],
              0.06,
              0.04
            );
        }
        motion(ride, (o, t) => (o.rotation.y = t * 0.27));
      }
      break;
    }
    case "glass": {
      for (let i = -2; i <= 2; i++) lookingGlass(b, i * 1.41, 0.35 * i * i - 1.6, -i * 0.47);
      for (let i = -1; i <= 1; i++)
        canvas(
          b,
          i * 1.82,
          2.97,
          -1.7 + Math.abs(i) * 0.45,
          1.08,
          1.85 - 0.72 * Math.abs(i),
          i ? ink : c,
          night
        );
      break;
    }
    case "pot": {
      b.seed(other, 0, 1.25, 0, 1.2, 1, 1.2);
      b.drum(gold, 0, 2.15, 0, 0.8, 0.18, 0.56);
      b.seed(c, 0, 2.36, 0, 0.17, 0.17, 0.17);
      b.ring(gold, -1, 1.25, 0, 0.71, 0.13, [0, 0, 0]);
      b.cord(
        other,
        [
          [0.68, 1, 0],
          [1.48, 1.23, 0],
          [1.81, 2, 0]
        ],
        0.24
      );
      for (let i = 0; i < 6; i++) {
        const bubble = new Batch(),
          v = r(),
          phase = r() * 5;
        bubble.ring(0xbde6f3, 0, 0, 0, 0.26, 0.016, [0, 0, 0]);
        bubble.seed(ivory, 0.14, 0.15, 0.13, 0.048, 0.048, 0.048);
        motion(bubble, (o, t) => {
          const u = (t * (0.13 + v * 0.097) + phase) % 1;
          o.position.set(1.81 + u * sin(phase + t), 2 + u * 3, u * cos(phase + t * 0.73));
          o.scale.setScalar(0.3 + sin(PI * u));
        });
      }
      break;
    }
    case "track": {
      for (const k of [1.73, 3.93, 4.16]) b.ring(k < 4 ? gold : pine, 0, 0.06, 0, k, 0.063);
      for (let i = -8; i <= 8; i++) {
        const a = i * 0.155;
        for (let j = 0; j < 3; j++)
          b.box(
            j % 2 ? pine : c,
            sin(a) * (4.2 + j * 0.24),
            0.32 + j * 0.29,
            -cos(a) * (4.2 + j * 0.24),
            0.75,
            0.22,
            0.33,
            [0, -a, 0]
          );
      }
      for (let i = -1; i < 2; i += 2) b.drum(pine, i * 0.8, 1, 0, 0.089, 2);
      b.box(ink, 0, 2, 0, 2.3, 0.46, 0.12);
      for (let i = 0; i < 8; i++) bulb(i * 0.26 - 0.91, 2, 0.09, 0.062);
      break;
    }
    case "shell":
    case "wings":
    case "swan": {
      b.drum(0x296778, 0, 0.025, 0, p.r, 0.03, p.r, 48);
      for (let j = 0; j < 19; j++) {
        let a = tau * r();
        b.drum(0x578857, sin(a) * p.r * 0.85, 0.066, cos(a) * p.r * 0.85, r() * 0.28 + 0.16, 0.04);
      }
      if (p.prop === "shell")
        for (let i = -6; i <= 6; i++)
          b.seed(i % 2 ? 0xef996e : ivory, sin(i * 0.21), 0.34 + cos(i * 0.21), -0.48, 0.26, 1.22, 0.19, [
            0,
            0,
            -i * 0.21
          ]);
      if (p.prop === "swan")
        for (let j = 0; j < 11; j++) b.box(pine, j * 0.24 - 1.2, 0.26, 0, 0.22, 0.28, 0.84);
      if (p.prop === "wings")
        for (let i = 0; i < 3; i++) {
          const d = new Batch(),
            a = i * 2.1;
          d.seed(ink, 0, 0, 0, 0.076, 0.084, 0.81);
          for (const s of [-1, 1])
            for (const f of [-1, 1])
              d.seed(f === 1 ? 0x6ab9c5 : gold, 0.48 * s, 0.07, 0.17 * f, 0.58, 0.04, 0.16, [
                0,
                0.23 * s,
                -0.17 * s
              ]);
          motion(d, (o, t) => {
            const u = a + t * (0.24 + i * 0.04);
            o.position.set(1.5 * sin(u), 1.32 + 0.41 * cos(2.42 * t + a), 1.5 * cos(u));
            o.rotation.y = u + PI / 2;
          });
        }
      break;
    }
    default:
      return false;
  }
  return true;
}
