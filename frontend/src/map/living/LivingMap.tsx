import { PackBar } from "./Adventure";
import { rooms, sites } from "./witchlight/guide";
import { word, figureName } from "./witchlight/words";
import { createPortal } from "react-dom";
import { isPack, atlasEntry, DOWNFALL, LAKE, HOUSE, downfallPieces, isJourney, journey } from "./catalog";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Camera, Expand, Minus, Pause, Play, Plus, RotateCcw, RotateCw, Shrink, Undo2 } from "lucide-react";
import { ApiError } from "../../api";
import type { Landing, MapRenderPayload, SceneMapToken, TerrainResult } from "../../types";
import { renderTokensFromSceneTokens } from "../tokenProjection";
import { MapRenderer } from "../MapRenderer";
import type { Action, Board, View } from "./runtime.js";
import "./living.css";
import { FigureCase, Portrait, type CaseControls } from "./FigureCase";
import { Journey } from "./witchlight/Journey";

type Move = { id: string; target: Landing };
const entries: Record<string, string> = {
  hatch: "D12 · Люк → B1",
  south: "D12 · Градина → B6",
  D4: "D4 · Северозапад → B1",
  D11: "D11 · Платове → B3",
  D13: "D13 · Изток → B6",
  D19: "D19 · Запад → B6",
  stairs: "Външни стълби · B4",
  west: "Работилница · B2",
  north: "Басейн · B1",
  guest: "Гостна · B8",
  study: "Кабинет · B10",
  yon: "Балкон Йон · B11",
  thither: "Балкон Титър · B11",
  cages: "Клетки · B14",
  dining: "Трапезария · B16",
  still: "Казан · B17",
  kitchen: "Кухня · B13",
  attic: "Балкон · B18",
  bedroom: "Спалня · B18",
  hoard: "Прозорец · B19"
};
const vignettes = {
  cistern: "Басейнът",
  specimens: "Масата в работилницата",
  eyes: "Стена от очи",
  tea: "Чаят",
  hooks: "Куките",
  bed: "Леглото",
  garden: "Градина · отблизо",
  mouths: "Зейналата уста",
  bronze: "Бронзовата жаба"
};
type Edit = {
  look?(id:string,target:Landing|null):void;
  campaignId?: string;
  tray?: CaseControls;
  visit?(key: string, spot: string): void;
  initialSection?: string;
  threshold?: string;
  setThreshold?(key: string): void;
  cross?(version: string, passage: string, tokenId?: string): Promise<void>;
  version?: string;
  tokens: SceneMapToken[];
  submit(version: string, move?: Move): Promise<TerrainResult>;
  commit(result: TerrainResult): void;
  refresh(): void;
};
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
      key={[payload.scene_map_id, payload.terrain, payload.asset_id, payload.decor?.join(","), !!props.edit].join("/")}
      {...props}
    />
  );
}

