import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, RotateCcw, Swords, X } from "lucide-react";
import { api } from "../../../api";
import type { NpcProfile, SheetCommand } from "../../../types";
import { canonical, portraitURL, cast, language, withNames } from "./words";
import "./sheet.css";
const stats = { cr: "CR", ac: "Броня", hp: "Живот", proficiency: "Владеене", speed: "Скорост" };
const abilities = {
  str: "Сила",
  dex: "Ловкост",
  con: "Телосложение",
  int: "Интелект",
  wis: "Мъдрост",
  cha: "Харизма"
};
const detail = {
  defences: "Спасителни хвърляния, умения и защити",
  traits: "Особености",
  actions: "Атаки и действия",
  spells: "Заклинания",
  extra: "Бонус действия, реакции и легендарни действия"
};
const actors = Object.keys(cast).sort((a, b) => canonical(a).localeCompare(canonical(b), "bg"));
type Values = Record<string, string>;
type Props = { campaign: string; actor: string; apply?: (key: string, name: string, v: Values) => void };
function Form({
  campaign,
  actor,
  profile,
  close,
  name,
  apply
}: { profile: NpcProfile; close: () => void; name: string } & Props) {
  const cache = useQueryClient();
  const [values, set] = useState<Values>(profile.overrides);
  const [saved, remember] = useState(profile);
  const [source, show] = useState(false);
  const [op, edit] = useState<"copy" | "rename" | null>(null);
  const [title, typeTitle] = useState("");
  const active = saved.variants.find((v) => v.id === saved.active);
  const dirty = JSON.stringify(saved.overrides) !== JSON.stringify(values);
  useEffect(() => {
    if (!dirty && !op && profile.version > saved.version) {
      remember(profile);
      set(profile.overrides);
    }
  }, [dirty, op, profile, saved.version]);
  const save = useMutation({
    mutationFn: (command: SheetCommand) =>
      api.saveNpcSheet(campaign, actor, saved.version, values, language, command),
    onSuccess: (result) => {
      edit(null);
      show(false);
      remember(result);
      set(result.overrides);
      void cache.invalidateQueries({ queryKey: ["party-names", campaign] });
      cache.setQueryData(["npc-sheet", campaign, actor, language], result);
    }
  });
  const names = useQuery({ queryKey: ["party-names", campaign], queryFn: () => api.partyNames(campaign) });
  const submit = () => {
    if (save.isPending || source) return;
    if (op) {
      if (title.trim()) save.mutate({ operation: op, title: title.trim() });
    } else if (dirty) save.mutate({ operation: "save" });
  };
  const change = (k: string, s?: string) => {
    const next = { ...values };
    if (s == null || s === (saved.defaults[k] ?? "")) delete next[k];
    else next[k] = s;
    set(next);
  };
  function field(k: string, label: string, area = false) {
    const changed = Object.hasOwn(values, k),
      v = (source ? saved.base[k] : (values[k] ?? saved.defaults[k])) ?? "";
    const numeric = k === "hp" || k === "ac";
    const score = Object.hasOwn(abilities, k) && /^\d+$/.test(v) ? Math.floor((Number(v) - 10) / 2) : null;
    return (
      <div key={k} className={"sheet-field " + (changed && !source ? "sheet-changed" : "")}>
        <div>
          <label htmlFor={"stat-" + k}>{label}</label>
          {score !== null && (
            <small>
              {score >= 0 ? "+" : ""}
              {score}
            </small>
          )}
          {changed && !source && (
            <button
              type="button"
              onClick={() => change(k)}
              aria-label={"Върни оригинала · " + label}
              title={saved.defaults[k] ?? "Изчисти"}
            >
              <RotateCcw size={12} />
            </button>
          )}
        </div>
        {area ? (
          <textarea
            id={"stat-" + k}
            readOnly={source}
            value={v}
            maxLength={24000}
            rows={Math.min(11, Math.max(3, Math.ceil(v.length / 78) + v.split("\n").length))}
            onChange={(e) => change(k, e.target.value)}
          />
        ) : (
          <input
            type={numeric ? "number" : "text"}
            min={numeric ? 0 : undefined}
            max={numeric ? (k === "ac" ? 100 : 10000) : undefined}
            id={"stat-" + k}
            readOnly={source}
            value={v}
            onChange={(e) => change(k, e.target.value)}
          />
        )}
      </div>
    );
  }
  return (
    <form
      className="sheet-layout"
      onSubmit={(e) => {
        e.preventDefault();
        e.stopPropagation();
        submit();
      }}
      data-dirty={dirty || !!op || save.isPending}
    >
      <header>
        <img
          src={
            portraitURL(names.data?.actors?.[actor]?.sculpt ?? cast[actor]?.sculpt ?? names.data?.extra_cast?.[actor] ?? "mask")
          }
          alt=""
        />
        <div>
          <strong>{name}</strong>
          <small>{canonical(actor,names.data?.actors) === name ? "Бойни данни" : canonical(actor,names.data?.actors)}</small>
        </div>
        <button
          type="button"
          disabled={!!op || save.isPending || !Object.keys(saved.base).length}
          aria-pressed={source}
          onClick={() => show(!source)}
        >
          <BookOpen size={15} />
          {source ? "Към версията" : "По книгата"}
        </button>
        <button type="button" onClick={close} aria-label="Затвори бойните данни">
          <X size={15} />
        </button>
      </header>
      <div className="sheet-toolbar">
        {source ? (
          <span>{saved.label || "По книгата"}</span>
        ) : op ? (
          <>
            <input
              aria-label="Име на версията"
              maxLength={80}
              autoFocus
              placeholder="Име на версията"
              value={title}
              onChange={(e) => typeTitle(e.target.value)}
            />
            <button type="submit" className="sheet-save" disabled={save.isPending || !title.trim()}>
              {op === "copy" ? "Създай" : "Преименувай"}
            </button>
            <button
              type="button"
              disabled={save.isPending}
              onClick={() => {
                edit(null);
                save.reset();
              }}
            >
              Отказ
            </button>
          </>
        ) : (
          <>
            <select
              aria-label="Бойна версия"
              value={saved.active}
              disabled={save.isPending}
              onChange={(e) => {
                if (!dirty || confirm("Да оставя ли промените незапазени?"))
                  save.mutate({ operation: "select", target: e.target.value });
              }}
            >
              <option value="campaign">
                {names.data?.extra_cast?.[actor] ? "Кампания · собствен лист" : "Кампания"}
              </option>
              {saved.variants.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.title}
                </option>
              ))}
            </select>
            <button
              type="button"
              disabled={save.isPending}
              onClick={() => {
                typeTitle("");
                edit("copy");
                save.reset();
              }}
            >
              Нова версия
            </button>
            {active && (
              <>
                <button
                  type="button"
                  disabled={save.isPending || dirty}
                  onClick={() => {
                    typeTitle(active.title);
                    edit("rename");
                    save.reset();
                  }}
                >
                  Преименувай
                </button>
                {!active.imported && (
                  <button
                    type="button"
                    disabled={save.isPending || dirty}
                    onClick={() => {
                      if (confirm("Да изтрия ли „" + active.title + "“?"))
                        save.mutate({ operation: "delete" });
                    }}
                  >
                    Изтрий
                  </button>
                )}
              </>
            )}
          </>
        )}
      </div>
      <div className="sheet-scroll">
        <fieldset disabled={save.isPending || !!op}>
          {source && !Object.keys(saved.base).length ? (
            <p>В тази карта на персонажа няма отделен блок със стойности от книгата.</p>
          ) : (
            <>
              <div className="sheet-numbers">{Object.entries(stats).map(([k, n]) => field(k, n))}</div>
              <div className="sheet-abilities">{Object.entries(abilities).map(([k, n]) => field(k, n))}</div>
              <div className="sheet-prose">{Object.entries(detail).map(([k, n]) => field(k, n, true))}</div>
            </>
          )}
          {!source && Object.keys(names.data?.names ?? {}).length > 0 && names.data && (
            <details>
              <summary>Преглед с имената на партията</summary>
              {Object.entries(detail).map(([k, n]) => (
                <p key={k}>
                  <strong>{n}</strong>
                  {"\n"}
                  {withNames(values[k] ?? saved.defaults[k] ?? "", names.data.names,names.data.actors)}
                </p>
              ))}
            </details>
          )}
        </fieldset>
      </div>
      <footer>
        {save.error ? (
          <span role="alert">{save.error.message}</span>
        ) : (
          <small role="status">
            {source
              ? "Оригинал"
              : dirty
                ? "Незапазени промени"
                : saved.version
                  ? "Запазено за кампанията"
                  : ""}
          </small>
        )}
        {!source && !op && (
          <>
            <button
              type="button"
              disabled={save.isPending || !Object.keys(values).length}
              onClick={() => set({})}
            >
              Върни всички стойности
            </button>
            <button type="submit" className="sheet-save" disabled={save.isPending || !dirty}>
              Запази данните
            </button>
            {apply && (
              <button
                type="button"
                disabled={dirty || save.isPending}
                onClick={() => {
                  apply(actor, name, { ...saved.defaults, ...saved.overrides });
                  close();
                }}
              >
                Приложи в боя
              </button>
            )}
          </>
        )}
      </footer>
    </form>
  );
}
export function NpcSheet({ campaign, actor, apply }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [open, toggle] = useState(false);
  const sheet = useQuery({
    queryKey: ["npc-sheet", campaign, actor, language],
    queryFn: () => api.npcSheet(campaign, actor, language),
    enabled: open
  });
  const names = useQuery({
    queryKey: ["party-names", campaign],
    queryFn: () => api.partyNames(campaign),
    enabled: open
  });
  const discard = () =>
    !ref.current?.querySelector('[data-dirty="true"]') || confirm("Да оставя ли промените незапазени?");
  const close = () => {
    if (discard()) ref.current?.close();
  };
  return (
    <>
      <button
        type="button"
        className="sheet-open"
        onClick={() => {
          toggle(true);
          ref.current?.showModal();
        }}
      >
        <Swords size={16} />
        Бойни данни
      </button>
      {createPortal(
        <dialog
          className="npc-sheet"
          aria-label="Бойни данни"
          ref={ref}
          onClose={(event) => {
            event.stopPropagation();
            toggle(false);
          }}
          onCancel={(e) => {
            e.stopPropagation();
            if (!discard()) e.preventDefault();
          }}
        >
          {open &&
            (sheet.data ? (
              <Form
                key={actor}
                campaign={campaign}
                actor={actor}
                apply={apply}
                profile={sheet.data}
                close={close}
                name={names.data?.names[actor]?.at(-1) || canonical(actor,names.data?.actors)}
              />
            ) : (
              <p>
                {sheet.error?.message ?? "Зареждане…"}{" "}
                <button type="button" onClick={close}>
                  Затвори
                </button>
              </p>
            ))}
        </dialog>,
        document.body
      )}
    </>
  );
}
export function CombatSheet({
  campaign,
  actor,
  apply
}: {
  campaign: string;
  actor?: string | null;
  apply: Props["apply"];
}) {
  const [pick, set] = useState(actor ?? "");
  useEffect(() => set(actor ?? ""), [actor]);
  const names = useQuery({ queryKey: ["party-names", campaign], queryFn: () => api.partyNames(campaign) });
  return (
    <div className="combat-sheet">
      <select aria-label="Персонаж от приключението" value={pick} onChange={(e) => set(e.target.value)}>
        <option value="">Персонаж от приключението…</option>
        {[...Object.keys(names.data?.extra_cast ?? {}), ...(names.data?.actors?Object.keys(names.data.actors):actors)].map((k) => (
          <option key={k} value={k}>
            {names.data?.names[k]?.at(-1) || canonical(k,names.data?.actors)}
          </option>
        ))}
      </select>
      {pick && <NpcSheet key={pick} actor={pick} campaign={campaign} apply={apply} />}
    </div>
  );
}
