const $ = (q) => document.querySelector(q);
const icons = {
  search: "M20.5 20.5 16 16M18 10.5a7.5 7.5 0 1 0-15 0 7.5 7.5 0 1 0 15 0Z",
  close: "m6 6 12 12M6 18 18 6",
  save: "M6 3h12a1 1 0 0 1 1 1v17l-7-5-7 5V4a1 1 0 0 1 1-1z",
  tune: "M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0",
  relief: "M2 19 10 4l5 9 3-5 4 11ZM7 10l3 2 3-2",
  falls: "M3 5h7q4 0 4 4v5M3 9h5q2 0 2 2v3M3 13h3v2M3 19q2 2 5 0t5 0 5 0l3-1M18 7v4m3-1v5",
  boss: "m3 6 5 5 4-7 4 7 5-5-2 11H5ZM6 21h12",
  crawl: "M3 21V10a9 9 0 0 1 18 0v11ZM8 21V11a4 4 0 0 1 8 0v10M3 13h5m8 0h5M12 2v5M5 6l4 2m10-2-4 2",
  all: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  layers: "m2 7 10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5",
  similar: "M8 3h13v13H8zM4 8H3v13h13v-1",
  home: "M3 11l9-8 9 8v10h-6v-7H9v7H3Z",
  plus: "M12 5v14M5 12h14",
  minus: "M5 12h14",
  pause: "M8 5v14M16 5v14",
  play: "M7 4v16l13-8Z",
  expand: "M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6",
  shrink: "M9 3v6H3m12-6v6h6M3 15h6v6m6 0v-6h6",
  next: "m9 5 7 7-7 7",
  prev: "m15 5-7 7 7 7",
  top: "M5 6h14m-14 12 7-7 7 7",
  cube: "m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10"
};
const icon = (k) =>
  '<svg class="' +
  k +
  '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' +
  icons[k] +
  '"/></svg>';
for (const el of document.querySelectorAll("i[data-icon]")) el.outerHTML = icon(el.dataset.icon);
const viewer = $("#viewer"),
  cards = $("#cards"),
  filter = $("#filters"),
  query = $("#query"),
  summary = $("#summary");
const saves = new Set();
try {
  for (const id of JSON.parse(localStorage.getItem("myroll.maps") || "[]")) saves.add(id);
} catch {}
const press = (el, on) => el.setAttribute("aria-pressed", String(on));
const txt = (sel, s) => ($(sel).textContent = s);
let items = [],
  matches = [],
  mode = "all",
  onlySaved = false,
  like = null,
  shown = 0;
