import type { BundledMap } from "../../types";
import plans from "virtual:myroll-atlas";
import landscapes from "../../../../bundled/terrain/atlas-v1/landscapes.json";
import themes from "../../../../bundled/terrain/atlas-v1/themes.json";

const themeByKey = new Map(Object.entries(themes));

type BaseId = keyof typeof plans;
export const DOWNFALL = "downfall-v1";
export const LAKE = "downfall-lake-v1";
export const HOUSE = "bavlorna-v1";
export const housePieces = {
  hat: "Darkmantle",
  ooze: "Желатинов цилиндър",
  pad: "Лилия",
  flies: "Мухи",
  wasps: "Оси",
  dragon: "Sir Talavar",
  frogs: "Жаби",
  bavlorna: "Бавлорна",
  charm: "Charm",
  lornling: "Lornling",
  fallen: "Издъхващ lornling",
  gloam: "Gloam",
  bird: "Пратеник",
  chef: "Bloody Toes",
  vulture: "Лешояд",
  satyr: "Vansel",
  campestri: "Campestri",
  wisp: "Блуждаещ огън",
  twig: "Изсъхнало растение",
  shadow: "Сянката на Charm",
  mannequin: "Манекен",
  skull: "Еленов череп"
};
export const lakePieces = {
  mender: "Шивач",
  toad: "Гигантска жаба",
  boulder: "Galeb duhr",
  merrow: "Merrow",
  merchant: "Търговец",
  sentry: "Страж",
  barkless: "Big Barkless",
  sprite: "Фея",
  elf: "Octavian"
};
export const downfallPieces = {
  ...lakePieces,
  ...housePieces,
  clapperclaw: "Clapperclaw",
  ickrind: "Duke Ickrind",
  ember: "Въглен",
  "old-king": "Бивш монарх",
  gullop: "Gullop XIX",
  snoodle: "Snoodle",
  knight: "Рицар",
  courtier: "Придворен",
  harpist: "Арфист"
};
export function isDownfallPiece(key: unknown): key is keyof typeof downfallPieces {
  return typeof key === "string" && Object.hasOwn(downfallPieces, key);
}
export type AtlasId = BaseId | typeof DOWNFALL | typeof LAKE | typeof HOUSE | `relief-${string}-v1`;

function baseId(id: string) {
  return id.replace(/^relief-/, "rise-") as BaseId;
}

export function isAtlas(id: unknown): id is AtlasId {
  if (id === DOWNFALL || id === LAKE || id === HOUSE) return true;
  if (typeof id !== "string") return false;
  const base = baseId(id);
  return Object.hasOwn(plans, base) && (base === id || !!plans[base].landscape);
}

export function atlasEntry(id: unknown) {
  if (!isAtlas(id)) return;
  if (id === HOUSE)
    return {
      id,
      title: "Колибата на Бавлорна · B1–B19",
      about: "Три етажа над езерото · Downfall",
      image: "/terrain/downfall-v1/cottage.jpg",
      levels: 3,
      isNew: true,
      natural: undefined,
      reliefId: undefined,
      boss: false,
      crawl: false
    };
  if (id === DOWNFALL || id === LAKE)
    return {
      id,
      title: id === LAKE ? "Downfall · D1–D19" : "Downfall · D4–D6",
      about:
        id === LAKE
          ? "Езерото, четирите простора и колибата на Бавлорна"
          : "Фабриката, говорещият мост и дворът на Gullop XIX",
      image: id === LAKE ? "/terrain/downfall-v1/lake.jpg" : "/terrain/downfall-v1/preview.jpg",
      levels: 2,
      isNew: true,
      natural: undefined,
      reliefId: undefined,
      boss: false,
      crawl: false
    };
  const base = baseId(id);
  const plan = plans[base];
  const natural = plan.landscape ? landscapes[plan.landscape] : undefined;
  const reliefId = natural ? (base.replace(/^rise-/, "relief-") as AtlasId) : undefined;
  return {
    id,
    ...plan,
    reliefId,
    natural: natural && {
      group: natural[0],
      about: natural[1],
      image: `/terrain/atlas-v1/${reliefId}.jpg`,
      label: "Релеф"
    },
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
  const label =
    map.terrain === HOUSE
      ? "3D · B1–B19"
      : map.terrain === LAKE
        ? "3D · D1–D19"
        : map.terrain === DOWNFALL
          ? "3D · D4–D6"
          : (encounter ? encounter + " · " : "") + (levels ? levels + " нива" : "2D");
  const words = [
    entry?.natural?.group,
    entry?.natural?.about,
    entry?.natural?.label,
    title,
    about,
    label,
    group,
    theme?.description,
    map.title,
    map.category_label,
    ...map.tags
  ];
  return {
    map,
    natural: entry?.natural,
    reliefId: entry?.reliefId,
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
