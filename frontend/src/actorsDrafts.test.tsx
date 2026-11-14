import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PartyTrackerWidget } from "./App";
import { api } from "./api";
import type { EntityRecord, CustomFieldDefinition, PartyTrackerConfig } from "./types";

const stamp = { created_at: "2026-11-14", updated_at: "2026-11-14" };
const actor: EntityRecord = { ...stamp, id: "aria", campaign_id: "c", kind: "pc", name: "Aria", display_name: null, visibility: "private", portrait_asset_id: null, portrait_asset_name: null, portrait_asset_visibility: null, tags: [], notes: "Saved notes", field_values: { level: 5 } };
const other: EntityRecord = { ...actor, id: "boris", name: "Boris", notes: "Boris notes" };
const field: CustomFieldDefinition = { ...stamp, id: "level", campaign_id: "c", key: "level", label: "Level", field_type: "number", applies_to: ["pc"], required: false, default_value: null, options: [], public_by_default: false, sort_order: 0 };
const party: PartyTrackerConfig = { id: "party", campaign_id: "c", layout: "standard", members: [], fields: [], updated_at: "2026-11-14" };

function mount(advancedInterface = true) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(<QueryClientProvider client={client}><PartyTrackerWidget advancedInterface={advancedInterface} campaigns={[]} sessions={[]} scenes={[]} selectedCampaign={null} selectedCampaignId="c" selectedSessionId={null} selectedSceneId={null} setSelectedCampaignId={() => {}} setSelectedSessionId={() => {}} setSelectedSceneId={() => {}} /></QueryClientProvider>);
  return client;
}

beforeEach(() => {
  vi.spyOn(api, "entities").mockResolvedValue({ entities: [actor, other], updated_at: stamp.updated_at });
  vi.spyOn(api, "customFields").mockResolvedValue({ fields: [field], updated_at: stamp.updated_at });
  vi.spyOn(api, "partyTracker").mockResolvedValue(party);
  vi.spyOn(api, "assets").mockResolvedValue([]);
  vi.spyOn(window, "confirm").mockReturnValue(false);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Actor editor drafts", () => {
  it("keeps existing custom values editable while hiding the schema designer in normal mode", async () => {
    mount(false);
    await waitFor(() => expect(screen.getByLabelText("Entity name")).toHaveValue("Aria"));
    expect(screen.getByPlaceholderText("number")).toHaveValue("5");
    expect(screen.getByRole("button", { name: "Запази свойствата" })).toBeVisible();
    expect(screen.queryByLabelText("Custom field key")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New field" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Entity kind")).not.toBeVisible();
    fireEvent.click(screen.getByText("Още за персонажа"));
    expect(screen.getByLabelText("Entity kind")).toBeVisible();
  });

  it("opens a clean new actor form on request and protects its draft when selection changes", async () => {
    mount(false);
    await waitFor(() => expect(screen.getByLabelText("Entity name")).toHaveValue("Aria"));
    fireEvent.click(screen.getByRole("button", { name: "Нов персонаж" }));
    expect(screen.getByLabelText("Entity name")).toHaveValue("");
    expect(screen.getByLabelText("Entity notes")).toHaveValue("");
    expect(screen.getByLabelText("Entity visibility")).toHaveValue("private");
    fireEvent.change(screen.getByLabelText("Entity name"), { target: { value: "Unfinished NPC" } });
    fireEvent.click(screen.getByText("Boris"));
    expect(window.confirm).toHaveBeenCalled();
    expect(screen.getByLabelText("Entity name")).toHaveValue("Unfinished NPC");
    expect(screen.getByRole("button", { name: "Създай персонажа" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Запази персонажа" })).not.toBeInTheDocument();
  });

  it("keeps actor edits when another actor is selected and discarding is cancelled", async () => {
    mount();
    await waitFor(() => expect(screen.getByLabelText("Entity name")).toHaveValue("Aria"));
    fireEvent.change(screen.getByLabelText("Entity notes"), { target: { value: "Unwritten clue" } });
    fireEvent.change(screen.getByPlaceholderText("number"), { target: { value: "6" } });
    fireEvent.click(screen.getByText("Boris · pc"));
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("Actor metadata"));
    expect(screen.getByLabelText("Entity name")).toHaveValue("Aria");
    expect(screen.getByLabelText("Entity notes")).toHaveValue("Unwritten clue");
    expect(screen.getByPlaceholderText("number")).toHaveValue("6");
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByText("Boris · pc"));
    await waitFor(() => expect(screen.getByLabelText("Entity notes")).toHaveValue("Boris notes"));
  });

  it("saving field values and background refetch preserve independent actor, field, and party edits", async () => {
    const save = vi.spyOn(api, "patchEntityFieldValues").mockResolvedValue({ ...actor, field_values: { level: 6 } });
    const client = mount();
    await waitFor(() => expect(screen.getByLabelText("Entity notes")).toHaveValue("Saved notes"));
    fireEvent.change(screen.getByLabelText("Entity notes"), { target: { value: "Unwritten clue" } });
    fireEvent.change(screen.getByLabelText("Custom field label"), { target: { value: "Experience level" } });
    fireEvent.change(screen.getByLabelText("Party layout"), { target: { value: "compact" } });
    fireEvent.change(screen.getByPlaceholderText("number"), { target: { value: "6" } });
    fireEvent.click(screen.getByText("Save values"));
    await waitFor(() => expect(save).toHaveBeenCalledWith("aria", { level: 6 }));
    await act(async () => {
      await client.invalidateQueries({ queryKey: ["entities", "c"] });
      await client.invalidateQueries({ queryKey: ["custom-fields", "c"] });
      await client.invalidateQueries({ queryKey: ["party-tracker", "c"] });
    });
    expect(screen.getByLabelText("Entity notes")).toHaveValue("Unwritten clue");
    expect(screen.getByLabelText("Custom field label")).toHaveValue("Experience level");
    expect(screen.getByLabelText("Party layout")).toHaveValue("compact");
    expect(screen.getByRole("button", { name: /Publish party/ })).toBeDisabled();
  });

  it("requires explicit discard before clearing a dirty custom field form", async () => {
    mount();
    await waitFor(() => expect(screen.getByLabelText("Custom field label")).toHaveValue("Level"));
    fireEvent.change(screen.getByLabelText("Custom field label"), { target: { value: "Experience level" } });
    fireEvent.click(screen.getByText("Clear field form"));
    expect(screen.getByLabelText("Custom field label")).toHaveValue("Experience level");
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByText("Clear field form"));
    expect(screen.getByLabelText("Custom field label")).toHaveValue("");
    expect(screen.getByLabelText("Custom field key")).toBeEnabled();
  });
});
