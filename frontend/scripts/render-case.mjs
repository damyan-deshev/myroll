// Stage each actual sculpture under the same lights with an individual crop.
import { chromium } from "playwright";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
const root = process.env.CASE_OUT ?? "../artifacts/figure-case";
const browser = await chromium.launch({
  executablePath: process.env.CHROMIUM_PATH,
  args: process.platform === "darwin" ? ["--use-angle=metal"] : ["--enable-unsafe-swiftshader"]
});
try {
  const page = await browser.newPage({ baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://127.0.0.1:5173" });
  const errors = [];
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(m.text());
  });
  await page.route("**/__case", (route) =>
    route.fulfill({ contentType: "text/html", body: "<link rel='icon' href='data:,'>" })
  );
  await page.goto("/__case");
  const cards = await page.evaluate(async () => {
    const { miniatures, loadGeometry, lights } = await import("/src/map/living/scenery.js");
    const { figurine } = await import("/src/map/living/downfall/pieces.js");
    const { downfallPieces } = await import("/src/map/living/catalog.ts");
    const T = await import("/node_modules/.vite/deps/three.js");
    const scene = new T.Scene(),
      render = new T.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    lights(scene, render, false);
    render.shadowMap.enabled = false;
    render.setPixelRatio(1);
    render.setSize(144, 144);
    render.toneMappingExposure = 1.12;
    const signal = new AbortController().signal;
    const [kit, doll] = await Promise.all([
      miniatures(signal, () => {}, undefined, 0.025),
      loadGeometry("reeds", signal, "/terrain/downfall-v1/")
    ]);
    const create = figurine(kit, doll.scene, 40),
      out = {};
    for (const name of [...Object.keys(downfallPieces), ...Object.keys(kit.pieces)]) {
      const actor = create({
        miniature: name,
        width: 40,
        height: 40,
        id: "c0ffee",
        style: { color: "#bc7649", opacity: 1 }
      });
      scene.add(actor.piece);
      actor.piece.rotation.y = -0.12;
      const box = new T.Box3().setFromObject(actor.piece, true),
        center = box.getCenter(new T.Vector3()),
        d = box.getSize(new T.Vector3());
      const s = Math.max(d.y + 0.23 * d.z, d.x + 0.28 * d.z) * 0.58;
      const camera = new T.OrthographicCamera(-s, s, s, -s, 0.01, 100);
      camera.position.copy(center).add(new T.Vector3(0.37, 0.37, 1).normalize().multiplyScalar(15));
      camera.lookAt(center);
      render.render(scene, camera);
      out[name] = render.domElement.toDataURL("image/webp", 0.92).split(",")[1];
      scene.remove(actor.piece);
      actor.dispose();
    }
    render.dispose();
    return out;
  });
  if (errors.length) throw Error(errors.join("\n"));
  await mkdir(root, { recursive: true });
  for (const [name, data] of Object.entries(cards))
    await writeFile(join(root, name + ".webp"), Buffer.from(data, "base64"));
  console.log(Object.keys(cards).length, "sculptures");
} finally {
  await browser.close();
}
