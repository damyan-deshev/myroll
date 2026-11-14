import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect } from "react";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import { useGmWorkspaceState } from "./App";
import { useUnsavedChanges, confirmDiscardUnsavedChanges } from "./unsavedChanges";
import { WORKSPACE_SELECTION_KEY } from "./workspaceSelection";
import type { Campaign, Session, Scene, RuntimeState } from "./types";

const stamp = { created_at: "2026-11-14", updated_at: "2026-11-14" };
const campaigns: Campaign[] = ["a", "b"].map((id) => ({ ...stamp, id, name: id, description: null }));
const sessions: Session[] = ["a1", "b1", "b2", "b3"].map((id) => ({ ...stamp, id, campaign_id: id[0], title: id, starts_at: null, ended_at: null }));
const scenes: Scene[] = ["a1", "b1", "b2"].map((id) => ({ ...stamp, id: `${id}-scene`, campaign_id: id[0], session_id: id, title: id, summary: null }));
const runtime: RuntimeState = { active_campaign_id: "a", active_campaign_name: "a", active_session_id: "a1", active_session_title: "a1", active_scene_id: "a1-scene", active_scene_title: "a1", updated_at: "2026-11-14" };

function CaptureProbe({ onMount }: { onMount: () => void }) {
  useEffect(onMount, [onMount]);
  return <input aria-label="Working capture" />;
}

function Harness({ dirty = false, onCaptureMount }: { dirty?: boolean; onCaptureMount?: () => void }) {
  const { shared } = useGmWorkspaceState();
  const status = useUnsavedChanges(dirty, "test note");
  return <div>
    <output data-testid="scope">{[shared.selectedCampaignId, shared.selectedSessionId, shared.selectedSceneId].join("/")}</output>
    <output data-testid="ready">{String(shared.workspaceReady)}</output>
    {shared.workspaceReady && onCaptureMount ? <CaptureProbe onMount={onCaptureMount} /> : null}
    <span>{status}</span>
    <button onClick={() => shared.setSelectedCampaignId("b")}>Campaign B</button>
    <button onClick={() => shared.setSelectedSessionId("b2")}>Session B2</button>
    <button onClick={() => shared.setSelectedSessionId("b3")}>Session B3</button>
    <button onClick={() => shared.setSelectedSceneId("b1-scene")}>Scene B1</button>
    <a href="/gm/actors">Actors</a>
    <button onClick={() => confirmDiscardUnsavedChanges()}>Replace editor</button>
  </div>;
}

function mount(dirty = false, onCaptureMount?: () => void) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return { ...render(<QueryClientProvider client={client}><Harness dirty={dirty} onCaptureMount={onCaptureMount} /></QueryClientProvider>), client };
}

beforeEach(() => {
  sessionStorage.clear();
  vi.spyOn(api, "campaigns").mockResolvedValue(campaigns);
  vi.spyOn(api, "runtime").mockResolvedValue(runtime);
  vi.spyOn(api, "sessions").mockImplementation(async (id) => sessions.filter((item) => item.campaign_id === id));
  vi.spyOn(api, "scenes").mockImplementation(async (id) => scenes.filter((item) => item.campaign_id === id));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); sessionStorage.clear(); });

