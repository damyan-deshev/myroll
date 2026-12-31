import { describe, expect, it } from "vitest";
import { canonical, withNames, terms } from "./words";

describe("Campaign nicknames", () => {
  it("matches full or short names, including the Bulgarian book and old spellings", () => {
    const names = { Clapperclaw: ["Стар прякор", "Иван"], "Bavlorna Blightstraw": ["Леля"] };
    expect(withNames("Бавлорна Блайтстроу, Бавлорна и Щракоклещ. Кратунчо. Clapperclaw.", names)).toBe(
      "Леля, Леля и Иван. Иван. Иван."
    );
    expect(terms("Clapperclaw")).toContain("Щракоклещ");
    expect(canonical("Bavlorna Blightstraw")).toBe("Бавлорна Блайтстроу");
  });
  it("does not cascade, replace partial words or lose original names on reset", () => {
    const aliases = { "Mister Witch": ["Бърли"], Burly: ["Силач"] };
    expect(withNames("мистър Уич, Бърли, Бърлиев.", aliases)).toBe("Бърли, Силач, Бърлиев.");
    expect(withNames("Бърли", { Burly: ["Силач", null] })).toBe("Бърли");
  });
});
