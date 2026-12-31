import * as T from "three";
import { random, tau } from "../downfall/craft.js";
const { hypot, cos, sin } = Math;

// The atlas is a miniature in its own right. Take the four foci from the
// authored board and carve shorelines at a finer scale than its playable grid.
export function prismeer(b, points) {
  const r = random("prismeer/carved");
  for (const p of points) {
    const { x: cx, z: cz, prop } = p;
    const bog = prop === "swamp",
      forest = prop === "oak",
      west = prop === "peaks",
      court = prop === "castle";
    const [rx, rz, tone] = bog
      ? [7.95, 6.6, 0x697940]
      : forest
        ? [7.12, 8.52, 0x769546]
        : west
          ? [7.46, 7.88, 0x544565]
          : [4.93, 5.21, 0xc0a580];
    function outline(a) {
      return (
        0.96 +
        0.058 * sin(3 * a + cx) +
        0.068 * cos(7 * a) +
        0.049 * sin(11 * a + cz) +
        0.028 * cos(23 * a + cx)
      );
    }
    function terrain(a, t) {
      const u = t * outline(a);
      return [cx + rx * cos(a) * u, cz + rz * sin(a) * u];
    }
    // Cut a strip of gilt edge and two bands of moss around the coast.
    let start = b.pos.length / 3;
    const steps = 136;
    for (const [scale, y, hex] of [
      [1.035, -0.044, 0x4c3248],
      [1.022, 0.009, 0xc79a61],
      [1.003, 0.022, 0xd4c087],
      [0.99, 0.024, tone],
      [0.92, 0.025, tone],
      [0.76, 0.023, tone],
      [0.58, 0.024, tone],
      [0.33, 0.012, tone],
      [0, 0.008, tone]
    ]) {
      for (let i = 0; i < steps; i++) {
        const a = (tau * i) / steps,
          [x, z] = terrain(a, scale),
          base = new T.Color(hex).multiplyScalar(0.92 + 0.15 * r() + 0.09 * sin(a * 7));
        const j = b.pos.length / 3;
        b.pos.push(x, y, z);
        b.normals.push(0, 1, 0);
        b.colors.push(base.r, base.g, base.b);
        if (j >= start + steps) {
          const k = i === steps - 1 ? j + 1 - steps : j + 1;
          b.indices.push(j - steps, j, k - steps, k - steps, j, k);
        }
      }
    }
    if (court) {
      for (let j = 0; j < 3; j++)
        b.ring(j === 1 ? 0x693247 : 0xdeb05b, cx, 0.051, cz, 3.8 + j * 0.14, 0.041, undefined, 72);
      for (let i = 0; i < 16; i++) {
        const a = (i * tau) / 16,
          u = cx + 3.89 * sin(a),
          v = cz + 3.89 * cos(a);
        if (i % 4 === 0) b.chip(0xf8df9b, u, 0.095, v, 0.19, 0.09, 0.63, [0, a, 0]);
        else b.drum(0x465b56, u, 0.27, v, 0.22, 0.59, 0.049, 7);
      }
      continue;
    }
    const channel = (v, branch) =>
      branch * (bog ? 3.02 : 2.55) +
      sin(1.13 * v + branch * 1.7) * 0.78 +
      0.59 * cos(v * 0.67) +
      0.28 * sin(2.51 * v);
    if (!west) {
      for (const side of forest ? [-1] : [-1, 1]) {
        const river = [],
          foam = [];
        for (let v = -rz * 0.79; v < rz * 0.79; v += 0.18) {
          const u = channel(v, side);
          if (hypot(u / rx, v / rz) > outline(Math.atan2(v / rz, u / rx)) - 0.025) continue;
          river.push([cx + u, 0.006, cz + v]);
          foam.push([cx + u + 0.11, 0.111, cz + v]);
        }
        b.cord(0x358e93, river, 0.149, 94);
        b.cord(0x90d3bd, foam, 0.023, 96);
      }
    }
    for (let j = 0; j < (forest ? 390 : bog ? 150 : 120); j++) {
      const a = r() * tau,
        t = 0.29 + 0.655 * Math.sqrt(r()),
        [x, z] = terrain(a, t),
        u = x - cx,
        v = z - cz;
      if (hypot(u, v) < 2.78) continue;
      if (!west && (Math.abs(u - channel(v, -1)) < 0.4 || (bog && Math.abs(u - channel(v, 1)) < 0.4)))
        continue;
      const s = 0.26 + r() * 0.68;
      if (west) {
        const h = (0.33 + 1.9 * s) * (0.8 + 0.47 * sin(a * 4)) + Math.max(0, -v) * 0.19;
        const stone = new T.Color(r() < 0.64 ? 0x65577c : 0x49405e).multiplyScalar(0.65 + r() * 0.75);
        b.drum(stone, x, h * 0.49, z, 0.55 + s * 0.87, h, 0.07, 5);
        if (h > 1.55)
          b.drum(
            r() < 0.4 ? 0xdbdced : 0x9996c7,
            x,
            h * 0.89,
            z,
            (0.55 + s * 0.87) * 0.248,
            h * 0.243,
            0.06,
            5
          );
        if (j % 4 === 1) b.chip(0xffbb60, x, 0.16, z, 0.126, 0.52, 0.139, [0, 0, r() * 0.51]);
      } else if (forest) {
        const leaf = [0x577a37, 0x93a737, 0xb07932, 0x337350, 0x466642, 0x51752e, 0x9ca847][
          Math.floor(r() * 7)
        ];
        const h = 0.29 + s * 0.79 + 0.21 * sin(x * 2);
        b.chip(leaf, x, h * 0.83, z, 0.48 * s + 0.13, h * 0.81, 0.38 * s + 0.17, [0, r() * 3, 0.17]);
        b.drum(0x634d38, x, 0.21, z, 0.074, 0.42, 0.04, 5);
      } else {
        b.chip(j % 3 === 0 ? 0x84924d : 0x475f36, x, 0.048, z, s, 0.14, s * 0.53, [0, r() * 2, 0]);
        if (j % 3 === 0) b.chip(0x317376, x + 0.26, 0.069, z - 0.11, 0.47, 0.029, 0.68);
        if (j % 6 === 0) {
          b.drum(0x664136, x, 0.32, z, 0.076, 0.64, 0.043, 5);
          b.chip(0x414f33, x, 0.63, z, 0.47, 0.39, 0.39);
        }
      }
    }
    if (bog) {
      // The broken Queen's Way points back to the palace across the mist.
      for (let i = -1; i < 16; i++) {
        if ([4, 8, 9, 10].includes(i)) continue;
        const x = cx - 1.6 + i * 0.09,
          z = cz + 5.8 - i * 0.81;
        b.box(0xc5ac87, x, 0.58, z, 0.42, 0.193, 0.813, [0, -0.11, 0]);
        b.box(0x9d8b7c, x, 0.28, z, 0.27, 0.54, 0.24);
      }
    }
  }
}
