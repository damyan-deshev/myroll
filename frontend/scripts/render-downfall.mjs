// Stage both images with the game's lighting. Keep new art separate from saved map checksums.
import { chromium } from "playwright";
import { createHash } from "node:crypto";
import { mkdir, writeFile, readFile } from "node:fs/promises";
import { join } from "node:path";

const folder = process.env.ATLAS_OUT ?? "../artifacts/downfall-render";
await mkdir(folder, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
  args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
});
try {
  const page = await browser.newPage({ baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:5173" });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await page.route("**/__downfall", (route) =>
    route.fulfill({ contentType: "text/html", body: "<link rel='icon' href='data:,'>" })
  );
  await page.goto("/__downfall");
  const cottage = process.argv.includes("--cottage");
  if (cottage && process.env.LAYOUT_JSON) {
    const body = await readFile(process.env.LAYOUT_JSON);
    await page.route("**/api/terrain/bavlorna-v1", (route) =>
      route.fulfill({ contentType: "application/json", body })
    );
  }
  const images = await page.evaluate(
    async ({ lake, cottage }) => {
      const { lights } = await import("/src/map/living/scenery.js");
      const { downfallWorld } = await import("/src/map/living/downfall/world.js");
      const { cottageWorld } = await import("/src/map/living/downfall/cottage.js");
      const T = await import("/node_modules/.vite/deps/three.js");
      const layout = await (
        await fetch("/api/terrain/" + (cottage ? "bavlorna-v1" : lake ? "downfall-lake-v1" : "downfall-v1"))
      ).json();
      const { cols, rows, pxPerCell } = layout.grid;
      const scene = new T.Scene(),
        renderer = new T.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
      lights(scene, renderer, true);
      renderer.setPixelRatio(1);
      renderer.toneMappingExposure = 1.196;
      const world = await (cottage ? cottageWorld : downfallWorld)(
        scene,
        layout,
        new AbortController().signal,
        () => {}
      );
      function take(camera, width, height, fmt) {
        renderer.setSize(width, height);
        renderer.shadowMap.needsUpdate = true;
        world.sync("plan", 0, camera);
        world.advance(2.51);
        renderer.render(scene, camera);
        return renderer.domElement.toDataURL("image/" + fmt, 0.951).split(",")[1];
      }
      const plan = new T.OrthographicCamera(-cols / 2, cols / 2, rows / 2, -rows / 2, 0.1, 135);
      plan.position.set(0, 45, 0);
      plan.up.set(0, 0, -1);
      plan.lookAt(0, 0, 0);
      if (lake) world.district(true, true);
      const map = take(plan, cols * pxPerCell, rows * pxPerCell, "webp");
      for (const [i, t] of layout.preview.entries()) {
        const c = layout.cells[t.cell];
        const actor = world.create({
          ...t,
          width: pxPerCell * t.size,
          height: pxPerCell * t.size,
          id: String(i + 127),
          style: { opacity: 1 }
        });
        scene.add(actor.piece);
        actor.piece.position.set(c.x, c.z, -c.y);
        actor.piece.rotation.y = (-t.rotation * Math.PI) / 180;
        actor.animate?.(2.51);
      }
      renderer.toneMappingExposure = 1.011;
      if (cottage) {
        world.focus(2);
        const camera = new T.PerspectiveCamera(36, 2, 0.1, 135);
        camera.position.set(1.7, 18.3, 11.3);
        camera.lookAt(0, 2.54, -1.62);
        return { "map.webp": map, "preview.jpg": take(camera, 1440, 720, "jpeg") };
      }
      if (lake) {
        world.district(true, false);
        world.toggleRoofs();
      }
      const dist = lake ? 116 : 43.75;
      const camera = new T.PerspectiveCamera(
        T.MathUtils.radToDeg(2 * Math.atan((lake ? 34 : 9.43) / dist)),
        2,
        0.1,
        245
      );
      camera.position.set(
        dist * Math.sin(0.105) * Math.cos(0.7),
        1.3 + dist * Math.sin(0.7),
        0.5 + dist * Math.cos(0.105) * Math.cos(0.7)
      );
      if (lake) camera.position.set(5, 125, 70);
      camera.lookAt(0, 1.3, 0.5);
      return { "map.webp": map, "preview.jpg": take(camera, 1440, 720, "jpeg") };
    },
    { lake: process.argv.includes("--lake"), cottage }
  );
  if (errors.length) throw Error(errors.join("\n"));
  for (const [file, value] of Object.entries(images)) {
    const bytes = Buffer.from(value, "base64");
    await writeFile(join(folder, file), bytes);
    console.log(file, createHash("sha256").update(bytes).digest("hex"));
  }
} finally {
  await browser.close();
}
