import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { UsersRound, X } from "lucide-react";
import { api } from "../../../api";
import type { PlayerDisplayState } from "../../../types";
import { journey } from "../catalog";
import { canonical as titleFor, cast, terms, word, portraitURL } from "./words";
import { NpcSheet } from "./Sheet";
import "./cast.css";


const where = (k: string) =>
  word(
    k === "downfall-lake" ? "Downfall" : k === "bavlorna" ? "Bavlorna’s Cottage" : (journey[k]?.title ?? k)
  );
export function Cast({
  campaign,
  actor,
  display
}: {
  campaign: string;
  actor?: string;
  display: (s: PlayerDisplayState | null) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [open, show] = useState(false),
    [term, search] = useState(""),
    [focus, pick] = useState(""),
    [inPlay, filter] = useState(false),
    [versioned, filterVersions] = useState(false);
  const queryClient = useQueryClient();
  const queryKey = ["party-names", campaign];
  const names = useQuery({ queryKey, queryFn: () => api.partyNames(campaign), enabled: open || !!actor });
  const roster=names.data?.actors;
  const canonical=(key:string)=>titleFor(key,roster);
  const people=Object.keys(roster??cast).sort((a,b)=>canonical(a).localeCompare(canonical(b),"bg"));
  const entries = names.data?.names ?? {};
  const history = entries[focus] ?? [];
  const current = history.at(-1);
  const [draft, set] = useState("");
  const extras = names.data?.extra_cast ?? {};
  const versions = names.data?.version_titles ?? {};
  const portrait = (k: string) => roster?.[k]?.sculpt ?? cast[k]?.sculpt ?? extras[k] ?? "mask";
  const places = (k: string) => roster?.[k]?.places ?? cast[k]?.places.map(where) ?? ["От предишната кампания"];
  const visible = [...Object.keys(extras), ...people].filter(
    (k) =>
      (!inPlay || entries[k]?.at(-1)) &&
      (!versioned || versions[k]?.length) &&
      [k, ...(versions[k] ?? []), ...terms(k,roster), ...(entries[k] ?? []), ...places(k)]
        .join(" ")
        .toLowerCase()
        .includes(term.trim().toLowerCase())
  );
  const change = useMutation({
    mutationFn: (name: string | null) => api.nameCharacter(campaign, focus, name, history.length),
    onSuccess: (result) => {
      queryClient.setQueryData(queryKey, result);
      display(result.player_display);
      for (const key of ["figure-case", "scene-map-tokens", "combat-encounters"])
        void queryClient.invalidateQueries({ queryKey: [key] });
      pick("");
      search("");
    },
    onError: () => void names.refetch()
  });
  const prior = [
    ...new Set(
      history
        .slice(0, -1)
        .reverse()
        .filter((v): v is string => !!v && v !== current)
    )
  ];
  return (
    <>
      <button
        type="button"
        className={actor ? "cast-edit" : "cast-open"}
        onClick={() => {
          if (actor) {
            pick(actor);
            search(canonical(actor));
            set(entries[actor]?.at(-1) ?? canonical(actor));
            filter(false);
            filterVersions(false);
          }
          show(true);
          ref.current?.showModal();
        }}
      >
        <UsersRound size={15} /> {actor ? entries[actor]?.at(-1) || canonical(actor) : "Имена и прякори"}
      </button>
      <dialog
        ref={ref}
        className="witch-cast"
        aria-label="Персонажи от приключението"
        onClose={() => show(false)}
      >
        <header>
          <strong>Персонажи от приключението</strong>
          <button type="button" aria-label="Затвори списъка" onClick={() => ref.current?.close()}>
            <X size={15} />
          </button>
        </header>
        {open && (
          <>
            <div className="cast-search">
              <input
                aria-label="Търси персонаж"
                type="search"
                value={term}
                placeholder="Име, прякор, място или версия…"
                onChange={(e) => search(e.target.value)}
              />
              <button type="button" aria-pressed={inPlay} onClick={() => filter(!inPlay)}>
                С прякор
              </button>
              <button type="button" aria-pressed={versioned} onClick={() => filterVersions(!versioned)}>
                С версии
              </button>
            </div>
            {names.isError ? (
              <p role="alert">{names.error.message}</p>
            ) : names.isLoading ? (
              <p>Зареждане…</p>
            ) : (
              <div className="cast-body">
                <div className="cast-people">
                  {visible.map((k) => {
                    const nick = entries[k]?.at(-1);
                    return (
                      <button
                        type="button"
                        key={k}
                        disabled={change.isPending}
                        aria-pressed={focus === k}
                        onClick={() => {
                          pick(k);
                          set(nick ?? canonical(k));
                          change.reset();
                        }}
                      >
                        <img src={portraitURL(portrait(k))} alt="" loading="lazy" />
                        <span>
                          {nick || canonical(k)}
                          <small>
                            {nick ? canonical(k) : places(k).join(" · ")}
                            {versions[k] ? " · +" + versions[k].length : ""}
                          </small>
                        </span>
                      </button>
                    );
                  })}
                  {!visible.length && <p>Няма съвпадения.</p>}
                </div>
                {focus ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (draft.trim() && !change.isPending)
                        change.mutate(draft.trim() === canonical(focus) ? null : draft.trim());
                    }}
                  >
                    <img src={portraitURL(portrait(focus))} alt="" />
                    <strong>{canonical(focus)}</strong>
                    <small>{places(focus).join(" · ")}</small>
                    <label>
                      Име в тази кампания
                      <input
                        key={focus}
                        autoFocus
                        onFocus={(e) => e.target.select()}
                        type="text"
                        maxLength={100}
                        value={draft}
                        onChange={(e) => set(e.target.value)}
                      />
                    </label>
                    <button
                      type="submit"
                      className="cast-save"
                      disabled={
                        change.isPending || !draft.trim() || draft.trim() === (current || canonical(focus))
                      }
                    >
                      Запази името
                    </button>
                    {current && (
                      <button type="button" disabled={change.isPending} onClick={() => change.mutate(null)}>
                        Върни каноничното име
                      </button>
                    )}
                    <NpcSheet key={focus} campaign={campaign} actor={focus} />
                    {prior.length > 0 && (
                      <div className="cast-prior">
                        <small>Предишни имена</small>
                        {prior.map((p) => (
                          <button type="button" key={p} onClick={() => set(p)}>
                            {p}
                          </button>
                        ))}
                      </div>
                    )}
                    {change.error && <p role="alert">{change.error.message}</p>}
                  </form>
                ) : (
                  <div className="cast-empty">
                    <UsersRound size={24} />
                    <strong>{visible.length} персонажи</strong>
                    <p>Избери персонаж за прякор или боен лист.</p>
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </dialog>
    </>
  );
}
