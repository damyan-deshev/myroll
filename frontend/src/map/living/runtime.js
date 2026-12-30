import * as T from "three";
import { createNavigation } from "./navigation.js";
import { atlasWorld } from "./atlas.js";
import { courtyard, tabletop, release, lights } from "./scenery.js";

const facing = { azure: 0.54, red: -0.42, wolf: 0.97 };
const floor = new T.Plane(new T.Vector3(0, 1, 0), 0);

function guides(scene, { cells, ground, linePath }) {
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
  const path = new T.Mesh(new T.BufferGeometry(), basic(0x66ffcf));
  const fields = new T.InstancedMesh(
    new T.RingGeometry(0.067, 0.097, 12),
    basic(0xb6fff0, 0.85),
    cells.length
  );
  fields.frustumCulled = path.frustumCulled = false;
  scene.add(landing, path, fields);
  function clear() {
    landing.visible = path.visible = fields.visible = false;
  }
  clear();
  return {
    landing,
    clear,
    show(via) {
      const mt = new T.Object3D();
      let n = 0;
      for (const [i] of via) {
        mt.position.copy(ground(i));
        mt.position.y += 0.04;
        mt.rotation.x = -Math.PI * 0.5;
        mt.updateMatrix();
        fields.setMatrixAt(n++, mt.matrix);
      }
      fields.count = n;
      fields.instanceMatrix.needsUpdate = true;
      fields.visible = true;
    },
    line(points) {
      path.visible = !!points && points.length > 1;
      if (!path.visible) return;
      const ps = linePath(points),
        seg = new T.CurvePath();
      for (const v of ps) v.y += 0.135;
      for (let j = 1; j < ps.length; j++) seg.add(new T.LineCurve3(ps[j - 1], ps[j]));
      path.geometry.dispose();
      path.geometry = new T.TubeGeometry(seg, Math.max(16, Math.ceil(seg.getLength() * 6)), 0.045, 5, false);
    }
  };
}

