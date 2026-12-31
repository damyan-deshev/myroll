import glossary from "../../../../../bundled/terrain/witchlight/bg.json";
import characters from "../../../../../bundled/terrain/witchlight/cast.json";
import type { SceneMapToken } from "../../../types";

export type NameHistory = Record<string, (string | null)[]>;
export const cast: Record<string, { label: string; sculpt: string; places: string[]; also?: string[] }> =
  characters;
export const bookTitle = "The Wild Beyond the Witchlight";
export const bgTitle = glossary[bookTitle];
export const language =
  typeof document !== "undefined" && document.documentElement.lang.startsWith("en") ? "en" : "bg";
const bg: Record<string, string> = glossary;
export function word(key: string, lang = language) {
  if (lang === "en") return key.replace(/^[А-Яа-я][^·]+ · (?=[A-Z])/u, "");
  return Object.hasOwn(bg, key) ? bg[key] : key;
}
export function figureName(token: Pick<SceneMapToken, "name" | "nickname" | "miniature">) {
  return token.nickname || (token.miniature ? word(token.name) : token.name);
}
const simple = (label: string) => label.replace(/^(?:[DB]\d+|\d+) · /, "");
export function canonical(key: string) {
  const member = cast[key];
  return member ? simple(word(member.label)) : key;
}
export function terms(key: string): string[] {
  const member = cast[key];
  if (!member) return [];
  return [...new Set([key, simple(word(member.label, "bg")), ...(member.also ?? [])])];
}
// Match only whole names. Do one pass so an alias cannot recursively rename another character.
export function withNames(text: string, names: NameHistory = {}) {
  const changes = new Map<string, string>();
  for (const [key, edits] of Object.entries(names)) {
    const current = edits.at(-1);
    if (current) for (const original of terms(key)) changes.set(original, current);
  }
  if (!changes.size) return text;
  const escaped = Array.from(changes.keys())
    .sort((a, b) => b.length - a.length)
    .map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp("(?<![\\p{L}\\p{N}])(?:" + escaped.join("|") + ")(?![\\p{L}\\p{N}])", "gu");
  return text.replace(re, (m) => changes.get(m) ?? m);
}
