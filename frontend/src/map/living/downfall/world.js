import * as T from "three";
import { miniatures, loadGeometry } from "../scenery.js";
import { Batch } from "./craft.js";
import { bridge, factory, court } from "./buildings.js";
import { marsh } from "./marsh.js";
import { figurine } from "./pieces.js";

export async function downfallWorld(scene, layout, signal, invalidate) {
  const unit = layout.grid.pxPerCell;
  const [kit, doll] = await Promise.all([
    miniatures(signal, invalidate, undefined, 1 / unit),
    loadGeometry("reeds", signal, "/terrain/downfall-v1/")
  ]);
  const b = new Batch(),
    canopy = new Batch();
  factory(b, canopy);
  bridge(b);
  court(b, canopy);
  const structures = b.mesh(),
    roofs = canopy.mesh();
  roofs.visible = false;
  scene.add(structures, roofs);
  scene.background = new T.Color(0x558281);
  scene.fog = new T.Fog(0x558281, 52, 68);
  const air = marsh(scene);
  return {
    statics: [structures, roofs, air.greenery],
    templates: [...Object.values(kit.pieces), doll.scene],
    create: figurine(kit, doll.scene, unit),
    toggleRoofs() {
      roofs.visible = !roofs.visible;
    },
    sync(view, level, camera) {
      const distance = camera.isOrthographicCamera ? 45 : 43.75;
      scene.fog.near = distance + 8;
      scene.fog.far = distance + 24;
    },
    advance(t) {
      air.advance(t, roofs.visible);
    }
  };
}
