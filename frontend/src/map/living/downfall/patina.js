import * as T from "three";
import { Batch, random, tau } from "./craft.js";
import { cloud } from "./marsh.js";

// Continuous across neighbouring planks, even on an instanced mesh. Work in
// table coordinates so changing camera, projection or lens never swims the fibre.
export const stainNoise = `
float pits(vec2 p){
 vec3 q=fract(p.xyx*vec3(.1031,.103,.0973));
 q+=dot(q,q.yzx+33.33);
 return fract((q.x+q.y)*q.z);
}
float tide(vec2 p){
 vec2 i=floor(p),u=fract(p);u=u*u*(3.-2.*u);
 return mix(mix(pits(i),pits(i+vec2(1,0)),u.x),mix(pits(i+vec2(0,1)),pits(i+1.),u.x),u.y);
}
float bloomField(vec2 p){
 return .48*tide(p)+.27*tide(p*2.7)+.16*tide(p*7.9)+.09*tide(p*26.);
}`;

const fibre = `
#include <color_fragment>
vec3 wetP=marshPoint;
vec2 st=wetP.xz+wetP.y*vec2(.65,.87);
float leak=bloomField(st*.81);
float drip=tide(vec2(wetP.x+wetP.z,wetP.y*.18)*12.+leak);
float mould=bloomField(st*4.77+leak*.93);
float pore=tide(st*81.);
float fibre=tide(vec2((wetP.x+.35*wetP.y+leak*.13)*97.,wetP.z*5.+wetP.y*7.));
float decay=mix(leak,mould,.36)+.18*(drip-.5)+.133*(pore-.5);
float damp=smoothstep(.404,.622,decay);
float fuzz=smoothstep(.52,.67,decay)*smoothstep(.41,.84,mould+.21*(fibre-.5));
vec3 dry=diffuseColor.rgb;
float luma=dot(dry,vec3(.266,.62,.114));
dry=mix(dry,vec3(luma)*vec3(.86,1.04,.93),.27);
dry*=.61+.56*fibre+.39*(pore-.5)+.24*(mould-.46);
vec3 slime=mix(vec3(.033,.056,.025),vec3(.235,.237,.091),smoothstep(.46,.79,mould));
dry=mix(dry,dry*vec3(.24,.36,.33),.88*damp);
dry=mix(dry,slime,fuzz*.85);
float film=1.-smoothstep(.31,.44,leak+.18*(pore-.5));
diffuseColor.rgb=mix(diffuseColor.rgb,dry,exposureToRot);
`;
export function weather(mesh, amount = 1) {
  const mat = mesh.material;
  const before = mat.onBeforeCompile;
  const signature = mat.customProgramCacheKey();
  mat.customProgramCacheKey = () => signature + "/blight-v1";
  mat.onBeforeCompile = function (s, gl) {
    before.call(this, s, gl);
    s.uniforms.exposureToRot = { value: amount };
    s.vertexShader =
      "varying vec3 marshPoint;\n" +
      s.vertexShader.replace(
        "#include <project_vertex>",
        `
      #include <project_vertex>
      vec4 specimen=vec4(transformed,1.);
      #ifdef USE_INSTANCING
        specimen=instanceMatrix*specimen;
      #endif
      marshPoint=(modelMatrix*specimen).xyz;
    `
      );
    s.fragmentShader =
      "varying vec3 marshPoint;\nuniform float exposureToRot;\n" +
      stainNoise +
      "\n" +
      s.fragmentShader
        .replace("#include <color_fragment>", fibre)
        .replace(
          "#include <roughnessmap_fragment>",
          `
        #include <roughnessmap_fragment>
        roughnessFactor=mix(roughnessFactor,mix(.844,.347,max(damp*.94,film)),exposureToRot);`
        )
        .replace(
          "#include <normal_fragment_maps>",
          `
        #include <normal_fragment_maps>
        vec3 scrape=vec3(fibre-.5,pore-.5,drip-.5);
        normal=normalize(normal+mat3(viewMatrix)*scrape*(.135+.15*damp)*exposureToRot);`
        );
  };
  return mesh;
}

