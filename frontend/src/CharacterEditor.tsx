import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Check, FileUp, LoaderCircle, RotateCcw, ScanText, X } from "lucide-react";
import { api, ApiError } from "./api";
import { MiniatureEditor } from "./map/living/HeroFigure";
import type {
  CharacterSheet,
  CharacterSheetRecord,
  Carving,
  SheetPreview,
  EntityRecord,
  Session
} from "./types";
import { useUnsavedChanges } from "./unsavedChanges";
import "./character-editor.css";

const identity = {
  name: "Име",
  species: "Вид",
  classes: "Клас и подклас",
  level: "Ниво",
  background: "Произход",
  alignment: "Мироглед",
  xp: "Опит"
};
const abilities = {
  strength: "Сила",
  dexterity: "Ловкост",
  constitution: "Телосложение",
  intelligence: "Интелект",
  wisdom: "Мъдрост",
  charisma: "Харизма"
};
const combat = {
  ac: "Клас на бронята",
  hp: "Точки живот",
  hp_max: "Максимум ТЖ",
  hp_temp: "Временни ТЖ",
  hit_dice: "Зарове за живот",
  initiative: "Инициатива",
  proficiency: "Бонус за владеене",
  speed: "Скорост",
  passive: "Пасивно възприятие"
};
const ranges = {
  dark: "Тъмнозрение",
  devil: "Дяволски взор",
  true_sight: "Истинско зрение",
  blindsight: "Сляпо зрение"
};
const training = {
  saves: "Спасителни хвърляния",
  skills: "Умения",
  proficiencies: "Владения",
  languages: "Езици"
};
const powers = {
  attacks: "Атаки",
  features: "Особености и способности",
  spellcasting: "Заклинателство и слотове",
  spells: "Заклинания"
};
const gear = { equipment: "Снаряжение", currency: "Пари и ценности", notes: "Други бележки" };
const messages: Record<string, string> = {
  llm_api_key_missing: "Провери ключа за модела в AI настройките.",
  invalid_provider_endpoint: "Провери адреса на модела в AI настройките.",
  provider_timeout: "Моделът не отговори навреме. Опитай пак.",
  provider_unavailable: "Няма връзка с модела. Провери AI настройките.",
  provider_auth_required: "Провери връзката с модела в AI настройките.",
  provider_quota_exhausted: "Лимитът на модела е достигнат.",
  provider_error: "Моделът не прие заявката. За снимки и PDF избери модел, който чете изображения.",
  llm_provider_not_found: "Моделът вече не е наличен. Избери друг от AI настройките.",
  session_ai_provider_locked: "Моделът на сесията е променен. Отвори листа отново.",
  backend_unavailable: "Няма връзка с MyRoll.",
  validation_error: "Провери името и обхвата на сетивата."
};
function feedback(error: unknown) {
  return error instanceof ApiError ? (messages[error.code] ?? error.message) : "Опитай отново.";
}

type Props = {
  campaign: string;
  session?: Session;
  entityId?: string;
  portraitId?: string | null;
  close: () => void;
  saved: (e: EntityRecord) => void;
};
type Choice = { id: string; label: string; revision?: string };