function BoardView({ payload, edit, reconnecting, demo, remote }: Props) {
  const entry = atlasEntry(payload.terrain);
  const packed=isPack(payload.terrain);
  const area = isJourney(entry?.id) ? entry.id.slice(6, -3) : "";
  const book = journey[area];
  const lake = entry?.id === LAKE;
  const house = entry?.id === HOUSE;
  const downfall = entry?.id === DOWNFALL || lake;
  const [section, setSection] = useState(house ? "F1" : "lake");
  const [canRoof,setCanRoof]=useState(false);
  const [shots,setShots]=useState<string[]>([]);
  const [roofs, setRoofs] = useState(lake);
  const [group, setGroup] = useState("");
  const layered = packed || !!entry || payload.terrain === "obsidian-v1";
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
  async function cross(key: string, version?: string, id?: string) {
    if (!edit?.cross || busy.current || !version || version !== edit.version) return;
    busy.current = true;
    setPending(true);
    setError("");
    setHint("");
    try {
      const piece = edit.tokens.find((t) => t.id === id);
      await edit.cross(version, key, id);
      if (piece) {
        setUndo(null);
        setHint(figureName(piece) + " → " + (house ? "Даунфол · D12" : entries[key]));
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Преминаването не беше записано.");
      edit.refresh();
    } finally {
      busy.current = false;
      setPending(false);
    }
  }
  const latest = useRef({ payload, edit, submit, cross });
  latest.current = { payload, edit, submit, cross };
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
    const layout = entry || packed
      ? fetch(packed ? "/api/boards/"+payload.terrain+(latest.current.edit?"":"?audience=true"):"/api/terrain/" + entry!.id, { signal: stop.signal }).then((response) => {
          if (!response.ok) throw Error("Missing terrain " + payload.terrain);
          return response.json();
        })
      : undefined;
    void Promise.all([import("./runtime.js"), layout])
      .then(([{ createBoard }, geometry]) => {
        if (closed || !canvas.current) return;
        const { payload, edit } = latest.current;
        if (packed) setShots(geometry.realm.points.map((p:{id:string})=>p.id));
        setCanRoof(Object.values(geometry?.pack?.effects?.layers??{}).includes("roof"));
        board.current = createBoard(
          canvas.current,
          payload,
          {
            editable: !!edit,
            look:(id,target)=>latest.current.edit?.look?.(id,target),
            initialSection: edit?.initialSection as Action | undefined,
            transfer: (id, version, target) => {
              const editor = latest.current.edit;
              if (!editor?.tray || editor.version !== version || busy.current) return;
              const t = (target ? editor.tray.items : editor.tray.table).find((p) => p.id === id);
              if (t) {
                setUndo(null);
                editor.tray.transfer(t, target);
              }
            },
            passage: (id, key, version) => void latest.current.cross(key, version, id),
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
  useEffect(()=>{
    if(ready&&packed&&edit?.initialSection) board.current?.command(edit.initialSection as Action);
  },[edit?.initialSection,ready,packed]);
  if (failed && (packed||payload.fog?.sight))
    return <div className="map-unavailable" role="alert">3D изгледът е недостъпен. Покажи плана от екрана на водещия.</div>;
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
    if (lake && edit && ["D4", "D11", "D13", "D19"].includes(key)) edit.setThreshold?.(key);
    command(key);
    setView("cine");
    setDrift(false);
  }
  const shortcuts =
    book && (edit || remote || demo) ? (
      <select aria-label="Място в картата" value={section} onChange={(e) => visit(e.target.value as Action)}>
        <option value="spot-all">{book.title} · Общо</option>
        {book.places.map(([id, label]) => (
          <option key={id} value={"spot-" + id}>
            {id} · {label}
          </option>
        ))}
      </select>
    ) : house ? (
      <>
        <select
          aria-label="Колибата на Бавлорна"
          value={section}
          onChange={(e) => visit(e.currentTarget.value as Action)}
        >
          <option value="south">{edit || remote || demo ? "Градината пред колибата" : "Вход"}</option>
          {[1, 2, 3].map((n) => (
            <optgroup key={n} label={"Етаж " + n}>
              <option value={"F" + n}>Етаж {n}</option>
              {rooms.map(
                (name, i) =>
                  (i < 6 ? 1 : i < 17 ? 2 : 3) === n && (
                    <option key={i} value={"B" + (i + 1)}>
                      B{i + 1}
                      {edit || remote ? " · " + name : ""}
                    </option>
                  )
              )}
            </optgroup>
          ))}
          {(edit || remote || demo) && (
            <optgroup label="Близък кадър">
              {Object.entries(vignettes).map(([k, t]) => (
                <option key={k} value={k}>
                  {t}
                </option>
              ))}
            </optgroup>
          )}
        </select>
      </>
    ) : lake ? (
      <>
        <button
          aria-pressed={section === "close"}
          onClick={() => visit(section === "close" ? "lake" : "close")}
        >
          {section === "close" ? "Виж Даунфол" : "D4–D6"}
        </button>
        <select
          aria-label="Локация в Даунфол"
          value={section}
          onChange={(e) => visit(e.currentTarget.value as Action)}
        >
          <option value="lake">Даунфол</option>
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
            layered && !packed && !payload.fog?.enabled && !((downfall || house || book) && !edit && !demo)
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
                {packed && <select aria-label="Кадър на общия екран" value={section} onChange={event=>visit(event.target.value as Action)}>
                  <option value="spot-all">Общо</option>
                  {shots.map(id=><option key={id} value={"spot-"+id}>{id}</option>)}
                </select>}
                {packed && canRoof && <button aria-pressed={roofs} onClick={()=>command("roofs")}>Покриви</button>}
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
            {(book || house) && !remote && shortcuts}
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
              {packed && edit.campaignId && edit.visit && <PackBar campaign={edit.campaignId} area={payload.terrain!.slice(70)} section={section} go={edit.visit}
                visit={shot=>visit(`spot-${shot}`)} roof={canRoof?()=>command("roofs"):undefined}
                cross={passage=>{if(edit.version)void edit.cross?.(edit.version,passage)}}/>}
              {(book || lake || house) && edit.visit && edit.campaignId && (
                <Journey
                  key={edit.campaignId + entry?.id}
                  area={area || (lake ? "lake" : "house")}
                  campaignId={edit.campaignId}
                  section={section}
                  disabled={pending || !edit.version}
                  go={edit.visit}
                />
              )}
              {(lake || house) && edit.cross && (
                <div className="house-access">
                  {house &&
                    [1, 2, 3].map((n) => (
                      <button
                        key={n}
                        title={"Етаж " + n}
                        aria-label={"Етаж " + n}
                        aria-pressed={section === "F" + n}
                        data-threshold={"F" + n}
                        onClick={() => visit(`F${n}`)}
                      >
                        {["I", "II", "III"][n - 1]}
                      </button>
                    ))}

                  <select
                    aria-label="Вход на колибата"
                    value={edit.threshold}
                    onChange={(e) => edit.setThreshold?.(e.currentTarget.value)}
                  >
                    {Object.entries(entries).map(([key, title]) => (
                      <option key={key} value={key}>
                        {house ? title.replace(" → ", " · ") : title}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={pending || !edit.version}
                    className="threshold-cross"
                    data-threshold={edit.threshold}
                    title={house ? "Излез в Даунфол" : "Влез в колибата"}
                    onClick={() => void cross(edit.threshold!, edit.version)}
                  >
                    {house ? "Към Даунфол" : "Влез в колибата"} ↗
                  </button>
                  <small>Пусни фигурка тук</small>
                </div>
              )}
              <div className="living-roster">
                {edit.tray && (
                  <FigureCase
                    tray={edit.tray}
                    drag={(token, e) =>
                      board.current?.unpack(renderTokensFromSceneTokens([token])[0], e.nativeEvent)
                    }
                  />
                )}
                {book && (
                  <select aria-label="Група фигурки" value={group} onChange={(e) => setGroup(e.target.value)}>
                    <option value="">Всички · {edit.tokens.length}</option>
                    {book.places.map(([id, name]) => (
                      <option key={id} value={"@" + name}>
                        {id} · {name}
                      </option>
                    ))}
                  </select>
                )}
                {house && (
                  <select
                    aria-label="Група фигурки"
                    value={group}
                    onChange={(e) => {
                      setGroup(e.currentTarget.value);
                      e.currentTarget.parentElement?.scrollTo({ left: 0 });
                    }}
                  >
                    <option value="">Всички · {edit.tokens.length}</option>
                    <option value="visitors">Гости от Даунфол</option>
                    {rooms.map((title, i) => (
                      <option key={i} value={"B" + (i + 1) + " ·"}>
                        B{i + 1} · {title}
                      </option>
                    ))}
                  </select>
                )}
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
                      (group.startsWith("@")
                        ? locations[t.id]?.startsWith(group.slice(1) + " · ")
                        : group === "visitors"
                          ? !/^B\d+ ·/.test(t.name)
                          : group.startsWith("D") || group.startsWith("B")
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
                      <Portrait token={t} />
                      <span>
                        {figureName(t)}
                        {t.visibility === "gm_only"
                          ? " · Водещ"
                          : t.visibility === "hidden_until_revealed"
                            ? " · Мъгла"
                            : ""}
                        {locations[t.id] && <small>{locations[t.id]}</small>}
                      </span>
                    </button>
                  ))}
                {layered && !packed && !book && edit.version && edit.tokens.length === 0 && (
                  <button
                    className="living-add"
                    disabled={pending}
                    onClick={() => void submit(edit.version!)}
                  >
                    <Plus />
                    {house
                      ? "Подреди 41 фигурки"
                      : lake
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
