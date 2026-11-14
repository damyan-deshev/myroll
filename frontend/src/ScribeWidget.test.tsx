import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ComponentProps } from "react";
import { ScribeWidget } from "./App";
import { api, ApiError } from "./api";
import type { LlmContextPackage, LlmProviderProfile, LlmRun, ProposalSetDetail, Session, SessionTranscriptEvent } from "./types";

const timestamp = "2026-11-14T10:00:00Z";
const provider: LlmProviderProfile = {
  id: "provider-a", label: "Provider A", vendor: "custom", base_url: "http://provider.invalid/v1", model_id: "mock-model",
  key_source: { type: "none", ref: null }, conformance_level: "level_2_json_validated", capabilities: {},
  last_probe_result: null, probed_at: null, created_at: timestamp, updated_at: timestamp
};
const boundSession: Session = { id: "session-a", campaign_id: "campaign-a", title: "Session A", starts_at: null, ended_at: null, created_at: timestamp, updated_at: timestamp,
  ai_provider: { provider_profile_id: provider.id, label: provider.label, vendor: provider.vendor, transport: "chat_completions", base_url: provider.base_url,
    model_id: provider.model_id, key_source: provider.key_source, conformance_level: provider.conformance_level, capabilities: {}, bound_at: timestamp } };
const transcript: SessionTranscriptEvent = {
  id: "event-a", campaign_id: "campaign-a", session_id: "session-a", scene_id: "scene-a", corrects_event_id: null,
  event_type: "live_dm_note", body: "A copper key was found", source: "typed", public_safe: false, order_index: 0,
  created_at: timestamp, updated_at: timestamp, corrected_by_event_id: null
};
const context: LlmContextPackage = {
  id: "context-a", campaign_id: "campaign-a", session_id: "session-a", scene_id: "scene-a",
  task_kind: "scene.branch_directions", scope_kind: "scene", visibility_mode: "gm_private", gm_instruction: "",
  source_refs: [], rendered_prompt: "Private prompt from A", source_ref_hash: "hash-a", source_classes: [], context_options: {},
  warnings: [], review_status: "reviewed", reviewed_at: timestamp, reviewed_by: "gm", token_estimate: 30,
  created_at: timestamp, updated_at: timestamp
};
const run: LlmRun = {
  id: "run-a", campaign_id: "campaign-a", session_id: "session-a", provider_profile_id: provider.id, context_package_id: context.id,
  parent_run_id: null, task_kind: "scene.branch_directions", status: "succeeded", error_code: null, error_message: null,
  parse_failure_reason: null, repair_attempted: false, request_metadata: {}, response_text: null, normalized_output: null,
  prompt_tokens_estimate: 30, duration_ms: 1, cancel_requested_at: null, created_at: timestamp, updated_at: timestamp
};

function proposals(id: string, title: string): ProposalSetDetail {
  return {
    proposal_set: {
      id, campaign_id: "campaign-a", session_id: "session-a", scene_id: "scene-a", llm_run_id: "run-a", context_package_id: "context-a",
      task_kind: "scene.branch_directions", scope_kind: "scene", title, status: "proposed", option_count: 1, selected_count: 0,
      active_marker_count: 0, rejected_count: 0, saved_count: 0, has_warnings: false, warning_count: 0, degraded: false,
      repair_attempted: false, created_at: timestamp, updated_at: timestamp
    },
    options: [{
      id: `${id}-option`, proposal_set_id: id, option_index: 0, stable_option_key: `${id}-key`, title: `${title} option`,
      summary: `${title} summary`, body: `${title} body`, consequences: "", reveals: "", stays_hidden: "", proposed_delta: {},
      planning_marker_text: `${title} marker`, status: "proposed", selected_at: null, canonized_at: null,
      active_planning_marker_id: null, created_at: timestamp, updated_at: timestamp
    }],
    planning_markers: [], run: null, context_package: null, normalization_warnings: []
  };
}

function props(overrides: Partial<ComponentProps<typeof ScribeWidget>> = {}): ComponentProps<typeof ScribeWidget> {
  return {
    advancedInterface: true,
    campaigns: [], sessions: [boundSession], scenes: [], selectedCampaign: null,
    selectedCampaignId: "campaign-a", selectedSessionId: "session-a", selectedSceneId: "scene-a",
    setSelectedCampaignId: vi.fn(), setSelectedSessionId: vi.fn(), setSelectedSceneId: vi.fn(), ...overrides
  };
}

