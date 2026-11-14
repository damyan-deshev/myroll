import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "./api";
import { SessionJournal, type SessionJournalProps } from "./SessionJournal";
import type { Session } from "./types";
import { confirmDiscardUnsavedChanges } from "./unsavedChanges";

const session: Session = {
  id: "session-a", campaign_id: "campaign-a", title: "First session", starts_at: null, ended_at: null,
  prep_notes: "Saved plan", recap: "", open_questions: "", resume_from: "", created_at: "now", updated_at: "now"
};

function mount(props: Partial<SessionJournalProps> = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  const initial: SessionJournalProps = { campaignId: session.campaign_id, session, mode: "prep", ...props };
  function tree(next: SessionJournalProps) {
    return <QueryClientProvider client={queryClient}><SessionJournal {...next} /></QueryClientProvider>;
  }
  const result = render(tree(initial));
  return { ...result, queryClient, rerenderJournal: (next: Partial<SessionJournalProps>) => result.rerender(tree({ ...initial, ...next })) };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { resolve, promise };
}

beforeEach(() => {
  vi.spyOn(api, "sessions").mockResolvedValue([session]);
  vi.spyOn(api, "transcriptEvents").mockResolvedValue({ events: [], projection: [], updated_at: "now" });
  vi.spyOn(window, "confirm").mockReturnValue(false);
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("SessionJournal", () => {
  it("does not expose a writable journal while campaign and session selection disagree", () => {
    const patch = vi.spyOn(api, "patchSession");
    mount({ campaignId: "different-campaign" });
    expect(screen.getByRole("alert")).toHaveTextContent("Сесията не е от избраната кампания");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(patch).not.toHaveBeenCalled();
  });

  it("keeps a failed preparation save editable and guarded, then retries the same text", async () => {
    const patch = vi.spyOn(api, "patchSession").mockRejectedValueOnce(new Error("Connection lost"))
      .mockResolvedValueOnce({ ...session, prep_notes: "Secret prepared note" });
    mount();
    fireEvent.change(screen.getByLabelText("План и бележки за сесията"), { target: { value: "Secret prepared note" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази бележките" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Connection lost");
    expect(screen.getByLabelText("План и бележки за сесията")).toHaveValue("Secret prepared note");
    expect(confirmDiscardUnsavedChanges()).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Запази бележките" }));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Запазено"));
    expect(patch).toHaveBeenLastCalledWith("session-a", { prep_notes: "Secret prepared note" });
    expect(confirmDiscardUnsavedChanges()).toBe(true);
  });

  it("does not label newer text saved when an older in-flight snapshot succeeds", async () => {
    const request = deferred<Session>();
    vi.spyOn(api, "patchSession").mockReturnValue(request.promise);
    mount();
    const input = screen.getByLabelText("План и бележки за сесията");
    fireEvent.change(input, { target: { value: "Submitted plan" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази бележките" }));
    fireEvent.change(input, { target: { value: "Newer unsaved plan" } });
    await act(async () => { request.resolve({ ...session, prep_notes: "Submitted plan" }); });
    expect(input).toHaveValue("Newer unsaved plan");
    expect(screen.getByRole("status")).toHaveTextContent("Има незапазени промени");
    expect(confirmDiscardUnsavedChanges()).toBe(false);
  });

  it("isolates late saves from another session's draft and preserves correct cache scope", async () => {
    const request = deferred<Session>();
    vi.spyOn(api, "patchSession").mockReturnValue(request.promise);
    const view = mount();
    fireEvent.change(screen.getByLabelText("План и бележки за сесията"), { target: { value: "Submitted A" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази бележките" }));
    view.rerenderJournal({ session: { ...session, id: "session-b", prep_notes: "Saved B" } });
    fireEvent.change(screen.getByLabelText("План и бележки за сесията"), { target: { value: "Draft B" } });
    await act(async () => { request.resolve({ ...session, prep_notes: "Submitted A" }); });
    expect(screen.getByLabelText("План и бележки за сесията")).toHaveValue("Draft B");
    expect(screen.getByRole("status")).toHaveTextContent("Има незапазени промени");
  });

  it("shows the last completed recap and resume point alongside the preparation", async () => {
    vi.mocked(api.sessions).mockResolvedValue([
      session,
      { ...session, id: "older", title: "Older", ended_at: "2026-11-01T12:00:00Z", recap: "Older recap" },
      { ...session, id: "latest", title: "Last time", ended_at: "2026-11-08T12:00:00Z", recap: "Found the key", open_questions: "Whose key?", resume_from: "North gate" }
    ]);
    mount();
    expect(await screen.findByText("Found the key")).toBeInTheDocument();
    expect(screen.getByText(/North gate/)).toBeInTheDocument();
    expect(screen.getByText(/Whose key/)).toBeInTheDocument();
    expect(screen.queryByText("Older recap")).not.toBeInTheDocument();
  });

  it("lets an older session's recap be read without reopening it and excludes later games from its history", async () => {
    const completed = { ...session, starts_at: "2026-11-08T10:00:00Z", ended_at: "2026-11-08T12:00:00Z",
      recap: "Crossed the bridge", open_questions: "Who wrote the letter?", resume_from: "North tower" };
    vi.mocked(api.sessions).mockResolvedValue([
      completed,
      { ...session, id: "earlier", title: "The village", ended_at: "2026-11-01T12:00:00Z", recap: "Left the village" },
      { ...session, id: "later", title: "The tower", ended_at: "2026-11-12T12:00:00Z", recap: "Reached the tower" }
    ]);
    const start = vi.spyOn(api, "startSession");
    mount({ session: completed });
    expect(await screen.findByText("Left the village")).toBeVisible();
    expect(screen.queryByText("Reached the tower")).not.toBeInTheDocument();
    expect(screen.getByText("Crossed the bridge")).not.toBeVisible();
    fireEvent.click(screen.getByText("Резюме на тази сесия"));
    expect(screen.getByText("Crossed the bridge")).toBeVisible();
    expect(screen.getByText(/Who wrote the letter/)).toBeVisible();
    expect(screen.getByText(/North tower/)).toBeVisible();
    expect(start).not.toHaveBeenCalled();
  });

  it("finishes manually without AI, retains context, and returns success only after saving", async () => {
    const request = deferred<Session>();
    const finish = vi.spyOn(api, "finishSession").mockReturnValue(request.promise);
    const onFinished = vi.fn(() => {
      expect(confirmDiscardUnsavedChanges()).toBe(true);
    });
    mount({ mode: "finish", selectedSceneId: "working-scene-b", onFinished });
    expect(screen.getByText("Saved plan")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Резюме на сесията"), { target: { value: "Found a key" } });
    fireEvent.change(screen.getByLabelText("Отворени въпроси"), { target: { value: "Who made it?" } });
    fireEvent.change(screen.getByLabelText("Откъде продължаваме"), { target: { value: "North gate" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази и приключи сесията" }));
    expect(onFinished).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent("Запазване");
    expect(screen.getByLabelText("Резюме на сесията")).toBeDisabled();
    expect(finish).toHaveBeenCalledWith("session-a", { recap: "Found a key", open_questions: "Who made it?", resume_from: "North gate", scene_id: "working-scene-b" });
    await act(async () => { request.resolve({ ...session, ended_at: "ended", recap: "Found a key", open_questions: "Who made it?", resume_from: "North gate" }); });
    expect(onFinished).toHaveBeenCalledOnce();
    expect(screen.getByRole("status")).toHaveTextContent("Запазено");
  });

  it("keeps a failed finish open and does not let an old completion close another session", async () => {
    const request = deferred<Session>();
    vi.spyOn(api, "finishSession").mockRejectedValueOnce(new Error("Offline")).mockReturnValueOnce(request.promise);
    const onFinished = vi.fn();
    const view = mount({ mode: "finish", onFinished });
    fireEvent.change(screen.getByLabelText("Резюме на сесията"), { target: { value: "Still here" } });
    fireEvent.click(screen.getByRole("button", { name: "Запази и приключи сесията" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Offline");
    expect(onFinished).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Резюме на сесията")).toHaveValue("Still here");
    fireEvent.click(screen.getByRole("button", { name: "Запази и приключи сесията" }));
    view.rerenderJournal({ session: { ...session, id: "session-b", recap: "Different session" } });
    await act(async () => { request.resolve({ ...session, ended_at: "ended", recap: "Still here" }); });
    expect(onFinished).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Резюме на сесията")).toHaveValue("Different session");
  });
});
