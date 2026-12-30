import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps, ReactElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CombatTrackerWidget, MapDisplayWidget, NotesWidget } from "./App";
import { api } from "./api";
import * as transport from "./playerDisplayTransport";
import type { CombatEncounter, MapRecord, Note, PlayerDisplayState, PublicSnippet, SceneMap, SceneMapToken } from "./types";

const timestamp = "2026-11-14T00:00:00Z";
const props: ComponentProps<typeof NotesWidget> = {
  advancedInterface: true,
  campaigns: [],
  sessions: [{ id: "s2", campaign_id: "c1", title: "Other session", starts_at: null, ended_at: null, created_at: timestamp, updated_at: timestamp }],
  scenes: [{ id: "sc2", campaign_id: "c1", session_id: "s2", title: "Other scene", summary: null, created_at: timestamp, updated_at: timestamp }],
  selectedCampaign: null, selectedCampaignId: "c1", selectedSessionId: "s2", selectedSceneId: "sc2",
  setSelectedCampaignId: () => undefined, setSelectedSessionId: () => undefined, setSelectedSceneId: () => undefined
};
const note: Note = {
  id: "n1", campaign_id: "c1", source_id: null, session_id: "s2", scene_id: "sc2", asset_id: null,
  title: "First private note", private_body: "Saved private text", tags: [], source_label: null, recall_status: "private_prep",
  created_at: timestamp, updated_at: timestamp
};
const secondNote: Note = { ...note, id: "n2", title: "Second private note", private_body: "Second saved text" };
const snippet: PublicSnippet = {
  id: "snippet1", campaign_id: "c1", note_id: note.id, title: "Public clue", body: "Old public text", format: "markdown",
  creation_source: "manual", source_llm_run_id: null, source_draft_hash: null, safety_warnings: [],
  last_published_at: null, publication_count: 0, created_at: timestamp, updated_at: timestamp
};
const display: PlayerDisplayState = {
  mode: "map", title: "Map", subtitle: null, active_campaign_id: "c1", active_campaign_name: "Campaign",
  active_session_id: "s2", active_session_title: "Other session", active_scene_id: "sc2", active_scene_title: "Other scene",
  payload: {}, revision: 12, identify_revision: 0, identify_until: null, updated_at: timestamp
};
const encounter: CombatEncounter = {
  id: "encounter1", campaign_id: "c1", session_id: "s1", scene_id: "sc1", title: "Original encounter", status: "active",
  round: 1, active_combatant_id: "fighter1", created_at: timestamp, updated_at: timestamp,
  combatants: ["Aria", "Bram"].map((name, index) => ({
    id: `fighter${index + 1}`, campaign_id: "c1", encounter_id: "encounter1", entity_id: null, token_id: null,
    name, disposition: "pc", initiative: 20 - index, order_index: index, armor_class: null, hp_current: null,
    hp_max: null, hp_temp: 0, conditions: [], public_status: [], notes: "", public_visible: true, is_defeated: false,
    portrait_asset_id: null, portrait_asset_name: null, created_at: timestamp, updated_at: timestamp
  }))
};
const map: MapRecord = {
  id: "map1", campaign_id: "c1", asset_id: "asset1", asset_name: "Map", asset_visibility: "public_displayable",
  asset_url: "/api/assets/asset1/blob", name: "Map", width: 320, height: 180, grid_enabled: false, grid_size_px: 40,
  grid_offset_x: 0, grid_offset_y: 0, grid_color: "#FFFFFF", grid_opacity: 0.35, created_at: timestamp, updated_at: timestamp
};
const sceneMap: SceneMap = {
  id: "sceneMap1", campaign_id: "c1", scene_id: "sc2", map_id: map.id, is_active: true, player_fit_mode: "fit",
  player_grid_visible: false, map, created_at: timestamp, updated_at: timestamp
};
const token: SceneMapToken = {
  id: "token1", campaign_id: "c1", scene_id: "sc2", scene_map_id: sceneMap.id, entity_id: null, asset_id: null,
  asset_name: null, asset_visibility: null, asset_url: null, name: "Guard", x: 80, y: 60, width: 40, height: 30,
  rotation: 0, z_index: 0, visibility: "player_visible", label_visibility: "player_visible", shape: "circle", color: "#FF0000",
  border_color: "#FFFFFF", opacity: 1, status: [], created_at: timestamp, updated_at: timestamp
};

function renderWithClient(element: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } } });
  return { ...render(<QueryClientProvider client={client}>{element}</QueryClientProvider>), client };
}

