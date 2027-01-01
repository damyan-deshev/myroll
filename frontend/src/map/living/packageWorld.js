import { lake } from "./wetland.js";
import * as T from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { release, miniatures } from "./scenery.js";
import { weather } from "./downfall/patina.js";
import { gradePiece } from "./fog.js";
import { prepareLights } from "./renderWork.js";
import { carveHero } from "./hero.js";

// All models are self-contained. No URI from a book is a fetch target.
async function glb(url, signal, audience) {
  const response = await fetch(url + (audience ? "?audience=true" : ""), { signal });
  if (!response.ok) throw Error("Missing published model");
  const manager = new T.LoadingManager();
  manager.setURLModifier((path) => {
    if (!path.startsWith("blob:")) throw Error("External model resource");
    return path;
  });
  const model = await new GLTFLoader(manager).parseAsync(await response.arrayBuffer(), "");
  if (signal.aborted) {
    release(model.scene);
    throw new DOMException("Cancelled", "AbortError");
  }
  model.scene.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = !o.material?.transparent;
      o.receiveShadow = true;
    }
  });
  return model;
}

export function portableFigures(world, unit, signal, audience, invalidate, fail) {
  const cache = new Map();
  const create = world.create;
  world.create = (t) => {
    if (!/^piece-[a-f0-9]{64}$/.test(t.miniature)) return create(t);
    const piece = new T.Group();
    piece.scale.setScalar(Math.min(t.width, t.height) / unit);
    let live = true,
      own;
    if (!cache.has(t.miniature)) {
      cache.set(
        t.miniature,
        glb("/api/figures/" + t.miniature + "/model", signal, audience).then((m) => {
          world.templates.push(m.scene);
          return m.scene;
        })
      );
    }
    cache
      .get(t.miniature)
      .then((template) => {
        if (!live || signal.aborted) return;
        const body = template.clone(true);
        const mats = [];
        body.traverse((o) => {
          if (!o.isMesh || t.style.opacity >= 1) return;
          const material = (o.material = o.material.clone());
          material.transparent = true;
          material.opacity *= t.style.opacity;
          mats.push(material);
        });
        own = {
          piece: body,
          dispose() {
            mats.forEach((m) => m.dispose());
          }
        };
        prepareLights(body);
        gradePiece(own, t.tone);
        piece.add(body);
        invalidate();
      })
      .catch((e) => {
        if (live && !signal.aborted) fail(e);
      });
    return {
      piece,
      dispose() {
        live = false;
        own?.dispose();
      }
    };
  };
}

