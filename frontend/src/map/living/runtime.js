import * as T from "three";
import { gardenShots } from "./downfall/garden.js";
import { packageWorld, portableFigures } from "./packageWorld.js";
import { projectionLink } from "./projection.js";
import { cadence } from "./cadence";
import { prepareLights, shadowChanges } from "./renderWork.js";
import { createFog, gradePiece } from "./fog.js";
import { createNavigation, tableLanding } from "./navigation.js";
import { atlasWorld } from "./atlas.js";
import { courtyard, tabletop, release, lights, loadGeometry } from "./scenery.js";

const floor = new T.Plane(new T.Vector3(0, 1, 0), 0);

function guides(scene, { cells, ground }) {
  const basic = (color, opacity = 1) =>
    new T.MeshBasicMaterial({
      color,
      side: T.DoubleSide,
      transparent: true,
      opacity,
      depthWrite: false,
      toneMapped: false
    });
  const landing = new T.Mesh(new T.RingGeometry(0.32, 0.49, 48), basic(0x6dfbd0));
  landing.rotation.x = -Math.PI * 0.5;
  const fields = new T.InstancedMesh(
    new T.RingGeometry(0.067, 0.097, 12),
    basic(0xb6fff0, 0.85),
    cells.length
  );
  fields.frustumCulled = false;
  scene.add(landing, fields);
  function clear() {
    landing.visible = fields.visible = false;
  }
  clear();
  return {
    landing,
    clear,
    show(taken, allowed) {
      const mt = new T.Object3D();
      let n = 0;
      for (let i = 0; i < cells.length; i++) {
        if (taken.has(i) || !allowed(i)) continue;
        mt.position.copy(ground(i));
        mt.position.y += 0.04;
        mt.rotation.x = -Math.PI * 0.5;
        mt.updateMatrix();
        fields.setMatrixAt(n++, mt.matrix);
      }
      fields.count = n;
      fields.instanceMatrix.needsUpdate = true;
      fields.visible = true;
    }
  };
}

// Gallery-only pieces. This mode has no campaign link or editing callbacks.
function previewTokens({ grid, positions, cells, preview }) {
  const { cols, rows, pxPerCell: unit } = grid;
  const seeds = preview ?? Object.entries(positions).map(([miniature, cell]) => ({ miniature, cell }));
  return seeds.map(({ miniature, cell: index, rotation = 0, size = 0.78 }, i) => {
    const c = cells[index];
    return {
      miniature,
      id: String(i + 127),
      x: (cols / 2 + c.x) * unit,
      y: (rows / 2 - c.y) * unit,
      width: unit * size,
      height: unit * size,
      surface: c.on,
      rotation,
      style: { opacity: 1 }
    };
  });
}

// Bearing, pitch, optional frame half-height and local target.
const lakeViews = {
  route: [2.58, 0.33],
  D1: [0.644, 0.781, 4.521, -8.25, 36, 0.667],
  D2: [-0.38, 0.411, 7.991],
  D3: [-0.218, 0.884, 4.49],
  D7: [-0.39, 0.381, 4.05, 7, 13, 0.48],
  D8: [-0.352, 0.899, 3.02],
  D9: [0.273, 0.426, 3.033, 36, 2, 1.94],
  D10: [0.245, 0.418, 2.09, 51, -2.42, 2.416],
  D11: [1.153, 0.772, 6.022],
  D12: [-0.542, 0.213, 10.261],
  D13: [-1.11, 0.47, 5.86],
  D14: [0.41, 0.481, 3.78],
  D15: [-0.437, 0.831, 3.096],
  D16: [0.393, 0.855, 3.111],
  D17: [0.38, 0.911, 3.253],
  D18: [0.147, 0.468, 3.482],
  D19: [0.595, 0.49, 4.236]
};

