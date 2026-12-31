import { journey } from "../catalog";
import { word } from "./words";
import type { AdventureSectionSummary } from "../../../types";

export const rooms = [
  "Басейн",
  "Работилница",
  "Платове",
  "Външни стълби",
  "Шкаф",
  "Балкон",
  "Коридор",
  "Гостна",
  "Таен проход",
  "Кабинет",
  "Волиера",
  "Ледник",
  "Кухня",
  "Клетки",
  "Килер",
  "Трапезария",
  "Дестилерия",
  "Спалня",
  "Съкровищница"
];
export const sites = [
  "Проток",
  "Балон",
  "Камъни",
  "Фабрика",
  "Мост",
  "Двор",
  "Езеро",
  "Килии",
  "Арена",
  "Сергия",
  "Дворец",
  "Колиба",
  "Дърво",
  "Гъби",
  "Хижа",
  "Заговорници",
  "Кралска жаба",
  "Котел",
  "Кула"
];
const lakePages = [92, 93, 93, 94, 95, 96, 97, 97, 98, 99, 100, 101, 101, 102, 102, 102, 103, 103, 104];
const housePages = [
  106, 107, 107, 108, 108, 108, 109, 109, 109, 110, 112, 112, 112, 112, 113, 113, 113, 113, 114
];

export function boardTitle(area: string) {
  if (area === "lake") return word("Downfall");
  if (area === "house") return word("Bavlorna’s Cottage");
  return journey[area]?.title;
}
export function places(area: string): (string | number)[][] {
  if (area === "lake") return sites.map((name, i) => ["D" + (i + 1), name, lakePages[i]]);
  if (area === "house") return rooms.map((name, i) => ["B" + (i + 1), name, housePages[i]]);
  return journey[area]?.places ?? [];
}
const closeups: Record<string, string> = {
  eyes: "B2",
  specimens: "B2",
  cistern: "B1",
  tea: "B10",
  hooks: "B13",
  bed: "B18",
  south: "B6",
  garden: "B6",
  mouths: "B16",
  bronze: "B19",
  route: "D12",
  close: "D5"
};
export function locationKey(area: string, spot: string) {
  return (area === "house" || area === "lake") && Object.hasOwn(closeups, spot) ? closeups[spot] : spot;
}
// Zero-based section order in the paired 378-section digital editions. This
// makes a bookmark independent of translation, local names and edition IDs.
const chapters: Record<string, number> = {
  farm: 21,
  carnival: 26,
  prismeer: 64,
  hither: 59,
  way: 74,
  tower: 79,
  telemy: 80,
  toll: 81,
  lake: 82,
  house: 106,
  thither: 129,
  cave: 139,
  oak: 140,
  pool: 141,
  glade: 134,
  loom: 142,
  yon: 174,
  pass: 181,
  henge: 184,
  fires: 185,
  mine: 186,
  horn: 187,
  palace: 222,
  spire: 229,
  midnight: 288
};
const focus: Record<string, Record<string, number>> = {
  carnival: {
    C1: 36,
    C2: 37,
    C3: 38,
    C4: 39,
    C5: 40,
    C6: 41,
    C7: 42,
    C8: 43,
    C9: 44,
    C10: 46,
    C11: 48,
    C12: 47,
    C13: 49,
    C14: 51,
    C15: 52,
    C16: 50
  },
  prismeer: { R1: 59, R2: 129, R3: 174, R4: 222 },
  hither: { H1: 74, H2: 79, H3: 80, H4: 81, H5: 82 },
  way: { Q2: 75, Q3: 76 },
  thither: { T1: 139, T2: 140, T3: 141, T4: 142 },
  yon: { Y1: 181, Y2: 184, Y3: 185, Y4: 186, Y5: 187 },
  pass: { Q2: 182, Q3: 182 },
  glade: { Q2: 137 },
  farm: { Q3: 21 }
};
type Heading = Pick<AdventureSectionSummary, "heading" | "order_index">;
export function sectionFor<T extends Heading>(sections: T[], area: string, spot: string) {
  const code = locationKey(area, spot).match(/^[DBLMP]\d+/)?.[0];
  if (code) return sections.find((s) => s.heading.startsWith(code + "."));
  const n = area === "thither" && /^R\d+$/.test(spot) ? 134 : (focus[area]?.[spot] ?? chapters[area]);
  return sections.find((s) => s.order_index === n);
}

