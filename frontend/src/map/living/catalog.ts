import type { BundledMap } from "../../types";
import plans from "virtual:myroll-atlas";
import themes from "../../../../bundled/terrain/atlas-v1/themes.json";

const themeByKey = new Map(Object.entries(themes));

export type AtlasId = keyof typeof plans;

export function isAtlas(id: unknown): id is AtlasId {
  return typeof id === "string" && Object.hasOwn(plans, id);
}

export function atlasEntry(id: unknown) {
  if (!isAtlas(id)) return;
  return {
    id,
    ...plans[id],
    image: `/terrain/atlas-v1/${id}.jpg`
  };
}

export const atlasIds = Object.keys(plans).filter(isAtlas);

export function catalogEntry(map: BundledMap) {
  const theme = themeByKey.get(map.category_key);
  const entry = atlasEntry(map.terrain);
  const court = map.terrain === "obsidian-v1";
  const group = theme?.group ?? map.category_label;
  const title = entry?.title ?? (court ? "Обсидиановият двор" : map.title);
  const about = entry?.about ?? (court ? "Двор, мост и галерия над лавата" : (theme?.description ?? group));
  const image = entry?.image ?? (court ? "/terrain/obsidian-v1/preview.jpg" : undefined);
  const levels = entry?.levels ?? (court ? 3 : undefined);
  const encounter = entry?.boss ? "Бос" : entry?.crawl ? "Подземие" : "";
  const label = (encounter ? encounter + " · " : "") + (levels ? levels + " нива" : "2D");
  const words = [title, about, label, group, theme?.description, map.title, map.category_label, ...map.tags];
  return {
    map,
    group,
    title,
    about,
    image,
    label,
    levels,
    boss: !!entry?.boss,
    crawl: !!entry?.crawl,
    isNew: !!entry?.isNew,
    searchable: words.join(" ").toLowerCase()
  };
}

export type CatalogEntry = ReturnType<typeof catalogEntry>;

export function catalog(maps: BundledMap[]) {
  // Preserve the published order within each release.
  const order = new Map<string, number>([...atlasIds, "obsidian-v1"].map((id, i) => [id, i]));
  const position = (map: BundledMap) => order.get(map.terrain ?? "") ?? order.size;
  return [...maps].sort((a, b) => position(a) - position(b)).map(catalogEntry);
}

export function rankedMaps(
  items: CatalogEntry[],
  query: string,
  similar: CatalogEntry | null,
  ids?: string[]
) {
  if (!ids) {
    return items.filter((item) =>
      similar
        ? item.map.id !== similar.map.id && item.map.category_key === similar.map.category_key
        : item.searchable.includes(query.toLowerCase())
    );
  }

  const candidates = new Map(items.map((entry) => [entry.map.id, entry]));
  const ranked = ids.flatMap((id) => candidates.get(id) ?? []);
  if (!similar) {
    // Keep literal title lookups predictable in either language.
    const exact = (entry: CatalogEntry) =>
      [entry.title, entry.map.title].some((title) => title.toLowerCase().includes(query.toLowerCase()));
    ranked.sort((a, b) => Number(exact(b)) - Number(exact(a)));
  }
  return ranked.slice(0, 36);
}
