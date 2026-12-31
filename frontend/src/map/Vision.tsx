import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, X, Plus, Minus, RotateCcw } from "lucide-react";
import { api, ApiError } from "../api";
import type { Landing, MapRenderPayload, SceneMapToken, PlayerDisplayState } from "../types";

import {
  decodeField,
  type Draft,
  type Look,
  type Panel,
  type Preview,
  type Senses,
  type SheetSense,
  type Source,
  type VisionEditor
} from "./sight";
import "./vision.css";

type Props = {
  payload: MapRenderPayload;
  tokens: SceneMapToken[];
  revision?: string;
  figureName: (t: SceneMapToken) => string;
  view: string;
  apply: (state: PlayerDisplayState | null) => void;
};
export type VisionHandle = { aim: (id: string, target: Landing | null) => void };
type Point = { x: number; y: number };
const modes = { manual: "Ръчно", party: "Група", single: "Един герой" };
const lights = { day: "Светло", dim: "Полумрак", dark: "Тъмнина" };
const effects = {
  light: "Светлина",
  dim: "Полумрак",
  dark: "Тъмнина",
  magic: "Магически мрак",
  fog: "Гъста мъгла",
  hide: "Скрий",
  reveal: "Разкрий"
};
const tools = {
  inspect: "Избор",
  wall: "Стена",
  door: "Врата",
  window: "Прозорец",
  ...effects,
  erase: "Изтрий"
};
type Tool = keyof typeof tools;
function preset(kind: Source["kind"]): Source {
  return {
    kind,
    radius: kind === "light" ? 20 : kind === "fog" ? 20 : 15,
    fringe: kind === "light" ? 20 : 0,
    blocks_sight: true,
    blocks_light: true,
    magical: false
  };
}
function feedback(e: unknown) {
  return e instanceof ApiError && e.code !== "http_error"
    ? e.message
    : "Промяната не е записана. Провери стойностите и връзката.";
}

function usePreview(id: string, draft?: Draft, look?: Look) {
  const [result, set] = useState<Preview>();
  const [error, warn] = useState("");
  useEffect(() => {
    warn("");
    if (look) set(undefined);
    if ((!draft && !look) || draft?.config.mode === "manual") {
      set(undefined);
      return;
    }
    const ac = new AbortController();
    const t = setTimeout(
      () =>
        void api
          .look(id, ac.signal, draft, look)
          .then((p) => {
            if (!ac.signal.aborted) set(p ?? undefined);
          })
          .catch((e) => {
            if (!ac.signal.aborted) {
              warn(feedback(e));
              set(undefined);
            }
          }),
      look ? 68 : 140
    );
    return () => {
      clearTimeout(t);
      ac.abort();
    };
  }, [id, draft, look]);
  return { result, error };
}

// One pixel per grid cell. Keep a faint reference behind the private mask.
function Plan({ map, result, layer = 0 }: { map: MapRenderPayload; result?: Preview; layer?: number }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const s = result?.field;
  useEffect(() => {
    if (!s || !ref.current) return;
    const data = decodeField(s, map.width, map.height);
    const ctx = ref.current.getContext("2d")!;
    const colors = ["#020810bf", "#66849499", "#2e4959cc", "#adbdc068", "#141c3266", "#00000000"];
    ctx.clearRect(0, 0, s.cols, s.rows);
    for (let i = 0; i < s.cols * s.rows; i++) {
      ctx.fillStyle = colors[data[(i + s.cols * s.rows * layer) * 2] ?? 0];
      ctx.fillRect(i % s.cols, Math.floor(i / s.cols), 1, 1);
    }
  }, [s, map.width, map.height, layer]);
  return (
    <>
      <img src={map.asset_url} alt="" draggable={false} />
      {s && (
        <canvas
          ref={ref}
          width={s.cols}
          height={s.rows}
          style={{
            width: (100 * s.cols * s.size) / map.width + "%",
            height: (100 * s.rows * s.size) / map.height + "%",
            left: (100 * s.left) / map.width + "%",
            top: (100 * s.top) / map.height + "%"
          }}
        />
      )}
    </>
  );
}

