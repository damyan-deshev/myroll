import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CombatTrackerWidget } from "./App";
import { api } from "./api";
import type { CombatEncounter, CombatantRecord } from "./types";

const stamp = { created_at: "2026-11-14", updated_at: "2026-11-14" };
const a: CombatantRecord = { ...stamp, id: "a", campaign_id: "c", encounter_id: "fight", entity_id: null, token_id: null, name: "Guard A", disposition: "enemy", initiative: 10, order_index: 0, armor_class: 12, hp_current: 20, hp_max: 20, hp_temp: 0, conditions: [], public_status: [], notes: "A notes", public_visible: true, is_defeated: false, portrait_asset_id: null, portrait_asset_name: null };
const b: CombatantRecord = { ...a, id: "b", name: "Guard B", order_index: 1, notes: "B notes" };
const fight: CombatEncounter = { ...stamp, id: "fight", campaign_id: "c", session_id: null, scene_id: null, title: "Fight", status: "active", round: 1, active_combatant_id: "a", combatants: [a, b] };
const empty: CombatEncounter = { ...fight, id: "empty", title: "Empty", active_combatant_id: null, combatants: [] };
let serverEncounters: CombatEncounter[];

function mount(advancedInterface = true) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(<QueryClientProvider client={client}><CombatTrackerWidget advancedInterface={advancedInterface} campaigns={[]} sessions={[]} scenes={[]} selectedCampaign={null} selectedCampaignId="c" selectedSessionId={null} selectedSceneId={null} setSelectedCampaignId={() => {}} setSelectedSessionId={() => {}} setSelectedSceneId={() => {}} /></QueryClientProvider>);
}

