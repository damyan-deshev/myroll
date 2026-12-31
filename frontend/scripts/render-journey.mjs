// Run from frontend with Vite listening. Regeneration is isolated from live campaigns.
import { chromium } from "playwright";
import { spawnSync } from "node:child_process";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";
import { createHash } from "node:crypto";

const packId = "witchlight-journey-v1",
  folder = resolve(process.env.ATLAS_OUT ?? "../artifacts/witchlight-export");
const content = JSON.parse(await readFile("../bundled/terrain/witchlight/journey.json"));
const python = process.env.PYTHON_BIN ?? ".venv/bin/python";
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
  args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
});
const categories = [],
  assets = [],
  groups = {};
async function json(path, data) {
  await writeFile(path, JSON.stringify(data, null, 2) + "\n");
}
try {
  const page = await browser.newPage({ baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:5173" });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await page.route("**/__stage", (route) =>
    route.fulfill({ contentType: "text/html", body: "<link rel='icon' href='data:,'>" })
  );
  for (const [key, book] of Object.entries(content)) {
    if (process.argv[2] && key !== process.argv[2]) continue;
    const py = spawnSync(
      python,
      [
        "-c",
        "from backend.app import witchlight as w; import json,sys;k=sys.argv[1]; print(json.dumps(w.compile_board(k,w.JOURNEY[k],{'checksum':{'sha256':''}}).BOARD))",
        key
      ],
      { cwd: "..", maxBuffer: 3e6 }
    );
    if (py.status !== 0) throw Error(py.stderr);
    const layout = JSON.parse(py.stdout);
    await page.goto("/__stage");
    const images = await page.evaluate(async (layout) => {
      const { lights } = await import("/src/map/living/scenery.js");
      const { journeyWorld } = await import("/src/map/living/witchlight/world.js");
      const T = await import("/node_modules/.vite/deps/three.js");
      const scene = new T.Scene(),
        renderer = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
      lights(scene, renderer, true);
      renderer.setPixelRatio(1);
      const world = await journeyWorld(scene, layout, new AbortController().signal, () => {});
      const { cols: w, rows: h, pxPerCell: u } = layout.grid;
      function take(cam, width, height, target, fmt) {
        renderer.setSize(width, height);
        renderer.shadowMap.needsUpdate = true;
        cam.lookAt(target);
        world.sync("plan", 0, cam, target);
        world.advance(3.14);
        renderer.render(scene, cam);
        return renderer.domElement.toDataURL("image/" + fmt, 0.923).split(",")[1];
      }
      const plan = new T.OrthographicCamera(-w / 2, w / 2, h / 2, -h / 2, 0.1, 135);
      plan.position.set(0, 51, 0);
      plan.up.set(0, 0, -1);
      renderer.toneMappingExposure = 1.196;
      const map = take(plan, w * u, h * u, new T.Vector3(), "webp");
      for (const [i, t] of layout.preview.entries()) {
        const c = layout.cells[t.cell],
          actor = world.create({
            ...t,
            width: u * t.size,
            height: u * t.size,
            id: String(i + 127),
            style: { opacity: 1, color: "#e5b772" }
          });
        scene.add(actor.piece);
        actor.piece.position.set(c.x, c.z, -c.y);
        actor.piece.rotation.y = (-t.rotation * Math.PI) / 180;
      }
      renderer.toneMappingExposure = 1.011;
      const p =
        layout.realm.points.find((v) => ["M14", "L4", "P22", "P47", "R4", "H4", "Y3", "T2"].includes(v.id)) ??
        layout.realm.points[0];
      function shot(p, wide) {
        const cam = new T.PerspectiveCamera(33, 1.8, 0.1, 200),
          aim = new T.Vector3(p.x, p.h + 1, p.z),
          d = wide ? Math.max(h * 1.35, w) : Math.max(11, p.r * 4.25);
        cam.position.copy(aim).add(new T.Vector3(0.26, wide ? 1.09 : 0.48, 1).normalize().multiplyScalar(d));
        return take(cam, 900, 500, aim, "jpeg");
      }
      const preview = shot(p, false),
        full = shot({ x: 0, z: 0, h: 0 }, true);
      renderer.dispose();
      renderer.forceContextLoss();
      return { preview, full, map };
    }, layout);
    const path = "journey/" + key,
      categoryKey = "journey." + key,
      id = layout.map,
      grid = layout.grid,
      file = key + ".webp";
    const root = join(folder, packId, path),
      covers = join(folder, "covers");
    await mkdir(root, { recursive: true });
    await mkdir(covers, { recursive: true });
    if (errors.length) throw Error(errors.join("\n"));
    const bytes = Buffer.from(images.map, "base64");
    await writeFile(join(root, file), bytes);
    await writeFile(join(covers, layout.id + ".jpg"), Buffer.from(images.preview, "base64"));
    await writeFile(join(folder, key + ".jpg"), Buffer.from(images.full, "base64"));
    await json(join(root, "category.json"), { schemaVersion: 1, categoryKey, grid, assets: [{ id, file }] });
    (groups.Witchlight ??= { categories: [] }).categories.push({ categoryKey, path });
    categories.push({ categoryKey, categoryPath: path, acceptedCount: 1 });
    assets.push({
      id,
      title: book.title,
      collection: "Witchlight",
      categoryKey,
      categoryLabel: book.title,
      categoryPath: path,
      file: path + "/" + file,
      grid,
      image: { gridless: true, width: grid.cols * grid.pxPerCell, height: grid.rows * grid.pxPerCell },
      tags: ["Witchlight", book.title, ...book.points.map((p) => p.label)],
      checksum: { sha256: createHash("sha256").update(bytes).digest("hex") }
    });
    console.log(key, bytes.length);
  }
  if (!process.argv[2]) {
    await json(join(folder, packId, "manifest.json"), {
      schemaVersion: 1,
      packId,
      title: "Witchlight · От карнавала до двореца",
      assetCount: assets.length,
      categories,
      assets
    });
    await json(join(folder, packId, "taxonomy.json"), {
      schemaVersion: 1,
      collections: { Witchlight: { groups } }
    });
  }
} finally {
  await browser.close();
}
