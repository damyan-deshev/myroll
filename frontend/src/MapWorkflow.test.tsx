import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MapDisplayWidget } from "./App";
import { api } from "./api";
import type { Asset, MapRecord, SceneMap } from "./types";

const now = "2026-11-14T00:00:00Z";
const scene = { id: "scene1", campaign_id: "c1", session_id: "session1", title: "Harbor", summary: null, created_at: now, updated_at: now };
const map: MapRecord = {
  id: "map1", campaign_id: "c1", asset_id: "asset1", asset_name: "Harbor", asset_visibility: "public_displayable",
  asset_url: "/asset1", name: "Harbor", width: 320, height: 180, grid_enabled: true, grid_size_px: 40,
  grid_offset_x: 0, grid_offset_y: 0, grid_color: "#FFFFFF", grid_opacity: .35, created_at: now, updated_at: now
};
const sceneMap: SceneMap = { id: "sm1", campaign_id: "c1", scene_id: scene.id, map_id: map.id, is_active: true,
  player_fit_mode: "fit", player_grid_visible: true, map, created_at: now, updated_at: now };
const asset: Asset = { id: map.asset_id, campaign_id: "c1", kind: "map_image", visibility: "public_displayable", name: "Harbor",
  mime_type: "image/png", byte_size: 10, checksum: "checksum", relative_path: "map.png", original_filename: "map.png",
  width: 320, height: 180, duration_ms: null, tags: [], created_at: now, updated_at: now };
const baseProps: ComponentProps<typeof MapDisplayWidget> = {
  campaigns: [], sessions: [], scenes: [scene], selectedCampaign: null, selectedCampaignId: "c1", selectedSessionId: "session1", selectedSceneId: scene.id,
  setSelectedCampaignId: vi.fn(), setSelectedSessionId: vi.fn(), setSelectedSceneId: vi.fn()
};
function mount(overrides: Partial<typeof baseProps> = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } } });
  return { client, ...render(<QueryClientProvider client={client}><MapDisplayWidget {...baseProps} {...overrides} /></QueryClientProvider>) };
}
beforeEach(() => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  vi.spyOn(api, "assets").mockResolvedValue([]);
  vi.spyOn(api, "entities").mockResolvedValue({ entities: [], updated_at: now });
  vi.spyOn(api, "maps").mockResolvedValue([map]);
  vi.spyOn(api, "sceneMaps").mockResolvedValue([]);
  vi.spyOn(api, "bundledAssetPacks").mockResolvedValue([]);
  vi.spyOn(api, "sceneMapFog").mockResolvedValue(null);
  vi.spyOn(api, "sceneMapTokens").mockResolvedValue({ tokens: [], updated_at: now });
  vi.spyOn(api, "assignSceneMap").mockResolvedValue(sceneMap);
  vi.spyOn(api, "createScene").mockResolvedValue(scene);
  vi.spyOn(api, "playerDisplayShowMap").mockResolvedValue({} as Awaited<ReturnType<typeof api.playerDisplayShowMap>>);
  vi.spyOn(api, "runtime");
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    clearRect: vi.fn(), drawImage: vi.fn(), beginPath: vi.fn(), moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn()
  } as unknown as CanvasRenderingContext2D);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.clearAllMocks(); });

