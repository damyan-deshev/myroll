import { setDress, weather, stainNoise } from "./patina.js";
import { tau } from "./craft.js";

// No clean spring yet. A skin of fat pulses over the water. Three vents
// disturb it at irregular intervals, each with a separate train of ripples.
export const stagnant = `
varying vec2 p;
uniform float time;
${stainNoise}
float burp(vec2 q,float phase){
  float t=fract(phase),d=length(q);
  return exp(-17.*abs(d-1.42*t))*(.5+.5*cos(62.*(d-1.42*t)))*(1.-t);
}
void main(){
  float t=time*.105;
  vec2 q=p+vec2(.13*sin(t+1.6*p.y),.1*cos(t*.71+p.x*2.));
  float rim=max(abs(p.x),abs(p.y));
  float wakes=burp(p-vec2(1.63,.88),t*2.92)+burp(p+vec2(.9,1.66),t*2.31+.46)+burp(p+vec2(1.,-.7),t*1.41+.34);
  float oil=bloomField(q*2.+tide(q*1.3+t)*1.3);
  float skin=smoothstep(.43,.64,oil+.19*smoothstep(2.4,3.54,rim)-.26*wakes);
  float foam=tide(q*43.+oil);
  vec3 c=mix(vec3(.006,.021,.022),vec3(.069,.085,.033),skin);
  c+=vec3(.16,.103,.035)*smoothstep(.76,.87,foam)*skin;
  c+=vec3(.083,.123,.093)*smoothstep(.57,.84,tide(q*vec2(3.,21.)+oil*5.-t*1.3))*(1.-skin);
  c+=vec3(.16,.21,.113)*wakes+vec3(.116,.095,.044)*pow(1.-abs(oil-.456),28.);
  c*=.64+.47*smoothstep(.67,1.3,length(p));
  gl_FragColor=vec4(c,.97);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
}`;

export function atTheDoor(root, gates, kit) {
  const bed = setDress(root, kit, 891),
    wall = setDress(gates, kit, 95);
  const { put, b, r, flies, fumes, puddle } = bed;
  // The lintel is digesting the shutters. Keep the two planted hands free.
  for (let i = 0; i < 24; i++) {
    const x = r() * 10 - 6,
      h = 0.19 + r() * 0.94;
    wall.put(i % 3 ? "Beard" : "Tangle", x, 2.54, 0.99, [0.52 + r() * 0.7, h, 0.72], r() * 0.32);
    if (r() < 0.13) wall.put("Conks", x, 2.35, 0.61, 0.28 + r() * 0.41);
  }
  for (const [x, y, z, s] of [
    [-2.13, 0.45, 0.19, 0.49],
    [-2.26, 0.381, 0.13, 0.22],
    [0.834, 0.24, 0.191, 0.66],
    [0.952, 0.401, 0.203, 0.413]
  ])
    wall.put("Conks", x, y, z, s, -0.26 - x * 0.19);
  wall.put("Tangle", 1.717, 2.52, 0.51, 1.98, 0.49);
  for (const x of [-2.4, 1.91]) {
    for (let i = 0; i < 3; i++) {
      const y = 0.822 + i * 0.397;
      wall.b.box(i === 2 ? 0x342820 : 0x54402e, x, y, 0.164, 1.03 + r() * 0.36, 0.125, 0.082, [
        0,
        0.02,
        (r() - 0.47) * 0.6
      ]);
    }
    wall.put("Tangle", x + 0.274, 1.69, 0.251, 0.654);
  }
  put("Spawn", 0.74, 0.073, 0.83, 0.365, 0.54);
  for (let i = 0; i < 25; i++) {
    const z = 0.33 + r() * 3.43;
    const x = (r() < 0.5 ? -1 : 1) * (0.51 + r() * 0.19);
    b.chip(r() > 0.55 ? 0x63663c : 0x524128, x, 0.086, z, 0.12 + r() * 0.147, 0.062, 0.105, [
      0.1,
      r() * tau,
      0.13
    ]);
  }
  puddle(0.11, 0.076, 1.07, 0.43, 0.83, 0x211c11);
  // Mud tracked through the open door. Leave a quiet space around the two cuffs.
  for (let i = 0; i < 8; i++) {
    const d = 0.23 + i * 0.29,
      x = 0.054 + 0.124 * Math.sin(d * 3.4) + (i % 2 ? 0.082 : -0.066);
    for (let j = 0; j < 4; j++)
      b.chip(
        0x36261d,
        x + 0.13 * (r() - 0.5),
        0.084,
        d + r() * 0.12,
        0.028 + r() * 0.053,
        0.009,
        0.05 + r() * 0.071,
        [0, r(), 0]
      );
  }
  flies(0.91, 0.286, 0.86, 0.27, 13);
  flies(-1.43, 0.47, 2.71, 0.32, 6);
  fumes(0.28, 0.11, 1.89, 1.57, 0x87906a, 2);
  const floor = bed.finish(),
    front = wall.finish();
  return (t) => {
    floor(t);
    front(t);
  };
}

