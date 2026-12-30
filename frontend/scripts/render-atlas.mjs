// Run against the local Vite server. Every preview uses the same scene code as /player.
import { chromium } from "playwright";
import { mkdir, readFile } from "node:fs/promises";
import { join } from "node:path";
const original = JSON.parse(
  await readFile(new URL("../../bundled/terrain/atlas-v1/plans.json", import.meta.url))
);
const expansion = JSON.parse(
  await readFile(new URL("../../bundled/terrain/atlas-v1/expansion.json", import.meta.url))
);
const collection = JSON.parse(
  await readFile(new URL("../../bundled/terrain/atlas-v1/collection.json", import.meta.url))
);
const relief = JSON.parse(
  await readFile(new URL("../../bundled/terrain/atlas-v1/relief.json", import.meta.url))
);
const mode = process.argv.includes("--relief");
const plans = mode
  ? relief
  : process.argv.includes("--new")
    ? collection
    : { ...original, ...expansion, ...collection };
const output = process.env.ATLAS_OUT ?? "../artifacts/atlas";
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
  args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
});
try {
  const width = Number(process.env.ATLAS_WIDTH ?? 640);
  const page = await browser.newPage({
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:5173",
    viewport: { width, height: Math.round(width * 0.625) },
    reducedMotion: "no-preference"
  });
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  await page.route("**/__terrain", (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<style>body{margin:0}canvas{width:100%;height:100%;display:block}</style><canvas></canvas>"
    })
  );
  await page.goto("/__terrain");
  const sources = await page.evaluate(async () => {
    const urls = {};
    for (const pack of await (await fetch("/api/bundled-asset-packs")).json()) {
      const prefix = "/api/bundled-asset-packs/" + encodeURIComponent(pack.id) + "/maps";
      for (const map of await (await fetch(prefix)).json()) {
        if (map.terrain !== "table-v1")
          urls[map.terrain] = prefix + "/" + encodeURIComponent(map.id) + "/preview";
      }
    }
    return urls;
  });
  const filter = process.argv.slice(2).filter((arg) => arg !== "--new" && arg !== "--relief");
  for (const base of Object.keys(plans)) {
    const id = mode ? base.replace(/^rise-/, "relief-") : base;
    if (filter.length && !filter.some((name) => base === "rise-" + name + "-v1")) continue;
    if (!sources[base]) throw Error("No registered artwork for " + id);
    await page.evaluate(
      async ({ id, url }) => {
        window.atlasBoard?.dispose();
        document.querySelector("canvas").replaceWith(document.createElement("canvas"));
        const { createBoard } = await import("/src/map/living/runtime.js");
        const response = await fetch("/api/terrain/" + id);
        if (!response.ok) throw Error("No board " + id);
        const layout = await response.json();
        const {
          grid: { cols, rows, pxPerCell: unit }
        } = layout;
        const payload = {
          width: cols * unit,
          height: rows * unit,
          terrain: id,
          asset_url: url
        };
        await new Promise((resolve, reject) => {
          window.atlasBoard = createBoard(
            document.querySelector("canvas"),
            payload,
            { ready: resolve, failure: reject, locations() {}, hint() {}, editable: false, demo: true },
            layout
          );
        });
        await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      },
      { id, url: sources[base] }
    );
    if (errors.length) throw Error(id + " " + errors.join("\n"));
    await page.screenshot({ path: join(output, id + ".jpg"), quality: width > 900 ? 93 : 84 });
    console.log(id);
  }
  await page.evaluate(() => window.atlasBoard?.dispose());
} finally {
  await browser.close();
}
