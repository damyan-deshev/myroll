import { createPortal } from "react-dom";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Library, Upload, X } from "lucide-react";
import { api } from "../../api";
import { SafeMarkdownRenderer } from "../../SafeMarkdownRenderer";
import { storeWorkspaceSelection, type WorkspaceSelection } from "../../workspaceSelection";
import { confirmDiscardUnsavedChanges } from "../../unsavedChanges";
import { language, withNames } from "./witchlight/words";
import "./adventure.css";

type Release = {
  canAttach: boolean;
  current: boolean;
  boards: number;
  places: number;
  digest: string;
  title: string;
  revision: number;
  code: string;
};
type Place = {
  label: string;
  en: string;
  board: string;
  shot: string;
  section: string;
  guide?: string;
  anchor?: string;
  page?: number;
  links: string[];
};
type Bound = {
  digest: string;
  title: string;
  start: string;
  maps: Record<string, string>;
  books: Record<string, { id: string; title: string; sections: string[]; revision: number }>;
  places: Record<string, Place>;
  boards: Record<
    string,
    {
      title: string;
      en: string;
      start: string;
      decor: string[];
      passages: Record<string, { target: string; shot: string; label: string }>;
    }
  >;
  tracks: Record<string, number>;
  counters: Record<
    string,
    { board?: string; low: number; high: number; label: string; marks: Record<string, string> }
  >;
  tables: Record<string, { sides: number; rows: { lo: number; hi: number; text: Record<string, string> }[] }>;
  cards: Record<string, Record<string, string>>;
  version: number;
  journal: string;
  journalSection?: string;
  legacyClock?: string;
};
async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch("/api/" + path, {
    method,
    headers: body && !(body instanceof FormData) ? { "Content-Type": "application/json" } : {},
    body: body instanceof FormData ? body : JSON.stringify(body)
  });
  if (!res.ok)
    throw Error((await res.json().catch(() => ({})))?.error?.message ?? "Приключението не се зареди.");
  return res.json();
}
const packKey = (id: string) => ["adventure-package", id];
export function useAdventure(id?: string | null) {
  return useQuery({
    queryKey: packKey(id ?? ""),
    queryFn: () => call<Bound | null>("campaigns/" + id + "/adventure"),
    enabled: !!id,
    staleTime: Infinity
  });
}

