import * as T from "three";
import { miniatures, loadGeometry } from "../scenery.js";
import { Batch } from "./craft.js";
import { bridge, factory, court } from "./buildings.js";
import { marsh } from "./marsh.js";
import { district } from "./lake.js";
import { figurine } from "./pieces.js";

export async function downfallWorld(scene, layout, signal, invalidate) {
  const unit = layout.grid.pxPerCell;
  const [kit, doll] = await Promise.all([
    miniatures(signal, invalidate, undefined, 1 / unit),
    loadGeometry("reeds", signal, "/terrain/downfall-v1/")
  ]);
  const b = new Batch(),
    canopy = new Batch();
  const local = new T.Group(),
    shortLine = new Batch();
  scene.add(local);
  if (layout.lake) local.position.set(-layout.lake.origin[0], 0, -layout.lake.origin[1]);
  factory(b, canopy, shortLine);
  bridge(b);
  court(b, canopy);
  const structures = b.mesh(),
    roofs = canopy.mesh();
  roofs.visible = false;
  const laundry = shortLine.mesh();
  local.add(structures, roofs, laundry);
  scene.background = new T.Color(0x558281);
  scene.fog = new T.Fog(0x558281, 52, 68);
  const air = marsh(local);
  const lake = layout.lake ? district(local, layout.lake, layout.cells) : null;
  let wide = !!lake,
    near = false;
  const key = scene.children.find((o) => o.isDirectionalLight && o.castShadow);
  function refresh() {
    if (key && lake) {
      const size = wide ? 54 : 16;
      const x = wide ? 0 : local.position.x,
        z = wide ? 0 : local.position.z;
      key.position.set(x - 5.4, 14, z - 3.6);
      key.target.position.set(x, 0, z);
      key.target.updateMatrixWorld();
      Object.assign(key.shadow.camera, {
        left: -size,
        right: size,
        top: size,
        bottom: -size,
        near: wide ? -48 : 0.1,
        far: wide ? 96 : 48
      });
      key.shadow.camera.updateProjectionMatrix();
    }
    air.panoramic.value = wide;
    laundry.visible = !wide;
    lake?.sync(wide, near, roofs.visible);
  }
  refresh();
  return {
    get statics() {
      return [structures, roofs, air.greenery, ...(wide ? lake.statics : [])];
    },
    placement(actors) {
      if (!lake) return;
      const tree = Array.from(actors.values()).find((a) => a.token.miniature === "barkless");
      lake.anchor(layout.cells[tree?.cell]);
    },
    templates: [...Object.values(kit.pieces), doll.scene],
    create: figurine(kit, doll.scene, unit),
    toggleRoofs() {
      roofs.visible = !roofs.visible;
      refresh();
    },
    district(show, cottage) {
      wide = show;
      near = cottage;
      refresh();
    },
    sync(view, level, camera) {
      const distance = camera.isOrthographicCamera ? 45 : 43.75;
      if (wide) {
        scene.fog.near = camera.isOrthographicCamera ? 70 : 107;
        scene.fog.far = camera.isOrthographicCamera ? 125 : 216;
        return;
      }
      scene.fog.near = distance + 8;
      scene.fog.far = distance + 24;
    },
    advance(t) {
      air.advance(t, roofs.visible);
      if (wide) lake?.advance(t);
    }
  };
}
