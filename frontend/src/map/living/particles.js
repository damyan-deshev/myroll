import * as T from "three";
import { wind } from "./motion.js";
const { sin, cos, PI } = Math;
// Each particle is born at a particular emitter. Its next lifetime is randomized
// once it dies. All positions are integrated, including at the frame of a drop.
export function currents(scene, sources, soft, R) {
  const make = (count, type) => {
    const geometry = new T.BufferGeometry(),
      p = new T.BufferAttribute(new Float32Array(count * 3), 3),
      color = new T.BufferAttribute(new Float32Array(count * 3), 3);
    geometry.setAttribute("position", p.setUsage(T.DynamicDrawUsage));
    geometry.setAttribute("color", color.setUsage(T.DynamicDrawUsage));
    const ash = new T.Points(
      geometry,
      new T.PointsMaterial({
        vertexColors: true,
        map: soft,
        transparent: true,
        size: type === "runes" ? 3.88 : 3.26,
        depthWrite: false,
        blending: T.AdditiveBlending,
        sizeAttenuation: false,
        toneMapped: false
      })
    );
    ash.frustumCulled = false;
    ash.renderOrder = 6;
    scene.add(ash);
    return { p, color, ash };
  };
  const glow = make(824, "embers"),
    runes = make(164, "runes"),
    sprites = [];
  const smokeGeometry = new T.PlaneGeometry(1, 1);
  const smokeMat = new T.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: T.DoubleSide,
    forceSinglePass: true,
    toneMapped: false,
    vertexShader: `
    varying vec2 v;varying vec3 tint;
    void main(){v=uv;tint=instanceColor;vec4 p=instanceMatrix*vec4(0.,0.,0.,1.);vec4 center=modelViewMatrix*p;
     center.xy+=mat2(instanceMatrix)*position.xy;
     gl_Position=projectionMatrix*center;}
  `,
    fragmentShader: `
    varying vec2 v;varying vec3 tint;
    float hash(vec2 p){vec3 q=fract(p.xyx*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
    float n(vec2 p){vec2 i=floor(p);vec2 f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
    void main(){vec2 p=v-.5;float u=n(5.1*v+tint.b)+n(12.*v+3.1*tint.b)*.62+n(v*23.)*.31;
     float a=tint.r*(1.-smoothstep(.085,.49,length(p)))*clamp((u-.39)*1.17,0.,1.);
     gl_FragColor=vec4(mix(vec3(.175,.204,.279),vec3(.97,.41,.122),tint.g),a);}
  `
  });
  const puff = new T.InstancedMesh(smokeGeometry, smokeMat, 126);
  puff.frustumCulled = false;
  puff.renderOrder = 4;
  scene.add(puff);
  const tmp = new T.Object3D(),
    tint = new T.Color();
  function spawn(p, start = false) {
    const k = p.k,
      fire = k < sources.length,
      spirit = p.role === "mote",
      smoke = p.role === "smoke",
      a = R() * 2 * PI;
    const [x, y, z, lev] = fire ? sources[k] : [0, 0, 0, 0];
    const rad = R() * (fire ? 0.365 : 0.86);
    if (spirit) {
      p.x = 1 + 0.64 * cos(a) * R();
      p.y = 5.1 + R() * 1.34;
      p.z = -7.65 + R() * 0.38;
      p.level = 2;
    } else if (fire) {
      p.x = x + cos(a) * rad;
      p.y = y - 0.26 + R() * 0.29 + (smoke ? 0.66 : 0);
      p.z = z + sin(a) * rad;
      p.level = lev;
    } else {
      const north = k % 4 === 0 || k % 7 === 0;
      p.x = north ? 22 * R() - 11 : (R() < 0.5 ? -1 : 1) * (7.21 + R() * 3.92);
      p.y = -0.83;
      p.z = north ? (R() < 0.5 ? -1 : 1) * (7.92 + R() * 1.12) : R() * 17.4 - 8.5;
      p.level = 0;
    }
    p.vx = (R() - 0.5) * (smoke ? 0.21 : 0.73);
    p.vz = (R() - 0.5) * 0.49;
    p.ttl = smoke
      ? 2.45 + R() * 3.62
      : spirit
        ? 1.8 + R() * 2.2
        : fire
          ? 0.48 + R() * 1.31
          : 1.04 + R() * 3.06;
    p.vy = smoke
      ? 0.47 + R() * 0.56
      : spirit
        ? 0.26 + R() * 0.48
        : fire
          ? 0.61 + R() * 1.69
          : 0.72 + R() ** 2 * 2.7;
    p.age = start ? p.ttl * R() : 0;
    p.seed = R() * 219;
    p.spin = (R() - 0.5) * 1.28;
    p.brightness = 0.45 + R() * 0.94;
    if (start) {
      p.x += p.vx * p.age;
      p.z += p.vz * p.age;
      p.y += p.vy * p.age * 0.79;
    }
  }
  for (const [role, N] of [
    ["spark", glow.p.count],
    ["mote", runes.p.count],
    ["smoke", puff.count]
  ]) {
    for (let i = 0; i < N; i++) {
      const p = { role, i, k: i % (role === "smoke" ? 15 : 37) };
      spawn(p, true);
      sprites.push(p);
    }
  }
  let last = -1;
  return function float(t, level, display = true) {
    const dt = last < 0 ? 0 : Math.min(0.083, t - last);
    last = t;
    puff.visible = display;
    runes.ash.visible = glow.ash.visible = display;
    if (!display) return;
    for (let p of sprites) {
      p.age += dt;
      if (p.age >= p.ttl) spawn(p);
      const v = p.age / p.ttl,
        f = p.seed,
        smoke = p.role === "smoke",
        spirit = p.role === "mote";
      const gust = wind(p.x, p.z, t - p.age * 0.12);
      p.x += dt * (p.vx + gust * (smoke ? 1.13 : 0.77) + 0.12 * sin(2.06 * p.y + f + t * 2.4));
      p.y += dt * (p.vy + sin(t * 3 + f) * 0.104 - (smoke || spirit ? 0 : v * 0.82));
      p.z += dt * (p.vz + 0.13 * cos(p.y * 1.17 - f + t * 1.61));
      const visible = level < 0 || level === p.level;
      const amp = visible ? Math.min(1, v * 7) * (1 - v) ** 1.39 * p.brightness : 0;
      if (smoke) {
        let size = 0.52 + v * (p.k < sources.length ? 2.27 : 3.8);
        tmp.position.set(p.x, p.y, p.z);
        tmp.rotation.z = f + p.age * p.spin;
        tmp.scale.set(size, size * 1.23, 1);
        tmp.updateMatrix();
        puff.setMatrixAt(p.i, tmp.matrix);
        puff.setColorAt(p.i, tint.setRGB(amp * 0.185, 0.82 * (1 - v) ** 3, f * 0.065));
      } else {
        const target = spirit ? runes : glow;
        target.p.setXYZ(p.i, p.x, p.y, p.z);
        const k = amp * (1.31 + 0.42 * sin(t * 7.23 + f) + 0.21 * cos(f * 0.09 + t * 12.7));
        if (spirit) target.color.setXYZ(p.i, k * 0.124, k * 0.77, k * 1.67);
        else target.color.setXYZ(p.i, k * 1.47, k * (0.61 - 0.43 * v), k * 0.063);
      }
    }
    for (const cloud of [glow, runes]) {
      cloud.p.needsUpdate = cloud.color.needsUpdate = true;
    }
    puff.instanceColor.needsUpdate = true;
    puff.instanceMatrix.needsUpdate = true;
  };
}
