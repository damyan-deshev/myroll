import { createPortal } from "react-dom";
import { atlasEntry, DOWNFALL, LAKE, downfallPieces } from "./catalog";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  Camera,
  Expand,
  GripVertical,
  Minus,
  Pause,
  Play,
  Plus,
  RotateCcw,
  RotateCw,
  Shrink,
  Undo2
} from "lucide-react";
import { ApiError } from "../../api";
import type { Landing, MapRenderPayload, SceneMapToken, TerrainResult } from "../../types";
import { renderTokensFromSceneTokens } from "../tokenProjection";
import { MapRenderer } from "../MapRenderer";
import type { Action, Board, View } from "./runtime.js";
import "./living.css";

type Move = { id: string; target: Landing };
type Edit = {
  version?: string;
  tokens: SceneMapToken[];
  submit(version: string, move?: Move): Promise<TerrainResult>;
  commit(result: TerrainResult): void;
  refresh(): void;
};
const sites = [
  "Проток",
  "Балон",
  "Камъни",
  "Фабрика",
  "Мост",
  "Двор",
  "Езеро",
  "Килии",
  "Арена",
  "Сергия",
  "Дворец",
  "Колиба",
  "Дърво",
  "Гъби",
  "Хижа",
  "Заговорници",
  "Кралска жаба",
  "Котел",
  "Кула"
];
type Props = {
  remote?: HTMLElement | null;
  payload: MapRenderPayload;
  edit?: Edit;
  reconnecting?: boolean;
  demo?: boolean;
};

export function LivingMap(props: Props) {
  const { payload } = props;
  return (
    <BoardView
      key={[payload.scene_map_id, payload.terrain, payload.asset_id, !!props.edit].join("/")}
      {...props}
    />
  );
}