// Travel follows the accepted route. Later snapshots can supersede an in-flight turn.
function travel(actor, points) {
  const len = [0];
  for (let j = 1; j < points.length; j++) len.push(len.at(-1) + points[j - 1].distanceTo(points[j]));
  const time = performance.now(),
    duration = T.MathUtils.clamp(len.at(-1) * 185, 370, 4550);
  let last = time;
  return (now) => {
    const done = now - time >= duration,
      d = (Math.max(0, now - time) / duration) * len.at(-1);
    let j = done ? points.length - 1 : len.findIndex((v) => v > d);
    if (j < 1) j = points.length - 1;
    const a = points[j - 1],
      b = points[j],
      u = done ? 1 : (d - len[j - 1]) / (len[j] - len[j - 1]);
    const offset = facing[actor.token.miniature];
    if (offset !== undefined && Math.hypot(b.x - a.x, b.z - a.z) > 0.06) {
      const turn = Math.atan2(b.x - a.x, b.z - a.z) - offset - actor.piece.rotation.y;
      actor.piece.rotation.y +=
        Math.atan2(Math.sin(turn), Math.cos(turn)) * (1 - Math.exp(-Math.max(0, now - last) * 0.022));
    }
    actor.piece.position.copy(a).lerp(b, u);
    last = now;
    return done;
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

export function createBoard(el, payload, events, layout) {
  const demo = events.demo && layout ? previewTokens(layout) : null;
  const navigation = createNavigation(layout);
  const { cells, ground, cellOf, hits, reachable, linePath, describe, isRope } = navigation;
  const lift = layout?.placement === "lift";
  const factor = layout ? Math.max(layout.grid.cols / 24, layout.grid.rows / 18) : 1;
  const height3D = layout?.cells.reduce((max, cell) => Math.max(max, cell.z), 0) ?? 0;
  const natural = layout?.relief,
    waterfall = layout?.landscape === "cliff";
  const vertical = height3D > 5 || layout?.boss;
  const cineDistance = layout ? (natural ? 40 : vertical ? 36 : 30) * factor : 24.9;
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
    film = new T.PerspectiveCamera(36, 1, 0.1, 155);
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
    panY;
  let drag = null,
    spin = null,
    turn = null,
    version,
    dirty = true,
    live = !calm.matches,
    raf = 0,
    frames = 0,
    last = 0;
  let animated = layered;
  let snapshot = payload,
    signature = "",
    drift = false,
    driftA = 0,
    driftH = 0,
    restUntil = 0;
  function steady() {
    restUntil = clock.value + 4.5;
  }
  function frame() {
    const w = el.clientWidth,
      h = el.clientHeight;
    if (!world || !w || !h) return;
    const ratio = renderer.getPixelRatio();
    if (el.width !== Math.floor(w * ratio) || el.height !== Math.floor(h * ratio))
      renderer.setSize(w, h, false);
    const a = theta + driftA,
      t = view === "plan" ? Math.PI / 2 - 0.000001 : Math.max(0.112, phi + driftH);
    el.dataset.bearing = String(((Math.round(T.MathUtils.radToDeg(a)) % 360) + 360) % 360);
    renderer.toneMappingExposure = view === "cine" ? 0.807 : 0.968;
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
    const dist = view === "cine" ? cineDistance : 45;
    if (view === "cine") {
      camera = film;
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
        2 * Math.atan((lift ? Math.max(19.2 / camera.aspect, 7.65) : half) / dist)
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
      const px = Math.min(w / ((top ? 25.4 : 30.8) * factor), h / span) * zoom;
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
    world.sync(view, -1, camera);
    dirty = true;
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
    zoom = 1;
    panX = panY = driftA = driftH = 0;
    turn = null;
    frame();
  }
  function scale(v) {
    steady();
    zoom = T.MathUtils.clamp(zoom * v, 0.65, 4.6);
    frame();
  }
  function command(action) {
    if (drag || spin) return;
    steady();
    if (lift && ["D4", "D5", "D6"].includes(action)) {
      drift = false;
      view = "cine";
      home();
      const direction = action === "D4" ? -1 : action === "D6" ? 1 : 0;
      panX = 10 * direction;
      panY = -direction - 0.5;
      theta = direction ? 0.09 * direction : 0.196;
      phi = direction ? 0.87 : 0.5;
      zoom = Math.min(
        4.5,
        Math.max(19.2 / film.aspect, 7.65) /
          (direction ? Math.max(6.6 / film.aspect, 5.85) : Math.max(5.67 / film.aspect, 2.58))
      );
      frame();
      return;
    }
    switch (action) {
      case "roofs":
        world?.toggleRoofs?.();
        renderer.shadowMap.needsUpdate = dirty = true;
        break;
      case "cine":
      case "plan":
      case "scene":
        view = action;
        drift = false;
        home();
        break;
      case "home":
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
    const tokens = demo ?? next.tokens ?? [],
      key = JSON.stringify(tokens);
    if (key === signature) return;
    signature = key;
    animated = layered || tokens.some((t) => facing[t.miniature] !== undefined);
    if (drag) cancel();
    for (const [id, actor] of actors) {
      if (tokens.some((t) => t.id === id)) continue;
      scene.remove(actor.piece);
      actor.dispose();
      actors.delete(id);
    }
    for (const t of tokens) {
      let a = actors.get(t.id);
      const appearance = JSON.stringify([t.miniature, t.style, t.asset_url, t.width, t.height]);
      if (a && a.appearance !== appearance) {
        scene.remove(a.piece);
        a.dispose();
        actors.delete(t.id);
        a = null;
      }
      if (!a) {
        a = { ...world.create(t), appearance };
        scene.add(a.piece);
        actors.set(t.id, a);
      }
      const i = layered ? cellOf(t) : 0,
        old = a.token,
        prev = a.cell;
      a.token = t;
      a.cell = i;
      if (!old || t.rotation !== old.rotation) a.piece.rotation.y = -T.MathUtils.degToRad(t.rotation);
      a.piece.visible = i >= 0;
      if (i < 0) {
        a.trip = null;
        continue;
      }
      if (old && (layered ? prev === i : old.x === t.x && old.y === t.y)) continue;
      const goal = layered ? ground(i) : tablePoint(t);
      const path = next.motion?.id === t.id ? next.motion.path : null;
      const accepted =
        layered &&
        path?.length > 1 &&
        path[0] === prev &&
        path.at(-1) === i &&
        path.every((j) => Number.isInteger(j) && !!cells[j]);
      a.trip = null;
      if (old && !calm.matches && (accepted || !layered)) {
        const points = accepted ? linePath(path) : [a.piece.position.clone(), goal];
        a.trip = travel(a, points);
      } else a.piece.position.copy(goal);
    }
    renderer.shadowMap.needsUpdate = true;
    dirty = true;
    events.locations(
      Object.fromEntries(Array.from(actors, ([id, a]) => [id, layered ? describe(a.cell) : ""]))
    );
  }
  function draw(now) {
    if (signal.aborted) return;
    raf = requestAnimationFrame(draw);
    if (!camera || document.hidden || !el.clientWidth || !el.clientHeight || (preview && now - last < 65))
      return;
    const dt = last ? Math.min(0.1, (now - last) * 0.001) : 0;
    last = now;
    if (turn) {
      const u = calm.matches ? 1 : T.MathUtils.clamp((now - turn.start) / 590, 0, 1);
      theta = turn.from + (turn.to - turn.from) * u * u * (3 - 2 * u);
      if (u === 1) turn = null;
      frame();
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
    let moving = false;
    for (const a of actors.values()) {
      if (a.trip) {
        if (a.trip(now)) a.trip = null;
        moving = dirty = renderer.shadowMap.needsUpdate = true;
        steady();
      }
      if (a.piece.visible && dirty) a.animate?.(clock.value, a.trip ? a.token.miniature : null);
    }
    if (!dirty) return;
    if (++frames % 9 === 1) renderer.shadowMap.needsUpdate = true;
    world.advance(clock.value, null, -1, view);
    renderer.render(scene, camera);
    dirty = false;
    if (el.getAttribute("aria-busy") !== String(moving)) el.setAttribute("aria-busy", String(moving));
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
    for (const [id, a] of actors) if (!a.trip) add(a.piece, id);
    for (const o of world.statics) add(o);
    return owners.get(ray.intersectObjects(meshes, false)[0]?.object);
  }
  function begin(id, e) {
    const a = actors.get(id);
    if (!a || !events.editable || !version || !camera || a.trip || drag || spin || e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    steady();
    turn = null;
    const taken = new Set([...actors.values()].filter((b) => b !== a).map((b) => b.cell));
    const via = layered ? reachable(a.cell, a.token.miniature, taken) : null;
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
      via,
      taken,
      touch: e.pointerType === "touch"
    };
    el.setPointerCapture(e.pointerId);
    el.style.cursor = "grabbing";
    if (via) guide.show(via);
    dirty = true;
    events.hint(
      lift
        ? "Постави фигурката на свободна точка. Можеш да я оставиш и във водата."
        : layered
          ? natural
            ? "Пусни върху камък или дънер, за да се качиш."
            : "Влачи до светла точка. При застъпване смени нивото с Tab, колелото или задържане."
          : "Пусни фигурата върху картата."
    );
  }
  function aim(x, y, delta = 0) {
    const d = drag;
    d.lastX = x;
    d.lastY = y;
    if (!d.moved && Math.hypot(x - d.x, y - d.y) < 4) return;
    d.moved = dirty = true;
    d.landing = null;
    const inside = pointer(x, y);
    if (!layered) {
      const p = inside && ray.ray.intersectPlane(floor, new T.Vector3());
      guide.landing.visible =
        !!p && Math.abs(p.x) < width * unit * 0.5 && Math.abs(p.z) < height * unit * 0.5;
      if (guide.landing.visible) {
        d.landing = { x: p.x / unit + width / 2, y: p.z / unit + height / 2 };
        guide.landing.position.copy(p).y += 0.03;
      }
      return;
    }
    const targets = inside ? hits(ray.ray, -1) : [];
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
    const i = targets[d.idx] ?? -1,
      path = d.via.get(i);
    if (path) d.landing = { cell: i };
    guide.landing.visible = i >= 0;
    if (i >= 0) {
      guide.landing.position.copy(ground(i)).y += 0.09;
      guide.landing.material.color.set(path ? 0x76fadd : 0xf95653);
    }
    if (d.lastCell !== i) {
      guide.line(path);
      d.lastCell = i;
    }
    let text = i < 0 ? "Избери свободно поле" : describe(i);
    if (i >= 0 && !path)
      text +=
        " · " +
        (actors.get(d.id).cell === i ? "Начало" : d.taken.has(i) ? "Заето поле" : "Няма свободен път");
    if (path?.some((j, k) => k && isRope(path[k - 1], j))) text += " · По въжето";
    if (targets.length > 1)
      text += " · " + (d.idx + 1) + "/" + targets.length + (d.touch ? " задръж" : " Tab ↹");
    events.hint(text);
  }
  function cancel() {
    if (!drag && !spin) return;
    clearTimeout(drag?.hold);
    drag = spin = null;
    guide.clear();
    el.style.cursor = "grab";
    dirty = true;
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
    if (!d.landing || version !== d.version) return;
    const previous = layered ? (a.cell < 0 ? null : { cell: a.cell }) : { x: a.token.x, y: a.token.y };
    events.drop(d.id, d.landing, previous, d.version);
  }
  function listen(target, name, fn, opts = {}) {
    target.addEventListener(name, fn, { ...opts, signal });
  }
  listen(el, "pointerdown", (e) => {
    if (!camera || drag || spin) return;
    e.preventDefault();
    steady();
    turn = null;
    const id = e.button === 0 && pick(e.clientX, e.clientY);
    if (id) return begin(id, e);
    spin = {
      p: e.pointerId,
      x: e.clientX,
      y: e.clientY,
      a: theta,
      t: phi,
      pan: e.shiftKey || e.button !== 0 || view === "plan",
      px: panX,
      py: panY
    };
    el.setPointerCapture(e.pointerId);
    el.style.cursor = "grabbing";
  });
  listen(el, "contextmenu", (e) => e.preventDefault());
  listen(el, "pointermove", (e) => {
    if (e.pointerId === drag?.p) return aim(e.clientX, e.clientY);
    if (e.pointerId !== spin?.p) return;
    const dx = e.clientX - spin.x,
      dy = e.clientY - spin.y;
    if (spin.pan) {
      const q = camera.isPerspectiveCamera
        ? (2 * cineDistance * Math.tan(T.MathUtils.degToRad(camera.fov) * 0.5)) / (el.clientHeight * zoom)
        : (camera.right - camera.left) / el.clientWidth;
      const ang = theta + driftA;
      panX = spin.px - (dx * Math.cos(ang) + dy * Math.sin(ang)) * q;
      panY = spin.py - (-dx * Math.sin(ang) + dy * Math.cos(ang)) * q;
    } else {
      theta = spin.a - dx * 0.009;
      phi = T.MathUtils.clamp(spin.t + dy * 0.007, 0.16, 1.48);
    }
    frame();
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
  const observer = new ResizeObserver(frame);
  observer.observe(el);
  function unload() {
    release(scene, ...(world?.templates ?? []));
    renderer.dispose();
  }
  const invalidate = () => {
    dirty = true;
  };
  const loaded = lift
    ? import("./downfall/world.js").then(({ downfallWorld }) =>
        downfallWorld(scene, layout, signal, invalidate)
      )
    : layout
      ? atlasWorld(scene, payload, layout, clock, signal, invalidate)
      : layered
        ? courtyard(scene, clock, signal, invalidate)
        : tabletop(scene, payload, unit, invalidate, signal);
  loaded
    .then((result) => {
      world = result;
      if (signal.aborted) {
        unload();
        return;
      }
      home();
      sync(snapshot, version);
      draw(performance.now());
      events.ready();
    })
    .catch((error) => {
      if (!signal.aborted) events.failure(error);
    });
  return {
    sync,
    begin,
    command,
    dispose() {
      stop.abort();
      observer.disconnect();
      cancelAnimationFrame(raf);
      clearTimeout(drag?.hold);
      unload();
      // Each BoardView owns its canvas. Retire this context immediately so
      // cycling previews cannot evict the GM's or the player's live board.
      if (!renderer.getContext().isContextLost()) renderer.forceContextLoss();
    }
  };
}
