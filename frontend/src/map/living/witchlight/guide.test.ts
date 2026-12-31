import { describe, expect, it } from "vitest";
import { journey } from "../catalog";
import { directorSection, places, related, roadEntries, sectionFor, sectionLinks } from "./guide";

const areas = [...Object.keys(journey), "house", "lake"];
const lengths = { D: 19, B: 19, L: 17, M: 22, P: 51 };
const codes = Object.entries(lengths).flatMap(([prefix, count]) =>
  Array.from({ length: count }, (_, i) => prefix + (i + 1))
);
const sections = Array.from({ length: 378 }, (_, i) => ({
  order_index: i,
  heading: (codes[i] ?? "other") + ". Place"
}));
describe("Witchlight digital book", () => {
  it("finds all keyed rooms and their subareas across boards", () => {
    const seen = new Set<string>(),
      subareas = new Set<string>();
    for (const area of areas)
      for (const [key] of places(area)) {
        const spot = String(key),
          section = sectionFor(sections, area, spot);
        expect(section, area + "." + spot).toBeDefined();
        if (!/^[DBLMP]\d/.test(spot)) continue;
        const code = spot.replace(/[a-h]$/, "");
        expect(section!.heading).toBe(code + ". Place");
        seen.add(code);
        if (/^(M4|P14|P40|P48)[a-h]$/.test(spot)) subareas.add(spot);
      }
    expect(seen).toEqual(new Set(codes));
    expect(subareas.size).toBe(22);
  });
  it("connects both openings, roads, the mirror and endings", () => {
    for (const [area, spot, n] of [
      ["farm", "Q1", 21],
      ["carnival", "C1", 36],
      ["carnival", "C9", 44],
      ["way", "Q2", 75],
      ["way", "Q3", 76],
      ["glade", "Q2", 137],
      ["pass", "Q2", 182]
    ] as const)
      expect(sectionFor(sections, area, spot)?.order_index).toBe(n);
    expect(related("farm")).toContain(295);
    expect(related("carnival")).toEqual(expect.arrayContaining([20, 21, 58]));
    expect(related("spire")).toEqual(expect.arrayContaining([288, 295, 299]));
    expect(related("house")).toContain(77);
    expect(sectionFor(sections, "house", "eyes")?.heading).toBe("B2. Place");
    expect(sectionFor(sections, "lake", "close")?.heading).toBe("D5. Place");
  });
  it("keeps scene notes separate from the book and indexes only available entries", () => {
    const notes = ["house · Cottage", "house.B2 · Eyes"].map((heading, order_index) => ({
      heading,
      order_index
    }));
    expect(directorSection(notes, "house", "eyes")).toBe(notes[1]);
    expect(directorSection(notes, "house", "B3")).toBe(notes[0]);
    expect(directorSection(notes, "farm", "Q1")).toBeUndefined();
    expect(sectionLinks(sections, 374)).toHaveLength(32);
    expect(sectionLinks(sections, 376)).toEqual([sections[375]]);
    expect(
      sectionLinks(
        sections.filter((s) => s.order_index !== 120),
        117
      )
    ).toHaveLength(9);
  });
  it("extracts a whole d8 table in each edition or falls back to the full chapter", () => {
    const labels = Array.from({ length: 8 }, (_, i) => "Спирка " + (i + 1));
    for (const md of [true, false]) {
      const table = labels
        .map((s, i) => (md ? "| " + (i + 1) + " | " + s + " |" : "    " + (i + 1) + "       " + s))
        .join("\n");
      const text =
        table +
        "\n\n" +
        labels.map((s, i) => (md ? "**" + s + "**" : s.toUpperCase()) + "\n\nScene " + i).join("\n\n");
      const result = roadEntries(text);
      expect(result.map((r) => r.label)).toEqual(labels);
      expect(result[0].body).toContain("Scene 0");
      expect(result[0].body).not.toContain("Scene 1");
      expect(result[7].body).toContain("Scene 7");
      expect(roadEntries(text.slice(0, text.lastIndexOf(" 8")))).toEqual([]);
    }
  });
});