function BoardView({ payload, edit, reconnecting, demo, remote }: Props) {
  const entry = atlasEntry(payload.terrain);
  const lake = entry?.id === LAKE;
  const downfall = entry?.id === DOWNFALL || lake;
  const [section, setSection] = useState("lake");
  const [roofs, setRoofs] = useState(lake);
  const [group, setGroup] = useState("");
  const layered = !!entry || payload.terrain === "obsidian-v1";
  const stage = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const board = useRef<Board | null>(null);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [view, setView] = useState<View>(layered ? "cine" : "scene");
  const [full, setFull] = useState(false);
  const [drift, setDrift] = useState(false);
  const [live, setLive] = useState(() => !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
  const [hint, setHint] = useState("");
  const [error, setError] = useState("");
  const [locations, setLocations] = useState<Record<string, string>>({});
  const [pending, setPending] = useState(false);
  const busy = useRef(false);
  const [undo, setUndo] = useState<(Move & { version: string }) | null>(null);
  async function submit(version: string, move?: Move, previous?: Landing | null) {
    if (!edit || busy.current || version !== edit.version) return;
    busy.current = true;
    setPending(true);
    setError("");
    try {
      const result = await edit.submit(version, move);
      const tokens = renderTokensFromSceneTokens(result.board.tokens);
      board.current?.sync({ ...payload, tokens }, result.board.version);
      edit.commit(result);
      setUndo(
        previous && move && result.board.version
          ? { id: move.id, target: previous, version: result.board.version }
          : null
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Ходът не беше записан.");
      edit.refresh();
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  const latest = useRef({ payload, edit, submit });
  latest.current = { payload, edit, submit };
  useEffect(() => {
    if (failed) return;
    let closed = false;
    const onFull = () => setFull(document.fullscreenElement === stage.current);
    const surface = stage.current!;
    let timer: number | undefined;
    const showControls = () => {
      surface.dataset.controls = "visible";
      window.clearTimeout(timer);
      timer = window.setTimeout(() => delete surface.dataset.controls, 2200);
    };
    if (!latest.current.edit) {
      surface.addEventListener("pointermove", showControls);
      surface.addEventListener("pointerdown", showControls);
    }
    document.addEventListener("fullscreenchange", onFull);
    const failure = (e: unknown) => {
      if (!closed) {
        console.error("MyRoll 3D", e);
        setFailed(true);
      }
    };
    const stop = new AbortController();
    const layout = entry
      ? fetch("/api/terrain/" + entry.id, { signal: stop.signal }).then((response) => {
          if (!response.ok) throw Error("Missing terrain " + entry.id);
          return response.json();
        })
      : undefined;
    void Promise.all([import("./runtime.js"), layout])
      .then(([{ createBoard }, geometry]) => {
        if (closed || !canvas.current) return;
        const { payload, edit } = latest.current;
        board.current = createBoard(
          canvas.current,
          payload,
          {
            editable: !!edit,
            demo,
            ready: () => setReady(true),
            section: setSection,
            framing: (view, roofs) => {
              setView(view);
              setRoofs(roofs);
              setDrift(false);
            },
            failure,
            hint: (text) => {
              if (text) setError("");
              setHint(text);
            },
            locations: setLocations,
            drop: (id, target, from, version) => latest.current.submit(version, { id, target }, from)
          },
          geometry
        );
        board.current.sync(payload, edit?.version);
      })
      .catch(failure);
    return () => {
      closed = true;
      stop.abort();
      board.current?.dispose();
      board.current = null;
      document.removeEventListener("fullscreenchange", onFull);
      surface.removeEventListener("pointermove", showControls);
      surface.removeEventListener("pointerdown", showControls);
      window.clearTimeout(timer);
    };
  }, [failed]);
  useLayoutEffect(() => {
    board.current?.sync(payload, edit?.version);
  }, [payload, edit?.version]);
  if (failed)
    return (
      <>
        {edit && <p role="alert">3D изгледът не се зареди. Провери WebGL 2 и файловете на картата.</p>}
        <MapRenderer payload={payload} reconnecting={reconnecting} renderMode={edit ? "gm" : "player"} />
      </>
    );
  const command = (action: Action) => board.current?.command(action);
  const views: [View, string][] = [
    ["cine", "Кино"],
    ["scene", "Маса"],
    ["plan", "Отгоре"]
  ];
  function visit(key: Action) {
    command(key);
    setView("cine");
    setDrift(false);
  }
  const shortcuts = lake ? (
    <>
      <button
        aria-pressed={section === "close"}
        onClick={() => visit(section === "close" ? "lake" : "close")}
      >
        {section === "close" ? "Виж Downfall" : "D4–D6"}
      </button>
      <select
        aria-label="Локация в Downfall"
        value={section}
        onChange={(e) => visit(e.currentTarget.value as Action)}
      >
        <option value="lake">Downfall</option>
        <option value="close">D4–D6</option>
        <option value="route">По простора</option>
        {sites.map((label, i) => (
          <option key={label} value={`D${i + 1}`}>
            D{i + 1}
            {edit || remote ? ` · ${label}` : ""}
          </option>
        ))}
      </select>
    </>
  ) : null;
  const playing = live ? "Пауза на атмосферата" : "Съживи сцената";
  return (
    <div ref={stage} className={`living-board ${edit ? "living-gm" : "living-player"}`} data-ready={ready}>
      <canvas
        ref={canvas}
        aria-label="3D карта"
        aria-description="Shift и влачене мести кадъра. Влачене по фона завърта картата."
        style={{ touchAction: "none" }}
      />
      {!ready && (
        <div
          role="status"
          className="living-cover"
          style={
            layered && !payload.fog?.enabled && !(downfall && !edit && !demo)
              ? {
                  backgroundImage: `linear-gradient(#080b12aa,#080b12bb), url(${entry?.image ?? "/terrain/obsidian-v1/preview.jpg"})`
                }
              : undefined
          }
        >
          Зареждане на терена…
        </div>
      )}
      {ready && (
        <>
          {remote &&
            createPortal(
              <div className="flow-actions flow-display-actions projection-actions">
                {shortcuts}
                {!lake &&
                  downfall &&
                  (["D4", "D5", "D6"] as const).map((key) => (
                    <button key={key} onClick={() => visit(key)}>
                      {key}
                    </button>
                  ))}
                <button aria-label="Завърти общия екран" onClick={() => command("flip")}>
                  180°
                </button>
                <button aria-label="Начален кадър на общия екран" onClick={() => command("home")}>
                  <RotateCcw size={14} />
                </button>
              </div>,
              remote
            )}
          <div className="living-bar" role="toolbar" aria-label="Камера">
            {views.map(
              ([key, title]) =>
                (layered || key !== "cine") && (
                  <button
                    key={key}
                    aria-pressed={key === view}
                    onClick={() => {
                      command(key);
                      setView(key);
                      setDrift(false);
                    }}
                  >
                    {title}
                  </button>
                )
            )}
            {downfall && (
              <>
                {!remote && shortcuts}
                {(!lake || section === "close") &&
                  (["D4", "D5", "D6"] as const).map((part) => (
                    <button
                      key={part}
                      onClick={() => {
                        command(part);
                        setView("cine");
                        setDrift(false);
                      }}
                    >
                      {part}
                    </button>
                  ))}
                <button
                  aria-pressed={roofs}
                  onClick={() => {
                    command("roofs");
                    setRoofs(!roofs);
                  }}
                >
                  Покриви
                </button>
              </>
            )}
            <button title="Завърти на 180°" aria-label="Завърти на 180°" onClick={() => command("flip")}>
              <RotateCw />
              180°
            </button>
            <button title="Отдалечи" aria-label="Отдалечи" onClick={() => command("out")}>
              <Minus />
            </button>
            <button title="Приближи" aria-label="Приближи" onClick={() => command("in")}>
              <Plus />
            </button>
            <button title="Начален изглед" aria-label="Начален изглед" onClick={() => command("home")}>
              <RotateCcw />
            </button>
            {layered && view === "cine" && (
              <button
                title="Плавно движение на камерата"
                aria-label="Плавно движение на камерата"
                aria-pressed={drift}
                onClick={() => {
                  command("drift");
                  setDrift(!drift);
                }}
              >
                <Camera />
              </button>
            )}
            {(layered || payload.tokens?.some((t) => t.miniature && t.miniature !== "chest")) && (
              <button
                title={playing}
                aria-label={playing}
                onClick={() => {
                  command("play");
                  setLive(!live);
                }}
              >
                {live ? <Pause /> : <Play />}
              </button>
            )}
            {document.fullscreenEnabled && (
              <button
                title="Цял екран"
                aria-label={full ? "Изход от цял екран" : "Цял екран"}
                onClick={() => (full ? document.exitFullscreen() : stage.current?.requestFullscreen())}
              >
                {full ? <Shrink /> : <Expand />}
              </button>
            )}
          </div>
          {edit && (
            <div className="living-controls">
              {(error || hint) && (
                <div className="living-hint" role={error ? "alert" : "status"}>
                  {error || hint}
                </div>
              )}
              <div className="living-roster">
                {downfall && (
                  <select
                    aria-label="Група фигурки"
                    value={group}
                    onChange={(e) => {
                      setGroup(e.currentTarget.value);
                      e.currentTarget.parentElement?.scrollTo({ left: 0 });
                    }}
                  >
                    <option value="">Всички · {edit.tokens.length}</option>
                    <option value="ickrind ember">D4 · Фабрика</option>
                    <option value="clapperclaw old-king">D5 · Мост</option>
                    <option value="gullop snoodle knight courtier harpist">D6 · Двор</option>
                    {lake &&
                      sites.map(
                        (title, i) =>
                          ![4, 5, 6].includes(i + 1) && (
                            <option key={title} value={`D${i + 1} ·`}>
                              D{i + 1} · {title}
                            </option>
                          )
                      )}
                    <option value="party">Други фигурки</option>
                  </select>
                )}
                {edit.tokens
                  .filter(
                    (t) =>
                      !group ||
                      (group.startsWith("D")
                        ? t.name.startsWith(group)
                        : group === "party"
                          ? !Object.hasOwn(downfallPieces, t.miniature ?? "")
                          : (!lake || !/^D\d+ ·/.test(t.name)) &&
                            group.split(" ").includes(t.miniature ?? ""))
                  )
                  .map((t) => (
                    <button
                      key={t.id}
                      data-piece={t.miniature ?? "marker"}
                      disabled={pending || !edit.version}
                      onPointerDown={(e) => board.current?.begin(t.id, e.nativeEvent)}
                      title="Влачи до желаното поле"
                    >
                      <GripVertical color={t.color} />
                      <span>
                        {t.name}
                        {t.visibility === "gm_only"
                          ? " · GM"
                          : t.visibility === "hidden_until_revealed"
                            ? " · Мъгла"
                            : ""}
                        {locations[t.id] && <small>{locations[t.id]}</small>}
                      </span>
                    </button>
                  ))}
                {layered && edit.version && edit.tokens.length === 0 && (
                  <button
                    className="living-add"
                    disabled={pending}
                    onClick={() => void submit(edit.version!)}
                  >
                    <Plus />
                    {lake
                      ? "Подреди 89 фигурки"
                      : downfall
                        ? "Подреди 33 видими фигурки"
                        : "Добави 4 видими фигури"}
                  </button>
                )}
                {undo && undo.version === edit.version && (
                  <button
                    disabled={pending}
                    title="Върни последния ход"
                    aria-label="Върни последния ход"
                    onClick={() => void submit(undo.version, undo)}
                  >
                    <Undo2 />
                  </button>
                )}
              </div>
            </div>
          )}
        </>
      )}
      {reconnecting && <div className="player-reconnecting">Reconnecting</div>}
    </div>
  );
}
