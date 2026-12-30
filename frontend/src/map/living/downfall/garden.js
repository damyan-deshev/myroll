import * as T from "three";
import { random, tau } from "./craft.js";
import { ageGarden, atTheDoor } from "./rooms.js";
import { cloud } from "./marsh.js";

// The south door and beds share B6's grid with the indoor cutaway.
// x, south, height, vertical half-frame, bearing, pitch, camera distance.
// Matched to the two cameras in scripts/bavlorna_garden.py.
export const gardenShots = {
  south: [1, 3 - 0.57, 4.5 + 1.66, 1.039, 1.91, -0.165, 0.222, 6.68],
  garden: [1, 3 - 1.42, 4.5 + 2.7, 0.352, 0.374, 0.076, 0.327, 1.69]
};

export function plantGarden(scene, model, z, key, props) {
  const root = model.scene;
  ageGarden(root);
  root.position.set(3, 0, z + 4.5);
  scene.add(root);
  const gates = new T.Group();
  const air = new T.Group();
  const shadow = new T.Group();
  const clock = { value: 0 };
  const existing = scene.children.filter((o) => o.isLight);
  const sky = existing.find((light) => light.isHemisphereLight);
  const strength = existing.map((l) => l.intensity);
  const indoors = scene.background;
  const outside = new T.Color(0x1c2a23);
  const haze = new T.FogExp2(0x526448, 0.047);
  const foliage = new Set();
  for (const mesh of [...root.children]) {
    const name = mesh.name;
    if (/^(Walls|Eaves|Vines|Veil|Lamps)_/.test(name)) gates.add(mesh);
    if (/^Thicket_/.test(name)) shadow.add(mesh);
    mesh.traverse((obj) => {
      if (!obj.isMesh) return;
      const mat = obj.material;
      obj.castShadow = !/_(Lamp|Pane|Honey|Sedge|Water)$/.test(name);
      obj.receiveShadow = true;
      if (/_Sedge$|_Leaf$/.test(name) && !foliage.has(mat)) {
        foliage.add(mat);
        mat.side = T.DoubleSide;
        mat.onBeforeCompile = (shader) => {
          shader.uniforms.seconds = clock;
          shader.vertexShader =
            "uniform float seconds;\n" +
            shader.vertexShader.replace(
              "#include <begin_vertex>",
              `
            #include <begin_vertex>
            float phase = position.x*2.7+position.z*3.18;
            float sway = sin(seconds*1.11 + phase) + .4*sin(seconds*2.3 - phase*.33);
            transformed.x += .018*sway*smoothstep(.03,.46,position.y);
            transformed.z += .009*sin(2.*phase+seconds*.74)*smoothstep(.06,.27,position.y);`
            );
        };
      }
    });
  }
  root.add(gates, air, shadow);
  const grime = atTheDoor(root, gates, props);
  const r = random("still water");
  const glow = cloud(air, false);
  const lamps = cloud(gates, false);
  const vapour = cloud(air, true);
  const local = [];
  const anim = [];
  function lamp(x, y, z, color, base, size, phase) {
    const light = new T.PointLight(color, base, size * 2.6, 2);
    light.position.set(x, y, z);
    local.push(light);
    const bloom = y > 1 ? lamps(color) : glow(color);
    bloom.scale.setScalar(size);
    bloom.position.set(x, y, z + 0.04);
    anim.push((t) => {
      const v =
        0.93 +
        0.061 * Math.sin(phase + t * (3.28 + phase * 0.28)) +
        0.032 * Math.sin(phase * 7 + t * 11.4) +
        0.041 * Math.sin(phase * 4 - t * 1.5);
      light.intensity = base * v;
      bloom.material.opacity = 0.32 * v;
    });
  }
  lamp(-0.13, 1.11, 0.21, 0xe19541, 5.2, 2.4, 1.8);
  lamp(-0.022, 1.16, -1.53, 0xa8c955, 1.22, 1.24, 2.4);
  lamp(1.12, 1.45, 0.665, 0xff913c, 3.04, 1.4, 3.8);
  lamp(-2.42, 1.4, 0.344, 0xff9f46, 1.94, 1.88, 5.1);
  lamp(-3.5, 1.33, 0.728, 0xff9737, 1.56, 1.04, 6.7);
  lamp(-1.952, 0.43, 2.94, 0xffad5d, 0.87, 0.65, 9.3);
  const fill = new T.PointLight(0x82cbbc, 1.86, 4.9);
  fill.position.set(-1.37, 1.96, 3.64);
  air.add(...local, fill);
  for (let j = 0; j < 15; j++) {
    const mist = vapour(0x97a268, false),
      a = r() * tau;
    const x = r() * 10 - 5,
      h = 0.07 + r() * 0.24,
      v = 0.104 + r() * 0.121;
    mist.scale.set(2 + r() * 5, 0.31 + r() * 0.34, 1);
    anim.push((t) => {
      mist.material.opacity = 0.092 * (0.68 + 0.29 * Math.sin(t * v + a));
      mist.position.set(
        x + 1.6 * Math.sin(a + v * t),
        h + 0.055 * Math.sin(0.82 * t + a),
        0.79 + (j % 5) * 0.8
      );
    });
  }
  for (let i = 0; i < 42; i++) {
    const mote = glow(i % 4 ? 0xffcc66 : 0xc2ecb2);
    const a = r() * tau,
      x = r() * 8.6 - 4.3,
      y = r() * 1.7 + 0.12,
      z = 0.6 + 2.94 * r(),
      speed = 0.44 + 0.74 * r();
    mote.scale.setScalar(0.024 + r() * 0.043);
    anim.push((t) => {
      const s = t * speed;
      mote.material.opacity = 0.18 + 0.71 * Math.pow(Math.max(0, Math.sin(s + a)), 2);
      mote.position.set(
        x + 0.29 * Math.sin(s + a),
        y + 0.116 * Math.cos(s * 1.4 - a),
        z + 0.18 * Math.sin(s * 0.76 - a)
      );
    });
  }
  let on = false;
  return {
    root,
    focus(floor, exterior) {
      root.visible = !floor || floor === 1;
      on = air.visible = shadow.visible = gates.visible = exterior;
      scene.background = on ? outside : indoors;
      existing.forEach((l, i) => {
        l.intensity = on
          ? l === key
            ? 2.56
            : l.isHemisphereLight
              ? 0.85
              : i === 2
                ? 0.48
                : 0.14
          : strength[i];
      });
      if (on) {
        key.position.set(-2, 7, z + 1);
        key.target.position.set(2, 0, z + 7);
        key.target.updateMatrixWorld();
      }
    },
    sync(camera) {
      const cinema = on && !!camera.isPerspectiveCamera;
      if (on) {
        key.intensity = cinema ? 2.56 : 5.5;
        sky.intensity = cinema ? 0.85 : 2.16;
      }
      scene.fog = cinema ? haze : null;
      // Cut the back wall for a reverse shot. Pawns and plants always occlude.
      gates.visible = cinema && camera.position.z > root.position.z - 0.08;
      shadow.visible = cinema;
      if (cinema) haze.density = 0.515 / Math.max(4, camera.position.distanceTo(root.position));
    },
    advance(t) {
      if (!root.visible) return;
      clock.value = t;
      grime(t);
      if (on) for (const f of anim) f(t);
    }
  };
}
