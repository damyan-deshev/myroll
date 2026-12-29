import plans from "../../../../bundled/terrain/atlas-v1/plans.json";

export type AtlasId = keyof typeof plans;

export function isAtlas(id: unknown): id is AtlasId {
  return typeof id === "string" && Object.hasOwn(plans, id);
}

export function atlasEntry(id: unknown) {
  if (!isAtlas(id)) return;
  const { title, about, decks } = plans[id];
  return { id, title, about, levels: decks.length + 1, image: `/terrain/atlas-v1/${id}.jpg` };
}

export const atlasIds = Object.keys(plans).filter(isAtlas);