export function AdventureLibrary({ campaign, name }: { campaign?: string | null; name?: string }) {
  const ref = useRef<HTMLDialogElement>(null),
    file = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false),
    [title, setTitle] = useState(""),
    [latest, mark] = useState("");
  const list = useQuery({
    queryKey: ["adventure-library", campaign],
    queryFn: () => call<Release[]>("adventures" + (campaign ? "?campaign_id=" + campaign : "")),
    enabled: open
  });
  const op = useMutation({
    mutationFn: async (action: { file: File } | { pack: Release; mode: "remove" | "attach" | "create" }) => {
      if ("file" in action) {
        const data = new FormData();
        data.append("file", action.file);
        const result = await call<Release>("adventures", "POST", data);
        mark(result.digest);
      } else if (action.mode === "remove") await call("adventures/" + action.pack.digest, "DELETE");
      else {
        if (!confirmDiscardUnsavedChanges()) return;
        const selection = await call<WorkspaceSelection>(
          "adventures/" + action.pack.digest + "/bind",
          "POST",
          {
            campaign_id: action.mode === "attach" ? campaign : null,
            name: title.trim(),
            request_id: crypto.randomUUID()
          }
        );
        storeWorkspaceSelection(selection);
        location.assign("/gm/map");
        return;
      }
      await list.refetch();
    }
  });
  function upload(f?: File) {
    if (f && !op.isPending) op.mutate({ file: f });
  }
  return (
    <>
      <button
        className="flow-quiet"
        onClick={() => {
          setOpen(true);
          ref.current?.showModal();
        }}
      >
        <Library size={15} />
        Приключения
      </button>
      <dialog
        className="pack-modal"
        ref={ref}
        onClose={() => setOpen(false)}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          upload(e.dataTransfer.files[0]);
        }}
      >
        <header>
          <h2>Приключения</h2>
          <button aria-label="Затвори" onClick={() => ref.current?.close()}>
            <X size={16} />
          </button>
        </header>
        <input
          hidden
          ref={file}
          type="file"
          accept=".myroll"
          onChange={(e) => {
            upload(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <button className="pack-drop" disabled={op.isPending} onClick={() => file.current?.click()}>
          <Upload size={19} />
          Пусни .myroll тук или избери файл
        </button>
        {op.isPending && <p role="status">Зареждане…</p>}
        {(op.error || list.error) && <p role="alert">{(op.error || list.error)?.message}</p>}
        {!!list.data?.length && (
          <label>
            Име на новата кампания
            <input
              placeholder="Заглавието на приключението"
              maxLength={140}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
        )}
        {list.data?.map((pack) => (
          <section key={pack.digest}>
            <img
              className="pack-plan"
              src={"/api/adventures/" + pack.digest + "/cover"}
              loading="lazy"
              alt=""
            />
            <div className="pack-detail">
              <strong>{pack.title}</strong>
              <small>
                Издание {pack.revision} · {pack.boards} {pack.boards === 1 ? "карта" : "карти"} ·{" "}
                {pack.places} {pack.places === 1 ? "място" : "места"}{" "}
                {pack.current ? "· Тази маса" : latest === pack.digest ? "· Заредено" : ""}
              </small>
            </div>
            <footer>
              <button
                disabled={op.isPending}
                className="flow-primary"
                onClick={() => op.mutate({ pack, mode: "create" })}
              >
                Нова маса
              </button>
              {campaign && pack.canAttach && (
                <button disabled={op.isPending} onClick={() => op.mutate({ pack, mode: "attach" })}>
                  Свържи с „{name}“
                </button>
              )}
              <button
                disabled={op.isPending}
                className="pack-archive"
                title="Започнатите кампании се запазват"
                onClick={() => op.mutate({ pack, mode: "remove" })}
              >
                Махни от библиотеката
              </button>
            </footer>
          </section>
        ))}
      </dialog>
    </>
  );
}

function Reader({
  id,
  bound,
  place,
  locationId,
  close
}: {
  id: string;
  bound: Bound;
  place: Place;
  locationId: string;
  close: () => void;
}) {
  const [lang, change] = useState(
    bound.books[language] ? language : Object.keys(bound.books).find((k) => k !== "guide")!
  );
  const [chosen, pick] = useState<string>(),
    [term, type] = useState(""),
    [search, setSearch] = useState("");
  const draftKey = ["pack-journal", id, bound.digest];
  const client = useQueryClient();
  const [journal, setJournal] = useState(() => client.getQueryData<string>(draftKey) ?? bound.journal),
    [result, roll] = useState(0);
  const book = bound.books[lang];
  const toc = useQuery({
    queryKey: ["stage-toc", id, book.id],
    queryFn: () => api.adventureSource(id, book.id)
  });
  const aliases = useQuery({ queryKey: ["party-names", id], queryFn: () => api.partyNames(id) });
  const linked = lang === "guide" ? (place.guide ?? "") : place.section;
  const index = book.sections.indexOf(chosen ?? linked);
  const selected = toc.data?.sections[index];
  const page = useQuery({
    queryKey: ["stage-section", id, selected?.id],
    queryFn: () => api.adventureSection(id, selected!.id),
    enabled: !!selected
  });
  useEffect(() => {
    const t = setTimeout(() => setSearch(term.trim()), 240);
    return () => clearTimeout(t);
  }, [term]);
  const results = useQuery({
    queryKey: ["pack-search", id, book.id, search],
    queryFn: () => api.searchAdventureSections(id, book.id, search),
    enabled: !!search
  });
  const save = useMutation({
    mutationFn: () =>
      call<Bound>("campaigns/" + id + "/adventure", "PATCH", { version: bound.version, journal }),
    onSuccess: (data) => {
      client.setQueryData(packKey(id), data);
      if (client.getQueryData(draftKey) === data.journal) client.removeQueries({ queryKey: draftKey });
    }
  });
  const card = bound.cards[locationId]?.[lang];
  const show = useMutation({
    mutationFn: async () => {
      const snippet = await api.createPublicSnippet(id, {
        body: card,
        format: "markdown",
        creation_source: "manual"
      });
      return api.playerDisplayShowSnippet(snippet.id);
    },
    onSuccess: () => void client.invalidateQueries({ queryKey: ["player-display"] })
  });
  const table = bound.tables[locationId],
    row = table?.rows.find((r) => r.lo <= result && r.hi >= result);
  const article = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = article.current;
    if (!el) return;
    el.scrollTop = 0;
    if (index === book.sections.indexOf(linked) && place.anchor) {
      const anchor = Array.from(el.querySelectorAll("strong,h1,h2,h3,h4,p")).find(
        (x) => x.textContent?.split(/[.\s]/)[0] === place.anchor
      );
      if (anchor) {
        anchor.classList.add("found-room");
        anchor.scrollIntoView({ block: "nearest" });
      }
    }
  }, [page.data, place, index, book, linked]);
  const [mode, tab] = useState<"page" | "notes">("page");
  const personalize = (body: string) => withNames(body, aliases.data?.names, aliases.data?.actors);
  return (
    <aside
      className="pack-reader"
      aria-label="Книга за водещия"
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
      }}
    >
      <header>
        <strong>
          {place.label}
          {place.page ? " · PDF " + place.page : ""}
        </strong>
        <button onClick={() => tab(mode === "page" ? "notes" : "page")}>
          {mode === "page" ? "Дневник" : "Книга"}
        </button>
        <button aria-label="Затвори книгата" onClick={close}>
          <X size={16} />
        </button>
      </header>
      {mode === "notes" ? (
        <>
          <textarea
            aria-label="Дневник"
            value={journal}
            onChange={(e) => {
              setJournal(e.target.value);
              client.setQueryData(draftKey, e.target.value);
            }}
          />
          <button disabled={journal === bound.journal || save.isPending} onClick={() => save.mutate()}>
            Запази дневника
          </button>
          {save.error && <p role="alert">{save.error.message}</p>}
        </>
      ) : (
        <>
          <div className="pack-tools">
            <select
              aria-label="Издание"
              value={lang}
              onChange={(e) => {
                const next = e.target.value;
                if (lang === "guide" || next === "guide") pick(undefined);
                change(next);
              }}
            >
              {Object.keys(bound.books).map((l) => (
                <option key={l} value={l}>
                  {l === "guide" ? "Режисьорски бележки" : l.toUpperCase()}
                </option>
              ))}
            </select>
            <select aria-label="Раздел" value={index} onChange={(e) => pick(book.sections[+e.target.value])}>
              {index === -1 && <option value={-1}>Без бележки</option>}
              {toc.data?.sections.map((s) => (
                <option key={s.id} value={s.order_index}>
                  {s.heading}
                </option>
              ))}
            </select>
            <button
              onClick={() => {
                pick(undefined);
                type("");
              }}
            >
              Тук
            </button>
          </div>
          <input
            aria-label="Търси в книгата"
            placeholder="Търси в книгата"
            value={term}
            onChange={(e) => type(e.target.value)}
          />
          {search && (
            <div className="pack-results">
              {results.data?.results.map((hit) => (
                <button
                  key={hit.section_id}
                  onClick={() => {
                    const s = toc.data?.sections.find((s) => s.id === hit.section_id);
                    if (s) pick(book.sections[s.order_index]);
                    type("");
                  }}
                >
                  {hit.heading}
                </button>
              ))}
            </div>
          )}
          {table && (
            <div className="pack-tools">
              <button onClick={() => roll(1 + Math.floor(Math.random() * table.sides))}>
                Хвърли d{table.sides}
              </button>
              <select aria-label="Резултат от зар" value={result} onChange={(e) => roll(+e.target.value)}>
                <option value="0">Всички резултати</option>
                {table.rows.flatMap((r) =>
                  Array.from({ length: r.hi - r.lo + 1 }, (_, i) => (
                    <option value={r.lo + i} key={r.lo + i}>
                      {r.lo + i} · {r.text[lang] ?? r.text.bg}
                    </option>
                  ))
                )}
              </select>
            </div>
          )}
          {row && (
            <strong>
              {result} · {row.text[lang] ?? row.text.bg}
            </strong>
          )}
          {card && (
            <div className="pack-card">
              {card}
              <button disabled={show.isPending} onClick={() => show.mutate()}>
                Покажи бележката на играчите
              </button>
              {show.error && <p role="alert">{show.error.message}</p>}
            </div>
          )}
          {(page.error || toc.error) && <p role="alert">Разделът липсва.</p>}
          <article ref={article} key={selected?.id}>
            <h3>
              {index === -1 ? "Няма отделни бележки за това място." : personalize(selected?.heading ?? "")}
            </h3>
            <SafeMarkdownRenderer body={personalize(page.data?.preview_body ?? "")} tables />
          </article>
        </>
      )}
    </aside>
  );
}

