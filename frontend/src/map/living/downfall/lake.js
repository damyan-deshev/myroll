import * as T from "three";
import { weather } from "./patina.js";
import { outerMarsh, cottageLayers } from "./shores.js";
import { Batch, random, tau } from "./craft.js";
// Air moves through the entire basin. The field is independent of the hidden
// house and of the GM's painted mask, even when viewed straight down.
function lakeMist(area) {
  const time = { value: 0 },
    clear = { value: false };
  for (const [layer, height] of [1.12, 3.26, 6.72, 10.1].entries()) {
    const m = new T.ShaderMaterial({
      uniforms: { time, clear, layer: { value: layer } },
      depthWrite: false,
      transparent: true,
      vertexShader: `
        varying vec2 basin;
        void main(){
          basin=vec2(position.x,-position.y);
          gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
        }`,
      fragmentShader: `
        varying vec2 basin;
        uniform float time, layer;
        uniform bool clear;
        float hash(vec2 p){
          vec3 q=fract(p.xyx*vec3(.1031,.103,.0973));
          q+=dot(q,q.yzx+33.33);
          return fract((q.x+q.y)*q.z);
        }
        float noise(vec2 p){
          vec2 i=floor(p), u=fract(p);
          u=u*u*(3.-2.*u);
          return mix(mix(hash(i),hash(i+vec2(1,0)),u.x),
                     mix(hash(i+vec2(0,1)),hash(i+1.),u.x),u.y);
        }
        void main(){
          vec2 p=basin*vec2(.073,.135)+layer*17.27-vec2(.024+layer*.006,.008)*time;
          float wind=noise(p*.54+time*.009);
          float billow=noise(p+wind*1.7);
          float streak=noise(p*2.9+vec2(wind,billow)*2.+time*.014);
          float field=.55*billow+.3*streak+.15*noise(p*6.4+streak);
          float d=length(basin+vec2(4.,(wind-.5)*8.));
          float density=.071+.083*(1.-smoothstep(1.,38.,d));
          float alpha=density*(.14+1.6*smoothstep(.22,.82,field))*(1.-smoothstep(41.,70.,d));
          if(clear) alpha*=mix(.24,1.,smoothstep(8.,30.,d));
          gl_FragColor=vec4(mix(vec3(.156,.208,.18),vec3(.54,.56,.384),field),alpha);
        }`
    });
    const sheet = new T.Mesh(new T.PlaneGeometry(150, 150), m);
    sheet.position.set(14, height, 24);
    sheet.rotation.x = -Math.PI * 0.5;
    sheet.renderOrder = layer + 2;
    area.add(sheet);
  }
  return { time, clear };
}
const wood = 0x613420,
  tan = 0xa46336,
  gold = 0xe7a34e,
  silk = 0xc6bd84;