// All static props share their floor's coordinate frame. Batch identical items
// by shape, not by room, to keep changing the camera cheap.
export function setDress(root, model, seed) {
  const r = random(seed),
    parts = new Map(),
    dummy = new T.Object3D();
  const b = new Batch(),
    glint = cloud(root, false),
    fog = cloud(root, true);
  const updates = [],
    swarm = [];
  function put(name, x, y, z, s = 1, yaw = 0, tilt = 0, lean = 0) {
    dummy.position.set(x, y, z);
    dummy.rotation.set(tilt, yaw, lean, "YXZ");
    if (Array.isArray(s)) dummy.scale.set(...s);
    else dummy.scale.setScalar(s);
    dummy.updateMatrix();
    if (!parts.has(name)) parts.set(name, []);
    parts.get(name).push(dummy.matrix.clone());
  }
  function flies(x, y, z, w = 0.44, count = 15) {
    for (let i = 0; i < count; i++)
      swarm.push([x, y, z, w * (0.29 + r() * 0.71), r() * tau, r() * 3.8 + 1.6]);
  }
  function fumes(x, y, z, w = 1, color = 0x9ba06c, n = 4) {
    for (let i = 0; i < n; i++) {
      const m = fog(color, false),
        a = r() * tau,
        speed = 0.052 + r() * 0.091,
        drag = (r() - 0.53) * 0.94;
      m.material.rotation = a;
      updates.push((t) => {
        const f = (t * speed + a) % 1,
          d = t * speed * 5 + a;
        m.scale.set(w * (0.56 + 0.54 * f), w * (0.27 + 0.54 * f), 1);
        m.material.opacity = (0.103 + 0.029 * Math.cos(a)) * Math.sin(pi * f) ** 2;
        m.position.set(
          x + w * (0.18 * Math.sin(d) + drag * f),
          y + w * f * 0.77,
          z + w * 0.24 * Math.cos(d * 0.72)
        );
      });
    }
  }
  const pi = Math.PI;
  function light(x, y, z, s = 1, color = 0xffa151, power = 0) {
    const bulb = glint(color),
      core = glint(0xffda7c),
      a = r() * tau,
      rate = 2.06 + r() * 2.13;
    bulb.position.set(x, y, z);
    core.position.copy(bulb.position);
    const lamp = power ? new T.PointLight(color, power, s * 3.35, 1.78) : null;
    if (lamp) {
      lamp.position.set(x, y + 0.13 * s, z + 0.19 * s);
      root.add(lamp);
    }
    updates.push((t) => {
      const v =
        0.96 +
        0.11 * Math.sin(t * rate + a) +
        0.047 * Math.sin(t * 8.15 + 4 * a) +
        0.035 * Math.cos(t * 13.8 - a);
      bulb.scale.setScalar(1.95 * s * v);
      bulb.material.opacity = 0.6 * v;
      core.scale.setScalar(0.52 * s * v);
      core.material.opacity = 0.88;
      if (lamp) lamp.intensity = power * v;
    });
  }
  function lamp(x, y, z, s = 1, power = 0, col = 0xffaa52) {
    put("Lamp", x, y, z, s, r() * 6);
    light(x, y + 0.274 * s, z + 0.127 * s, s, col, power);
  }
  function puddle(x, y, z, w, d, col = 0x33231b, n = 12) {
    const a = r() * tau;
    for (let i = 0; i < n; i++) {
      const q = (tau * i) / n,
        k = 0.14 + r() * 0.34;
      b.chip(
        i % 4 === 0 ? 0x4c4926 : col,
        x + 0.56 * w * Math.cos(q),
        y + 0.008,
        z + 0.52 * d * Math.sin(q),
        w * k,
        0.009 + r() * 0.006,
        d * k,
        [0, a + 0.3 * r(), 0]
      );
    }
    b.seed(col, x, y + 0.002, z, 0.652 * w, 0.014, 0.61 * d);
  }
  function cord(a, bend, end, radius, c = 0x5b4830) {
    b.cord(c, [a, bend, end], radius, 10);
  }
  function finish() {
    for (const [name, matrices] of parts) {
      const shape = model.scene.getObjectByName(name);
      const material = shape.material.clone();
      const textile = ["Coverlet", "Straw", "Hawser", "Hook"].includes(name);
      material.roughness = textile ? 0.945 : 0.66;
      const mesh = new T.InstancedMesh(shape.geometry, material, matrices.length);
      matrices.forEach((m, i) => mesh.setMatrixAt(i, m));
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.name = name;
      weather(mesh, textile ? 0.25 : 0.54);
      root.add(mesh);
    }
    if (b.pos.length) root.add(weather(b.mesh({ roughness: 0.48 }), 0.72));
    if (swarm.length) {
      const body = new T.SphereGeometry(1, 6, 4);
      const flies = new T.InstancedMesh(
        body,
        new T.MeshStandardMaterial({ color: 0x151713, roughness: 0.33 }),
        swarm.length
      );
      flies.frustumCulled = false;
      root.add(flies);
      const pose = new T.Object3D();
      updates.push((t) => {
        for (let i = 0; i < swarm.length; i++) {
          const [x, y, z, w, a, v] = swarm[i],
            q = t * v + a;
          const radius = w * (0.62 + 0.31 * Math.cos(q * 1.14) + 0.13 * Math.sin(t * 11 + a));
          pose.position.set(
            x + Math.cos(q) * radius,
            y + w * (0.37 * Math.cos(q * 1.93) + 0.19 * Math.sin(q * 2.47) + 0.4),
            z + Math.sin(q) * radius
          );
          pose.scale.setScalar(0.006 + 0.009 * w);
          pose.scale.z *= 1.48;
          pose.rotation.set(Math.sin(q * 3), -q, 0);
          pose.updateMatrix();
          flies.setMatrixAt(i, pose.matrix);
        }
        flies.instanceMatrix.needsUpdate = true;
      });
    }
    return (t) => {
      if (root.visible) for (const step of updates) step(t);
    };
  }
  return { r, b, put, lamp, light, flies, fumes, puddle, cord, finish };
}
