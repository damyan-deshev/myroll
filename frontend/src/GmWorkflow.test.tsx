import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GmWorkflow, workflowLocation } from "./GmWorkflow";
import { useGmWorkspaceState } from "./App";
import { api } from "./api";
import type { Campaign, Scene, Session } from "./types";
import { WORKSPACE_SELECTION_KEY } from "./workspaceSelection";

const stamp = { created_at: "2026-11-14T12:00:00Z", updated_at: "2026-11-14T12:00:00Z" };
const campaignA: Campaign = { ...stamp, id: "a", name: "Campaign A", description: null };
const campaignB: Campaign = { ...stamp, id: "b", name: "Campaign B", description: null };
const sessionA: Session = { ...stamp, id: "a1", campaign_id: "a", title: "Session A", starts_at: null, ended_at: null };
const sessionB: Session = { ...sessionA, id: "b1", campaign_id: "b", title: "Session B" };

const panels = {
  Map: () => <p>Map tool</p>, Notes: () => <p>Notes tool</p>, Assets: () => <p>Assets tool</p>, Actors: () => <p>Actors tool</p>,
  Combat: () => <p>Combat tool</p>, Scribe: () => <p>Scribe tool</p>, Adventure: () => <p>Adventure tool</p>,
  Player: () => <p>Public display</p>, Storage: () => <p>Archive tool</p>, Backend: () => <p>Diagnostics tool</p>
};

let serverCampaigns: Campaign[];
let serverSessions: Session[];
let serverScenes: Scene[];

function Harness() {
  return <GmWorkflow state={useGmWorkspaceState()} panels={panels} />;
}

function mount(path = "/gm/prep") {
  window.history.replaceState({}, "", path);
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity }, mutations: { retry: false } } });
  return { ...render(<QueryClientProvider client={queryClient}><Harness /></QueryClientProvider>), queryClient };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { resolve, promise };
}

async function openCreation(name: "Нова кампания" | "Нова сесия") {
  const button = await screen.findByRole("button", { name });
  // The dropdown can render before the working-context reconciliation has settled.
  await waitFor(() => expect(button).toBeEnabled());
  fireEvent.click(button);
  return screen.findByLabelText("Име");
}

beforeEach(() => {
  // Node's experimental Web Storage can shadow jsdom's localStorage.
  vi.stubGlobal("localStorage", window.sessionStorage);
  sessionStorage.clear(); window.localStorage.clear();
  serverCampaigns = [campaignA, campaignB]; serverSessions = [sessionA, sessionB]; serverScenes = [];
  vi.spyOn(window, "confirm").mockReturnValue(false);
  vi.spyOn(api, "campaigns").mockImplementation(async () => [...serverCampaigns]);
  vi.spyOn(api, "sessions").mockImplementation(async (id) => serverSessions.filter(item => item.campaign_id === id));
  vi.spyOn(api, "scenes").mockImplementation(async (id) => serverScenes.filter(item => item.campaign_id === id));
  vi.spyOn(api, "runtime").mockResolvedValue({ active_campaign_id: null, active_campaign_name: null, active_session_id: null, active_session_title: null, active_scene_id: null, active_scene_title: null, updated_at: stamp.updated_at });
  vi.spyOn(api, "publishSceneStagedDisplay").mockRejectedValue(new Error("Must not publish"));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); sessionStorage.clear(); window.localStorage.clear(); vi.unstubAllGlobals(); });