const oak = [0x72412d, 0x96603b, 0x885235, 0x67412c, 0xa36a48];
const reed = [0x9d7033, 0xb9853c, 0xcf9849, 0x97702c, 0x825524];
const leaves = [0x67752f, 0x345239, 0x405e2a, 0x82853c, 0x8c973c];
function choose(r, palette) {
  return palette[Math.floor(r() * palette.length)];
}
function bank(b, polygon, r) {
  const shape = new T.Shape(polygon.map(([x, z]) => new T.Vector2(x, -z)));
  const land = new T.ExtrudeGeometry(shape, {
    depth: 0.53,
    bevelThickness: 0.19,
    bevelSize: 0.19,
    bevelSegments: 2
  });
  b.add(land, 0x635733, 0, -0.07, 0, 1, 1, 1, [-Math.PI / 2, 0, 0]);
  polygon.forEach(([x, z], i) => {
    const [u, v] = polygon[(i + 1) % polygon.length];
    const n = Math.ceil(Math.hypot(u - x, v - z) * 1.6);
    for (let k = 0; k < n; k++) {
      const a = x + ((u - x) * k) / n,
        d = z + ((v - z) * k) / n;
      b.chip(choose(r, leaves), a, 0.32, d, 0.53 + r() * 0.37, 0.36 + r() * 0.22, 0.46 + r() * 0.47, [
        0,
        r() * 5,
        0
      ]);
      if (r() < 0.4)
        for (let j = 0; j < 4; j++)
          b.beam(
            choose(r, leaves),
            [a, 0.5, d],
            [a + r() - 0.5, 0.78 + r() * 0.85, d + r() - 0.5],
            0.062,
            0.01,
            4
          );
    }
  });
}
function dock(b, r, x, z, y, w, d) {
  const n = Math.ceil(d * 2.7);
  for (let i = 0; i < n; i++)
    b.box(
      choose(r, oak),
      x,
      y - 0.095,
      z - d / 2 + ((i + 0.5) * d) / n,
      w + r() * 0.08,
      0.18,
      d / n - 0.019,
      [0, 0, (r() - 0.5) * 0.009]
    );
  for (const s of [-1, 1])
    for (const t of [-1, 1]) {
      const X = x + s * (w / 2 - 0.16),
        Z = z + t * (d / 2 - 0.16);
      b.drum(wood, X, y * 0.5, Z, 0.128, y + 0.8, 0.14);
      b.ring(silk, X, y + 0.23, Z, 0.14, 0.026);
    }
}
function path(b, r, [[x, z], [u, v]]) {
  const len = Math.hypot(u - x, v - z),
    ang = Math.atan2(u - x, v - z),
    n = Math.ceil(len * 3);
  for (let i = 0; i < n; i++) {
    const a = x + ((u - x) * (i + 0.5)) / n,
      d = z + ((v - z) * (i + 0.5)) / n;
    b.box(choose(r, oak), a, 0.699, d, 1.58 + r() * 0.18, 0.2, len / n - 0.021, [
      (r() - 0.5) * 0.03,
      ang,
      (r() - 0.5) * 0.05
    ]);
    if (i % 6 === 0)
      for (const s of [-1, 1])
        b.drum(wood, a + Math.cos(ang) * s * 0.76, 0.44, d - Math.sin(ang) * s * 0.76, 0.073, 1.29);
  }
}
function hut(b, roof, r, [x, z, w], base = 1) {
  b.drum(wood, x, base - 0.12, z, w, 0.24, w, 24);
  for (let i = 0; i < 54; i++) {
    const a = (i / 54) * tau,
      px = x + w * Math.sin(a),
      pz = z + w * Math.cos(a);
    if (Math.cos(a) > 0.92) continue;
    b.box(choose(r, oak), px, base + 1.12, pz, w * 0.115, 2.25, 0.134, [0, a, 0.025 * r()]);
    if (i % 7 === 1) b.drum(wood, px, base + 1, pz, 0.14, 2.68, 0.112);
  }
  for (const s of [-1, 1]) b.ring(tan, x, base + 1.07 + s * 0.86, z, w, 0.071);
  const h = w * 1.41;
  for (let j = 0; j < 5; j++) {
    const d = w * (1.15 - j * 0.203),
      y = base + 2.2 + (j * h) / 5;
    roof.drum(choose(r, reed), x, y + h / 10, z, d, h / 5, d - w * 0.25, 24);
    for (let i = 0; i < d * 22; i++) {
      const a = (i * tau) / Math.ceil(d * 22),
        dx = Math.sin(a),
        dz = Math.cos(a);
      roof.beam(
        choose(r, reed),
        [x + dx * d, y - 0.15 * r(), z + dz * d],
        [x + dx * (d - w * 0.218), y + h / 5, z + dz * (d - w * 0.218)],
        0.085,
        0.06,
        5
      );
    }
  }
  roof.drum(wood, x, base + 2 + h, z, 0.092, 1.9);
  roof.seed(gold, x, base + 3 + h, z, 0.17, 0.22, 0.17);
}
export function tree(b, r, x, z, h, bare = false) {
  const bark = bare ? 0x8a7863 : wood;
  b.beam(bark, [x, 0.28, z], [x + 0.26, h * 0.67, z], h * 0.137, h * 0.086);
  for (let i = 0; i < 10; i++) {
    const a = (tau * i) / 10,
      dx = Math.sin(a),
      dz = Math.cos(a);
    b.beam(bark, [x, 1.77, z], [x + 1.6 * dx, 0.45, z + 1.6 * dz], 0.26, 0.058);
    const mid = [x + dx * h * 0.22, h * (0.46 + 0.33 * r()), z + dz * h * 0.25],
      end = [x + dx * h * (0.27 + 0.14 * r()), h * (0.78 + 0.22 * r()), z + dz * h * 0.33];
    b.beam(bark, [x + 0.22, h * 0.46, z], mid, h * 0.067, 0.169);
    b.beam(bark, mid, end, 0.176, 0.041);
    b.beam(bark, mid, [end[0] + r() * 1.1 - 0.55, end[1] - 0.35, end[2] + r()], 0.12, 0.025);
    if (!bare) {
      // Branch tips break under heavy beards of swamp lichen.
      const [ex, ey, ez] = end;
      for (let j = 0; j < 4; j++) {
        const s = (j % 2 ? 1 : -1) * (0.46 + r() * 0.65);
        const tip = [ex + s * dz, ey + (r() - 0.53) * 1.074, ez - s * dx];
        b.beam(bark, mid, tip, 0.074, 0.013, 5);
        for (let k = 0; k < 4; k++) {
          const [u, v, w] = tip,
            L = 0.23 + r() * h * 0.31;
          const q = k * 0.093;
          b.beam(
            choose(r, leaves),
            [u + q, v, w],
            [u + q - 0.174, v - L, w + q],
            0.036 + r() * 0.058,
            0.008,
            4
          );
        }
        if (r() > 0.32) b.chip(choose(r, leaves), ...tip, 0.613, 0.134, 0.434, [0.26, a, s * 0.29]);
      }
    }
  }
}
function balloon(b, r, x, z, storm) {
  const skin = storm
    ? [0x303141, 0x524760, 0x39394d, 0x27283b]
    : [0xbc573d, 0xe29d4a, 0xc57844, 0x994836, 0xeec25e];
  const y = 8.15;
  for (let i = 0; i < 16; i++) {
    const a = (i * tau) / 16,
      dx = Math.sin(a),
      dz = Math.cos(a);
    b.seed(skin[i % skin.length], x + dx * 1.9, y, z + dz * 1.9, 0.76, storm ? 2.54 + r() : 3.86, 1.42, [
      0,
      a,
      0
    ]);
    // Tie the front stays to the awning corners clear of the counter.
    const anchor =
      storm && dz > 0.6
        ? [x + (dx < 0 ? -2.158 : 2.158), 3.725, z + 1.058]
        : [x + dx * 1.82, 2.52, z + dz * 1.82];
    b.cord(
      0x51332b,
      [
        anchor,
        [x + dx * 2.22, 4.7, z + dz * 2.22],
        [x + dx * 3.36, y, z + dz * 3.36],
        [x + dx * 2.5, y + 3, z + dz * 2.5],
        [x, y + 3.99, z]
      ],
      0.039
    );
    if (storm) b.seed(choose(r, skin), x + dx * 2.22, y + r() * 2, z + dz * 2.22, 1.22, 1 + r(), 1.24);
    else if (i % 3 === 0)
      b.box(0x495843, x + dx * 3.32, y - 0.32, z + dz * 3.32, 0.81, 0.9, 0.047, [0, a, 0.23]);
  }
  b.drum(skin[1], x, y, z, 1.96, 7.78, 1.77, 16);
  b.ring(gold, x, y + 3.88, z, 1.74, 0.083);
  if (storm) {
    dock(b, r, x, z, 1.3, 5, 3);
    b.box(0x2b2235, x, 2.1, z - 1.42, 5, 2, 0.18);
    b.box(0x523843, x, 1.628, z + 1.18, 4.8, 0.694, 0.6);
  } else {
    b.drum(wood, x, 1.63, z, 1.35, 1.52, 1.88);
    for (let j = 0; j < 5; j++) b.ring(tan, x, 1.46 + 0.23 * j, z, 1.63 + 0.08 * j, 0.062);
    for (const s of [-1, 1])
      for (const t of [-1, 1])
        b.beam(silk, [x + s * 3.87, 0.88, z + t * 2.91], [x + s * 1.72, 6.6, z + t * 1.72], 0.038);
    for (const s of [-1, 1]) b.beam(tan, [-5 + s * 0.38, 0.86, 18], [-5 + s * 0.38, 5.4, 16], 0.06);
    for (let j = 0; j < 12; j++) b.box(tan, -5, 1 + j * 0.36, 17.92 - 0.16 * j, 0.81, 0.075, 0.121);
  }
}
function cottage(b, roof, r) {
  const x = 16,
    z = 20;
  // Four unrailed flights circle the well below the trapdoor.
  b.drum(0x4c4943, x, 3.5, z, 1.1, 7, 1.1, 16);
  for (let s = 0; s < 4; s++)
    for (let k = 0; k < 10; k++) {
      const a = (s * Math.PI) / 2,
        u = (k - 4.5) * 0.39;
      b.box(
        choose(r, oak),
        x + u * Math.cos(a) + 2 * Math.sin(a),
        0.16 + (s * 10 + k) * 0.175,
        z + 2 * Math.cos(a) - u * Math.sin(a),
        0.41,
        0.2,
        1.17,
        [0, a, 0]
      );
    }
  for (const a of [-4.6, 0, 4.6])
    for (const d of [-4.6, 0, 4.6]) {
      if (!a && !d) continue;
      b.beam(wood, [x + a * 1.18, -0.24, z + d * 1.14], [x + a, 7, z + d], 0.45, 0.29, 10);
      for (let i = 0; i < 5; i++) b.ring(tan, x + a * 1.05, 4.91 + i * 0.104, z + d * 1.044, 0.374, 0.065);
    }
  dock(b, r, x, z, 7, 11, 11);
  dock(b, r, x, z + 5.9, 7, 8.5, 2);
  for (let s = 0; s < 4; s++) {
    const a = (s * Math.PI) / 2,
      dx = Math.sin(a),
      dz = Math.cos(a);
    for (let j = 0; j < 24; j++) {
      const v = (j - 11.5) * 0.4;
      if (s === 0 && Math.abs(v) < 0.9) continue;
      b.box(choose(r, oak), x + dx * 4.8 + dz * v, 8.14, z + dz * 4.8 - dx * v, 0.39, 2.34, 0.21, [
        0,
        a,
        (r() - 0.5) * 0.04
      ]);
    }
    for (const u of [-3, 3]) {
      const X = x + dx * 4.98 + dz * u,
        Z = z + dz * 4.98 - dx * u;
      b.box(wood, X, 8.23, Z, 1.23, 1.58, 0.18, [0, a, 0]);
      for (const v of [-0.24, 0.24])
        b.box(0xffba57, X + dx * 0.108 + dz * v, 8.22, Z + dz * 0.108 - dx * v, 0.38, 1.12, 0.09, [0, a, 0]);
    }
  }
  for (let i = 0; i < 58; i++)
    b.seed(choose(r, leaves), 12 + r() * 8, 7.11, 25.25 + r() * 1.49, 0.117, 0.103, 0.155);
  b.ring(0x686253, x, 7.1, z, 1.65, 0.21);
  b.drum(0x1f5956, x, 7.06, z, 1.6, 0.1);
  // Overhanging timber storey and uneven courses of mossy shingles.
  roof.box(0x604737, x, 10.38, z, 12, 2.57, 10.5);
  for (const s of [-1, 1]) {
    for (let i = -5; i <= 5; i++) {
      roof.box(wood, x + i, 10.37, z + s * 5.31, 0.119, 2.6, 0.16);
      if (i % 3 === 0) roof.box(0xffbe5b, x + i + 0.42, 10.23, z + s * 5.31, 0.68, 1.22, 0.1);
    }
    for (let i = 0; i < 15; i++)
      for (let j = 0; j < 19; j++) {
        const col = choose(r, [0x3f4334, 0x41392d, 0x45473c, 0x60602f, 0x33433c]);
        const jitter = r() - 0.5,
          pitch = r(),
          twist = r() - 0.5;
        // A collapsed bay on the south slope exposes the old battens.
        const gap = s === 1 ? Math.hypot((j - 5.86) * 0.54, (i - 6.21) * 0.388) + 0.42 * jitter : 3;
        if (gap < 1) continue;
        const split = Math.max(0, 1.65 - gap);
        roof.box(
          col,
          x + (j - 9) * 0.74 + (i % 2 ? 0.13 : 0) + twist * split * 0.41,
          11.48 + i * 0.397 - 0.24 * Math.sin((j + 2) * 0.34) + 0.071 * jitter - split * 0.41,
          z + s * (6.26 - i * 0.428 + split * 0.36),
          0.731,
          0.195,
          0.78,
          [
            s * (0.76 + pitch * 0.15 + split * twist),
            (0.095 + 0.91 * split) * twist,
            0.141 * Math.sin(j * 0.33) + split * jitter
          ]
        );
      }
  }
  roof.beam(wood, [x - 7, 17.26, z], [x + 7, 17.26, z], 0.21, 0.21, 8);
  for (const s of [-1, 1])
    for (let i = 0; i < 14; i++)
      roof.box(0x544137, x + s * 6.01, 11.6 + i * 0.398, z, 0.22, 0.41, 12.4 - i * 0.853);
  roof.beam(0x584139, [x - 3, 13.7, z + 1], [x - 3.68, 18.19, z + 1.23], 0.66, 0.51, 9);
  for (const h of [0, 0.24, 0.31])
    roof.ring(wood, x - 3.68 + 0.154 * h, 18.19 - h, z + 1.23, 0.54, h === 0 ? 0.12 : 0.071, [
      Math.PI / 2 + 0.033,
      0,
      0.151
    ]);
}

