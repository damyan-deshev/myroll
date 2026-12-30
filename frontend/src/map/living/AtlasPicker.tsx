import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Layers3, ArrowUpRight, ArrowLeft, ArrowRight, Search, Images, X } from "lucide-react";
import { catalog, rankedMaps, type CatalogEntry } from "./catalog";
import { api } from "../../api";
import { LivingMap } from "./LivingMap";
import type { BundledMap } from "../../types";

export function initialLevels() {
  const count = new URLSearchParams(location.search).get("levels");
  return count && /^(?:[2-6]|tall|new|all|boss|crawl|relief|falls)$/.test(count) ? count : "";
}

type Props = {
  maps: BundledMap[];
  disabled: boolean;
  onSelect(map: BundledMap, living: boolean, relief: boolean): void;
};

function useMapSearch(packId: string | undefined, query: string, similar?: string) {
  const [delayed, setDelayed] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setDelayed(query), 270);
    return () => window.clearTimeout(timer);
  }, [query]);
  const active = !!packId && (!!similar || query.length >= 2);
  const result = useQuery({
    queryKey: ["map-search", packId, query, similar],
    enabled: active && (!!similar || delayed === query),
    queryFn: ({ signal }) =>
      api.searchBundledMaps(packId!, similar ? { similar_to: similar } : { query }, signal),
    staleTime: 300000,
    refetchOnWindowFocus: false,
    refetchInterval: (state) => (state.state.data?.indexing && !state.state.error ? 4000 : false),
    retry: false
  });
  return {
    pending: active && result.isPending,
    indexing: result.data?.indexing,
    ids: result.data?.available ? result.data.ids : undefined
  };
}

