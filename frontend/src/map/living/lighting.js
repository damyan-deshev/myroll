import * as T from "three";
import { wind, heat, rig } from "./motion.js";
import { currents } from "./particles.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
function stoneUV(geometry, rate) {
  const { position: p, normal: n } = geometry.attributes;
  let uv = new Float32Array(p.count * 2);
  for (let i = 0; i < p.count; i++) {
    const a = Math.abs(n.getX(i)),
      b = Math.abs(n.getY(i)),
      c = Math.abs(n.getZ(i)),
      x = p.getX(i),
      y = p.getY(i),
      z = p.getZ(i);
    uv[i * 2] = (a >= b && a >= c ? z : x) / rate;
    uv[i * 2 + 1] = (b > a && b >= c ? z : y) / rate;
  }
  geometry.setAttribute("uv", new T.BufferAttribute(uv, 2));
}
export function glowTex() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 128;
  const c = canvas.getContext("2d"),
    g = c.createRadialGradient(64, 64, 0, 64, 64, 64);
  for (const [t, a] of [
    [0, 1],
    [0.12, 0.68],
    [0.28, 0.34],
    [0.54, 0.085],
    [1, 0]
  ])
    g.addColorStop(t, "rgba(255,255,255," + a + ")");
  c.fillStyle = g;
  c.fillRect(0, 0, 128, 128);
  return new T.CanvasTexture(canvas);
}
export async function atmosphere(scene, statics, pieces, lava, gltf, clock, base) {
  let seed = 17;
  const R = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const cache = new Map();
  async function texture(k, grey = false) {
    if (cache.has(k)) return cache.get(k);
    const t = await new T.TextureLoader().loadAsync(base + k + ".jpg");
    if (!grey) t.colorSpace = T.SRGBColorSpace;
    t.wrapS = t.wrapT = T.RepeatWrapping;
    t.anisotropy = 4;
    cache.set(k, t);
    return t;
  }
  async function loadShell(key) {
    const mesh = (await new GLTFLoader().loadAsync(base + key + ".gltf")).scene.children[0];
    const tex = await texture(key);
    tex.flipY = false;
    mesh.material = new T.MeshStandardMaterial({
      map: tex,
      color: key.includes("rock") ? 0x646c81 : 0xbdb6ad,
      roughness: 0.72,
      side: T.DoubleSide
    });
    return mesh;
  }

  const bank = ["dark_rock_02", "rock_boulder_cracked", "monastery_stone_floor"];
  await Promise.all(bank.flatMap((k) => [texture(k), texture(k + "_bump", true)]));
  const done = new Set();
  gltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    const m = o.material,
      k = m.name;
    let index = 0,
      repeat = 2.8,
      strength = 0.082,
      col = 0xd2d5ee,
      scale = 1,
      rough = 0.63;
    if (k.startsWith("Ash stone")) {
      index = 1;
      repeat = 1.84;
      col = 0xe6e1d8;
      scale = 0.88;
      rough = 0.69;
    } else if (k.startsWith("Paving")) {
      index = 2;
      repeat = 4.5;
      col = 0xd1d9e8;
      scale = 1.19;
      rough = 0.49;
    } else if (k.startsWith("Basalt")) {
      scale = 1.41;
    } else if (k === "Charcoal" || k === "Slate base") {
      scale = 0.54;
    } else if (k === "Chased bronze" || k === "Gilding") {
      col = 0xffc284;
      scale = 2.85;
      index = 1;
      repeat = 1.44;
      rough = 0.43;
      strength = 0.018;
    } else if (k === "Vermilion silk") {
      col = 0xf74056;
      scale = 1.94;
      index = 1;
      repeat = 1.3;
      strength = 0.018;
    } else if (k === "Hemp") {
      col = 0xffd397;
      scale = 1.6;
      index = 1;
      repeat = 0.82;
      strength = 0.032;
    } else return;
    if (!o.geometry.attributes.uv) stoneUV(o.geometry, repeat);
    if (done.has(m)) return;
    done.add(m);
    m.map = cache.get(bank[index]);
    m.bumpMap = cache.get(bank[index] + "_bump");
    m.bumpScale = strength;
    m.color.setHex(col).multiplyScalar(scale * (0.83 + R() * 0.33));
    m.roughness = rough;
  });
  const soft = glowTex();
  function light(parent, lev, x, y, z, tint, size = 1.88, alpha = 0.64) {
    const flare = new T.Sprite(
      new T.SpriteMaterial({
        map: soft,
        color: tint,
        depthWrite: false,
        transparent: true,
        opacity: alpha,
        blending: T.AdditiveBlending,
        toneMapped: false
      })
    );
    flare.scale.set(size, size, 1);
    flare.position.set(x, y, z);
    parent.add(flare);
    if (lev !== null) {
      flare.userData.level = lev;
      statics.push(flare);
    }
    return flare;
  }
  const flames = [
    [-2, -6.7, 1.52, 0],
    [2, -6.7, 1.52, 0],
    [-6.47, 5.87, 1.52, 0],
    [6.45, -4.18, 1.52, 0],
    [-3.3, 3.75, 1.52, 0],
    [3.75, 4.68, 1.52, 0],
    [-2.46, 0.17, 4.32, 1],
    [2.46, 0.17, 4.32, 1],
    [-1.64, 7.83, 6.47, 2],
    [3.51, 7.83, 6.47, 2],
    [5.77, 7.83, 6.47, 2]
  ];
  // A radial bed of embers and upward-moving fractal noise above it.
  const tongues = [],
    hearths = [],
    awaken = rig(gltf.scene);
  const firePlane = new T.PlaneGeometry(1.37, 1.31);
  const fireShader = {
    vertexShader: `varying vec2 p;
    void main(){p=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader: `varying vec2 p;uniform float seed,clock,draft,energy,rate;
    float hash(vec2 p){vec3 h=fract(vec3(p.xyx)*.1031);h+=dot(h,h.yzx+33.33);return fract((h.x+h.y)*h.z);}
    float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
    void main(){
     float t=clock*rate+seed,h=p.y/(.76+.227*energy);
     vec2 q=vec2(p.x*(5.2+.22*rate)+seed,p.y*3.1-t);
     float n=noise(q)*.53+noise(2.07*q+t*.51)*.25+noise(4.17*q-t*.28)*.14+noise(8.43*q)*.08;
     float x=(p.x-.5)*2.-h*(draft+.42*(noise(q.yx*.64)-.5));
     float k=1.13-1.42*abs(x)-h*1.52+(n-.5)*(1.36+h*.74);
     float a=smoothstep(-.095,.19,k)*(1.-smoothstep(.76,1.,h))*smoothstep(0.,.062,h);
     vec3 col=mix(vec3(1.,.165,.025),vec3(1.,.685,.23),smoothstep(.0,.54,k));
     col=mix(col,vec3(1.,.94,.76),smoothstep(.49,.87,k));
     gl_FragColor=vec4(col,a);
    }`,
    side: T.DoubleSide,
    transparent: true,
    depthWrite: false,
    forceSinglePass: true,
    toneMapped: false
  };
  const coals = new T.CircleGeometry(0.405, 20).rotateX(-Math.PI * 0.5);
  const drift = currents(
    scene,
    flames.map(([x, z, y, l]) => [x, y, -z, l]),
    soft,
    R
  );
  for (let k = 0; k < flames.length; k++) {
    const [x, z, y, lev] = flames[k];
    const uniforms = {
      clock,
      seed: { value: R() * 67 },
      draft: { value: 0 },
      energy: { value: 1 },
      rate: { value: 1.61 + R() * 1.87 }
    };
    const disc = new T.Mesh(
      coals,
      new T.MeshBasicMaterial({ color: 0xff9a30, side: T.DoubleSide, toneMapped: false })
    );
    disc.position.set(x, y - 0.452, -z);
    const plume = new T.Mesh(firePlane, new T.ShaderMaterial({ ...fireShader, uniforms }));
    plume.position.set(x, y + 0.13, -z);
    for (const fire of [disc, plume]) {
      fire.userData.level = lev;
      scene.add(fire);
      statics.push(fire);
    }
    tongues.push(plume);
    const flare = light(scene, lev, x, y, -z, 0xff842b, 3.51, 0.64);
    const lamp = statics.find(
      (o) => o.isPointLight && Math.abs(o.position.x - x) < 0.06 && Math.abs(o.position.z + z) < 0.28
    );
    hearths.push({
      x,
      y,
      z,
      flare,
      lamp,
      uniforms,
      k,
      width: 0.77 + R() * 0.31,
      fuel: 0.78 + 0.41 * R(),
      plume,
      disc
    });
  }
  for (const [token, c] of [
    ["azure", 0x2addee],
    ["red", 0xff343b]
  ]) {
    light(pieces[token], null, 0, 0.49, 0.1, c, 1.78, 0.52);
    let base = new T.Mesh(
      new T.RingGeometry(0.327, 0.399, 32),
      new T.MeshBasicMaterial({ color: c, toneMapped: false })
    );
    base.rotation.x = -Math.PI * 0.5;
    base.position.y = 0.117;
    pieces[token].add(base);
  }
  const portal = light(scene, 2, 1, 6.39, -7.91, 0x53caff, 5.4, 0.48);
  const rune = statics.find((o) => o.isPointLight && o.color.getHex() === 0x49cdff);
  const mote = light(pieces.azure, null, 0.117, 1.083, -0.24, 0x38eaff, 0.66, 0.85);
  const rim = gltf.scene.children.filter((o) => o.userData.module === "Plinth" && o.children.length >= 2);
  const surround = new T.Group();
  scene.add(surround);
  const [statue, rock] = await Promise.all(["gothic_statue", "rock_face_02"].map(loadShell));
  const lake = new T.Mesh(new T.PlaneGeometry(125, 110).rotateX(-Math.PI / 2), lava);
  lake.position.y = -1.019;
  lake.renderOrder = 1;
  surround.add(lake);
  const mat = new T.MeshStandardMaterial({
      color: 0x989aad,
      map: cache.get(bank[0]),
      bumpMap: cache.get(bank[0] + "_bump"),
      bumpScale: 0.21,
      roughness: 0.87
    }),
    plinth = new T.CylinderGeometry(2.04, 2.4, 2.7, 10);
  stoneUV(plinth, 3.8);
  for (const side of [-1, 1]) {
    const n = statue.clone(),
      h = side < 0 ? 4.87 : 4.43;
    n.scale.set(h * 0.72, h, h * 0.72);
    n.position.set(side < 0 ? -8.1 : 9.05, 1.47 + h * 1.21, side < 0 ? -8.5 : -9.3);
    n.rotation.y = side * -0.48;
    surround.add(n);
    const ped = new T.Mesh(plinth, mat);
    ped.position.set(n.position.x, 0.14, n.position.z);
    surround.add(ped);
  }
  // Only show walls beyond the play space in the current camera direction.
  const scree = new T.Group();
  surround.add(scree);
  // Small islands are deformed individually from a common topology, merged into one draw call.
  const scatterGeo = new T.IcosahedronGeometry(1, 1);
  const rockVerts = [];
  for (let i = 0; i < 232; i++) {
    const j = i % 2 ? 1 : -1,
      shore = i < 181,
      front = i > 191;
    const x = shore ? j * (10.42 + R() * 3.81) : R() * 24 - 12,
      z = shore ? R() * 24 - 12 : (front ? 1 : -1) * (9.04 + R() * 3.22);
    const rad = 0.17 + R() ** 2 * (shore ? 1.38 : 0.77),
      h = rad * (0.37 + (shore ? 1.35 : 0.51) * R());
    const a = R() * 6.28,
      cs = Math.cos(a),
      sn = Math.sin(a),
      scrag = R() * 18;
    for (let q = 0; q < scatterGeo.attributes.position.count; q++) {
      let p = new T.Vector3().fromBufferAttribute(scatterGeo.attributes.position, q);
      p.multiplyScalar(
        0.94 + 0.16 * Math.sin(6.6 * p.z + 8.8 * p.x + scrag) + 0.07 * Math.sin(17 * p.y + scrag)
      );
      const dx = p.x * 0.91 + p.y * 0.23,
        dz = p.z * 1.12;
      rockVerts.push(x + rad * (cs * dx - sn * dz), -1.11 + p.y * h, z + rad * (sn * dx + cs * dz));
    }
  }
  scatterGeo.dispose();
  const chips = new T.BufferGeometry();
  chips.setAttribute("position", new T.Float32BufferAttribute(rockVerts, 3));
  chips.computeVertexNormals();
  stoneUV(chips, 2.1);
  const slag = mat.clone();
  slag.color.setHex(0x595469);
  const bankRock = new T.Mesh(chips, slag);
  bankRock.receiveShadow = true;
  scree.add(bankRock);
  const walls = new T.Group();
  surround.add(walls);
  for (let i = 0; i < 38; i++) {
    const r = rock.clone(),
      a = i * 2.399963,
      rad = i < 20 ? 15 : 21;
    r.position.set(Math.sin(a) * rad, -2.8, -Math.cos(a) * rad);
    r.rotation.y = -a + (R() - 0.5) * 0.8;
    const s = i < 20 ? 3.5 : 5.7;
    r.scale.set(s, 2.9 + R() * 4 + (i < 20 ? 0 : 4), s * 0.8);
    walls.add(r);
  }
  const fog = new T.Fog(0x162432, 16.7, 51),
    sky = new T.Color(0x101825);
  for (let i = 0; i < 8; i++) {
    const h = 6.9 + R() * 5.13,
      col = new T.Mesh(new T.CylinderGeometry(0.65, 0.92, h, 12), mat);
    stoneUV(col.geometry, 3.8);
    col.position.set(-14 + i * 4.05, h * 0.5 - 1, -14);
    surround.add(col);
    const upper = new T.Mesh(new T.CylinderGeometry(1.06, 1.02, 0.58, 10), mat);
    upper.position.copy(col.position);
    upper.position.y += h * 0.5;
    surround.add(upper);
    for (const [dy, rad, height] of [
      [-0.46, 0.91, 0.29],
      [-0.77, 0.76, 0.16],
      [0.51, 0.96, 0.46],
      [0.82, 0.81, 0.19]
    ]) {
      const capital = new T.Mesh(new T.CylinderGeometry(rad, rad - 0.08, height, 12), mat);
      capital.position.copy(upper.position);
      capital.position.y += dy;
      stoneUV(capital.geometry, 3.8);
      surround.add(capital);
    }
  }
  light(surround, null, -4, 10.2, -11.2, 0x3464a2, 24, 0.76);
  light(surround, null, -8, 6.1, -6.8, 0x6097bd, 9, 0.27);
  light(surround, null, -8.4, -0.68, 2.13, 0xff4c18, 8, 0.35);
  light(surround, null, 8.4, -0.64, -2.13, 0xff5418, 7, 0.37);
  light(surround, null, 9, 6.3, -4.3, 0xed7131, 14, 0.28);
  const advance = (t, layer) => {
    const breathing =
      0.53 + 0.137 * Math.sin(t * 1.716) + 0.106 * Math.sin(t * 3.178 + 0.27) + 0.05 * Math.cos(t * 6.418);
    portal.material.opacity = breathing;
    if (rune) rune.intensity = 9 + 17.1 * breathing;
    mote.material.opacity = 0.52 + 0.27 * Math.sin(1.63 * t) + 0.18 * Math.sin(t * 3.43);
    for (const { x, y, z, flare, lamp, uniforms, k, width, fuel, plume, disc } of hearths) {
      const f = heat(t, k) * fuel,
        g = wind(x, -z, t);
      disc.material.color.setRGB(1, 0.04 + 0.274 * f * f, 0.016 + 0.059 * f);
      uniforms.draft.value = g;
      uniforms.energy.value = f;
      plume.scale.set(width * (1 + 0.07 * f), 0.95 + 0.072 * f, 1);
      flare.position.x = x + 0.258 * g;
      flare.position.y = y + 0.083 * (f - 1);
      flare.material.opacity = 0.35 + 0.26 * f;
      if (lamp) {
        lamp.intensity = 9.7 * f;
        lamp.position.x = x + 0.18 * g;
        lamp.position.y = y + 0.15 * (f - 1);
      }
    }
    awaken(t);
    drift(t, layer, true);
  };
  function sync(view, layer, camera) {
    const cinematic = view === "cine" && layer < 0;
    const dir = camera.getWorldDirection(new T.Vector3());
    for (const p of tongues) {
      p.rotation.y = Math.atan2(-dir.x, -dir.z);
      p.visible = (layer < 0 || layer === p.userData.level) && view !== "plan";
    }
    for (const o of rim) o.visible = !cinematic && (layer < 0 || layer === 0);
    surround.visible = cinematic;
    scene.fog = cinematic ? fog : null;
    scene.background = cinematic ? sky : null;
    if (cinematic) {
      const f = camera.getWorldDirection(new T.Vector3());
      f.y = 0;
      f.normalize();
      for (const r of walls.children) r.visible = r.position.dot(f) > -3;
      for (const o of surround.children)
        if (o !== walls && o !== lake && o !== scree && !o.isSprite) o.visible = o.position.dot(f) > -1;
    }
  }
  return { sync, advance };
}
