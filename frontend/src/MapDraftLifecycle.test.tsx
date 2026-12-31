import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MapDisplayWidget } from "./App";
import { api } from "./api";
import type { Asset, MapRecord, SceneMap, SceneMapToken } from "./types";

const timestamp = "2026-11-14T00:00:00Z";
const props: ComponentProps<typeof MapDisplayWidget> = {
  advancedInterface: true,
  campaigns: [], sessions: [],
  scenes: ["scene1", "scene2"].map((id) => ({ id, campaign_id: "c1", session_id: null, title: id, summary: null, created_at: timestamp, updated_at: timestamp })),
  selectedCampaign: null, selectedCampaignId: "c1", selectedSessionId: null, selectedSceneId: "scene1",
  setSelectedCampaignId: () => undefined, setSelectedSessionId: () => undefined, setSelectedSceneId: () => undefined
};
const firstMap: MapRecord = {
  id: "map1", campaign_id: "c1", asset_id: "asset1", asset_name: "First map", asset_visibility: "public_displayable",
  asset_url: "/asset1", name: "First map", width: 320, height: 180, grid_enabled: true, grid_size_px: 40,
  grid_offset_x: 0, grid_offset_y: 0, grid_color: "#FFFFFF", grid_opacity: 0.35, created_at: timestamp, updated_at: timestamp
};
const secondMap: MapRecord = { ...firstMap, id: "map2", name: "Second map", grid_size_px: 60 };
const firstSceneMap: SceneMap = {
  id: "sceneMap1", campaign_id: "c1", scene_id: "scene1", map_id: firstMap.id, is_active: true,
  player_fit_mode: "fit", player_grid_visible: true, map: firstMap, created_at: timestamp, updated_at: timestamp
};
const secondSceneMap: SceneMap = { ...firstSceneMap, id: "sceneMap2", map_id: secondMap.id, is_active: false, player_fit_mode: "stretch", map: secondMap };
const firstToken: SceneMapToken = {
  id: "token1", campaign_id: "c1", scene_id: "scene1", scene_map_id: firstSceneMap.id, entity_id: null, asset_id: null,
  asset_name: null, asset_visibility: null, asset_url: null, name: "Aria", x: 80, y: 60, width: 40, height: 30,
  rotation: 0, z_index: 0, visibility: "player_visible", label_visibility: "player_visible", shape: "circle", color: "#FF0000",
  border_color: "#FFFFFF", opacity: 1, status: [], created_at: timestamp, updated_at: timestamp
};
const secondToken: SceneMapToken = { ...firstToken, id: "token2", name: "Bram" };
const otherSceneToken: SceneMapToken = { ...firstToken, id: "token3", scene_map_id: secondSceneMap.id, name: "Cora" };
const mapAsset: Asset = {
  id: "asset1", campaign_id: "c1", kind: "map_image", visibility: "public_displayable", name: "New map asset",
  mime_type: "image/png", byte_size: 10, checksum: "checksum", relative_path: "map.png", original_filename: "map.png",
  width: 320, height: 180, duration_ms: null, tags: [], created_at: timestamp, updated_at: timestamp
};

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

function renderMap() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } } });
  const view = render(<QueryClientProvider client={client}><MapDisplayWidget {...props} /></QueryClientProvider>);
  return { ...view, client };
}

