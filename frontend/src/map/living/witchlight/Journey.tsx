import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, X } from "lucide-react";
import { SafeMarkdownRenderer } from "../../../SafeMarkdownRenderer";
import { api } from "../../../api";
import { language, withNames, bgTitle, bookTitle } from "./words";
import { journey } from "../catalog";
import {
  boardTitle as title,
  places as locations,
  related,
  sectionFor,
  directorSection,
  locationKey,
  sectionLinks,
  roadEntries
} from "./guide";
import { StoryTracker } from "./StoryTracker";
import "./journey.css";

const routes: Record<string, string> = {
  farm: "carnival.C1",
  carnival: "way.Q1",
  prismeer: "hither",
  hither: "way",
  way: "tower",
  tower: "telemy",
  telemy: "toll",
  toll: "lake",
  lake: "thither",
  house: "thither",
  thither: "cave",
  cave: "oak",
  oak: "pool",
  glade: "thither",
  pool: "loom",
  loom: "yon",
  yon: "pass",
  pass: "henge",
  henge: "fires",
  fires: "mine",
  mine: "horn",
  horn: "palace",
  palace: "spire.P14e",
  spire: "palace.P22",
  midnight: "palace.P22"
};
const stops = Object.keys(routes);

const events: Record<number, string> = { 1: "Подаръци", 4: "Спектакъл", 8: "Коронация" };
function CarnivalClock({ id }: { id: string }) {
  const key = "myroll.fair." + id;
  const [time, set] = useState(() => {
    try {
      const t = JSON.parse(localStorage.getItem(key) ?? "null");
      if (t?.hour >= 1 && t.hour <= 8 && Math.abs(t.mood) <= 4)
        return { hour: Number(t.hour), mood: Number(t.mood) };
    } catch {}
    return { hour: 1, mood: 0 };
  });
  function update(patch: Partial<typeof time>) {
    const t = { ...time, ...patch };
    set(t);
    try {
      localStorage.setItem(key, JSON.stringify(t));
    } catch {}
  }
  return (
    <div className="fair-clock">
      <select
        aria-label="Час на карнавала"
        value={time.hour}
        onChange={(e) => update({ hour: +e.target.value })}
      >
        {Array.from({ length: 8 }, (_, i) => (
          <option key={i} value={i + 1}>
            Час {i + 1} {events[i + 1] && "· " + events[i + 1]}
          </option>
        ))}
      </select>
      <select aria-label="Настроение" value={time.mood} onChange={(e) => update({ mood: +e.target.value })}>
        {Array.from({ length: 9 }, (_, i) => (
          <option key={i} value={i - 4}>
            Настроение {i > 4 ? "+" : ""}
            {i - 4}
          </option>
        ))}
      </select>
      {Math.abs(time.mood) === 4 && <span>Покана · PDF 60</span>}
    </div>
  );
}
const notesName = "Призмир · бележки на водещия";
const isEdition = (name?: string) => name === bgTitle || name === bookTitle;

function Passage({ text, spot, road }: { text: string; spot: string; road: boolean }) {
  const panel = useRef<HTMLElement>(null);
  const [picked, choose] = useState(-1);
  const entries = road ? roadEntries(text) : [];
  useEffect(() => {
    const el = panel.current;
    if (!el) return;
    el.scrollTop = 0;
    if (!/^[MP]\d+[a-h]$/.test(spot)) return;
    const target = Array.from(el.querySelectorAll("strong,p")).find((p) =>
      p.textContent?.startsWith(spot + ".")
    );
    if (target) {
      target.classList.add("found-room");
      el.scrollTop = Math.max(0, target.getBoundingClientRect().top - el.getBoundingClientRect().top - 10);
    }
  }, [spot, text, picked]);
  return (
    <>
      {entries.length > 0 && (
        <select aria-label="Среща по пътя" value={picked} onChange={(e) => choose(Number(e.target.value))}>
          <option value="-1">Всички срещи · d8</option>
          {entries.map(({ label }, i) => (
            <option key={i} value={i}>
              {i + 1} · {label}
            </option>
          ))}
        </select>
      )}
      <article ref={panel}>
        <SafeMarkdownRenderer body={entries[picked]?.body ?? text} tables />
      </article>
    </>
  );
}