function mount(initial = props()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const view = render(<QueryClientProvider client={client}><ScribeWidget {...initial} /></QueryClientProvider>);
  return { ...view, rerenderScribe: (next: ComponentProps<typeof ScribeWidget>) => view.rerender(
    <QueryClientProvider client={client}><ScribeWidget {...next} /></QueryClientProvider>
  ) };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

beforeEach(() => {
  // No network is permitted in these regressions, including any provider call.
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Unexpected real network request"); }));
  vi.spyOn(window, "confirm").mockReturnValue(true);
  vi.spyOn(api, "llmProviderProfiles").mockResolvedValue({ profiles: [provider], updated_at: timestamp });
  vi.spyOn(api, "llmProviderOptions").mockResolvedValue({ choices: [], default_model_id: "gpt-6.1-sol" });
  vi.spyOn(api, "transcriptEvents").mockImplementation(async (campaignId, sessionId) => ({
    events: campaignId === "campaign-a" && sessionId === "session-a" ? [transcript] : [],
    projection: campaignId === "campaign-a" && sessionId === "session-a" ? [transcript] : [], updated_at: timestamp
  }));
  vi.spyOn(api, "memoryCandidates").mockResolvedValue({ candidates: [], updated_at: timestamp });
  vi.spyOn(api, "entityAliases").mockResolvedValue([]);
  vi.spyOn(api, "proposalSets").mockResolvedValue({ proposal_sets: [], updated_at: timestamp });
  vi.spyOn(api, "planningMarkers").mockResolvedValue({ planning_markers: [], updated_at: timestamp });
  vi.spyOn(api, "publicSnippets").mockResolvedValue({ snippets: [], updated_at: timestamp });
  vi.spyOn(api, "sessionRecaps").mockResolvedValue({ recaps: [], updated_at: timestamp });
  vi.spyOn(api, "memoryEntries").mockResolvedValue({ entries: [], updated_at: timestamp });
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("Scribe scoped work", () => {
  it("keeps the normal live view focused and preserves its draft across disclosure changes", async () => {
    const normal = props({ advancedInterface: undefined });
    const view = mount(normal);
    await screen.findByText(transcript.body);
    expect(screen.queryByRole("button", { name: "Build Context Preview" })).not.toBeInTheDocument();
    expect(screen.queryByText("Memory Inbox")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("LLM provider profile")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Proposal cockpit")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Player-safe recap")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Предложи резюме" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Live DM note"), { target: { value: "Unfinished live note" } });
    view.rerenderScribe(props({ advancedInterface: true }));
    expect(screen.getByText("Memory Inbox")).toBeInTheDocument();
    expect(screen.getByLabelText("Live DM note")).toHaveValue("Unfinished live note");
    view.rerenderScribe({ ...normal, scribeMode: "review" });
    expect(screen.queryByText("Memory Inbox")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Live DM note")).toHaveValue("Unfinished live note");
    expect(screen.getByRole("button", { name: "Предложи резюме" })).toBeInTheDocument();
  });

  it("requires exact context preview and human review before a normal recap can be sent", async () => {
    const preview = { ...context, task_kind: "session.build_recap", review_status: "unreviewed" as const };
    vi.spyOn(api, "createContextPreview").mockResolvedValue(preview);
    vi.spyOn(api, "reviewContextPackage").mockResolvedValue({ ...preview, review_status: "reviewed" });
    const build = vi.spyOn(api, "buildSessionRecap");
    mount(props({ advancedInterface: false, scribeMode: "review" }));
    expect(screen.queryByRole("button", { name: "1. Прегледай материала" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Предложи резюме" }));
    const send = screen.getByRole("button", { name: "3. Изпрати и предложи резюме" });
    expect(send).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "1. Прегледай материала" }));
    expect(await screen.findByLabelText("Материал за AI резюме")).toHaveValue(context.rendered_prompt);
    expect(send).toBeDisabled();
    expect(screen.getByText(/Получател: Provider A/)).toHaveTextContent(provider.base_url);
    fireEvent.click(screen.getByRole("button", { name: "2. Потвърди прегледа" }));
    await waitFor(() => expect(send).toBeEnabled());
    expect(build).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("На какво да наблегне резюмето?"), { target: { value: "New focus" } });
    expect(send).toBeDisabled();
    expect(build).not.toHaveBeenCalled();
  });

  it("opens provider settings without requiring a campaign or session", async () => {
    mount(props({ advancedInterface: false, scribeMode: "settings", selectedCampaignId: null, selectedSessionId: null, selectedSceneId: null }));
    expect(await screen.findByLabelText("AI настройки за сесията")).toBeVisible();
    expect(screen.queryByLabelText("LLM provider profile")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Live DM note")).not.toBeInTheDocument();
    expect(screen.queryByText("Select a campaign to use Scribe.")).not.toBeInTheDocument();
  });

  it("requires an explicit session AI choice and shows the pinned model after global profile edits", async () => {
    const view = mount(props({ advancedInterface: false, scribeMode: "review", sessions: [{ ...boundSession, ai_provider: null }] }));
    fireEvent.click(screen.getByRole("button", { name: "Предложи резюме" }));
    expect(screen.getByRole("button", { name: "3. Изпрати и предложи резюме" })).toBeDisabled();
    expect(screen.getByText(/избери доставчик и модел за тази сесия/)).toBeVisible();
    vi.mocked(api.llmProviderProfiles).mockResolvedValue({ profiles: [{ ...provider, label: "Edited profile", model_id: "different-model" }], updated_at: timestamp });
    view.rerenderScribe(props({ advancedInterface: false, scribeMode: "review" }));
    expect(screen.getByText(/Получател: Provider A/)).toHaveTextContent("mock-model");
    expect(screen.queryByText(/Получател: Edited profile/)).not.toBeInTheDocument();
  });

  it("reopens the complete saved AI recap after leaving the normal assistant without publishing or updating the journal", async () => {
    const saved = { id: "saved-recap", campaign_id: "campaign-a", session_id: "session-a", source_llm_run_id: run.id,
      title: "Saved copper key recap", body_markdown: "The copper key opens the private library.", evidence_refs: [],
      public_safe: false, sensitivity_reason: null, created_at: timestamp, updated_at: timestamp };
    let savedRecaps: typeof saved[] = [];
    vi.mocked(api.sessionRecaps).mockImplementation(async () => ({ recaps: savedRecaps, updated_at: timestamp }));
    vi.spyOn(api, "createContextPreview").mockResolvedValue({ ...context, task_kind: "session.build_recap" });
    const generate = vi.spyOn(api, "buildSessionRecap").mockResolvedValue({ run, bundle: { privateRecap: { title: saved.title, bodyMarkdown: saved.body_markdown } }, candidates: [], rejected_drafts: [] });
    vi.spyOn(api, "saveSessionRecap").mockImplementation(async () => { savedRecaps = [saved]; return saved; });
    const patchJournal = vi.spyOn(api, "patchSession");
    const publish = vi.spyOn(api, "playerDisplayShowSnippet");
    const first = mount(props({ advancedInterface: false, scribeMode: "review" }));
    fireEvent.click(screen.getByRole("button", { name: "Предложи резюме" }));
    fireEvent.click(screen.getByRole("button", { name: "1. Прегледай материала" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "3. Изпрати и предложи резюме" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "3. Изпрати и предложи резюме" }));
    fireEvent.click(await screen.findByRole("button", { name: "Запази резюмето" }));
    await waitFor(() => expect(api.saveSessionRecap).toHaveBeenCalled());
    first.unmount();
    mount(props({ advancedInterface: false, scribeMode: "review" }));
    fireEvent.click(await screen.findByText("Запазени резюмета за тази сесия"));
    expect(screen.getByText(saved.body_markdown, { selector: "p" })).toBeVisible();
    expect(screen.getByText("Запазена AI чернова")).toBeVisible();
    expect(screen.queryByLabelText("Recap body")).not.toBeInTheDocument();
    expect(generate).toHaveBeenCalledTimes(1);
    expect(patchJournal).not.toHaveBeenCalled();
    expect(publish).not.toHaveBeenCalled();
  });

  it("keeps player-text warnings and edit invalidation in the normal guided flow", async () => {
    vi.spyOn(api, "createContextPreview").mockResolvedValue({ ...context, task_kind: "session.player_safe_recap", visibility_mode: "public_safe" });
    vi.spyOn(api, "buildPlayerSafeRecap").mockResolvedValue({ run, public_snippet_draft: { title: "For the group", bodyMarkdown: "The copper gate opens." }, source_draft_hash: "draft-hash", warnings: [] });
    vi.spyOn(api, "scanPublicSafetyWarnings").mockResolvedValue({ warnings: [{ code: "possible_secret", severity: "high", message: "Check the hidden gate before sharing" }], content_hash: "scan-hash", ack_required: true });
    mount(props({ advancedInterface: false, scribeMode: "review" }));
    fireEvent.click(screen.getByRole("button", { name: "Текст за играчите" }));
    fireEvent.click(screen.getByRole("button", { name: "1. Прегледай избрания материал" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "3. Изпрати и предложи текст" })).toBeEnabled());
    expect(screen.getByLabelText("Материал за текст за играчите")).toHaveValue(context.rendered_prompt);
    fireEvent.click(screen.getByRole("button", { name: "3. Изпрати и предложи текст" }));
    const save = await screen.findByRole("button", { name: "Запази лична чернова за играчите" });
    expect(save).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Провери за предупреждения" }));
    expect(await screen.findByText(/Check the hidden gate before sharing/)).toBeVisible();
    expect(save).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Прегледах предупрежденията" }));
    expect(save).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Player-safe snippet body"), { target: { value: "Edited after warning review" } });
    expect(save).toBeDisabled();
    expect(screen.queryByText("Player-Safe Diagnostics")).not.toBeInTheDocument();
  });

  it("retains the next capture typed while the previous save is pending", async () => {
    const pending = deferred<SessionTranscriptEvent>();
    vi.spyOn(api, "createTranscriptEvent").mockReturnValue(pending.promise);
    mount();
    fireEvent.change(screen.getByLabelText("Live DM note"), { target: { value: "Submitted live capture" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(api.createTranscriptEvent).toHaveBeenCalledWith("campaign-a", expect.objectContaining({ body: "Submitted live capture" })));
    fireEvent.change(screen.getByLabelText("Live DM note"), { target: { value: "Next live capture" } });
    await act(async () => { pending.resolve({ ...transcript, body: "Submitted live capture" }); await pending.promise; });
    expect(screen.getByLabelText("Live DM note")).toHaveValue("Next live capture");
  });

  it.each(["same target", "another target"] as const)("retains a newer correction for %s when an earlier save completes", async (kind) => {
    const second = { ...transcript, id: "event-b", order_index: 1, body: "A second event" };
    vi.mocked(api.transcriptEvents).mockResolvedValue({ events: [transcript, second], projection: [transcript, second], updated_at: timestamp });
    const pending = deferred<SessionTranscriptEvent>();
    vi.spyOn(api, "correctTranscriptEvent").mockReturnValue(pending.promise);
    mount();
    fireEvent.click((await screen.findAllByRole("button", { name: "Correct" }))[0]);
    fireEvent.change(screen.getByLabelText("Correction body"), { target: { value: "Submitted correction A" } });
    fireEvent.click(screen.getByRole("button", { name: "Save correction" }));
    await waitFor(() => expect(api.correctTranscriptEvent).toHaveBeenCalledWith(transcript.id, { body: "Submitted correction A" }));
    if (kind === "another target") fireEvent.click(screen.getAllByRole("button", { name: "Correct" })[1]);
    fireEvent.change(screen.getByLabelText("Correction body"), { target: { value: "New correction draft" } });
    await act(async () => { pending.resolve({ ...transcript, body: "Submitted correction A" }); await pending.promise; });
    expect(screen.getByLabelText("Correction body")).toHaveValue("New correction draft");
    expect(screen.getByText(kind === "another target" ? "Correction for #2" : "Correction for #1")).toBeInTheDocument();
  });

  it("exposes capture only after session and scene hydration settles", async () => {
    const view = mount(props({ workspaceReady: false, selectedSessionId: null, selectedSceneId: null }));
    expect(screen.queryByLabelText("Live DM note")).not.toBeInTheDocument();
    view.rerenderScribe(props({ workspaceReady: false, selectedSceneId: null }));
    expect(screen.queryByLabelText("Live DM note")).not.toBeInTheDocument();
    view.rerenderScribe(props({ workspaceReady: true }));
    fireEvent.change(screen.getByLabelText("Live DM note"), { target: { value: "Keep the settled draft" } });
    view.rerenderScribe(props({ workspaceReady: true }));
    expect(screen.getByLabelText("Live DM note")).toHaveValue("Keep the settled draft");
  });

  it.each([
    { selectedCampaignId: "campaign-b", selectedSessionId: "session-b", selectedSceneId: "scene-b" },
    { selectedSessionId: "session-b", selectedSceneId: "scene-b" },
    { selectedSceneId: "scene-b" }
  ])("clears correction and capture when workspace changes to %j", async (scope) => {
    const correction = vi.spyOn(api, "correctTranscriptEvent").mockResolvedValue(transcript);
    const view = mount();
    fireEvent.click(await screen.findByRole("button", { name: "Correct" }));
    fireEvent.change(screen.getByLabelText("Correction body"), { target: { value: "Wrong scope correction" } });
    fireEvent.change(screen.getByLabelText("Live DM note"), { target: { value: "Unsaved capture A" } });
    view.rerenderScribe(props(scope));
    expect(screen.queryByLabelText("Correction body")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save correction" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Live DM note")).toHaveValue("");
    expect(correction).not.toHaveBeenCalled();
  });

  it("keeps late preview results outside the newly selected scope", async () => {
    const pending = deferred<LlmContextPackage>();
    vi.spyOn(api, "createContextPreview").mockReturnValue(pending.promise);
    const view = mount();
    fireEvent.click(screen.getByRole("button", { name: "Build Context Preview" }));
    await waitFor(() => expect(api.createContextPreview).toHaveBeenCalled());
    view.rerenderScribe(props({ selectedSessionId: "session-b", selectedSceneId: "scene-b" }));
    await act(async () => { pending.resolve(context); await pending.promise; });
    expect(screen.getByRole("button", { name: "Review Context" })).toBeDisabled();
    expect(screen.queryByLabelText("Rendered prompt preview")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Build Recap" })).toBeDisabled();
  });

  it("shows a capture failure beside Save and retains the recoverable note", async () => {
    vi.spyOn(api, "createTranscriptEvent").mockRejectedValue(new ApiError(422, "scene_session_mismatch", "Scene does not belong to session"));
    mount();
    fireEvent.change(screen.getByLabelText("Live DM note"), { target: { value: "Keep this note" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    const alert = await screen.findByRole("alert");
    expect(alert.closest(".scribe-capture")).not.toBeNull();
    expect(within(alert).getByText(/Select a scene belonging to this session/)).toBeInTheDocument();
    expect(screen.getByLabelText("Live DM note")).toHaveValue("Keep this note");
  });

  it.each(["recap", "branch", "player-safe"] as const)("keeps a late %s generation outside the new campaign", async (kind) => {
    vi.spyOn(api, "createContextPreview").mockResolvedValue(context);
    const recapPending = deferred<Awaited<ReturnType<typeof api.buildSessionRecap>>>();
    const branchPending = deferred<Awaited<ReturnType<typeof api.buildBranchDirections>>>();
    const playerPending = deferred<Awaited<ReturnType<typeof api.buildPlayerSafeRecap>>>();
    vi.spyOn(api, "buildSessionRecap").mockReturnValue(recapPending.promise);
    vi.spyOn(api, "buildBranchDirections").mockReturnValue(branchPending.promise);
    vi.spyOn(api, "buildPlayerSafeRecap").mockReturnValue(playerPending.promise);
    const workflow = {
      recap: { preview: "Build Context Preview", build: "Build Recap", api: api.buildSessionRecap },
      branch: { preview: "Preview Branch Context", build: "Run Branch Directions", api: api.buildBranchDirections },
      "player-safe": { preview: "Preview Public-Safe Context", build: "Run Player-Safe Recap", api: api.buildPlayerSafeRecap }
    }[kind];
    const view = mount();
    await waitFor(() => expect(screen.getByLabelText("LLM provider profile")).toHaveValue(provider.id));
    fireEvent.click(screen.getByRole("button", { name: workflow.preview }));
    await waitFor(() => expect(screen.getByRole("button", { name: workflow.build })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: workflow.build }));
    await waitFor(() => expect(workflow.api).toHaveBeenCalled());
    view.rerenderScribe(props({ selectedCampaignId: "campaign-b", selectedSessionId: "session-b", selectedSceneId: "scene-b" }));
    await act(async () => {
      recapPending.resolve({ run, bundle: { privateRecap: { title: "A recap", bodyMarkdown: "Old private text" } }, candidates: [], rejected_drafts: [] });
      branchPending.resolve({ run, proposal_set: proposals("new", "Old-scope generated direction"), rejected_options: [], warnings: [] });
      playerPending.resolve({ run, public_snippet_draft: { title: "A public draft", bodyMarkdown: "Old public text" }, source_draft_hash: "hash", warnings: [] });
      await Promise.all([recapPending.promise, branchPending.promise, playerPending.promise]);
    });
    expect(screen.queryByLabelText("Recap body")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Player-safe snippet body")).not.toBeInTheDocument();
    expect(screen.queryByText("Old-scope generated direction option")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: workflow.build })).toBeDisabled();
  });
});

describe("Scribe global provider editor", () => {
  it("keeps provider B selected when provider A's pending save completes", async () => {
    const providerB = { ...provider, id: "provider-b", label: "Provider B" };
    vi.mocked(api.llmProviderProfiles).mockResolvedValue({ profiles: [provider, providerB], updated_at: timestamp });
    const pending = deferred<LlmProviderProfile>();
    vi.spyOn(api, "patchLlmProviderProfile").mockReturnValue(pending.promise);
    mount();
    await waitFor(() => expect(screen.getByLabelText("Label")).toHaveValue(provider.label));
    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Saved provider A" } });
    fireEvent.click(screen.getByRole("button", { name: "Save provider" }));
    await waitFor(() => expect(api.patchLlmProviderProfile).toHaveBeenCalledWith(provider.id, expect.objectContaining({ label: "Saved provider A" })));
    fireEvent.change(screen.getByLabelText("LLM provider profile"), { target: { value: providerB.id } });
    await waitFor(() => expect(screen.getByLabelText("Label")).toHaveValue(providerB.label));
    const saved = { ...provider, label: "Saved provider A" };
    vi.mocked(api.llmProviderProfiles).mockResolvedValue({ profiles: [saved, providerB], updated_at: timestamp });
    await act(async () => { pending.resolve(saved); await pending.promise; });
    expect(screen.getByLabelText("LLM provider profile")).toHaveValue(providerB.id);
    expect(screen.getByLabelText("Label")).toHaveValue(providerB.label);
  });

  it("retains newer edits when a save of the same provider completes", async () => {
    const pending = deferred<LlmProviderProfile>();
    vi.spyOn(api, "patchLlmProviderProfile").mockReturnValue(pending.promise);
    mount();
    await waitFor(() => expect(screen.getByLabelText("Label")).toHaveValue(provider.label));
    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Submitted provider label" } });
    fireEvent.click(screen.getByRole("button", { name: "Save provider" }));
    await waitFor(() => expect(api.patchLlmProviderProfile).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Newer provider label" } });
    const saved = { ...provider, label: "Submitted provider label" };
    vi.mocked(api.llmProviderProfiles).mockResolvedValue({ profiles: [saved], updated_at: timestamp });
    await act(async () => { pending.resolve(saved); await pending.promise; });
    expect(screen.getByLabelText("Label")).toHaveValue("Newer provider label");
    expect(screen.getByLabelText("LLM provider profile")).toHaveValue(provider.id);
    expect(screen.getAllByRole("status").some((element) => element.textContent?.includes("Unsaved changes"))).toBe(true);
  });

  it("retains a new provider draft typed after an earlier create was submitted", async () => {
    const pending = deferred<LlmProviderProfile>();
    vi.spyOn(api, "createLlmProviderProfile").mockReturnValue(pending.promise);
    mount();
    await waitFor(() => expect(screen.getByLabelText("LLM provider profile")).toHaveValue(provider.id));
    fireEvent.change(screen.getByLabelText("LLM provider profile"), { target: { value: "" } });
    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Created provider" } });
    fireEvent.click(screen.getByRole("button", { name: "Save provider" }));
    await waitFor(() => expect(api.createLlmProviderProfile).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Next provider draft" } });
    const created = { ...provider, id: "created-provider", label: "Created provider" };
    vi.mocked(api.llmProviderProfiles).mockResolvedValue({ profiles: [provider, created], updated_at: timestamp });
    await act(async () => { pending.resolve(created); await pending.promise; });
    expect(screen.getByLabelText("LLM provider profile")).toHaveValue("");
    expect(screen.getByLabelText("Label")).toHaveValue("Next provider draft");
  });

  it("keeps provider edits when discarding a profile switch is declined", async () => {
    mount();
    await waitFor(() => expect(screen.getByLabelText("Label")).toHaveValue(provider.label));
    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Edited provider A" } });
    vi.mocked(window.confirm).mockReturnValue(false);
    fireEvent.change(screen.getByLabelText("LLM provider profile"), { target: { value: "" } });
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining("Scribe provider"));
    expect(screen.getByLabelText("LLM provider profile")).toHaveValue(provider.id);
    expect(screen.getByLabelText("Label")).toHaveValue("Edited provider A");
  });

  it("creates B after explicit New and preserves provider edits across campaign changes", async () => {
    const b = { ...provider, id: "provider-b", label: "Provider B" };
    const create = vi.spyOn(api, "createLlmProviderProfile").mockResolvedValue(b);
    const patch = vi.spyOn(api, "patchLlmProviderProfile").mockResolvedValue(provider);
    const view = mount();
    await waitFor(() => expect(screen.getByLabelText("LLM provider profile")).toHaveValue(provider.id));
    fireEvent.change(screen.getByLabelText("LLM provider profile"), { target: { value: "" } });
    expect(screen.getByLabelText("LLM provider profile")).toHaveValue("");
    expect(screen.getByLabelText("Label")).toHaveValue("Local model");
    fireEvent.change(screen.getByLabelText("Label"), { target: { value: "Provider B" } });
    view.rerenderScribe(props({ selectedCampaignId: "campaign-b", selectedSessionId: "session-b", selectedSceneId: "scene-b" }));
    expect(screen.getByLabelText("Label")).toHaveValue("Provider B");
    expect(screen.getByLabelText("LLM provider profile")).toHaveValue("");
    fireEvent.click(screen.getByRole("button", { name: "Save provider" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith(expect.objectContaining({ label: "Provider B" })));
    expect(patch).not.toHaveBeenCalled();
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("Scribe Proposal History", () => {
  it("shows the selected older set after a mocked provider generates a newer set", async () => {
    const old = proposals("old", "Older direction");
    old.proposal_set.scope_kind = "campaign";
    old.proposal_set.session_id = null;
    old.proposal_set.scene_id = null;
    const newest = proposals("new", "Newest direction");
    vi.spyOn(api, "proposalSets").mockResolvedValue({ proposal_sets: [newest.proposal_set, old.proposal_set], updated_at: timestamp });
    vi.spyOn(api, "proposalSet").mockImplementation(async (id) => id === "old" ? old : newest);
    vi.spyOn(api, "createContextPreview").mockResolvedValue(context);
    vi.spyOn(api, "buildBranchDirections").mockResolvedValue({ run, proposal_set: newest, rejected_options: [], warnings: [] });
    const adopt = vi.spyOn(api, "createPlanningMarkerFromOption").mockRejectedValue(new Error("Synthetic refusal; inspect request only"));
    mount();
    await waitFor(() => expect(screen.getByLabelText("LLM provider profile")).toHaveValue(provider.id));
    fireEvent.click(screen.getByRole("button", { name: "Preview Branch Context" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Run Branch Directions" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Run Branch Directions" }));
    expect(await screen.findByText("Newest direction option")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Older direction · campaign/ }));
    expect(await screen.findByText("Older direction option")).toBeInTheDocument();
    expect(screen.queryByText("Newest direction option")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Adopt as Planning Direction" }));
    expect(screen.getByLabelText("Planning marker text")).toHaveValue("Older direction marker");
    fireEvent.click(screen.getByRole("button", { name: "Create Planning Marker" }));
    await waitFor(() => expect(adopt).toHaveBeenCalledWith("old-option", expect.objectContaining({
      scope_kind: "campaign", session_id: null, scene_id: null
    })));
    expect(fetch).not.toHaveBeenCalled();
  });
});