const categories = { all: "Всички", relief: "Релеф", falls: "Водопади", boss: "Босове", crawl: "Подземия" };
const other = { theme: "", levels: "", outdoor: "", recent: false };
const stopwords = new Set(["за", "на", "и", "с", "в", "до", "над", "по"]);
const clean = (value) => value.toLowerCase().replace(/[-_.,/]+/g, " ");
function showSaved() {
  txt("#saved span", saves.size);
  press($("#saved"), onlySaved);
}
function toggle(m) {
  if (saves.has(m.id)) saves.delete(m.id);
  else saves.add(m.id);
  try {
    localStorage.setItem("myroll.maps", JSON.stringify([...saves]));
  } catch {}
  showSaved();
  const button = document.getElementById("save-" + m.id);
  if (button) press(button, saves.has(m.id));
  press($("#like"), saves.has(m.id));
  if (onlySaved && !viewer.open) list();
}
function natural(m) {
  return !!m.relief && !other.levels && (mode === "all" || mode === "relief" || mode === "falls");
}
function info(m, relief) {
  if (relief) return m.falls ? "Водопад" : m.landscape;
  return (m.boss ? "Бос · " : m.crawl ? "Подземие · " : "") + m.levels + " нива";
}
function more() {
  const fragment = document.createDocumentFragment();
  for (const m of matches.slice(shown, shown + 24)) {
    const card = document.createElement("article");
    card.className = "card";
    const low = natural(m),
      id = low ? m.relief : m.id;
    card.innerHTML =
      '<button class="open"><span class="art"><img width="480" height="300" loading="lazy" decoding="async" alt=""><span class="tag"></span><span class="orbit">' +
      icon("cube") +
      '3D</span></span><span class="copy"><em></em><strong></strong><span class="hint"></span></span></button><button class="book">' +
      icon("save") +
      '</button><footer><span></span><button class="similar">' +
      icon("similar") +
      "Подобни</button></footer>";
    const get = (q) => card.querySelector(q);
    get("img").src = "/previews/" + id + ".webp";
    get(".tag").innerHTML = icon(
      low ? (m.falls ? "falls" : "relief") : m.boss ? "boss" : m.crawl ? "crawl" : "layers"
    );
    get(".tag").append(low ? (m.falls ? "Водопад" : "Релеф") : info(m, false));
    get("em").textContent = m.group + (low ? " · Релеф" : "");
    get("strong").textContent = m.title;
    get(".hint").textContent = (!low && m.high) || m.about;
    get("footer span").textContent = m.grid + " полета";
    get(".open").onclick = () => openMap(m);
    const book = get(".book");
    book.id = "save-" + m.id;
    book.setAttribute("aria-label", "Запази " + m.title);
    press(book, saves.has(m.id));
    book.onclick = () => toggle(m);
    get(".similar").onclick = () => related(m);
    fragment.append(card);
    shown++;
  }
  cards.append(fragment);
  $("#more").hidden = shown >= matches.length;
}
const watcher = new IntersectionObserver(
  ([entry]) => {
    if (entry.isIntersecting && shown < matches.length) more();
  },
  { rootMargin: "600px" }
);
watcher.observe($("#more"));
function list() {
  showSaved();
  const terms = clean(query.value)
    .trim()
    .split(/\s+/)
    .filter((t) => t && !stopwords.has(t));
  const universe = like ? like.similar.map((i) => items[i]) : order;
  matches = universe.filter(
    (m) =>
      (mode === "all" || m[mode]) &&
      (!onlySaved || saves.has(m.id)) &&
      (!other.recent || m.new) &&
      (!other.theme || m.group === other.theme) &&
      (!other.levels || m.levels === +other.levels) &&
      (!other.outdoor || m.landscape === other.outdoor) &&
      terms.every((t) => m.search.includes(t))
  );
  const active = Object.values(other).filter(Boolean).length;
  press($("#filter"), !!active);
  $("#filter").innerHTML = icon("tune") + "Филтри" + (active ? " · " + active : "");
  for (const el of $("#categories").children) press(el, el.dataset.key === mode);
  $("#reset").hidden = !like && !active && !onlySaved && !query.value && mode === "all";
  summary.textContent =
    (like ? "Подобни на „" + like.title + "“ · " : "") +
    matches.length +
    (matches.length === 1 ? " карта" : " карти");
  cards.replaceChildren();
  shown = 0;
  if (!matches.length) {
    const p = document.createElement("p");
    p.textContent =
      onlySaved && !saves.size
        ? "Докосни отметката върху карта, за да я запазиш тук."
        : "Няма карти с тези филтри.";
    cards.append(p);
  }
  more();
}
function reset() {
  query.value = "";
  mode = "all";
  onlySaved = false;
  like = null;
  Object.assign(other, { theme: "", levels: "", outdoor: "", recent: false });
}
function related(m) {
  reset();
  like = m;
  list();
  window.scrollTo(0, 0);
}
let order = [];
function init(data) {
  items = data;
  const special = [
    "rise-waterfall-cliff-crossing-004-v1",
    "obsidian-v1",
    "rise-nebula-v1",
    "rise-arena-lair-006-v1",
    "rise-fey-clearing-001-v1",
    "rise-hoard-v1",
    "rise-forest-road-001-v1",
    "rise-waterfall-cliff-crossing-002-v1"
  ];
  for (const m of items)
    m.search = clean(
      [
        m.title,
        m.group,
        m.about,
        m.labels,
        m.grid,
        m.landscape,
        m.high,
        m.relief ? "релеф" : "",
        m.boss ? "бос boss" : "",
        m.crawl ? "подземие dungeon" : ""
      ].join(" ")
    );
  const priority = (m) => (special.includes(m.id) ? special.indexOf(m.id) : special.length + Number(!m.new));
  order = items.slice().sort((a, b) => priority(a) - priority(b));
  for (const [key, value] of Object.entries(categories)) {
    const btn = document.createElement("button");
    btn.dataset.key = key;
    btn.innerHTML = icon(key) + value;
    btn.onclick = () => {
      mode = key;
      like = null;
      if (key === "relief" || key === "falls") other.levels = "";
      list();
    };
    $("#categories").append(btn);
  }
  for (const [key, field] of [
    ["theme", "group"],
    ["levels", "levels"],
    ["outdoor", "landscape"]
  ]) {
    const values = [...new Set(items.map((m) => m[field]).filter(Boolean))].sort((a, b) =>
      String(a).localeCompare(String(b), "bg")
    );
    for (const v of values) $("#" + key).add(new Option(v + (field === "levels" ? " нива" : ""), String(v)));
  }
  $("#filter").onclick = () => {
    for (const [k, v] of Object.entries(other)) $("#" + k)[k === "recent" ? "checked" : "value"] = v;
    filter.returnValue = "";
    filter.showModal();
  };
  $("#clear").onclick = () => filter.querySelector("form").reset();
  filter.onclose = () => {
    if (filter.returnValue !== "apply") return;
    for (const k of Object.keys(other)) other[k] = $("#" + k)[k === "recent" ? "checked" : "value"];
    if (other.levels && ["relief", "falls"].includes(mode)) mode = "all";
    list();
  };
  $("#saved").onclick = () => {
    const show = !onlySaved;
    reset();
    onlySaved = show;
    list();
  };
  $("#reset").onclick = () => {
    reset();
    list();
  };
  query.oninput = () => {
    like = null;
    list();
  };
  $("#top").onclick = () => window.scrollTo(0, 0);
  addEventListener("scroll", () => ($("#top").hidden = window.scrollY < 900), { passive: true });
  const group = new URLSearchParams(location.search).get("show");
  if (Object.hasOwn(categories, group)) mode = group;
  list();
  readHash();
}