function Reader({
  id,
  area,
  spot,
  file,
  setFile,
  onClose
}: {
  id: string;
  area: string;
  spot: string;
  file: string;
  setFile: (value: string) => void;
  onClose: () => void;
}) {
  const key = locationKey(area, spot);
  const active = locations(area).find(([code]) => code === key);
  const sources = useQuery({ queryKey: ["stage-sources", id], queryFn: () => api.adventureSources(id) });
  const options =
    sources.data?.sources.filter(
      (s) => s.lifecycle_status !== "quarantined" && s.lifecycle_status !== "failed"
    ) ?? [];
  const preferred = language === "bg" ? bgTitle : bookTitle;
  const book =
    options.find((s) => s.id === file) ??
    (area === "midnight" ? options.find((s) => s.title === notesName) : undefined) ??
    options.find((s) => s.title === preferred) ??
    options.find((s) => isEdition(s.title)) ??
    options.find((s) => s.title === notesName) ??
    options[0];
  const toc = useQuery({
    queryKey: ["stage-toc", id, book?.id],
    queryFn: () => api.adventureSource(id, book!.id),
    enabled: !!book
  });
  const aliases = useQuery({ queryKey: ["party-names", id], queryFn: () => api.partyNames(id) });
  const personal = (value: string) => withNames(value, aliases.data?.names);
  const [picked, pick] = useState<number>();
  const [term, type] = useState("");
  const [debounced, setDebounced] = useState("");
  const q = term.trim().toLowerCase();
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(q), 220);
    return () => clearTimeout(timer);
  }, [q]);
  const full = useQuery({
    queryKey: ["stage-find", id, book?.id, debounced],
    queryFn: () => api.searchAdventureSections(id, book!.id, debounced),
    enabled: !!book && q === debounced && !!q
  });
  const sections = toc.data?.sections.filter((s) => s.review_status !== "quarantined") ?? [];
  const edition = isEdition(book?.title) && book?.section_count === 378;
  const hint = edition
    ? sectionFor(sections, area, spot)
    : book?.title === notesName
      ? directorSection(sections, area, spot)
      : undefined;
  const matches = new Set((q === debounced ? full.data?.results : [])?.map((s) => s.section_id));
  const headings = sections.filter((s) => {
    const path = s.heading_path.join(" ");
    return !q || (path + " " + personal(path)).toLowerCase().includes(q);
  });
  const choices = q
    ? [...headings, ...sections.filter((s) => matches.has(s.id) && !headings.includes(s))]
    : sections;
  const missingNote = !q && !hint && picked === undefined && book?.title === notesName && toc.isSuccess;
  const selected = missingNote
    ? undefined
    : (choices.find((s) => s.order_index === picked) ?? (!q ? hint : undefined) ?? choices[0]);
  const text = useQuery({
    queryKey: ["stage-section", id, selected?.id],
    queryFn: () => api.adventureSection(id, selected!.id),
    enabled: !!selected
  });
  const here = !!selected && hint === selected;
  const page = (here ? active?.[2] : null) ?? text.data?.body.match(/\[PDF (\d+)/)?.[1];
  function jump(order?: number) {
    type("");
    pick(order);
  }
  const quick = edition ? related(area) : [];
  const option = (s: (typeof sections)[number]) => (
    <option key={s.id} value={s.order_index}>
      {personal(s.heading.replace(/^[a-z]+(\.[A-Z]\d+)? · /, ""))}
    </option>
  );
  const order = selected?.order_index;
  const links = edition ? sectionLinks(sections, order) : [];
  const groups = [
    { name: "За сцената", rows: quick },
    { name: "Преди игра", rows: [19, 20, 21, 5, 8, 22, 377] },
    {
      name: "Карти за отиграване",
      rows: sections.filter((s) => s.order_index >= 342 && s.order_index <= 373).map((s) => s.order_index)
    },
    { name: "На сцената", rows: [193, 194, 195, 196, 375] },
    { name: "Развръзки", rows: Array.from({ length: 12 }, (_, i) => 288 + i) }
  ]
    .map((g, i) => (i === 0 ? g : { ...g, rows: g.rows.filter((n) => !quick.includes(n)) }))
    .filter((g) => g.rows.length);
  return (
    <aside className="journey-page" aria-label="Бележник на водещия">
      <header>
        <strong>{active ? key + " · " + active[1] : title(area)}</strong>
        {here && !!page && <span className="journey-pdf">PDF {page}</span>}
        <button aria-label="Затвори бележника" onClick={onClose}>
          <X size={16} />
        </button>
      </header>
      {area === "carnival" && <CarnivalClock id={id} />}
      {!!options.length && (
        <>
          <div className="journey-line">
            <select
              aria-label="Източник"
              value={book?.id}
              onChange={(e) => {
                const next = options.find((s) => s.id === e.target.value);
                jump(edition && isEdition(next?.title) ? order : undefined);
                setFile(e.target.value);
              }}
            >
              {options.map((s) => (
                <option value={s.id} key={s.id}>
                  {s.title === bookTitle
                    ? "Оригинал на английски"
                    : s.title === bgTitle
                      ? "Книга на български"
                      : s.title === notesName
                        ? "Моите бележки"
                        : s.title}
                </option>
              ))}
            </select>
            {edition && (
              <select aria-label="Бърз достъп" value="" onChange={(e) => jump(Number(e.target.value))}>
                <option value="" disabled>
                  Още за сцената…
                </option>
                {groups.map((g) => (
                  <optgroup key={g.name} label={g.name}>
                    {g.rows.map((n) => {
                      const s = sections.find((x) => x.order_index === n);
                      return s && option(s);
                    })}
                  </optgroup>
                ))}
              </select>
            )}
          </div>
          <div className="journey-line">
            <input
              aria-label="Търси в книгата"
              type="search"
              placeholder="Търси в заглавията и текста…"
              value={term}
              onChange={(e) => {
                type(e.target.value);
                pick(undefined);
              }}
            />
            {hint && (!here || q) && (
              <button className="journey-back" onClick={() => jump()}>
                Към мястото
              </button>
            )}
          </div>
          <select aria-label="Раздел" value={order ?? ""} onChange={(e) => pick(+e.target.value)}>
            {missingNote && (
              <option value="" disabled>
                Моите бележки…
              </option>
            )}
            {choices.map(option)}
          </select>
        </>
      )}
      {sources.isError || toc.isError || text.isError ? (
        <p>Не успях да заредя раздела.</p>
      ) : !options.length && !sources.isLoading ? (
        <p>Добави Markdown копието си в „Приключения“ към тази кампания.</p>
      ) : missingNote ? (
        <p>За това място няма лична бележка.</p>
      ) : links.length ? (
        <article className="journey-links" key={order}>
          {links.map((s) => (
            <button type="button" key={s.id} onClick={() => jump(s.order_index)}>
              {personal(s.heading)}
            </button>
          ))}
        </article>
      ) : edition && order === 377 && selected && text.data ? (
        <StoryTracker id={id} text={text.data.preview_body} title={selected.heading} />
      ) : text.data ? (
        <Passage
          key={selected?.id}
          text={personal(text.data.preview_body)}
          spot={here ? key : ""}
          road={edition && [77, 137, 182].includes(order ?? -1)}
        />
      ) : q && !full.isFetching && q === debounced ? (
        <p>{full.isError ? "Не успях да потърся в текста." : "Няма съвпадения."}</p>
      ) : (
        <p>Зареждам…</p>
      )}
    </aside>
  );
}