beforeEach(() => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  vi.spyOn(api, "assets").mockResolvedValue([]);
  vi.spyOn(api, "entities").mockResolvedValue({ entities: [], updated_at: timestamp });
  vi.spyOn(api, "maps").mockResolvedValue([firstMap, secondMap]);
  vi.spyOn(api, "sceneMaps").mockResolvedValue([firstSceneMap, secondSceneMap]);
  vi.spyOn(api, "bundledAssetPacks").mockResolvedValue([]);
  vi.spyOn(api, "figureCase").mockResolvedValue([]);
  vi.spyOn(api, "sceneMapFog").mockResolvedValue(null);
  vi.spyOn(api, "sceneMapTokens").mockImplementation(async (id) => ({ tokens: id === secondSceneMap.id ? [otherSceneToken] : [firstToken, secondToken], updated_at: timestamp }));
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    clearRect: vi.fn(), drawImage: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(),
    getImageData: vi.fn(() => ({ data: new Uint8ClampedArray(320 * 180 * 4) })), putImageData: vi.fn(), fillRect: vi.fn()
  } as unknown as CanvasRenderingContext2D);
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("map draft lifecycle", () => {
  it("shows the empty-workspace instruction without an endless loading gate", () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
    render(<QueryClientProvider client={client}><MapDisplayWidget {...props} selectedCampaignId={null} selectedSceneId={null} workspaceReady={false} /></QueryClientProvider>);
    expect(screen.getByText("Изберете кампания, за да добавите карта.")).toBeInTheDocument();
  });

  it("keeps token B fields when an earlier token A save completes, and saves B with its own draft", async () => {
    const pending = deferred<Awaited<ReturnType<typeof api.patchToken>>>();
    const patch = vi.spyOn(api, "patchToken").mockImplementationOnce(() => pending.promise)
      .mockImplementation(async (_id, payload) => ({ token: { ...secondToken, ...payload }, player_display: null }));
    const user = userEvent.setup();
    const { client } = renderMap();
    const name = screen.getByRole("textbox", { name: "Token name" });
    await waitFor(() => expect(name).toHaveValue("Aria"));
    fireEvent.change(name, { target: { value: "Aria saved" } });
    await user.click(screen.getByRole("button", { name: "Save token" }));
    await waitFor(() => expect(patch).toHaveBeenCalledTimes(1));
    await user.selectOptions(screen.getByRole("combobox", { name: "Token" }), secondToken.id);
    expect(name).toHaveValue("Bram");
    fireEvent.change(name, { target: { value: "Bram draft" } });
    await act(async () => pending.resolve({ token: { ...firstToken, name: "Aria saved" }, player_display: null }));
    expect(name).toHaveValue("Bram draft");
    expect(screen.getByRole("combobox", { name: "Token" })).toHaveValue(secondToken.id);
    expect(client.getQueryData<{ tokens: SceneMapToken[] }>(["scene-map-tokens", firstSceneMap.id])?.tokens.find((item) => item.id === firstToken.id)?.name).toBe("Aria saved");
    await waitFor(() => expect(screen.getByRole("button", { name: "Save token" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Save token" }));
    await waitFor(() => expect(patch).toHaveBeenLastCalledWith(secondToken.id, expect.objectContaining({ name: "Bram draft" })));
  });

  it("preserves a newer edit on the same token and updates its saved baseline", async () => {
    const pending = deferred<Awaited<ReturnType<typeof api.patchToken>>>();
    vi.spyOn(api, "patchToken").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { container } = renderMap();
    const name = screen.getByRole("textbox", { name: "Token name" });
    await waitFor(() => expect(name).toHaveValue("Aria"));
    fireEvent.change(name, { target: { value: "Submitted Aria" } });
    await user.click(screen.getByRole("button", { name: "Save token" }));
    fireEvent.change(name, { target: { value: "Newer Aria draft" } });
    await act(async () => pending.resolve({ token: { ...firstToken, name: "Submitted Aria" }, player_display: null }));
    expect(name).toHaveValue("Newer Aria draft");
    expect(container.querySelector(".token-editor")).toHaveTextContent("Unsaved");
    fireEvent.change(name, { target: { value: "Submitted Aria" } });
    await waitFor(() => expect(container.querySelector(".token-editor")).not.toHaveTextContent("Unsaved"));
  });

  it("does not select a newly created token over a newer token draft", async () => {
    const pending = deferred<Awaited<ReturnType<typeof api.createSceneMapToken>>>();
    const create = vi.spyOn(api, "createSceneMapToken").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { client } = renderMap();
    const name = screen.getByRole("textbox", { name: "Token name" });
    await waitFor(() => expect(name).toHaveValue("Aria"));
    await user.click(screen.getByRole("button", { name: "Create center" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith(firstSceneMap.id, expect.objectContaining({ name: "Aria" })));
    await user.selectOptions(screen.getByRole("combobox", { name: "Token" }), secondToken.id);
    fireEvent.change(name, { target: { value: "Bram newer draft" } });
    await act(async () => pending.resolve({ token: { ...firstToken, id: "createdToken", name: "Created Aria" }, player_display: null }));
    expect(name).toHaveValue("Bram newer draft");
    expect(screen.getByRole("combobox", { name: "Token" })).toHaveValue(secondToken.id);
    expect(client.getQueryData<{ tokens: SceneMapToken[] }>(["scene-map-tokens", firstSceneMap.id])?.tokens.some((item) => item.id === "createdToken")).toBe(true);
  });

  it("does not add a late token result to another scene-map's token list", async () => {
    const pending = deferred<Awaited<ReturnType<typeof api.patchToken>>>();
    vi.spyOn(api, "patchToken").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { client } = renderMap();
    const name = screen.getByRole("textbox", { name: "Token name" });
    await waitFor(() => expect(name).toHaveValue("Aria"));
    fireEvent.change(name, { target: { value: "Submitted Aria" } });
    await user.click(screen.getByRole("button", { name: "Save token" }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Scene maps" }), secondSceneMap.id);
    await waitFor(() => expect(name).toHaveValue("Cora"));
    await act(async () => pending.resolve({ token: { ...firstToken, name: "Submitted Aria" }, player_display: null }));
    expect(name).toHaveValue("Cora");
    expect(screen.getByRole("combobox", { name: "Token" })).toHaveValue(otherSceneToken.id);
    expect(screen.queryByRole("option", { name: /Submitted Aria/ })).not.toBeInTheDocument();
    expect(client.getQueryData<{ tokens: SceneMapToken[] }>(["scene-map-tokens", firstSceneMap.id])?.tokens.find((item) => item.id === firstToken.id)?.name).toBe("Submitted Aria");
  });

  it("does not hydrate a remounted workspace from an earlier token save", async () => {
    const pending = deferred<Awaited<ReturnType<typeof api.patchToken>>>();
    vi.spyOn(api, "patchToken").mockReturnValue(pending.promise);
    vi.mocked(api.sceneMaps).mockImplementation(async (_campaign, sceneId) => sceneId === "scene2" ? [{ ...secondSceneMap, scene_id: "scene2" }] : [firstSceneMap]);
    const user = userEvent.setup();
    const { client, rerender } = renderMap();
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Token name" })).toHaveValue("Aria"));
    fireEvent.change(screen.getByRole("textbox", { name: "Token name" }), { target: { value: "Submitted Aria" } });
    await user.click(screen.getByRole("button", { name: "Save token" }));
    rerender(<QueryClientProvider client={client}><MapDisplayWidget {...props} selectedSceneId="scene2" /></QueryClientProvider>);
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Token name" })).toHaveValue("Cora"));
    await act(async () => pending.resolve({ token: { ...firstToken, name: "Submitted Aria" }, player_display: null }));
    expect(screen.getByRole("textbox", { name: "Token name" })).toHaveValue("Cora");
    expect(client.getQueryData<{ tokens: SceneMapToken[] }>(["scene-map-tokens", firstSceneMap.id])?.tokens.find((item) => item.id === firstToken.id)?.name).toBe("Submitted Aria");
  });

  it("applies a delayed token deletion to its original scene-map cache", async () => {
    const pending = deferred<Awaited<ReturnType<typeof api.deleteToken>>>();
    const remove = vi.spyOn(api, "deleteToken").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { client } = renderMap();
    const name = screen.getByRole("textbox", { name: "Token name" });
    await waitFor(() => expect(name).toHaveValue("Aria"));
    await user.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(firstToken.id));
    await user.selectOptions(screen.getByRole("combobox", { name: "Scene maps" }), secondSceneMap.id);
    await waitFor(() => expect(name).toHaveValue("Cora"));
    fireEvent.change(name, { target: { value: "Cora newer draft" } });
    await act(async () => pending.resolve({ deleted_token_id: firstToken.id, player_display: null }));
    expect(name).toHaveValue("Cora newer draft");
    expect(client.getQueryData<{ tokens: SceneMapToken[] }>(["scene-map-tokens", firstSceneMap.id])?.tokens.some((item) => item.id === firstToken.id)).toBe(false);
    expect(client.getQueryData<{ tokens: SceneMapToken[] }>(["scene-map-tokens", secondSceneMap.id])?.tokens[0].id).toBe(otherSceneToken.id);
  });

  it("keeps another map's grid draft after an earlier grid save completes", async () => {
    const pending = deferred<MapRecord>();
    const patch = vi.spyOn(api, "patchMapGrid").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { client } = renderMap();
    const size = screen.getByRole("spinbutton", { name: "Grid size" });
    await waitFor(() => expect(size).toHaveValue(40));
    fireEvent.change(size, { target: { value: "45" } });
    await user.click(screen.getByRole("button", { name: "Save grid" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith(firstMap.id, expect.objectContaining({ grid_size_px: 45 })));
    await user.selectOptions(screen.getByRole("combobox", { name: "Campaign maps" }), secondMap.id);
    await waitFor(() => expect(size).toHaveValue(60));
    fireEvent.change(size, { target: { value: "65" } });
    await act(async () => pending.resolve({ ...firstMap, grid_size_px: 45 }));
    expect(size).toHaveValue(65);
    expect(screen.getByRole("combobox", { name: "Campaign maps" })).toHaveValue(secondMap.id);
    expect(client.getQueryData<MapRecord[]>(["maps", "c1"])?.find((item) => item.id === firstMap.id)?.grid_size_px).toBe(45);
  });

  it("keeps newer same-map grid edits when the save completes", async () => {
    const pending = deferred<MapRecord>();
    vi.spyOn(api, "patchMapGrid").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { container } = renderMap();
    const size = screen.getByRole("spinbutton", { name: "Grid size" });
    await waitFor(() => expect(size).toHaveValue(40));
    fireEvent.change(size, { target: { value: "45" } });
    await user.click(screen.getByRole("button", { name: "Save grid" }));
    fireEvent.change(size, { target: { value: "55" } });
    await act(async () => pending.resolve({ ...firstMap, grid_size_px: 45 }));
    expect(size).toHaveValue(55);
    expect(container.querySelector(".grid-editor")).toHaveTextContent("Unsaved");
    fireEvent.change(size, { target: { value: "45" } });
    await waitFor(() => expect(container.querySelector(".grid-editor")).not.toHaveTextContent("Unsaved"));
  });

  it("preserves a manually selected map and dirty grid across scene-map refetch", async () => {
    const user = userEvent.setup();
    const { client } = renderMap();
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(firstSceneMap.id));
    await user.selectOptions(screen.getByRole("combobox", { name: "Campaign maps" }), secondMap.id);
    const size = screen.getByRole("spinbutton", { name: "Grid size" });
    await waitFor(() => expect(size).toHaveValue(60));
    fireEvent.change(size, { target: { value: "66" } });
    vi.mocked(api.sceneMaps).mockResolvedValue([{ ...firstSceneMap, updated_at: "newer" }, secondSceneMap]);
    await act(async () => { await client.invalidateQueries({ queryKey: ["scene-maps", "c1", "scene1"] }); });
    expect(screen.getByRole("combobox", { name: "Campaign maps" })).toHaveValue(secondMap.id);
    expect(size).toHaveValue(66);
  });

  it("caches a created map without replacing a newly selected map's draft", async () => {
    vi.mocked(api.assets).mockResolvedValue([mapAsset]);
    const pending = deferred<MapRecord>();
    const create = vi.spyOn(api, "createMap").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { client } = renderMap();
    await waitFor(() => expect(screen.getByRole("button", { name: "Create map" })).toBeEnabled());
    await user.click(screen.getByRole("button", { name: "Create map" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith("c1", { asset_id: mapAsset.id, name: mapAsset.name }));
    await user.selectOptions(screen.getByRole("combobox", { name: "Campaign maps" }), secondMap.id);
    const size = screen.getByRole("spinbutton", { name: "Grid size" });
    await waitFor(() => expect(size).toHaveValue(60));
    fireEvent.change(size, { target: { value: "66" } });
    await act(async () => pending.resolve({ ...firstMap, id: "createdMap", name: "Created map" }));
    expect(screen.getByRole("combobox", { name: "Campaign maps" })).toHaveValue(secondMap.id);
    expect(size).toHaveValue(66);
    expect(client.getQueryData<MapRecord[]>(["maps", "c1"])?.some((item) => item.id === "createdMap")).toBe(true);
  });

  it("retains newer grid edits when an assignment changes the active map", async () => {
    const pending = deferred<SceneMap>();
    const assign = vi.spyOn(api, "assignSceneMap").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { client } = renderMap();
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(firstSceneMap.id));
    await user.selectOptions(screen.getByRole("combobox", { name: "Campaign maps" }), secondMap.id);
    await user.click(screen.getByRole("button", { name: "Assign active" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("c1", "scene1", expect.objectContaining({ map_id: secondMap.id })));
    const size = screen.getByRole("spinbutton", { name: "Grid size" });
    fireEvent.change(size, { target: { value: "66" } });
    await act(async () => pending.resolve({ ...secondSceneMap, id: "assignedMap", is_active: true }));
    expect(size).toHaveValue(66);
    expect(screen.getByRole("combobox", { name: "Campaign maps" })).toHaveValue(secondMap.id);
    expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(firstSceneMap.id);
    expect(client.getQueryData<SceneMap[]>(["scene-maps", "c1", "scene1"])?.find((item) => item.id === "assignedMap")?.is_active).toBe(true);
  });

  it("keeps a later scene-map selection when activation completes", async () => {
    const pending = deferred<SceneMap>();
    const activate = vi.spyOn(api, "activateSceneMap").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    renderMap();
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(firstSceneMap.id));
    await user.selectOptions(screen.getByRole("combobox", { name: "Scene maps" }), secondSceneMap.id);
    await user.click(screen.getByRole("button", { name: "Activate scene map" }));
    await waitFor(() => expect(activate).toHaveBeenCalledWith(secondSceneMap.id));
    await user.selectOptions(screen.getByRole("combobox", { name: "Scene maps" }), firstSceneMap.id);
    const size = screen.getByRole("spinbutton", { name: "Grid size" });
    fireEvent.change(size, { target: { value: "46" } });
    await act(async () => pending.resolve({ ...secondSceneMap, is_active: true }));
    expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(firstSceneMap.id);
    expect(screen.getByRole("combobox", { name: "Campaign maps" })).toHaveValue(firstMap.id);
    expect(size).toHaveValue(46);
  });

  it("keeps another scene-map's player settings after an earlier save completes", async () => {
    const pending = deferred<SceneMap>();
    const patch = vi.spyOn(api, "patchSceneMap").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { client } = renderMap();
    const fit = screen.getByRole("combobox", { name: "Map fit mode" });
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(firstSceneMap.id));
    await user.selectOptions(fit, "fill");
    await user.click(screen.getByRole("button", { name: "Save player" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith(firstSceneMap.id, expect.objectContaining({ player_fit_mode: "fill" })));
    await user.selectOptions(screen.getByRole("combobox", { name: "Scene maps" }), secondSceneMap.id);
    await waitFor(() => expect(fit).toHaveValue("stretch"));
    await user.selectOptions(fit, "actual_size");
    await act(async () => pending.resolve({ ...firstSceneMap, player_fit_mode: "fill" }));
    expect(fit).toHaveValue("actual_size");
    expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(secondSceneMap.id);
    expect(client.getQueryData<SceneMap[]>(["scene-maps", "c1", "scene1"])?.find((item) => item.id === firstSceneMap.id)?.player_fit_mode).toBe("fill");
  });

  it("keeps newer same-scene-map player settings and updates the saved baseline", async () => {
    const pending = deferred<SceneMap>();
    vi.spyOn(api, "patchSceneMap").mockReturnValue(pending.promise);
    const user = userEvent.setup();
    const { container } = renderMap();
    const fit = screen.getByRole("combobox", { name: "Map fit mode" });
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Scene maps" })).toHaveValue(firstSceneMap.id));
    await user.selectOptions(fit, "fill");
    await user.click(screen.getByRole("button", { name: "Save player" }));
    await user.selectOptions(fit, "stretch");
    await act(async () => pending.resolve({ ...firstSceneMap, player_fit_mode: "fill" }));
    expect(fit).toHaveValue("stretch");
    expect(container.querySelector(".asset-send")).toHaveTextContent("Unsaved");
    await user.selectOptions(fit, "fill");
    await waitFor(() => expect(container.querySelector(".asset-send")).not.toHaveTextContent("Unsaved"));
  });
});
