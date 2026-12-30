import * as T from "three";
import { Batch, random, tau } from "./craft.js";

function lake(scene, time, panoramic) {
  const mat = new T.ShaderMaterial({
    uniforms: { time, panoramic, lakeOffset: { value: scene.position } },
    vertexShader: `
    varying vec3 p;
    void main(){p=vec3(position.x,-.018,-position.y);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
  `,
    fragmentShader: `
    uniform float time;
    varying vec3 p;
    uniform vec3 lakeOffset;
    uniform bool panoramic;
    float hash(vec2 p){vec3 p3=fract(p.xyx*.1031);p3+=dot(p3,p3.yzx+33.33);return fract((p3.x+p3.y)*p3.z);}
    float noise(vec2 p){
      vec2 i=floor(p),u=fract(p);u=u*u*(3.-2.*u);
      return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),mix(hash(i+vec2(0,1)),hash(i+1.),u.x),u.y);
    }
    void main(){
      vec2 uv=p.xz;
      float t=time*.36;
      float drift=noise(uv*.74+vec2(.3*t,0.))-.5;
      float h=noise(uv*vec2(2.,11.)+drift*4.+vec2(t,-t));
      float rip=noise(uv*vec2(4.,32.)+drift*6.-t*1.35);
      float wave=h*.6+rip*.4;
      float bank=min(length(uv-vec2(-10,1))-5.13,length(uv-vec2(10,-1))-5.47);
      float d=min(bank,max(abs(uv.y)-.51,abs(uv.x)-5.));
      float sky=smoothstep(.04,3.,d+.52*(wave-.45));
      float eddy=sin(bank*21.+h*5.-3.*t);
      vec3 v=normalize(cameraPosition-lakeOffset-p);
      float f=pow(1.-abs(v.y),4.);
      vec2 q=uv*.58+drift*.68;
      float scum=.55*noise(q)+.3*noise(q*3.1+h*.17)+.15*noise(q*9.+rip*.28);
      float mat=smoothstep(.57,.74,scum+.117*(1.-sky));
      float sheen=smoothstep(.45,.89,wave)*(.18+.82*f);
      vec3 col=mix(vec3(.006,.013,.008),vec3(.012,.029,.026)+drift*vec3(.018,.021,.015)+f*vec3(.029,.053,.051),sky);
      col+=vec3(.14,.186,.166)*sheen;
      float rafts=noise(q*24.-drift);
      col=mix(col,vec3(.072,.067,.017)*(.4+1.6*rafts),mat);
      col+=vec3(.116,.097,.046)*smoothstep(.68,.92,rafts)*smoothstep(.81,.985,1.-abs(scum-.615)*5.);
      col+=vec3(.042,.065,.044)*smoothstep(.78,.97,wave+.12*eddy)*(1.-smoothstep(.1,2.,abs(bank)));
      float gleam=abs(uv.x+1.5+drift*4.+sin(uv.y*.76)*.6);
      col+=vec3(.074,.21,.174)*smoothstep(.55,.95,wave)*exp(-gleam*.58);
      float lamp=abs(abs(uv.x+.31*drift)-4.96);
      col+=vec3(1.,.352,.058)*smoothstep(.26,.86,wave)*exp(-lamp*2.35-abs(uv.y-.18)*.632);
      col+=vec3(.54,.235,.05)*smoothstep(.52,.92,wave)*exp(-abs(uv.x+10.+drift)*.6-abs(uv.y-5.7)*.4);
      float fade=panoramic?smoothstep(46.,68.,length(uv-vec2(14.,28.))):smoothstep(9.,19.,length(uv*vec2(.4,1.)));
      col=mix(col,vec3(.041,.064,.053),fade);
      gl_FragColor=vec4(col,1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }
  `
  });
  const water = new T.Mesh(new T.PlaneGeometry(540, 540), mat);
  water.rotation.x = -Math.PI * 0.5;
  water.position.y = -0.018;
  water.renderOrder = 1;
  scene.add(water);
}
function reedBed() {
  const b = new Batch(),
    r = random(178);
  const leaf = [0x577442, 0x829344, 0x405e44, 0x304f43, 0x999736];
  for (let i = 0; i < 78; i++) {
    const cx = r() * 39 - 19,
      cz = r() * 24 - 12;
    if (Math.hypot(cx + 10, cz - 1) < 5.4 || Math.hypot(cx - 10, cz + 1) < 5.8 || Math.abs(cz) < 2.1)
      continue;
    for (let j = 0; j < 13; j++) {
      const x = cx + 2.6 * (r() - 0.5),
        z = cz + 2.1 * (r() - 0.5),
        d = r() * 0.29 + 0.065;
      b.drum(leaf[j % 4], x, 0.008 + 0.005 * r(), z, d, 0.017, d, 9);
      if (r() < 0.1) {
        for (let k = 0; k < 6; k++) {
          const a = (tau * k) / 6;
          b.chip(
            j % 2 ? 0xf9dfbf : 0xe499ac,
            x + 0.096 * Math.sin(a),
            0.089,
            z + 0.096 * Math.cos(a),
            0.063,
            0.092,
            0.057,
            [0.87, a, 0]
          );
        }
        b.seed(0xffbe38, x, 0.123, z, 0.065, 0.044, 0.061);
      }
    }
  }
  for (const [x, z] of [
    [-5.7, 4.7],
    [-13.8, -3.3],
    [5, 1.98],
    [13, -6.12],
    [-14.3, 4.83],
    [6, -5.585],
    [14, 3.54],
    [-15, -1.8],
    [-1.85, -5.74],
    [-16.9, 6.6],
    [3.3, 7.88],
    [16.4, -5.71],
    [-3.61, -2.974]
  ]) {
    for (let i = 0; i < 61; i++) {
      const a = tau * r(),
        dx = Math.sin(a),
        dz = Math.cos(a),
        w = 0.28 + r() * 0.62,
        h = 0.42 + r() * 0.82;
      const foot = [x + dx * w, -0.05, z + dz * w],
        tip = [x + dx * (w + 0.182), h, z + dz * (w + 0.182)];
      b.beam(leaf[i % 5], foot, tip, 0.037, i % 5 ? 0.002 : 0.014, 4);
      if (!(i % 5)) b.chip(0x996038, ...tip, 0.053, 0.166, 0.05);
    }
  }
  return b.mesh();
}
export function cloud(scene, smoke) {
  const array = new Uint8Array(64 * 64 * 4);
  for (let i = 0; i < 4096; i++) {
    const a = Math.max(0, 1 - Math.hypot((i % 64) - 31.5, Math.floor(i / 64) - 31.5) / 32);
    array.set([255, 255, 255, 255 * (smoke ? a * a * (3 - 2 * a) : a * a * a)], 4 * i);
  }
  const map = new T.DataTexture(array, 64, 64);
  map.needsUpdate = true;
  return (color, additive = true) => {
    const sprite = new T.Sprite(
      new T.SpriteMaterial({
        map,
        color,
        blending: additive ? T.AdditiveBlending : T.NormalBlending,
        transparent: true,
        depthWrite: false,
        toneMapped: false
      })
    );
    scene.add(sprite);
    return sprite;
  };
}
export function marsh(scene) {
  const time = { value: 0 },
    r = random("Downfall"),
    glow = cloud(scene, false),
    haze = cloud(scene, true),
    update = [];
  const panoramic = { value: false };
  lake(scene, time, panoramic);
  const greenery = reedBed();
  scene.add(greenery);
  const fixtures = new Batch();
  const key = new T.PointLight(0xffbe71, 4.79, 4.71, 1.85);
  key.position.set(-0.83, 2.63, 1.32);
  scene.add(key);
  for (const side of [-1, 1]) {
    const m = haze(side === 1 ? 0x987149 : 0x80a090, false);
    m.position.set(4.3 * side, 0.486, -3.774);
    m.scale.set(9.54, 3.546, 1);
    update.push((t) => {
      m.position.x = 4.3 * side + Math.sin(t * 0.16 + side);
      m.material.opacity = 0.213 + 0.046 * Math.sin(t * 0.14 + side);
    });
  }
  for (const [x, y, z, fire] of [
    [-5, 1.67, -0.684],
    [5, 1.73, 0.684],
    [-12.47, 2.33, 4.29],
    [-10, 1.93, 2.44, true],
    [-8.37, 2.37, -0.75, true],
    [10, 3.72, -2.891, true],
    [13, 2.17, 2],
    [7, 2.13, 2]
  ]) {
    if (!fire) {
      fixtures.drum(0x37291b, x, y - 0.23, z, 0.133, 0.085);
      fixtures.drum(0x473222, x, y + 0.212, z, 0.218, 0.221, 0.044, 6);
      fixtures.ring(0x956439, x, y + 0.335, z, 0.06, 0.018, [0, 0, 0]);
      const bulb = new T.Mesh(
        new T.CylinderGeometry(0.123, 0.101, 0.312, 7),
        new T.MeshBasicMaterial({ color: 0xffdc7a, toneMapped: false })
      );
      bulb.position.set(x, y - 0.04, z);
      scene.add(bulb);
    }
    const lamp = new T.PointLight(fire ? 0xff8445 : 0xffb54d, 1, fire ? 6 : 4, 1.75);
    lamp.position.set(x, y + 0.13, z);
    scene.add(lamp);
    const halo = glow(0xff922c);
    halo.position.set(x, y, z);
    const k = r() * 7,
      f = 2 + r() * 2.2;
    update.push((t) => {
      const p = Math.sin(k + t * f) * 0.14 + Math.cos(t * f * 2.4) * 0.06 + 1;
      lamp.intensity = p * (fire ? 5.84 : 4.021);
      halo.scale.setScalar(1.82 * p);
      halo.material.opacity = fire ? 0 : 0.755 * p;
    });
  }
  scene.add(fixtures.mesh());
  for (const [x, z] of [
    [-13, 0],
    [-11, 3.77],
    [-7.55, 1],
    [-9, -1.69],
    [-10, 1]
  ]) {
    for (let i = 0; i < 5; i++) {
      const puff = haze(0xb6b8af, false),
        f = 0.145 + 0.052 * r(),
        s = r();
      update.push((t, closed) => {
        const p = (s + f * t) % 1,
          y = closed && x === -10 ? 7.53 : 1.425;
        puff.position.set(
          x + p * p + 0.183 * Math.cos(s + 2 * t),
          y + 3.3 * p,
          z + 0.23 * Math.sin(t + s * 23)
        );
        puff.material.opacity = Math.sin(p * Math.PI) * 0.168;
        puff.scale.setScalar(0.29 + 2.38 * p);
      });
    }
  }
  for (let i = 0; i < 16; i++) {
    const mist = haze(0x99ac87, false),
      z = (i % 2 ? -1 : 1) * (7.25 + 3 * r()),
      x = r() * 42 - 21;
    mist.scale.set(7 + 11 * r(), 2.71 + r() * 4, 1);
    mist.material.opacity = 0.139 + r() * 0.107;
    update.push((t) =>
      mist.position.set(
        x + 4 * Math.sin(0.09 * t + i * 13),
        0.21 + 1.152 * Math.sin(i * 3.97),
        z + Math.sin(i + t * 0.16)
      )
    );
  }
  const points = new T.BufferGeometry(),
    positions = new Float32Array(126 * 3);
  points.setAttribute("position", new T.BufferAttribute(positions, 3));
  const insects = new T.Points(
    points,
    new T.PointsMaterial({
      color: 0xffed94,
      size: 0.082,
      transparent: true,
      depthWrite: false,
      blending: T.AdditiveBlending
    })
  );
  insects.frustumCulled = false;
  scene.add(insects);
  for (let i = 0; i < 126; i++) {
    let x = r() * 38 - 19,
      z = r() * 17 - 8.5,
      f = r() * 0.88 + 0.35;
    update.push((t) => {
      positions[i * 3] = x + 0.47 * Math.cos(t * f + i);
      positions[i * 3 + 1] = 1.285 + Math.sin(t * f * 1.11 + i * 3.1) * 1.32;
      positions[i * 3 + 2] = z + Math.cos(t * f * 0.67 + i * 5.7) * 0.59;
    });
  }
  return {
    greenery,
    panoramic,
    advance(t, closed) {
      time.value = t;
      for (const fn of update) fn(t, closed);
      points.attributes.position.needsUpdate = true;
    }
  };
}