type Props = {
  area: string;
  section: string;
  campaignId: string;
  disabled: boolean;
  go: (dest: string, at: string) => void;
};
export function Journey({ area, section, campaignId, disabled, go }: Props) {
  const [file, setFile] = useState("");
  const [manual, setManual] = useState("");
  const [open, setOpen] = useState(false);
  const spot = section.replace(/^spot-/, "");
  const point = locations(area).find(([key]) => key === locationKey(area, spot));
  useEffect(() => setManual(""), [section]);
  const [dest, anchor] = (manual || String(point?.[3] || routes[area])).split(".");
  const targets = journey[dest]?.overview ? [["all", "Общ изглед"], ...locations(dest)] : locations(dest);
  const at = anchor || String(targets[0][0]);

  return (
    <>
      <div className="house-access journey-route">
        <button
          onClick={() => setOpen(!open)}
          title="Бележник на водещия"
          aria-label="Бележник на водещия"
          aria-expanded={open}
        >
          <BookOpen size={16} />
          {point?.[2] ? " " + point[2] : ""}
        </button>
        <select aria-label="Карта от приключението" value={dest} onChange={(e) => setManual(e.target.value)}>
          {stops
            .filter((k) => k !== area)
            .map((k) => (
              <option value={k} key={k}>
                {title(k)}
              </option>
            ))}
        </select>
        {targets.length > 1 && (
          <select
            aria-label="Вход на следващата карта"
            value={at}
            onChange={(e) => setManual(dest + "." + e.target.value)}
          >
            {targets.map(([k, label]) => (
              <option key={k} value={k}>
                {k === "all" ? label : k + " · " + label}
              </option>
            ))}
          </select>
        )}
        <button type="button" disabled={disabled} title="Отвори при водещия" onClick={() => go(dest, at)}>
          Отвори ↗
        </button>
      </div>
      {open && (
        <Reader
          file={file}
          setFile={setFile}
          key={section}
          area={area}
          spot={spot}
          id={campaignId}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}
