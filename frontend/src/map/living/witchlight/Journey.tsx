import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, X } from "lucide-react";
import { SafeMarkdownRenderer } from "../../../SafeMarkdownRenderer";
import { api } from "../../../api";
import { language, word, withNames, bgTitle, bookTitle } from "./words";
import { journey, originalJourney } from "../catalog";
import "./journey.css";

const routes: Record<string, string> = {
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
const stops = Object.keys(routes).filter((k) => k !== "house");
const title = (key: string) => (key === "lake" ? word("Downfall") + " · D1" : journey[key]?.title);
const locations = (key: string) => (key === "lake" ? [["D1", "Проток"]] : journey[key].places);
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
const sourceName = bookTitle;
const notesName = "Призмир · бележки на водещия";
const reference: Record<string, string> = {
  way: "Arrival in Hither",
  pass: "Amidor and Gleam",
  glade: "Fairy Rings",
  house: "Bavlorna’s Cottage",
  lake: "Downfall",
  palace: "Palace of Heart’s Desire",
  spire: "Palace of Heart’s Desire",
  prismeer: "A Domain Divided",
  carnival: "Carnival Map"
};
function Reader({
  id,
  area,
  spot,
  onClose
}: {
  id: string;
  area: string;
  spot: string;
  onClose: () => void;
}) {
  const active = journey[area]?.places.find(([code]) => code === spot);
  const page = active?.[2] ?? journey[area]?.page;
  const sources = useQuery({ queryKey: ["stage-sources", id], queryFn: () => api.adventureSources(id) });
  const [file, setFile] = useState("");
  const options = sources.data?.sources.filter((s) => s.lifecycle_status !== "quarantined") ?? [];
  const english = options.find((s) => s.title === sourceName);
  const preferred = language === "bg" ? bgTitle : sourceName;
  const book =
    options.find((s) => s.id === file) ??
    options.find((s) => s.title === (area === "midnight" ? notesName : preferred)) ??
    options.find((s) => s.title === notesName) ??
    options[0];
  const toc = useQuery({
    queryKey: ["stage-toc", id, book?.id],
    queryFn: () => api.adventureSource(id, book!.id),
    enabled: !!book
  });
  const [picked, setPicked] = useState("");
  const [term, setTerm] = useState("");
  const sections = toc.data?.sections.filter((s) => s.review_status !== "quarantined") ?? [];
  const areaCode = spot.match(/^[DBLMP]\d+/)?.[0];
  const aliases = useQuery({ queryKey: ["party-names", id], queryFn: () => api.partyNames(id) });
  const personal = (value: string) => withNames(value, aliases.data?.names);
  const original = useQuery({
    queryKey: ["stage-toc", id, english?.id],
    queryFn: () => api.adventureSource(id, english!.id),
    enabled: !!english && book?.title === bgTitle
  });
  const translated = book?.title === bgTitle;
  const origin = translated ? (original.data?.sections ?? []) : sections;
  const name = String(originalJourney[area]?.places.find(([code]) => code === spot)?.[1] ?? "")
    .split(" · ")
    .at(-1);
  const byTitle = (q?: string) =>
    q ? origin.find((s) => s.heading.toLowerCase() === q.toLowerCase()) : undefined;
  const source =
    (areaCode && origin.find((s) => s.heading.startsWith(areaCode + "."))) ||
    byTitle(name) ||
    byTitle(
      ({ "hither.H1": "Arrival in Hither", "yon.Y1": "Amidor and Gleam" } as Record<string, string>)[
        area + "." + spot
      ]
    ) ||
    (area === "thither" && /^R\d+$/.test(spot) ? byTitle("Fairy Rings") : undefined) ||
    byTitle(reference[area]) ||
    byTitle(originalJourney[area]?.title);
  const hint =
    book?.title === notesName
      ? (sections.find((s) => s.heading.startsWith(area + "." + spot + " ")) ??
        sections.find((s) => s.heading.startsWith(area + " ")))
      : sections.find((s) => s.order_index === source?.order_index);
  const choices = sections.filter((s) => {
    const path = s.heading_path.join(" ");
    return (path + " " + personal(path)).toLowerCase().includes(term.toLowerCase());
  });
  const selected = choices.find((s) => s.id === picked) ?? ((!term && hint) || choices[0]);
  const text = useQuery({
    queryKey: ["stage-section", id, selected?.id],
    queryFn: () => api.adventureSection(id, selected!.id),
    enabled: !!selected
  });
  return (
    <aside className="journey-page" aria-label="Бележник на водещия">
      <header>
        <strong>
          {active?.[1] ?? (area === "house" ? "Бавлорна" : title(area))}
          {page ? " · PDF " + page : ""}
        </strong>
        <button aria-label="Затвори бележника" onClick={onClose}>
          <X size={16} />
        </button>
      </header>
      {area === "carnival" && <CarnivalClock id={id} />}
      {options.length > 0 && (
        <>
          <select
            aria-label="Източник"
            value={book?.id}
            onChange={(e) => {
              setFile(e.target.value);
              setTerm("");
              setPicked("");
            }}
          >
            {options.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title === sourceName ? "Оригинал на английски" : s.title}
              </option>
            ))}
          </select>
          <input
            aria-label="Търси заглавие"
            placeholder="Търси в съдържанието…"
            value={term}
            onChange={(e) => {
              setTerm(e.target.value);
              setPicked("");
            }}
          />
          <select aria-label="Раздел" value={selected?.id ?? ""} onChange={(e) => setPicked(e.target.value)}>
            {choices.map((s) => (
              <option value={s.id} key={s.id}>
                {personal(s.heading.replace(/^[a-z]+(\.[A-Z]\d+)? · /, ""))}
              </option>
            ))}
          </select>
        </>
      )}
      {sources.isError || toc.isError || text.isError ? (
        <p>Не успях да заредя раздела.</p>
      ) : !options.length && !sources.isLoading ? (
        <p>Добави Markdown копието си в „Приключения“ към тази кампания.</p>
      ) : (
        <article key={selected?.id}>
          {text.data?.body ? (
            <SafeMarkdownRenderer body={personal(text.data.preview_body)} />
          ) : selected ? (
            "…"
          ) : term ? (
            "Няма съвпадения."
          ) : (
            ""
          )}
        </article>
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
  const [manual, setManual] = useState("");
  const [open, setOpen] = useState(false);
  const spot = section.replace(/^spot-/, "");
  const point = journey[area]?.places.find(([key]) => key === spot);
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
        <Reader key={section} area={area} spot={spot} id={campaignId} onClose={() => setOpen(false)} />
      )}
    </>
  );
}
