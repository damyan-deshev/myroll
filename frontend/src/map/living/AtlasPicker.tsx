import { useEffect, useRef, useState } from "react";
import { Layers3, ArrowUpRight, ArrowLeft, ArrowRight, X } from "lucide-react";
import { atlasEntry, atlasIds } from "./catalog";
import { api } from "../../api";
import { LivingMap } from "./LivingMap";
import type { BundledMap } from "../../types";

export function initialLevels() {
  const count = new URLSearchParams(location.search).get("levels");
  return count === "2" || count === "3" ? Number(count) : 0;
}

type Props = {
  maps: BundledMap[];
  disabled: boolean;
  onSelect(map: BundledMap): void;
};

export function AtlasPicker({ maps, disabled, onSelect }: Props) {
  const [levels, setLevels] = useState(initialLevels);
  const [preview, setPreview] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const byTerrain = new Map(maps.map((map) => [map.terrain, map]));
  const entries = atlasIds.flatMap((id) => {
    const map = byTerrain.get(id);
    return map ? [{ ...atlasEntry(id)!, map }] : [];
  });
  if (!entries.length) return null;
  const visible = entries.filter(
    (entry) =>
      entry.levels === levels &&
      [entry.title, entry.about, entry.map.title, entry.map.category_label]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase())
  );
  return (
    <section className="atlas" aria-label="Карти с нива">
      <div className="atlas-top">
        <strong>
          <Layers3 size={18} /> Карти с нива
        </strong>
        {[2, 3].map((n) => (
          <button
            type="button"
            key={n}
            aria-expanded={levels === n}
            onClick={() => {
              setQuery("");
              setLevels(levels === n ? 0 : n);
            }}
          >
            {n} нива <span>{entries.filter((entry) => entry.levels === n).length}</span>
          </button>
        ))}
        {!!levels && (
          <input
            type="search"
            aria-label="Търси в картите с нива"
            placeholder="Карта или маршрут"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        )}
      </div>
      {!!levels && (
        <div key={levels + query} className="atlas-grid">
          {visible.map(({ map, id, title, about, image }, index) => (
            <button
              key={id}
              type="button"
              disabled={disabled}
              className="atlas-card"
              onClick={() => setPreview(index)}
              title={map.title}
            >
              <img src={image} alt="" loading="lazy" width={640} height={400} />
              <strong>
                {title} <ArrowUpRight aria-hidden size={16} />
              </strong>
              <span>{about}</span>
            </button>
          ))}
          {!visible.length && <p className="muted">Няма карти за това търсене.</p>}
        </div>
      )}
      {preview !== null && visible[preview] && (
        <AtlasPreview
          map={visible[preview].map}
          index={preview}
          count={visible.length}
          disabled={disabled}
          onStep={(delta) => setPreview((preview + delta + visible.length) % visible.length)}
          onSelect={() => {
            setPreview(null);
            onSelect(visible[preview].map);
          }}
          onClose={() => setPreview(null)}
        />
      )}
    </section>
  );
}

type PreviewProps = {
  map: BundledMap;
  index: number;
  count: number;
  disabled: boolean;
  onClose(): void;
  onStep(delta: number): void;
  onSelect(): void;
};

function AtlasPreview({ map, index, count, disabled, onClose, onSelect, onStep }: PreviewProps) {
  const entry = atlasEntry(map.terrain)!;
  const dialog = useRef<HTMLDialogElement>(null);
  const [original, setOriginal] = useState(false);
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
          <small>{map.title}</small>
        </div>
        <button onClick={() => setOriginal(!original)} type="button">
          {original ? "3D изглед" : "2D оригинал"}
        </button>
        <button type="button" aria-label="Затвори прегледа" onClick={onClose}>
          <X size={18} />
        </button>
      </header>
      <div className="atlas-stage">
        {original ? (
          <img src={url} alt={map.title} />
        ) : (
          <LivingMap
            demo
            payload={{
              type: "map",
              terrain: map.terrain,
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
        <p>{entry.about}</p>
        <button type="button" className="atlas-select" onClick={onSelect} disabled={disabled}>
          Използвай картата
        </button>
      </footer>
    </dialog>
  );
}
