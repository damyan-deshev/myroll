import * as T from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { miniatures } from "./scenery.js";
import { lightsAndAir, paintedGround, palette } from "./atlasLight.js";
import { loadRapids } from "./whitewater.js";
import { countryside } from "./relief.js";
import { summit } from "./summit.js";
import { landmarks } from "./atlasSites.js";

const { PI, sin, cos } = Math;

// One draw per geometry/material pair, including all of the small fasteners.
// Grain is anchored to the structure, not the camera or an individual tile.
function masonry(scene, R, bump) {
  const geometries = {
    slab: new RoundedBoxGeometry(1, 1, 1, 1, 0.057),
    box: new T.BoxGeometry(),
    shaft: new T.CylinderGeometry(0.44, 0.5, 1, 12),
    drum: new T.CylinderGeometry(0.5, 0.5, 1, 16),
    taper: new T.CylinderGeometry(0.1, 0.5, 1, 8),
    spike: new T.ConeGeometry(0.5, 1, 8),
    stone: new T.DodecahedronGeometry(0.5),
    leaf: new T.IcosahedronGeometry(0.54, 1),
    facet: new T.OctahedronGeometry(0.5)
  };
  const materials = {
    matte: new T.MeshStandardMaterial({ roughness: 0.79, flatShading: true }),
    stone: new T.MeshStandardMaterial({ roughness: 0.8, bumpMap: bump, bumpScale: 0.036 }),
    metal: new T.MeshStandardMaterial({ roughness: 0.34, metalness: 0.54 }),
    glass: new T.MeshStandardMaterial({ roughness: 0.23, metalness: 0.24, flatShading: true }),
    glow: new T.MeshBasicMaterial({ toneMapped: false })
  };
  materials.stone.onBeforeCompile = (shader) => {
    shader.vertexShader =
      "varying vec3 atlasCoord;\n" +
      shader.vertexShader.replace(
        "#include <project_vertex>",
        `atlasCoord=(instanceMatrix*vec4(transformed,1.)).xyz;
    #include <project_vertex>`
      );
    shader.fragmentShader =
      "varying vec3 atlasCoord;\n" +
      shader.fragmentShader.replace(
        "#include <color_fragment>",
        `
    #include <color_fragment>
    vec3 stone=texture2D(bumpMap,(atlasCoord.xz+atlasCoord.y*vec2(.3,1.))*.32).rgb;
    diffuseColor.rgb*=.69+.67*stone;
    `
      );
  };
  const batches = new Map(),
    tmp = new T.Object3D();
  function part(type, material, color, x, y, z, w, h, d, ry = 0, rz = 0, rx = 0) {
    const key = type + material;
    if (!batches.has(key)) batches.set(key, { type, material, items: [] });
    tmp.position.set(x, y, z);
    tmp.rotation.set(rx, ry, rz, "YXZ");
    tmp.scale.set(w, h, d);
    tmp.updateMatrix();
    const tint = new T.Color(color).multiplyScalar(0.82 + 0.33 * R());
    batches.get(key).items.push([tmp.matrix.clone(), tint]);
  }
  function finish() {
    const group = new T.Group();
    for (const { type, material, items } of batches.values()) {
      const mesh = new T.InstancedMesh(geometries[type], materials[material], items.length);
      items.forEach(([m, c], i) => {
        mesh.setMatrixAt(i, m);
        mesh.setColorAt(i, c);
      });
      mesh.receiveShadow = mesh.castShadow = material !== "glow";
      group.add(mesh);
    }
    scene.add(group);
    return group;
  }
  return { part, finish };
}