export function directorSection<T extends Heading>(sections: T[], area: string, spot: string) {
  const local = locationKey(area, spot);
  return (
    sections.find((s) => s.heading.startsWith(area + "." + local + " ")) ??
    sections.find((s) => s.heading.startsWith(area + " "))
  );
}
const sectionsByArea: Record<string, number[]> = {
  farm: [21, 295, 19, 20, 24],
  carnival: [19, 20, 21, 24, 25, 31, 34, 53, 54, 55, 56, 57, 58],
  prismeer: [63, 64, 65, 66, 67, 68, 69, 70],
  hither: [61, 62, 72, 73, 74, 75, 76, 77, 83, 84, 128],
  thither: [131, 132, 134, 135, 137, 143, 144, 145, 146, 147, 148, 149, 154, 173],
  yon: [176, 177, 179, 181, 182, 188, 190, 191, 192, 193, 194, 195, 196, 375, 221],
  palace: [224, 225, 226, 227, 228, 230, 231, 256, 288, 289, 290, 291, 292, 293, 294, 295, 296, 297, 298, 299]
};
export function related(area: string) {
  const region = ["way", "tower", "telemy", "toll", "lake", "house"].includes(area)
    ? "hither"
    : ["cave", "oak", "pool", "glade", "loom"].includes(area)
      ? "thither"
      : ["pass", "henge", "fires", "mine", "horn"].includes(area)
        ? "yon"
        : ["spire", "midnight"].includes(area)
          ? "palace"
          : area;
  return sectionsByArea[region] ?? [];
}

// Empty divider pages in the digital editions lead to their playable sections.
// The two print layouts repeat the character cards and the stage lines.
const contents: Record<number, [number, number]> = {
  45: [46, 52],
  95: [96, 105],
  117: [118, 127],
  208: [209, 220],
  243: [244, 252],
  253: [254, 265],
  276: [277, 287],
  341: [342, 373],
  374: [342, 373],
  376: [375, 375]
};
export function sectionLinks<T extends Heading>(sections: T[], order?: number) {
  const range = order === undefined ? undefined : contents[order];
  return range ? sections.filter((s) => s.order_index >= range[0] && s.order_index <= range[1]) : [];
}

// Bulgarian markdown and the English text extraction use different table and
// heading styles. Refuse a partial match so the whole passage stays readable.
export function roadEntries(text: string) {
  const rows = Array.from(
    text.matchAll(/^(?:\| *([1-8]) *\| *([^|\n]+?) *\| *|[ \t]*([1-8])[ \t]{2,}(\S[^\n]*))$/gm)
  ).slice(0, 8);
  if (rows.length !== 8 || rows.some((r, i) => Number(r[1] ?? r[3]) !== i + 1)) return [];
  const labels = rows.map((r) => (r[2] ?? r[4]).trim());
  const headings = Array.from(text.matchAll(/^(\*\*)?(\S[^\n]*?)\1[ \t]*$/gm)).filter(
    (m) => m.index! > rows[7].index!
  );
  const entries = labels.map(
    (label) => headings.find((m) => m[2].toLowerCase() === label.toLowerCase())?.index ?? -1
  );
  if (entries.some((entry, i) => entry < 0 || (i > 0 && entry <= entries[i - 1]))) return [];
  return labels.map((label, i) => ({ label, body: text.slice(entries[i], entries[i + 1]) }));
}
