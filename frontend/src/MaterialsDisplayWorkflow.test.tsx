import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AssetLibraryWidget, PlayerDisplayWidget } from "./App";
import { api } from "./api";
import type { Asset, PlayerDisplayState } from "./types";

const stamp = { created_at: "2026-11-14", updated_at: "2026-11-14" };
const asset: Asset = { ...stamp, id: "image", campaign_id: "campaign", kind: "handout_image", visibility: "private", name: "A clue", mime_type: "image/png", byte_size: 12, checksum: "abc", relative_path: "abc.png", original_filename: "clue.png", width: 100, height: 80, duration_ms: null, tags: [] };
const display: PlayerDisplayState = { mode: "text", title: "Public only", subtitle: null, active_campaign_id: null, active_campaign_name: null, active_session_id: null, active_session_title: null, active_scene_id: null, active_scene_title: null, payload: { type: "public_snippet", title: "Public only", body: "A safe clue" }, revision: 1, identify_revision: 0, identify_until: null, updated_at: stamp.updated_at };
const props = { campaigns: [], sessions: [], scenes: [], selectedCampaign: null, selectedCampaignId: "campaign", selectedSessionId: null, selectedSceneId: null, setSelectedCampaignId: vi.fn(), setSelectedSessionId: vi.fn(), setSelectedSceneId: vi.fn() };
function mount(ui: React.ReactElement) { const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } }); return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>); }
beforeEach(() => {
  vi.spyOn(api, "assets").mockResolvedValue([asset]);
  vi.spyOn(api, "playerDisplay").mockResolvedValue(display);
  vi.spyOn(api, "playerDisplayShowImage").mockResolvedValue(display);
  vi.spyOn(api, "setAssetVisibility").mockResolvedValue({ ...asset, visibility: "public_displayable" });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("normal materials and player controls", () => {
  it("keeps technical upload fields out and separates permission from publication", async () => {
    mount(<AssetLibraryWidget {...props} />);
    await screen.findByRole("img", { name: asset.name });
    expect(screen.queryByLabelText("Asset kind")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Покажи на играчите" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Разреши показване" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Покажи на играчите" })).toBeEnabled());
    expect(api.playerDisplayShowImage).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Покажи на играчите" }));
    await waitFor(() => expect(api.playerDisplayShowImage).toHaveBeenCalledWith({ asset_id: asset.id, title: asset.name, caption: null, fit_mode: "fit" }));
  });
  it("previews only the public projection without creating a player heartbeat", async () => {
    const publicText = vi.spyOn(api, "notes");
    mount(<PlayerDisplayWidget />);
    expect(await screen.findByText("A safe clue")).toBeInTheDocument();
    expect(screen.getByText("Няма свързан екран")).toBeInTheDocument();
    expect(screen.queryByText("Heartbeat")).not.toBeInTheDocument();
    expect(publicText).not.toHaveBeenCalled();
  });
  it("handles blocked player window and keeps hide/pause explicit", async () => {
    const hide = vi.spyOn(api, "playerDisplayBlackout").mockImplementation(async () => {
      const hidden: PlayerDisplayState = { ...display, mode: "blackout", title: null };
      vi.mocked(api.playerDisplay).mockResolvedValue(hidden);
      return hidden;
    });
    vi.spyOn(window, "open").mockReturnValue(null);
    mount(<PlayerDisplayWidget />);
    await screen.findByText("A safe clue");
    expect(hide).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Отвори екрана" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Браузърът блокира");
    fireEvent.click(screen.getByRole("button", { name: "Скрий" }));
    await screen.findByText("Скрит екран");
    expect(hide).toHaveBeenCalledOnce();
    expect(screen.queryByText("A safe clue")).not.toBeInTheDocument();
  });
  it("prevents late upload completion affecting another campaign", async () => {
    let finish!: (value: Awaited<ReturnType<typeof api.uploadAssetsBatch>>) => void;
    vi.spyOn(api, "uploadAssetsBatch").mockReturnValue(new Promise(resolve => { finish = resolve; }));
    mount(<AssetLibraryWidget {...props} />);
    fireEvent.click(screen.getByRole("button", { name: "Добави изображения" }));
    fireEvent.change(screen.getByLabelText("Asset files"), { target: { files: [new File(["png"], "clue.png", { type: "image/png" })] } });
    fireEvent.click(screen.getByRole("button", { name: "Качи" }));
    await waitFor(() => expect(api.uploadAssetsBatch).toHaveBeenCalledOnce());
    // Unmounting the scope must not let its completion populate a different campaign.
    cleanup();
    vi.mocked(api.assets).mockResolvedValue([]);
    mount(<AssetLibraryWidget {...props} selectedCampaignId="other" />);
    await act(async () => finish({ results: [{ filename: "clue.png", asset, map: null, error: null }] }));
    expect(screen.queryByRole("img", { name: asset.name })).not.toBeInTheDocument();
  });
});
