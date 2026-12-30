import * as T from "three";
import { glowTex } from "./lighting.js";

// Art direction, stone or timber, dark edges, metal trim, firelight, sky.
const palettes = {
  cavern: ["vault", 0x557178, 0x263346, 0x91bcc6, 0x31ffdb, 0x0b2430],
  mine: ["timber", 0x93654a, 0x362a2a, 0x968577, 0xff882f, 0x191320],
  ruin: ["vault", 0x988570, 0x434044, 0xc0ad81, 0x55efff, 0x193240],
  citadel: ["keep", 0x827a70, 0x353643, 0xb78050, 0xff9835, 0x262232],
  inn: ["timber", 0xb3764a, 0x492521, 0xefaf50, 0xff7c1c, 0x301922],
  moon: ["timber", 0x686376, 0x262339, 0xb18251, 0x64dfff, 0x101c3d],
  wild: ["timber", 0xa77546, 0x4c3021, 0xc59655, 0xffcd53, 0x243b35],
  port: ["timber", 0xbd9161, 0x513529, 0xe8993b, 0xffb330, 0x183e58],
  sand: ["vault", 0xc09968, 0x714338, 0xffc167, 0x51f3d9, 0x412737],
  bazaar: ["roof", 0xa3583e, 0x3e2926, 0xd78c33, 0xffc067, 0x2d2332],
  alchemy: ["steel", 0x496a6a, 0x22313c, 0xe29d5e, 0x44fff6, 0x11283a],
  volcano: ["keep", 0x4c4453, 0x23212e, 0xad6d43, 0xff5612, 0x320f19],
  rain: ["roof", 0x555666, 0x292a37, 0xbc7544, 0xff983a, 0x151d31],
  fey: ["vine", 0xbb947a, 0x723e46, 0xffc963, 0xff8ad8, 0x28334d],
  sewer: ["steel", 0x8a8779, 0x243234, 0xb67137, 0x72ff45, 0x0f2820],
  bone: ["spire", 0x948477, 0x352f3f, 0xc1ac80, 0x59ffad, 0x112423],
  fungal: ["vine", 0x89654f, 0x452a39, 0xda9249, 0xfd6450, 0x1b2334],
  forge: ["steel", 0x5d5361, 0x282331, 0xc98246, 0xff721d, 0x33101b],
  arena: ["keep", 0xc18a54, 0x7f442b, 0xffbb5c, 0xff8228, 0x381f29],
  solar: ["orbit", 0xf4c996, 0x8c5434, 0xffbc47, 0xffbf4a, 0x141630],
  marble: ["orbit", 0xe7dcd3, 0x585482, 0xe8a951, 0x4eefff, 0x101739],
  storm: ["spire", 0x5e7590, 0x212d54, 0x7dd5eb, 0x48faff, 0x101d44],
  astral: ["orbit", 0x756391, 0x312c58, 0xffc37b, 0xce70ff, 0x1c0c3c],
  clockwork: ["orbit", 0x818579, 0x3e3538, 0xffae51, 0x3affe9, 0x081d2b]
};
export function palette(style) {
  const [family, tile, base, trim, fire, sky] = palettes[style];
  return {
    family,
    tile,
    base,
    trim,
    fire,
    sky,
    wood: family === "timber" || family === "vine",
    space: family === "orbit",
    hot: ["volcano", "forge"].includes(style)
  };
}

// Bake soft contact shade once in floor coordinates. The moving figures and
// rails also cast the directional light's real-time shadow.
function floorShade(layout, feet) {
  const scale = 32,
    { cols: w, rows: h } = layout.grid;
  const canvas = document.createElement("canvas");
  canvas.width = w * scale;
  canvas.height = h * scale;
  const ctx = canvas.getContext("2d");
  ctx.scale(scale, scale);
  ctx.fillStyle = "white";
  ctx.fillRect(0, 0, w, h);
  function shade(x, y, r, alpha) {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, "rgba(0,0,0," + alpha + ")");
    g.addColorStop(0.35, "rgba(0,0,0," + alpha * 0.63 + ")");
    g.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = g;
    ctx.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
  for (const c of layout.cells) {
    if (!c.level) continue;
    const x = c.x + w / 2,
      y = h / 2 - c.y;
    shade(x, y, 1.14 + c.z * 0.43, 0.48 / (0.6 + c.z * 0.5));
    shade(x + 0.6 * c.z, y + 0.38 * c.z, 1.19 + c.z * 0.13, 0.28);
  }
  for (const [x, z, r] of feet) {
    shade(x + w / 2, h / 2 + z, r * 2.7, 0.58);
    shade(x + w / 2, h / 2 + z, r, 0.96);
  }
  for (const [, x, y, size] of layout.sites) {
    shade(x + 0.2 * size, y + 0.12 * size, size * 1.14, 0.72);
    shade(x, y, size * 0.58, 0.94);
  }
  return new T.CanvasTexture(canvas);
}

