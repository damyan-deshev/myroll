import * as T from "three";
import { cascade } from "./waterfall.js";

const { sin, cos, PI } = Math;

// Fractured, battered stone. Only the cap of a playable rock is level.
// Accumulate the individual faces in one buffer to share the rock material.
function outcrops(scene, R, bump) {
  const pos = [],
    uv = [],
    rgb = [];
  function face(a, b, c, color, vertical) {
    const value = new T.Color(color).multiplyScalar(0.78 + R() * 0.38);
    for (const v of [a, b, c]) {
      pos.push(...v);
      rgb.push(value.r, value.g, value.b);
      uv.push((v[0] + v[2] * 0.47) * 0.44, (vertical ? v[1] : v[2]) * 0.44);
    }
  }
  function rock(x, y, z, w, h, d, stone, cap, solid = false) {
    const n = 8 + Math.floor(R() * 4),
      rot = R() * PI;
    const profile = Array.from({ length: n }, (_, i) => {
      const a = rot + (i * 2 * PI) / n;
      const r = solid ? 0.97 + 0.09 * R() : 0.81 + 0.38 * R();
      return [cos(a) * r, sin(a) * r];
    });
    let last;
    const offset = (R() - 0.5) * (solid ? 0.23 : 0.68);
    for (const [elevation, radius] of [
      [-0.04, solid ? 1.13 : 1.32],
      [0.19, 1.11],
      [0.65, 0.99],
      [solid ? 0.9 : 0.84, 0.92],
      [1, solid ? 0.79 : 0.69]
    ]) {
      const ring = profile.map(([u, v]) => {
        const r = radius * (solid && elevation === 1 ? 1 : 0.91 + 0.18 * R());
        const noise = elevation === 1 && solid ? 0 : (R() - 0.5) * 0.12;
        return [
          x + w * 0.5 * (u * r + offset * (1 - elevation)),
          y + h * (elevation + noise),
          z + d * 0.5 * v * r
        ];
      });
      if (last)
        for (let i = 0; i < n; i++) {
          const j = (i + 1) % n,
            tone = elevation === 1 && R() > 0.28 ? cap : stone;
          face(last[i], ring[i], last[j], tone, true);
          face(ring[i], ring[j], last[j], tone, true);
        }
      last = ring;
    }
    for (let i = 0; i < n; i++) face([x, y + h, z], last[(i + 1) % n], last[i], cap, false);
  }
  function finish() {
    const geo = new T.BufferGeometry();
    for (const [name, values, n] of [
      ["position", pos, 3],
      ["uv", uv, 2],
      ["color", rgb, 3]
    ])
      geo.setAttribute(name, new T.Float32BufferAttribute(values, n));
    geo.computeVertexNormals();
    const stone = new T.MeshStandardMaterial({
      vertexColors: true,
      map: bump,
      bumpMap: bump,
      bumpScale: 0.087,
      roughness: 0.88,
      flatShading: true
    });
    stone.onBeforeCompile = (shader) => {
      shader.fragmentShader = shader.fragmentShader.replace(
        "#include <map_fragment>",
        `
        vec3 grain=texture2D(map,vMapUv).rgb;
        diffuseColor.rgb*=.37+1.26*grain;
      `
      );
    };
    const mesh = new T.Mesh(geo, stone);
    mesh.castShadow = mesh.receiveShadow = true;
    scene.add(mesh);
  }
  return { rock, finish };
}

function grass(scene, R, clock, clusters, straw) {
  const pos = [],
    colors = [],
    wind = [];
  for (const [x, y, z, scale] of clusters) {
    const seed = R() * 7;
    for (let j = 0; j < 21; j++) {
      const a = j * 2.39,
        l = R() * 0.18 * scale;
      const px = x + l * cos(a),
        pz = z + l * sin(a),
        h = (0.13 + R() * 0.36) * scale;
      const tint = new T.Color(straw ? 0xe9bd63 : R() < 0.4 ? 0x86a737 : 0x315827).multiplyScalar(
        0.65 + R() * 0.55
      );
      const dx = 0.028 * cos(a),
        dz = 0.028 * sin(a);
      pos.push(
        px - dx,
        y,
        pz - dz,
        px + dx,
        y,
        pz + dz,
        px + 0.28 * h * sin(a),
        y + h,
        pz + 0.31 * h * cos(a)
      );
      for (const light of [0.48, 0.48, 1.85]) colors.push(tint.r * light, tint.g * light, tint.b * light);
      wind.push(0, seed, 0, seed, h, seed);
    }
  }
  const geo = new T.BufferGeometry();
  geo.setAttribute("position", new T.Float32BufferAttribute(pos, 3));
  geo.setAttribute("color", new T.Float32BufferAttribute(colors, 3));
  geo.setAttribute("gust", new T.Float32BufferAttribute(wind, 2));
  geo.computeVertexNormals();
  const mat = new T.MeshStandardMaterial({ side: T.DoubleSide, vertexColors: true, roughness: 0.85 });
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.seasonTime = clock;
    shader.vertexShader =
      "uniform float seasonTime; attribute vec2 gust;\n" +
      shader.vertexShader.replace(
        "#include <begin_vertex>",
        `
      #include <begin_vertex>
      transformed.x+=gust.x*(.2+.22*sin(seasonTime*1.41+position.z+position.x*.48)+.09*sin(seasonTime*3.1+gust.y));
      transformed.z+=gust.x*.11*sin(seasonTime*2.14+gust.y+position.x);
    `
      );
  };
  const mesh = new T.Mesh(geo, mat);
  mesh.receiveShadow = true;
  scene.add(mesh);
}

