import type { Scene } from "./types";

export type WorkspaceSelection = { campaignId: string | null; sessionId: string | null; sceneId: string | null };
export const WORKSPACE_SELECTION_KEY = "myroll.gm.workspace.v1";
const emptySelection: WorkspaceSelection = { campaignId: null, sessionId: null, sceneId: null };

export function readWorkspaceSelection(): WorkspaceSelection {
  try {
    const value = JSON.parse(sessionStorage.getItem(WORKSPACE_SELECTION_KEY) ?? "null");
    if (!value || !["campaignId", "sessionId", "sceneId"].every((key) => value[key] === null || typeof value[key] === "string")) return emptySelection;
    return { campaignId: value.campaignId, sessionId: value.sessionId, sceneId: value.sceneId };
  } catch {
    return emptySelection;
  }
}

export function storeWorkspaceSelection(value: WorkspaceSelection): void {
  try { sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify(value)); } catch { /* Private browsing/storage restrictions must not break editing. */ }
}

/** A scene may belong to the selected session, or be campaign-wide (unbound). */
export function compatibleWorkspaceScene(scenes: Scene[], sessionId: string | null, preferredIds: Array<string | null | undefined>): Scene | null {
  const compatible = scenes.filter((scene) => scene.session_id === null || scene.session_id === sessionId);
  for (const id of preferredIds) {
    const preferred = compatible.find((scene) => scene.id === id);
    if (preferred) return preferred;
  }
  return compatible.find((scene) => scene.session_id === sessionId) ?? compatible[0] ?? null;
}