describe("simple GM workflow", () => {
  it("does not offer a scoped creation action before initial working context is ready", async () => {
    const runtime = deferred<Awaited<ReturnType<typeof api.runtime>>>();
    vi.mocked(api.runtime).mockReturnValue(runtime.promise);
    mount();
    const create = await screen.findByRole("button", { name: "Нова сесия" });
    expect(create).toBeDisabled();
    fireEvent.click(create);
    expect(screen.queryByLabelText("Име")).not.toBeInTheDocument();
    await act(async () => runtime.resolve({ active_campaign_id: null, active_campaign_name: null, active_session_id: null, active_session_title: null, active_scene_id: null, active_scene_title: null, updated_at: stamp.updated_at }));
    const input = await openCreation("Нова сесия");
    fireEvent.change(input, { target: { value: "Ready user draft" } });
    expect(input).toHaveValue("Ready user draft");
  });

  it("uses exactly three primary destinations and keeps advanced controls in the menu", async () => {
    mount();
    await waitFor(() => expect(screen.getByLabelText("Сесия")).toHaveValue("a1"));
    const nav = screen.getByRole("navigation", { name: "Основна навигация" });
    expect(within(nav).getAllByRole("link").map(item => item.textContent)).toEqual(["Подготовка", "Игра", "Материали"]);
    expect(screen.queryByLabelText("Advanced interface")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Настройки и още" }));
    expect(screen.getByLabelText("Advanced interface")).not.toBeChecked();
    expect(screen.queryByText("Floating workspace")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Данни и архив" }));
    expect(screen.getByText("Archive tool")).toBeInTheDocument();
    expect(api.publishSceneStagedDisplay).not.toHaveBeenCalled();
  });

  it("creates the first session automatically and selects it without a second dirty prompt", async () => {
    serverCampaigns = []; serverSessions = [];
    const createdCampaign = { ...campaignA, id: "new", name: "New campaign" };
    const createdSession = { ...sessionA, id: "new-first", campaign_id: "new", title: "Първа сесия" };
    vi.spyOn(api, "createCampaign").mockImplementation(async () => { serverCampaigns.push(createdCampaign); return createdCampaign; });
    const createSession = vi.spyOn(api, "createSession").mockImplementation(async () => { serverSessions.push(createdSession); return createdSession; });
    mount();
    fireEvent.change(await openCreation("Нова кампания"), { target: { value: "New campaign" } });
    fireEvent.click(screen.getByRole("button", { name: "Създай" }));
    await waitFor(() => expect(screen.getByLabelText("Сесия")).toHaveValue("new-first"));
    expect(createSession).toHaveBeenCalledWith("new", { title: "Първа сесия" });
    expect(screen.getByLabelText("План и бележки за сесията")).toBeInTheDocument();
    expect(window.confirm).not.toHaveBeenCalled();
    expect(api.publishSceneStagedDisplay).not.toHaveBeenCalled();
  });

  it("keeps a partially created campaign and explains how to recover a failed first session", async () => {
    serverCampaigns = []; serverSessions = [];
    const createdCampaign = { ...campaignA, id: "partial", name: "Partial campaign" };
    vi.spyOn(api, "createCampaign").mockImplementation(async () => { serverCampaigns.push(createdCampaign); return createdCampaign; });
    vi.spyOn(api, "createSession").mockRejectedValue(new Error("Session write failed"));
    mount();
    fireEvent.change(await openCreation("Нова кампания"), { target: { value: "Partial campaign" } });
    fireEvent.click(screen.getByRole("button", { name: "Създай" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Session write failed");
    await waitFor(() => expect(screen.getByLabelText("Кампания")).toHaveValue("partial"));
    expect(screen.getByRole("alert")).toHaveTextContent("Кампанията „Partial campaign“ е създадена");
    expect(screen.getByRole("button", { name: "Създай първа сесия" })).toBeInTheDocument();
  });

  it("protects a new title from cancel and scope changes, and keeps failed writes editable", async () => {
    vi.spyOn(api, "createSession").mockRejectedValue(new Error("Offline"));
    mount();
    await waitFor(() => expect(screen.getByLabelText("Сесия")).toHaveValue("a1"));
    fireEvent.change(await openCreation("Нова сесия"), { target: { value: "Keep this title" } });
    fireEvent.click(screen.getByRole("button", { name: "Отказ" }));
    expect(screen.getByLabelText("Име")).toHaveValue("Keep this title");
    fireEvent.change(screen.getByLabelText("Кампания"), { target: { value: "b" } });
    expect(screen.getByLabelText("Кампания")).toHaveValue("a");
    fireEvent.click(screen.getByRole("button", { name: "Създай" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Offline");
    expect(screen.getByLabelText("Име")).toHaveValue("Keep this title");
  });

  it("does not navigate or erase another scope's draft after a late creation succeeds", async () => {
    const request = deferred<Session>();
    vi.spyOn(api, "createSession").mockReturnValue(request.promise);
    const view = mount();
    await waitFor(() => expect(screen.getByLabelText("Сесия")).toHaveValue("a1"));
    fireEvent.change(await openCreation("Нова сесия"), { target: { value: "Late A session" } });
    fireEvent.click(screen.getByRole("button", { name: "Създай" }));
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.change(screen.getByLabelText("Кампания"), { target: { value: "b" } });
    await waitFor(() => expect(screen.getByLabelText("Сесия")).toHaveValue("b1"));
    fireEvent.change(screen.getByLabelText("План и бележки за сесията"), { target: { value: "Draft B remains" } });
    await act(async () => { request.resolve({ ...sessionA, id: "late-a", title: "Late A session" }); });
    expect(screen.getByLabelText("Кампания")).toHaveValue("b");
    expect(screen.getByLabelText("Сесия")).toHaveValue("b1");
    expect(screen.getByLabelText("План и бележки за сесията")).toHaveValue("Draft B remains");
    expect(view.queryClient.getQueryData<Session[]>(["sessions", "a"])?.some(item => item.id === "late-a")).toBe(true);
  });

  it("starts without an explicit scene reset and blocks Start while a note is dirty", async () => {
    const request = deferred<Session>();
    const start = vi.spyOn(api, "startSession").mockReturnValue(request.promise);
    mount();
    await waitFor(() => expect(screen.getByRole("button", { name: "Започни игра" })).toBeEnabled());
    fireEvent.change(screen.getByLabelText("План и бележки за сесията"), { target: { value: "Unsaved prep" } });
    fireEvent.click(screen.getByRole("button", { name: "Започни игра" }));
    expect(start).not.toHaveBeenCalled();
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByRole("button", { name: "Започни игра" }));
    await waitFor(() => expect(start).toHaveBeenCalledWith("a1", {}));
    expect(screen.queryByLabelText("План и бележки за сесията")).not.toBeInTheDocument();
    expect(api.publishSceneStagedDisplay).not.toHaveBeenCalled();
  });

  it("keeps Start out of Materials and out of a session already being played", async () => {
    const view = mount("/gm/materials");
    await waitFor(() => expect(screen.getByLabelText("Сесия")).toHaveValue("a1"));
    expect(screen.queryByRole("button", { name: /Започни игра|Продължи/ })).not.toBeInTheDocument();
    cleanup();
    serverSessions[0] = { ...sessionA, starts_at: stamp.created_at };
    vi.mocked(api.runtime).mockResolvedValue({ active_campaign_id: "a", active_campaign_name: "Campaign A", active_session_id: "a1", active_session_title: "Session A", active_scene_id: null, active_scene_title: null, updated_at: stamp.updated_at });
    view.queryClient.clear();
    mount("/gm/play");
    await waitFor(() => expect(screen.getByRole("button", { name: "Приключи сесия" })).toBeEnabled());
    expect(screen.queryByRole("button", { name: /Започни игра|Продължи/ })).not.toBeInTheDocument();
  });

  it("restores a remembered scene before the alphabetical fallback when selecting a session", async () => {
    serverSessions[0] = { ...sessionA, last_scene_id: "z" };
    serverScenes = ["a", "z"].map(id => ({ ...stamp, id, campaign_id: "a", session_id: "a1", title: id, summary: null }));
    sessionStorage.setItem(WORKSPACE_SELECTION_KEY, JSON.stringify({ campaignId: "a", sessionId: "a1", sceneId: null }));
    mount("/gm/play");
    await waitFor(() => expect(screen.getByLabelText("Сцена")).toHaveValue("z"));
  });
});

describe("workflow query tools", () => {
  it.each([
    ["/gm/prep", "?tool=combat", { view: "prep", tool: null }],
    ["/gm/play", "?tool=assistant", { view: "play", tool: "map" }],
    ["/gm/materials", "?tool=combat", { view: "materials", tool: "assets" }],
    ["/gm/prep", "?tool=assistant", { view: "prep", tool: "assistant" }],
    ["/gm/play", "?tool=notes", { view: "play", tool: "notes" }],
    ["/gm/materials", "?tool=adventure", { view: "materials", tool: "adventure" }],
    ["/gm/map", "", { view: "play", tool: "map" }]
  ])("accepts only tools available in %s (%s)", (path, search, expected) => {
    expect(workflowLocation(path, search)).toEqual(expected);
  });
});
