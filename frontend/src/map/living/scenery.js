import * as T from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { atmosphere } from "./lighting.js";
import { magma } from "./magma.js";
import { rig } from "./motion.js";
import { positions, ground, grid } from "./navigation.js";

export function release(...roots) {
  const resources = new Set();
  for (const root of roots)
    root?.traverse((o) => {
      if (o.isInstancedMesh) resources.add(o);
      if (o.shadow) resources.add(o.shadow);
      if (o.geometry && !o.isSprite) resources.add(o.geometry);
      for (const mat of [o.material].flat())
        if (mat) {
          resources.add(mat);
          for (const t of Object.values(mat)) if (t?.isTexture) resources.add(t);
        }
    });
  for (const resource of resources) resource.dispose();
}

export function lights(scene, renderer, court) {
  renderer.setPixelRatio(Math.min(1.65, devicePixelRatio));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  scene.add(new T.HemisphereLight(0xb4d5ff, 0xff9766, 1.03));
  const key = new T.DirectionalLight(0xb6daff, 3.54);
  key.position.set(-5.4, 14, -3.6);
  key.castShadow = true;
  Object.assign(key.shadow.camera, { left: -16, right: 16, top: 15, bottom: -15, near: 0.1, far: 48 });
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.normalBias = 0.021;
  key.shadow.bias = -0.00023;
  scene.add(key);
  for (let [color, intense, x, y, z] of [
    [0x97beed, 1.26, -6, 9, 10],
    [0xff9967, 1.87, 6, 5, -11]
  ]) {
    const light = new T.DirectionalLight(color, intense);
    light.position.set(x, y, z);
    scene.add(light);
  }
  if (!court) key.shadow.mapSize.set(1024, 1024);
}
const base = "/terrain/obsidian-v1/";
export async function loadGeometry(name, signal, folder = base) {
  const response = await fetch(folder + name + ".glb.gz", { signal });
  if (!response.ok) throw Error("Missing " + name + " geometry");
  const data = await response.arrayBuffer();
  const packed = new Uint8Array(data)[0] === 0x1f;
  const bytes = packed
    ? await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer()
    : data;
  return new GLTFLoader().parseAsync(bytes, "");
}
export async function courtyard(scene, clock, signal, invalidate) {
  const statics = [];
  for (let [x, z, r] of [
    [-2.46, 0.17, 4.2],
    [2.46, 0.17, 4.2],
    [5.75, 7.65, 6.6],
    [-2, -6.7, 1.45],
    [2, -6.7, 1.45],
    [-1.64, 7.83, 6.5],
    [6.45, -4.18, 1.56],
    [-3.3, 3.75, 1.43],
    [-6.47, 5.87, 1.52],
    [3.75, 4.68, 1.52],
    [3.51, 7.83, 6.47]
  ]) {
    const lamp = new T.PointLight(0xff842e, 11, 5.05, 1.73);
    lamp.position.set(x, r, -z);
    lamp.userData.level = r < 2 ? 0 : r < 5 ? 1 : 2;
    scene.add(lamp);
    statics.push(lamp);
  }
  for (const [x, y, z, lev, c, intensity] of [
    [0.5, 1.25, -2, 0, 0x45c6fa, 4.9],
    [1, 6.82, -8.25, 2, 0x49cdff, 18.3],
    [-7.85, -0.35, -1, 0, 0xff3704, 36],
    [7.85, -0.35, 1, 0, 0xff4207, 36],
    [0, -0.55, 8, 0, 0xff3407, 30]
  ]) {
    const lamp = new T.PointLight(c, intensity, 7, 1.77);
    lamp.position.set(x, y, z);
    lamp.userData.level = lev;
    scene.add(lamp);
    statics.push(lamp);
  }
  const [gltf, kit] = await Promise.all([loadGeometry("terrain", signal), miniatures(signal, invalidate)]);
  const lava = magma(clock);
  const { sync, advance } = await atmosphere(scene, statics, kit.pieces, lava, gltf, clock, base);
  for (const o of [...gltf.scene.children]) {
    statics.push(o);
    scene.add(o);
    prepareMaterial(o, lava);
  }
  return { sync, advance, statics, templates: Object.values(kit.pieces), create: kit.create };
}

function prepareMaterial(object, lava) {
  object.traverse((child) => {
    if (!child.isMesh) return;
    const m = child.material;
    if (m.name === "Magma") {
      child.material = lava;
      child.renderOrder = 1;
      return;
    }
    child.receiveShadow = true;
    child.castShadow = true;
    if (m.metalness > 0.49) m.metalness = 0.48;
    if (m.name === "Blue glass" || m.name === "Ruby glass") m.emissiveIntensity = 2.32;
  });
}