export function bridges(tools) {
  const { layout, p, part, glow, feet, R } = tools;
  const { tile, base, trim, fire, wood, family, space } = p;
  const steel = family === "steel",
    fort = family === "keep",
    spire = family === "spire";
  const { cols: w, rows: h } = layout.grid;
  if (!space && layout.style !== "rain") {
    part("box", "stone", base, 0, -0.34, 0, w, 0.66, h);
    part("box", "metal", trim, 0, -0.59, 0, w + 0.08, 0.075, h + 0.08);
    part("box", "matte", base, 0, -0.75, 0, w + 0.18, 0.26, h + 0.18);
  }
  const levels = new Map(),
    posts = new Map();
  const key = (x, z) => x + "," + z;
  for (const c of layout.cells) {
    if (!c.level) continue;
    const k = key(c.x, -c.y);
    if (!levels.has(k)) levels.set(k, []);
    levels.get(k).push(c);
  }
  const sides = [
    [0, 1],
    [1, 0],
    [0, -1],
    [-1, 0]
  ];
  function column(x, z, y, foot) {
    const len = y - foot - 0.28;
    if (len < 0.52) return;
    const r = wood ? 0.17 : steel ? 0.22 : fort ? 0.37 : 0.29;
    tools.onColumn?.(x, z, r, foot, foot + len);
    if (foot === 0) feet.push([x, z, r * 1.33]);
    part(wood ? "box" : "drum", "stone", base, x, foot + 0.088, z, r * 1.85, 0.176, r * 1.85);
    part(wood ? "box" : "shaft", "stone", base, x, foot + len / 2, z, r, len, r);
    for (const q of [0.06, 0.17, 0.81, 0.94]) {
      const m = q === 0.17 || q === 0.81;
      part(
        wood ? "box" : "drum",
        m ? "metal" : "stone",
        m ? trim : tile,
        x,
        foot + q * len,
        z,
        r * (m ? 1.18 : 1.55),
        m ? 0.065 : 0.18,
        r * (m ? 1.18 : 1.55)
      );
    }
    for (let i = 0; i < 4; i++) {
      const a = (i * PI) / 2;
      const dx = Math.round(sin(a)),
        dz = Math.round(cos(a));
      if (
        ![-0.5, 0.5].some((d) =>
          levels.get(key(x + dx * 0.5 + dz * d, z + dz * 0.5 + dx * d))?.some((c) => c.z === y)
        )
      )
        continue;
      part(
        "box",
        wood ? "matte" : "stone",
        base,
        x + sin(a) * 0.23,
        y - 0.6,
        z + cos(a) * 0.23,
        r * 0.75,
        0.8,
        r * 0.8,
        a,
        0,
        0.79
      );
    }
  }
  for (const c of layout.cells) {
    if (!c.level) continue;
    const { x, z: y, on } = c,
      z = -c.y;
    const step = on.startsWith("stair");
    const adjacent = c.next.map((i) => layout.cells[i]);
    const higher = step ? adjacent.find((q) => q.z > y) : null;
    const angle = step ? Math.atan2(higher.x - x, -higher.y - z) : 0;
    part("box", "stone", base, x, y - (step ? 0.31 : 0.21), z, 1, step ? 0.44 : 0.21, 1);
    if (step) {
      part("slab", "stone", tile, x, y - 0.075, z, 0.995, 0.15, 1, angle);
      part(
        "box",
        "metal",
        trim,
        x - sin(angle) * 0.46,
        y - 0.036,
        z - cos(angle) * 0.46,
        0.985,
        0.066,
        0.085,
        angle
      );
      if (!space) {
        for (const d of [-0.35, 0.35]) {
          part(
            "box",
            "stone",
            base,
            x + cos(angle) * d,
            y - 0.49,
            z - sin(angle) * d,
            0.128,
            0.21,
            1.18,
            angle,
            0,
            -0.464
          );
          part(
            "box",
            "metal",
            trim,
            x + cos(angle) * d,
            y - 0.55,
            z - sin(angle) * d,
            0.14,
            0.036,
            1.18,
            angle,
            0,
            -0.464
          );
        }
        if (y === 0.5) feet.push([x, z, 0.56]);
      }
      if (wood || steel) {
        for (const d of [-0.25, 0.25])
          part(
            "box",
            "metal",
            base,
            x + sin(angle) * d,
            y - 0.001,
            z + cos(angle) * d,
            0.99,
            0.013,
            0.024,
            angle
          );
      }
      if (fort || spire) part("box", "stone", base, x, y - 0.29, z, 0.9, 0.42, 1.05, angle);
    } else if (wood || steel) {
      const count = steel ? 5 : 3;
      for (let j = 0; j < count; j++) {
        part(
          "slab",
          steel ? "metal" : "stone",
          tile,
          x,
          y - 0.066,
          z + (j + 0.5) / count - 0.5,
          0.993,
          0.13,
          0.935 / count,
          0,
          0,
          (R() - 0.5) * 0.021
        );
      }
      for (const d of [-0.41, 0.41]) {
        part("box", "metal", base, x + d, y - 0.23, z, 0.12, 0.32, 1);
        part("drum", "metal", trim, x + d, y + 0.005, z, 0.057, 0.024, 0.057);
      }
    } else {
      part("slab", "stone", tile, x, y - 0.09, z, 0.99, 0.18, 0.99);
      if (space || spire) {
        part("box", "metal", trim, x, y + 0.006, z, 0.13, 0.014, 0.13, PI / 4);
        part("box", "glow", fire, x, y + 0.015, z, 0.051, 0.011, 0.051, PI / 4);
      }
    }
    for (const [dx, dz] of sides) {
      const nx = x + dx,
        nz = z + dz;
      if (adjacent.some((v) => v.x === nx && -v.y === nz)) continue;
      if (step && levels.get(key(nx, nz))?.some((v) => v.z === y)) continue;
      const a = Math.atan2(dx, dz),
        xx = x + dx * 0.47,
        zz = z + dz * 0.47;
      part("box", "metal", trim, xx, y - 0.135, zz, 1, 0.063, 0.113, a);
      part("box", "stone", base, xx, y - 0.32, zz, 1, 0.19, 0.16, a);
      if (step) continue;
      if (fort) {
        part("slab", "stone", base, xx, y + 0.16, zz, 1, 0.31, 0.25, a);
        part("slab", "stone", tile, xx, y + 0.44, zz, 0.52, 0.33, 0.23, a);
        part("slab", "stone", tile, xx, y + 0.61, zz, 0.57, 0.084, 0.29, a);
      } else {
        const high = wood ? 0.52 : spire ? 0.59 : 0.39;
        if (wood) {
          for (const d of [-1, 1])
            part(
              "box",
              "matte",
              trim,
              xx + d * dz * 0.24,
              y + high - 0.045,
              zz - d * dx * 0.24,
              0.55,
              0.036,
              0.038,
              a,
              0.185 * d
            );
        } else {
          part("box", "metal", trim, xx, y + high, zz, 1, 0.064, 0.075, a);
          part("box", "stone", base, xx, y + 0.078, zz, 1, 0.15, 0.13, a);
          if (space || spire) part("box", "glow", fire, xx, y - 0.23, zz, 0.71, 0.023, 0.175, a);
          if (steel) {
            part("box", "metal", trim, xx, y + 0.25, zz, 1, 0.031, 0.048, a);
            part("drum", "metal", trim, xx, y - 0.31, zz, 0.171, 1, 0.171, a + 0.5 * PI, 0, 0.5 * PI);
            part("drum", "metal", base, xx, y - 0.31, zz, 0.213, 0.12, 0.213, a + 0.5 * PI, 0, 0.5 * PI);
            part("box", "glow", fire, xx, y - 0.193, zz, 0.45, 0.023, 0.2, a);
          }
        }
        if (space) part("taper", "metal", trim, xx, y - 0.515, zz, 0.18, 0.33, 0.18, 0, PI);
      }
      for (const s of [-1, 1]) {
        const px = nx - dx * 0.5 + dz * s * 0.5,
          pz = nz - dz * 0.5 + dx * s * 0.5;
        const k = key(px, pz) + "," + y;
        if (!posts.has(k)) posts.set(k, { x: px, z: pz, y, dx, dz });
        const post = posts.get(k);
        if (dx !== post.dx || dz !== post.dz) post.corner = true;
      }
    }
  }
  let lit = 0;
  const candidates = [...posts.values()].sort((a, b) => b.y - a.y || Number(!!b.corner) - Number(!!a.corner));
  const lamps = [];
  for (const { x, y, z, corner } of candidates) {
    const litHere = corner && lit < 10 && lamps.every((v) => Math.hypot(x - v.x, z - v.z, y - v.y) > 3.4);
    const high = litHere ? 0.87 : corner ? 0.69 : wood ? 0.56 : 0.47;
    const thick = corner ? 0.155 : 0.082;
    if (!fort || corner) part(wood ? "box" : "shaft", "stone", base, x, y + high / 2, z, thick, high, thick);
    if (corner || !fort) part("drum", "metal", trim, x, y + high, z, thick * 1.5, 0.072, thick * 1.5);
    if (litHere) {
      lamps.push({ x, y, z });
      lit++;
      part("drum", "metal", base, x, y + high + 0.06, z, 0.27, 0.112, 0.27);
      part(
        space || spire ? "facet" : "drum",
        "glow",
        fire,
        x,
        y + high + 0.25,
        z,
        0.16,
        space ? 0.48 : 0.29,
        0.16
      );
      part("spike", "metal", trim, x, y + high + 0.46, z, 0.32, 0.19, 0.32);
      glow(x, y + high + 0.21, z, 0.78, fire, lit <= 2);
    } else if (spire && corner) part("spike", "metal", trim, x, y + high + 0.25, z, 0.28, 0.59, 0.28);
    if (!corner && Math.abs(x * 3 + z) % 4 !== 0) continue;
    // The column sits at grid intersections. Never place a post at a playing centre.
    let foot = 0,
      nearStair = false;
    for (const dx of [-0.5, 0.5])
      for (const dz of [-0.5, 0.5]) {
        for (const b of levels.get(key(x + dx, z + dz)) ?? []) {
          if (b.z >= y) continue;
          if (b.on.startsWith("stair")) nearStair = true;
          foot = Math.max(foot, b.z);
        }
      }
    if (space) {
      if (corner) {
        part("taper", "metal", trim, x, y - 0.76, z, 0.4, 0.91, 0.4, 0, PI);
        part("facet", "glow", fire, x, y - 1.24, z, 0.095, 0.23, 0.095);
      }
    } else if (!nearStair) column(x, z, y, foot);
  }
  if (!tools.onColumn) return trimWork(tools, lamps);
}