export function foulRooms(group, kit, f) {
  const { r, b, put, lamp, light, flies, fumes, puddle, cord, finish } = setDress(group, kit, 313 + f);
  // Capillary rot blooms at leaking seams and corners, leaving walking space.
  const tiles = group.userData.tiles;
  const rooms = new Map(tiles.map(([, x, z, n]) => [x + "," + z, n]));
  for (const [, x, z, n] of tiles) {
    if ([4, 6, 14].includes(n)) continue;
    for (const [dx, dz] of [
      [1, 0],
      [0, 1],
      [-1, 0],
      [0, -1]
    ]) {
      const other = rooms.get(x + dx + "," + (z + dz));
      if (other === n || r() < (other ? 0.89 : 0.54)) continue;
      const X = x + dx * 0.387 + dz * (r() - 0.5) * 0.51,
        Z = z + dz * 0.387 + dx * (r() - 0.5) * 0.51;
      const high = other ? 0.72 : 1.04;
      const yaw = Math.atan2(-dx, -dz);
      if (!other && r() < 0.24) put(r() < 0.52 ? "Gill" : "Conks", X, r() * 0.22, Z, 0.22 + 0.43 * r(), yaw);
      if (!other && r() < 0.29) put(r() < 0.4 ? "Tangle" : "Beard", X, high, Z, 0.31 + 0.42 * r(), yaw);
      if ([1, 15, 17].includes(n) && r() < 0.17) put("Spawn", X, 0.014, Z, 0.32 + r() * 0.31, yaw);
      for (let j = 0; j < 7; j++) {
        const w = 0.044 + r() * 0.11;
        b.chip(
          r() > 0.51 ? 0x5b6225 : 0x4c3a21,
          X + (r() - 0.5) * 0.37,
          0.024,
          Z + (r() - 0.5) * 0.38,
          w,
          0.027 + r() * 0.063,
          w * 0.721,
          [0.17, r() * tau, 0.06]
        );
      }
    }
    if (r() < 0.075) puddle(x, 0.006, z, 0.21 + r() * 0.36, 0.15 + r() * 0.46);
  }

  function canopy(x, z, h, w, color) {
    for (const s of [-1, 1]) {
      const X = x + s * w;
      b.beam(0x443020, [X, 0.02, z], [X + 0.071 * s, h, z], 0.081, 0.061);
      put(s === -1 ? "Tangle" : "Beard", X, h, z, 0.91, s * 0.27);
    }
    for (let j = 0; j < 17; j++) {
      const t = j / 16;
      const X = x + w * (2 * t - 1);
      const H = h - 0.37 * Math.sin(Math.PI * t) + 0.06 * Math.sin(16 * t);
      const len = 0.13 + r() * 0.288 + 0.438 * Math.pow(2 * t - 1, 4);
      b.box(
        j % 3 ? color : 0x653630,
        X,
        H - len * 0.5,
        z + Math.sin(j * 1.63) * 0.066,
        w * 0.143,
        len,
        0.083,
        [0.13 * Math.sin(j), 0.25 * Math.sin(j), 0.05]
      );
      b.beam(0x927243, [X - 0.045, H - len, z + 0.073], [X + 0.045, H - len, z + 0.073], 0.013);
    }
    cord([x - w, h, z], [x, h - 0.31, z], [x + w, h, z], 0.035);
  }
  if (f === 1) {
    // B1. Overflow left a tide mark around the well and a scum line in each corner.
    for (let j = 0; j < 56; j++) {
      const a = j * 2.4,
        d = 0.674 + r() * 0.091,
        x = 1 + d * Math.cos(a),
        z = -1 + d * Math.sin(a);
      b.chip(j % 3 ? 0x4f6225 : 0x867236, x, 0.088 + r() * 0.143, z, 0.071, 0.058 + r() * 0.184, 0.134, [
        0,
        a,
        0.119
      ]);
      if (j % 8 === 0) put("Beard", x, 0.411, z, 0.49, Math.PI / 2 - a);
    }
    for (let j = 0; j < 110; j++) {
      const x = 1 + (r() - 0.5) * 6.8,
        z = -1 + (r() - 0.5) * 6.8;
      if (Math.max(Math.abs(x - 1), Math.abs(z + 1)) < 2.74) continue;
      b.chip(r() < 0.5 ? 0x878039 : 0x363e20, x, -0.177, z, 0.063 + r() * 0.28, 0.019, 0.146, [
        0,
        r() * tau,
        0.1
      ]);
    }
    // Willow leaves collect on the leeward side, leaving the mirror clear.
    for (let j = 0; j < 38; j++) {
      const t = r(),
        x = -2.276 + 0.12 * r() + 1.85 * t * t,
        z = 2.274 - r() ** 2 * 0.84;
      b.chip([0x594223, 0x62552d, 0x43382a][j % 3], x, -0.179, z, 0.042, 0.013, r() * 0.105 + 0.064, [
        0.11,
        1.19 + r() * 1.14,
        0.033
      ]);
    }
    fumes(1, 0.272, -1, 1.42, 0x9b9973, 5);
    flies(-1.9, 0.05, 1.877, 0.491, 18);
    lamp(1.49, 0.483, -1.43, 1, 3.8);
    lamp(-2.81, 0.02, 2.56, 1.16, 4.7, 0xbae9c2);
    lamp(5.41, 0.03, 1.65, 0.8, 2.6);
    put("Brine", 0.651, 0, -5.96, 0.79);
    for (let i = 0; i < 9; i++)
      put(i % 2 ? "Spawn" : "Gill", -3.61 + r() * 0.8, 0.02, -5.42 + r() * 0.91, 0.72 + r() * 0.45);
    // B2. A second table in the workshop. The colours echo the two cuffs.
    for (const x of [-8.05, -6.22])
      for (const z of [-2.26, -1.45]) b.beam(0x684636, [x, 0, z], [x, 0.59, z], 0.063);
    for (let j = 0; j < 5; j++)
      b.box(0x805736, -7.12, 0.565, -2.31 + 0.228 * j, 2.139, 0.093, 0.22, [0, 0, (j - 2) * 0.005]);
    put("Vigil", -7.102, 0.619, -1.862, 1.263, -Math.PI * 0.5);
    put("Tallow", -7.804, 0.622, -2.16, 0.65);
    put("Brine", -6.222, 0.615, -2.186, 0.622);
    // A loose thread runs to the unfinished seam.
    b.drum(0x674331, -6.353, 0.658, -1.538, 0.049, 0.097);
    b.drum(0xb79267, -6.353, 0.66, -1.538, 0.053, 0.074);
    cord([-6.353, 0.655, -1.493], [-6.504, 0.622, -1.454], [-6.72, 0.681, -1.51], 0.004, 0xc0ad76);
    b.beam(0x867b64, [-6.716, 0.677, -1.51], [-6.773, 0.732, -1.564], 0.005, 0.001);
    flies(-7, 0.838, -1.884, 0.43, 19);
    lamp(-6.017, 0.02, -2.73, 0.91, 3.29);
    light(-7.776, 1.043, -2.152, 0.851, 0xffa15c, 0.676);
    puddle(-6.59, 0.013, -1.62, 0.591, 0.43, 0x38211a);
    for (let j = 0; j < 9; j++) {
      const z = -2.79 + j * 0.412;
      put(j % 3 ? "Tangle" : "Beard", -8.11, 2.1, z, 0.28 + 0.44 * r(), 1.57);
      if (j % 3 === 1) put("Conks", -8.02, 0.08, z, 0.87, 1.62);
    }
    // B3–5. Moth-eaten frocks, wasp husks and a collection in leaking jars.
    put("Brocade", 7.44, 0.004, -5.108, 1.18, 0.56, 0, 0.071);
    put("Weeds", 8, 0.008, -4.56, 1.14, -1.04, 0, -0.091);
    lamp(7.23, 0.03, -4.119, 0.71, 2.48);
    put("Tangle", 7.344, 1.829, -0.079, 0.69);
    flies(7.276, 1.803, -0.243, 0.47, 24);
    put("Brine", 7.54, 0.019, 2.14, 1.3, -0.17);
    lamp(7.732, 0.017, 1.27, 0.866, 2.63, 0xe9a954);
    light(3, 0.61, 4.08, 1.57, 0xff9337, 2.53);
  }
  if (f === 2) {
    // B7–9. Rain has got through the canopy onto the coverlet.
    canopy(-7, -6.99, 1.96, 0.89, 0x643445);
    put("Beard", -7.865, 1.43, -6.85, 0.83);
    // Water has crept in along the side of the guest bed.
    puddle(-7.495, 0.642, -5.672, 0.303, 0.554, 0x413526);
    b.ring(0x5e4937, -7.472, 0.648, -5.561, 0.137, 0.007);
    lamp(-6.09, 0.027, -6.17, 0.798, 2.5);
    for (const x of [-7.93, -6.15, -3.72]) put("Beard", x, 1.22, -1.73, 0.49, 0.79);
    put("Tallow", -5.25, 0.019, -4.9, 0.762);
    light(-5.26, 0.46, -4.9, 0.984, 0xffb662, 1.37);
    // B10. A proper tea party, a collapsed backdrop and a picture turned face down.
    canopy(0, -6.756, 2.21, 1.75, 0x612d3a);
    put("Brine", 1.451, 0.017, -5.923, 1.16);
    b.box(0xad7339, 0.73, 0.081, -5.374, 0.912, 0.09, 0.693, [0, 0.36, 0]);
    b.box(0x402a22, 0.73, 0.137, -5.374, 0.794, 0.043, 0.572, [0, 0.36, 0]);
    put("Dishes", 0.218, 0.071, -3.12, 0.836, 0.497);
    b.ring(0x574026, -0.197, 0.446, -3.854, 0.097, 0.007);
    b.ring(0x543621, -0.19, 0.446, -3.844, 0.091, 0.004);
    flies(-0.261, 0.558, -3.913, 0.247);
    puddle(0.794, 0.068, -3.56, 0.589, 0.43);
    put("Tallow", 1.852, 0.044, -3.137, 0.847);
    light(1.852, 0.511, -3.137, 1.24, 0xff9f49, 2.52);
    light(-0.114, 0.848, -4.186, 0.574, 0xffb04c);
    // B11. Guano, scattered feathers, cracking eggs under each cage.
    for (const [x, z] of [
      [4, -6],
      [7, -6],
      [9, -5],
      [8, -4],
      [6, -3],
      [4, -3],
      [5, -5]
    ]) {
      puddle(x, 0.012, z, 0.694, 0.683, 0x797346);
      put("Tangle", x + 0.15, 0.984, z + 0.364, 0.441);
      for (let j = 0; j < 14; j++)
        b.chip(j % 3 ? 0xb7af83 : 0x645139, x + r() - 0.5, 0.041, z + r() - 0.5, 0.043, 0.019, 0.104, [
          0.22,
          r() * 6,
          0.11
        ]);
    }
    lamp(6, 0.024, -4.789, 1.011, 4.15);
    // B12–14. Tied joints hang in the cold room. Two empty hooks over the block.
    for (const [x, z, s, a] of [
      [2.98, -0.84, 0.85, -0.46],
      [2.98, -0.22, 0.713, 0.972],
      [6.02, 0.654, 1.022, 0.31]
    ])
      put("Hook", x, 1.516 - 1.42 * s, z, s, a);
    for (const x of [4.71, 7.36]) b.beam(0x3b2619, [x, 0.14, 4.33], [x, 1.96, 4.33], 0.055);
    b.beam(0x57432b, [4.68, 1.931, 4.33], [7.38, 1.998, 4.33], 0.061);
    for (const [x, h, dx] of [
      [5.683, 1.455, 0.14],
      [6.778, 1.552, -0.09]
    ]) {
      b.cord(
        0x645340,
        [
          [x, 1.933 + 0.02 * (x - 4.68), 4.328],
          [x, h + 0.071, 4.332],
          [x + 0.34 * dx, h, 4.31],
          [x + dx, h + 0.03, 4.26],
          [x + dx, h + 0.118, 4.25]
        ],
        0.017
      );
    }
    put("Hook", 5.106, 0.738, 4.316, 0.845, -0.448);
    put("Dishes", 7.136, 0.592, 4.114, 1.148, 2.543);
    puddle(5.965, 0.591, 4.056, 0.642, 0.362, 0x431e16);
    for (let j = 0; j < 18; j++) {
      const x = 5.728 + r() * 0.446,
        z = 3.928 + r() * 0.211;
      b.box(j % 5 ? 0x281610 : 0x9e6d44, x, 0.609, z, 0.012, 0.004, 0.136 + r() * 0.249, [
        0,
        r() * 0.82 - 0.51,
        0
      ]);
    }
    b.box(0x777368, 6.177, 0.691, 4.081, 0.268, 0.206, 0.036, [0, -0.254, 0.13]);
    b.beam(0x382321, [6.253, 0.771, 4.105], [6.557, 0.95, 4.181], 0.037, 0.053);
    puddle(5.66, 0.014, 4.293, 0.797, 0.573, 0x391e18);
    flies(6, 0.71, 4, 0.51, 16);
    lamp(6.623, 0.593, 3.799, 0.77, 2.39);
    fumes(9, 0.6, 2, 1.123, 0xd5b370);
    light(9, 0.54, 2, 0.847, 0xff6824, 2.17);
    for (const z of [3, 5, 6]) {
      put("Beard", 10.77, 1.24, z, 0.77, 0.992);
      put("Tangle", 11.127, -0.318, z, 0.639);
    }
    // B15–17. Pantry, spoiled banquet and sour mash.
    for (let i = 0; i < 8; i++) {
      put(
        i % 2 ? "Brine" : "Spoil",
        r() * 1.812 - 1.42,
        0.013,
        1.438 + r() * 2.367,
        0.62 + r() * 0.49,
        r() * tau
      );
    }
    flies(-0.39, 0.347, 2.311, 0.81);
    lamp(-0.413, 0.019, 3.917, 0.91, 2.77);
    put("Spoil", -6.179, 0.561, 0.861, 0.64);
    put("Dishes", -4.637, 0.581, 1.03, 0.86, 0.524);
    put("Brine", -7.167, 0.564, 1.034, 0.712);
    flies(-5.83, 0.819, 1, 0.598, 24);
    for (const x of [-5.98, -6.73, -7.69]) {
      put("Spawn", x, 0.03, 5.04, 0.93 + r());
      put("Tangle", x, 1.137, 5.24, 0.519);
    }
    fumes(-6.56, 1.386, 5.55, 1.947, 0xb4bd85);
    lamp(-4.75, 0.012, 5.81, 0.876, 3.12);
  }
  if (f === 3) {
    canopy(-2.74, 0.911, 2.237, 1.037, 0x475548);
    put("Straw", -2.743, 0.413, 1.95);
    put("Coverlet", -2.756, 0.438, 1.95);
    put("Gill", -3.31, 0.121, 1.218, 0.49, -0.844);
    put("Gill", -3.247, 0.097, 1.363, 0.257, -0.611);
    for (let i = 0; i < 14; i++) {
      const x = -2.887 + r() * 0.824,
        z = 2.989 + r() * 0.259;
      b.beam(0x866633, [x, 0.025, z], [x + 0.087, 0.037, z + 0.156 * r()], 0.008, 0.003);
    }
    lamp(-1.491, 0.067, 1.11, 0.991, 3.28);
    puddle(0.525, 0.023, -2.199, 1.119, 0.916);
    fumes(0.986, 0.062, -2.36, 0.924);
    put("Brine", 0.912, 0.013, -1.921, 0.845);
    put("Tangle", 1.23, 0.752, -2.551, 0.763);
    // B19. A monkey's ransom of damp, verdigris-stained keepsakes.
    put("Brine", 4.271, 0.029, 1.973, 0.913, 2.62);
    for (const x of [2.77, 3.9]) put("Livery", x, -0.031, -4.218, 1.01, 0, 0, r() * 0.26 - 0.13);
    put("Tallow", 3.72, 0.019, 2.911, 0.722);
    light(3.583, 0.525, 2.804, 0.927, 0xffc364, 1.883);
  }
  return finish();
}

export function ageGarden(root) {
  const seen = new Map();
  root.traverse((m) => {
    if (!m.isMesh) return;
    if (/_(Wood|Slate|Bark|Iron|Rags|Dirt|Wet)$/.test(m.name) && !/^Vow_/.test(m.name)) {
      const old = m.material;
      if (seen.has(old)) m.material = seen.get(old);
      else {
        m.material = old.clone();
        seen.set(old, m.material);
        weather(m, 0.91);
      }
    }
    if (/_(Pane|Honey)$/.test(m.name)) {
      m.material.emissive.setHex(0xf19c39);
      m.material.emissiveIntensity = 0.76;
    }
  });
}