export function createBoard(el, payload, events, layout) {
  const demo = events.demo && layout ? previewTokens(layout) : null;
  const navigation = createNavigation(layout);
  const { cells, ground, cellOf, hits, describe } = navigation;
  const lift = layout?.placement === "lift";
  const realm = layout?.realm;
  const lake = layout?.lake,
    house = layout?.house;
  const factor = lift ? 35 / 24 : layout ? Math.max(layout.grid.cols / 24, layout.grid.rows / 18) : 1;
  const height3D = layout?.cells.reduce((max, cell) => Math.max(max, cell.z), 0) ?? 0;
  const natural = layout?.relief,
    waterfall = layout?.landscape === "cliff";
  const vertical = !lift && (height3D > 5 || layout?.boss);
  let cineDistance = layout ? (natural ? 40 : vertical ? 36 : 30) * factor : 24.9;
  const focusHeight = lift
    ? 1.3
    : natural
      ? waterfall
        ? 2.15
        : 0.4
      : vertical
        ? height3D * 0.39 + 0.36
        : layout?.labels.deck2
          ? 2.3
          : 1.38;
  // Frame the high ornament and the front corners in the initial shot.
  // Keep the lens fixed while orbiting, including the 180 degree turn.
  let portrait = 0,
    landscape = 0;
  if (vertical) {
    const { cols, rows } = layout.grid;
    const origin = new T.Vector3(0, focusHeight, 0.5);
    const rotation = new T.Euler(-0.5, T.MathUtils.degToRad(layout.angle), 0, "YXZ");
    const inverse = new T.Quaternion().setFromEuler(rotation).invert();
    function include(x, y, z) {
      const q = new T.Vector3(x, y, z).sub(origin).applyQuaternion(inverse);
      const scale = cineDistance / (cineDistance - q.z);
      portrait = Math.max(portrait, Math.abs(q.x) * scale);
      landscape = Math.max(landscape, Math.abs(q.y) * scale);
    }
    for (const x of [-cols / 2, cols / 2]) for (const z of [-rows / 2, rows / 2]) include(x, -0.75, z);
    for (const c of layout.cells) {
      if (c.z === height3D) include(c.x, c.z + (layout.boss ? Math.min(6, cols * 0.25) : 2.55), -c.y - 0.8);
    }
  }
  const stop = new AbortController(),
    { signal } = stop,
    layered = !!layout || payload.terrain === "obsidian-v1";
  const { width, height } = payload,
    unit = 22 / Math.max(width, height * 1.3);
  const preview = !!el.closest(".flow-player-preview");
  const scene = new T.Scene(),
    flat = new T.OrthographicCamera(-16, 16, 11, -11, 0.1, 135),
    film = new T.PerspectiveCamera(36, 1, 0.1, lake ? 250 : 155);
  const renderer = new T.WebGLRenderer({
    canvas: el,
    antialias: true,
    alpha: true,
    powerPreference: "high-performance"
  });
  const ray = new T.Raycaster(),
    clock = { value: 0 },
    calm = matchMedia("(prefers-reduced-motion: reduce)");
  const actors = new Map(),
    guide = guides(scene, navigation);
  lights(scene, renderer, layered && !preview);
  if (preview) renderer.setPixelRatio(0.35);
  let world,
    camera,
    view = layered ? "cine" : "scene",
    theta,
    phi,
    zoom,
    panX,
    panY,
    panHeight;
  let drag = null,
    spin = null,
    turn = null,
    version,
    dirty = true,
    live = !calm.matches,
    raf = 0,
    interactiveUntil = 0,
    last = 0;
  const frameDue = cadence();
  const shadowsDue = cadence();
  let animated = layered;
  let onscreen = true;
  const castersChanged = shadowChanges();
  let checkShadows = false;
  scene.onBeforeRender = () => {
    if (!renderer.shadowMap.enabled || (!checkShadows && !renderer.shadowMap.needsUpdate)) return;
    checkShadows = false;
    if (castersChanged(scene)) renderer.shadowMap.needsUpdate = true;
  };

  function schedule() {
    if (!raf && camera && onscreen && !document.hidden && !signal.aborted) raf = requestAnimationFrame(draw);
  }
  function invalidate() {
    dirty = true;
    schedule();
  }
  function visibility() {
    if (raf) cancelAnimationFrame(raf);
    raf = last = 0;
    invalidate();
  }
  let snapshot = payload,
    signature = "",
    drift = false,
    driftA = 0,
    driftH = 0,
    restUntil = 0;
  let section = lake ? "lake" : house ? "F1" : "";
  let storey = 1;
  const maxZoom = layout?.pack?.maxZoom ?? (realm ? 21 : house ? 16 : 4.6);
  const roomDistance = cineDistance;
  const atGate = () => house && Object.hasOwn(gardenShots, section);
  // Floor, east, south, height above boards, vertical half-span, orbit, elevation.
  const rooms = house
    ? {
        F1: [1, 0, 0.91, 0.4, 7.61],
        F2: [2, 1, 0, 0.55, 8.587],
        F3: [3, 0, 0, 0.55, 4.82],
        B1: [1, 1, -1, 0.3, 5.38, 0.22, 0.728],
        B2: [1, -6.47, -1, 0.68, 2.77, 1.34, 0.83],
        B3: [1, 7.48, -4.52, 0.77, 1.43, -0.25, 0.7],
        B4: [1, 7, -1, 0.69, 2.12, 1.1, 0.69],
        B5: [1, 7.54, 2, 0.52, 1.444, -0.82, 0.79],
        B6: [1, 1, 6.21, 0.3, 3.41],
        B7: [2, -4.74, -3.3, 0.54, 3.31, 2.92, 0.76],
        B8: [2, -7, -5.343, 0.64, 2.046, 0.68, 0.72],
        B9: [2, -4.6, -4.57, 0.36, 2.18, 0, 1.27],
        B10: [2, 0, -4, 0.66, 2.659, 0.16, 0.62],
        B11: [2, 6, -4.5, 0.51, 2.85],
        B12: [2, 4.55, -0.52, 0.5, 2.19],
        B13: [2, 6, 4, 0.58, 3.41],
        B14: [2, 10.35, 4.5, 0.4, 2.12, 1.682, 0.496],
        B15: [2, -0.44, 2.5, 0.5, 2.81],
        B16: [2, -5.75, 1, 0.65, 2.37],
        B17: [2, -5.54, 5.5, 0.7, 2.357],
        B18: [3, -1.36, 0, 0.51, 3.89],
        B19: [3, 3, -0.48, 0.61, 3.03, 0.93, 0.95],
        eyes: [1, -8.04, -1.18, 1.12, 1.54, 1.08, 0.243],
        specimens: [1, -7.12, -1.882, 0.706, 0.778, -0.365, 0.877, 2.186],
        cistern: [1, 1, -1, 0.11, 2.18, 0.123, 0.48, 6.124],
        tea: [2, 0, -4, 0.71, 1.091, -0.17, 0.322, 3.913],
        hooks: [2, 6.049, 4.104, 0.982, 1.17, 2.972, 0.368, 3.53],
        bed: [3, -2.631, 1.762, 0.851, 1.18, -0.657, 0.425, 3.023],
        ...gardenShots,
        mouths: [2, -4, -1.25, 1.14, 1.27, -0.23, 0.31],
        bronze: [3, 3.96, 2, 0.57, 1.14, -0.92, 0.76]
      }
    : null;
  function showFloor(key) {
    if (!rooms || !Object.hasOwn(rooms, key)) return;
    section = key;
    storey = rooms[key][0];
    cineDistance = rooms[key][7] ?? roomDistance;
    world.focus(storey, atGate());
    el.dataset.section = key;
    el.dataset.floor = String(storey);
    for (const a of actors.values()) {
      a.piece.visible = inView(a.cell);
      if (a.piece.visible) a.piece.position.copy(ground(a.cell));
    }
    renderer.shadowMap.needsUpdate = true;
    invalidate();
    events.section?.(key);
  }
  let activeShot;
  function inView(i) {
    if (layout?.pack && activeShot?.level!=null) return cells[i]?.level===activeShot.level && (!activeShot.on||cells[i]?.on===activeShot.on);
    if (house) return cells[i]?.level === storey && (!atGate() || cells[i].on === "B6");
    if (!lake || section !== "close") return true;
    const c = cells[i];
    return !!c && Math.abs(c.x + lake.origin[0]) <= 17 && Math.abs(c.y - lake.origin[1]) <= 8;
  }
  function focus(key) {
    if (!lake || !/^(?:lake|close|route|D(?:[1-9]|1[0-9]))$/.test(key)) return;
    const covered = ["lake", "route", "D12"].includes(key);
    if (roofs !== covered) {
      world.toggleRoofs();
      roofs = covered;
      events.framing?.(view, roofs);
    }
    section = key;
    el.dataset.section = key;
    world.district(key !== "close", key === "D12" || key === "route");
    cineDistance = key === "lake" ? 116 : 43.75;
    for (const a of actors.values()) a.piece.visible = a.cell >= 0 && inView(a.cell);
    renderer.shadowMap.needsUpdate = true;
    invalidate();
    events.section?.(key);
  }
  let projection,
    roofs = false;
  function framing() {
    return { view, theta, phi, zoom, panX, panY, panHeight, roofs, section };
  }
  function follow(pose) {
    if (spin || drag) return;
    if (realm && section !== pose.section) setSpot(pose.section);
    if (house && section !== pose.section) showFloor(pose.section);
    if (lake && section !== pose.section) focus(pose.section);
    if (roofs !== !!pose.roofs) {
      world?.toggleRoofs?.();
      roofs = !!pose.roofs;
      renderer.shadowMap.needsUpdate = true;
    }
    ({ view, theta, phi, zoom, panX, panY, panHeight } = pose);
    drift = false;
    driftA = driftH = 0;
    turn = null;
    events.framing?.(view, roofs);
    frame();
  }
  function steady() {
    restUntil = clock.value + 4.5;
  }
  function frame() {
    // Includes camera updates received from the GM's projection preview.
    interactiveUntil = performance.now() + 200;
    const w = el.clientWidth,
      h = el.clientHeight;
    if (!world || !w || !h) return;
    const ratio = renderer.getPixelRatio();
    if (el.width !== Math.floor(w * ratio) || el.height !== Math.floor(h * ratio))
      renderer.setSize(w, h, false);
    const a = theta + driftA,
      t = view === "plan" ? Math.PI / 2 - 0.000001 : Math.max(0.112, phi + driftH);
    el.dataset.bearing = String(((Math.round(T.MathUtils.radToDeg(a)) % 360) + 360) % 360);
    renderer.toneMappingExposure = lift
      ? view === "cine"
        ? atGate()
          ? 0.807
          : 1.011
        : 1.196
      : view === "cine"
        ? 0.807
        : 0.968;
    const aim = new T.Vector3(
      panX,
      layout
        ? view === "plan"
          ? 0
          : focusHeight
        : layered
          ? view === "cine"
            ? 2.77
            : view === "plan"
              ? 0
              : 1.55
          : 0,
      panY - (view === "cine" ? (layout ? -0.5 : 0.83) : 0)
    );
    aim.y += panHeight;
    if (lake && section !== "lake") {
      aim.x -= lake.origin[0];
      aim.z -= lake.origin[1];
    }
    if (house) {
      aim.z += house.offsets[storey - 1] - (view === "cine" ? 0.5 : 0);
      aim.y = house.heights[storey - 1] + panHeight + 0.44;
    }
    const dist = view === "cine" ? cineDistance : 45;
    if (view === "cine") {
      camera = film;
      if(layout?.pack)camera.far=Math.max(160,dist+Math.max(layout.grid.rows,layout.grid.cols)*1.5);
      camera.aspect = w / h;
      const half = natural
        ? Math.max((waterfall ? 16.2 : 15.5) / camera.aspect, waterfall ? 11.97 : 10.45)
        : layout
          ? Math.max(
              factor * Math.max(14.5 / camera.aspect, drift ? 7.4 : 8.25),
              Math.max(landscape, portrait / camera.aspect) * (drift ? 0.91 : 1.025)
            )
          : Math.max(11.84 / camera.aspect, drift ? 6.78 : 8.24);
      camera.fov = T.MathUtils.radToDeg(
        2 *
          Math.atan(
            (activeShot?.span ? activeShot.span*Math.max(1,1.42/camera.aspect) : realm
              ? Math.max((layout.grid.cols * 0.63) / camera.aspect, layout.grid.rows * 0.52)
              : section === "lake"
                ? Math.max(64 / camera.aspect, 49)
                : house && rooms[section][7]
                  ? rooms[section][4] * Math.max(1, 1.56 / camera.aspect)
                  : lift
                    ? Math.max(19.2 / camera.aspect, 7.65)
                    : half) / dist
          )
      );
      camera.zoom = zoom;
    } else {
      camera = flat;
      const top = view === "plan";
      const span = lift
        ? top
          ? 20
          : 19
        : top
          ? 19.5 * factor
          : Math.max(21.3 * factor, vertical ? height3D + factor * 11 + 4 : 0);
      const px =
        (realm
          ? Math.min(w / (layout.grid.cols + 1), h / (layout.grid.rows + 1))
          : section === "lake"
            ? Math.min(w / 94, h / 83)
            : Math.min(w / ((top ? 25.4 : 30.8) * factor), h / span)) * zoom;
      camera.left = -w / 2 / px;
      camera.right = -camera.left;
      camera.top = h / 2 / px;
      camera.bottom = -camera.top;
    }
    camera.position
      .set(Math.sin(a) * Math.cos(t) * dist, Math.sin(t) * dist, Math.cos(a) * Math.cos(t) * dist)
      .add(aim);
    camera.lookAt(aim);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
    world.sync(view, -1, camera, aim);
    invalidate();
  }
  function home() {
    theta =
      view === "cine"
        ? layout
          ? T.MathUtils.degToRad(waterfall ? 16 + layout.angle * 0.5 : layout.angle)
          : 0.306
        : view === "plan"
          ? 0
          : layered
            ? 0.435
            : 0.25;
    phi = lift
      ? view === "cine"
        ? 0.7
        : 0.88
      : view === "cine"
        ? natural
          ? waterfall
            ? 0.58
            : 0.93
          : layout
            ? 0.5
            : 0.222
        : layered
          ? 0.475
          : 0.93;
    if (section === "lake") phi = 1.04;
    zoom = 1;
    panX = panY = panHeight = driftA = driftH = 0;
    turn = null;
    frame();
  }
  function visitRoom(key, mode = "cine") {
    if (!rooms || !Object.hasOwn(rooms, key)) return;
    showFloor(key);
    drift = false;
    view = mode;
    home();
    const [, x, z, h, half, a = 0.062, elevation = 0.912] = rooms[key];
    panX = atGate() && mode !== "cine" ? 2 : x;
    panY = atGate() && mode !== "cine" ? 6.5 : z;
    panHeight = atGate() && mode !== "cine" ? -0.44 : h - 0.44;
    theta = mode === "plan" ? 0 : a;
    phi = elevation;
    const aspect = el.clientWidth / Math.max(1, el.clientHeight);
    const available =
      mode === "cine"
        ? Math.max(19.2 / aspect, 7.65)
        : mode === "plan"
          ? Math.max((25.4 * factor) / aspect, 20) / 2
          : Math.max((30.8 * factor) / aspect, 19) / 2;
    zoom =
      mode === "cine" && rooms[key][7]
        ? 1
        : atGate()
          ? available / Math.max(2.74, 6.7 / aspect)
          : T.MathUtils.clamp(available / (half * Math.max(1, 1.36 / aspect)), 0.38, maxZoom);
    events.framing?.(view, false);
    frame();
  }
  function scale(v) {
    steady();
    zoom = T.MathUtils.clamp(zoom * v, realm || lake || house ? 0.38 : 0.65, maxZoom);
    frame();
    projection?.publish();
  }
  function setSpot(key) {
    const p = realm.points.find((p) => "spot-" + p.id === key);
    section = p ? key : "spot-all";
    if(layout.pack){
      activeShot=p;
      world.shot(p);
      el.dataset.floor=String(p?.level??0);
      for(const a of actors.values()) {
        a.piece.visible=a.cell>=0&&inView(a.cell);
        if(a.piece.visible)a.piece.position.copy(ground(a.cell));
      }
      renderer.shadowMap.needsUpdate=true;
    }
    el.dataset.section = section;
    cineDistance = p?.distance ?? (p
      ? Math.max(15, Math.max(p.r, p.d || 0) * 5)
      : Math.max(layout.grid.rows, layout.grid.cols) * 1.78);
    events.section?.(section);
    return p;
  }
  function visitSpot(key, mode = "cine") {
    const p = setSpot(key);
    view = mode;
    drift = false;
    home();
    const span = Math.max(p?.r ?? 0, p?.d ?? 0);
    const aspect = el.clientWidth / Math.max(1, el.clientHeight);
    const half =
      mode === "cine"
        ? Math.max((layout.grid.cols * 0.63) / aspect, layout.grid.rows * 0.52)
        : Math.max(((layout.grid.cols + 1) * 0.5) / aspect, (layout.grid.rows + 1) * 0.5);
    theta = p && view === "cine" ? (p.theta??0.21) : 0;
    phi = p ? (p.phi ?? (p.id === "C1" ? 0.454 : p.d ? 0.91 : 0.64)) : 1.01;
    if (p) {
      panX = p.x;
      panY = p.z - (view === "cine" ? 0.5 : 0);
      panHeight = view === "plan" ? p.h : p.h + (p.span?0:0.9) - focusHeight;
      zoom = Math.min(maxZoom, half / Math.max((span + 2.35) / aspect, span * 0.74 + 1.23));
      if (events.editable) zoom *= 0.87;
      if(p.span && mode==="cine")zoom=1;
    } else if (events.editable) {
      zoom = 0.77;
      panY = layout.grid.rows * 0.091;
    }
    events.framing?.(view, roofs);
    frame();
  }
  function command(action) {
    if (drag || spin) return;
    invalidate();
    steady();
    if (realm) {
      if (action.startsWith("spot-")) return visitSpot(action);
      if (["plan", "cine", "scene"].includes(action)) return visitSpot(section, action);
      if (action === "home") return visitSpot("spot-all", view);
    }
    if (house) {
      if (Object.hasOwn(rooms, action)) return visitRoom(action);
      if (["plan", "cine", "scene"].includes(action)) return visitRoom(section, action);
      if (action === "home") return visitRoom("F" + storey, view);
    }
    if (lake && /^(?:lake|close|route|D(?:[1-9]|1[0-9]))$/.test(action)) {
      drift = false;
      view = "cine";
      if (section !== "close" || !["D4", "D5", "D6"].includes(action)) focus(action);
      home();
      if (action === "close" || action === "lake") return;
      if (!["D4", "D5", "D6"].includes(action)) {
        const route = action === "route";
        const [x, z, height, span] = route ? [3, 10, 5.2, 11.6] : lake.sites[Number(action.slice(1)) - 1];
        const [yaw, pitch, half = span, X = x, Z = z, H = height] = lakeViews[action] ?? [0.147, 0.79];
        panX = X;
        panY = Z - 0.5;
        panHeight = H - focusHeight;
        theta = yaw;
        phi = pitch;
        zoom = T.MathUtils.clamp(
          Math.max(19.2 / film.aspect, 7.65) / Math.max(half, (half * 1.35) / film.aspect),
          0.38,
          4.6
        );
        events.framing?.(view, roofs);
        frame();
        return;
      }
    }
    if (lift && ["D4", "D5", "D6"].includes(action)) {
      drift = false;
      view = "cine";
      home();
      const direction = action === "D4" ? -1 : action === "D6" ? 1 : 0;
      panX = 10 * direction;
      panY = -direction - 0.5;
      theta = direction === 1 ? -0.325 : direction ? -0.18 : 0.008;
      phi = direction === 1 ? 0.641 : direction ? 0.78 : 0.496;
      zoom = Math.min(
        4.5,
        Math.max(19.2 / film.aspect, 7.65) /
          (direction ? Math.max(7.21 / film.aspect, 5.29) : Math.max(5.67 / film.aspect, 2.24))
      );
      frame();
      return;
    }
    switch (action) {
      case "roofs":
        roofs = !roofs;
        world?.toggleRoofs?.();
        renderer.shadowMap.needsUpdate = true;
        break;
      case "cine":
      case "plan":
      case "scene":
        if (lake && section !== "close") focus("lake");
        view = action;
        drift = false;
        home();
        break;
      case "home":
        if (lake && section !== "close") focus("lake");
        home();
        break;
      case "flip":
        theta += driftA;
        phi += driftH;
        driftA = driftH = 0;
        turn = { from: theta, to: (turn?.to ?? theta) + Math.PI, start: performance.now() };
        break;
      case "in":
        scale(1.22);
        break;
      case "out":
        scale(1 / 1.22);
        break;
      case "play":
        live = !live;
        break;
      case "drift":
        drift = !drift;
        if (!drift) {
          theta += driftA;
          phi += driftH;
          driftA = driftH = 0;
        }
        restUntil = 0;
        frame();
        break;
    }
  }
  const tablePoint = (t) => new T.Vector3((t.x - width / 2) * unit, 0, (t.y - height / 2) * unit);
  function sync(next, nextVersion) {
    snapshot = next;
    version = nextVersion;
    if (!world) return;
    world.syncGrid?.(next.grid);
    if (!events.editable && next.fog?.enabled && !fog) {
      fog = createFog(
        scene,
        renderer,
        clock,
        width,
        height,
        layered ? 1 / navigation.grid.pxPerCell : unit,
        invalidate,
        events.failure
      );
    }
    world.sight?.(next.fog?.sight);
    fog?.sync(next.fog, actors);
    const tokens = demo ?? next.tokens ?? [],
      key = JSON.stringify(tokens);
    if (key === signature) return;
    signature = key;
    if (drag) cancel();
    for (const [id, actor] of actors) {
      if (tokens.some((t) => t.id === id)) continue;
      scene.remove(actor.piece);
      actor.dispose();
      actors.delete(id);
    }
    for (const t of tokens) {
      let a = actors.get(t.id);
      const appearance = JSON.stringify([t.miniature, t.carving, t.style, t.asset_url, t.width, t.height, t.tone]);
      if (a && a.appearance !== appearance) {
        scene.remove(a.piece);
        a.dispose();
        actors.delete(t.id);
        a = null;
      }
      if (!a) {
        a = { ...world.create(t), appearance };
        prepareLights(a.piece);
        gradePiece(a,t.tone);
        scene.add(a.piece);
        actors.set(t.id, a);
      }
      a.token = t;
      a.cell = layered ? cellOf(t) : 0;
      a.piece.visible = a.cell >= 0 && inView(a.cell);
      a.piece.rotation.y = -T.MathUtils.degToRad(t.rotation);
      if (a.piece.visible) a.piece.position.copy(layered ? ground(a.cell) : tablePoint(t));
    }
    world.placement?.(actors);
    animated = layered || [...actors.values()].some((a) => a.animate);
    renderer.shadowMap.needsUpdate = true;
    invalidate();
    events.locations(
      Object.fromEntries(Array.from(actors, ([id, a]) => [id, layered ? describe(a.cell) : ""]))
    );
  }
  function draw(now) {
    raf = 0;
    if (!camera || signal.aborted || document.hidden || !onscreen || !el.clientWidth || !el.clientHeight)
      return;
    if (fog?.pending) return; // The completed mask invalidates the board.
    const active = drag || spin || turn || now < interactiveUntil;
    const fps = preview ? 15 : active ? 60 : 30;
    if (!frameDue(now, fps, !last)) return schedule();
    const dt = last ? T.MathUtils.clamp((now - last) * 0.001, 0, 0.1) : 0;
    last = now;
    if (turn) {
      const u = calm.matches ? 1 : T.MathUtils.clamp((now - turn.start) / 590, 0, 1);
      theta = turn.from + (turn.to - turn.from) * u * u * (3 - 2 * u);
      if (u === 1) turn = null;
      frame();
      projection?.publish();
    }
    // Pointer capture never pauses the clock. Only the optional camera drift waits.
    if (live && animated) {
      clock.value += dt;
      dirty = true;
      if (drift && !turn && !drag && !spin && clock.value >= restUntil) {
        const t = clock.value,
          k = 1 - Math.exp(-dt * 0.68);
        driftA += k * (0.208 * Math.sin(t * 0.182) + 0.084 * Math.sin(t * 0.363) - driftA);
        driftH += k * (0.046 * Math.sin(t * 0.228 - 0.67) + 0.014 * Math.cos(t * 0.455) - driftH);
        frame();
      }
    }
    if (!dirty) return;
    if (!fog?.covered) {
      for (const a of actors.values()) if (a.piece.visible) a.animate?.(clock.value);
      // Keep motion in cast shadows independent of the display refresh rate.
      checkShadows = shadowsDue(now, preview ? 2 : 10);
      world.advance(clock.value, -1);
    }
    if (drag?.moved) renderHeldPiece(actors.get(drag.id).piece);
    else if (fog) fog.render(camera);
    else renderer.render(scene, camera);
    dirty = false;
    if (turn || (live && animated)) schedule();
  }
  // Temporarily lift the actual miniature. Clear only depth for the second
  // pass so its own surfaces still occlude one another, even over a roof.
  function renderHeldPiece(piece) {
    const { visible } = piece;
    const original = piece.position.clone();
    const background = scene.background;
    const hidden = [];
    const b = el.getBoundingClientRect();
    const { lastX: x, lastY: y } = drag;
    try {
      piece.visible = false;
      renderer.render(scene, camera);
      if (x < b.left || x >= b.right || y < b.top || y >= b.bottom) return;
      const at = guide.landing.visible ? guide.landing.position : original;
      const depth = at.clone().project(camera).z;
      const liftPx = drag.touch ? 32 : 12;
      piece.position
        .set((2 * (x - b.left)) / b.width - 1, 1 - (2 * (y - liftPx - b.top)) / b.height, depth)
        .unproject(camera);
      for (const child of scene.children) {
        if (!child.visible || child.isLight) continue;
        child.visible = false;
        hidden.push(child);
      }
      piece.visible = true;
      scene.background = null;
      renderer.autoClear = false;
      renderer.clearDepth();
      renderer.render(scene, camera);
    } finally {
      renderer.autoClear = true;
      scene.background = background;
      for (const child of hidden) child.visible = true;
      piece.visible = visible;
      piece.position.copy(original);
      piece.updateMatrixWorld(true);
    }
  }
  function pointer(x, y) {
    const b = el.getBoundingClientRect();
    if (!camera || x < b.left || x >= b.right || y < b.top || y >= b.bottom) return false;
    ray.setFromCamera(
      new T.Vector2(((x - b.left) / b.width) * 2 - 1, 1 - ((y - b.top) / b.height) * 2),
      camera
    );
    return true;
  }
  function pick(x, y) {
    if (!events.editable || !pointer(x, y)) return;
    // The same opaque surfaces that conceal a model must intercept its pointer.
    const meshes = [],
      owners = new Map();
    function add(root, id) {
      root.traverseVisible((o) => {
        if (o.isMesh && o.material.depthWrite) {
          meshes.push(o);
          if (id) owners.set(o, id);
        }
      });
    }
    for (const [id, a] of actors) add(a.piece, id);
    for (const o of world.statics) add(o);
    return owners.get(ray.intersectObjects(meshes, false)[0]?.object);
  }
  function begin(id, e) {
    const a = actors.get(id);
    if (!a || !events.editable || !version || !camera || drag || spin || e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    steady();
    turn = null;
    const taken = new Set([...actors.values()].map((b) => b.cell));
    drag = {
      id,
      p: e.pointerId,
      x: e.clientX,
      y: e.clientY,
      lastX: e.clientX,
      lastY: e.clientY,
      idx: 0,
      list: [],
      version,
      taken,
      touch: e.pointerType === "touch"
    };
    el.setPointerCapture(e.pointerId);
    el.style.cursor = "grabbing";
    if (layered) guide.show(taken, inView);
    invalidate();
    events.hint(
      realm
        ? "Пусни върху свободно поле или в кутийката."
        : lift
          ? house
            ? "Пусни върху поле или върху етаж."
            : "Постави фигурката на свободна точка. Можеш да я оставиш и във водата."
          : layered
            ? natural
              ? "Пусни върху камък или дънер, за да се качиш."
              : "Влачи до светла точка. При застъпване смени нивото с Tab, колелото или задържане."
            : "Пусни фигурата върху картата."
    );
  }
  function aim(x,y,delta=0){
    updateAim(x,y,delta);
    if(drag?.moved&&!drag.boxed)events.look?.(drag.id,drag.landing);
  }
  function updateAim(x, y, delta) {
    const d = drag;
    d.lastX = x;
    d.lastY = y;
    if (!d.moved && Math.hypot(x - d.x, y - d.y) < 4) return;
    if (!d.moved) renderer.shadowMap.needsUpdate = true;
    d.moved = true;
    invalidate();
    d.landing = null;
    if (events.editable && !d.boxed) {
      const over = document.elementFromPoint(x, y)?.closest("[data-threshold]");
      const target = over && el.parentElement.contains(over) ? over : null;
      if (d.over !== target) {
        if (d.over) delete d.over.dataset.hover;
        d.over = target;
        if (target) target.dataset.hover = "true";
      }
      if (target) {
        guide.landing.visible = false;
        events.hint("Пусни · " + (target.title || target.textContent));
        return;
      }
    }
    const inside = pointer(x, y);
    if (!layered) {
      const p = inside && ray.ray.intersectPlane(floor, new T.Vector3());
      guide.landing.visible =
        !!p && Math.abs(p.x) < width * unit * 0.5 && Math.abs(p.z) < height * unit * 0.5;
      if (guide.landing.visible) {
        d.landing = tableLanding(
          p.x / unit + width / 2,
          p.z / unit + height / 2,
          width,
          height,
          snapshot.grid
        );
        guide.landing.position.copy(tablePoint(d.landing)).y += 0.03;
      }
      return;
    }
    const targets = inside ? hits(ray.ray, -1).filter(inView) : [];
    if (d.list.join() !== targets.join()) {
      d.idx = 0;
      clearTimeout(d.hold);
      if (d.touch && targets.length > 1) {
        const cycle = () => {
          if (drag !== d) return;
          aim(d.lastX, d.lastY, 1);
          d.hold = setTimeout(cycle, 1480);
        };
        d.hold = setTimeout(cycle, 810);
      }
    }
    d.list = targets;
    d.idx = targets.length ? (d.idx + delta + targets.length) % targets.length : 0;
    const i = targets[d.idx] ?? -1;
    guide.landing.visible = i >= 0;
    let text = "Избери свободно поле";
    if (i >= 0) {
      const occupied = d.taken.has(i);
      if (!occupied) d.landing = { cell: i };
      guide.landing.position.copy(ground(i)).y += 0.09;
      guide.landing.material.color.set(occupied ? 0xf95653 : 0x76fadd);
      text = describe(i);
      if (occupied) text += actors.get(d.id).cell === i ? " · Начало" : " · Заето поле";
    }
    if (targets.length > 1)
      text += " · " + (d.idx + 1) + "/" + targets.length + (d.touch ? " задръж" : " Tab ↹");
    events.hint(text);
  }
  function cancel() {
    if (!drag && !spin) return;
    if(drag?.moved)events.look?.(drag.id,null);
    clearTimeout(drag?.hold);
    if (drag?.over) delete drag.over.dataset.hover;
    if (drag?.moved) renderer.shadowMap.needsUpdate = true;
    if (drag?.boxed) {
      const temp = actors.get(drag.id);
      if (temp) {
        scene.remove(temp.piece);
        temp.dispose();
        actors.delete(drag.id);
      }
    }
    drag = spin = null;
    guide.clear();
    el.style.cursor = "grab";
    invalidate();
    events.hint("");
    steady();
  }
  function finish(e) {
    if (spin?.p === e.pointerId) {
      cancel();
      return;
    }
    if (drag?.p !== e.pointerId) return;
    aim(e.clientX, e.clientY);
    const d = drag,
      a = actors.get(d.id);
    cancel();
    if (version !== d.version) return;
    const gate = d.over?.dataset.threshold;
    if (d.boxed) {
      if (d.landing && d.moved) events.transfer?.(d.id, d.version, d.landing);
      return;
    }
    if (gate === "case" && d.moved) {
      events.transfer?.(d.id, d.version);
      return;
    }
    if (gate && d.moved) {
      if (house && Object.hasOwn(rooms, gate)) {
        const [floor] = rooms[gate];
        const from = cells[a.cell];
        if (from?.level === floor) return;
        // Emerge beside the stairs, leaving the steps and the cellar clear.
        const [x, z] =
          floor === 3
            ? [-1, 0]
            : floor === 1
              ? from?.on === "B4" || from?.on === "B13"
                ? [6, -2]
                : [-3, -4]
              : from?.level === 3
                ? [0, -2]
                : from?.on === "B4"
                  ? [7, 2]
                  : [-3, -3];
        const src = a.cell < 0 ? null : { cell: a.cell };
        const choices = cells
          .map((c, i) => [i, Math.hypot(c.x - x, -c.y - house.offsets[floor - 1] - z)])
          .filter(([i]) => cells[i].level === floor && !d.taken.has(i))
          .sort((a, b) => a[1] - b[1]);
        if (choices.length) {
          const i = choices[0][0];
          events.drop(d.id, { cell: i }, src, d.version);
        } else events.hint("Няма свободно поле на този етаж.");
      } else events.passage?.(d.id, gate, d.version);
      return;
    }
    if (!d.landing) return;
    const previous = layered ? (a.cell < 0 ? null : { cell: a.cell }) : { x: a.token.x, y: a.token.y };
    // Hold the final placement during the save. An invalid/stale drop restores
    // the original position, unless a newer board already replaced it.
    const original = a.piece.position.clone(),
      visible = a.piece.visible;
    a.piece.position.copy(layered ? ground(d.landing.cell) : tablePoint(d.landing));
    a.piece.visible = true;
    events.drop(d.id, d.landing, previous, d.version).finally(() => {
      if (signal.aborted || version !== d.version || actors.get(d.id) !== a) return;
      a.piece.position.copy(original);
      a.piece.visible = visible;
      renderer.shadowMap.needsUpdate = true;
      invalidate();
    });
  }
  function listen(target, name, fn, opts = {}) {
    target.addEventListener(name, fn, { ...opts, signal });
  }
  listen(el, "pointerdown", (e) => {
    if (!camera || drag || spin) return;
    e.preventDefault();
    steady();
    turn = null;
    const id = !e.shiftKey && e.button === 0 && pick(e.clientX, e.clientY);
    if (id) return begin(id, e);
    spin = {
      p: e.pointerId,
      x: e.clientX,
      y: e.clientY,
      a: theta,
      t: phi,
      pan: e.shiftKey || e.button !== 0 || view === "plan",
      px: panX,
      py: panY,
      height: panHeight
    };
    el.setPointerCapture(e.pointerId);
    el.style.cursor = "grabbing";
  });
  listen(el, "contextmenu", (e) => e.preventDefault());
  listen(el, "pointermove", (e) => {
    if (e.pointerId === drag?.p) return aim(e.clientX, e.clientY);
    if (e.pointerId !== spin?.p) return;
    const ratio = el.clientWidth / el.getBoundingClientRect().width;
    const dx = (e.clientX - spin.x) * ratio,
      dy = (e.clientY - spin.y) * ratio;
    if (spin.pan) {
      const q = camera.isPerspectiveCamera
        ? (2 * cineDistance * Math.tan(T.MathUtils.degToRad(camera.fov) * 0.5)) / (el.clientHeight * zoom)
        : (camera.right - camera.left) / el.clientWidth;
      // Translate along camera right/up. Ground-plane panning loses almost
      // all vertical motion at the low angle used to look along a bridge.
      const offset = new T.Vector3(-dx, dy, 0).applyQuaternion(camera.quaternion).multiplyScalar(q);
      panX = spin.px + offset.x;
      panY = spin.py + offset.z;
      panHeight = spin.height + offset.y;
    } else {
      theta = spin.a - dx * (preview ? 0.0045 : 0.009);
      phi = T.MathUtils.clamp(spin.t + dy * (preview ? 0.0035 : 0.007), 0.16, 1.48);
    }
    frame();
    projection?.publish();
  });
  listen(el, "pointerup", finish);
  listen(el, "pointercancel", cancel);
  listen(el, "lostpointercapture", cancel);
  listen(window, "blur", cancel);
  listen(window, "keydown", (e) => {
    if (e.key === "Escape") cancel();
    if (drag && e.key === "Tab") {
      e.preventDefault();
      aim(drag.lastX, drag.lastY, e.shiftKey ? -1 : 1);
    }
  });
  let lastWheel = 0;
  listen(
    el,
    "wheel",
    (e) => {
      e.preventDefault();
      if (drag) {
        if (Date.now() - lastWheel > 170) aim(drag.lastX, drag.lastY, e.deltaY > 0 ? 1 : -1);
        lastWheel = Date.now();
      } else scale(Math.exp(-T.MathUtils.clamp(e.deltaY, -120, 120) * 0.0023));
    },
    { passive: false }
  );
  listen(el, "webglcontextlost", events.failure);
  listen(document, "visibilitychange", visibility);
  const intersection = new IntersectionObserver((entries) => {
    const entry = entries[entries.length - 1];
    if (onscreen === entry.isIntersecting) return;
    onscreen = entry.isIntersecting;
    visibility();
  });
  intersection.observe(el);
  const observer = new ResizeObserver(frame);
  observer.observe(el);
  let fog;
  function unload() {
    fog?.dispose();
    release(scene, ...(world?.templates ?? []));
    renderer.dispose();
  }
  const baseWorld = layout?.pack ? packageWorld(scene,layout,payload,signal,invalidate) : realm
    ? import("./witchlight/world.js").then(({ journeyWorld }) =>
        journeyWorld(scene, layout, signal, invalidate)
      )
    : house
      ? import("./downfall/cottage.js").then(({ cottageWorld }) =>
          cottageWorld(scene, layout, signal, invalidate)
        )
      : lift
        ? import("./downfall/world.js").then(({ downfallWorld }) =>
            downfallWorld(scene, layout, signal, invalidate)
          )
        : layout
          ? atlasWorld(scene, payload, layout, clock, signal, invalidate)
          : layered
            ? courtyard(scene, clock, signal, invalidate)
            : tabletop(scene, payload, unit, invalidate, signal);
  // Any table can receive a carved piece from the campaign case.
  const loaded = lift
    ? baseWorld
    : Promise.all([
        baseWorld,
        import("./downfall/pieces.js"),
        loadGeometry("reeds", signal, "/terrain/downfall-v1/")
      ]).then(([result, { figurine }, doll]) => {
        result.templates.push(doll.scene);
        result.create = figurine(
          { create: result.create },
          doll.scene,
          layered ? navigation.grid.pxPerCell : 1 / unit
        );
        return result;
      });
  loaded
    .then((result) => {
      world = result;
      portableFigures(world,layered?navigation.grid.pxPerCell:1/unit,signal,!events.editable,()=>{renderer.shadowMap.needsUpdate=true;invalidate()},events.failure);
      if (signal.aborted) {
        unload();
        return;
      }
      prepareLights(scene);
      if (lake) focus(section);
      if(layout?.pack){
        if (layout.pack.effects.covered) {roofs=true;world.toggleRoofs();}
        visitSpot("spot-"+layout.pack.start);
      }
      else if (realm) visitSpot(layout.id === "witch-carnival-v1" ? "spot-C1" : "spot-all");
      else if (house) visitRoom(events.demo ? "south" : "F1");
      else home();
      if (events.editable && events.initialSection) command(events.initialSection);
      if (!events.editable && !events.demo && el.closest(".player-map"))
        projection = projectionLink(payload, framing, follow, maxZoom);
      sync(snapshot, version);
      cancelAnimationFrame(raf);
      draw(performance.now());
      events.ready();
    })
    .catch((error) => {
      if (!signal.aborted) events.failure(error);
    });
  return {
    sync,
    begin,
    unpack(t, e) {
      if (
        !world ||
        !events.editable ||
        !camera ||
        !version ||
        actors.has(t.id) ||
        drag ||
        spin ||
        e.button !== 0
      )
        return;
      const a = { ...world.create(t), token: t, cell: -1 };
      a.piece.visible = false;
      a.piece.rotation.y = -T.MathUtils.degToRad(t.rotation);
      prepareLights(a.piece);
      scene.add(a.piece);
      actors.set(t.id, a);
      begin(t.id, e);
      drag.boxed = true;
    },
    command(action) {
      command(action);
      if (action !== "play" && action !== "drift") projection?.publish();
    },
    dispose() {
      projection?.close();
      stop.abort();
      observer.disconnect();
      intersection.disconnect();
      cancelAnimationFrame(raf);
      clearTimeout(drag?.hold);
      unload();
      // Each BoardView owns its canvas. Retire this context immediately so
      // cycling previews cannot evict the GM's or the player's live board.
      if (!renderer.getContext().isContextLost()) renderer.forceContextLoss();
    }
  };
}
