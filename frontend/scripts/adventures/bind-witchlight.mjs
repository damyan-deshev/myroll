// Resolve historical keys against the actual paired books once, at authoring time.
import { transform } from "esbuild";
import { readFileSync as read } from "node:fs";
const source = read("src/map/living/witchlight/guide.ts", "utf8") + "\nexport {chapters, focus,closeups}";
const { code } = await transform(source, { loader: "ts", format: "cjs" });
const mod = { exports: {} };
new Function("module", "exports", "require", code)(mod, mod.exports, () => ({}));
const { sectionFor, chapters, focus, closeups, places, roadEntries } = mod.exports;
const input = JSON.parse(read(0, "utf8"));
const rooms = read("src/map/living/runtime.js", "utf8")
  .split("const rooms = house")[1]
  .split("? {")[1]
  .split("}\n    : null;")[0];
const garden = read("src/map/living/downfall/garden.js", "utf8")
  .split("const gardenShots = ")[1]
  .split(";")[0];
const shots = new Function("const gardenShots=" + garden + ";return ({" + rooms + "});")();
const routes = read("src/map/living/witchlight/Journey.tsx", "utf8")
  .split("const routes: Record<string, string> = ")[1]
  .split(";")[0];
const rows = {};
for (const [lang, entries] of Object.entries(input))
  rows[lang] = Object.fromEntries(
    entries.filter((s) => s.body).map((s) => [s.order_index, roadEntries(s.body).map((r) => r.label)])
  );
const lakeViews = read("src/map/living/runtime.js", "utf8").split("const lakeViews = ")[1].split(";")[0];
const entries = read("src/map/living/LivingMap.tsx", "utf8")
  .split("const entries: Record<string, string> = ")[1]
  .split(";")[0];
console.log(
  JSON.stringify({
    lakeViews: new Function("return (" + lakeViews + ")")(),
    entries: new Function("return (" + entries + ")")(),
    chapters,
    focus,
    closeups,
    shots,
    routes: new Function("return (" + routes + ")")(),
    lake: places("lake"),
    house: places("house"),
    rows
  })
);