function skyDome(scene, sky, space, clock) {
  const material = new T.ShaderMaterial({
    side: T.BackSide,
    depthWrite: false,
    depthTest: true,
    uniforms: { tint: { value: new T.Color(sky) }, atlasTime: clock, orbit: { value: space ? 1 : 0 } },
    vertexShader: `varying vec3 dir;
     void main(){dir=position;vec4 p=projectionMatrix*modelViewMatrix*vec4(position,1.);gl_Position=p.xyww;}`,
    fragmentShader: `varying vec3 dir;uniform vec3 tint;uniform float atlasTime,orbit;
    void main(){
      vec3 d=normalize(dir);
      float haze=.5+.5*sin(2.4*d.x+6.6*d.y+d.z+sin(d.x*7.+d.z*3.+atlasTime*.092));
      float ribbon=pow(haze,4.)*orbit;
      vec3 box=d*158.;
      vec3 bin=floor(box);
      vec3 center=fract(sin(vec3(dot(bin,vec3(73.3,17.1,81.4)),dot(bin,vec3(35.,69.,11.)),dot(bin,vec3(17.,41.,29.))))*2747.2);
      float star=(1.-smoothstep(.0,.145,length(fract(box)-center)))*orbit;
      vec3 col=tint*(.24+.81*pow(1.-abs(d.y),4.)+.39*haze+.8*ribbon);
      gl_FragColor=vec4(col+vec3(.34,.27,.39)*star,1.);
      #include <colorspace_fragment>
    }`
  });
  const skyMesh = new T.Mesh(new T.SphereGeometry(102, 36, 24), material);
  // Shade the sky only where opaque geometry left the far plane visible.
  skyMesh.renderOrder = 2;
  skyMesh.frustumCulled = false;
  scene.add(skyMesh);
}

