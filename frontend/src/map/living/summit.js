import * as T from "three";

const { PI, cos, sin } = Math;

// Suspended votives on the exposed edge of each gallery. Keep both ends
// of every stair and all tile centres free for picking and movement.
function votives({ layout, p, R, scene, part, glow }) {
  const anchors = new Map();
  for (const cell of layout.cells) {
    if (!cell.on.startsWith("deck")) continue;
    const prev = anchors.get(cell.level);
    if (!prev || cell.y > prev.y || (cell.y === prev.y && cell.x < prev.x)) anchors.set(cell.level, cell);
  }
  const metal = new T.MeshStandardMaterial({ color: p.trim, metalness: 0.62, roughness: 0.35 });
  const drops = [];
  for (const [level, c] of anchors) {
    const x = c.x - 0.5,
      z = -c.y - 0.5;
    const h = c.z + 1.65 + R() * 0.27;
    part("shaft", "metal", p.base, x, c.z + 0.9, z, 0.12, 2, 0.12);
    part("box", "metal", p.trim, x - 0.31, h, z, 0.78, 0.095, 0.12);
    const chain = new T.Group();
    chain.position.set(x - 0.61, h, z);
    scene.add(chain);
    const geometry = new T.TorusGeometry(0.073, 0.017, 5, 10);
    const length = 6 + Math.floor(R() * 4);
    for (let i = 0; i < length; i++) {
      const link = new T.Mesh(geometry, metal);
      link.rotation.y = i % 2 ? PI / 2 : 0;
      link.position.y = -0.11 * i;
      chain.add(link);
    }
    const crystal = new T.Mesh(new T.OctahedronGeometry(0.133), new T.MeshBasicMaterial({ color: p.fire }));
    crystal.scale.y = 1.6;
    crystal.position.y = -0.11 * length - 0.11;
    chain.add(crystal);
    glow(x - 0.61, h + crystal.position.y, z, 0.4, p.fire, level % 2 === 0);
    drops.push({ chain, phase: R() * PI * 2, rate: 1.55 + R() * 0.5 });
  }
  return (t) => {
    for (const { chain, phase, rate } of drops)
      chain.rotation.z = 0.1 * sin(t * rate + phase) + 0.04 * sin(0.7 * t + phase);
  };
}

// Pinioned wings for the dragon thrones. Each sail is stretched between
// curved spars, with a loose trailing edge and a hinge at the root.
function wings(wheel, brass, phase) {
  const membrane = new T.MeshStandardMaterial({
    side: T.DoubleSide,
    color: 0x9c2619,
    emissive: 0x611306,
    roughness: 0.63,
    flatShading: true
  });
  const sails = [];
  for (const sign of [-1, 1]) {
    const wing = new T.Group();
    wing.position.set(sign * 1.64, -0.42, -0.49);
    wing.scale.x = sign;
    wheel.add(wing);
    const wrist = new T.Vector3(1.38, 1.42, -0.38);
    const tips = [
      [3.5, 1.94, -1.2],
      [3.07, 0.62, -0.52],
      [2.46, -0.22, 0.04],
      [1.44, -0.89, 0.32],
      [0.04, -0.66, 0]
    ];
    const paths = tips.map(
      ([a, b, c]) =>
        new T.QuadraticBezierCurve3(
          wrist,
          new T.Vector3(0.5 * (a + 1.38) + 0.34, 0.5 * (b + 1.42) + 0.22, c * 0.24 - 0.42),
          new T.Vector3(a, b, c)
        )
    );
    paths.push(new T.QuadraticBezierCurve3(wrist, new T.Vector3(0.52, 0.63, -0.58), new T.Vector3()));
    for (const [i, path] of paths.entries()) {
      wing.add(new T.Mesh(new T.TubeGeometry(path, 10, i === 0 || i === 5 ? 0.069 : 0.035, 5, false), brass));
      if (i === 0) continue;
      const shape = new T.PlaneGeometry(1, 1, 6, 9);
      const { position, uv } = shape.attributes;
      for (let j = 0; j < position.count; j++) {
        const u = uv.getX(j),
          v = uv.getY(j) * (1 - 0.18 * sin(PI * u));
        const point = path.getPoint(v).lerp(paths[i - 1].getPoint(v), u);
        position.setXYZ(j, point.x, point.y, point.z + 0.19 * sin(PI * u) * v);
      }
      shape.computeVertexNormals();
      const mesh = new T.Mesh(shape, membrane);
      mesh.castShadow = true;
      wing.add(mesh);
    }
    sails.push({ sign, wing });
  }
  return (t) => {
    for (const { sign, wing } of sails) {
      const gust = sin(t * 0.72 + phase + sign * 0.09) + 0.26 * cos(t * 1.77 + phase);
      wing.rotation.set(0.086 * gust, sign * (0.06 + 0.23 * gust), sign * 0.087 * gust);
    }
  };
}

