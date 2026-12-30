import * as T from "three";

export const tau = 2 * Math.PI;
export function random(seed) {
  let n = 347;
  for (const c of String(seed)) n = Math.imul(n ^ c.charCodeAt(0), 16777619);
  return () => {
    n = (Math.imul(1664525, n) + 1013904223) >>> 0;
    return n / 4294967296;
  };
}
const box = new T.BoxGeometry(),
  seed = new T.SphereGeometry(1, 10, 7),
  chip = new T.IcosahedronGeometry(1, 0);
const up = new T.Vector3(0, 1, 0);
const vec = (a) => new T.Vector3(...a);

// Bake a set of small parts into one indexed mesh. Moving a pawn costs one transform.
export class Batch {
  constructor() {
    this.pos = [];
    this.normals = [];
    this.indices = [];
    this.colors = [];
  }
  add(geometry, c, x, y, z, w = 1, h = 1, d = 1, rotation) {
    const { position, normal } = geometry.attributes;
    const start = this.pos.length / 3,
      index = geometry.index;
    const q = rotation?.isQuaternion
      ? rotation
      : new T.Quaternion().setFromEuler(new T.Euler(...(rotation ?? [0, 0, 0]), "YXZ"));
    const v = new T.Vector3(),
      color = new T.Color(c);
    for (let i = 0; i < position.count; i++) {
      v.fromBufferAttribute(position, i);
      v.set(v.x * w, v.y * h, v.z * d).applyQuaternion(q);
      this.pos.push(x + v.x, y + v.y, z + v.z);
      v.fromBufferAttribute(normal, i);
      v.set(v.x / w, v.y / h, v.z / d)
        .normalize()
        .applyQuaternion(q);
      this.normals.push(v.x, v.y, v.z);
      this.colors.push(color.r, color.g, color.b);
    }
    for (let i = 0; i < (index?.count ?? position.count); i++)
      this.indices.push(start + (index ? index.getX(i) : i));
  }
  box(c, x, y, z, w, h, d, rot) {
    this.add(box, c, x, y, z, w, h, d, rot);
  }
  seed(c, x, y, z, w, h, d, rot) {
    this.add(seed, c, x, y, z, w, h, d, rot);
  }
  chip(c, x, y, z, w, h, d, rot) {
    this.add(chip, c, x, y, z, w, h, d, rot);
  }
  drum(c, x, y, z, r, h, top = r, sides = 12, rot) {
    this.add(new T.CylinderGeometry(top, r, h, sides), c, x, y, z, 1, 1, 1, rot);
  }
  ring(c, x, y, z, r, wire, rot = [Math.PI / 2, 0, 0], n = 24) {
    this.add(new T.TorusGeometry(r, wire, 5, n), c, x, y, z, 1, 1, 1, rot);
  }
  beam(c, a, b, r, top = r, n = 7) {
    const dir = vec(b).sub(vec(a)),
      length = dir.length(),
      mid = vec(a).lerp(vec(b), 0.5);
    this.drum(
      c,
      mid.x,
      mid.y,
      mid.z,
      r,
      length,
      top,
      n,
      new T.Quaternion().setFromUnitVectors(up, dir.normalize())
    );
  }
  cord(c, points, r, n = 14) {
    this.add(new T.TubeGeometry(new T.CatmullRomCurve3(points.map(vec)), n, r, 5), c, 0, 0, 0);
  }
  mesh(options = {}) {
    const g = new T.BufferGeometry();
    for (const [key, data] of [
      ["position", this.pos],
      ["normal", this.normals],
      ["color", this.colors]
    ])
      g.setAttribute(key, new T.Float32BufferAttribute(data, 3));
    g.setIndex(this.indices);
    const mat = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.88, ...options });
    // Fine flecks of fibre in the wood, stone and handmade pieces, in object space.
    mat.onBeforeCompile = (s) => {
      s.vertexShader =
        "varying vec3 localPoint;\n" +
        s.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\nlocalPoint=position;");
      s.fragmentShader =
        "varying vec3 localPoint;\n" +
        s.fragmentShader.replace(
          "#include <color_fragment>",
          `#include <color_fragment>
       vec3 grain=fract(floor(localPoint*125.)*vec3(.1031,.1030,.0973));
       grain+=dot(grain,grain.yxz+33.33);
       diffuseColor.rgb*=.79+.36*fract((grain.x+grain.y)*grain.z);`
        );
    };
    const m = new T.Mesh(g, mat);
    m.castShadow = m.receiveShadow = true;
    return m;
  }
}

export function bucket(b, x, y, z, s, water) {
  b.drum(0x935732, x, y + s * 0.5, z, s * 0.46, s, s * 0.58, 10);
  for (const a of [0.15, 0.88]) b.ring(0x473b32, x, y + s * a, z, s * (0.46 + a * 0.12), s * 0.055);
  b.drum(water ? 0x6bb2a8 : 0x301f1b, x, y + s, z, s * 0.48, 0.014);
  b.cord(
    0xb78d63,
    [
      [x - s * 0.55, y + 0.8 * s, z],
      [x, y + 1.53 * s, z],
      [x + s * 0.55, y + 0.8 * s, z]
    ],
    s * 0.038
  );
}
