import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ComponentProps } from "react";
import { AdventureWidget } from "./App";
import { api } from "./api";
import type { AdventureSectionDetail, AdventureSource } from "./types";

const now = "2026-11-14T10:00:00Z";
let source: AdventureSource;
let section: AdventureSectionDetail;

function props(advancedInterface = false): ComponentProps<typeof AdventureWidget> {
  return {
    advancedInterface, campaigns: [], sessions: [], scenes: [], selectedCampaign: null,
    selectedCampaignId: "c1", selectedSessionId: "s1", selectedSceneId: null,
    setSelectedCampaignId: vi.fn(), setSelectedSessionId: vi.fn(), setSelectedSceneId: vi.fn()
  };
}
function mount() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const view = render(<QueryClientProvider client={client}><AdventureWidget {...props()} /></QueryClientProvider>);
  return { ...view, advanced: () => view.rerender(<QueryClientProvider client={client}><AdventureWidget {...props(true)} /></QueryClientProvider>) };
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Unexpected real request"); }));
  source = { id: "source1", campaign_id: "c1", title: "The Copper Gate", original_filename: "gate.md", lifecycle_status: "imported",
    import_revision: 1, decoded_char_count: 100, section_count: 1, extraction_flags: [], license_name: null, license_url: null,
    attribution_text: null, established_at: null, quarantined_at: null, created_at: now, updated_at: now };
  section = { id: "section1", campaign_id: "c1", source_id: source.id, parent_section_id: null, import_revision: 1, order_index: 0,
    depth: 1, heading: "At the gate", heading_path: ["At the gate"], body_hash: "hash", start_line: 1, end_line: 3,
    block_type: "adventure_section", review_status: "unreviewed", extraction_flags: [], corpus_eligible: false, blocking_flags: [],
    reviewed_at: null, quarantined_at: null, body: "Private adventure text", preview_body: "Private adventure text", created_at: now, updated_at: now };
  vi.spyOn(api, "adventureSources").mockImplementation(async () => ({ sources: [{ ...source }], updated_at: now }));
  vi.spyOn(api, "adventureSource").mockImplementation(async () => ({ source: { ...source }, sections: [{ ...section }], updated_at: now }));
  vi.spyOn(api, "adventureSection").mockImplementation(async () => ({ ...section }));
  vi.spyOn(api, "llmProviderProfiles").mockResolvedValue({ profiles: [], updated_at: now });
  vi.spyOn(api, "adventureSpine").mockResolvedValue({ artifacts: [], sections: [] } as unknown as Awaited<ReturnType<typeof api.adventureSpine>>);
  vi.spyOn(api, "adventureDependencies").mockResolvedValue({ cards: [] } as unknown as Awaited<ReturnType<typeof api.adventureDependencies>>);
  vi.spyOn(api, "adventureProgress").mockResolvedValue({ overlays: [], pins: [], eligibility_window: { local_sections: [], review_required_sections: [], metadata_only_sections: [], foresight_dependency_cards: [], overflow_counts: { reviewed: 0, suggested: 0, module_only: 0 } } } as unknown as Awaited<ReturnType<typeof api.adventureProgress>>);
  vi.spyOn(api, "savedPrepBlocks").mockResolvedValue({ saved_prep_blocks: [] } as unknown as Awaited<ReturnType<typeof api.savedPrepBlocks>>);
  vi.spyOn(api, "savedSessionPrepBlocks").mockResolvedValue({ saved_session_prep_blocks: [] } as unknown as Awaited<ReturnType<typeof api.savedSessionPrepBlocks>>);
  vi.spyOn(api, "latestPrepContextPacket").mockResolvedValue({} as Awaited<ReturnType<typeof api.latestPrepContextPacket>>);
  vi.spyOn(api, "latestPrepMergedContextPacket").mockResolvedValue({} as Awaited<ReturnType<typeof api.latestPrepMergedContextPacket>>);
  vi.spyOn(api, "memoryEntries").mockResolvedValue({ entries: [], updated_at: now });
  vi.spyOn(api, "sessionRecaps").mockResolvedValue({ recaps: [], updated_at: now });
  vi.spyOn(api, "notes").mockResolvedValue({ notes: [], updated_at: now });
  vi.spyOn(api, "planningMarkers").mockResolvedValue({ planning_markers: [], updated_at: now });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("Adventure task disclosure", () => {
  it("explains the manual review prerequisite and never approves the source automatically", async () => {
    const patchSource = vi.spyOn(api, "patchAdventureSource").mockImplementation(async (_campaign, _source, patch) => {
      source = { ...source, ...patch };
      return { ...source };
    });
    const patchSection = vi.spyOn(api, "patchAdventureSection").mockImplementation(async (_campaign, _section, patch) => {
      section = { ...section, ...patch };
      return { ...section };
    });
    mount();
    expect(await screen.findByText("Private adventure text")).toBeVisible();
    const establish = screen.getByRole("button", { name: "Използвай за подготовка" });
    expect(establish).toBeDisabled();
    expect(screen.getByText(/Първо отвори раздел/)).toBeVisible();
    expect(patchSource).not.toHaveBeenCalled();
    expect(patchSection).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Прегледах този раздел" }));
    await waitFor(() => expect(establish).toBeEnabled());
    expect(patchSource).not.toHaveBeenCalled();
    fireEvent.click(establish);
    await waitFor(() => expect(patchSource).toHaveBeenCalledWith("c1", "source1", { lifecycle_status: "established" }));
  });

  it("keeps simple progress and reading in normal mode while technical tools require Advanced", async () => {
    source.lifecycle_status = "established";
    section.review_status = "reviewed";
    const view = mount();
    expect(await screen.findByText("Private adventure text")).toBeVisible();
    expect(screen.getByLabelText("Напредък за този раздел")).toBeVisible();
    expect(screen.queryByText("Spine Harness")).not.toBeInTheDocument();
    expect(screen.queryByText("Dependency Cards")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Generate eligible summaries" })).not.toBeInTheDocument();
    expect(api.adventureDependencies).not.toHaveBeenCalled();
    view.advanced();
    expect(await screen.findByText("Spine Harness")).toBeVisible();
    expect(screen.getByRole("button", { name: "Generate eligible summaries" })).toBeDisabled();
    expect(screen.getByText("Private adventure text")).toBeVisible();
  });

  it("keeps extraction warnings visible without suggesting review can bypass them", async () => {
    section.blocking_flags = ["unsupported_table"];
    mount();
    expect(await screen.findByText(/Потвърждаването на прегледа не премахва проблема/)).toBeVisible();
    expect(screen.getByText("Private adventure text")).toBeVisible();
  });
});