function satellites(wheel, brass, light, phase) {
  const tracks = [];
  for (let i = 0; i < 3; i++) {
    const r = 1.86 + i * 0.48;
    const ring = new T.Mesh(new T.TorusGeometry(r, 0.018, 6, 80), i === 1 ? light : brass);
    const planet = new T.Mesh(new T.SphereGeometry(0.12 + i * 0.031, 12, 10), i === 1 ? brass : light);
    planet.position.x = r;
    ring.add(planet);
    wheel.add(ring);
    tracks.push(ring);
  }
  return (t) =>
    tracks.forEach((ring, i) =>
      ring.rotation.set(
        1.28 + 0.18 * sin(phase + i + t * 0.33),
        (i - 1) * 0.52,
        t * (0.26 + i * 0.18) + i * 2.35 + phase,
        "YXZ"
      )
    );
}

export function summit(tools) {
  const { layout, p, R, scene, part, glow } = tools;
  const sway = layout.crawl ? votives(tools) : undefined;
  if (!layout.crown) return sway;
  const { tile, trim, base, fire } = p;
  const top = layout.cells.reduce((h, c) => Math.max(h, c.z), 0);
  const deck = layout.cells.filter((c) => c.z === top);
  const back = Math.max(...deck.map((c) => c.y));
  const edge = deck.filter((c) => c.y === back);
  const x = edge.reduce((sum, c) => sum + c.x, 0) / edge.length;
  const z = -back - 0.68;
  const k = Math.min(1.43, Math.max(0.73, layout.grid.cols / 18), Math.sqrt(deck.length) / 4);
  const fang = layout.crown === "fang",
    gate = layout.crown === "gate",
    bloom = layout.crown === "laurel";
  const height = fang ? 2.45 : gate ? 2.05 : 2.28;
  const y = top + k * height;
  const color = fang ? 0xff670c : fire;
  const phase = R() * 2 * PI;
  function sculpt(type, mat, tint, u, v, w, h, d, angle = 0, depth = 0) {
    part(type, mat, tint, x + k * u, top + k * v, z + k * depth, k * w, k * h, k * d, 0, angle);
  }
  // The horns curve inwards in tapered, overlapping segments. The laurel
  // leaves follow the tangent of an open elliptical wreath.
  for (const side of [-1, 1]) {
    sculpt("slab", "stone", base, 1.4 * side, 0.14, 0.72, 0.35, 0.72);
    sculpt("slab", "metal", trim, 1.4 * side, 0.36, 0.66, 0.1, 0.66);
    if (fang) {
      let a = 1.38,
        b = 0.34;
      for (let i = 1; i <= 9; i++) {
        const f = i / 9;
        const u = 1.38 + 0.94 * sin(f * PI * 0.94) - 0.25 * f;
        const v = 0.36 + 3.72 * f;
        const radius = 0.68 * (1 - f) + 0.12;
        const angle = side * Math.atan2(a - u, v - b);
        sculpt(
          i === 9 ? "spike" : "shaft",
          i % 3 ? "stone" : "metal",
          i % 3 ? tile : trim,
          ((a + u) * side) / 2,
          (b + v) / 2,
          radius,
          Math.hypot(u - a, v - b) + 0.14,
          radius,
          angle
        );
        if (i < 7)
          sculpt(
            "spike",
            "metal",
            base,
            (u + 0.26) * side,
            v + 0.23,
            radius * 0.57,
            1.11 - f * 0.5,
            radius * 0.65,
            -side * 0.88
          );
        a = u;
        b = v;
      }
    } else if (bloom) {
      for (let i = 0; i < 12; i++) {
        const t = i * 0.18 - 0.87;
        const u = side * 1.78 * cos(t),
          v = 1.92 + 1.9 * sin(t);
        sculpt("shaft", "metal", trim, u, v, 0.12, 0.43, 0.12, side * t);
        for (const j of [-1, 1])
          sculpt(
            "leaf",
            "metal",
            j > 0 ? trim : tile,
            u + side * j * 0.17 * cos(t),
            v + j * 0.17 * sin(t),
            0.27,
            0.64,
            0.105,
            side * (t - j * 0.84),
            0.07 * j
          );
      }
    } else {
      sculpt("shaft", "stone", tile, side * 1.41, 1.43, 0.44, 2.2, 0.44);
      for (const h of [0.57, 2.27, 2.5]) sculpt("slab", "metal", trim, side * 1.41, h, 0.57, 0.11, 0.57);
      sculpt("spike", "metal", trim, side * 1.41, 3.04, 0.47, 1.04, 0.47);
      if (gate)
        for (let i = 0; i < 8; i++) {
          const t = ((i + 0.5) * PI) / 16;
          sculpt(
            "slab",
            "stone",
            i % 3 ? tile : base,
            side * 1.36 * cos(t),
            2.48 + 1.36 * sin(t),
            0.4,
            0.258,
            0.5,
            side * t
          );
        }
    }
  }
  const brass = new T.MeshStandardMaterial({
    color: trim,
    metalness: 0.59,
    roughness: 0.27,
    emissive: trim,
    emissiveIntensity: 0.31
  });
  const light = new T.MeshBasicMaterial({ color, toneMapped: false });
  const wheel = new T.Group();
  scene.add(wheel);
  wheel.position.set(x, y, z);
  wheel.scale.setScalar(k);
  const orbit = new T.Group();
  wheel.add(orbit);
  const teeth = fang ? 14 : bloom ? 20 : gate ? 8 : 28;
  const radius = gate ? 0.88 : 1.07;
  for (let i = 0; i < teeth; i++) {
    const t = (i * PI * 2) / teeth;
    sculpt(
      "facet",
      i % 2 ? "metal" : "glow",
      i % 2 ? trim : color,
      cos(t) * radius,
      height + sin(t) * radius,
      0.105,
      i % 2 ? 0.24 : 0.15,
      0.11,
      t - PI / 2
    );
  }
  wheel.add(new T.Mesh(new T.TorusGeometry(radius, 0.039, 9, 80), brass));
  const inner = new T.Mesh(new T.TorusGeometry(0.64, 0.021, 8, 64), light);
  orbit.add(inner);
  for (let i = 0; i < 3; i++) {
    const t = (i * PI * 2) / 3;
    const gem = new T.Mesh(new T.OctahedronGeometry(0.11), i === 0 ? light : brass);
    gem.position.set(0.64 * cos(t), 0.64 * sin(t), 0);
    orbit.add(gem);
  }
  const core = new T.Mesh(
    new T.IcosahedronGeometry(fang ? 0.51 : 0.43, 2),
    fang || gate ? light : new T.MeshStandardMaterial({ color: base, roughness: 0.24, metalness: 0.5 })
  );
  wheel.add(core);
  if (fang) {
    const slit = new T.Mesh(new T.SphereGeometry(0.25, 16, 12), new T.MeshBasicMaterial({ color: 0x160712 }));
    slit.scale.set(0.32, 1.63, 0.69);
    slit.position.z = 0.42;
    core.add(slit);
  }
  const disc = !gate && !fang && !bloom ? new T.Mesh(new T.TorusGeometry(1.51, 0.049, 8, 88), brass) : null;
  if (disc) wheel.add(disc);
  const animate =
    fang && top >= 10 && layout.grid.cols >= 30
      ? wings(wheel, brass, phase)
      : p.space && top >= 10
        ? satellites(wheel, brass, light, phase)
        : null;
  glow(x, y, z - 0.12, 1.94 * k, color, true);
  return (t) => {
    sway?.(t);
    animate?.(t);
    orbit.rotation.set(0.48 * sin(t * 0.71 + phase), 0.73 * cos(t * 0.32 + phase), t * 0.53 + phase);
    core.position.y = 0.075 * cos(t * 1.1 + phase);
    core.rotation.y = fang ? 0.42 * sin(t * 0.59 + phase) : t * 0.34;
    if (fang) core.scale.y = 1 - 0.94 * Math.pow(Math.max(0, cos(t * 0.91 + phase)), 180);
    if (disc) disc.rotation.set(0.83 + sin(t * 0.26 + phase) * 0.34, t * 0.28, t * 0.31);
  };
}
