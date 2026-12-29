// Run against the local Vite server. Every preview uses the same scene code as /player.
import { chromium } from "playwright";
import { mkdir, readFile } from "node:fs/promises";
import { join } from "node:path";
const plans = JSON.parse(
  await readFile(new URL("../../bundled/terrain/atlas-v1/plans.json", import.meta.url))
);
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
  const filter = process.argv.slice(2);
  for (const id of Object.keys(plans)) {
    if (filter.length && !filter.some((name) => id === "rise-" + name + "-v1")) continue;
    await page.evaluate(async (id) => {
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
        asset_url: "/api/bundled-asset-packs/myroll_battle_maps_production_v1/maps/" + layout.map + "/preview"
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
    }, id);
    if (errors.length) throw Error(id + " " + errors.join("\n"));
    await page.screenshot({ path: join(output, id + ".jpg"), quality: width > 900 ? 93 : 84 });
    console.log(id);
  }
  await page.evaluate(() => window.atlasBoard?.dispose());
} finally {
  await browser.close();
}
