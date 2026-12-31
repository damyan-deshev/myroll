import { prismeer } from "./prismeer.js";
import { atmosphere } from "./atmosphere.js";
import * as T from "three";
import { Batch, random, tau } from "../downfall/craft.js";
import { miniatures, loadGeometry } from "../scenery.js";
import { figurine } from "../downfall/pieces.js";
import { weather } from "../downfall/patina.js";
import { festival } from "./fair.js";
import { homestead, farmLife } from "./farm.js";
import { countryside, oak } from "./country.js";
import { room } from "./interiors.js";
const { sin, cos, hypot } = Math;
// Sky, ground, trail, reflecting water, practical light.
const colors = {
  farm: [0x36536a, 0x214f50, 0xaf8055, 0x442f2b, 0xffaf52],
  fair: [0x1b253e, 0x405e4f, 0xae7850, 0x214959, 0xffbb60],
  night: [0x171429, 0x252336, 0x57405b, 0x1b2842, 0xf17e65],
  world: [0x7d859a, 0x476253, 0x98846f, 0x354962, 0xffdf8d],
  bog: [0x374940, 0x4f5639, 0x826042, 0x344c44, 0xd3c77a],
  wood: [0x28423c, 0x566132, 0xb38a51, 0x296061, 0xffd26e],
  factory: [0x322323, 0x49432c, 0x94603e, 0x284947, 0xff9935],
  mountain: [0x504966, 0x44435a, 0x947d74, 0x322b45, 0x9fbcff],
  drama: [0x362b4d, 0x373142, 0x756478, 0x342859, 0xffab5a],
  palace: [0x454667, 0x444462, 0xdbbc8f, 0x31304c, 0xb5f2fe],
  spire: [0x3b4166, 0x313957, 0xcebdaf, 0x282e59, 0x9cd8f7]
};
function shift(b, start, x, y, z) {
  for (let i = start; i < b.pos.length; i += 3) {
    b.pos[i] += x;
    b.pos[i + 1] += y;
    b.pos[i + 2] += z;
  }
}
export async function journeyWorld(scene, layout, signal, invalidate) {
  const unit = layout.grid.pxPerCell;
  const [kit, doll] = await Promise.all([
    miniatures(signal, invalidate, undefined, 1 / unit),
    loadGeometry("reeds", signal, "/terrain/downfall-v1/")
  ]);
  const { b, fire, motionList, r, sky, glow, wood, fair, palace } = journeyScenery(scene, layout);
  const { points, style } = layout.realm,
    { cols: W, rows: H } = layout.grid;
  if (style === "farm") farmLife(scene, motionList);
  else atmosphere(scene, layout, motionList);
  const terrain = weather(b.mesh(), style === "bog" ? 0.86 : wood ? 0.51 : palace ? 0.16 : 0.26),
    lamps = fire.pos.length ? fire.mesh({ emissive: glow, emissiveIntensity: 2 }) : null;
  scene.add(terrain);
  if (lamps) {
    lamps.castShadow = false;
    scene.add(lamps);
  }
  const lights = Array.from({ length: 3 }, () => {
    const l = new T.PointLight(glow, 5, 7);
    scene.add(l);
    return l;
  });
  const dust = new T.BufferGeometry(),
    dots = new Float32Array(3 * Math.floor((W * H * 2) / 3));
  dust.setAttribute("position", new T.BufferAttribute(dots, 3));
  const specks = new T.Points(
    dust,
    new T.PointsMaterial({
      color: glow,
      size: 0.047,
      transparent: true,
      opacity: 0.81,
      depthWrite: false,
      blending: T.AdditiveBlending
    })
  );
  specks.frustumCulled = false;
  scene.add(specks);
  const starts = Array.from({ length: Math.floor(dots.length / 3) }, () => [
    r() * W - W / 2,
    r() * H - H / 2,
    r() * tau,
    0.08 + r() * 0.21
  ]);
  return {
    statics: [terrain],
    templates: [...Object.values(kit.pieces), doll.scene],
    create: figurine(kit, doll.scene, unit),
    sync(view, level, camera, aim) {
      const sorted = [...points].sort(
        (a, b) => hypot(a.x - aim.x, a.z - aim.z) - hypot(b.x - aim.x, b.z - aim.z)
      );
      lights.forEach((l, i) => {
        const p = sorted[i];
        l.position.set(p.x + 0.7, p.h + 1.9, p.z + 1.32);
      });
      const d = aim.distanceTo(camera.position);
      const nearShot = d < 42 && view === "cine";
      if (!scene.fog.isFog) scene.fog = new T.Fog(sky, 1, 2);
      scene.fog.near = d + (nearShot ? 2.4 : 5);
      scene.fog.far = d + (nearShot ? Math.max(14, d * 0.68) : Math.max(28, d * 0.62));
    },
    advance(t) {
      motionList.forEach((f) => f(t));
      lights.forEach(
        (l, i) =>
          (l.intensity = (fair ? 9 : 5) + 0.46 * sin(t * (2.9 + i) + i * 1.72) + 0.37 * sin(7.5 * t + i))
      );
      starts.forEach(([x, z, a, v], i) => {
        const u = t * v + a;
        dots[i * 3] = x + sin(u) * 0.86;
        dots[i * 3 + 1] = 1.67 + 1.41 * sin(u * 1.72);
        dots[i * 3 + 2] = z + cos(u * 0.91);
      });
      dust.attributes.position.needsUpdate = true;
    }
  };
}