let current,
  view,
  scene,
  request,
  afterClose,
  overhead = false,
  paused = false;
const surface = $("#surface"),
  camera = $(".camera"),
  buttons = (cmd) => camera.querySelector('[data-cmd="' + cmd + '"]');
const validView = (m, v) => v === "2d" || v === "3d" || (v === "relief" && m.relief);
function openMap(m, v) {
  const path =
    location.pathname +
    location.search +
    "#" +
    m.id +
    "/" +
    (validView(m, v) ? v : natural(m) ? "relief" : "3d");
  if (viewer.open) history.replaceState(history.state, "", path);
  else history.pushState({ atlas: true }, "", path);
  readHash();
}
function readHash() {
  const [id, v] = location.hash.slice(1).split("/");
  const m = items.find((r) => r.id === id);
  if (!m) {
    if (viewer.open) {
      viewer.close();
      stop();
      expand(false);
      if (afterClose) afterClose();
      else if (onlySaved) list();
      afterClose = null;
    }
    return;
  }
  if (!matches.includes(m)) {
    reset();
    list();
  }
  current = m;
  view = validView(m, v) ? v : natural(m) ? "relief" : "3d";
  const group = $("#modes");
  group.replaceChildren();
  for (const [key, name] of [
    ["2d", "2D"],
    ["relief", "Релеф"],
    ["3d", "3D · " + m.levels + " нива"]
  ]) {
    if (!validView(m, key)) continue;
    const el = document.createElement("button");
    el.textContent = name;
    press(el, view === key);
    el.onclick = () => {
      if (view !== key) openMap(m, key);
    };
    group.append(el);
  }
  txt("#position", matches.indexOf(m) + 1 + " от " + matches.length);
  txt("#name", m.title);
  txt("#metadata", m.group + " · " + m.grid + " полета");
  txt("#about", (view === "3d" && m.high) || m.about);
  press($("#like"), saves.has(m.id));
  $("#prev").disabled = $("#next").disabled = matches.length <= 1;
  if (!viewer.open) viewer.showModal();
  render(m);
}
function close() {
  if (history.state?.atlas) {
    history.back();
    return;
  }
  history.replaceState(null, "", location.pathname + location.search);
  readHash();
}
function step(n) {
  if (!viewer.open || matches.length < 2) return;
  const i = (matches.indexOf(current) + n + matches.length) % matches.length;
  openMap(matches[i], view === "2d" ? "2d" : view === "3d" ? "3d" : undefined);
}
function expand(on) {
  viewer.classList.toggle("expanded", on);
  $("#expand").innerHTML = icon(on ? "shrink" : "expand");
  $("#expand").setAttribute("aria-label", on ? "Събери картата" : "Разгъни картата");
}
$("#expand").onclick = () => expand(!viewer.classList.contains("expanded"));
viewer.oncancel = (e) => {
  e.preventDefault();
  if (viewer.classList.contains("expanded")) expand(false);
  else close();
};
$("#close").onclick = close;
$("#like").onclick = () => toggle(current);
$("#prev").onclick = () => step(-1);
$("#next").onclick = () => step(1);
$("#find").onclick = () => {
  const m = current;
  afterClose = () => related(m);
  close();
};
addEventListener("popstate", readHash);
addEventListener("keydown", (e) => {
  if (viewer.open && e.key === "ArrowLeft") step(-1);
  if (viewer.open && e.key === "ArrowRight") step(1);
});
function stop() {
  request?.abort();
  request = null;
  scene?.dispose();
  scene = null;
  surface.replaceChildren();
  delete surface.dataset.ready;
}
function updateButtons() {
  press(buttons("plan"), overhead);
  const btn = buttons("play");
  btn.innerHTML = icon(paused ? "play" : "pause");
  btn.setAttribute("aria-label", paused ? "Съживи сцената" : "Пауза");
}
for (const button of camera.children) {
  button.onclick = () => {
    if (!scene) return;
    let cmd = button.dataset.cmd;
    if (cmd === "play") paused = !paused;
    if (cmd === "plan") {
      overhead = !overhead;
      if (!overhead) cmd = "cine";
    }
    if (cmd === "home") {
      cmd = "cine";
      overhead = false;
    }
    scene.command(cmd);
    updateButtons();
  };
}
function still(m, src, problem = "") {
  const img = new Image();
  img.alt = m.title;
  img.src = src;
  surface.replaceChildren(img);
  txt("#loading", problem);
  camera.hidden = true;
}
async function render(m) {
  stop();
  const kind = view === "relief" ? m.relief : m.id;
  const art = "/art/" + m.id + ".webp";
  const thumb = "/previews/" + kind + ".webp";
  if (view === "2d") {
    still(m, art);
    return;
  }
  still(m, thumb, "Зареждане на терена…");
  request = new AbortController();
  const { signal } = request;
  const fail = () => {
    if (signal.aborted) return;
    stop();
    still(m, thumb, "");
    txt("#about", "За въртене на картата отвори в браузър с WebGL 2.");
  };
  try {
    const [{ createBoard }, chunk] = await Promise.all([
      import("./board.js"),
      fetch("/layouts/" + m.chunk + ".bin", { signal }).then(async (res) => {
        if (!res.ok) throw Error("layout");
        return new Response(res.body.pipeThrough(new DecompressionStream("gzip"))).json();
      })
    ]);
    if (signal.aborted) return;
    const data = chunk[kind];
    const court = kind === "obsidian-v1";
    const { cols, rows, pxPerCell: u } = data.grid;
    const payload = { width: cols * u, height: rows * u, terrain: kind, asset_url: art };
    if (court)
      payload.tokens = Object.entries(data.positions).map(([miniature, index]) => {
        const c = data.cells[index];
        return {
          miniature,
          id: miniature,
          rotation: 0,
          style: { opacity: 1 },
          surface: c.on,
          x: (cols / 2 + c.x) * u,
          y: (rows / 2 - c.y) * u,
          width: u * 0.78,
          height: u * 0.78
        };
      });
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-label", "3D карта");
    surface.append(canvas);
    canvas.style.visibility = "hidden";
    overhead = false;
    paused = matchMedia("(prefers-reduced-motion: reduce)").matches;
    updateButtons();
    scene = createBoard(
      canvas,
      payload,
      {
        demo: true,
        editable: false,
        hint() {},
        locations() {},
        failure: fail,
        ready() {
          if (signal.aborted) return;
          camera.hidden = false;
          surface.querySelector("img")?.remove();
          canvas.style.visibility = "visible";
          txt("#loading", "");
          surface.dataset.ready = kind;
        }
      },
      court ? undefined : data
    );
  } catch {
    fail();
  }
}
fetch("/maps.json")
  .then((res) => res.json())
  .then(init)
  .catch(() => {
    summary.textContent = "Атласът не се зареди. Презареди страницата.";
  });