describe("persistent GM workspace", () => {
  it("restores the remembered scene of an inactive session instead of its first scene", async () => {
    const remembered = { ...scenes[1], id: "b1-last", title: "Last scene" };
    vi.mocked(api.sessions).mockResolvedValue(sessions.filter(item => item.campaign_id === "b").map(item => item.id === "b1" ? { ...item, last_scene_id: remembered.id } : item));
    vi.mocked(api.scenes).mockResolvedValue([...scenes.filter(item => item.campaign_id === "b"), remembered]);
    sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify({ campaignId: "b", sessionId: "b1", sceneId: null }));
    mount();
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("b/b1/b1-last"));
    expect(screen.getByTestId("ready")).toHaveTextContent("true");
  });

  it("prefers the live scene when returning to the already active session", async () => {
    const live = { ...scenes[0], id: "a1-live", title: "Current scene" };
    vi.mocked(api.sessions).mockResolvedValue([{ ...sessions[0], last_scene_id: scenes[0].id }]);
    vi.mocked(api.scenes).mockResolvedValue([scenes[0], live]);
    vi.mocked(api.runtime).mockResolvedValue({ ...runtime, active_scene_id: live.id });
    mount();
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("a/a1/a1-live"));
    expect(screen.getByTestId("ready")).toHaveTextContent("true");
  });

  it("retains an inactive campaign across every surface and a fresh query client without activating runtime", async () => {
    const activate = vi.spyOn(api, "activateCampaign");
    mount();
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("a/a1/a1-scene"));
    fireEvent.click(screen.getByText("Campaign B"));
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("b/b1/b1-scene"));
    for (const path of ["/gm/map", "/gm/library", "/gm/adventure", "/gm/actors", "/gm/combat", "/gm/scene", "/gm/floating", "/gm"]) {
      cleanup();
      window.history.replaceState({}, "", path);
      mount();
      await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("b/b1/b1-scene"));
    }
    expect(activate).not.toHaveBeenCalled();
  });

  it("selects only matching/unbound scenes and coordinates explicit scene selection", async () => {
    sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify({ campaignId: "b", sessionId: "b1", sceneId: "b1-scene" }));
    mount();
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("b/b1/b1-scene"));
    fireEvent.click(screen.getByText("Session B2"));
    expect(screen.getByTestId("scope")).toHaveTextContent("b/b2/b2-scene");
    fireEvent.click(screen.getByText("Session B3"));
    expect(screen.getByTestId("scope")).toHaveTextContent("b/b3/");
    fireEvent.click(screen.getByText("Scene B1"));
    expect(screen.getByTestId("scope")).toHaveTextContent("b/b1/b1-scene");
  });

  it("rejects stale persisted IDs against current server lists", async () => {
    sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify({ campaignId: "deleted", sessionId: "b1", sceneId: "b1-scene" }));
    mount();
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("a/a1/a1-scene"));
  });

  it("waits for delayed runtime before choosing a fallback session and scene", async () => {
    let finishRuntime!: (value: RuntimeState) => void;
    vi.mocked(api.runtime).mockReturnValue(new Promise((resolve) => { finishRuntime = resolve; }));
    sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify({ campaignId: "b", sessionId: null, sceneId: null }));
    mount();
    await waitFor(() => expect(api.sessions).toHaveBeenCalledWith("b"));
    expect(screen.getByTestId("scope")).toHaveTextContent("b//");
    await act(async () => finishRuntime({ ...runtime, active_campaign_id: "b", active_session_id: "b2", active_scene_id: "b2-scene" }));
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("b/b2/b2-scene"));
  });

  it("mounts an editor once after delayed scene reconciliation and preserves it during refetch", async () => {
    let finishScenes!: (value: Scene[]) => void;
    vi.mocked(api.scenes).mockReturnValueOnce(new Promise((resolve) => { finishScenes = resolve; }));
    sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify({ campaignId: "b", sessionId: "b1", sceneId: null }));
    const mounted = vi.fn();
    const { client } = mount(false, mounted);
    await waitFor(() => expect(api.sessions).toHaveBeenCalledWith("b"));
    expect(screen.queryByLabelText("Working capture")).not.toBeInTheDocument();
    await act(async () => finishScenes(scenes.filter((scene) => scene.campaign_id === "b")));
    await screen.findByLabelText("Working capture");
    fireEvent.change(screen.getByLabelText("Working capture"), { target: { value: "Keep this event" } });
    await act(async () => { await client.invalidateQueries({ queryKey: ["scenes", "b"] }); });
    expect(screen.getByLabelText("Working capture")).toHaveValue("Keep this event");
    expect(mounted).toHaveBeenCalledTimes(1);
  });

  it("supports an unbound scene when the selected session has no scene", async () => {
    vi.mocked(api.scenes).mockResolvedValue([...scenes.filter((scene) => scene.campaign_id === "b"), { ...stamp, id: "unbound", campaign_id: "b", session_id: null, title: "Unbound", summary: null }]);
    sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify({ campaignId: "b", sessionId: "b1", sceneId: "b1-scene" }));
    mount();
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("b/b1/b1-scene"));
    fireEvent.click(screen.getByText("Session B3"));
    expect(screen.getByTestId("scope")).toHaveTextContent("b/b3/unbound");
  });
});

describe("unsaved editor protection", () => {
  it("blocks local workspace selection, page links, and reload until the GM explicitly discards", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    mount(true);
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("a/a1/a1-scene"));
    fireEvent.click(screen.getByText("Campaign B"));
    expect(screen.getByTestId("scope")).toHaveTextContent("a/a1/a1-scene");
    const linkEvent = new MouseEvent("click", { bubbles: true, cancelable: true, button: 0 });
    screen.getByText("Actors").dispatchEvent(linkEvent);
    expect(linkEvent.defaultPrevented).toBe(true);
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(true);
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("test note"));
    confirm.mockReturnValue(true);
    fireEvent.click(screen.getByText("Campaign B"));
    await waitFor(() => expect(screen.getByTestId("scope")).toHaveTextContent("b/b1/b1-scene"));
  });

  it("removes unload protection after an editor is saved/unmounted", () => {
    const { unmount } = mount(true);
    unmount();
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(false);
  });
});
