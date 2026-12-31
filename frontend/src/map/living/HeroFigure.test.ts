import { expect, test } from "vitest";
import { parseCarving } from "./HeroFigure";
// @ts-expect-error The Three.js sculptor is a plain JS module like the rest of the table.
import { carveHero } from "./hero.js";

const carving = {
  head: "rabbit",
  hair: "bare",
  hat: "none",
  frame: "regular",
  detail: "patch",
  coat: "jacket",
  hand: "lute",
  back: "none",
  cloth: "#651b35",
  accent: "#d8b35a",
  hair_color: "#ddcda6",
  timber: "#ddcda6"
};
test("the player accepts only known cuts and four pigments", () => {
  expect(parseCarving({ ...carving, privateText: "journal" })).toEqual(carving);
  for (const bad of [
    null,
    {},
    { ...carving, detail: "unknown" },
    { ...carving, coat: "constructor" },
    { ...carving, cloth: "#00f" }
  ]) {
    expect(parseCarving(bad)).toBeUndefined();
  }
});
test("different silhouettes stand on the table and keep their cell footprint", () => {
  const heads = "plain elf horns tusks cat rabbit wolf dragon bird frog antlers mouse".split(" ");
  const hands = "none bow staff sword axe hammer spear daggers wand lute book lantern shield".split(" ");
  const frames = "regular small tall stout".split(" ");
  const backs = "none pack wings tail quiver shield cape".split(" ");
  const hats = "none hood brim point helm turban crown".split(" ");
  const hair = "bare crop bob mane braid braids bun crest".split(" ");
  const coats = "tunic robe cloak armor jacket".split(" ");
  const details = "none beard scarf patch flower plume glasses mask pendant".split(" ");
  for (let i = 0; i < 26; i++) {
    const design = parseCarving({
      ...carving,
      head: heads[i % heads.length],
      hand: hands[i % hands.length],
      frame: frames[i % frames.length],
      hat: hats[i % hats.length],
      back: backs[(i + 2) % backs.length],
      hair: hair[i % hair.length],
      coat: coats[i % coats.length],
      detail: details[i % details.length]
    });
    expect(design).toBeDefined();
    const mesh = carveHero(design);
    const geometry = mesh.geometry;
    const pos = geometry.attributes.position;
    expect(geometry.index.count).toBeGreaterThan(0);
    expect(geometry.attributes.normal.array.every(Number.isFinite)).toBe(true);
    let extent = 0,
      floor = Infinity;
    for (let n = 0; n < pos.count; n++) {
      extent = Math.max(extent, Math.hypot(pos.getX(n), pos.getZ(n)));
      floor = Math.min(floor, pos.getY(n));
    }
    expect(extent).toBeLessThan(0.544);
    expect(Math.abs(floor)).toBeLessThan(0.002);
    geometry.dispose();
    mesh.material.dispose();
  }
});
