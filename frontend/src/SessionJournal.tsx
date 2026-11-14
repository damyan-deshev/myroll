import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type { Session } from "./types";
import { useUnsavedChanges } from "./unsavedChanges";
import "./session-journal.css";

type Journal = Required<Pick<Session, "prep_notes" | "recap" | "open_questions" | "resume_from">>;

export type SessionJournalProps = {
  campaignId: string;
  session: Session;
  mode: "prep" | "finish";
  selectedSceneId?: string | null;
  onFinished?: () => void;
};

function journalOf(session: Session): Journal {
  return {
    prep_notes: session.prep_notes ?? "", recap: session.recap ?? "",
    open_questions: session.open_questions ?? "", resume_from: session.resume_from ?? ""
  };
}

/** Key the editor itself so a late save cannot replace another session's draft. */
export function SessionJournal(props: SessionJournalProps) {
  if (props.session.campaign_id !== props.campaignId) {
    return <p role="alert">Сесията не е от избраната кампания. Избери сесия от тази кампания.</p>;
  }
  return <JournalEditor key={`${props.campaignId}:${props.session.id}:${props.mode}`} {...props} />;
}

function JournalEditor({ campaignId, session, mode, selectedSceneId, onFinished }: SessionJournalProps) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState(() => journalOf(session));
  const [saved, setSaved] = useState(() => JSON.stringify(journalOf(session)));
  const [pending, setPending] = useState<"save" | "finish" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [finished, setFinished] = useState(false);
  const notifiedFinish = useRef(false);
  const mounted = useRef(true);
  const propsSnapshot = JSON.stringify(journalOf(session));
  const observedProps = useRef(propsSnapshot);
  const dirty = JSON.stringify(draft) !== saved;
  useUnsavedChanges(dirty || pending !== null, "дневника на сесията");

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (!finished || notifiedFinish.current) return;
    notifiedFinish.current = true;
    // Let the successful save clear the unsaved guard before a parent navigates away.
    onFinished?.();
  }, [finished, onFinished]);

  useEffect(() => {
    if (observedProps.current === propsSnapshot) return;
    observedProps.current = propsSnapshot;
    // A refetch must not overwrite text being edited or a save still in flight.
    if (!dirty && !pending) {
      setDraft(JSON.parse(propsSnapshot) as Journal);
      setSaved(propsSnapshot);
    }
  }, [propsSnapshot, dirty, pending]);

  const history = useQuery({
    queryKey: ["sessions", campaignId], queryFn: () => api.sessions(campaignId), enabled: mode === "prep"
  });
  const transcript = useQuery({
    queryKey: ["scribe-transcript", campaignId, session.id],
    queryFn: () => api.transcriptEvents(campaignId, session.id), enabled: mode === "finish"
  });
  const historyCutoff = session.starts_at ?? session.ended_at;
  const previous = history.data?.filter((item) => item.id !== session.id && item.ended_at &&
    (!historyCutoff || Date.parse(item.ended_at) < Date.parse(historyCutoff)))
    .sort((a, b) => Date.parse(b.ended_at!) - Date.parse(a.ended_at!))[0];

  function edit(field: keyof Journal, value: string) {
    setDraft((current) => ({ ...current, [field]: value }));
    setError(null);
  }

  async function save(finish = false) {
    if (pending) return;
    const captured = { ...draft };
    const payload = mode === "prep" ? { prep_notes: captured.prep_notes } : {
      recap: captured.recap, open_questions: captured.open_questions, resume_from: captured.resume_from
    };
    setPending(finish ? "finish" : "save");
    setError(null);
    try {
      const updated = finish ? await api.finishSession(session.id, {
        ...payload, ...(selectedSceneId !== undefined ? { scene_id: selectedSceneId } : {})
      }) : await api.patchSession(session.id, payload);
      queryClient.setQueryData<Session[]>(["sessions", campaignId], (current) =>
        current?.map((item) => item.id === updated.id ? updated : item));
      void queryClient.invalidateQueries({ queryKey: ["sessions", campaignId] });
      if (finish) void queryClient.invalidateQueries({ queryKey: ["runtime"] });
      if (!mounted.current) return;
      // Save acknowledges only the submitted snapshot. Text typed while saving stays dirty.
      setSaved(JSON.stringify(captured));
      setPending(null);
      if (finish) setFinished(true);
    } catch (failure) {
      if (!mounted.current) return;
      setError(`Не успяхме да ${finish ? "приключим сесията" : "запазим бележките"}. ${failure instanceof Error ? failure.message : "Опитай отново."}`);
      setPending(null);
    }
  }

  return <section className="session-journal" aria-label={mode === "prep" ? "Подготовка на сесията" : "Приключване на сесията"}>
    <div className="session-journal-heading">
      <h2>{mode === "prep" ? "Подготовка" : "Къде спряхме?"}</h2>
      <span role="status">{pending ? "Запазване…" : dirty ? "Има незапазени промени" : "Запазено"}</span>
    </div>
    {mode === "prep" && <>
      {previous && <aside className="session-journal-previous" aria-label="Миналата сесия">
        <h3>Миналата сесия: {previous.title}</h3>
        {previous.recap && <p>{previous.recap}</p>}
        {previous.open_questions && <p><strong>Отворени въпроси:</strong> {previous.open_questions}</p>}
        {previous.resume_from && <p><strong>Продължаваме от:</strong> {previous.resume_from}</p>}
        {!previous.recap && !previous.resume_from && !previous.open_questions && <p>Няма записано резюме за тази сесия.</p>}
      </aside>}
      {history.isError && <p role="alert">Историята не се зареди. Подготовката може да се запази. <button type="button" onClick={() => void history.refetch()}>Опитай пак</button></p>}
      {(session.recap || session.open_questions) && <details className="session-journal-context">
        <summary>Резюме на тази сесия</summary>
        {session.recap && <p>{session.recap}</p>}
        {session.open_questions && <p><strong>Отворени въпроси:</strong> {session.open_questions}</p>}
      </details>}
      {session.resume_from && <p className="session-journal-resume"><strong>Място за продължаване:</strong> {session.resume_from}</p>}
      <label>План и бележки за сесията
        <textarea value={draft.prep_notes} onChange={(event) => edit("prep_notes", event.target.value)} rows={8}
          placeholder="Какво искаш да подготвиш? Можеш да започнеш само с бележка." />
      </label>
    </>}
    {mode === "finish" && <>
      <p>Запиши какво се случи и откъде ще продължите следващия път. Бележките са лични за водещия.</p>
      <details className="session-journal-context" open>
        <summary>Бележки от тази сесия</summary>
        {draft.prep_notes && <div><h3>Подготовка</h3><p>{draft.prep_notes}</p></div>}
        {transcript.isPending && <p>Зареждане на записа от играта…</p>}
        {transcript.isError && <p role="alert">Записът от играта не се зареди. Можеш да запазиш ръчно резюме. <button type="button" onClick={() => void transcript.refetch()}>Опитай пак</button></p>}
        {transcript.data?.projection.map((event) => <p key={event.id}>{event.body}</p>)}
        {transcript.isSuccess && !transcript.data.projection.length && !draft.prep_notes && <p>Няма записани бележки. Можеш да напишеш резюмето по-долу.</p>}
      </details>
      <label>Резюме на сесията<textarea rows={5} value={draft.recap} disabled={pending === "finish"} onChange={(event) => edit("recap", event.target.value)} /></label>
      <label>Отворени въпроси<textarea rows={3} value={draft.open_questions} disabled={pending === "finish"} onChange={(event) => edit("open_questions", event.target.value)} /></label>
      <label>Откъде продължаваме<textarea rows={3} value={draft.resume_from} disabled={pending === "finish"} onChange={(event) => edit("resume_from", event.target.value)} /></label>
    </>}
    {error && <p role="alert" className="session-journal-error">{error} Текстът остава тук; опитай да запазиш отново.</p>}
    <div className="session-journal-actions">
      <button type="button" disabled={!dirty || pending !== null} onClick={() => void save()}>Запази бележките</button>
      {mode === "finish" && <button type="button" className="primary" disabled={pending !== null} onClick={() => void save(true)}>Запази и приключи сесията</button>}
    </div>
  </section>;
}
