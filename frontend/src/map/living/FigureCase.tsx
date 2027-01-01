import { portraitURL, word, figureName, terms } from "./witchlight/words";
import { HeroFigure } from "./HeroFigure";
import { downfallPieces } from "./catalog";
import { useRef, useEffect, useState, type PointerEvent } from "react";
import { Archive, X } from "lucide-react";
import type { CaseItem, SceneMapToken, Landing } from "../../types";
import "./case.css";

export type CaseControls = {
  items: CaseItem[];
  table: SceneMapToken[];
  pending: boolean;
  error?: string;
  transfer: (token: CaseItem, target?: Landing) => void;
};
export function Portrait({ token: t }: { token: CaseItem }) {
  const source = t.miniature?.startsWith("piece-")? "/api/figures/"+t.miniature+"/portrait" : t.miniature ? "/terrain/case/" + t.miniature + ".webp" : t.asset_url;
  return (
    <span className="case-portrait" style={{ borderColor: t.color }}>
      {t.miniature === "hero" && t.carving ? (
        <HeroFigure design={t.carving} />
      ) : source ? (
        <img src={source} alt="" draggable={false} />
      ) : (
        <b style={{ background: t.color }}>{t.name.slice(0, 1)}</b>
      )}
    </span>
  );
}
export function FigureCase({
  tray,
  drag,
  select,
  onOpen
}: {
  tray: CaseControls;
  onOpen?: (open: boolean) => void;
  drag?: (token: CaseItem, event: PointerEvent<HTMLButtonElement>) => void;
  select?: (token: CaseItem) => void;
}) {
  const [open, setOpen] = useState(false);
  const shelf = useRef<HTMLElement>(null);
  useEffect(() => {
    if (select && open) shelf.current?.scrollIntoView({ block: "nearest" });
  }, [open]);
  useEffect(() => {
    onOpen?.(open);
    return () => onOpen?.(false);
  }, [open, onOpen]);
  const [packing, setPacking] = useState(false);
  const [filter, setFilter] = useState("");
  const items = packing ? tray.table : tray.items;
  const visible = items.filter((t) =>
    [t.name, figureName(t), ...terms(t.cast_key ?? "")]
      .join(" ")
      .toLowerCase()
      .includes(filter.trim().toLowerCase())
  );
  function tab(store: boolean) {
    setPacking(store);
    setFilter("");
  }
  return (
    <>
      <button
        className="case-button"
        type="button"
        aria-label="Кутийка с фигурки"
        aria-expanded={open}
        data-threshold="case"
        onClick={() => {
          tab(!tray.items.length);
          setOpen(!open);
        }}
        title={drag ? "Пусни тук, за да прибереш фигурката" : "Кутийка с фигурки"}
      >
        <Archive size={16} />
        Кутийка · {tray.items.length}
      </button>
      {tray.error && (
        <span className="case-error" role="alert">
          {tray.error}
        </span>
      )}
      {open && (
        <section
          aria-label="Фигурки на кампанията"
          ref={shelf}
          className="case-drawer"
          onKeyDown={(e) => {
            if (e.key === "Escape") setOpen(false);
          }}
        >
          <header>
            <button type="button" aria-pressed={!packing} onClick={() => tab(false)}>
              В кутията · {tray.items.length}
            </button>
            <button type="button" aria-pressed={packing} onClick={() => tab(true)}>
              На картата · {tray.table.length}
            </button>
            <button type="button" aria-label="Затвори кутийката" onClick={() => setOpen(false)}>
              <X size={15} />
            </button>
          </header>
          <div className="case-tools">
            <span>
              {packing
                ? "Натисни, за да прибереш"
                : drag
                  ? "Плъзни върху картата"
                  : "Избери и постави върху картата"}
            </span>
            <input
              type="search"
              value={filter}
              placeholder="Име…"
              aria-label="Търси фигурка"
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
          <div className="case-shelf">
            {visible.map((t) => (
              <button
                type="button"
                key={t.id}
                data-figure={t.id}
                disabled={tray.pending}
                className={!packing && drag ? "case-lift" : ""}
                title={figureName(t)}
                onPointerDown={(e) => {
                  if (!packing && drag && e.button === 0) {
                    drag(t, e);
                    setOpen(false);
                  }
                }}
                onClick={() => {
                  if (packing) tray.transfer(t);
                  else if (select) {
                    select(t);
                    setOpen(false);
                  }
                }}
              >
                <Portrait token={t} />
                <span>{figureName(t)}</span>
                {t.visibility !== "player_visible" && (
                  <small>{t.visibility === "gm_only" ? "Водещ" : "Мъгла"}</small>
                )}
              </button>
            ))}
            {!visible.length && (
              <p>
                {filter
                  ? "Няма съвпадения."
                  : packing
                    ? "Картата е празна."
                    : "Тук ще намериш прибраните фигурки."}
              </p>
            )}
          </div>
        </section>
      )}
    </>
  );
}

const sculpts = { azure: "Маг", red: "Страж с щит", wolf: "Вълк", chest: "Сандък", ...downfallPieces };
type Sculpture = SceneMapToken["miniature"];
export function SculpturePicker({
  value,
  choose,
  carving
}: {
  value: Sculpture;
  choose: (s: Sculpture) => void;
  carving?: SceneMapToken["carving"];
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [term, search] = useState("");
  const match = Object.entries(sculpts).filter(([id, name]) =>
    (id + " " + name + " " + word(name)).toLowerCase().includes(term.trim().toLowerCase())
  );
  return (
    <div className="sculptures">
      <label>
        <span>Фигура в 3D</span>
        <select value={value ?? ""} onChange={(e) => choose((e.target.value || null) as Sculpture)}>
          <option value="">Жетон</option>
          {value?.startsWith("piece-")&&<option value={value}>Оригинална фигурка</option>}
          {carving && <option value="hero">Лична фигурка</option>}
          {Object.entries(sculpts).map(([id, name]) => (
            <option key={id} value={id}>
              {word(name)}
            </option>
          ))}
        </select>
      </label>
      <button
        type="button"
        className="sculpture-open"
        title="Разгледай фигурките"
        aria-label="Разгледай фигурките"
        onClick={() => {
          search("");
          dialog.current?.showModal();
        }}
      >
        {value === "hero" && carving ? (
          <HeroFigure design={carving} />
        ) : value && value !== "hero" ? (
          <img src={portraitURL(value)} alt="" />
        ) : (
          <Archive size={16} />
        )}
      </button>
      <dialog ref={dialog} aria-label="Избери фигурка" className="sculpture-picker">
        <header>
          <strong>Фигурки · {match.length}</strong>
          <input
            type="search"
            value={term}
            onChange={(e) => search(e.target.value)}
            placeholder="Име…"
            aria-label="Търси по модел"
          />
          <button type="button" aria-label="Затвори" onClick={() => dialog.current?.close()}>
            <X size={15} />
          </button>
        </header>
        <div className="case-shelf">
          {match.map(([id, name]) => (
            <button
              type="button"
              key={id}
              data-figure={id}
              aria-pressed={id === value}
              onClick={() => {
                choose(id as Sculpture);
                dialog.current?.close();
              }}
            >
              <span className="case-portrait">
                <img loading="lazy" src={"/terrain/case/" + id + ".webp"} alt="" />
              </span>
              {word(name)}
            </button>
          ))}
        </div>
      </dialog>
    </div>
  );
}
