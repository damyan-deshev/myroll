import * as T from "three";

const { PI, cos, sin } = Math;
export function landmarks({ layout, p, scene, R, glow, part, onSite }) {
  const { tile, trim, fire, base, wood, hot } = p;
  const animate = [];
  const { cols: w, rows: h } = layout.grid;
  for (const [kind, u, v, size] of layout.sites) {
    const x = u - w / 2,
      z = v - h / 2;
    // Fit the prop below overhead walkways, leaving all usable landings clear.
    const ceiling = layout.cells.reduce(
      (height, c) =>
        c.level && Math.abs(c.x - x) < size * 0.57 + 0.45 && Math.abs(-c.y - z) < size * 0.57 + 0.45
          ? Math.min(height, c.z)
          : height,
      Infinity
    );
    const s = Math.min(size, (ceiling - 0.47) / (kind === "tree" ? 2.9 : kind === "tower" ? 3.33 : 2.1));
    if (s < 0.14) continue;
    if (onSite) {
      onSite(kind, u, v, s);
      continue;
    }
    function add(type, mat, color, dx, y, dz, width, height, depth, ry, rz, rx) {
      part(type, mat, color, x + dx * s, y * s, z + dz * s, width * s, height * s, depth * s, ry, rz, rx);
    }
    function core(type, color, y, width, height, mat = "stone") {
      add(type, mat, color, 0, y, 0, width, height, width);
    }
    function ring(r, y, color, rate, tilt) {
      const o = new T.Mesh(
        new T.TorusGeometry(r * s, 0.024 * s, 7, 64),
        new T.MeshStandardMaterial({
          color,
          metalness: 0.48,
          roughness: 0.27,
          emissive: color,
          emissiveIntensity: 0.31
        })
      );
      o.position.set(x, y * s, z);
      const phase = R() * 5;
      o.rotation.order = "YXZ";
      o.rotation.x = tilt;
      scene.add(o);
      animate.push((t) => {
        o.rotation.y = phase + t * rate;
      });
    }
    switch (kind) {
      case "crystal": {
        const color = hot ? 0xff5321 : R() < 0.43 ? 0xad7fff : fire;
        core("stone", base, 0.13, 1.05, 0.49);
        for (let j = 0; j < 7; j++) {
          const a = j * 2.39,
            r = j ? 0.16 + R() * 0.29 : 0,
            hh = j ? 0.45 + R() * 0.89 : 1.88;
          add(
            "facet",
            "glass",
            color,
            r * sin(a),
            0.12 + hh * 0.42,
            r * cos(a),
            0.29 + R() * 0.25,
            hh,
            0.41,
            a,
            0,
            r * 0.99
          );
          add(
            "facet",
            "glow",
            color,
            r * sin(a) * 1.48,
            0.06 + hh * 0.67,
            r * cos(a) * 1.48,
            0.078,
            hh * 0.64,
            0.075,
            a,
            0,
            r * 0.91
          );
        }
        glow(x, s, z, s * 0.96, color, true);
        break;
      }
      case "orb":
        core("drum", base, 0.12, 0.97, 0.24);
        core("drum", trim, 0.23, 0.87, 0.088, "metal");
        core("taper", base, 0.42, 0.46, 0.38);
        core("leaf", fire, 1.11, 0.48, 0.48, "glow");
        for (let j = 0; j < 3; j++)
          ring(0.58 + 0.17 * j, 1.13, trim, (j % 2 ? -0.69 : 0.29) + 0.17 * R(), 0.53 * j + 0.26);
        glow(x, s * 1.1, z, s * 1.45, fire, true);
        break;
      case "beacon":
      case "torch":
      case "furnace": {
        const forge = kind === "furnace",
          r = kind === "torch" ? 0.29 : 0.78;
        core("shaft", base, 0.4, r * 0.65, 0.81);
        core("drum", trim, 0.19, r * 0.86, 0.11, "metal");
        core("drum", base, 0.78, r, 0.22);
        core("drum", trim, 0.9, r * 1.1, 0.085, "metal");
        if (forge) {
          for (let j = 0; j < 5; j++)
            core("drum", j % 2 ? fire : base, 0.95 + j * 0.18, 0.73, 0.19, j % 2 ? "glow" : "metal");
          core("taper", base, 1.81, 0.94, 0.33);
        } else {
          const flame = new T.Group();
          scene.add(flame);
          flame.position.set(x, 0.9 * s, z);
          for (let j = 0; j < 7; j++) {
            const angle = 2.4 * j,
              off = j === 0 ? 0 : 0.31 * r;
            const ember = new T.Mesh(
              new T.ConeGeometry(0.16 * s, (0.41 + 0.36 * R()) * s, 7),
              new T.MeshBasicMaterial({ color: j % 3 === 0 ? 0xffef99 : fire, toneMapped: false })
            );
            const phase = R() * 31,
              speed = 6.3 + R() * 3.3;
            ember.position.set(s * off * cos(angle), 0.19 * s, s * off * sin(angle));
            flame.add(ember);
            animate.push((t) => {
              ember.rotation.z = 0.19 * sin(phase + t * speed) + 0.09 * cos(phase + t * 2.9);
              ember.scale.y = 0.99 + 0.23 * sin(t * speed + phase) + 0.13 * sin(2 * t + phase);
            });
          }
        }
        glow(x, 1.21 * s, z, 1.25 * s, fire, true);
        break;
      }
      case "vial":
        core("drum", base, 0.14, 0.95, 0.27);
        core("drum", fire, 0.82, 0.59, 1.28, "glow");
        for (let j = 0; j < 8; j++) {
          const a = (j * PI) / 4;
          add("shaft", "metal", trim, 0.32 * sin(a), 0.88, 0.32 * cos(a), 0.065, 1.25, 0.065);
        }
        for (const y of [0.27, 0.43, 1.29, 1.47]) core("drum", trim, y, 0.77, 0.1, "metal");
        core("taper", base, 1.61, 0.71, 0.26);
        glow(x, 0.95 * s, z, s, fire, true);
        break;
      case "tree": {
        core("shaft", 0x593522, 0.9, 0.39, 1.83);
        for (let j = 0; j < 17; j++) {
          const a = j * 2.41,
            k = 0.24 + R() * 0.57,
            l = 1.38 + R() * 0.85;
          add(
            "shaft",
            "matte",
            0x4f342a,
            0.48 * k * sin(a),
            l - 0.48,
            0.48 * k * cos(a),
            0.109,
            1.16,
            0.11,
            a,
            0,
            k
          );
          const tone =
            layout.style === "moon"
              ? 0x324d62
              : layout.style === "fey"
                ? 0xca5687
                : R() > 0.6
                  ? 0x677c34
                  : 0x305241;
          add(
            "leaf",
            "matte",
            tone,
            k * sin(a),
            l,
            k * cos(a),
            0.75 + R() * 0.46,
            0.74 + R() * 0.5,
            0.92,
            a,
            R() * 0.3
          );
        }
        break;
      }
      case "flower":
      case "mushroom": {
        const bloom = kind === "flower";
        for (let j = 0; j < (bloom ? 1 : 6); j++) {
          const a = j * 2.39,
            k = j ? 0.51 : 0,
            hh = j ? 0.34 + R() * 0.44 : 1.1,
            r = j ? 0.44 : 1.35;
          const dx = k * sin(a),
            dz = k * cos(a);
          add("shaft", "stone", 0xe4c491, dx, hh * 0.5, dz, r * 0.21, hh, r * 0.21);
          if (bloom) {
            for (let n = 0; n < 12; n++) {
              const turn = (PI * n) / 6;
              add(
                "leaf",
                "matte",
                n % 2 ? 0xf38591 : 0xf9c385,
                0.55 * sin(turn),
                hh,
                0.55 * cos(turn),
                0.49,
                0.18,
                1.13,
                turn,
                0,
                -0.32
              );
            }
          } else {
            add("leaf", "matte", j % 2 ? 0x87243a : 0xbf5456, dx, hh, dz, r, r * 0.46, r);
            add("drum", "glow", 0xffca74, dx, hh - 0.105 * r, dz, r * 0.845, 0.043, r * 0.845);
          }
        }
        glow(x, s, z, s * 0.78, fire);
        break;
      }
      case "crate":
        for (let j = 0; j < 3; j++) {
          const dx = j === 0 ? -0.3 : j === 1 ? 0.3 : 0.06,
            dy = j === 2 ? 0.84 : 0.28;
          add("slab", "stone", 0x94582f, dx, dy, 0, 0.57, 0.54, 0.56);
          for (const d of [-1, 1]) add("box", "metal", base, dx + d * 0.18, dy, 0, 0.045, 0.58, 0.58);
        }
        break;
      case "tower":
      case "tent": {
        const tent = kind === "tent",
          y = tent ? 1.12 : 2.23;
        core("slab", base, y * 0.5, tent ? 1.08 : 0.81, y);
        for (let n = 0; n < (tent ? 1 : 4); n++) {
          core("slab", tile, 0.2 + n * 0.55, 0.9, 0.16);
          for (let j = 0; j < 4; j++) {
            const a = (j * PI) / 2;
            add("box", "glow", fire, 0.414 * sin(a), 0.47 + n * 0.55, 0.414 * cos(a), 0.13, 0.22, 0.038, a);
          }
        }
        core("slab", trim, y, 1.04, 0.105, "metal");
        add(
          "spike",
          "stone",
          tent ? 0x9f3240 : 0x414558,
          0,
          y + 0.44,
          0,
          tent ? 2 : 1.52,
          0.88,
          tent ? 2 : 1.52,
          PI / 4
        );
        core("facet", trim, y + 0.96, 0.13, 0.36, "metal");
        break;
      }
      case "rock":
        for (let n = 0; n < 8; n++) {
          const k = n ? 0.42 * R() : 0,
            rad = n ? 0.51 + R() * 0.53 : 1.18;
          add(
            "stone",
            "stone",
            n % 2 ? tile : base,
            k * cos(n * 2.39),
            rad * 0.34,
            k * sin(n * 2.39),
            rad,
            rad * (0.74 + R() * 0.88),
            rad,
            n,
            R()
          );
        }
        break;
      case "mast":
        core("taper", 0x6a462c, 1, 0.2, 2);
        add("box", "stone", 0x744d38, 0, 1.6, 0, 1.78, 0.082, 0.08);
        for (let i = 0; i < 8; i++)
          add(
            "box",
            "matte",
            i % 2 ? 0xe4bb83 : 0xbd5543,
            0,
            0.82 + i * 0.1,
            0.16 * sin((i * PI) / 8),
            1.25,
            0.105,
            0.043
          );
        break;
      case "bone":
      case "pillar":
        core("shaft", wood ? base : tile, 0.88, 0.51, 1.78);
        for (const y of [0.1, 0.32, 1.47, 1.65, 1.8]) core("drum", y === 0.32 ? trim : base, y, 0.74, 0.15);
        if (kind === "bone") {
          for (let j = 0; j < 7; j++)
            add(
              "spike",
              "stone",
              0xbdae8b,
              0.3 * cos(j),
              1.44,
              0.3 * sin(j),
              0.13,
              1.15,
              0.12,
              PI / 2 - j,
              0,
              0.48
            );
          core("facet", fire, 1.97, 0.23, 0.42, "glow");
          glow(x, 1.95 * s, z, s, fire, true);
        }
        break;
    }
  }
  return (t) => {
    for (const f of animate) f(t);
  };
}