// Ornament follows the outer edges of the actual walks. The wind has one
// prevailing direction and independent gusts for each free end.
function trimWork({ layout, scene, p, R, glow, part }, lamps) {
  const updates = [];
  const { style } = layout;
  const { trim, fire } = p;
  const flags = {
    arena: 0xb11e27,
    citadel: 0x2353a0,
    port: 0x227685,
    bazaar: 0xbd3941,
    inn: 0x822031,
    sand: 0x226daa,
    bone: 0x34204e
  };
  if (flags[style]) {
    const cloth = new T.MeshStandardMaterial({ color: flags[style], side: T.DoubleSide, roughness: 0.79 });
    for (const { x, y, z } of lamps.filter((_, i) => i % 3 === 0)) {
      const phase = R() * 7,
        rate = 1.36 + R() * 0.93;
      const geometry = new T.PlaneGeometry(1, 0.8, 10, 5);
      const { position, uv } = geometry.attributes;
      const flag = new T.Mesh(geometry, cloth);
      flag.position.set(x, y + 1.62, z);
      flag.castShadow = true;
      scene.add(flag);
      part("shaft", "metal", trim, x, y + 1.12, z, 0.051, 2.24, 0.051);
      part("facet", "metal", trim, x, y + 2.25, z, 0.13, 0.24, 0.13);
      updates.push((t) => {
        for (let i = 0; i < position.count; i++) {
          const u = uv.getX(i),
            v = uv.getY(i);
          const wave = 0.21 * sin(u * 6 - t * rate * 2 + phase) + 0.087 * cos(u * 10 - t * 4.77 + v * 1.1);
          position.setXYZ(
            i,
            u * (1.21 + 0.047 * cos(t * rate + phase + u)),
            0.48 * v * (1 - u * 0.68) - 0.14 * u + 0.13 * u * wave,
            u * (0.22 + wave + 0.12 * sin(t + phase))
          );
        }
        position.needsUpdate = true;
        geometry.computeVertexNormals();
      });
    }
  }
  if (!layout.boss && (style === "astral" || style === "clockwork" || style === "solar")) {
    // Suspend the instrument behind the upper terrace, away from playable squares.
    const height = layout.cells.reduce((h, c) => Math.max(h, c.z), 0);
    const top = layout.cells.filter((c) => c.z === height);
    const z = -Math.max(...top.map((c) => c.y)) - 1.4;
    const x = top.reduce((sum, c) => sum + c.x, 0) / top.length;
    const y = height + 0.81;
    const orbit = new T.Group();
    orbit.position.set(x, y, z);
    scene.add(orbit);
    const brass = new T.MeshStandardMaterial({
      color: trim,
      metalness: 0.42,
      roughness: 0.26,
      emissive: trim,
      emissiveIntensity: 0.42
    });
    const star = new T.MeshBasicMaterial({ color: fire, toneMapped: false });
    orbit.add(new T.Mesh(new T.IcosahedronGeometry(0.39, 2), star));
    for (let i = 0; i < 3; i++) {
      const r = 0.93 + i * 0.33;
      const hoop = new T.Mesh(new T.TorusGeometry(r, i === 2 ? 0.045 : 0.028, 8, 72), brass);
      const moon = new T.Mesh(new T.SphereGeometry(0.11 + i * 0.027, 14, 9), i % 2 ? star : brass);
      hoop.add(moon);
      moon.position.x = r;
      orbit.add(hoop);
      const phase = R() * 6.28,
        speed = (i % 2 ? 1 : -1) * (0.21 + R() * 0.27);
      updates.push((t) => {
        hoop.rotation.set(
          (i - 1) * 0.84 + 0.24 * sin(t * 0.4 + phase),
          t * speed * 0.27 + phase,
          t * speed,
          "YXZ"
        );
      });
    }
    glow(x, y, z, 1.76, fire, true);
  }
  if (style === "storm") {
    for (const [i, lamp] of lamps.slice(0, 4).entries()) {
      const dest = lamps[i + 1];
      if (!dest) continue;
      const verts = new T.BufferAttribute(new Float32Array(23 * 3), 3).setUsage(T.DynamicDrawUsage);
      const arc = new T.Line(
        new T.BufferGeometry().setAttribute("position", verts),
        new T.LineBasicMaterial({
          color: 0x96edff,
          depthWrite: false,
          transparent: true,
          blending: T.AdditiveBlending
        })
      );
      scene.add(arc);
      arc.frustumCulled = false;
      const phase = R() * 7,
        speed = 0.62 + R() * 0.72;
      updates.push((t) => {
        arc.material.opacity = Math.pow(0.5 + 0.5 * sin(t * speed + phase), 6) * 0.92;
        for (let j = 0; j < verts.count; j++) {
          const k = j / (verts.count - 1),
            q = sin(k * PI);
          verts.setXYZ(
            j,
            T.MathUtils.lerp(lamp.x, dest.x, k) + 0.09 * q * cos(j * 57 + t * 12),
            1.1 +
              T.MathUtils.lerp(lamp.y, dest.y, k) +
              q * (0.74 + 0.18 * sin(j * 114 + t * 32) + 0.096 * sin(j * 13 - t * 25)),
            T.MathUtils.lerp(lamp.z, dest.z, k) + 0.11 * q * sin(j * 71 + t * 17)
          );
        }
        verts.needsUpdate = true;
      });
    }
  }
  return (t) => {
    for (const update of updates) update(t);
  };
}