export const Vision = forwardRef<VisionHandle, Props>(function Vision(props, ref) {
  const { payload: p, view, revision } = props;
  const id = p.scene_map_id,
    g = p.grid;
  const key = ["vision", id, revision, view, p.fog?.revision, g.size_px, g.offset_x, g.offset_y];
  const client = useQueryClient();
  const q = useQuery({ queryKey: key, queryFn: () => api.vision(id), retry: false });
  const [editor, open] = useState<VisionEditor>();
  const [look, aim] = useState<Look>();
  const { result } = usePreview(id, undefined, look);
  useImperativeHandle(
    ref,
    () => ({
      aim(token_id, target) {
        if (!target || !q.data || q.data.config.mode === "manual") {
          aim(undefined);
          return;
        }
        const grid = q.data.grid;
        const same = (a: number, b: number, o: number) =>
          Math.floor((a - o) / grid.size) === Math.floor((b - o) / grid.size);
        aim((old) =>
          old &&
          old.token_id === token_id &&
          ("cell" in old && "cell" in target
            ? old.cell === target.cell
            : "x" in old &&
              "x" in target &&
              same(old.x, target.x, grid.left) &&
              same(old.y, target.y, grid.top))
            ? old
            : { token_id, ...target }
        );
      }
    }),
    [q.data]
  );
  const cfg = q.data?.config;
  return (
    <div className="vision-row">
      <button
        type="button"
        onClick={() => {
          void q.refetch().then((r) => {
            if (r.isSuccess) open(r.data);
          });
        }}
      >
        <Eye size={16} /> Зрение и светлина
      </button>
      <span>
        {cfg
          ? modes[cfg.mode] + (cfg.mode === "manual" ? "" : " · " + lights[cfg.ambient])
          : q.isError
            ? "Опитай отново"
            : "…"}
      </span>
      {editor &&
        createPortal(
          <Editor
            {...props}
            editor={editor}
            close={(next) => {
              if (next) client.setQueryData(key, next);
              else void q.refetch();
              open(undefined);
            }}
          />,
          document.body
        )}
      {look &&
        result &&
        createPortal(
          <div className="vision-peek">
            <div style={{ aspectRatio: p.width + "/" + p.height }}>
              <Plan map={p} result={result} layer={result.target?.layer} />
              {result.target && (
                <i
                  style={{
                    left: (result.target.x * 100) / p.width + "%",
                    top: (result.target.y * 100) / p.height + "%"
                  }}
                />
              )}
            </div>
            Ако пуснеш тук · {result.current.length} видими
          </div>,
          document.fullscreenElement ?? document.body
        )}
    </div>
  );
});

function Value({
  label,
  n,
  on,
  min = 0,
  max = 5000
}: {
  label: string;
  n: number;
  on: (v: number) => void;
  min?: number;
  max?: number;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        min={min}
        max={max}
        step="any"
        value={n || ""}
        placeholder="0"
        onChange={(e) => on(Number(e.target.value))}
        onBlur={() => on(Math.max(min, Math.min(n, max)))}
      />
    </label>
  );
}
function SourceControls({ s, change }: { s: Source; change: (s: Source) => void }) {
  return (
    <div className="vision-fields">
      <Value
        label={s.kind === "light" ? "Ярко · фута" : "Радиус · фута"}
        n={s.radius}
        min={1}
        on={(radius) => change({ ...s, radius })}
      />
      {s.kind === "light" && (
        <>
          <Value label="Още в полумрак" n={s.fringe} on={(fringe) => change({ ...s, fringe })} />
          <label>
            <input
              type="checkbox"
              checked={s.magical}
              onChange={() => change({ ...s, magical: !s.magical })}
            />
            Магическа светлина
          </label>
        </>
      )}
      {s.kind === "magic" && (
        <>
          <label>
            <input
              type="checkbox"
              checked={s.blocks_light}
              onChange={() => change({ ...s, blocks_light: !s.blocks_light })}
            />
            Спира обикновена светлина
          </label>
          <label>
            <input
              type="checkbox"
              checked={s.blocks_sight}
              onChange={() => change({ ...s, blocks_sight: !s.blocks_sight })}
            />
            Блокира погледа и тъмнозрението
          </label>
        </>
      )}
    </div>
  );
}

