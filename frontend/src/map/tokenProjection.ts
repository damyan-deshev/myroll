import {figureName} from "./living/witchlight/words";
import type { CaseItem, PublicMapToken } from "../types";

export function renderTokensFromSceneTokens(tokens: CaseItem[] = []): PublicMapToken[] {
  return tokens.map((token) => ({
    id: token.id,
    miniature: token.miniature,
    carving: token.miniature === "hero" ? token.carving : undefined,
    surface: token.surface,
    entity_id: token.entity_id,
    asset_id: token.asset_id,
    asset_url: token.asset_url,
    name: token.label_visibility === "hidden" ? null : figureName(token),
    x: token.x,
    y: token.y,
    width: token.width,
    height: token.height,
    rotation: token.rotation,
    style: {
      shape: token.shape,
      color: token.color,
      border_color: token.border_color,
      opacity: token.opacity
    },
    status: token.status
  }));
}