function line(b, r, start, end) {
  const v = new T.Vector3(...start),
    w = new T.Vector3(...end),
    length = v.distanceTo(w);
  const ang = -Math.atan2(w.z - v.z, w.x - v.x);
  const at = (t) => {
    const p = v.clone().lerp(w, t);
    p.y -= 6 * t * (1 - t);
    return p.toArray();
  };
  b.cord(
    0xca9a64,
    Array.from({ length: 11 }, (_, i) => at(i / 10)),
    0.045,
    26
  );
  for (let j = 1; j < length - 1; j += 0.91 + r() * 0.61) {
    if (r() < 0.1) continue;
    const [x, y, z] = at(j / length),
      h = 0.55 + r() * 0.62,
      color = choose(r, [0xd2b479, 0x964033, 0x535f49, 0x703848, 0xdfb654]);
    b.box(color, x, y - h / 2, z, 0.71, h, 0.047, [0.08, ang, 0.1 * r()]);
    b.box(choose(r, reed), x, y - h * 0.68, z + 0.02, 0.21, 0.23, 0.069, [0.08, ang, 0.29]);
    b.box(wood, x, y + 0.015, z, 0.055, 0.23, 0.066, [0, ang, 0.1]);
    if (j % 2 > 1) b.box(color, x, y - h * 0.25, z, 1.02, 0.29, 0.043, [0, ang, 0.05]);
  }
}
export function district(root, data, cells, props) {
  const area = new T.Group(),
    b = new Batch(),
    roof = new Batch(),
    home = new Batch(),
    top = new Batch(),
    r = random(824);
  root.add(area);
  for (const p of data.banks) bank(b, p, r);
  const growing = random("lilies");
  for (let i = 0; i < 140; i++) {
    const a = 10 + growing() * 46 - 22,
      d = 6 + growing() * 31;
    for (let j = 0; j < 9; j++) {
      const x = a + 3 * growing() - 1.5,
        z = d + 3 * growing() - 1.5,
        w = 0.07 + growing() * 0.33;
      b.drum(choose(growing, leaves), x, 0.02, z, w, 0.025, w, 8);
      if (growing() < 0.095) b.chip(0xf4cbb9, x, 0.117, z, 0.123, 0.14, 0.12);
    }
  }
  for (const c of cells) {
    if (c.on !== "mud" || growing() > 0.49) continue;
    const x = c.x + data.origin[0] + growing() - 0.5,
      z = -c.y + data.origin[1] + growing() - 0.5;
    const color = choose(growing, leaves);
    b.chip(color, x, 0.632, z, 0.38 + growing() * 0.42, 0.072, 0.46, [0, growing() * tau, 0]);
    if (growing() < 0.35) {
      for (let j = 0; j < 4; j++)
        b.chip(
          choose(growing, leaves),
          x + growing() * 0.43,
          0.77,
          z + growing() * 0.42,
          0.072,
          0.12 + growing() * 0.27,
          0.045,
          [growing() - 0.5, j, growing() - 0.5]
        );
      if (growing() < 0.27) b.chip(0xf1c473, x + 0.2, 0.97, z + 0.24, 0.095, 0.08, 0.096);
    }
  }
  for (const p of data.paths) path(b, r, p);
  for (const h of data.huts) hut(b, roof, r, h);
  for (const [x, z] of data.pads) {
    b.drum(0x69813c, x, 0.07, z, 1.33, 0.115, 1.35, 18);
    for (let i = 0; i < 9; i++)
      b.beam(
        0x829444,
        [x, 0.14, z],
        [x + 1.23 * Math.sin(0.69 * i), 0.14, z + 1.23 * Math.cos(0.69 * i)],
        0.022
      );
  }
  for (const [x, z] of data.boats) {
    b.seed(wood, x, 0.1, z, 0.84, 0.27, 2);
    for (const s of [-1, 1]) {
      b.cord(
        tan,
        [
          [x, 0.59, z - 2],
          [x + s * 0.72, 0.45, z],
          [x, 0.59, z + 2]
        ],
        0.098
      );
      b.box(tan, x, 0.31, z + s * 0.63, 1.5, 0.1, 0.39);
      b.beam(tan, [x, 0.5, z], [x + s * 1.9, 0.13, z - 0.96], 0.054);
    }
  }
  for (const [x, z] of data.stones)
    if (x !== -17) b.chip(0x75796a, x, 0.042, z, 1.07, 0.39, 1.1, [0, r() * 3, 0]);
  dock(b, r, -7, 16, 0.87, 9, 7);
  balloon(b, r, -7, 16, false);
  balloon(b, r, 51, -3, true);
  for (const z of [-5, -3])
    for (let i = 0; i < 10; i++)
      b.beam(wood, [39 + i * 0.24, 1, z + 0.53], [39 + i * 0.24 + r() * 0.1, 3.33, z + 0.49], 0.059);
  b.drum(0x654b33, 36, 0.66, 2, 2.4, 0.067);
  tree(b, r, 36, 2, 5.1, true);
  for (const s of [-1, 1])
    for (let i = 0; i < 17; i++)
      b.ring(
        0x4c4944,
        36 + s * (0.54 + i * 0.092),
        0.81 + Math.exp(-i * 0.43),
        2,
        0.072,
        0.022,
        [(i % 2) * 1.57, 0, 0],
        7
      );
  dock(b, r, 33, 8, 0.9, 9, 9);
  dock(b, r, 33, 5.8, 2.4, 9, 4.4);
  tree(b, r, 33, 8, 8.95);
  for (const [x, z, w] of [
    [30, 6, 2.5],
    [35, 6, 3],
    [33, 10, 3.1]
  ]) {
    for (let i = 0; i < 6; i++)
      roof.drum(
        choose(r, reed),
        x,
        4.3 + i * 0.69,
        z,
        w * (1.17 - i * 0.175),
        0.8,
        w * (0.91 - i * 0.175),
        18
      );
    for (let i = 0; i < 6; i++)
      b.drum(wood, x + w * Math.sin((i * tau) / 6), 2.6, z + w * Math.cos((i * tau) / 6), 0.112, 3.6);
  }
  for (let i = 0; i < 36; i++) {
    const a = i * 2.39,
      d = 1 + Math.sqrt(i) * 0.67,
      x = 46 + Math.sin(a) * d,
      z = 45 + Math.cos(a) * d;
    const h = 0.52 + r() * 1.04;
    b.drum(silk, x, 0.61 + h * 0.5, z, 0.127, h, 0.09);
    b.seed(i % 3 ? 0x94897c : 0xaa6041, x, 0.65 + h, z, 0.53, 0.26, 0.56);
    for (let k = 0; k < 4; k++)
      b.seed(0xdacdb1, x + r() * 0.5 - 0.25, 0.872 + h, z + r() * 0.47 - 0.22, 0.075, 0.039, 0.07);
  }
  b.drum(wood, 11, 1.55, 58, 0.17, 1.12);
  for (let i = 0; i < 6; i++)
    b.seed(0x7d3439, 40 + 1.57 * Math.sin(i), 1.13, 51 + 1.57 * Math.cos(i), 0.37, 0.15, 0.37);
  b.box(tan, 40, 1.26, 51, 0.88, 0.53, 0.57);
  b.box(wood, 19, 1.28, 48, 0.85, 0.58, 0.7);
  b.seed(0x233d30, 17, 2, 39, 1.78, 1.19, 1.78);
  b.drum(0x314d3d, 17, 2.93, 39, 1.36, 0.18);
  b.ring(0x917143, 17, 3.04, 39, 0.32, 0.073, [0, 0, 0]);
  for (let i = 0; i < 6; i++)
    b.beam(
      0x302a1f,
      [17 + Math.sin(i) * 1.6, 0.6, 39 + Math.cos(i) * 1.6],
      [17 + Math.sin(i), 1.7, 39 + Math.cos(i)],
      0.119
    );
  for (let i = 0; i < 36; i++)
    b.chip(i % 2 ? 0xb64d16 : 0x492c1b, 17 + r() * 2 - 1, 0.85, 39 + r() * 2 - 1, 0.3, 0.2, 0.3);
  b.drum(0x6e733b, 0, 1.2, 44, 4.36, 1.4, 2.52, 16);
  dock(b, r, 0, 44, 4, 5, 5);
  b.drum(wood, 0, 4.61, 42, 0.083, 1.32);
  b.beam(gold, [-0.28, 5.16, 42.68], [0.57, 5.45, 41.05], 0.11, 0.22);
  for (const [x, z] of [
    [-25, 20],
    [-21, 18],
    [-18, 25],
    [-15, 28],
    [-9, 30],
    [-24, 26],
    [-18, 44],
    [-11, 46],
    [-5, 49],
    [5, 53],
    [6, 62],
    [31, 55],
    [35, 57],
    [53, 48],
    [51, 37],
    [39, 32],
    [44, 23],
    [27, 40],
    [27, -4],
    [47, 5],
    [49, 59],
    [36, 63],
    [-7, 58],
    [-15, 57],
    [1, 60]
  ])
    tree(b, r, x, z, 3 + r() * 4);
  const washing = new Batch();
  line(washing, r, [-6.93, 3.45, 3.66], [10.61, 7.88, 14.61]);
  line(washing, r, [28.65, 4.4, 12.35], [21.4, 7.88, 14.61]);
  line(washing, r, [2.32, 4.39, 41.68], [10.61, 7.88, 25.39]);
  const branch = new Batch();
  line(branch, r, [30.5, 6.45, 31.5], [21.4, 7.88, 25.39]);
  const treeLine = branch.mesh(),
    lines = washing.mesh();
  const mist = lakeMist(area);
  for (const rope of [treeLine, lines]) {
    rope.castShadow = false;
    rope.material.transparent = true;
    const finish = rope.material.onBeforeCompile;
    rope.material.onBeforeCompile = (shader, gl) => {
      finish(shader, gl);
      shader.uniforms.nearHouse = mist.clear;
      shader.fragmentShader =
        "uniform bool nearHouse;\n" +
        shader.fragmentShader.replace(
          "#include <opaque_fragment>",
          `
        if(!nearHouse) diffuseColor.a*=smoothstep(9.,16.,distance(localPoint.xz,vec2(16.,20.)));
        if(diffuseColor.a<.01) discard;
        #include <opaque_fragment>`
        );
    };
    area.add(rope);
  }
  cottage(home, top, r);
  const wear = new T.Group();
  area.add(wear);
  const drift = outerMarsh(wear, props, data),
    layers = cottageLayers(area, props);
  const structures = weather(b.mesh()),
    roofs = weather(roof.mesh()),
    hutBase = weather(home.mesh()),
    peak = weather(top.mesh());
  area.add(structures, roofs, hutBase, peak);
  return {
    anchor(tree) {
      // The tree is a movable piece. Its clothesline belongs at the original anchor.
      treeLine.visible = !!tree && tree.x + data.origin[0] === 32 && -tree.y + data.origin[1] === 33;
    },
    statics: [structures, roofs, hutBase, peak, wear, layers.house, layers.roof],
    sync(wide, near, closed,autoHut) {
      area.visible = wide;
      roofs.visible = closed;
      mist.clear.value = autoHut==null ? near : autoHut===2;
      hutBase.visible = layers.house.visible = near;
      peak.visible = layers.roof.visible = near && closed;
    },
    advance(t) {
      mist.time.value = t;
      drift(t);
      layers.advance(t);
    }
  };
}