export function countryside(tools, bump, clock) {
  const { layout, scene, R, part, feet } = tools;
  const { cols: w, rows: h } = layout.grid;
  const sand = layout.landscape === "beach";
  const { rock, finish } = outcrops(scene, R, bump);
  const tufts = [];
  const earth = sand ? 0xb27a42 : 0x544235;
  part("slab", "stone", earth, 0, -0.38, 0, w, 0.74, h);
  part("slab", "stone", sand ? 0xe0b05a : 0x627445, 0, -0.095, 0, w + 0.035, 0.16, h + 0.035);
  const perches = layout.cells.filter((c) => c.z);
  for (const c of perches) {
    const x = c.x,
      z = -c.y,
      top = c.z;
    feet.push([x, z, 0.56]);
    if (c.on === "relief-stump") {
      part("drum", "stone", 0x523620, x, top * 0.48, z, 0.97, top, 0.97);
      for (let j = 0; j < 10; j++) {
        const a = j * 0.628;
        part(
          "taper",
          "matte",
          j % 2 ? 0x4a2f1e : 0x68462a,
          x + 0.47 * sin(a),
          top * 0.46,
          z + 0.47 * cos(a),
          0.22,
          0.91 * top,
          0.2,
          a,
          0,
          -0.19
        );
      }
      for (const [i, tone] of [0x9b683e, 0xd3a263, 0xb9844b, 0xcd975d].entries())
        part("drum", "matte", tone, x, top - 0.026 + i * 0.003, z, 0.88 - i * 0.17, 0.037, 0.88 - i * 0.17);
    } else if (c.on === "relief-log") {
      const along = perches.some((p) => p.on === c.on && p.y === c.y && Math.abs(p.x - c.x) === 1);
      const angle = along ? 0 : PI / 2;
      part("drum", "stone", 0x633f25, x, top - 0.38, z, 0.76, 1.01, 0.76, angle, PI / 2);
      for (const d of [-1, 1]) {
        const endX = x + (along ? d : 0),
          endZ = z + (along ? 0 : d);
        if (perches.some((p) => p.x === endX && -p.y === endZ && p.on === c.on)) continue;
        part(
          "drum",
          "matte",
          0xce9755,
          (x + endX) / 2,
          top - 0.38,
          (z + endZ) / 2,
          0.62,
          0.034,
          0.62,
          angle,
          PI / 2
        );
      }
      for (let i = -3; i <= 3; i++) {
        const a = i * 0.47,
          side = 0.35 * sin(a);
        part(
          "drum",
          "stone",
          i % 2 ? 0x51341f : 0x815338,
          x + (along ? 0 : side),
          top - 0.39 + 0.33 * cos(a),
          z + (along ? side : 0),
          0.122,
          1.03,
          0.122,
          angle,
          PI / 2
        );
      }
      if (R() < 0.46) {
        const s = R() > 0.5 ? 1 : -1;
        part(
          "taper",
          "stone",
          0x584025,
          x + (along ? 0 : s * 0.41),
          0.29,
          z + (along ? s * 0.41 : 0),
          0.14,
          0.55,
          0.18,
          angle,
          0,
          s * 0.83
        );
      }
    } else {
      const pale = sand ? 0xc2a077 : 0x8c9283;
      const moss = sand ? 0xb6956c : 0x85924d;
      const wide = c.on === "relief-rock" ? 1.2 : 1.13;
      rock(x, 0, z, wide, top, wide, sand ? 0x87664d : 0x626664, R() > 0.4 ? pale : moss, true);
      for (let j = 0; j < 4; j++) {
        const a = R() * PI * 2;
        rock(
          x + 0.58 * cos(a),
          0,
          z + 0.58 * sin(a),
          0.15 + 0.27 * R(),
          0.11 + 0.28 * R(),
          0.32,
          0x535146,
          pale
        );
      }
    }
    for (let i = 0; i < 5; i++) {
      const a = R() * PI * 2;
      tufts.push([x + 0.59 * cos(a), 0, z + 0.59 * sin(a), 0.7 + 0.61 * R()]);
    }
  }
  for (const [, u, v, s] of layout.sites)
    for (let i = 0; i < 8; i++) {
      const a = R() * PI * 2;
      tufts.push([u - w / 2 + 0.63 * s * cos(a), 0, v - h / 2 + 0.63 * s * sin(a), 0.73 + R()]);
    }
  for (const c of layout.cells) {
    if (c.z || R() > 0.19) continue;
    tufts.push([c.x + 0.39 * (R() > 0.5 ? 1 : -1), 0, -c.y + 0.37, 0.37 + 0.41 * R()]);
  }
  const flow = layout.landscape === "cliff" ? cascade(tools, rock, tufts, clock) : undefined;
  finish();
  grass(scene, R, clock, tufts, sand);
  return flow;
}