// Use the painted waterways as masks. Vary local speed with world position
// so tributaries, individual eddies and cooling seams keep different rhythms.
export function paintedGround(scene, texture, clock, layout, feet) {
  const {
    style,
    grid: { cols: w, rows: h }
  } = layout;

  const { sky, space, hot } = palette(style);
  skyDome(scene, sky, space, clock);
  scene.fog = new T.Fog(sky, (29 * w) / 24, (76 * w) / 24 + 16);
  const material = new T.MeshStandardMaterial({
    map: texture,
    aoMap: floorShade(layout, feet),
    aoMapIntensity: 0.35,
    bumpMap: texture,
    bumpScale: 0.16,
    roughness: 0.83
  });
  const cutoff =
    style === "rain"
      ? 0.006
      : style === "astral"
        ? 0.007
        : style === "marble" || (space && layout.map.includes("starforge_sanctum"))
          ? 0.064
          : style === "solar"
            ? 0.041
            : space
              ? 0.018
              : 0;
  material.onBeforeCompile = (shader) => {
    shader.uniforms.atlasTime = clock;
    shader.vertexShader =
      "varying vec3 place;\n" +
      shader.vertexShader.replace(
        "#include <worldpos_vertex>",
        `#include <worldpos_vertex>
      place=(modelMatrix*vec4(transformed,1.)).xyz;`
      );
    shader.fragmentShader =
      "varying vec3 place; uniform float atlasTime;\n" +
      shader.fragmentShader.replace(
        "#include <map_fragment>",
        `
      #include <map_fragment>
      vec3 art=diffuseColor.rgb;
      ${cutoff ? "if(max(art.r,max(art.g,art.b)) < " + cutoff + ") discard;" : ""}
      vec2 p=place.xz;
      float t=atlasTime;
      float s=sin(p.x*1.3+p.y*.8+t*.59)+.72*sin(p.y*2.83-p.x*.9-t*.46);
      float u=sin(p.y*7.7+p.x*2.1+s*2.+t*1.42)+sin(p.x*9.1-p.y*1.3-s*.9-t*1.91);
      ${
        layout.relief
          ? `
      float current = p.y*7.7-t*1.57+1.8*s+.93*sin(p.x*3.71+p.y*1.6+t*.67);
      u=sin(current+p.x*1.64)+sin(current*1.89+p.x*5.2-t*.65+1.1*cos(s*3.+p.x*.78));
      float broken=sin(p.x*5.45+p.y*9.1+s-t*1.7)+sin(p.x*3.87-p.y*14.1+u*1.23+t*3.1);
      float ripple=pow(.5+.25*u,5.)*(.38+.28*sin(p.x*1.91+s+p.y*3.4+t*.58))+.53*pow(.5+.25*broken,7.);`
          : "float ripple=pow(.5+.25*u,5.);"
      }

      float wet=smoothstep(.03,.24,${style === "sewer" ? "art.g-art.r*1.4" : "min(art.g,art.b)-art.r*1.12"});
      vec3 water=texture2D(map,vMapUv+.0023*vec2(u,s)).rgb;
      diffuseColor.rgb=mix(art,mix(art,water,.81)+vec3(.1,.27,.25)*ripple,wet);
      ${
        hot
          ? `float fire=smoothstep(.18,.75,art.r-1.6*art.b);
      totalEmissiveRadiance+=fire*vec3(1.,.23+.085*u,.012)*(1.05+1.6*ripple+.38*s);`
          : ""
      }
      totalEmissiveRadiance+=art*(.1+wet*(.21+.18*ripple));
      float shade=texture2D(aoMap,vAoMapUv).r;
      diffuseColor.rgb*=.82*mix(shade,1.,${space ? ".38" : ".02"});
      totalEmissiveRadiance*=.55+.45*shade;`
      );
  };
  const plane = new T.Mesh(new T.PlaneGeometry(w, h), material);
  plane.rotation.x = -Math.PI * 0.5;
  plane.receiveShadow = true;
  plane.renderOrder = 1;
  scene.add(plane);
  return plane;
}