describe("everyday map workflow", () => {
  it("opens one picker from a calm empty state without technical editors or reconnect errors", async () => {
    const user = userEvent.setup();
    mount();
    expect(screen.getByText("Добавете карта, когато ви е нужна")).toBeInTheDocument();
    expect(screen.queryByText(/Reconnecting/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Campaign maps")).not.toBeInTheDocument();
    expect(screen.queryByText("Готови карти")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Добави карта" }));
    expect(await screen.findByRole("button", { name: /Harbor.*Използвай карта/ })).toBeInTheDocument();
    expect(screen.getByLabelText("Качи карта")).toBeInTheDocument();
  });

  it("assigns a campaign map in one action and keeps publication explicit", async () => {
    const user = userEvent.setup();
    const { container } = mount();
    await user.click(screen.getByRole("button", { name: "Добави карта" }));
    await user.click(await screen.findByRole("button", { name: /Harbor.*Използвай карта/ }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Смени карта" })).toBeInTheDocument());
    expect(api.assignSceneMap).toHaveBeenCalledWith("c1", scene.id, { map_id: map.id, is_active: true, player_fit_mode: "fit", player_grid_visible: true });
    expect(api.playerDisplayShowMap).not.toHaveBeenCalled();
    expect(api.runtime).not.toHaveBeenCalled();
    expect(screen.queryByText("Готови карти")).not.toBeInTheDocument();
    expect(container.querySelector(".map-primary-actions")!.compareDocumentPosition(container.querySelector(".map-stage")!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Покажи на играчите" }));
    expect(api.playerDisplayShowMap).toHaveBeenCalledWith(sceneMap.id);
  });

  it("keeps fog and token tools in ordinary contextual details, closed until needed", async () => {
    vi.mocked(api.sceneMaps).mockResolvedValue([sceneMap]);
    const user = userEvent.setup();
    mount();
    await screen.findByRole("button", { name: "Смени карта" });
    const fog = screen.getByText("Мъгла и разкриване", { selector: "summary" });
    const tokens = screen.getByText("Жетони", { selector: "summary" });
    expect(fog.closest("details")).not.toHaveAttribute("open");
    expect(tokens.closest("details")).not.toHaveAttribute("open");
    expect(screen.getByRole("button", { name: "Започни със скрита карта" })).not.toBeVisible();
    expect(screen.getByRole("button", { name: "Добави жетон" })).not.toBeVisible();
    await user.click(fog);
    expect(screen.getByRole("button", { name: "Започни със скрита карта" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Започни със скрита карта" })).toBeVisible();
    await user.click(tokens);
    expect(screen.getByRole("button", { name: "Добави жетон" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Добави жетон" })).toBeVisible();
  });

  it("uploads, creates and assigns an image without separate asset management", async () => {
    vi.mocked(api.maps).mockResolvedValue([]);
    vi.spyOn(api, "uploadAsset").mockResolvedValue(asset);
    vi.spyOn(api, "createMap").mockResolvedValue(map);
    const user = userEvent.setup();
    mount();
    await user.click(screen.getByRole("button", { name: "Добави карта" }));
    const file = new File(["png"], "harbor.png", { type: "image/png" });
    await user.upload(screen.getByLabelText("Качи карта"), file);
    await waitFor(() => expect(api.assignSceneMap).toHaveBeenCalledTimes(1));
    expect(api.uploadAsset).toHaveBeenCalledWith("c1", { file, kind: "map_image", visibility: "public_displayable", name: file.name });
    expect(api.createMap).toHaveBeenCalledWith("c1", { asset_id: asset.id, name: asset.name });
    expect(api.playerDisplayShowMap).not.toHaveBeenCalled();
  });

  it("persists a reused inactive map choice across a fresh mount without publishing or changing runtime", async () => {
    const otherMap: MapRecord = { ...map, id: "map2", asset_id: "asset2", asset_url: "/asset2", name: "Cavern" };
    const inactiveMap: SceneMap = { ...sceneMap, id: "sm2", map_id: otherMap.id, map: otherMap, is_active: false };
    let savedSceneMaps = [sceneMap, inactiveMap];
    vi.mocked(api.maps).mockResolvedValue([map, otherMap]);
    vi.mocked(api.sceneMaps).mockImplementation(async () => savedSceneMaps.map((item) => ({ ...item })));
    const activate = vi.spyOn(api, "activateSceneMap").mockImplementation(async (id) => {
      savedSceneMaps = savedSceneMaps.map((item) => ({ ...item, is_active: item.id === id }));
      return savedSceneMaps.find((item) => item.id === id)!;
    });
    const activateCampaign = vi.spyOn(api, "activateCampaign");
    const activateSession = vi.spyOn(api, "activateSession");
    const activateScene = vi.spyOn(api, "activateScene");
    const user = userEvent.setup();
    const firstView = mount();
    await screen.findByText("Harbor", { selector: ".map-primary-actions strong" });
    await user.click(screen.getByRole("button", { name: "Смени карта" }));
    await user.click(screen.getByRole("button", { name: /Cavern.*Използвай карта/ }));
    await screen.findByText("Cavern", { selector: ".map-primary-actions strong" });
    expect(activate).toHaveBeenCalledExactlyOnceWith(inactiveMap.id);
    expect(api.assignSceneMap).not.toHaveBeenCalled();
    expect(firstView.client.getQueryData<SceneMap[]>(["scene-maps", "c1", scene.id])?.filter((item) => item.is_active).map((item) => item.id)).toEqual([inactiveMap.id]);
    firstView.unmount();
    mount();
    await screen.findByText("Cavern", { selector: ".map-primary-actions strong" });
    expect(api.sceneMaps).toHaveBeenCalledTimes(2);
    expect(api.playerDisplayShowMap).not.toHaveBeenCalled();
    expect(api.runtime).not.toHaveBeenCalled();
    expect(activateCampaign).not.toHaveBeenCalled();
    expect(activateSession).not.toHaveBeenCalled();
    expect(activateScene).not.toHaveBeenCalled();
  });

  it("searches visual bundled cards and imports the selection directly into the scene", async () => {
    vi.spyOn(api, "bundledAssetPackMaps").mockResolvedValue([{ id: "harbor", pack_id: "pack", title: "Harbor bundled", collection: "Coast", group: "Water", category_key: "sea", category_label: "Sea", width: 320, height: 180, tags: ["port"], grid: { px_per_cell: 40, offset_x: 0, offset_y: 0 } } as Awaited<ReturnType<typeof api.bundledAssetPackMaps>>[number]]);
    vi.mocked(api.bundledAssetPacks).mockResolvedValue([{ id: "pack", title: "Maps", asset_count: 1, category_count: 1, collections: ["Coast"] }]);
    vi.spyOn(api, "addBundledMapToCampaign").mockResolvedValue({ asset, map, created_asset: true, created_map: true });
    const user = userEvent.setup();
    mount();
    await user.click(screen.getByRole("button", { name: "Добави карта" }));
    const card = await screen.findByRole("button", { name: /Harbor bundled.*Sea/ });
    expect(card.querySelector("img")).toHaveAttribute("src", api.bundledMapPreviewUrl("pack", "harbor"));
    await user.type(screen.getByLabelText("Bundled map search"), "missing");
    expect(screen.queryByRole("button", { name: /Harbor bundled.*Sea/ })).not.toBeInTheDocument();
    await user.clear(screen.getByLabelText("Bundled map search"));
    await user.click(screen.getByRole("button", { name: "Използвай избраната карта" }));
    await waitFor(() => expect(api.assignSceneMap).toHaveBeenCalledTimes(1));
    expect(api.addBundledMapToCampaign).toHaveBeenCalledWith("c1", { pack_id: "pack", asset_id: "harbor" });
    expect(api.playerDisplayShowMap).not.toHaveBeenCalled();
    await user.click(await screen.findByRole("button", { name: "Смени карта" }));
    await user.click(screen.getByRole("button", { name: "Използвай избраната карта" }));
    await waitFor(() => expect(api.addBundledMapToCampaign).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(screen.queryByText("Готови карти")).not.toBeInTheDocument());
    expect(api.assignSceneMap).toHaveBeenCalledTimes(1);
  });

  it("creates the required scene in the selected session and selects it only after assignment", async () => {
    const select = vi.fn();
    const user = userEvent.setup();
    const { client } = mount({ scenes: [], selectedSceneId: null, setSelectedSceneId: select });
    expect(screen.getByText(/Ще създадем сцена за нея в текущата сесия/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Добави карта" }));
    await user.click(await screen.findByRole("button", { name: /Harbor.*Използвай карта/ }));
    await waitFor(() => expect(select).toHaveBeenCalledWith(scene.id));
    expect(api.createScene).toHaveBeenCalledWith("c1", { title: map.name, session_id: "session1" });
    expect(client.getQueryData(["scenes", "c1"])).toEqual([scene]);
    expect(client.getQueryData(["scene-maps", "c1", scene.id])).toEqual([sceneMap]);
    expect(api.playerDisplayShowMap).not.toHaveBeenCalled();
  });

  it("does not assign a late upload after changing the working session", async () => {
    let resolve!: (value: Asset) => void;
    vi.spyOn(api, "uploadAsset").mockReturnValue(new Promise((done) => { resolve = done; }));
    vi.spyOn(api, "createMap").mockResolvedValue(map);
    const user = userEvent.setup();
    const { client, rerender } = mount();
    await user.click(screen.getByRole("button", { name: "Добави карта" }));
    await user.upload(screen.getByLabelText("Качи карта"), new File(["png"], "map.png", { type: "image/png" }));
    rerender(<QueryClientProvider client={client}><MapDisplayWidget {...baseProps} selectedSessionId="session2" selectedSceneId={null} /></QueryClientProvider>);
    await act(async () => resolve(asset));
    expect(api.assignSceneMap).not.toHaveBeenCalled();
    expect(api.createScene).not.toHaveBeenCalled();
    expect(api.playerDisplayShowMap).not.toHaveBeenCalled();
  });

  it("reuses a newly created scene after assignment fails, with an operable retry", async () => {
    vi.mocked(api.assignSceneMap).mockRejectedValueOnce(new Error("temporary failure")).mockResolvedValue(sceneMap);
    const select = vi.fn();
    const user = userEvent.setup();
    mount({ scenes: [], selectedSceneId: null, setSelectedSceneId: select });
    await user.click(screen.getByRole("button", { name: "Добави карта" }));
    await user.click(await screen.findByRole("button", { name: /Harbor.*Използвай карта/ }));
    expect(await screen.findByText(/Картата не е свързана/)).toBeInTheDocument();
    expect(select).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /Harbor.*Използвай карта/ }));
    await waitFor(() => expect(select).toHaveBeenCalledWith(scene.id));
    expect(api.createScene).toHaveBeenCalledTimes(1);
    expect(api.assignSceneMap).toHaveBeenCalledTimes(2);
    expect(api.playerDisplayShowMap).not.toHaveBeenCalled();
  });

  it("guards dirty map changes and publishes only the saved scene-map id", async () => {
    vi.mocked(api.sceneMaps).mockResolvedValue([sceneMap]);
    const user = userEvent.setup();
    mount();
    await screen.findByRole("button", { name: "Смени карта" });
    await user.click(screen.getByText("Мрежа и настройки за екрана"));
    fireEvent.change(screen.getByLabelText("Grid size"), { target: { value: "77" } });
    await user.click(screen.getByRole("button", { name: "Смени карта" }));
    vi.mocked(window.confirm).mockReturnValue(false);
    await user.click(screen.getByRole("button", { name: /Harbor.*Използвай карта/ }));
    expect(api.assignSceneMap).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Grid size")).toHaveValue(77);
    await user.click(screen.getByRole("button", { name: "Покажи на играчите" }));
    expect(api.playerDisplayShowMap).toHaveBeenCalledWith(sceneMap.id);
    expect(screen.getByText(/Показва се последният записан вариант/)).toBeInTheDocument();
  });
});