function Editor({
  editor,
  payload: map,
  close,
  figureName,
  tokens,
  apply
}: Props & { editor: VisionEditor; close: (next?: VisionEditor) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [draft, set] = useState<Draft>(() => ({
    version: editor.version,
    config: editor.config,
    actors: editor.actors
  }));
  const c = draft.config,
    g = editor.grid,
    { width: w, height: h } = map;
  const cfg = (diff: Partial<typeof c>) => set({ ...draft, config: { ...c, ...diff } });
  const [error, warn] = useState(""),
    [busy, saving] = useState(false);
  const [tool, choose] = useState<Tool>("inspect"),
    [effect, change] = useState(preset("light"));
  const [layer, level] = useState(0),
    [start, mark] = useState<Point>(),
    [zoom, scale] = useState(1);
  const [base, setBase] = useState(0),
    [tall, setTall] = useState(200);
  const people = tokens.filter((t) => draft.actors[t.id] && t.visibility !== "gm_only");
  const [id, pick] = useState(
    () =>
      people.find((t) => t.id === c.focus)?.id ??
      people.find((t) => draft.actors[t.id].shares)?.id ??
      people[0]?.id ??
      ""
  );
  const s = draft.actors[id];
  const character = editor.characters?.[id];
  const sheet = editor.sheets?.[id];
  const [lines, showLines] = useState(true);
  function select(id: string) {
    pick(id);
    if (c.mode === "single") cfg({ focus: id });
  }
  function sense(diff: Partial<Senses>, reset?: SheetSense) {
    const actors = { ...draft.actors };
    const inherit = { ...draft.inherit };
    for (const other of Object.keys(actors)) {
      if (other !== id && (!character || editor.characters[other] !== character)) continue;
      actors[other] = { ...s, ...diff };
      if (!sheet) continue;
      const keys = new Set(inherit[other]);
      for (const key of Object.keys(diff) as SheetSense[]) {
        if (key === reset) keys.add(key);
        else if (diff[key] !== s[key]) keys.delete(key);
      }
      inherit[other] = [...keys];
    }
    set({ ...draft, actors, inherit });
  }
  function restore(k: SheetSense, label: string) {
    if (!sheet) return null;
    const value = sheet.values[k] ?? (k === "blind" ? false : 0);
    const changed = s[k] !== value || (sheet.overrides.includes(k) && !draft.inherit?.[id]?.includes(k));
    if (!changed) return null;
    const title = "Върни от листа · " + label;
    return (
      <button
        type="button"
        className="vision-restore"
        aria-label={title}
        title={title}
        onClick={() => sense({ [k]: value }, k)}
      >
        <RotateCcw size={12} /> По листа · {typeof value === "boolean" ? (value ? "да" : "не") : value}
      </button>
    );
  }
  const { result, error: previewError } = usePreview(map.scene_map_id, draft);
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);
  async function save() {
    if (busy) return;
    saving(true);
    warn("");
    try {
      const r = await api.saveVision(map.scene_map_id, draft);
      apply(r.player_display);
      close(r.editor);
    } catch (e) {
      warn(feedback(e));
      saving(false);
    }
  }
  const structural = tool === "wall" || tool === "door" || tool === "window";
  const feet = editor.kind === "table-v1" ? c.feet : g.feet;
  function place(p: Point) {
    if (tool === "inspect" || tool === "erase") return;
    if (tool === "wall" || tool === "door" || tool === "window") {
      const snap = (x: number, offset: number, end: number) =>
        Math.min(end, Math.max(0, Math.round((x - offset) / g.size) * g.size + offset));
      const q = { x: snap(p.x, g.left, w), y: snap(p.y, g.top, h) };
      if (!start) {
        mark(q);
        return;
      }
      if (start.x === q.x && start.y === q.y) {
        mark(undefined);
        return;
      }
      cfg({
        walls: [
          ...c.walls,
          {
            ...start,
            key: "gm-" + crypto.randomUUID(),
            kind: tool,
            end_x: q.x,
            end_y: q.y,
            base,
            height: tall
          }
        ]
      });
      mark(undefined);
    } else {
      const field = result?.field;
      if (layer > 0 && field) {
        const index = Math.floor((p.y - g.top) / g.size) * g.cols + Math.floor((p.x - g.left) / g.size);
        if (!decodeField(field, w, h)[2 * (index + layer * g.rows * g.cols) + 1]) {
          warn("Няма опора на избраната височина. Избери друго поле или опора.");
          return;
        }
      }
      warn("");
      cfg({ zones: [...c.zones, { ...effect, ...p, layer }] });
    }
  }
  const opened = new Set(c.opened);
  const removed = new Set(c.removed);
  const converted = new Set(c.converted);
  const inferred = (p: Panel) => p.key.startsWith("art:");
  const convertible = (p: Panel) => inferred(p) || p.key.startsWith("mesh:");
  const automatic = (p: Panel) => convertible(p) || p.key.startsWith("solid:");
  const known = new Set(editor.edges.filter(automatic).map((e) => e.key));
  const edits = [...removed, ...converted].filter((key) => known.has(key));
  const presetEdges = editor.edges.filter(
    (e) => !removed.has(e.key) && (c.tracing !== false || !inferred(e))
  );
  const edges: Panel[] = [
    ...presetEdges.map(
      (e): Panel => ({
        ...e,
        kind: converted.has(e.key) ? "door" : e.kind,
        x: g.left + e.x * g.size,
        y: g.top + e.y * g.size,
        end_x: g.left + e.end_x * g.size,
        end_y: g.top + e.end_y * g.size
      })
    ),
    ...c.walls
  ];
  function wall(e: Panel, original: boolean) {
    if (tool === "door" && original && convertible(e)) {
      if (converted.has(e.key)) converted.delete(e.key);
      else converted.add(e.key);
      opened.delete(e.key);
      cfg({ converted: [...converted], opened: [...opened] });
    } else if (tool === "erase") {
      opened.delete(e.key);
      converted.delete(e.key);
      if (original) removed.add(e.key);
      cfg({
        walls: c.walls.filter((a) => a.key !== e.key),
        opened: [...opened],
        removed: [...removed],
        converted: [...converted]
      });
    } else if (tool === "inspect" && e.kind === "door") {
      if (opened.has(e.key)) opened.delete(e.key);
      else opened.add(e.key);
      cfg({ opened: [...opened] });
    }
  }
  const depth = result?.field.depth ?? 1;
  const viewers = people.filter((t) => (c.mode === "single" ? t.id === c.focus : draft.actors[t.id].shares));
  const auto = c.mode !== "manual";
  return (
    <dialog
      ref={dialog}
      aria-label="Зрение и светлина"
      className="vision-editor"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <header>
        <strong>
          <Eye size={18} /> Зрение и светлина
        </strong>
        <div>
          {(Object.keys(modes) as (keyof typeof modes)[]).map((mode) => (
            <button
              type="button"
              key={mode}
              aria-pressed={mode === c.mode}
              onClick={() => cfg({ mode, focus: mode === "single" ? id : c.focus })}
            >
              {modes[mode]}
            </button>
          ))}
        </div>
        <button type="button" disabled={busy} onClick={() => close()} aria-label="Отказ">
          <X size={17} />
        </button>
      </header>
      <div className="vision-work">
        <section>
          <div className="vision-tools">
            <select
              aria-label="Инструмент"
              value={tool}
              onChange={(e) => {
                const t = e.target.value as Tool;
                choose(t);
                if (["erase", "wall", "door", "window"].includes(t)) showLines(true);
                mark(undefined);
                if (t in effects) change(preset(t as Source["kind"]));
              }}
            >
              {Object.entries(tools).map(([v, k]) => (
                <option key={v} value={v}>
                  {k}
                </option>
              ))}
            </select>
            {depth > 1 && (
              <select aria-label="Опора" value={layer} onChange={(e) => level(+e.target.value)}>
                {Array.from({ length: depth }, (_, i) => (
                  <option key={i} value={i}>
                    Опора {i + 1}
                  </option>
                ))}
              </select>
            )}
            <span>{feet} фута / поле</span>
            {!!edges.length && (
              <label title="Линиите се виждат само в този преглед">
                <input type="checkbox" checked={lines} onChange={() => showLines(!lines)} />
                Покажи линиите
              </label>
            )}
            <button aria-label="Намали плана" onClick={() => scale(Math.max(1, zoom - 1))}>
              <Minus size={15} />
            </button>
            <button aria-label="Увеличи плана" onClick={() => scale(Math.min(6, zoom + 1))}>
              <Plus size={15} />
            </button>
          </div>
          <div className="vision-scroll">
            <div className="vision-sheet" style={{ width: zoom * 100 + "%", height: zoom * 100 + "%" }}>
              <div style={{ aspectRatio: w + "/" + h, width: "min(100cqw," + (100 * w) / h + "cqh)" }}>
                <Plan map={map} layer={layer} result={result} />
                <svg
                  viewBox={"0 0 " + w + " " + h}
                  onClick={(e) => {
                    const b = e.currentTarget.getBoundingClientRect();
                    place({
                      x: ((e.clientX - b.left) * w) / b.width,
                      y: ((e.clientY - b.top) * h) / b.height
                    });
                  }}
                >
                  <defs>
                    <pattern
                      id="vision-squares"
                      patternUnits="userSpaceOnUse"
                      x={g.left}
                      y={g.top}
                      width={g.size}
                      height={g.size}
                    >
                      <path
                        d={"M 0 " + g.size + " V 0 H " + g.size}
                        fill="none"
                        stroke="#fff5"
                        strokeWidth={g.size * 0.035}
                      />
                    </pattern>
                  </defs>
                  <rect width={w} height={h} fill="url(#vision-squares)" />
                  {c.zones.map((z, i) => (
                    <g
                      key={i}
                      pointerEvents={tool === "erase" ? "all" : "none"}
                      onClick={(e) => {
                        e.stopPropagation();
                        cfg({ zones: c.zones.filter((a) => a !== z) });
                      }}
                    >
                      <circle
                        cx={z.x}
                        cy={z.y}
                        r={((z.radius + z.fringe) * g.size) / feet}
                        strokeDasharray={g.size * 0.18}
                        stroke="#fff9"
                        strokeWidth={g.size * 0.053}
                        fill="none"
                      />
                      <circle
                        cx={z.x}
                        cy={z.y}
                        r={g.size * 0.24}
                        fill={z.kind === "light" ? "#ffd079" : "#c087ff"}
                      />
                      <title>
                        {effects[z.kind]} · {z.radius}
                      </title>
                    </g>
                  ))}
                  {lines &&
                    edges.map((e, i) => {
                      const original = i < presetEdges.length;
                      const generated = original && automatic(e);
                      const door = e.kind === "door",
                        open = opened.has(e.key);
                      return (
                        <g
                          key={i}
                          data-origin={
                            generated ? (inferred(e) ? "art" : "model") : original ? "plan" : "manual"
                          }
                          pointerEvents={
                            (tool === "inspect" && door) ||
                            (tool === "erase" && (!original || generated)) ||
                            (tool === "door" && !start && generated && convertible(e))
                              ? "stroke"
                              : "none"
                          }
                          style={{ cursor: "pointer" }}
                          onClick={(ev) => {
                            ev.stopPropagation();
                            wall(e, original);
                          }}
                        >
                          <title>{door ? (open ? "Затвори врата" : "Отвори врата") : tools[e.kind]}</title>
                          <line
                            x1={e.x}
                            y1={e.y}
                            x2={e.end_x}
                            y2={e.end_y}
                            stroke="transparent"
                            strokeWidth={g.size * (door || !generated ? 0.76 : 0.35)}
                          />
                          <line
                            x1={e.x}
                            y1={e.y}
                            x2={e.end_x}
                            y2={e.end_y}
                            stroke={
                              door
                                ? open
                                  ? "#62ffcb"
                                  : "#ff9348"
                                : e.kind === "window"
                                  ? "#86dbff"
                                  : generated
                                    ? inferred(e)
                                      ? "#ffd078"
                                      : "#8ce2d9"
                                    : "#fff7dd"
                            }
                            strokeOpacity={generated && !door ? 0.85 : 1}
                            strokeWidth={g.size * (door ? 0.25 : generated ? 0.055 : 0.085)}
                            strokeDasharray={open ? g.size * 0.18 : undefined}
                          />
                        </g>
                      );
                    })}
                  {people.map((t) => (
                    <circle
                      key={t.id}
                      cx={t.x}
                      cy={t.y}
                      r={g.size * (id === t.id ? 0.42 : 0.29)}
                      fill={viewers.some((a) => a.id === t.id) ? "#47ecbe" : "#374859"}
                      stroke={id === t.id ? "#ffcd72" : result?.current.includes(t.id) ? "#fff" : "#889493"}
                      strokeWidth={g.size * 0.082}
                      pointerEvents={tool === "inspect" ? "all" : "none"}
                      style={{ cursor: "pointer" }}
                      onClick={(e) => {
                        e.stopPropagation();
                        select(t.id);
                      }}
                    >
                      <title>{figureName(t)}</title>
                    </circle>
                  ))}
                  {start && <circle cx={start.x} cy={start.y} r={g.size * 0.18} fill="orange" />}
                </svg>
              </div>
            </div>
          </div>
          <small>
            {structural
              ? start
                ? "Посочи края."
                : tool === "door" && presetEdges.some(convertible)
                  ? "Натисни готова линия за врата или посочи два края на мрежата."
                  : "Посочи два края върху мрежата."
              : tool === "inspect"
                ? "Избери фигурка или натисни врата. Оранжева е затворена, зелена е отворена."
                : tool === "erase"
                  ? "Натисни зона или преграда, за да я махнеш от тази сцена."
                  : "Натисни върху плана за център на зоната."}
          </small>
        </section>

        <aside>
          <div>
            <h3>Осветление</h3>
            <div className="vision-tools">
              {(Object.keys(lights) as (keyof typeof lights)[]).map((ambient) => (
                <button key={ambient} aria-pressed={c.ambient === ambient} onClick={() => cfg({ ambient })}>
                  {lights[ambient]}
                </button>
              ))}
            </div>
            <Value
              label="Предел на видимостта · фута"
              max={5000000}
              n={c.horizon}
              on={(horizon) => cfg({ horizon })}
            />
            {!c.horizon &&
              auto &&
              !edges.some((e) => e.kind === "wall" || (e.kind === "door" && !opened.has(e.key))) && (
                <small>Без зададени стени. За ограничен поглед задай разстояние или начертай прегради.</small>
              )}
            {editor.kind === "table-v1" && (
              <Value label="Фута в клетка" n={feet} min={1} max={500} on={(feet) => cfg({ feet })} />
            )}
            <label>
              <input
                type="checkbox"
                checked={c.memory}
                onChange={() => set({ ...draft, clear_memory: false, config: { ...c, memory: !c.memory } })}
              />
              Запомни изследваните места
            </label>
            {c.memory && (
              <label>
                <input
                  type="checkbox"
                  checked={draft.clear_memory ?? false}
                  onChange={() => set({ ...draft, clear_memory: !draft.clear_memory })}
                />
                Изчисти спомена при запис
              </label>
            )}
            {editor.veils.map(({ key, label, distance }) => (
              <label key={key}>
                <input
                  type="checkbox"
                  checked={!c.open_veils.includes(key)}
                  onChange={(e) =>
                    cfg({
                      open_veils: e.target.checked
                        ? c.open_veils.filter((k) => k !== key)
                        : [...c.open_veils, key]
                    })
                  }
                />
                {label} · {distance} фута
              </label>
            ))}
          </div>
          {!!known.size && (
            <div>
              <h3>Прегради от картата</h3>
              {editor.edges.some((e) => automatic(e) && !inferred(e)) && (
                <span className="vision-shared">
                  <span className="vision-key model" />
                  От модела
                </span>
              )}
              {editor.edges.some(inferred) && (
                <label>
                  <input
                    type="checkbox"
                    checked={c.tracing !== false}
                    onChange={() => cfg({ tracing: c.tracing === false })}
                  />
                  <span className="vision-key art" />
                  Стени от рисунката
                </label>
              )}
              {!!edits.length && (
                <button
                  type="button"
                  onClick={() =>
                    cfg({
                      removed: [...removed].filter((k) => !known.has(k)),
                      converted: [...converted].filter((k) => !known.has(k)),
                      opened: [...opened].filter((k) => !known.has(k))
                    })
                  }
                >
                  Възстанови преградите · {edits.length}
                </button>
              )}
            </div>
          )}
          {tool in effects && (
            <div>
              <h3>{tools[tool]}</h3>
              <SourceControls s={effect} change={change} />
            </div>
          )}
          {structural && (
            <div>
              <h3>{tools[tool]} · фута</h3>
              <div className="vision-fields">
                <Value label="Основа" n={base} min={-100} on={setBase} />
                <Value label="Височина" n={tall} min={1} on={setTall} />
              </div>
            </div>
          )}
          <div>
            <h3>Зрение на фигурка · фута</h3>
            {people.length ? (
              <select
                value={c.mode === "single" && !viewers.length ? "" : id}
                aria-label="Фигурка за зрение"
                onChange={(e) => select(e.target.value)}
              >
                {c.mode === "single" && !viewers.length && (
                  <option value="" disabled>
                    Избери наблюдател
                  </option>
                )}
                {people.map((t) => (
                  <option key={t.id} value={t.id}>
                    {draft.actors[t.id].shares ? "◉ " : ""}
                    {figureName(t)}
                  </option>
                ))}
              </select>
            ) : (
              <small>Постави видима фигурка на картата.</small>
            )}
            {s && (
              <>
                <span className="vision-shared">
                  {sheet
                    ? "Зрението следва листа на героя. Ръчните промени важат за всички сцени на кампанията."
                    : character
                      ? "Сетивата и носената светлина следват героя във всички сцени на кампанията."
                      : "Настройките остават с фигурката в кутийката. За да ги споделя с други фигурки, свържи я с персонаж в подробностите за жетона."}
                </span>
                {c.mode !== "single" && (
                  <label>
                    <input type="checkbox" checked={s.shares} onChange={() => sense({ shares: !s.shares })} />
                    Споделя зрение с групата
                  </label>
                )}
                <div className="vision-fields">
                  {(["dark", "devil", "true_sight", "blindsight"] as const).map((k, i) => {
                    const label = ["Тъмнозрение", "Дяволски взор", "Истинско зрение", "Сляпо зрение"][i];
                    return (
                      <div key={k}>
                        <Value label={label} n={s[k]} on={(v) => sense({ [k]: v })} />
                        {restore(k, label)}
                      </div>
                    );
                  })}
                </div>
                <label>
                  <input type="checkbox" checked={s.blind} onChange={() => sense({ blind: !s.blind })} />
                  Ослепяване
                </label>
                {restore("blind", "Ослепяване")}
                <h3>Носи със себе си</h3>
                <select
                  aria-label="Носен източник"
                  value={
                    s.source?.kind === "light" && s.source.radius === 30 && s.source.fringe === 30
                      ? "lantern"
                      : (s.source?.kind ?? "")
                  }
                  onChange={(e) => {
                    const k = e.target.value;
                    sense({
                      source:
                        k === "lantern"
                          ? { ...preset("light"), radius: 30, fringe: 30 }
                          : k
                            ? preset(k as Source["kind"])
                            : null
                    });
                  }}
                >
                  <option value="">Без източник</option>
                  <option value="light">Светлина · факла</option>
                  <option value="lantern">Фенер · 30 + 30</option>
                  <option value="magic">Магически мрак</option>
                  <option value="fog">Гъста мъгла</option>
                </select>
                {s.source && <SourceControls s={s.source} change={(source) => sense({ source })} />}
              </>
            )}
          </div>
          {map.fog?.enabled && auto && (
            <small>
              Ръчно покритите клетки остават скрити. „Разкрий всичко“ освобождава целия план за зрението.
            </small>
          )}
          {c.zones.length > 0 && (
            <div>
              <h3>Зони</h3>
              {c.zones.map((z, i) => (
                <button key={i} onClick={() => cfg({ zones: c.zones.filter((a) => a !== z) })}>
                  {effects[z.kind]} · {z.radius} фута ×
                </button>
              ))}
            </div>
          )}
        </aside>
      </div>
      <footer>
        <span role="status">
          {error ||
            previewError ||
            (auto
              ? viewers.length
                ? (editor.flat ? "2D" : "3D") +
                  " · Наблюдатели · " +
                  viewers.length +
                  "    Видими фигурки · " +
                  (result?.current.length ?? "…")
                : "Без наблюдател. Виждат се само ръчно отворените зони и спомените."
              : "Ръчно управление на мъглата")}
        </span>
        <button disabled={busy} onClick={() => close()}>
          Отказ
        </button>
        <button className="vision-save" disabled={busy} onClick={() => void save()}>
          {busy ? "Запис…" : "Приложи"}
        </button>
      </footer>
    </dialog>
  );
}