export function AtlasPicker({ maps, disabled, onSelect }: Props) {
  const [levels, setLevels] = useState(() => {
    const key = initialLevels();
    return key === "falls" ? "relief" : Number(key) >= 4 ? "tall" : key;
  });
  const [floorCount, setFloorCount] = useState(() => (Number(initialLevels()) >= 4 ? initialLevels() : ""));
  const [group, setGroup] = useState(() => (initialLevels() === "falls" ? "Водопади" : ""));
  const [previewId, setPreviewId] = useState(() =>
    initialLevels() ? new URLSearchParams(location.search).get("asset") : null
  );
  const [query, setQuery] = useState("");
  const [similar, setSimilar] = useState<CatalogEntry | null>(null);
  const entries = useMemo(() => catalog(maps), [maps]);
  const term = query.trim();
  const search = useMapSearch(levels ? maps[0]?.pack_id : undefined, term, similar?.map.id);
  if (!entries.length) return null;
  const tabs = [
    { key: "new", name: "Нови", items: entries.filter((e) => e.isNew) },
    { key: "relief", name: "Релеф", items: entries.filter((e) => e.natural) },
    { key: "2", name: "2 нива", items: entries.filter((e) => e.levels === 2) },
    { key: "3", name: "3 нива", items: entries.filter((e) => e.levels === 3) },
    { key: "tall", name: "4+ нива", items: entries.filter((e) => (e.levels ?? 0) >= 4) },
    { key: "boss", name: "Босове", items: entries.filter((e) => e.boss) },
    { key: "crawl", name: "Подземия", items: entries.filter((e) => e.crawl) },
    { key: "all", name: "Всички", items: entries }
  ] as const;
  const tab = tabs.find((tab) => tab.key === levels);
  const scope = levels && !tab?.items.length ? "all" : levels;
  const current = scope === "all" ? entries : (tab?.items ?? []);
  const counts = [...new Set(current.flatMap((e) => e.levels ?? []))].sort((a, b) => a - b);
  const selected =
    floorCount && counts.includes(Number(floorCount))
      ? current.filter((e) => e.levels === Number(floorCount))
      : current;
  const preferRelief = scope === "relief" || (!floorCount && (scope === "all" || scope === "new"));
  const groups = new Map<string, CatalogEntry[]>();
  for (const item of selected) {
    const entry =
      preferRelief && item.natural
        ? { ...item, ...item.natural, group: scope === "relief" ? item.natural.group : item.group }
        : item;
    if (!groups.has(entry.group)) groups.set(entry.group, []);
    groups.get(entry.group)!.push(entry);
  }
  if (scope === "relief" && groups.has("Водопади")) {
    const ordered = [...groups].sort(
      ([a], [b]) => Number(b === "Водопади") - Number(a === "Водопади") || a.localeCompare(b, "bg")
    );
    groups.clear();
    for (const [key, items] of ordered) groups.set(key, items);
  }
  const candidates = group ? (groups.get(group) ?? []) : [...groups.values()].flat();
  const searching = !!term || !!similar;
  const visible = search.pending
    ? []
    : searching
      ? rankedMaps(candidates, term, similar, search.ids)
      : candidates;
  const preview = previewId ? visible.findIndex((entry) => entry.map.id === previewId) : -1;
  function closePreview() {
    setPreviewId(null);
    const url = new URL(location.href);
    if (url.searchParams.has("asset")) {
      url.searchParams.delete("asset");
      url.searchParams.delete("pack");
      history.replaceState(history.state, "", url);
    }
  }
  return (
    <section className="atlas" aria-label="Атлас на картите">
      <div className="atlas-top">
        <strong>
          <Layers3 size={18} /> Атлас на картите
        </strong>
        {tabs
          .filter((tab) => tab.items.length)
          .map(({ key, name, items }) => (
            <button
              type="button"
              key={key}
              aria-expanded={scope === key}
              onClick={() => {
                setGroup("");
                setFloorCount("");
                setLevels(scope === key ? "" : key);
              }}
            >
              {name} <span>{items.length}</span>
            </button>
          ))}
      </div>
      {levels && (
        <>
          <div className="atlas-filters">
            {similar ? (
              <button
                className="atlas-similar"
                type="button"
                onClick={() => setSimilar(null)}
                aria-label="Изчисти сходството"
              >
                <Images size={16} /> <span>Подобни на „{similar.title}“</span> <X size={15} />
              </button>
            ) : (
              <label className="atlas-search">
                <Search size={16} aria-hidden />
                <input
                  type="search"
                  aria-label="Търси по описание или име"
                  maxLength={300}
                  placeholder="Например „мост над лава“"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
            )}
            {scope !== "relief" && counts.length > 1 && (
              <select
                aria-label="Брой нива"
                value={floorCount}
                onChange={(e) => {
                  setFloorCount(e.target.value);
                  setGroup("");
                }}
              >
                <option value="">Всички нива</option>
                {counts.map((n) => (
                  <option key={n} value={n}>
                    {n} нива
                  </option>
                ))}
              </select>
            )}
            <select aria-label="Атмосфера" value={group} onChange={(e) => setGroup(e.target.value)}>
              <option value="">Всички теми · {selected.length}</option>
              {[...groups].map(([key, values]) => (
                <option key={key} value={key}>
                  {key} · {values.length}
                </option>
              ))}
            </select>
          </div>
          {searching && (
            <div role="status" className="atlas-status">
              {search.pending
                ? "Търся в картите…"
                : search.indexing
                  ? "Индексирам картите · търсене по име"
                  : search.ids
                    ? "По сходство"
                    : similar
                      ? "От същата категория"
                      : "По име и описание"}
              {!search.pending && <span>{visible.length}</span>}
            </div>
          )}
          <div
            key={JSON.stringify([levels, floorCount, group, term, similar?.map.id])}
            className="atlas-grid"
            aria-busy={search.pending}
          >
            {visible.map(({ map, title, about, image, label, group: theme }, index) => (
              <Fragment key={map.id}>
                {!searching && !group && visible[index - 1]?.group !== theme && (
                  <h4 className="atlas-group">
                    {theme}
                    <span>{groups.get(theme)?.length}</span>
                  </h4>
                )}
                <button
                  type="button"
                  disabled={disabled}
                  className="atlas-card"
                  onClick={() => setPreviewId(map.id)}
                  title={map.title}
                >
                  <div className="atlas-art">
                    <img
                      src={image ?? api.bundledMapPreviewUrl(map.pack_id, map.id)}
                      alt=""
                      loading="lazy"
                      width={640}
                      height={400}
                    />
                    <small>{label}</small>
                  </div>
                  <strong>
                    {title} <ArrowUpRight aria-hidden size={16} />
                  </strong>
                  <span>{about}</span>
                </button>
              </Fragment>
            ))}
            {!visible.length && !search.pending && <p className="muted">Няма карти за това търсене.</p>}
          </div>
        </>
      )}
      {preview >= 0 && visible[preview] && (
        <AtlasPreview
          entry={entries.find((item) => item.map.id === previewId)!}
          preferRelief={preferRelief}
          index={preview}
          count={visible.length}
          disabled={disabled}
          onStep={(delta) =>
            setPreviewId(visible[(preview + delta + visible.length) % visible.length].map.id)
          }
          onSelect={(living, relief) => {
            closePreview();
            onSelect(visible[preview].map, living, relief);
          }}
          onSimilar={() => {
            setSimilar(visible[preview]);
            closePreview();
            setQuery("");
            setGroup("");
          }}
          onClose={closePreview}
        />
      )}
    </section>
  );
}

