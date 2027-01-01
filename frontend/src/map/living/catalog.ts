import { word } from "./witchlight/words";
const places=Object.values(import.meta.glob<JourneyIndexByArea>("../../../../bundled/terrain/witchlight/index.json",{eager:true,import:"default"}))[0]??{};
type JourneyIndexByArea=Record<string,JourneyIndex>;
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
export const journeyPieces = {
  elder: "Старият вещер",
  mouse: "Полска мишка",
  ape: "Маймунка",
  bard: "Бард",
  can: "Масльонка",
  cat: "Котка",
  child: "Дете",
  flower: "Глухарче",
  goblin: "Гоблин",
  guard: "Страж",
  hag: "Скабата",
  hand: "Помощник",
  harengon: "Харенгон",
  horse: "Конче",
  light: "Мистър Лайт",
  lion: "Лъв",
  mask: "Марионетка",
  mime: "Мим",
  miner: "Миньор",
  owl: "Бухал",
  queen: "Архфея",
  seer: "Енделин",
  siren: "Русалка",
  snail: "Охлюв",
  snake: "Змия",
  soldier: "Тенекиен войник",
  stag: "Елен",
  swan: "Лебед",
  treefolk: "Дърво",
  unicorn: "Еднорог",
  watch: "Мистър Уич",
  witch: "Чародей",
  wyrm: "Джабъруок"
};
export const downfallPieces = {
  ...journeyPieces,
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
export type JourneyId = `witch-${keyof typeof places}-v1`;
export function isJourney(id: unknown): id is JourneyId {
  return (
    typeof id === "string" &&
    id.startsWith("witch-") &&
    id.endsWith("-v1") &&
    Object.hasOwn(places, id.slice(6, -3))
  );
}
type JourneyIndex = { title: string; overview: boolean; page: number; places: (string | number)[][] };
export const originalJourney: Record<string, JourneyIndex> = places;
export const journey: Record<string, JourneyIndex> = Object.fromEntries(
  Object.entries(originalJourney).map(([k, b]) => [
    k,
    { ...b, title: word(b.title), places: b.places.map(([id, n, ...rest]) => [id, word(String(n)), ...rest]) }
  ])
);
export type PackId = `pack-${string}`;
export function isPack(id:unknown):id is PackId {
  return typeof id==="string" && /^pack-[a-f0-9]{64}-[A-Za-z0-9_-]{1,63}$/.test(id);
}
export type AtlasId =
  | PackId
  | JourneyId
  | BaseId
  | typeof DOWNFALL
  | typeof LAKE
  | typeof HOUSE
  | `relief-${string}-v1`;

function baseId(id: string) {
  return id.replace(/^relief-/, "rise-") as BaseId;
}

export function isAtlas(id: unknown): id is AtlasId {
  if (isPack(id) || isJourney(id) || id === DOWNFALL || id === LAKE || id === HOUSE) return true;
  if (typeof id !== "string") return false;
  const base = baseId(id);
  return Object.hasOwn(plans, base) && (base === id || !!plans[base].landscape);
}

export function atlasEntry(id: unknown) {
  if (!isAtlas(id) || isPack(id)) return;
  if (isJourney(id)) {
    const book = journey[id.slice(6, -3)];
    return {
      id,
      title: book.title,
      about: book.places.map((p) => p[1]).join(" · "),
      image: `/terrain/witchlight/${id}.jpg`,
      levels: 1,
      isNew: true,
      natural: undefined,
      reliefId: undefined,
      boss: false,
      crawl: false
    };
  }
  if (id === HOUSE)
    return {
      id,
      title: "Колибата на Бавлорна · B1–B19",
      about: "Три етажа над езерото · Даунфол",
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
      title: word(id === LAKE ? "Downfall · D1–D19" : "Downfall · D4–D6"),
      about:
        id === LAKE
          ? "Езерото, четирите простора и колибата на Бавлорна"
          : "Фабриката, говорещият мост и дворът на Гълток XIX",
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
  const label = isJourney(map.terrain)
    ? "3D · Вещерска светлина"
    : map.terrain === HOUSE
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
