import * as T from "three";
import { glowTex } from "./lighting.js";

import { whitewater, pool } from "./whitewater.js";

const { PI, sin, cos } = Math;

export function cascade(tools, rock, tufts, clock) {
  const { scene, R, layout, part, water } = tools;
  const x = 2.1 - layout.grid.cols / 2,
    z = -layout.grid.rows / 2 - 0.24;
  const h = 4.12 + R() * 1.86,
    reach = 2.3 + R() * 0.92,
    width = (water.name === "fork" ? 2.45 : 1.9) + R() * 0.67;
  const stone = 0x46514f,
    moss = 0x567138,
    sand = 0x8e876f;
  function fir(u, v, w, s) {
    part("shaft", "matte", 0x53432e, u, v + s * 0.95, w, 0.21 * s, 2.1 * s, 0.21 * s);
    for (let i = 0; i < 5; i++) {
      const radius = s * (1.18 - 0.17 * i) * (0.85 + 0.28 * R());
      part(
        "spike",
        "matte",
        i % 2 ? 0x224d34 : 0x366341,
        u,
        v + s * (0.82 + i * 0.31),
        w,
        radius,
        1.12 * s,
        radius,
        R() * PI,
        0.16 * (R() - 0.5)
      );
    }
  }
  // The headwall and cascades sit outside the movement graph.
  for (let i = -4; i <= 6; i++) {
    const u = x + i * 1.14;
    const tall = h * (0.85 + R() * 0.33) * Math.max(0.25, 1 - Math.max(0, i - 2) * 0.19);
    const depth = z - 1.6 - R() * 0.74;
    // Enclose the upstream end of the simulation in a notch.
    rock(u, -0.67, depth, 2.5, (Math.abs(i) <= 1 ? Math.max(h * 1.14, tall) : tall) + 0.57, 3, stone, moss);
    if (Math.abs(i) > 1) fir(u, tall - 0.25, depth, 0.46 + R() * 0.85);
    for (let j = 0; j < 3; j++)
      rock(
        u + R() * 0.92 - 0.45,
        -0.66,
        z - 0.9 + R() * 0.66,
        1.05 + R(),
        0.7 + tall * (0.41 + 0.36 * R()),
        1.8,
        stone,
        R() > 0.4 ? moss : sand
      );
  }
  // Jagged side wall falls away downriver, leaving the full meadow clear.
  for (let i = 0; i < 17; i++) {
    const u = -layout.grid.cols / 2 - 0.38 - R() * 0.78,
      v = z + 0.5 + i * 1.04;
    const height = Math.min(6.31, 0.64 + (h - 0.44) * Math.exp(-i * 0.26) * (0.76 + R() * 0.67) + R() * 0.92);
    rock(u, -0.69, v, 2.7, height + 0.69, 2.17, stone, moss);
    if (R() > 0.39) fir(u, height - 0.15, v, 0.49 + R() * 0.66);
    if (i < 11) rock(u + 0.65, -0.48, v, 0.78 + R(), height * 0.62 + 0.48, 1.66, stone, moss);
    for (let j = 0; j < 9; j++) tufts.push([u + (R() - 0.5) * 1.3, height - 0.17, v + R() - 0.5, 0.74 + R()]);
  }
  rock(x, -0.61, z - 0.83, 3.54, h * 0.84 + 0.46, 2.44, stone, 0x457a63, true);
  for (const s of [-1, 1]) {
    const edge = x + s * (width * 0.5 + 0.47);
    rock(edge, -0.49, z + 0.03, 1.38, h * (1.03 + 0.23 * R()) + 0.49, 1.86, stone, moss);
    rock(edge + s * 0.13, -0.39, z + 0.85, 1.58, h * (s < 0 ? 0.74 : 0.53), 1.79, stone, moss);
    for (let i = 0; i < 6; i++) {
      const u = edge + s * R() * 0.64;
      rock(u, -0.2, z + 1 + R() * 1.47, 0.72 + R(), 0.4 + R() * 2.1, 1.2, stone, sand);
    }
  }
  const impactX = x + 0.19,
    impactZ = z + reach * 1.08;
  pool(scene, clock, impactX, impactZ, 2.24, R() * 31);
  const advance = whitewater(tools, clock, x, h, z, width, reach);
  if (water.name === "fork") {
    rock(x - 0.04, -0.38, z + 0.52, 0.79, h * 1.04, 1.41, stone, moss);
  } else if (water.name === "shelf") {
    rock(x, -0.34, z + 1.01, 2.35, h * 0.57, 1.7, stone, sand);
  }
  for (let j = 0; j < 44; j++) {
    const a = R() * 2 * PI,
      u = impactX + cos(a) * (1.57 + R() * 0.64),
      v = impactZ + sin(a) * (1.16 + R() * 0.85);
    if (v > impactZ + 0.35 && u > impactX - 1.6) continue;
    rock(u, -0.12, v, 0.25 + R() * 0.68, 0.16 + 0.8 * R(), 0.25 + R() * 0.75, stone, moss);
  }
  const mist = [],
    texture = glowTex();
  for (let i = 0; i < 25; i++) {
    const sprite = new T.Sprite(
      new T.SpriteMaterial({
        map: texture,
        color: 0xd9fbff,
        transparent: true,
        depthWrite: false,
        blending: T.AdditiveBlending
      })
    );
    sprite.renderOrder = 3;
    scene.add(sprite);
    mist.push({
      sprite,
      x: impactX + (R() - 0.5) * width * 1.34,
      z: impactZ + 0.66 * R(),
      speed: 0.29 + R() * 0.49,
      phase: R(),
      r: 1.04 + R() * 1.6
    });
  }
  const droplets = Array.from({ length: 470 }, () => ({
    angle: 2 * PI * R(),
    strength: 0.25 + R(),
    offset: R(),
    phase: R(),
    rate: 1.12 + R() * 1.75
  }));
  const coords = new T.BufferAttribute(new Float32Array(droplets.length * 3), 3).setUsage(T.DynamicDrawUsage);
  const spray = new T.Points(
    new T.BufferGeometry().setAttribute("position", coords),
    new T.PointsMaterial({
      color: 0xe9ffff,
      size: 1.44,
      sizeAttenuation: false,
      transparent: true,
      opacity: 0.48,
      depthWrite: false
    })
  );
  spray.frustumCulled = false;
  spray.renderOrder = 4;
  scene.add(spray);
  return (t) => {
    advance(t);
    for (const { sprite, x, z, speed, phase, r } of mist) {
      const f = (t * speed + phase) % 1;
      sprite.position.set(x + (f - 0.5) * 0.8, 0.18 + f * 1.52, z + f * 0.79);
      sprite.material.opacity = 0.074 * sin(PI * f);
      sprite.scale.setScalar(r * (1 + 0.75 * f));
    }
    droplets.forEach(({ angle, strength, offset, phase, rate }, i) => {
      const f = (t * rate + phase) % 1;
      coords.setXYZ(
        i,
        impactX + (offset - 0.5) * width + cos(angle) * f * strength,
        f * (1 - f) * 4.4 * strength,
        impactZ + 0.51 + sin(angle) * f * strength
      );
    });
    coords.needsUpdate = true;
  };
}