type Controls = {
  campaign: string;
  area: string;
  section?: string;
  go: (area: string, shot: string) => void;
  visit?: (shot: string) => void;
  cross?: (passage: string) => void;
  roof?: () => void;
};
export function PackBar(props: Controls) {
  const { data } = useAdventure(props.campaign);
  if (!data?.boards[props.area]) return null;
  return <Route key={props.area} {...props} bound={data} />;
}
function Route({ bound, campaign, area, go, section, visit, cross, roof }: Controls & { bound: Bound }) {
  const [reader, open] = useState(false),
    [picked, select] = useState(""),
    [gate, pass] = useState("");
  const query = useQueryClient();
  const edit = useMutation({
    mutationFn: (tracks: Record<string, number>) =>
      call<Bound>("campaigns/" + campaign + "/adventure", "PATCH", { version: bound.version, tracks }),
    onSuccess: (r) => query.setQueryData(packKey(campaign), r)
  });
  const imported = useRef(false);
  useEffect(() => {
    if (imported.current || !bound.legacyClock || bound.version !== 0) return;
    imported.current = true;
    try {
      const old = JSON.parse(localStorage.getItem("myroll." + bound.legacyClock + "." + campaign) ?? "null");
      if (!old) return;
      const values = Object.fromEntries(
        Object.keys(bound.tracks)
          .filter((k) => Number.isInteger(old[k]))
          .map((k) => [k, old[k]])
      );
      if (Object.keys(values).length) edit.mutate(values);
    } catch {}
  }, [campaign, bound, edit]);
  const b = bound.boards[area],
    keys = Object.keys(bound.places).filter((k) => bound.places[k].board === area);
  const shot = section?.replace(/^spot-/, "") ?? b.start;
  const current =
    (keys.includes(picked) && (!visit || bound.places[picked]?.shot === shot)
      ? picked
      : keys.includes(bound.start) && bound.places[bound.start].shot === shot
        ? bound.start
        : keys.find((k) => bound.places[k].shot === shot)) ?? keys[0];
  const p = bound.places[current],
    gates = Object.keys(b.passages),
    chosen = gate || gates[0];
  function jump(k: string) {
    const next = bound.places[k];
    select(k);
    if (next.board === area) {
      visit?.(next.shot);
      return;
    }
    go(next.board, next.shot);
  }
  if (!p) return null;
  return (
    <>
      <div className="pack-line">
        <select
          aria-label="Карта на приключението"
          value={area}
          onChange={(e) => go(e.target.value, bound.boards[e.target.value].start)}
        >
          {Object.entries(bound.boards).map(([k, b]) => (
            <option key={k} value={k}>
              {(language === "en" && b.en) || b.title}
            </option>
          ))}
        </select>
        <select aria-label="Място в приключението" value={current} onChange={(e) => jump(e.target.value)}>
          {keys.map((k) => {
            const item = bound.places[k];
            return (
              <option value={k} key={k}>
                {item.anchor || (item.shot !== "all" && item.shot) || "·"} ·{" "}
                {(language === "en" && item.en) || item.label}
              </option>
            );
          })}
        </select>
        <button onClick={() => open(!reader)} aria-expanded={reader}>
          <BookOpen size={14} /> Книга
        </button>
        {!!p.links.length && (
          <select value="" aria-label="Свързани места" onChange={(e) => jump(e.target.value)}>
            <option disabled value="">
              Към…
            </option>
            {p.links.map((k) => (
              <option value={k} key={k}>
                {bound.places[k].label}
              </option>
            ))}
          </select>
        )}
        {chosen && cross && (
          <>
            <select aria-label="Вход" value={chosen} onChange={(e) => pass(e.target.value)}>
              {gates.map((k) => (
                <option value={k} key={k}>
                  {b.passages[k].label}
                </option>
              ))}
            </select>
            <button
              data-threshold={chosen}
              onClick={() => cross(chosen)}
              title="Влачи фигурка тук или разгледай входа"
            >
              Вход
            </button>
          </>
        )}
        {roof && <button onClick={roof}>Покриви</button>}
        {Object.entries(bound.counters)
          .filter(([, t]) => !t.board || t.board === area)
          .map(([k, t]) => (
            <label key={k}>
              {t.label}
              <input
                type="number"
                step={1}
                min={t.low}
                max={t.high}
                value={bound.tracks[k]}
                disabled={edit.isPending}
                onChange={(e) => {
                  const v = e.target.valueAsNumber;
                  if (Number.isInteger(v) && v >= t.low && v <= t.high) edit.mutate({ [k]: v });
                }}
              />
              {t.marks[bound.tracks[k]]}
            </label>
          ))}
        {edit.error && <span role="alert">{edit.error.message}</span>}
      </div>
      {reader &&
        createPortal(
          <Reader
            key={current}
            id={campaign}
            bound={bound}
            locationId={current}
            place={p}
            close={() => open(false)}
          />,
          document.fullscreenElement ?? document.body
        )}
    </>
  );
}