export function lightsAndAir(scene, layout, R) {
  const { style, grid } = layout,
    { fire, space, hot } = palette(style);
  const { cols: w, rows: h } = grid;
  const dark = ["rain", "moon", "storm", "cavern", "bone", "sewer", "alchemy", "astral"].includes(style);
  const rain = style === "rain" || style === "storm";
  const key = scene.children.find((o) => o.isDirectionalLight && o.castShadow);
  const hemisphere = scene.children.find((o) => o.isHemisphereLight);
  const height = layout.cells.reduce((h, c) => Math.max(h, c.z), 0);
  const reach = Math.max(w * 0.77, height + 4);
  Object.assign(key.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach });
  key.shadow.camera.updateProjectionMatrix();
  key.position.set(-11, 16, -7).multiplyScalar(Math.max(1, (height + 10) / 16));
  key.color.set(dark ? 0x92beff : 0xffe6c6);
  key.intensity = dark ? 3.29 : 3.65;
  hemisphere.intensity = dark ? 1.12 : 1.26;
  const fills = scene.children.filter((o) => o.isDirectionalLight && !o.castShadow);
  fills[0].intensity = dark ? 1.05 : 1.23;
  fills[1].color.set(hot ? 0xff5424 : dark ? 0x906ed8 : 0xffb259);
  fills[1].intensity = hot ? 3.6 : 1.51;
  if (layout.relief && !dark) {
    key.position.set(-11, 14, 9);
    key.color.set(0xffeed4);
    key.intensity = 3.35;
    hemisphere.color.set(0xc3e6ff);
    hemisphere.groundColor.set(0x9ba885);
    hemisphere.intensity = 1.36;
  }
  const texture = glowTex(),
    sources = [],
    lamps = [];
  function glow(x, y, z, r, color = fire, light = false) {
    const material = new T.SpriteMaterial({
      map: texture,
      color,
      transparent: true,
      blending: T.AdditiveBlending,
      depthWrite: false,
      toneMapped: false
    });
    const halo = new T.Sprite(material);
    halo.position.set(x, y, z);
    halo.scale.setScalar(r * 3.4);
    scene.add(halo);
    const lamp = light && lamps.length < 5 ? new T.PointLight(color, 0, 6.6 * r, 1.8) : null;
    if (lamp) {
      lamp.position.set(x, y + 0.22, z);
      lamps.push(lamp);
      scene.add(lamp);
    }
    sources.push({ halo, lamp, r, f: 2 + R() * 3, a: 100 * R() });
  }
  const n = layout.relief ? 82 : rain ? 1120 : space ? 980 : 480;
  const verts = new Float32Array(n * 3),
    color = new Float32Array(n * 3);
  const attr = new T.BufferAttribute(verts, 3).setUsage(T.DynamicDrawUsage);
  const rgb = new T.BufferAttribute(color, 3).setUsage(T.DynamicDrawUsage);
  const pointGeometry = new T.BufferGeometry();
  pointGeometry.setAttribute("position", attr);
  pointGeometry.setAttribute("color", rgb);
  const material = new T.PointsMaterial({
    map: texture,
    vertexColors: true,
    size: rain ? 2.8 : space ? 3.7 : 4.7,
    transparent: true,
    blending: T.AdditiveBlending,
    depthWrite: false,
    toneMapped: false,
    sizeAttenuation: false
  });
  const particles = new T.Points(pointGeometry, material);
  particles.frustumCulled = false;
  scene.add(particles);
  const motes = Array.from({ length: n }, () => ({
    x: (R() - 0.5) * w * 1.42,
    z: (R() - 0.5) * h * 1.58,
    y: R(),
    a: R() * 21,
    s: R(),
    c: new T.Color(rain ? 0x9acaee : R() < 0.23 ? 0xffe2b9 : fire)
  }));
  const drops = rain ? new T.BufferAttribute(new Float32Array(n * 6), 3).setUsage(T.DynamicDrawUsage) : null;
  if (drops) {
    const lines = new T.LineSegments(
      new T.BufferGeometry().setAttribute("position", drops),
      new T.LineBasicMaterial({ color: 0x96bee4, opacity: 0.27, transparent: true, depthWrite: false })
    );
    lines.frustumCulled = false;
    scene.add(lines);
  }
  function advance(t) {
    for (const { halo, lamp, r, f, a } of sources) {
      const heat =
        0.82 +
        0.135 * Math.sin(t * f + a) +
        0.09 * Math.sin(t * (f * 2.77) + 0.31 * a) +
        0.048 * Math.cos(t * 14.15 + a * 2);
      halo.material.opacity = heat;
      if (lamp) lamp.intensity = heat * r * (dark ? 6.75 : 5.25);
    }
    motes.forEach(({ x, z, y, a, s, c }, i) => {
      const age = (y + t * (rain ? 0.8 + s * 0.52 : hot ? 0.12 + s * 0.15 : 0.016 + s * 0.052)) % 1;
      const k = rain ? 1 : Math.sin(age * Math.PI) * (0.6 + 0.4 * Math.sin(a + t * (s + 1)));
      const dx = rain ? -age * 1.12 : Math.sin(a + t * (0.1 + s * 0.44)) * 0.76;
      const dy = rain
        ? (1 - age) * Math.max(12, height + 5)
        : space
          ? age * Math.max(23, height + 17) - 12
          : age * Math.max(8, height + 4);
      const dz = rain ? 0 : Math.cos(a + 0.31 * t) * 0.5;
      attr.setXYZ(i, x + dx, dy, z + dz);
      if (drops) {
        drops.setXYZ(2 * i, x + dx, dy, z);
        drops.setXYZ(2 * i + 1, x + dx + 0.022, dy + 0.18 + s * 0.21, z);
      }
      const q = k * (rain ? 0.36 : 1.9);
      rgb.setXYZ(i, c.r * q, c.g * q, c.b * q);
    });
    rgb.needsUpdate = attr.needsUpdate = true;
    if (drops) drops.needsUpdate = true;
  }
  return { glow, advance };
}
