import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ComponentProps } from "react";
import { NotesWidget } from "./App";
import { api } from "./api";
import type { Note, PublicSnippet, PlayerDisplayState } from "./types";

const stamp = "2026-11-14T10:00:00Z";
function makeNote(id: string, title: string): Note {
  return {
    id, campaign_id: "campaign-a", source_id: null, session_id: "session-a", scene_id: "scene-a", asset_id: null,
    title, tags: [], source_label: null, recall_status: "private_prep", private_body: `${title} original body`,
    created_at: stamp, updated_at: stamp
  };
}
function makeSnippet(id: string, title: string): PublicSnippet {
  return {
    id, campaign_id: "campaign-a", note_id: "note-a", title, body: `${title} original body`, format: "markdown",
    creation_source: "manual", source_llm_run_id: null, source_draft_hash: null, safety_warnings: [],
    last_published_at: null, publication_count: 0, created_at: stamp, updated_at: stamp
  };
}
const noteA = makeNote("note-a", "Note A");
const noteB = makeNote("note-b", "Note B");
const snippetA = makeSnippet("snippet-a", "Snippet A");
const snippetB = makeSnippet("snippet-b", "Snippet B");
let notes: Map<string, Note>;
let snippets: Map<string, PublicSnippet>;

function props(overrides: Partial<ComponentProps<typeof NotesWidget>> = {}): ComponentProps<typeof NotesWidget> {
  return {
    advancedInterface: true,
    campaigns: [], sessions: [], scenes: [], selectedCampaign: null, selectedCampaignId: "campaign-a",
    selectedSessionId: "session-a", selectedSceneId: "scene-a", setSelectedCampaignId: vi.fn(),
    setSelectedSessionId: vi.fn(), setSelectedSceneId: vi.fn(), ...overrides
  };
}
function mount(initial = props()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const view = render(<QueryClientProvider client={client}><NotesWidget {...initial} /></QueryClientProvider>);
  return { ...view, client, rerenderNotes: (next: ComponentProps<typeof NotesWidget>) => view.rerender(
    <QueryClientProvider client={client}><NotesWidget {...next} /></QueryClientProvider>
  ) };
}
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}
async function loaded() {
  await waitFor(() => expect(screen.getByLabelText("Private note body")).toHaveValue(noteA.private_body));
  await waitFor(() => expect(screen.getByLabelText("Public snippet body")).toHaveValue(snippetA.body));
}
function noteEditor() { return screen.getByLabelText("Private note body").closest(".notes-editor") as HTMLElement; }
function snippetEditor() { return screen.getByLabelText("Public snippet body").closest(".snippet-editor") as HTMLElement; }
async function finishNote(pending: ReturnType<typeof deferred<Note>>, result: Note) {
  notes.set(result.id, result);
  await act(async () => { pending.resolve(result); await pending.promise; });
}
async function finishSnippet(pending: ReturnType<typeof deferred<PublicSnippet>>, result: PublicSnippet) {
  snippets.set(result.id, result);
  await act(async () => { pending.resolve(result); await pending.promise; });
}

