import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, fireEvent, cleanup } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "../../../api";
import type { Note } from "../../../types";
import { StoryTracker } from "./StoryTracker";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

it("keeps an unsaved draft while navigating and uses one private note per party across both books", async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const data: Note[] = [];
  vi.spyOn(api, "notes").mockImplementation(async (id) => ({
    notes: data.filter((n) => n.campaign_id === id),
    updated_at: "now"
  }));
  vi.spyOn(api, "note").mockImplementation(async (id) => data.find((n) => n.id === id)!);
  const create = vi.spyOn(api, "createNote").mockImplementation(async (id, values) => {
    const note = { ...values, campaign_id: id, id: "entry", updated_at: "1" } as Note;
    data.push(note);
    return note;
  });
  const patch = vi.spyOn(api, "patchNote").mockImplementation(async (id, fields) => {
    const updated = { ...data[0], ...fields, updated_at: "2" };
    data[0] = updated;
    return updated;
  });
  const tracker = (id: string, text = "Намерени вещи") => (
    <QueryClientProvider client={client}>
      <StoryTracker id={id} text={text} title="Дневник" />
    </QueryClientProvider>
  );
  const page = render(tracker("first"));
  fireEvent.click(await screen.findByText("Попълни дневника"));
  const edit = () => screen.findByRole("textbox");
  fireEvent.change(await edit(), { target: { value: "A silver ring" } });
  page.rerender(<div />);
  page.rerender(tracker("second"));
  expect(await screen.findByText("Намерени вещи")).toBeVisible();
  expect(create).not.toHaveBeenCalled();
  page.rerender(tracker("first", "[PDF 311]"));
  expect(await screen.findByRole("textbox")).toHaveValue("A silver ring");
  fireEvent.click(screen.getByText("Запази в личните бележки"));
  expect(await screen.findByText("Редактирай дневника")).toBeVisible();
  expect(data[0]).toMatchObject({
    campaign_id: "first",
    private_body: "A silver ring",
    recall_status: "private_prep"
  });
  page.rerender(tracker("first"));
  fireEvent.click(screen.getByText("Редактирай дневника"));
  fireEvent.change(await edit(), { target: { value: "Returned" } });
  fireEvent.click(screen.getByText("Запази в личните бележки"));
  expect(await screen.findByText("Редактирай дневника")).toBeVisible();
  expect(create).toHaveBeenCalledTimes(1);
  expect(patch).toHaveBeenCalledWith("entry", { private_body: "Returned" });
});