type PreviewProps = {
  entry: CatalogEntry;
  onSimilar(): void;
  index: number;
  count: number;
  disabled: boolean;
  onClose(): void;
  onStep(delta: number): void;
  preferRelief: boolean;
  onSelect(living: boolean, relief: boolean): void;
};

function AtlasPreview({
  entry,
  preferRelief,
  index,
  count,
  disabled,
  onClose,
  onSelect,
  onStep,
  onSimilar
}: PreviewProps) {
  const { map } = entry;
  const dialog = useRef<HTMLDialogElement>(null);
  const [original, setOriginal] = useState(false);
  const [showRelief, setRelief] = useState(preferRelief);
  const relief = !!entry.reliefId && showRelief;
  const url = api.bundledMapPreviewUrl(map.pack_id, map.id);
  useEffect(() => {
    const current = dialog.current!;
    current.showModal();
    return () => current.close();
  }, []);
  return (
    <dialog
      className="atlas-preview"
      ref={dialog}
      aria-label="Преглед на карта"
      onCancel={onClose}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") onStep(-1);
        if (e.key === "ArrowRight") onStep(1);
      }}
    >
      <header>
        <div>
          <strong>{entry.title}</strong>
          <small>{entry.image ? map.title : entry.group}</small>
        </div>
        {entry.reliefId ? (
          <nav aria-label="Изглед на картата">
            <button type="button" aria-pressed={original} onClick={() => setOriginal(true)}>
              2D оригинал
            </button>
            <button
              type="button"
              aria-pressed={!original && relief}
              onClick={() => {
                setOriginal(false);
                setRelief(true);
              }}
            >
              Релеф
            </button>
            <button
              type="button"
              aria-pressed={!original && !relief}
              onClick={() => {
                setOriginal(false);
                setRelief(false);
              }}
            >
              3D · {entry.levels} нива
            </button>
          </nav>
        ) : (
          entry.image && (
            <button onClick={() => setOriginal(!original)} type="button">
              {original ? "3D изглед" : "2D оригинал"}
            </button>
          )
        )}
        <button type="button" aria-label="Затвори прегледа" onClick={onClose}>
          <X size={18} />
        </button>
      </header>
      <div className="atlas-stage">
        {original || !entry.image ? (
          <img src={url} alt={map.title} />
        ) : (
          <LivingMap
            demo
            payload={{
              type: "map",
              terrain: relief ? entry.reliefId : map.terrain,
              scene_map_id: map.id,
              map_id: map.id,
              asset_id: map.id,
              asset_url: url,
              width: map.width,
              height: map.height,
              title: entry.title,
              fit_mode: "fit",
              grid: {
                type: "square",
                visible: false,
                size_px: map.grid.px_per_cell,
                offset_x: 0,
                offset_y: 0,
                color: "#ffffff",
                opacity: 0.4
              }
            }}
          />
        )}
      </div>
      <footer>
        {count > 1 && (
          <>
            <button type="button" aria-label="Предишна карта" onClick={() => onStep(-1)}>
              <ArrowLeft size={17} />
            </button>
            <small>
              {index + 1} / {count}
            </small>
            <button type="button" aria-label="Следваща карта" onClick={() => onStep(1)}>
              <ArrowRight size={17} />
            </button>
          </>
        )}
        <p>{relief && !original ? entry.natural?.about : entry.about}</p>
        <button type="button" onClick={onSimilar}>
          <Images size={16} /> Подобни
        </button>
        <button
          type="button"
          className="atlas-select"
          onClick={() => onSelect(!!entry.image && !original, relief)}
          disabled={disabled}
        >
          Използвай картата · {original || !entry.image ? "2D" : relief ? "Релеф" : "3D"}
        </button>
      </footer>
    </dialog>
  );
}