beforeEach(() => {
  serverEncounters = [fight, empty];
  vi.spyOn(api, "combatEncounters").mockImplementation(async () => ({ encounters: serverEncounters, updated_at: stamp.updated_at }));
  vi.spyOn(api, "entities").mockResolvedValue({ entities: [], updated_at: stamp.updated_at });
  vi.spyOn(window, "confirm").mockReturnValue(false);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("Combat draft lifecycle", () => {
  it("shows the current order first and reveals HP, AC and initiative when a participant is selected", async () => {
    mount(false);
    expect(await screen.findByText("Guard A · На ход")).toBeVisible();
    expect(screen.getByRole("button", { name: "Следващ ход" })).toBeEnabled();
    expect(screen.queryByLabelText("Encounter title")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Combatant name")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Guard A · На ход").closest("button")!);
    expect(screen.getByLabelText("Combatant initiative")).toHaveValue(10);
    expect(screen.getByLabelText("Combatant AC")).toHaveValue(12);
    expect(screen.getByLabelText("Combatant HP current")).toHaveValue("20");
    fireEvent.change(screen.getByLabelText("Combatant notes"), { target: { value: "Unsaved injury" } });
    expect(screen.getByRole("button", { name: "Покажи реда на играчите" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Добави участник" }));
    expect(window.confirm).toHaveBeenCalled();
    expect(screen.getByLabelText("Combatant notes")).toHaveValue("Unsaved injury");
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByRole("button", { name: "Добави участник" }));
    expect(screen.getByLabelText("Combatant name")).toHaveValue("");
    fireEvent.change(screen.getByLabelText("Combatant name"), { target: { value: "Fresh enemy" } });
    expect(screen.getByLabelText("Combatant name")).toHaveValue("Fresh enemy");
    expect(screen.getByRole("button", { name: "Добави в битката" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Запази участника" })).not.toBeInTheDocument();
  });

  it("starts a separate encounter draft only after the normal new-battle action", async () => {
    mount(false);
    await screen.findByText("Guard A · На ход");
    fireEvent.click(screen.getByRole("button", { name: "Нова битка" }));
    expect(screen.getByLabelText("Encounter title")).toHaveValue("");
    fireEvent.change(screen.getByLabelText("Encounter title"), { target: { value: "A new fight" } });
    expect(screen.getByLabelText("Encounter title")).toHaveValue("A new fight");
    expect(screen.getByRole("button", { name: "Създай битката" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Запази битката" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Избери битка")).toHaveValue("");
  });

  it("guards the combat-order row selector and clears old combatant data for an empty encounter", async () => {
    mount();
    await waitFor(() => expect(screen.getByLabelText("Combatant name")).toHaveValue("Guard A"));
    fireEvent.change(screen.getByLabelText("Combatant notes"), { target: { value: "Unwritten clue" } });
    fireEvent.click(screen.getByText("Guard B", { selector: "strong" }).closest("button")!);
    expect(window.confirm).toHaveBeenCalled();
    expect(screen.getByLabelText("Combatant notes")).toHaveValue("Unwritten clue");
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByText("Empty · round 1"));
    await waitFor(() => expect(screen.getByLabelText("Combatant name")).toHaveValue(""));
    expect(screen.getByLabelText("Combatant notes")).toHaveValue("");
    expect(screen.getByLabelText("Combatant initiative")).toHaveValue(null);
    expect(screen.getByRole("button", { name: "Save combatant" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Combatant name"), { target: { value: "Fresh enemy" } });
    expect(screen.getByLabelText("Combatant name")).toHaveValue("Fresh enemy");
    expect(screen.getAllByRole("status").some((element) => element.textContent?.startsWith("Unsaved"))).toBe(true);
  });

  it("preserves further combatant edits made while the previous save is pending", async () => {
    let finish!: (value: CombatEncounter) => void;
    vi.spyOn(api, "patchCombatant").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    mount();
    await waitFor(() => expect(screen.getByLabelText("Combatant name")).toHaveValue("Guard A"));
    fireEvent.change(screen.getByLabelText("Combatant notes"), { target: { value: "Submitted" } });
    fireEvent.click(screen.getByText("Save combatant"));
    await waitFor(() => expect(api.patchCombatant).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Combatant notes"), { target: { value: "Newer draft" } });
    const saved = { ...fight, combatants: [{ ...a, notes: "Submitted" }, b] };
    serverEncounters = [saved, empty];
    await act(async () => finish(saved));
    expect(screen.getByLabelText("Combatant notes")).toHaveValue("Newer draft");
  });

  it("does not pull selection back when an earlier encounter save finishes", async () => {
    let finish!: (value: CombatEncounter) => void;
    vi.spyOn(api, "patchCombatEncounter").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    mount();
    await waitFor(() => expect(screen.getByLabelText("Encounter title")).toHaveValue("Fight"));
    fireEvent.change(screen.getByLabelText("Encounter title"), { target: { value: "Submitted fight" } });
    fireEvent.click(screen.getByText("Save encounter"));
    await waitFor(() => expect(api.patchCombatEncounter).toHaveBeenCalled());
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByText("Empty · round 1"));
    fireEvent.change(screen.getByLabelText("Encounter title"), { target: { value: "Other newer draft" } });
    const saved = { ...fight, title: "Submitted fight" };
    serverEncounters = [saved, empty];
    await act(async () => finish(saved));
    expect(screen.getByLabelText("Encounter title")).toHaveValue("Other newer draft");
    expect(screen.getByLabelText("Combatant name")).toHaveValue("");
  });

  it("does not overwrite a different combatant selected while a save is pending", async () => {
    let finish!: (value: CombatEncounter) => void;
    vi.spyOn(api, "patchCombatant").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    mount();
    await waitFor(() => expect(screen.getByLabelText("Combatant name")).toHaveValue("Guard A"));
    fireEvent.change(screen.getByLabelText("Combatant notes"), { target: { value: "Submitted" } });
    fireEvent.click(screen.getByText("Save combatant"));
    await waitFor(() => expect(api.patchCombatant).toHaveBeenCalled());
    vi.mocked(window.confirm).mockReturnValue(true);
    fireEvent.click(screen.getByText("Guard B", { selector: "strong" }).closest("button")!);
    fireEvent.change(screen.getByLabelText("Combatant notes"), { target: { value: "B newer draft" } });
    const saved = { ...fight, combatants: [{ ...a, notes: "Submitted" }, b] };
    serverEncounters = [saved, empty];
    await act(async () => finish(saved));
    expect(screen.getByLabelText("Combatant name")).toHaveValue("Guard B");
    expect(screen.getByLabelText("Combatant notes")).toHaveValue("B newer draft");
  });

  it("keeps a newer new-combatant draft when an earlier create finishes in an empty encounter", async () => {
    serverEncounters = [empty];
    let finish!: (value: CombatEncounter) => void;
    vi.spyOn(api, "createCombatant").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    mount();
    await waitFor(() => expect(screen.getByLabelText("Encounter title")).toHaveValue("Empty"));
    fireEvent.change(screen.getByLabelText("Combatant name"), { target: { value: "Submitted enemy" } });
    fireEvent.click(screen.getByText("Add combatant"));
    await waitFor(() => expect(api.createCombatant).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Combatant name"), { target: { value: "Newer enemy draft" } });
    const saved = { ...empty, combatants: [{ ...a, encounter_id: "empty", name: "Submitted enemy" }] };
    serverEncounters = [saved];
    await act(async () => finish(saved));
    expect(screen.getByLabelText("Combatant name")).toHaveValue("Newer enemy draft");
    expect(screen.getByRole("button", { name: "Save combatant" })).toBeDisabled();
  });

  it("clears the form after deleting the last combatant", async () => {
    serverEncounters = [{ ...fight, combatants: [a] }];
    vi.spyOn(api, "deleteCombatant").mockImplementation(async () => {
      const result = { ...fight, combatants: [], active_combatant_id: null };
      serverEncounters = [result];
      return { deleted_combatant_id: "a", encounter: result };
    });
    mount();
    await waitFor(() => expect(screen.getByLabelText("Combatant name")).toHaveValue("Guard A"));
    fireEvent.click(screen.getByText("Delete combatant"));
    await waitFor(() => expect(screen.getByLabelText("Combatant name")).toHaveValue(""));
    expect(screen.getByLabelText("Combatant notes")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save combatant" })).toBeDisabled();
  });

  it("keeps a newer new-encounter draft when its earlier create finishes", async () => {
    serverEncounters = [];
    let finish!: (value: CombatEncounter) => void;
    vi.spyOn(api, "createCombatEncounter").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    mount();
    fireEvent.change(screen.getByLabelText("Encounter title"), { target: { value: "Submitted encounter" } });
    fireEvent.click(screen.getByText("New encounter"));
    await waitFor(() => expect(api.createCombatEncounter).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Encounter title"), { target: { value: "Newer encounter draft" } });
    const saved = { ...empty, id: "created", title: "Submitted encounter" };
    serverEncounters = [saved];
    await act(async () => finish(saved));
    expect(screen.getByLabelText("Encounter title")).toHaveValue("Newer encounter draft");
    expect(screen.getByRole("button", { name: "Save encounter" })).toBeDisabled();
  });
});
