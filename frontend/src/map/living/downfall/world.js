import * as T from "three";
import { miniatures, loadGeometry } from "../scenery.js";
import { weather } from "./patina.js";
import { drownedCourt } from "./shores.js";
import { Batch } from "./craft.js";
import { bridge, factory, court } from "./buildings.js";
import { marsh } from "./marsh.js";
import { district } from "./lake.js";
import { figurine } from "./pieces.js";

export async function downfallWorld(scene, layout, signal, invalidate) {
  const unit = layout.grid.pxPerCell;
  const [kit, doll, props] = await Promise.all([
    miniatures(signal, invalidate, undefined, 1 / unit),
    loadGeometry("reeds", signal, "/terrain/downfall-v1/"),
    loadGeometry("relics", signal, "/terrain/downfall-v1/")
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
  const structures = weather(b.mesh()),
    roofs = weather(canopy.mesh());
  roofs.visible = false;
  const laundry = weather(shortLine.mesh());
  local.add(structures, roofs, laundry);
  scene.background = new T.Color(0x263932);
  scene.fog = new T.Fog(0x33403b, 52, 68);
  for (const light of scene.children) {
    if (light.isHemisphereLight) {
      light.intensity = 1.139;
      light.color.setHex(0x96bac3);
      light.groundColor.setHex(0xc2863b);
    }
    if (light.isDirectionalLight) {
      light.intensity *= light.castShadow ? 0.77 : 0.347;
      if (light.castShadow) light.color.setHex(0xb1ccbf);
    }
  }
  const precinct = new T.Group();
  local.add(precinct);
  const lit = drownedCourt(precinct, props);
  const air = marsh(local);
  weather(air.greenery);
  const lake = layout.lake ? district(local, layout.lake, layout.cells, props) : null;
  // Three.js evaluates every visible point light per fragment, including
  // lamps across the lake. Budget by target, so orbiting never changes which
  // fixtures illuminate the scene. The halos and flames keep running.
  const lamps = [];
  if (lake)
    local.traverse((o) => {
      if (o.isPointLight) lamps.push(o);
    });
  const pos = new T.Vector3();
  let focus;
  function lightDistrict(aim) {
    if (!aim || !lamps.length) return;
    focus = aim;
    const candidates = [];
    for (const lamp of lamps) {
      lamp.visible = false;
      let p = lamp.parent;
      while (p !== local && p.visible) p = p.parent;
      if (p !== local) continue;
      const d = lamp.getWorldPosition(pos).distanceToSquared(aim);
      candidates.push({ lamp, d });
    }
    candidates.sort((a, b) => a.d - b.d);
    for (const { lamp } of candidates.slice(0, 10)) lamp.visible = true;
  }
  let wide = !!lake,
    near = false,
    autoHut;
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
    lake?.sync(wide, autoHut == null ? near : autoHut > 0, roofs.visible, autoHut);
    lightDistrict(focus);
  }
  refresh();
  return {
    sight(field) {
      const hut = field?.veils?.[0];
      if (hut !== autoHut) {
        autoHut = hut;
        refresh();
      }
    },
    get statics() {
      return [structures, roofs, air.greenery, precinct, laundry, ...(wide ? lake.statics : [])];
    },
    placement(actors) {
      if (!lake) return;
      const tree = Array.from(actors.values()).find((a) => a.token.miniature === "barkless");
      lake.anchor(layout.cells[tree?.cell]);
    },
    templates: [...Object.values(kit.pieces), doll.scene, props.scene],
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
    sync(view, level, camera, aim) {
      lightDistrict(aim);
      const distance = camera.isOrthographicCamera ? 45 : 43.75;
      if (wide) {
        scene.fog.near = camera.isOrthographicCamera ? 66 : 54;
        scene.fog.far = camera.isOrthographicCamera ? 130 : 321;
        return;
      }
      scene.fog.near = distance + 8;
      scene.fog.far = distance + 24;
    },
    advance(t) {
      lit(t);
      air.advance(t, roofs.visible);
      if (wide) lake?.advance(t);
    }
  };
}
