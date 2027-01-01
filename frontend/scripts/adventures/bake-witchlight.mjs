// Authoring only. Freeze the original procedural scenes and poses into portable GLBs.
import { createServer } from "vite";
import { chromium } from "playwright";
import { readFile, readdir, writeFile, mkdir, access } from "node:fs/promises";
import { resolve } from "node:path";
const dir = resolve(process.argv[2] || "../artifacts/pack-work");
const server = await createServer({
  server: { port: 0, host: "127.0.0.1", hmr: false, watch: null },
  logLevel: "error"
});
await server.listen();
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
const url = server.resolvedUrls.local[0];
try {
  const boards = (await readdir(dir + "/raw")).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5));
  for (const key of ["figures", ...boards]) {
    if (process.argv[3] && !process.argv.slice(3).includes(key)) continue;
    const root = dir + "/models/";
    try {
      await access(root + key + ".json");
      continue;
    } catch {}
    await mkdir(root, { recursive: true });
    const page = await browser.newPage();
    page.on("pageerror", (e) => console.error(e.message.slice(0, 200)));
    await page.route("**/__bake", (r) =>
      r.fulfill({ contentType: "text/html", body: "<meta charset=utf-8>" })
    );
    await page.route("**/__write/*", async (r) => {
      await writeFile(root + r.request().url().split("/").pop(), r.request().postDataBuffer());
      await r.fulfill({ body: "ok" });
    });
    await page.goto(url + "__bake");
    try {
      const data = await page.evaluate(
        async ({ layout, key }) => {
          const T = await import("/node_modules/.vite/deps/three.js");
          const { GLTFExporter } = await import("/node_modules/three/examples/jsm/exporters/GLTFExporter.js");
          const { lights, miniatures, loadGeometry } = await import("/src/map/living/scenery.js");
          const signal = new AbortController().signal;
          const scene = new T.Scene();
          lights(scene, { setPixelRatio() {}, shadowMap: {} }, false);
          const save = async (root, name, animations = []) => {
            const bytes = await new GLTFExporter().parseAsync(root, {
              binary: true,
              onlyVisible: false,
              animations,
              trs: true
            });
            const res = await fetch("/__write/" + name + ".glb", { method: "POST", body: bytes });
            if (!res.ok) throw Error(name);
            return bytes.byteLength;
          };
          if (key === "figures") {
            const { figurine } = await import("/src/map/living/downfall/pieces.js");
            const { downfallPieces } = await import("/src/map/living/catalog.ts");
            const kit = await miniatures(signal, () => {}, undefined, 0.025),
              doll = await loadGeometry("reeds", signal, "/terrain/downfall-v1/");
            const make = figurine(kit, doll.scene, 40);
            for (const name in downfallPieces) {
              const { piece } = make({
                id: "c0ffee",
                width: 40,
                height: 40,
                miniature: name,
                style: { color: "#bc7649", opacity: 1 }
              });
              piece.traverse((o) => {
                o.name = "";
                o.userData = {};
              });
              await save(piece, "piece-" + name);
            }
            return downfallPieces;
          }
          const builder = layout.realm
            ? (await import("/src/map/living/witchlight/world.js")).journeyWorld
            : layout.house
              ? (await import("/src/map/living/downfall/cottage.js")).cottageWorld
              : (await import("/src/map/living/downfall/world.js")).downfallWorld;
          const world = await builder(scene, layout, signal, () => {});
          world.advance(0);
          const options = { sky: scene.background?.getHex() ?? 0x263932, layers: {}, lights: [], mist: 0.28 };
          const nodes = [];
          scene.traverse((o) => {
            nodes.push(o);
            o.name = "n" + nodes.length;
            o.userData = {};
          });
          if (layout.house) {
            world.statics.forEach((g, i) => (options.layers[g.name] = String(i + 1)));
            world.focus(1, true);
            for (const o of scene.children)
              if (!o.isLight && !options.layers[o.name] && o.visible) options.layers[o.name] = "4";
            world.focus(0);
          }
          if (!layout.house && !layout.realm) {
            const vis = nodes.map((o) => o.visible);
            world.toggleRoofs();
            nodes.forEach((o, i) => {
              if (o.visible !== vis[i]) options.layers[o.name] = o.visible ? "roof" : "open";
            });
            world.toggleRoofs();
            if (layout.lake) {
              world.district(true, true);
              nodes.forEach((o, i) => {
                if (o.visible !== vis[i] && !o.isLight) options.layers[o.name] = o.visible ? "veil" : "mist";
              });
              const near = nodes.map((o) => o.visible);
              world.toggleRoofs();
              nodes.forEach((o, i) => {
                if (o.visible !== near[i] && !o.isLight && !options.layers[o.name])
                  options.layers[o.name] = "cover";
              });
              world.toggleRoofs();
            }
          }
          const moving = nodes.filter((o) => !o.isLight && !o.isScene && !o.isSprite && !o.isPoints);
          const times = Array.from({ length: 97 }, (_, i) => i / 8);
          const tracks = [];
          for (const o of moving) o.samples = [[], [], []];
          for (const t of times) {
            world.advance(t);
            for (const o of moving) {
              o.samples[0].push(...o.position.toArray());
              o.samples[1].push(...o.quaternion.toArray());
              o.samples[2].push(...o.scale.toArray());
            }
          }
          for (const o of moving) {
            for (const [i, prop] of ["position", "quaternion", "scale"].entries()) {
              const v = o.samples[i],
                step = i === 1 ? 4 : 3;
              if (v.some((a, n) => Math.abs(a - v[n % step]) > 0.00001)) {
                const Track = i === 1 ? T.QuaternionKeyframeTrack : T.VectorKeyframeTrack;
                tracks.push(new Track(o.name + "." + prop, times, v));
              }
            }
          }
          scene.updateMatrixWorld(true);
          for (const o of nodes) {
            if (o.isPointLight && o.distance > 0 && o.position.length() > 0.01)
              options.lights.push([
                ...o.getWorldPosition(new T.Vector3()).toArray(),
                o.color.getHex(),
                o.intensity,
                o.distance
              ]);
            if (o.isLight || o.isSprite || o.isPoints || o.isLine || o.material?.isShaderMaterial) {
              o.removeFromParent();
              continue;
            }
            if (!o.visible && !options.layers[o.name]) o.removeFromParent();
          }
          const keep = tracks.filter((t) => scene.getObjectByName(t.name.split(".")[0]));
          const clips = keep.length ? [new T.AnimationClip("motion", -1, keep)] : [];
          const size = await save(scene, key, clips);
          return { ...options, size, tracks: keep.length };
        },
        {
          layout:
            key === "figures"
              ? null
              : JSON.parse(await readFile(dir + "/raw/" + key + ".json", "utf8")).layout,
          key
        }
      );
      console.log(key, data.size, data.tracks);
      await writeFile(root + key + ".json", JSON.stringify(data));
    } catch (e) {
      console.error(key, e.message.substring(0, 440));
      process.exitCode = 1;
      break;
    } finally {
      await page.close();
    }
  }
} finally {
  await browser.close();
  await server.close();
}