beforeEach(() => {
  notes = new Map([[noteA.id, { ...noteA }], [noteB.id, { ...noteB }]]);
  snippets = new Map([[snippetA.id, { ...snippetA }], [snippetB.id, { ...snippetB }]]);
  vi.stubGlobal("fetch", vi.fn(() => { throw new Error("Unexpected real network request"); }));
  vi.spyOn(window, "confirm").mockReturnValue(true);
  vi.spyOn(api, "notes").mockImplementation(async (campaignId) => ({ notes: [...notes.values()].filter((note) => note.campaign_id === campaignId), updated_at: stamp }));
  vi.spyOn(api, "note").mockImplementation(async (id) => ({ ...notes.get(id)! }));
  vi.spyOn(api, "assets").mockResolvedValue([]);
  vi.spyOn(api, "publicSnippets").mockImplementation(async (campaignId) => ({ snippets: [...snippets.values()].filter((snippet) => snippet.campaign_id === campaignId), updated_at: stamp }));
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("everyday notes", () => {
  it("keeps private writing primary and reveals publication tools only on request", async () => {
    mount(props({ advancedInterface: false }));
    await waitFor(() => expect(screen.getByLabelText("Private note body")).toHaveValue(noteA.private_body));
    expect(screen.queryByLabelText("Public snippet body")).not.toBeInTheDocument();
    expect(screen.getByText("Свържи с… · етикети и материал").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByText("Импорт от файл").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByRole("button", { name: "Запази бележката" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Подготви текст за играчите" }));
    expect(screen.getByLabelText("Public snippet body")).toHaveValue(snippetA.body);
    expect(screen.getByLabelText("Private note body")).toHaveValue(noteA.private_body);
  });

  it("starts clean and creates in the current session and scene without link setup", async () => {
    notes.clear();
    const create = vi.spyOn(api, "createNote").mockImplementation(async (_campaign, payload) => ({ ...makeNote("created", payload.title), ...payload }));
    mount(props({ advancedInterface: false }));
    expect(within(noteEditor()).getByRole("status")).toHaveTextContent(/^Saved$/);
    fireEvent.change(screen.getByLabelText("Note title"), { target: { value: "Tonight" } });
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Private plan" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази бележката" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith("campaign-a", expect.objectContaining({ title: "Tonight", private_body: "Private plan", session_id: "session-a", scene_id: "scene-a" })));
  });

  it("lets a GM intentionally create a campaignwide note without restoring scene defaults", async () => {
    notes.clear();
    const create = vi.spyOn(api, "createNote").mockImplementation(async (_campaign, payload) => ({ ...makeNote("campaign-note", payload.title), ...payload }));
    mount(props({ advancedInterface: false }));
    fireEvent.click(screen.getByText("Свържи с… · етикети и материал"));
    fireEvent.click(screen.getByRole("button", { name: "За цялата кампания" }));
    fireEvent.change(screen.getByLabelText("Note title"), { target: { value: "World lore" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази бележката" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith("campaign-a", expect.objectContaining({ session_id: null, scene_id: null })));
    await waitFor(() => expect(screen.getByRole("checkbox", { name: "Само тази сцена" })).not.toBeChecked());
    expect(screen.getByLabelText("Note title")).toHaveValue("World lore");
  });

  it("opens a clean new draft and does not automatically reselect the previous note", async () => {
    mount(props({ advancedInterface: false }));
    await waitFor(() => expect(screen.getByLabelText("Private note body")).toHaveValue(noteA.private_body));
    fireEvent.click(screen.getByRole("button", { name: "Нова бележка" }));
    expect(screen.getByLabelText("Note title")).toHaveValue("");
    expect(screen.getByLabelText("Private note body")).toHaveValue("");
    expect(within(noteEditor()).getByRole("status")).toHaveTextContent(/^Saved$/);
    await act(async () => {});
    expect(screen.getByLabelText("Private note body")).toHaveValue("");
  });

  it("requires review of the saved public text and never publishes the private note", async () => {
    const publish = vi.spyOn(api, "playerDisplayShowSnippet").mockResolvedValue({} as PlayerDisplayState);
    const save = vi.spyOn(api, "patchPublicSnippet").mockImplementation(async (id, payload) => {
      const saved = { ...snippets.get(id)!, ...payload };
      snippets.set(id, saved);
      return saved;
    });
    mount(props({ advancedInterface: false }));
    await waitFor(() => expect(screen.getByLabelText("Private note body")).toHaveValue(noteA.private_body));
    fireEvent.click(screen.getByRole("button", { name: "Подготви текст за играчите" }));
    const show = screen.getByRole("button", { name: "Покажи на играчите" });
    const review = screen.getByRole("checkbox", { name: "Прегледах точния записан текст и е безопасен за играчите." });
    expect(show).toBeDisabled();
    expect(screen.getByLabelText("Public snippet preview")).toHaveTextContent(snippetA.body);
    expect(screen.getByLabelText("Public snippet preview")).not.toHaveTextContent(noteA.private_body);
    fireEvent.click(review);
    expect(show).toBeEnabled();
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Edited public text" } });
    expect(show).toBeDisabled();
    expect(review).not.toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "Запази текста" }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(show).toBeDisabled();
    fireEvent.click(review);
    fireEvent.click(show);
    await waitFor(() => expect(publish).toHaveBeenCalledWith(snippetA.id));
    expect(screen.getByLabelText("Private note body")).toHaveValue(noteA.private_body);
  });
});

describe("private note save lifecycle", () => {
  it("retains newer typing after save and updates the saved baseline", async () => {
    const pending = deferred<Note>();
    const patch = vi.spyOn(api, "patchNote").mockReturnValue(pending.promise);
    mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Submitted first draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Save note" }));
    await waitFor(() => expect(patch).toHaveBeenCalledWith(noteA.id, expect.objectContaining({ private_body: "Submitted first draft" })));
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Newer unsaved typing" } });
    await finishNote(pending, { ...noteA, private_body: "Submitted first draft" });
    expect(screen.getByLabelText("Private note body")).toHaveValue("Newer unsaved typing");
    expect(within(noteEditor()).getByRole("status")).toHaveTextContent("Unsaved changes");
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Submitted first draft" } });
    expect(within(noteEditor()).getByRole("status")).toHaveTextContent(/^Saved$/);
  });

  it("updates A's cache without returning the editor from B to A", async () => {
    const pending = deferred<Note>();
    vi.spyOn(api, "patchNote").mockReturnValue(pending.promise);
    const view = mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Saved A" } });
    fireEvent.click(screen.getByRole("button", { name: "Save note" }));
    await waitFor(() => expect(api.patchNote).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Note B" }));
    await waitFor(() => expect(screen.getByLabelText("Private note body")).toHaveValue(noteB.private_body));
    await finishNote(pending, { ...noteA, private_body: "Saved A" });
    expect(screen.getByLabelText("Note title")).toHaveValue(noteB.title);
    expect(screen.getByLabelText("Private note body")).toHaveValue(noteB.private_body);
    expect(view.client.getQueryData<Note>(["note", noteA.id])?.private_body).toBe("Saved A");
  });

  it("keeps a new unselected draft when an earlier create completes", async () => {
    notes.clear();
    const pending = deferred<Note>();
    vi.spyOn(api, "createNote").mockReturnValue(pending.promise);
    mount();
    fireEvent.change(screen.getByLabelText("Note title"), { target: { value: "Create first" } });
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "First content" } });
    fireEvent.click(screen.getByRole("button", { name: "New note" }));
    await waitFor(() => expect(api.createNote).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "New draft after submit" } });
    await finishNote(pending, { ...makeNote("created", "Create first"), private_body: "First content" });
    expect(screen.getByLabelText("Private note body")).toHaveValue("New draft after submit");
    expect(screen.getByRole("button", { name: "Save note" })).toBeDisabled();
    expect(within(noteEditor()).getByRole("status")).toHaveTextContent("Unsaved changes");
  });

  it("does not replace a changed draft after Markdown import", async () => {
    const pending = deferred<Note>();
    vi.spyOn(api, "importNoteUpload").mockReturnValue(pending.promise);
    mount();
    await loaded();
    const file = new File(["# Imported"], "synthetic.md", { type: "text/markdown" });
    fireEvent.change(screen.getByLabelText("Markdown note file"), { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: "Import file" }));
    await waitFor(() => expect(api.importNoteUpload).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Keep typing during import" } });
    await finishNote(pending, makeNote("imported", "Imported document"));
    expect(screen.getByLabelText("Note title")).toHaveValue(noteA.title);
    expect(screen.getByLabelText("Private note body")).toHaveValue("Keep typing during import");
  });

  it("selects an unchanged successful import and clears the consumed file", async () => {
    const pending = deferred<Note>();
    vi.spyOn(api, "importNoteUpload").mockReturnValue(pending.promise);
    mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Markdown note file"), { target: { files: [new File(["# Imported"], "synthetic.md")] } });
    fireEvent.click(screen.getByRole("button", { name: "Import file" }));
    await waitFor(() => expect(api.importNoteUpload).toHaveBeenCalled());
    const imported = makeNote("imported", "Imported document");
    await finishNote(pending, imported);
    await waitFor(() => expect(screen.getByLabelText("Private note body")).toHaveValue(imported.private_body));
    expect(screen.getByRole("button", { name: "Import file" })).toBeDisabled();
  });

  it("keeps a replacement file and unselected draft when an earlier import completes", async () => {
    notes.clear();
    const pending = deferred<Note>();
    vi.spyOn(api, "importNoteUpload").mockReturnValue(pending.promise);
    mount();
    const firstFile = new File(["First document"], "first.md");
    const nextFile = new File(["Next document"], "next.md");
    fireEvent.change(screen.getByLabelText("Markdown note file"), { target: { files: [firstFile] } });
    fireEvent.click(screen.getByRole("button", { name: "Import file" }));
    await waitFor(() => expect(api.importNoteUpload).toHaveBeenCalledWith("campaign-a", expect.objectContaining({ file: firstFile })));
    fireEvent.change(screen.getByLabelText("Markdown note file"), { target: { files: [nextFile] } });
    await finishNote(pending, makeNote("imported", "First document"));
    expect(screen.getByLabelText("Private note body")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save note" })).toBeDisabled();
    await waitFor(() => expect(screen.getByRole("button", { name: "Import file" })).toBeEnabled());
  });

  it("retains current-scope edits when a previous scene's save completes", async () => {
    const pending = deferred<Note>();
    vi.spyOn(api, "patchNote").mockReturnValue(pending.promise);
    const otherScene = { ...makeNote("scene-b-note", "Scene B note"), scene_id: "scene-b" };
    notes.set(otherScene.id, otherScene);
    const view = mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Saved in scene A" } });
    fireEvent.click(screen.getByRole("button", { name: "Save note" }));
    await waitFor(() => expect(api.patchNote).toHaveBeenCalled());
    view.rerenderNotes(props({ selectedSceneId: "scene-b" }));
    await waitFor(() => expect(screen.getByLabelText("Private note body")).toHaveValue(otherScene.private_body));
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Scene B live draft" } });
    await finishNote(pending, { ...noteA, private_body: "Saved in scene A" });
    expect(screen.getByLabelText("Private note body")).toHaveValue("Scene B live draft");
    expect(screen.getByLabelText("Note title")).toHaveValue(otherScene.title);
  });
});

describe("public snippet save lifecycle", () => {
  it("sends the captured LLM snippet payload and target after a delayed safety scan", async () => {
    snippets.set(snippetA.id, { ...snippetA, creation_source: "llm_scribe", source_llm_run_id: "synthetic-run" });
    const scan = deferred<Awaited<ReturnType<typeof api.scanPublicSafetyWarnings>>>();
    vi.spyOn(api, "scanPublicSafetyWarnings").mockReturnValue(scan.promise);
    const patch = vi.spyOn(api, "patchPublicSnippet").mockImplementation(async (id, payload) => {
      const saved = { ...snippets.get(id)!, ...payload };
      snippets.set(id, saved);
      return saved;
    });
    mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Submitted LLM snippet A" } });
    fireEvent.click(screen.getByRole("button", { name: "Save snippet" }));
    await waitFor(() => expect(api.scanPublicSafetyWarnings).toHaveBeenCalledWith("campaign-a", {
      title: snippetA.title, body_markdown: "Submitted LLM snippet A"
    }));
    fireEvent.click(screen.getByRole("button", { name: "Snippet B" }));
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Unsent newer snippet B" } });
    await act(async () => { scan.resolve({ warnings: [], content_hash: "synthetic-hash", ack_required: false }); await scan.promise; });
    await waitFor(() => expect(patch).toHaveBeenCalledWith(snippetA.id, expect.objectContaining({
      title: snippetA.title, body: "Submitted LLM snippet A", warning_content_hash: "synthetic-hash", warning_ack_content_hash: "synthetic-hash"
    })));
    expect(screen.getByLabelText("Snippet title")).toHaveValue(snippetB.title);
    expect(screen.getByLabelText("Public snippet body")).toHaveValue("Unsent newer snippet B");
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
  });

  it("retains newer edits and requires saving the latest body before Publish", async () => {
    const pending = deferred<PublicSnippet>();
    vi.spyOn(api, "patchPublicSnippet").mockImplementation(async (id, payload) => {
      const result = { ...snippets.get(id)!, ...payload };
      snippets.set(id, result);
      return result;
    }).mockReturnValueOnce(pending.promise);
    const show = vi.spyOn(api, "playerDisplayShowSnippet").mockImplementation(async (id) => ({
      mode: "text", title: snippets.get(id)!.title, subtitle: null, active_campaign_id: null, active_campaign_name: null,
      active_session_id: null, active_session_title: null, active_scene_id: null, active_scene_title: null,
      payload: { type: "public_snippet", snippet_id: id, body: snippets.get(id)!.body }, revision: 1, identify_revision: 0,
      identify_until: null, updated_at: stamp
    } satisfies PlayerDisplayState));
    mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "First submitted public body" } });
    fireEvent.click(screen.getByRole("button", { name: "Save snippet" }));
    await waitFor(() => expect(api.patchPublicSnippet).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Latest public body" } });
    await finishSnippet(pending, { ...snippetA, body: "First submitted public body" });
    expect(screen.getByLabelText("Public snippet body")).toHaveValue("Latest public body");
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
    expect(within(snippetEditor()).getByRole("status")).toHaveTextContent("Unsaved changes");
    fireEvent.click(screen.getByRole("button", { name: "Save snippet" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Publish" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(show).toHaveBeenCalledWith(snippetA.id));
    expect((await show.mock.results[0].value).payload.body).toBe("Latest public body");
    expect(fetch).not.toHaveBeenCalled();
  });

  it("does not steal snippet B selection when snippet A's save returns", async () => {
    const pending = deferred<PublicSnippet>();
    vi.spyOn(api, "patchPublicSnippet").mockReturnValue(pending.promise);
    mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Saved snippet A" } });
    fireEvent.click(screen.getByRole("button", { name: "Save snippet" }));
    await waitFor(() => expect(api.patchPublicSnippet).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Snippet B" }));
    await waitFor(() => expect(screen.getByLabelText("Public snippet body")).toHaveValue(snippetB.body));
    await finishSnippet(pending, { ...snippetA, body: "Saved snippet A" });
    expect(screen.getByLabelText("Snippet title")).toHaveValue(snippetB.title);
    expect(screen.getByLabelText("Public snippet body")).toHaveValue(snippetB.body);
  });

  it("keeps a new unselected snippet draft after an older create completes", async () => {
    snippets.clear();
    const pending = deferred<PublicSnippet>();
    vi.spyOn(api, "createPublicSnippet").mockReturnValue(pending.promise);
    mount();
    fireEvent.change(screen.getByLabelText("Snippet title"), { target: { value: "New public snippet" } });
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Submitted public body" } });
    fireEvent.click(screen.getByRole("button", { name: "Create snippet" }));
    await waitFor(() => expect(api.createPublicSnippet).toHaveBeenCalled());
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "New unsaved public body" } });
    await finishSnippet(pending, { ...makeSnippet("created", "New public snippet"), body: "Submitted public body" });
    expect(screen.getByLabelText("Public snippet body")).toHaveValue("New unsaved public body");
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save snippet" })).toBeDisabled();
  });

  it("preserves drafts across background refetch and tracks the new saved baseline", async () => {
    const view = mount();
    await loaded();
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Local note draft" } });
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Local public draft" } });
    notes.set(noteA.id, { ...noteA, private_body: "Externally saved note" });
    snippets.set(snippetA.id, { ...snippetA, body: "Externally saved public body" });
    await act(async () => { await Promise.all([
      view.client.invalidateQueries({ queryKey: ["note", noteA.id] }),
      view.client.invalidateQueries({ queryKey: ["public-snippets", "campaign-a"] })
    ]); await new Promise((resolve) => setTimeout(resolve, 0)); });
    expect(screen.getByLabelText("Private note body")).toHaveValue("Local note draft");
    expect(screen.getByLabelText("Public snippet body")).toHaveValue("Local public draft");
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: snippetA.body } });
    expect(screen.getByRole("button", { name: "Publish" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Private note body"), { target: { value: "Externally saved note" } });
    fireEvent.change(screen.getByLabelText("Public snippet body"), { target: { value: "Externally saved public body" } });
    expect(within(noteEditor()).getByRole("status")).toHaveTextContent(/^Saved$/);
    expect(screen.getByRole("button", { name: "Publish" })).toBeEnabled();
  });
});