// The offline sight baker calls this same builder without kit, textures or a GPU.
export function journeyScenery(scene, layout, onRim) {
  const { points, style, paths, overview } = layout.realm,
    { cols: W, rows: H } = layout.grid;
  const r = random(layout.id),
    b = new Batch(),
    fire = new Batch(),
    motionList = [];
  const [sky, earth, path, water, glow] = colors[style];
  const fair = style === "fair" || style === "night",
    night = style === "night",
    wood = style === "factory" || style === "wood",
    palace = ["palace", "spire"].includes(style),
    inside = palace || style === "drama" || style === "factory";
  scene.background = new T.Color(sky);
  scene.fog = new T.FogExp2(sky, 0);
  const shade = (c, k) => new T.Color(c).multiplyScalar(k);
  const lamp = (x, y, z, s) => fire.chip(glow, x, y, z, s, s * 1.22, s);
  const relief = Math.max(W, H) / 2 + 4;
  for (const light of scene.children) {
    if (light.isHemisphereLight) {
      light.color.setHex(fair ? 0x929ce8 : 0xb7d4ee);
      light.intensity = 0.93;
    }
    if (!light.isDirectionalLight) continue;
    if (light.castShadow) {
      light.position.set(-23, 39, -22);
      light.intensity = fair ? 1.26 : style === "farm" ? 1.96 : 2.73;
      light.color.setHex(wood || style === "farm" ? 0xffdda8 : 0xb8ceff);
      Object.assign(light.shadow.camera, {
        left: -relief,
        right: relief,
        top: relief,
        bottom: -relief,
        far: 115
      });
      light.shadow.camera.updateProjectionMatrix();
    } else light.intensity *= fair ? 0.61 : 0.82;
  }
  const pads = new Map(points.map((p) => [p.id, p]));
  const isGarden = (x, z) => style === "palace" && z >= 6 && hypot(x, (z - 14) * 1.12) < 15;
  const waterAt = (x, z) => {
    if (fair)
      return (
        Math.abs(x + z * 0.43) > W * 0.435 + sin(z * 0.77) * 1.24 || Math.abs(z) > H * 0.43 + sin(x * 0.6)
      );
    if (style === "bog") return sin(x * 0.46 + z * 0.28) + sin(z * 0.63 + x * 0.16) < 0.53;
    if (wood) return Math.abs(z + H * 0.29 + sin(x * 0.36) * 1.44) < 1.17;
    if (isGarden(x, z)) return Math.abs(z - 14 + cos(x * 0.57) * 1.21) < 0.65;
    return false;
  };
  const near = (x, z, s) => points.some((p) => hypot(x - p.x, z - p.z) < Math.max(p.r, p.d || 0) + s);
  const trails = [];
  for (const sequence of style === "farm" ? [] : paths) {
    const chain = sequence.split("-").map((id) => pads.get(id));
    for (let i = 1; i < chain.length; i++) {
      const a = chain[i - 1],
        d = chain[i],
        dx = d.x - a.x,
        dz = d.z - a.z,
        n = hypot(dx, dz),
        steps = Math.ceil(n * 3);
      for (let j = 0; j <= steps; j++) {
        const t = j / steps,
          x = a.x + t * dx,
          z = a.z + t * dz,
          h = T.MathUtils.lerp(a.h, d.h, t);
        trails.push([x, z]);
        if (a.h || d.h || (inside && near(x, z, -0.19))) continue;
        const track = style === "bog" || style === "factory";
        b.box(
          shade(path, 0.74 + r() * 0.4),
          x,
          h - 0.043,
          z,
          track ? 1.71 : 1.41,
          0.148,
          track ? 0.291 : 0.37,
          [0, Math.atan2(dx, dz), 0]
        );
        if (j % 7 === 0 && track) b.drum(0x56352c, x, h * 0.5 - 0.09, z, 0.2, h + 0.19);
      }
      if (fair && n > 5) {
        const steps = Math.ceil(n * 1.34);
        for (let side of [-1, 1]) {
          const line = [];
          for (let j = 0; j <= steps; j++) {
            const u = j / steps,
              x = a.x + u * dx + (side * 1.55 * dz) / n,
              z = a.z + u * dz - (side * 1.55 * dx) / n,
              y = 2.53 - 0.71 * sin(u * Math.PI);
            line.push([x, y, z]);
            if (j && j % 9 === 0) b.drum(0x533c2a, x, 1.3, z, 0.048, 2.6);
            if (j % 3) lamp(x, y - 0.07, z, 0.057);
            else
              b.chip(j % 2 ? 0xa82d43 : 0x43888e, x, y - 0.16, z, 0.151, 0.22, 0.043, [
                0,
                -Math.atan2(dz, dx),
                0.13
              ]);
          }
          b.cord(0x412f29, line, 0.017, steps);
        }
      }
    }
  }
  b.box(water, 0, -0.565, 0, W, 1.02, H);
  for (let j = 0; j < 4; j++)
    b.box([0x362336, 0x755339, 0xcd9554, 0x413122][j], 0, -0.86 + j * 0.155, 0, W + 0.14, 0.147, H + 0.14);
  if (style === "farm") {
    homestead(b, fire, r, W, H, earth, path);
    return { b, fire, motionList, r, sky, glow, wood, fair, palace };
  }
  // Tile detail follows the same elevations the server uses to seat the figures.
  if (style === "world") prismeer(b, points);
  else
    for (const c of layout.cells) {
      const x = c.x,
        z = -c.y,
        h = c.z,
        p = pads.get(c.on),
        garden = isGarden(x, z);
      if (!h && waterAt(x, z) && !near(x, z, -0.3)) {
        if (r() < 0.48) b.box(shade(water, 1.63), x, -0.045, z, r() * 0.63 + 0.26, 0.017, 0.024);
        continue;
      }
      const raised = h > 0;
      let base = raised ? path : garden ? 0x4d7041 : earth;
      if (style === "bog" && p.prop === "viaduct" && h === 2.4) {
        b.box(0x756b56, x, h - 0.18, z, 0.989, 0.34, 1);
        if (z === p.z && Math.abs(x - p.x) % 3 === 0) {
          b.drum(0x91886c, x, h * 0.44, z, 0.43, h, 0.52, 8);
          b.box(0x534a3c, x, h - 0.41, z, 1.53, 0.29, 2.4);
        }
        continue;
      }
      if (raised && palace && p.id.startsWith("P40"))
        base = [0xa34240, 0x3c617f, 0x4b775a, 0x9b8982, 0x554264][p.id.charCodeAt(3) - 97];
      b.box(
        shade(base, (raised ? 0.78 : 0.87) + r() * (raised ? 0.42 : 0.26)),
        x,
        (h - 0.082) / 2 - 0.006,
        z,
        raised ? 0.987 : 1,
        h + 0.078,
        1
      );
      if (raised && inside && !trails.some(([u, v]) => hypot(u - x, v - z) < 0.7)) {
        const col = (dx, dz) => layout.cells[(z + dz + (H - 1) / 2) * W + x + dx + (W - 1) / 2]?.z;
        for (const [dx, dz] of [
          [0, -1],
          [1, 0],
          [-1, 0],
          [0, 1]
        ]) {
          if (col(dx, dz) === h || trails.some(([u, v]) => hypot(u - x, v - z) < 1.36)) continue;
          // A cutaway wall is low on the near side to leave room for the camera.
          onRim?.(x, z, h, dx, dz);
          const side = dz === 1 ? 0.26 : 0.67;
          b.box(
            shade(path, 0.76),
            x + 0.46 * dx,
            h + side / 2,
            z + 0.46 * dz,
            dx ? 0.13 : 1,
            side,
            dz ? 0.13 : 1
          );
          b.box(
            shade(path, 1.35),
            x + 0.46 * dx,
            h + side,
            z + 0.46 * dz,
            dx ? 0.17 : 1,
            0.08,
            dz ? 0.17 : 1
          );
        }
      } else if (!raised && (!inside || garden || wood)) {
        if (!trails.some(([u, v]) => hypot(u - x, v - z) < 1.07))
          for (let i = 0; i < 3; i++)
            b.chip(
              shade(base, 0.67 + r() * 0.91),
              x + r() - 0.5,
              0.009,
              z + r() - 0.5,
              0.12 + r() * 0.25,
              0.023,
              0.091 + r() * 0.22,
              [0, r() * 4, 0]
            );
      }
    }
  if (style !== "world")
    for (let i = 0; i < W * H * 0.26; i++) {
      const x = (r() - 0.5) * (W - 1),
        z = (r() - 0.5) * (H - 1);
      if (
        near(x, z, 1.34) ||
        trails.some(([u, v]) => hypot(u - x, v - z) < 1.34) ||
        (inside && !wood && !isGarden(x, z))
      )
        continue;
      if (waterAt(x, z)) {
        if (style === "bog")
          for (let j = 0; j < 5; j++)
            b.beam(0x929655, [x, 0, z], [x + r() - 0.5, r(), z + r() - 0.5], 0.024, 0.012);
        continue;
      }
      if (style === "mountain") {
        for (let j = 0; j < 4; j++)
          b.chip(
            j % 2 ? 0x675c73 : 0x454860,
            x + r(),
            0.38,
            z + r(),
            0.49 + r() * 0.7,
            0.42 + r() * 2,
            0.82,
            [0.12, r(), 0.18]
          );
      } else if (r() < (wood ? 0.52 : fair ? 0.13 : 0.25))
        oak(
          b,
          r,
          x,
          0,
          z,
          (fair ? 1 : 1.53) + r() * (wood ? 3 : 1.67),
          wood ? 0x848437 : 0x586952,
          style === "bog" || night
        );
      else
        for (let j = 0; j < 6; j++)
          b.chip(
            j === 0 && fair ? 0xe9a64b : 0x6a764b,
            x + r() - 0.5,
            0.073,
            z + r() - 0.5,
            0.109,
            0.114 + r() * 0.15,
            0.059,
            [0, r() * 4, r() * 0.31]
          );
    }
  for (const p of points) {
    const start = b.pos.length;
    const motion = (batch, apply) => {
      const mesh = batch.mesh(),
        pivot = new T.Group();
      pivot.position.set(p.x, p.h, p.z);
      pivot.add(mesh);
      scene.add(pivot);
      mesh.castShadow = false;
      motionList.push((t) => apply(mesh, t));
    };
    const ctx = {
      b,
      r,
      p,
      style,
      motion,
      night,
      overview,
      bulb: (x, y, z, s) => lamp(p.x + x, p.h + y, p.z + z, s)
    };
    if (p.prop === "ornithopter") {
      for (const s of [-1, 1]) {
        for (let j = 0; j < 4; j++)
          b.chip(
            j % 2 ? 0xa78a51 : 0xc2a575,
            s * (0.57 + j * 0.17),
            0.54,
            j * 0.21 - 0.45,
            1.05,
            0.08,
            0.23,
            [0.083, -s * 0.43, s * 0.24]
          );
        b.beam(0x56372b, [0, 0.36, 0], [1.86 * s, 0.964, -0.36], 0.068);
      }
      b.seed(0x614037, 0, 0.37, 0, 0.43, 0.32, 1.13);
    } else if (!festival(ctx) && !countryside(ctx)) room(ctx);
    shift(b, start, p.x, p.h + 0.017, p.z);
    if (fair || inside) {
      const dx = Math.min(2.1, p.r * 0.78),
        dz = Math.min(1.7, (p.d || p.r) * 0.7);
      for (const s of [-1, 1]) {
        b.drum(0x382526, p.x + s * dx, p.h + 0.49, p.z + dz, 0.042, 0.98);
        b.drum(0xa87239, p.x + s * dx, p.h + 1.26, p.z + dz, 0.18, 0.21, 0);
        lamp(p.x + s * dx, p.h + 1.08, p.z + dz, 0.131);
      }
    }
  }
  return { b, fire, motionList, r, sky, glow, wood, fair, palace };
}
