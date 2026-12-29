import * as T from "three";
const smooth = (a, b, x) => {
  x = Math.max(0, Math.min(1, (x - a) / (b - a)));
  return x * x * (3 - 2 * x);
};
const { sin, cos } = Math;
const random = (k) => {
  const f = sin(k * 37.726 + 54.813) * 8783.762;
  return f - Math.floor(f);
};
function noise(t, seed = 0) {
  const j = Math.floor(t);
  return random(j + seed) * 2 - 1 + (random(j + seed + 1) - random(j + seed)) * 2 * smooth(0, 1, t - j);
}
// Low-frequency drafts are coherent. High frequencies are per source.
export function wind(x, z, t) {
  return (
    0.126 +
    0.29 * noise(t * 0.298 + 0.104 * x - 0.082 * z, 1101) +
    0.14 * sin(t * 0.838 + x * 0.403 + z * 0.516) +
    0.064 * noise(t * 1.71 + z * 0.7, 599)
  );
}
export function heat(t, k) {
  return (
    0.98 +
    0.21 * noise(t * (4.8 + 0.28 * k) + k, 18 + k * 83) +
    0.115 * noise(t * (10.3 - 0.18 * k) + k * 11, 12 + k * 7) +
    0.148 * noise(t * 1.33, 121 + k * 13)
  );
}
// Rig weights are computed once against the authored rest frame. The pedestal
// never participates in breathing, gaze, cloth or tail motion.
export function rig(root, positions = {}, phase = 0) {
  const animated = [],
    anchors = Object.fromEntries(Object.entries(positions).map(([k, v]) => [k, v.toArray()]));
  const banners = [
    [-2.46, 0.1, 2.71, 1.84],
    [2.46, 0.1, 2.71, 1.84],
    [-0.46, -7.52, 7.15, 1.97],
    [2.46, -7.52, 7.15, 1.97],
    [0.17, -5.82, 4.78, 2.23],
    [2.28, -5.82, 4.78, 2.23]
  ];
  for (const group of root.children) {
    const module = group.userData.module || "",
      id = module.slice(5);
    const character = module.startsWith("Pawn ") && id !== "chest";
    if (character && !anchors[id]) continue;
    if (!character && !["Rope bypass", "Sanctum", "Processional bridge"].includes(module)) continue;
    group.traverse((o) => {
      if (!o.isMesh) return;
      const attr = o.geometry.attributes.position,
        arr = attr.array,
        rest = arr.slice(),
        items = [];
      if (character) {
        const wolf = id === "wolf",
          angle = wolf ? 0.97 : id === "azure" ? 0.54 : -0.42,
          [ox, oy, oz] = anchors[id];
        const c = cos(angle),
          s = sin(angle);
        for (let i = 0; i < arr.length; i += 3) {
          const x = rest[i] - ox,
            y = rest[i + 1] - oy,
            z = rest[i + 2] - oz;
          const right = x * c - z * s,
            back = x * s + z * c;
          if (y < (wolf ? 0.205 : 0.146)) continue;
          const head = wolf
            ? smooth(0.55, 0.65, y) * smooth(0.09, 0.192, back)
            : smooth(0.888, 0.948, y) * (1 - smooth(0.1, 0.169, Math.abs(right)));
          const tail = wolf ? smooth(0.2, 0.3, -back) * (1 - smooth(0.5, 0.58, y)) : 0;
          const cape = wolf ? 0 : smooth(0.095, 0.185, -back) * (1 - smooth(0.19, 0.85, y));
          const weight = smooth(wolf ? 0.23 : 0.39, wolf ? 0.55 : 0.83, y);
          const cloth = wolf ? 0 : cape * sin(13 * x - 0.5 * y) * 0.017;
          const foot =
            (wolf || id === "red") *
            (1 - smooth(wolf ? 0.202 : 0.241, wolf ? 0.37 : 0.56, y)) *
            Math.sign(right) *
            (wolf && back < 0 ? -1 : 1);
          if (!head && !weight && !tail && !cape && !foot) continue;
          items.push([i, x, y, z, head, tail, cape, weight, cloth, foot]);
        }
        if (!items.length) return;
        const seed = wolf ? 347 : id === "azure" ? 443 : 772;
        animated.push((t, walk) => {
          const breath = sin(
            t * (wolf ? 3.77 : id === "red" ? 1.96 : 1.591) + seed + noise(t * 0.58, seed) * 0.35
          );
          const looking = noise(t * (wolf ? 1.06 : 0.68), seed + 31) * (wolf ? 0.57 : 0.287);
          const ca = cos(looking) - 1,
            sa = sin(looking);
          const tailAngle = sin(t * 5.21 + noise(t * 1.23, 31)) * (0.054 + 0.042 * noise(t * 0.91, 45));
          const side = 0.017 * noise(t * 0.72, seed),
            draft = wind(root.position.x, root.position.z, t),
            roll = sin(t * 3.32 + seed) * 0.91;
          const walking = walk === id ? 1 : 0,
            shift = walking * 0.024 * sin(t * 16.5 + seed),
            stride = walking * 0.029 * Math.abs(sin(t * 16.5));
          const gait = walking * Math.sin(t * (wolf ? 18.32 : 12.67) + seed),
            lift = walking * Math.cos(t * (wolf ? 18.32 : 12.67) + seed);
          const tilt = (wolf ? 0.042 : 0.011) * noise(t * 0.84, seed + 7);
          const elevate = 0.011 * breath + stride,
            fold = 0.043 * draft + 0.016 * roll;
          for (let j = 0; j < items.length; j++) {
            const row = items[j],
              i = row[0],
              x = row[1],
              z = row[3],
              head = row[4],
              tail = row[5],
              cape = row[6],
              weight = row[7];
            arr[i] =
              rest[i] +
              head * (x * ca + z * sa) +
              weight * (side + shift) +
              c * tail * tailAngle +
              cape * fold +
              row[8] * roll +
              0.037 * s * gait * row[9];
            arr[i + 1] =
              rest[i + 1] +
              elevate * weight +
              head * tilt +
              tail * tailAngle * 0.27 +
              0.048 * Math.max(0, lift * row[9]);
            arr[i + 2] =
              rest[i + 2] +
              head * (z * ca - x * sa) -
              weight * 0.0055 * breath -
              s * tail * tailAngle +
              cape * fold * 0.73 +
              0.037 * c * gait * row[9];
          }
        });
      } else if (module === "Rope bypass") {
        for (let i = 0; i < arr.length; i += 3) {
          let y = arr[i + 1];
          if (y > 0.1 && y < 5.24) items.push([i, sin(((y - 0.1) / 5.14) * Math.PI), y]);
        }
        if (!items.length) return;
        animated.push((t) => {
          const shift = 0.049 * sin(1.7 * t) + 0.087 * wind(-1, -6, t);
          for (const [i, w, y] of items) {
            arr[i] = rest[i] + w * shift;
            arr[i + 2] = rest[i + 2] + 0.025 * w * sin(t * 1.21 + 0.46 * y);
          }
        });
      } else {
        if (!["Chased bronze", "Gilding", "Vermilion silk"].includes(o.material.name)) return;
        for (let i = 0; i < arr.length; i += 3) {
          const x = arr[i],
            y = arr[i + 1],
            z = arr[i + 2];
          for (let k = 0; k < banners.length; k++) {
            const [cx, cz, cy, h] = banners[k],
              u = x - cx,
              v = cy - y,
              dz = z - cz;
            if (Math.abs(u) < 0.584 && dz >= -0.055 && dz < 0.282 && v > 0.006 && v < h + 0.01) {
              items.push([i, k, u, v / h]);
              break;
            }
          }
        }
        if (!items.length) return;
        animated.push((t) => {
          const windAt = banners.map(([x, z]) => wind(x, z, t));
          for (const [i, k, u, v] of items) {
            const gust = windAt[k],
              f = t * (2.01 + 0.13 * k) + k * 6.66 - v * 4.85 + 1.23 * gust;
            const ruffle =
              0.061 * sin(f + u * 5.8) + 0.026 * sin(1.73 * f - u * 8) + 0.029 * noise(t * 2.52 + v, 19 * k);
            arr[i] = rest[i] + v * v * (gust * 0.196 + 0.024 * sin(f + u));
            arr[i + 1] = rest[i + 1] + v * v * (0.036 + 0.029 * sin(f - u * 4.3) + 0.04 * Math.abs(gust));
            arr[i + 2] = rest[i + 2] + v * (0.094 + gust * 0.136 + ruffle);
          }
        });
      }
      if (items.length) {
        attr.setUsage(T.DynamicDrawUsage);
        animated.push(() => {
          attr.needsUpdate = true;
        });
      }
    });
  }
  return (t, walk) => {
    for (const update of animated) update(t + phase, walk);
  };
}