beforeEach(() => {
  vi.spyOn(api, "assets").mockResolvedValue([]);
  vi.spyOn(api, "entities").mockResolvedValue({ entities: [], updated_at: timestamp });
  vi.spyOn(transport, "broadcastTransportMessage").mockImplementation(() => undefined);
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    clearRect: vi.fn(), drawImage: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(),
    getImageData: vi.fn(() => ({ data: new Uint8ClampedArray(320 * 180 * 4) })), putImageData: vi.fn(), fillRect: vi.fn()
  } as unknown as CanvasRenderingContext2D);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function mockNotes() {
  vi.spyOn(api, "notes").mockResolvedValue({ notes: [note, secondNote], updated_at: timestamp });
  vi.spyOn(api, "note").mockImplementation(async (id) => id === secondNote.id ? secondNote : note);
  vi.spyOn(api, "publicSnippets").mockResolvedValue({ snippets: [snippet], updated_at: timestamp });
}

describe("review editor regressions", () => {
  it("requires Save before Publish and publishes the latest saved snippet", async () => {
    mockNotes();
    let savedSnippet = snippet;
    vi.mocked(api.publicSnippets).mockImplementation(async () => ({ snippets: [savedSnippet], updated_at: timestamp }));
    const save = vi.spyOn(api, "patchPublicSnippet").mockImplementation(async (_id, payload) => {
      savedSnippet = { ...savedSnippet, ...payload };
      return savedSnippet;
    });
    const publish = vi.spyOn(api, "playerDisplayShowSnippet").mockImplementation(async () => ({
      ...display, mode: "text", payload: { type: "public_snippet", body: savedSnippet.body }
    }));
    const user = userEvent.setup();
    const { client } = renderWithClient(<NotesWidget {...props} />);
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Public snippet body" })).toHaveValue(snippet.body));
    const publishButton = screen.getByRole("button", { name: "Publish" });
    expect(publishButton).toBeEnabled();
    await user.clear(screen.getByRole("textbox", { name: "Public snippet body" }));
    await user.type(screen.getByRole("textbox", { name: "Public snippet body" }), "Нова публична следа");
    expect(publishButton).toBeDisabled();
    await user.click(publishButton);
    expect(publish).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Save snippet" }));
    await waitFor(() => expect(publishButton).toBeEnabled());
    expect(save).toHaveBeenCalledWith(snippet.id, expect.objectContaining({ body: "Нова публична следа" }));
    await user.click(publishButton);
    await waitFor(() => expect(publish).toHaveBeenCalledWith(snippet.id));
    await waitFor(() => expect(client.getQueryData<PlayerDisplayState>(["player-display"])?.payload).toMatchObject({ body: "Нова публична следа" }));
  });

  it("Cancel on record selection and page navigation keeps a dirty private note", async () => {
    mockNotes();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const user = userEvent.setup();
    renderWithClient(<><a href="/actors">Actors navigation</a><NotesWidget {...props} /></>);
    const body = screen.getByRole("textbox", { name: "Private note body" });
    await waitFor(() => expect(body).toHaveValue(note.private_body));
    await user.clear(body);
    await user.type(body, "Unsaved private draft");
    await user.click(screen.getByRole("button", { name: secondNote.title }));
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("Unsaved changes"));
    expect(body).toHaveValue("Unsaved private draft");
    expect(screen.getByRole("textbox", { name: "Note title" })).toHaveValue(note.title);
    const navigation = new MouseEvent("click", { bubbles: true, cancelable: true, button: 0 });
    screen.getByRole("link", { name: "Actors navigation" }).dispatchEvent(navigation);
    expect(navigation.defaultPrevented).toBe(true);
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(body).toHaveValue("Unsaved private draft");
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(true);
  });

  it("preserves dirty note and snippet drafts when their records refetch", async () => {
    mockNotes();
    const user = userEvent.setup();
    const { client } = renderWithClient(<NotesWidget {...props} />);
    const body = screen.getByRole("textbox", { name: "Private note body" });
    const publicBody = screen.getByRole("textbox", { name: "Public snippet body" });
    await waitFor(() => expect(body).toHaveValue(note.private_body));
    await waitFor(() => expect(publicBody).toHaveValue(snippet.body));
    await user.type(body, " local note draft");
    await user.type(publicBody, " local snippet draft");
    vi.mocked(api.note).mockResolvedValue({ ...note, private_body: "Refetched note", updated_at: "later" });
    vi.mocked(api.publicSnippets).mockResolvedValue({ snippets: [{ ...snippet, body: "Refetched snippet", updated_at: "later" }], updated_at: "later" });
    await act(async () => {
      await client.invalidateQueries({ queryKey: ["note", note.id] });
      await client.invalidateQueries({ queryKey: ["public-snippets", "c1"] });
    });
    expect(body).toHaveValue(`${note.private_body} local note draft`);
    expect(publicBody).toHaveValue(`${snippet.body} local snippet draft`);
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
  });

  it("renames an encounter without moving its links and keeps the title while selecting combatants", async () => {
    let savedEncounter = encounter;
    vi.spyOn(api, "combatEncounters").mockImplementation(async () => ({ encounters: [savedEncounter], updated_at: timestamp }));
    vi.spyOn(api, "sceneContext").mockResolvedValue({ context: { active_encounter_id: null } } as Awaited<ReturnType<typeof api.sceneContext>>);
    vi.spyOn(api, "sceneMaps").mockResolvedValue([]);
    const save = vi.spyOn(api, "patchCombatEncounter").mockImplementation(async (_id, patch) => {
      savedEncounter = { ...savedEncounter, ...patch };
      return savedEncounter;
    });
    const user = userEvent.setup();
    renderWithClient(<CombatTrackerWidget {...props} />);
    const title = screen.getByRole("textbox", { name: "Encounter title" });
    await waitFor(() => expect(title).toHaveValue(encounter.title));
    await user.clear(title);
    await user.type(title, "Renamed encounter");
    await user.click(screen.getByRole("button", { name: "2. Bram · pc" }));
    expect(screen.getByRole("textbox", { name: "Combatant name" })).toHaveValue("Bram");
    expect(title).toHaveValue("Renamed encounter");
    await user.click(screen.getByRole("button", { name: "Save encounter" }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(save).toHaveBeenCalledWith(encounter.id, { title: "Renamed encounter", status: "active" });
    expect(savedEncounter.scene_id).toBe("sc1");
    expect(savedEncounter.session_id).toBe("s1");
  });
});

function mockMap(currentToken: SceneMapToken = token) {
  vi.spyOn(api, "maps").mockResolvedValue([map]);
  vi.spyOn(api, "sceneMaps").mockResolvedValue([sceneMap]);
  vi.spyOn(api, "bundledAssetPacks").mockResolvedValue([]);
  vi.spyOn(api, "sceneMapFog").mockResolvedValue(null);
  vi.spyOn(api, "sceneMapTokens").mockResolvedValue({ tokens: [currentToken], updated_at: timestamp });
  return vi.spyOn(api, "patchToken").mockImplementation(async (_id, patch) => ({ token: { ...currentToken, ...patch }, player_display: null }));
}

function mockBounds(element: Element, left: number, top: number, width: number, height: number) {
  return vi.spyOn(element, "getBoundingClientRect").mockReturnValue({
    x: left, y: top, left, top, width, height, right: left + width, bottom: top + height, toJSON: () => ({})
  });
}

describe("review map interaction regressions", () => {
  beforeEach(() => vi.stubGlobal("PointerEvent", MouseEvent));

  it.each([
    { label: "scaled fit", width: 640, height: 360, dx: 32, dy: 18, expectedX: 96, expectedY: 69, rotation: 0 },
    { label: "small resized stage", width: 160, height: 90, dx: 16, dy: 9, expectedX: 112, expectedY: 78, rotation: 45 },
    { label: "stretched stage", width: 640, height: 180, dx: 32, dy: 18, expectedX: 96, expectedY: 78, rotation: 90 }
  ])("moves in map coordinates from the stage bounds with $label", async ({ width, height, dx, dy, expectedX, expectedY, rotation }) => {
    const patch = mockMap({ ...token, rotation });
    const { container } = renderWithClient(<MapDisplayWidget {...props} />);
    await waitFor(() => expect(container.querySelector(".token-hitbox")).toBeInTheDocument());
    const stage = container.querySelector(".map-stage")!;
    const hitbox = container.querySelector(".token-hitbox")!;
    const stageBounds = mockBounds(stage, 100, 50, width, height);
    const tokenBounds = mockBounds(hitbox, 240, 150, 20, 20);
    fireEvent.pointerDown(hitbox, { clientX: 260, clientY: 170, button: 0 });
    fireEvent.pointerMove(hitbox, { clientX: 260 + dx / 2, clientY: 170 + dy / 2 });
    fireEvent.pointerUp(hitbox, { clientX: 260 + dx, clientY: 170 + dy });
    await waitFor(() => expect(patch).toHaveBeenCalledWith(token.id, { x: expectedX, y: expectedY }));
    expect(stageBounds).toHaveBeenCalled();
    expect(tokenBounds).not.toHaveBeenCalled();
  });

  it("saves final pointer-up coordinates even when there was no move event", async () => {
    const patch = mockMap();
    const { container } = renderWithClient(<MapDisplayWidget {...props} />);
    await waitFor(() => expect(container.querySelector(".token-hitbox")).toBeInTheDocument());
    const hitbox = container.querySelector(".token-hitbox")!;
    mockBounds(container.querySelector(".map-stage")!, 0, 0, 320, 180);
    fireEvent.pointerDown(hitbox, { clientX: 80, clientY: 60 });
    fireEvent.pointerUp(hitbox, { clientX: 95, clientY: 72 });
    await waitFor(() => expect(patch).toHaveBeenCalledWith(token.id, { x: 95, y: 72 }));
  });

  it("resizes a rotated token along its local axes using stage coordinates", async () => {
    const patch = mockMap({ ...token, rotation: 90 });
    const { container } = renderWithClient(<MapDisplayWidget {...props} />);
    await waitFor(() => expect(container.querySelector(".token-resize-handle")).toBeInTheDocument());
    const handle = container.querySelector(".token-resize-handle")!;
    mockBounds(container.querySelector(".map-stage")!, 100, 50, 640, 180);
    const handleBounds = mockBounds(handle, 260, 120, 8, 8);
    fireEvent.pointerDown(handle, { clientX: 260, clientY: 120 });
    fireEvent.pointerUp(handle, { clientX: 280, clientY: 130 });
    await waitFor(() => expect(patch).toHaveBeenCalled());
    expect(patch.mock.calls[0][1].width).toBeCloseTo(60);
    expect(patch.mock.calls[0][1].height).toBeCloseTo(10);
    expect(handleBounds).not.toHaveBeenCalled();
  });

  it("cancels a drag without saving and restores the previous token position", async () => {
    const patch = mockMap();
    const { container } = renderWithClient(<MapDisplayWidget {...props} />);
    await waitFor(() => expect(container.querySelector(".token-hitbox")).toBeInTheDocument());
    const hitbox = container.querySelector(".token-hitbox")! as HTMLElement;
    mockBounds(container.querySelector(".map-stage")!, 0, 0, 320, 180);
    fireEvent.pointerDown(hitbox, { clientX: 80, clientY: 60 });
    fireEvent.pointerMove(hitbox, { clientX: 112, clientY: 78 });
    expect(hitbox.style.left).toBe("35%");
    fireEvent.pointerCancel(hitbox);
    expect(hitbox.style.left).toBe("25%");
    expect(patch).not.toHaveBeenCalled();
    fireEvent.pointerUp(hitbox, { clientX: 112, clientY: 78 });
    expect(patch).not.toHaveBeenCalled();
  });

  it("refreshes and broadcasts the public display after enabling hidden fog", async () => {
    mockMap();
    const fog = {
      id: "fog1", campaign_id: "c1", scene_id: "sc2", scene_map_id: sceneMap.id, enabled: true, revision: 1,
      width: map.width, height: map.height, mask_url: "/api/scene-maps/sceneMap1/fog/mask?revision=1", updated_at: timestamp
    };
    const enable = vi.spyOn(api, "enableSceneMapFog").mockResolvedValue(fog);
    const readDisplay = vi.spyOn(api, "playerDisplay").mockResolvedValue(display);
    const user = userEvent.setup();
    const { client } = renderWithClient(<MapDisplayWidget {...props} />);
    client.setQueryData(["player-display"], { ...display, revision: 11 });
    const button = screen.getByRole("button", { name: /Enable hidden fog/ });
    await waitFor(() => expect(button).toBeEnabled());
    readDisplay.mockClear(); // Exclude the initial read for the GM screen status.
    await user.click(button);
    await waitFor(() => expect(readDisplay).toHaveBeenCalledTimes(1));
    expect(enable).toHaveBeenCalledWith(sceneMap.id);
    await waitFor(() => expect(client.getQueryData(["player-display"])).toEqual(display));
    expect(client.getQueryData(["scene-map-fog", sceneMap.id])).toEqual(fog);
    expect(transport.broadcastTransportMessage).toHaveBeenCalledWith(expect.objectContaining({ type: "display-state-changed", revision: 12 }), undefined);
  });
});