export async function atlasWorld(scene, payload, layout, clock, signal, invalidate) {
  const loader = new T.TextureLoader();
  const [art, bump, kit, water] = await Promise.all([
    loader.loadAsync(payload.asset_url),
    loader.loadAsync("/terrain/obsidian-v1/rock_boulder_cracked_bump.jpg"),
    miniatures(signal, invalidate, undefined, 1 / layout.grid.pxPerCell),
    layout.landscape === "cliff" ? loadRapids(layout, signal) : undefined
  ]);
  art.colorSpace = T.SRGBColorSpace;
  art.anisotropy = 8;
  bump.wrapS = bump.wrapT = T.RepeatWrapping;
  let seed = parseInt(layout.source.slice(0, 7), 16) || 1;
  const R = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const feet = [];
  const { glow, advance } = lightsAndAir(scene, layout, R);
  const { part, finish } = masonry(scene, R, bump);
  const tools = { layout, water, p: palette(layout.style), scene, R, glow, part, feet };
  const beforeDecoration = scene.children.length;
  const updateSummit = summit(tools);
  const updateSites = landmarks(tools);
  const updateTrim = layout.relief ? countryside(tools, bump, clock) : bridges(tools);
  const ornaments = scene.children.slice(beforeDecoration).filter((part) => part.isMesh || part.isGroup);
  const architecture = finish();
  const ground = paintedGround(scene, art, clock, layout, feet);
  return {
    statics: [ground, architecture, ...ornaments],
    templates: Object.values(kit.pieces),
    create: kit.create,
    sync() {},
    advance(time) {
      advance(time);
      updateSummit?.(time);
      updateSites(time);
      updateTrim?.(time);
    }
  };
}