function Reader({
  campaign,
  session,
  portraitId,
  figureOnly,
  existing,
  brief,
  done,
  busy,
  reading
}: {
  campaign: string;
  session?: Session;
  portraitId?: string | null;
  figureOnly: boolean;
  existing: boolean;
  brief: string;
  done: (s: SheetPreview) => void;
  busy: boolean;
  reading: (next: boolean) => void;
}) {
  const pinned = session?.ai_provider;
  const profiles = useQuery({
    queryKey: ["llm-provider-profiles"],
    queryFn: api.llmProviderProfiles,
    enabled: !pinned
  });
  const standard = useQuery({
    queryKey: ["llm-provider-options"],
    queryFn: api.llmProviderOptions,
    enabled: !pinned
  });
  const [choice, choose] = useState("");
  const [text, write] = useState(figureOnly ? brief : "");
  const [makeFigure, make] = useState(figureOnly || !existing);
  const [portrait, attachPortrait] = useState<File>();
  const [savedPortrait, include] = useState(false);
  const [photo, displayPhoto] = useState("");
  useEffect(() => {
    if (!portrait) return;
    const url = URL.createObjectURL(portrait);
    displayPhoto(url);
    return () => URL.revokeObjectURL(url);
  }, [portrait]);
  const [files, attach] = useState<File[]>([]);
  const [error, warn] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const choices: Choice[] = pinned
    ? [{ id: pinned.provider_profile_id, label: pinned.label + " · " + pinned.model_id }]
    : [
        ...(profiles.data?.profiles ?? []).map((p) => ({
          id: p.id,
          label:
            p.label + " · " + p.model_id + (p.transport === "chat_completions" ? " · " + p.base_url : ""),
          revision: p.updated_at
        })),
        ...(standard.data?.choices ?? [])
          .filter((p) => p.available && p.id !== "openai_compatible")
          .map((p) => ({
            id: p.id,
            label: (p.id === "codex" ? "Codex" : "OpenAI API · платено ползване") + " · " + p.default_model_id
          }))
      ];
  const active = choice
    ? choices.find((p) => p.id === choice)
    : choices.length === 1
      ? choices[0]
      : undefined;
  const loading = !pinned && (profiles.isFetching || standard.isFetching);
  async function read() {
    if (!active || busy || controller.current) return;
    const data = new FormData();
    data.set("provider", active.id);
    if (active.revision) data.set("provider_revision", active.revision);
    if (session) data.set("session_id", session.id);
    data.set("text_input", text);
    data.set("make_figure", String(makeFigure));
    data.set("figure_only", String(figureOnly));
    for (const file of files) data.append("files", file);
    const ac = new AbortController();
    controller.current = ac;
    warn("");
    reading(true);
    try {
      if (makeFigure) {
        if (portrait) data.append("portrait", portrait);
        else if (portraitId && savedPortrait) {
          const res = await fetch(api.characterPortrait(portraitId), { signal: ac.signal });
          if (!res.ok)
            throw new ApiError(res.status, "missing_portrait", "Портретът не се зареди. Избери файл.");
          data.append("portrait", await res.blob(), "portrait");
        }
      }
      const result = await api.readCharacterSheet(campaign, data, ac.signal);
      if (!ac.signal.aborted) done(result);
    } catch (e) {
      if (!ac.signal.aborted) warn(feedback(e));
    } finally {
      if (controller.current === ac) {
        controller.current = null;
        reading(false);
      }
    }
  }
  return (
    <div className="pc-reader">
      {!figureOnly && (
        <label
          className="pc-drop"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (!busy) attach([...e.dataTransfer.files]);
          }}
        >
          <FileUp size={26} />
          <span>
            <b>Избери или пусни файл тук</b>
            <small>PDF, снимки на страниците, TXT, Markdown или JSON</small>
          </span>
          <input
            ref={input}
            type="file"
            multiple
            aria-label="Страници на листа"
            disabled={busy}
            accept=".pdf,.png,.jpg,.jpeg,.webp,.md,.txt,.json"
            onChange={(e) => attach(Array.from(e.target.files ?? []))}
          />
        </label>
      )}
      {!!files.length && (
        <div className="pc-files">
          <span>{files.map((f) => f.name).join(" · ")}</span>
          <button
            aria-label="Махни файловете"
            disabled={busy}
            onClick={() => {
              attach([]);
              if (input.current) input.current.value = "";
            }}
          >
            <X size={15} />
          </button>
        </div>
      )}
      <label>
        {figureOnly ? "Описание на героя" : "Текст от листа"}
        <textarea
          value={text}
          onChange={(e) => write(e.target.value)}
          placeholder="Можеш и да поставиш текста директно тук."
          rows={4}
          disabled={busy}
        />
      </label>
      <div className="pc-art-input">
        {!figureOnly && (
          <label className="pc-tick">
            <input
              type="checkbox"
              checked={makeFigure}
              onChange={(e) => make(e.target.checked)}
              disabled={busy}
            />
            {existing ? "Предложи нов облик на фигурката" : "Изработи фигурка за кутийката"}
          </label>
        )}
        {makeFigure && (
          <>
            <div className="pc-photo-row">
              <label className="pc-photo">
                {portrait && photo ? <img src={photo} alt="" width="44" height="44" /> : <FileUp size={18} />}
                <span>{portrait?.name ?? "Добави отделен портрет"}</span>
                <input
                  key={portrait ? "attached" : "empty"}
                  type="file"
                  aria-label="Портрет в отделен файл"
                  accept=".jpg,.jpeg,.png,.webp"
                  disabled={busy}
                  onChange={(e) => attachPortrait(e.target.files?.[0])}
                />
              </label>
              {portrait && (
                <button
                  type="button"
                  aria-label="Махни портрета"
                  disabled={busy}
                  onClick={() => attachPortrait(undefined)}
                >
                  <X size={15} />
                </button>
              )}
            </div>
            {portraitId && !portrait && (
              <label className="pc-tick">
                <input
                  type="checkbox"
                  disabled={busy}
                  checked={savedPortrait}
                  onChange={(e) => include(e.target.checked)}
                />
                <img src={api.characterPortrait(portraitId)} width="32" height="32" alt="" />
                Използвай запазения портрет
              </label>
            )}
          </>
        )}
      </div>
      <div className="pc-model">
        <label>
          {pinned ? "Модел на сесията" : "Модел за прочит"}
          <select
            value={active?.id ?? ""}
            onChange={(e) => choose(e.target.value)}
            disabled={busy || !!pinned || loading}
          >
            {!active && <option value="">{loading ? "Зареждане…" : "Избери модел"}</option>}
            {choices.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </label>
        <button
          className="pc-main"
          disabled={
            busy ||
            !active ||
            loading ||
            (!text.trim() && !files.length && !(figureOnly && (portrait || savedPortrait)))
          }
          onClick={read}
        >
          {busy ? <LoaderCircle className="pc-spin" size={16} /> : <ScanText size={17} />}
          {busy ? "Разчитам…" : figureOnly ? "Изработи фигурка" : "Разчети листа"}
        </button>
      </div>
      <small>
        {!choices.length && !loading
          ? "Избери модел от „Настройки и още → AI настройки“."
          : "Моделът ще получи избраните файлове и въведения текст."}
      </small>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

export function CharacterEditor({ campaign, session, entityId, portraitId, close, saved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const [record, load] = useState<Partial<CharacterSheetRecord> & SheetPreview>();
  const [figure, sculpt] = useState<Carving>();
  const [oldFigure, rememberFigure] = useState<Carving>();
  const [figureOnly, solo] = useState(false);
  const [data, set] = useState<CharacterSheet>({});
  const [previous, remember] = useState<CharacterSheet>();
  const [sourceName, identified] = useState("");
  const [reading, read] = useState(false);
  const [importing, show] = useState(!entityId);
  const [saving, save] = useState(false);
  const [error, warn] = useState("");
  const dirty =
    !!record &&
    (JSON.stringify(record.sheet) !== JSON.stringify(data) ||
      JSON.stringify(record.figure ?? null) !== JSON.stringify(figure ?? null));
  useUnsavedChanges(dirty, "лист на героя");
  useEffect(() => {
    let stopped = false;
    const el = dialog.current!;
    el.showModal();
    if (entityId)
      void api
        .characterSheet(campaign, entityId)
        .then((r) => {
          if (!stopped) {
            load(r);
            set(r.sheet);
            sculpt(r.figure ?? undefined);
          }
        })
        .catch((e) => {
          if (!stopped) warn(feedback(e));
        });
    else load({ sheet: {} });
    return () => {
      stopped = true;
      el.close();
    };
  }, [campaign, entityId]);
  function cancel() {
    if (saving || (dirty && !window.confirm("Да затворя ли листа без запис?"))) return;
    close();
  }
  function edit(k: string, v: string | boolean | number | undefined) {
    const next = { ...data };
    if (v === "" || v === undefined) delete next[k];
    else next[k] = v;
    set(next);
  }
  function review({ sheet, figure: proposed }: SheetPreview) {
    const next = { ...data, ...sheet };
    if (figureOnly && data.appearance) next.appearance = data.appearance;
    rememberFigure(figure);
    if (proposed) sculpt(proposed);
    if (entityId && data.name) next.name = data.name;
    identified(String(sheet.name ?? ""));
    remember(data);
    set(next);
    show(false);
    if (scroll.current) scroll.current.scrollTop = 0;
  }
  async function commit() {
    if (!record || saving) return;
    warn("");
    save(true);
    try {
      const next = await api.saveCharacterSheet(campaign, data, entityId, record.version, figure);
      saved(next.entity);
    } catch (e) {
      warn(feedback(e));
      save(false);
    }
  }
  function undoField(k: string, label: string) {
    if (!previous || previous[k] === undefined || previous[k] === data[k]) return null;
    const value = previous[k];
    const title = typeof value === "boolean" ? (value ? "Сляп" : "Вижда") : String(value);
    return (
      <button
        type="button"
        className="pc-undo"
        title={title}
        aria-label={"Върни · " + label}
        onClick={() => edit(k, value)}
      >
        <RotateCcw size={12} />
        <span>Преди · {title}</span>
      </button>
    );
  }
  function fields(labels: Record<string, string>, area = false) {
    return Object.entries(labels).map(([k, label]) => {
      const n = k in ranges;
      const v = String(data[k] ?? "");
      const changed = previous && previous[k] !== data[k] && previous[k] !== undefined;
      return (
        <div key={k} className={changed ? "pc-changed" : undefined}>
          <label>
            {label}
            {area ? (
              <textarea
                rows={Math.min(10, Math.max(3, v.split("\n").length))}
                value={v}
                onChange={(e) => edit(k, e.target.value)}
              />
            ) : (
              <input
                value={v}
                type={n ? "number" : "text"}
                min={n ? 0 : undefined}
                max={n ? 5000 : undefined}
                step={n ? "any" : undefined}
                maxLength={k === "name" ? 160 : undefined}
                onChange={(e) =>
                  edit(k, n && e.target.value !== "" ? e.target.valueAsNumber : e.target.value)
                }
              />
            )}
          </label>
          {undoField(k, label)}
        </div>
      );
    });
  }
  const title = entityId ? "Лист на героя" : "Нов герой";
  return createPortal(
    <dialog
      ref={dialog}
      className="pc-dialog"
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        cancel();
      }}
    >
      <header>
        <BookOpen size={22} />
        <div>
          <h2>{title}</h2>
          <small>{entityId ? record?.sheet.name : "Личен лист за водещия"}</small>
        </div>
        <button aria-label="Затвори листа" disabled={saving} onClick={cancel}>
          <X size={18} />
        </button>
      </header>
      <div ref={scroll} className="pc-scroll">
        {record ? (
          importing ? (
            <Reader
              campaign={campaign}
              session={session}
              portraitId={portraitId}
              figureOnly={figureOnly}
              brief={["name", "species", "classes", "appearance", "equipment"]
                .map((k) => data[k])
                .filter(Boolean)
                .join("\n")}
              existing={!!figure}
              done={review}
              busy={reading}
              reading={read}
            />
          ) : (
            <form
              id="pc-review"
              onSubmit={(e) => {
                e.preventDefault();
                void commit();
              }}
            >
              {previous && (
                <div className="pc-review-note" role="status">
                  <Check size={18} />
                  <span>Прегледай прочетеното{sourceName ? " · " + sourceName : ""}</span>
                  <button
                    type="button"
                    onClick={() => {
                      set(previous);
                      sculpt(oldFigure);
                      remember(undefined);
                    }}
                  >
                    Отмени импорта
                  </button>
                </div>
              )}
              <fieldset disabled={saving}>
                <legend>Герой</legend>
                <div className="pc-identity">{fields(identity)}</div>
                {figure && <MiniatureEditor design={figure} set={sculpt} location={record.figure_location} />}
                <div className="pc-appearance">
                  {fields({ appearance: "Външен вид" }, true)}
                  <button
                    type="button"
                    onClick={() => {
                      solo(true);
                      show(true);
                      warn("");
                      if (scroll.current) scroll.current.scrollTop = 0;
                    }}
                  >
                    <ScanText size={16} />
                    {figure ? "Нов облик по описание и портрет" : "Направи фигурка по описание и портрет"}
                  </button>
                </div>
                <h3>Зрение · фута</h3>
                <div className="pc-four">{fields(ranges)}</div>
                <div className="pc-special">
                  <div>
                    <label>
                      Обичайно зрение
                      <select
                        value={String(data.blind ?? "")}
                        onChange={(e) =>
                          edit("blind", e.target.value === "" ? undefined : e.target.value === "true")
                        }
                      >
                        <option value="">По подразбиране</option>
                        <option value="false">Вижда</option>
                        <option value="true">Сляп</option>
                      </select>
                    </label>
                    {undoField("blind", "Обичайно зрение")}
                  </div>
                  {fields({ other_senses: "Други сетива" })}
                </div>
                <h3>Характеристики</h3>
                <div className="pc-six">{fields(abilities)}</div>
                <h3>Бойни данни</h3>
                <div className="pc-three">{fields(combat)}</div>
                <h3>Умения и владения</h3>
                <div className="pc-two">{fields(training, true)}</div>
                <h3>Способности и магии</h3>
                <div className="pc-two">{fields(powers, true)}</div>
                <h3>Снаряжение и бележки</h3>
                <div className="pc-two">{fields(gear, true)}</div>
              </fieldset>
            </form>
          )
        ) : (
          !error && <p role="status">Зареждам листа…</p>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      <footer>
        <button
          type="button"
          disabled={saving || reading || !record}
          onClick={() => {
            solo(false);
            show(!importing);
            warn("");
            if (scroll.current) scroll.current.scrollTop = 0;
          }}
        >
          {importing ? (
            entityId || previous || figureOnly ? (
              "Към листа"
            ) : (
              "Попълни на ръка"
            )
          ) : (
            <>
              <FileUp size={15} /> Импортирай версия
            </>
          )}
        </button>
        <button disabled={saving} onClick={cancel}>
          Отказ
        </button>
        {!importing && (
          <button
            form="pc-review"
            type="submit"
            className="pc-main"
            disabled={saving || !dirty || !String(data.name ?? "").trim()}
          >
            <Check size={16} />
            {entityId ? "Запази листа" : "Създай героя"}
          </button>
        )}
      </footer>
    </dialog>,
    document.body
  );
}