// Pooled lights and a shared clock keep camera motion and drag independent of ambience.
export async function packageWorld(scene, layout, payload, signal, invalidate) {
  const { effects: fx, audience } = layout.pack;
  const { cols, rows, pxPerCell } = layout.grid;
  const url = "/api/boards/" + layout.id;
  const [kit, model, ...extras] = await Promise.all([
    miniatures(signal, invalidate, undefined, 1 / pxPerCell),
    glb(url + "/model", signal, audience),
    ...(payload.decor ?? []).map((sha) => glb(url + "/decor/" + sha, signal, audience))
  ]);
  const root = model.scene;
  const worn = new Set();
  root.traverse((o) => {
    if (
      fx.patina &&
      o.isMesh &&
      o.material?.isMeshStandardMaterial &&
      o.geometry.attributes.color &&
      !worn.has(o.material)
    ) {
      weather(o, fx.patina);
      worn.add(o.material);
    }
  });
  scene.add(root, ...extras.map((m) => m.scene));
  const groups = Object.entries(fx.layers).map(([name, value]) => [root.getObjectByName(name), value]);
  const mixer = new T.AnimationMixer(root);
  for (const clip of model.animations) mixer.clipAction(clip).play();
  const sky = new T.Color(fx.sky);
  scene.background = sky;
  scene.fog = new T.Fog(sky, 30, 70);
  const key = scene.children.find((o) => o.isDirectionalLight && o.castShadow);
  const pool = Array.from({ length: Math.min(6, fx.lights.length) }, () => {
    const p = new T.PointLight(0xffc478, 1, 7);
    scene.add(p);
    return p;
  });
  let roof = false,
    layer,
    others = [],
    rule,
    near = false;
  const time = { value: 0 };
  if (fx.wetland) {
    const [x, z, wide] = fx.wetland;
    const bed = new T.Group();
    bed.position.set(x, 0, z);
    scene.add(bed);
    lake(bed, time, { value: wide });
  }
  function refresh() {
    const veil = rule ?? near;
    for (const [object, mode] of groups)
      if (object) {
        object.visible =
          mode === "cover"
            ? roof && veil
            : mode === "roof"
              ? roof
              : mode === "open"
                ? !roof
                : mode === "veil"
                  ? veil
                  : mode === "mist"
                    ? !veil
                    : mode === layer || others.includes(mode) || !layer;
      }
  }
  const count = fx.dust ? Math.min(1550, Math.ceil(cols * rows * 0.58)) : 0;
  const geom = new T.BufferGeometry();
  const pos = new T.BufferAttribute(new Float32Array(count * 3), 3);
  geom.setAttribute("position", pos);
  const motes = new T.Points(
    geom,
    new T.PointsMaterial({
      color: 0xffd692,
      size: 0.046,
      transparent: true,
      opacity: 0.68,
      blending: T.AdditiveBlending,
      depthWrite: false
    })
  );
  motes.frustumCulled = false;
  scene.add(motes);
  const seeds = Array.from({ length: count }, () => [
    (Math.random() - 0.5) * cols,
    (Math.random() - 0.5) * rows,
    Math.random() * 6.28,
    Math.random() * 0.32 + 0.14
  ]);
  let water;
  if (fx.water != null) {
    const material = new T.MeshStandardMaterial({
      color: 0x366967,
      metalness: 0.18,
      roughness: 0.29,
      transparent: true,
      opacity: 0.87
    });
    const grid = new T.PlaneGeometry(cols, rows, Math.min(cols * 4, 170), Math.min(rows * 4, 110));
    grid.rotateX(-Math.PI / 2);
    water = new T.Mesh(grid, material);
    water.position.y = fx.water;
    water.receiveShadow = true;
    scene.add(water);
  }
  return {
    statics: [root, ...extras.map((m) => m.scene)],
    templates: Object.values(kit.pieces),
    create(t) {
      if (t.miniature !== "hero" || !t.carving) return kit.create(t);
      const piece = new T.Group();
      piece.add(carveHero(t.carving));
      piece.scale.setScalar(Math.min(t.width, t.height) / pxPerCell);
      return {
        piece,
        dispose() {
          release(piece);
        }
      };
    },
    shot(p) {
      layer = p?.layer;
      others = p?.alsoLayers ?? [];
      near = p?.reveal ?? false;
      refresh();
    },
    sight(field) {
      rule = field?.veils?.length ? field.veils[0] > 0 : undefined;
      refresh();
    },
    toggleRoofs() {
      roof = !roof;
      refresh();
    },
    sync(view, _, camera, aim) {
      const d = aim.distanceTo(camera.position);
      scene.fog.near = d + 1.5;
      scene.fog.far = d + Math.max(14, d * 0.78) * (1.43 - fx.mist);
      const s = T.MathUtils.clamp(d * 0.92, 9, 65);
      key.position.copy(aim).add(new T.Vector3(-6, 16, -4));
      key.target.position.copy(aim);
      key.target.updateMatrixWorld();
      Object.assign(key.shadow.camera, { left: -s, right: s, top: s, bottom: -s, near: -s, far: s + 35 });
      key.shadow.camera.updateProjectionMatrix();
      const dist = ([x, y, z]) => (x - aim.x) ** 2 + (y - aim.y) ** 2 + (z - aim.z) ** 2;
      const best = fx.lights.slice().sort((a, b) => dist(a) - dist(b));
      pool.forEach((lamp, i) => {
        const [x, y, z, color, intensity, radius] = best[i];
        lamp.position.set(x, y, z);
        lamp.color.setHex(color);
        lamp.distance = radius;
        lamp.userData.base = intensity;
      });
    },
    advance(t) {
      time.value = t;
      if (model.animations.length) mixer.setTime(t);
      pool.forEach((p, i) => {
        p.intensity =
          p.userData.base * (1 + 0.064 * Math.sin(t * (3 + i * 0.3) + i) + 0.04 * Math.sin(t * 7.9 - i));
      });
      for (let i = 0; i < count; i++) {
        const [x, z, a, v] = seeds[i],
          u = t * v + a;
        pos.setXYZ(i, x + Math.sin(u), 1.81 + 1.52 * Math.sin(1.34 * u + a), z + Math.cos(u * 0.78));
      }
      pos.needsUpdate = true;
      if (water) {
        const g = water.geometry,
          p = g.attributes.position;
        for (let i = 0; i < p.count; i++) {
          const x = p.getX(i),
            z = p.getZ(i);
          p.setY(
            i,
            0.029 * Math.sin(2.4 * x + z + t * 1.14) +
              0.018 * Math.cos(4.6 * z - 1.6 * t + 0.7 * Math.sin(x)) +
              0.009 * Math.sin(7 * x + 1.8 * z + 2.42 * t)
          );
        }
        p.needsUpdate = true;
        g.computeVertexNormals();
      }
    }
  };
}
