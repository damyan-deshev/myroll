import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../../api";
import type { Note, NotesResponse } from "../../../types";
import { SafeMarkdownRenderer } from "../../../SafeMarkdownRenderer";

const tag = "witchlight-tracker";
// The English extraction ends with the page locator for a printable form.
const fields = ["Unicorn horn", "Lost things", "The carnival", "Guides", "Prismeer", "Notes"];
function blank(text: string) {
  return text.replace(/^\[PDF \d+\]\s*/, "").trim() || fields.map((f) => "**" + f + "**\n\n___").join("\n\n");
}

function current(notes?: NotesResponse) {
  return notes?.notes.find((n) => n.tags.includes(tag) && n.recall_status === "private_prep");
}

// Use an ordinary GM note. Only an explicit save creates one, shared by
// both digital editions and all sessions of this campaign.
export function StoryTracker({ id, text, title }: { id: string; text: string; title: string }) {
  const client = useQueryClient();
  const notes = useQuery({ queryKey: ["notes", id], queryFn: () => api.notes(id) });
  const entry = current(notes.data);
  const note = useQuery({
    queryKey: ["note", entry?.id],
    queryFn: () => api.note(entry!.id),
    enabled: !!entry
  });
  // A GM can close the reader mid-sentence to run the scene.
  const key = ["witchlight-tracker-draft", id];
  type Draft = { body: string; original?: Note };
  const { data: draft } = useQuery<Draft | null>({
    queryKey: key,
    initialData: null,
    enabled: false,
    gcTime: Infinity,
    queryFn: () => null
  });
  function setDraft(value: Draft | null) {
    client.setQueryData(key, value);
  }
  const saving = useIsMutating({ mutationKey: key }) > 0;
  const save = useMutation({
    mutationKey: key,
    mutationFn: async ({ body, original }: Draft) => {
      const existing = current(await api.notes(id));
      if (existing?.id !== original?.id || existing?.updated_at !== original?.updated_at)
        throw new Error("Дневникът е променен. Запази своя текст и отвори дневника отново.");
      return original
        ? api.patchNote(original.id, { private_body: body })
        : api.createNote(id, { title, private_body: body, tags: [tag], recall_status: "private_prep" });
    },
    onSuccess(saved) {
      client.setQueryData(["note", saved.id], saved);
      client.setQueryData<NotesResponse>(["notes", id], (old) => ({
        notes: [saved, ...(old?.notes ?? []).filter((n) => n.id !== saved.id)],
        updated_at: saved.updated_at
      }));
      void client.invalidateQueries({ queryKey: ["notes", id] });
      setDraft(null);
    }
  });
  const body = note.data?.private_body ?? blank(text);
  if (!draft && (notes.isError || (entry && note.isError))) return <p>Не успях да отворя дневника.</p>;
  if (!draft && (notes.isPending || (entry && note.isPending))) return <p>Зареждам…</p>;
  return (
    <article className="story-tracker">
      {draft ? (
        <>
          <div className="journey-line">
            <button
              type="button"
              disabled={!draft.body.trim() || saving}
              onClick={() => save.mutate(client.getQueryData<Draft>(key) ?? draft)}
            >
              Запази в личните бележки
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => {
                save.reset();
                setDraft(null);
              }}
            >
              Отказ
            </button>
          </div>
          {save.isError && <p role="alert">{save.error.message}</p>}
          <textarea
            aria-label="Дневник на приключението"
            disabled={saving}
            defaultValue={draft.body}
            onChange={(e) => setDraft({ ...draft, body: e.target.value })}
          />
        </>
      ) : (
        <>
          <button type="button" onClick={() => setDraft({ body, original: note.data })}>
            {entry ? "Редактирай дневника" : "Попълни дневника"}
          </button>
          <SafeMarkdownRenderer body={body} tables />
        </>
      )}
    </article>
  );
}
