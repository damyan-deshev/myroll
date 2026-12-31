// Build the real static geography with the same deterministic Three.js functions
// as the browser. The baker never loads campaign data, cast, effects or WebGL.
import { readFileSync, writeFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import { pathToFileURL } from "node:url";
import { build } from "esbuild";
import { Scene } from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const [input, output, moduleFile] = process.argv.slice(2);
await build({
  stdin: {
    contents: [
      'export { journeyScenery } from "./src/map/living/witchlight/world.js";',
      'export { bridges } from "./src/map/living/atlas.js";',
      'export { palette } from "./src/map/living/atlasLight.js";',
      'export { landmarks } from "./src/map/living/atlasSites.js";'
    ].join("\n"),
    resolveDir: process.cwd()
  },
  bundle: true,
  format: "esm",
  platform: "node",
  outfile: moduleFile
});
const { journeyScenery, bridges, palette, landmarks } = await import(pathToFileURL(moduleFile));
const round = (n) => Math.round(n * 1000) / 1000;
const noop = () => {};

// Intersect the actual triangle soup at eye height above each supporting
// floor. Crossing edges use a half-open interval to handle shared vertices.
function section(layout, sections, pos, ix, floor) {
  const { cols, rows, feetPerCell } = layout.grid;
  const scale = 8,
    w = cols * scale,
    h = rows * scale;
  const mask = (sections[floor] ??= Buffer.alloc(w * h));
  const height = floor + 4 / feetPerCell;
  for (let n = 0; n < ix.length; n += 3) {
    const a = 3 * ix[n],
      b = 3 * ix[n + 1],
      c = 3 * ix[n + 2];
    if (pos[a + 1] < height === pos[b + 1] < height && pos[a + 1] < height === pos[c + 1] < height) continue;
    const points = [];
    for (const [u, v] of [
      [a, b],
      [b, c],
      [c, a]
    ]) {
      if (pos[u + 1] < height === pos[v + 1] < height) continue;
      const t = (height - pos[u + 1]) / (pos[v + 1] - pos[u + 1]);
      points.push([
        (cols / 2 + pos[u] + t * (pos[v] - pos[u])) * scale,
        (rows / 2 + pos[u + 2] + t * (pos[v + 2] - pos[u + 2])) * scale
      ]);
    }
    const [[x, y], [u, v]] = points;
    const steps = Math.max(1, Math.ceil(Math.hypot(u - x, v - y) * 2));
    for (let i = 0; i <= steps; i++) {
      const px = Math.floor(x + ((u - x) * i) / steps),
        py = Math.floor(y + ((v - y) * i) / steps);
      if (px < 0 || px >= w || py < 0 || py >= h) continue;
      // Do not turn the sides of stepped floors, stairs and bridges into
      // scenery on the floor below. Those use their own support topology.
      if (layout.realm && layout.cells[Math.floor(py / scale) * cols + Math.floor(px / scale)].z !== floor)
        continue;
      mask[py * w + px] = 255;
    }
  }
}

async function carve(layout) {
  const { cols, rows } = layout.grid;
  const sites = [],
    columns = [],
    rims = [],
    sections = {};
  if (layout.realm) {
    const { b } = journeyScenery(new Scene(), layout, (x, y, z, dx, dy) => {
      const u = x + cols / 2 + dx * 0.5,
        v = y + rows / 2 + dy * 0.5;
      rims.push([
        u - Math.abs(dy) * 0.5,
        v - Math.abs(dx) * 0.5,
        u + Math.abs(dy) * 0.5,
        v + Math.abs(dx) * 0.5,
        z
      ]);
    });
    for (const floor of new Set([0, ...layout.realm.points.map((p) => p.h)]))
      section(layout, sections, b.pos, b.indices, floor);
  } else if (layout.glb) {
    const bytes = gunzipSync(readFileSync(layout.glb));
    const { scene } = await new GLTFLoader().parseAsync(
      bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength),
      ""
    );
    scene.updateMatrixWorld(true);
    scene.traverse((o) => {
      if (!o.isMesh) return;
      const mesh = o.geometry.clone().applyMatrix4(o.matrixWorld);
      const ix = mesh.index?.array ?? Array.from({ length: mesh.attributes.position.count }, (_, i) => i);
      for (const floor of new Set(layout.surfaces.map((s) => s.z)))
        section(layout, sections, mesh.attributes.position.array, ix, floor);
      mesh.dispose();
    });
  } else {
    const tools = {
      layout,
      p: palette(layout.style),
      part: noop,
      glow: noop,
      feet: [],
      R: () => 0.5,
      onSite: (kind, x, y, s) => sites.push([kind, x, y, round(s)]),
      onColumn: (x, y, r, base, top) => columns.push([x + cols / 2, y + rows / 2, r, round(base), round(top)])
    };
    landmarks(tools);
    if (!layout.relief) bridges(tools);
  }
  return {
    sites,
    columns,
    rims,
    sections: Object.fromEntries(Object.entries(sections).map(([z, data]) => [z, data.toString("base64")]))
  };
}
const result = {};
for (const [kind, layout] of Object.entries(JSON.parse(readFileSync(input, "utf8"))))
  result[kind] = await carve(layout);
writeFileSync(output, JSON.stringify(result));