// The same four rest meshes work on any map, without loading the courtyard.
export async function miniatures(signal, invalidate, tableUnit, markerUnit) {
  const gltf = await loadGeometry("miniatures", signal);
  const keys = Object.keys(positions);
  const pieces = Object.fromEntries(keys.map((id) => [id, new T.Group()]));
  const anchors = Object.fromEntries(keys.map((id) => [id, ground(positions[id])]));
  for (const o of [...gltf.scene.children]) {
    const id = o.userData.module.slice(5);
    prepareMaterial(o);
    o.position.sub(anchors[id]);
    pieces[id].add(o);
  }
  for (const id of keys) if (!pieces[id].children.length) throw Error("Missing movable " + id);
  function create(token) {
    const model = token.miniature;
    if (!pieces[model]) return marker(token, markerUnit ?? tableUnit, invalidate);
    const piece = pieces[model].clone();
    if (tableUnit)
      piece.scale.setScalar(
        T.MathUtils.clamp((Math.min(token.width, token.height) * tableUnit) / 0.78, 0.3, 3)
      );
    const own = [];
    piece.traverse((o) => {
      if (model !== "chest" && o.isMesh && o.geometry.attributes.position) {
        o.geometry = o.geometry.clone();
        own.push(o.geometry);
      }
      if (o.material && token.style.opacity < 1) {
        o.material = o.material.clone();
        own.push(o.material);
        o.material.transparent = true;
        o.material.opacity *= token.style.opacity;
        if (token.style.opacity === 0) {
          o.visible = false;
          o.castShadow = false;
        }
      }
    });
    const animate =
      model === "chest"
        ? null
        : rig(piece, anchors, ((parseInt(token.id.slice(0, 6), 16) || 0) % 127) * 0.31);
    return {
      piece,
      animate,
      dispose() {
        for (const resource of own) resource.dispose();
      }
    };
  }
  return { pieces, create };
}

export async function tabletop(scene, payload, unit, invalidate, signal) {
  const w = payload.width * unit,
    h = payload.height * unit;
  const [texture, kit] = await Promise.all([
    new T.TextureLoader().loadAsync(payload.asset_url),
    miniatures(signal, invalidate, unit)
  ]);
  texture.colorSpace = T.SRGBColorSpace;
  texture.anisotropy = 8;
  const plane = new T.Mesh(
    new T.PlaneGeometry(w, h),
    new T.MeshStandardMaterial({ map: texture, roughness: 0.92, color: 0xcccccc })
  );
  plane.rotation.x = -Math.PI * 0.5;
  plane.receiveShadow = true;
  scene.add(plane);
  for (const [size, y, depth, color] of [
    [0.06, -0.068, 0.13, 0x211c1a],
    [0.11, -0.16, 0.057, 0xb88952],
    [0.18, -0.34, 0.31, 0x402922],
    [0.08, -0.57, 0.17, 0x150f0e]
  ]) {
    const base = new T.Mesh(
      new T.BoxGeometry(w + size, depth, h + size),
      new T.MeshStandardMaterial({ color, roughness: 0.67, metalness: color === 0xb88952 ? 0.55 : 0 })
    );
    base.position.y = y;
    scene.add(base);
  }
  let overlay, previous;
  function syncGrid(grid) {
    const signature = JSON.stringify(grid);
    if (signature === previous) return;
    previous = signature;
    if (overlay) {
      scene.remove(overlay);
      release(overlay);
      overlay = null;
    }
    invalidate();
    const size = grid.size_px * unit;
    if (!grid.visible || size <= 0) return;
    const points = [];
    for (const [offset, length, across] of [
      [grid.offset_x, w, true],
      [grid.offset_y, h, false]
    ]) {
      const start = ((((offset * unit) % size) + size) % size) - length / 2;
      for (let i = 0; i < 1000 && start + i * size <= length / 2; i++) {
        const c = start + i * size;
        if (across) points.push(c, 0.004, -h / 2, c, 0.004, h / 2);
        else points.push(-w / 2, 0.004, c, w / 2, 0.004, c);
      }
    }
    const geo = new T.BufferGeometry();
    geo.setAttribute("position", new T.Float32BufferAttribute(points, 3));
    overlay = new T.LineSegments(
      geo,
      new T.LineBasicMaterial({
        color: grid.color,
        opacity: grid.opacity,
        transparent: true,
        depthWrite: false,
        toneMapped: false
      })
    );
    scene.add(overlay);
  }
  return {
    sync() {},
    advance() {},
    syncGrid,
    statics: [plane],
    templates: Object.values(kit.pieces),
    create: kit.create
  };
}
function marker(token, unit, invalidate) {
  const piece = new T.Group();
  const r = T.MathUtils.clamp(
    (Math.min(token.width, token.height) * (unit ?? 1 / grid.pxPerCell)) / 2,
    0.12,
    unit ? 1.9 : 0.39
  );
  const tint = token.style.color;
  const portrait = token.asset_url ? new T.TextureLoader().load(token.asset_url, invalidate) : null;
  if (portrait) portrait.colorSpace = T.SRGBColorSpace;
  for (const [size, y, h, color] of [
    [1, 0.1, 0.2, token.style.border_color],
    [0.955, 0.218, 0.088, tint]
  ]) {
    const base = new T.Mesh(
      new T.CylinderGeometry(size * r, size * r, h * r, 40),
      new T.MeshStandardMaterial({ color })
    );
    base.position.y = y * r;
    base.castShadow = true;
    piece.add(base);
  }
  if (portrait) {
    const disc = new T.Mesh(
      new T.CircleGeometry(r * 0.87, 48),
      new T.MeshBasicMaterial({ map: portrait, toneMapped: false })
    );
    disc.rotation.x = -Math.PI * 0.5;
    disc.position.y = 0.27 * r;
    piece.add(disc);
  } else {
    const mat = new T.MeshStandardMaterial({ color: tint, roughness: 0.43 });
    const body = new T.Mesh(new T.CylinderGeometry(0.28 * r, 0.67 * r, 1.04 * r, 28), mat);
    const head = new T.Mesh(new T.SphereGeometry(0.48 * r, 24, 16), mat);
    body.position.y = r * 0.79;
    head.position.y = r * 1.63;
    body.castShadow = head.castShadow = true;
    piece.add(body, head);
  }
  piece.traverse((o) => {
    if (o.material) {
      o.material.opacity = token.style.opacity;
      o.material.transparent = token.style.opacity < 1;
    }
  });
  return {
    piece,
    dispose() {
      release(piece);
    }
  };
}
