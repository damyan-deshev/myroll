import { AdventureLibrary } from "./map/living/Adventure";
import {word} from "./map/living/witchlight/words";
import { useEffect, useRef, useState } from "react";
import type { ComponentType, ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BookOpen, FileText, Map, MoreHorizontal, Play, Plus, Swords, Users } from "lucide-react";
import type { GmWorkspaceState, SharedWidgetProps } from "./App";
import { api } from "./api";
import type { Campaign, Session, Scene } from "./types";
import { SessionJournal } from "./SessionJournal";
import { setAdvancedInterface } from "./interfacePreferences";
import { confirmDiscardUnsavedChanges, useUnsavedChanges } from "./unsavedChanges";

type Panel = ComponentType<SharedWidgetProps>;
type Panels = {
  Map: Panel; Notes: Panel; Assets: Panel; Actors: Panel; Combat: Panel;
  Scribe: Panel; Adventure: Panel;
  Player: ComponentType<{ advancedInterface?: boolean }>;
  Storage: ComponentType; Backend: ComponentType;
};
type View = "prep" | "play" | "materials";
type Tool = "map" | "notes" | "actors" | "combat" | "assets" | "adventure" | "assistant";
type CreateKind = "campaign" | "session" | "scene";
type CreateInput = { kind: CreateKind; title: string; campaignId: string | null; sessionId: string | null; intent: number };
type Created = { campaign?: Campaign; session?: Session; scene?: Scene; warning?: string };

export function workflowLocation(path: string, search: string): { view: View; tool: Tool | null } {
  const legacy: Record<string, { view: View; tool: Tool }> = {
    "/gm/map": { view: "play", tool: "map" }, "/gm/combat": { view: "play", tool: "combat" },
    "/gm/library": { view: "materials", tool: "assets" }, "/gm/actors": { view: "materials", tool: "actors" },
    "/gm/adventure": { view: "materials", tool: "adventure" }
  };
  if (legacy[path]) return legacy[path];
  const view: View = path === "/gm/play" ? "play" : path === "/gm/materials" ? "materials" : "prep";
  const value = new URLSearchParams(search).get("tool");
  const allowed: Tool[] = view === "materials" ? ["assets", "notes", "actors", "adventure"]
    : view === "play" ? ["map", "notes", "actors", "combat"] : ["map", "notes", "actors", "assistant"];
  return { view, tool: allowed.includes(value as Tool) ? value as Tool : view === "materials" ? "assets" : view === "play" ? "map" : null };
}

function Card({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) {
  return <section className={`flow-card ${className}`}><h2>{title}</h2>{children}</section>;
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Промяната не беше запазена. Опитай отново.";
}

export function GmWorkflow({ state, panels: P }: { state: GmWorkspaceState; panels: Panels }) {
  const { shared, campaignsQuery, runtimeQuery, sessionsQuery, scenesQuery } = state;
  const queryClient = useQueryClient();
  const location = workflowLocation(window.location.pathname, window.location.search);
  const view = location.view;
  const [tool, setTool] = useState<Tool | null>(location.tool);
  const [menuOpen, setMenuOpen] = useState(false);
  const [settings, setSettings] = useState<"data" | "ai" | "diagnostics" | null>(null);
  const [creating, setCreating] = useState<CreateKind | null>(null);
  const [name, setName] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);
  const [pendingSelection, setPendingSelection] = useState<Created | null>(null);
  const [finishing, setFinishing] = useState(false);
  const [preferenceError, setPreferenceError] = useState("");
  const intent = useRef(0);
  const currentScope = useRef({ campaignId: shared.selectedCampaignId, sessionId: shared.selectedSessionId });
  currentScope.current = { campaignId: shared.selectedCampaignId, sessionId: shared.selectedSessionId };
  const mounted = useRef(true);
  const session = shared.sessions.find(item => item.id === shared.selectedSessionId) ?? null;
  const scene = shared.scenes.find(item => item.id === shared.selectedSceneId) ?? null;
  const isPlaying = Boolean(session && runtimeQuery.data?.active_session_id === session.id && session.starts_at && !session.ended_at);
  const scenes = shared.scenes.filter(item => item.session_id === null || item.session_id === session?.id);
  const sessionList = [...shared.sessions].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const creationReady = !campaignsQuery.isPending && !runtimeQuery.isPending &&
    (shared.campaigns.length === 0 || shared.workspaceReady === true);

  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  useEffect(() => {
    intent.current += 1; setFinishing(false); setCreating(null); setName("");
    create.reset(); start.reset();
    if (!pendingSelection) setCreateError(null);
  }, [shared.selectedCampaignId, shared.selectedSessionId]);

  const create = useMutation({
    mutationFn: async ({ kind, title, campaignId, sessionId }: CreateInput): Promise<Created> => {
      if (kind === "campaign") {
        const campaign = await api.createCampaign({ name: title });
        try {
          const first = await api.createSession(campaign.id, { title: "Първа сесия" });
          return { campaign, session: first };
        } catch (error) {
          return { campaign, warning: `Кампанията „${campaign.name}“ е създадена. Първата сесия не беше създадена. Добави я от „Нова сесия“. ${message(error)}` };
        }
      } else if (kind === "session") {
        if (!campaignId) throw new Error("Избери кампания за новата сесия.");
        return { session: await api.createSession(campaignId, { title }) };
      } else {
        if (!campaignId) throw new Error("Избери кампания за новата сцена.");
        return { scene: await api.createScene(campaignId, { title, session_id: sessionId }) };
      }
    },
    onSuccess: (result, input) => {
      if (result.session) queryClient.setQueryData<Session[]>(["sessions", result.session.campaign_id], (old = []) => [...old.filter(item => item.id !== result.session!.id), result.session!]);
      if (result.scene) queryClient.setQueryData<Scene[]>(["scenes", result.scene.campaign_id], (old = []) => [...old.filter(item => item.id !== result.scene!.id), result.scene!]);
      if (result.campaign) {
        queryClient.setQueryData(["scenes", result.campaign.id], []);
        queryClient.setQueryData<Campaign[]>(["campaigns"], (old = []) => [...old.filter(item => item.id !== result.campaign!.id), result.campaign!]);
      }
      if (!mounted.current || input.intent !== intent.current || currentScope.current.campaignId !== input.campaignId || currentScope.current.sessionId !== input.sessionId) return;
      setName(""); setCreating(null); setCreateError(result.warning ?? null); setPendingSelection(result);
    },
    onError: (error, input) => {
      if (mounted.current && input.intent === intent.current && currentScope.current.campaignId === input.campaignId && currentScope.current.sessionId === input.sessionId) setCreateError(message(error));
    }
  });
  useUnsavedChanges(Boolean(creating && (name.trim() || create.isPending)), "новото име");

  // Selection follows the completed write after the form's dirty guard has cleared.
  useEffect(() => {
    if (!pendingSelection) return;
    const campaignId = pendingSelection.campaign?.id ?? pendingSelection.session?.campaign_id ?? pendingSelection.scene?.campaign_id;
    if (campaignId && campaignId !== shared.selectedCampaignId) { shared.setSelectedCampaignId(campaignId); return; }
    if (pendingSelection.session && shared.sessions.some(item => item.id === pendingSelection.session!.id) && shared.selectedSessionId !== pendingSelection.session.id) {
      shared.setSelectedSessionId(pendingSelection.session.id); return;
    }
    if (pendingSelection.scene && shared.scenes.some(item => item.id === pendingSelection.scene!.id) && shared.selectedSceneId !== pendingSelection.scene.id) {
      shared.setSelectedSceneId(pendingSelection.scene.id); return;
    }
    setPendingSelection(null);
  }, [pendingSelection, shared]);

  const start = useMutation({
    mutationFn: ({ sessionId, sceneId }: { sessionId: string; sceneId: string | null; campaignId: string }) => api.startSession(sessionId, sceneId ? { scene_id: sceneId } : {}),
    onSuccess: (saved, input) => {
      queryClient.setQueryData<Session[]>(["sessions", saved.campaign_id], (old = []) => old.map(item => item.id === saved.id ? saved : item));
      void queryClient.invalidateQueries({ queryKey: ["runtime"] });
      if (mounted.current && currentScope.current.campaignId === input.campaignId && currentScope.current.sessionId === input.sessionId) window.location.assign("/gm/play");
    }
  });

  function chooseTool(next: Tool | null) {
    if (next === tool || !confirmDiscardUnsavedChanges()) return;
    setTool(next);
    const nextUrl = `/gm/${view}${next ? `?tool=${next}` : ""}`;
    window.history.replaceState(null, "", nextUrl);
  }

  function beginCreate(kind: CreateKind) {
    if (!creationReady || create.isPending || !confirmDiscardUnsavedChanges()) return;
    intent.current += 1;
    create.reset();
    setCreateError(null); setSettings(null);
    setName(""); setCreating(kind); setMenuOpen(false);
  }

  function openSettings(next: typeof settings) {
    if (!confirmDiscardUnsavedChanges()) return;
    setSettings(next); setMenuOpen(false);
  }

  const titles: Record<Tool, string> = { map: "Карта", notes: "Лични бележки", actors: "Персонажи", combat: "Битка", assets: "Изображения", adventure: "Приключения", assistant: "Помощ с резюмето" };
  const components: Record<Tool, Panel> = { map: P.Map, notes: P.Notes, actors: P.Actors, combat: P.Combat, assets: P.Assets, adventure: P.Adventure, assistant: P.Scribe };
  const SelectedPanel = tool ? components[tool] : null;
  const dataError = campaignsQuery.error ?? sessionsQuery.error ?? scenesQuery.error;

  return <div className={`flow-shell flow-view-${view}`}>
    <header className="flow-topbar">
      <a className="flow-brand" href="/gm/prep">Myroll</a>
      <nav aria-label="Основна навигация" className="flow-nav">
        <a href="/gm/prep" aria-current={view === "prep" ? "page" : undefined}><BookOpen size={17} />Подготовка</a>
        <a href="/gm/play" aria-current={view === "play" ? "page" : undefined}><Play size={17} />Игра</a>
        <a href="/gm/materials" aria-current={view === "materials" ? "page" : undefined}><FileText size={17} />Материали</a>
      </nav>
      <div className="flow-menu-anchor">
        <button aria-label="Настройки и още" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}><MoreHorizontal size={21} /></button>
        {menuOpen ? <div className="flow-menu">
          <button disabled={!creationReady} onClick={() => beginCreate("campaign")}>Нова кампания</button>
          <button onClick={() => openSettings("data")}>Данни и архив</button>
          <button onClick={() => openSettings("ai")}>AI настройки</button>
          <label className="flow-toggle"><input type="checkbox" checked={Boolean(shared.advancedInterface)} onChange={(event) => {
            setPreferenceError("");
            if (!setAdvancedInterface(event.target.checked)) setPreferenceError("Настройката не е променена. Запази редакциите си или провери достъпа до хранилището на браузъра.");
          }} />Advanced interface</label>
          {shared.advancedInterface ? <>
            <a href="/gm/floating">Floating workspace</a>
            <a href="/gm/scene">Scene orchestration</a>
            <a href="/gm/overview">Всички инструменти</a>
            <button onClick={() => openSettings("diagnostics")}>Диагностика</button>
          </> : null}
          {preferenceError ? <small role="alert">{preferenceError}</small> : null}
        </div> : null}
      </div>
    </header>

    {runtimeQuery.isError ? <div className="flow-alert" role="alert">Връзката е прекъсната. Запазването може да е недостъпно. <button onClick={() => void runtimeQuery.refetch()}>Опитай отново</button></div> : null}
    {dataError ? <div className="flow-alert" role="alert">{message(dataError)} <button onClick={() => void queryClient.invalidateQueries()}>Зареди отново</button></div> : null}

    <main className="flow-main">
      {campaignsQuery.isLoading ? <p role="status">Зареждане на кампаниите…</p> : null}
      {shared.campaigns.length ? <div className="flow-context">
        <AdventureLibrary campaign={shared.selectedCampaignId} name={shared.selectedCampaign?.name}/>
        <label>Кампания<select aria-label="Кампания" value={shared.selectedCampaignId ?? ""} onChange={e => shared.setSelectedCampaignId(e.target.value)}>{shared.campaigns.map(c => <option key={c.id} value={c.id}>{word(c.name)}</option>)}</select></label>
        <label>Сесия<select aria-label="Сесия" value={session?.id ?? ""} onChange={e => shared.setSelectedSessionId(e.target.value)}><option value="" disabled>Избери сесия</option>{sessionList.map(s => <option key={s.id} value={s.id}>{word(s.title)}{s.ended_at ? " · приключена" : ""}</option>)}</select></label>
        <button className="flow-quiet" disabled={!creationReady} onClick={() => beginCreate("session")}><Plus size={15} />Нова сесия</button>
      </div> : null}

      {!campaignsQuery.isLoading && !dataError && !shared.campaigns.length && creating !== "campaign" ? <section className="flow-welcome">
        <span className="flow-eyebrow">Твоята следваща история</span><h1>Всичко нужно за следващата игра.</h1>
        <p>Започни с име и няколко бележки. Добавяй карти и персонажи, когато ти потрябват.</p>
        <button className="flow-primary" disabled={!creationReady} onClick={() => beginCreate("campaign")}><Plus size={18} />Нова кампания</button>
        <AdventureLibrary/>
      </section> : null}

      {creating ? <Card title={creating === "campaign" ? "Нова кампания" : creating === "session" ? "Нова сесия" : "Нова сцена"} className="flow-create">
        <form onSubmit={e => { e.preventDefault(); if (name.trim() && !create.isPending) create.mutate({ kind: creating, title: name.trim(), campaignId: shared.selectedCampaignId, sessionId: shared.selectedSessionId, intent: intent.current }); }}>
          <label>Име<input autoFocus aria-label="Име" value={name} maxLength={160} disabled={create.isPending} onChange={e => setName(e.target.value)} /></label>
          <div className="flow-actions"><button type="submit" className="flow-primary" disabled={!name.trim() || create.isPending}>{create.isPending ? "Създаване…" : "Създай"}</button><button type="button" disabled={create.isPending} onClick={() => { if (confirmDiscardUnsavedChanges()) { intent.current += 1; setCreating(null); setName(""); setCreateError(null); } }}>Отказ</button></div>
        </form>
      </Card> : null}
      {createError ? <p role="alert" className="flow-alert">{createError}</p> : null}

      {shared.selectedCampaign && !session && !creating && shared.workspaceReady ? <Card title="Първата сесия"><p>Направи място за бележките си, после можеш да започнеш игра.</p><button className="flow-primary" disabled={!creationReady} onClick={() => beginCreate("session")}>Създай първа сесия</button></Card> : null}

      {settings && !creating ? <Card title={settings === "data" ? "Данни и архив" : settings === "ai" ? "AI настройки" : "Диагностика"} className="flow-settings">
        <button className="flow-back" onClick={() => openSettings(null)}>← Назад към {view === "prep" ? "подготовката" : view === "play" ? "играта" : "материалите"}</button>
        {settings === "data" ? <><p>Пълният Export включва базата и материалите. Backup DB запазва само базата.</p><P.Storage /></> : settings === "ai" ? <P.Scribe {...shared} scribeMode="settings" /> : <P.Backend />}
      </Card> : null}

      {!settings && !creating && shared.selectedCampaign ? <>
        <div className="flow-session-heading">
          <div><span className="flow-eyebrow">{view === "prep" ? "Подготовка" : view === "play" ? "На масата" : "Материали на кампанията"}</span><h1>{view === "materials" ? word(shared.selectedCampaign.name) : word(session?.title ?? "Твоята кампания")}</h1>{session?.ended_at && view !== "materials" ? <p className="muted">Приключена сесия · можеш да я продължиш или да започнеш нова.</p> : null}</div>
          {session ? <div className="flow-actions">
            {!finishing && view !== "materials" && !(view === "play" && isPlaying) ? <button className="flow-primary" disabled={start.isPending || !shared.workspaceReady} onClick={() => { if (confirmDiscardUnsavedChanges()) start.mutate({ sessionId: session.id, campaignId: session.campaign_id, sceneId: shared.selectedSceneId }); }}><Play size={16} />{start.isPending ? "Отваряне…" : isPlaying ? "Продължи играта" : session.starts_at ? "Продължи сесията" : "Започни игра"}</button> : null}
            {view === "play" && !finishing ? <button disabled={!shared.workspaceReady} onClick={() => { if (confirmDiscardUnsavedChanges()) setFinishing(true); }}>Приключи сесия</button> : null}
          </div> : null}
        </div>
        {start.error ? <p role="alert" className="flow-alert">{message(start.error)}</p> : null}

        {start.isPending ? <p role="status">Отваряне на сесията…</p> : finishing && session ? <Card title="Приключване на сесията">
          <button className="flow-back" onClick={() => { if (confirmDiscardUnsavedChanges()) setFinishing(false); }}>← Върни се към играта</button>
          <SessionJournal key={session.id} campaignId={shared.selectedCampaignId!} session={session} selectedSceneId={shared.workspaceReady ? shared.selectedSceneId : undefined} mode="finish" onFinished={() => window.location.assign("/gm/prep")} />
          <details><summary>Екран за играчите</summary><P.Player advancedInterface={shared.advancedInterface} /></details>
        </Card> : <>
          {view === "prep" && session ? <div className="flow-prep-grid">
            <section className="flow-card"><SessionJournal key={session.id} campaignId={shared.selectedCampaignId!} session={session} mode="prep" /></section>
            <Card title="Сцени и материали">
              <p className="muted">Добави само това, което ще ти потрябва. Можеш да водиш и без сцени.</p>
              <div className="flow-scene-list">{scenes.map(s => <button key={s.id} className={scene?.id === s.id ? "selected" : ""} onClick={() => shared.setSelectedSceneId(s.id)}>{word(s.title)}<small>{s.summary}</small></button>)}</div>
              <button className="flow-quiet" disabled={!creationReady} onClick={() => beginCreate("scene")}><Plus size={16} />Добави сцена</button>
              <div className="flow-tool-buttons"><button onClick={() => chooseTool("map")}><Map size={17} />Карта</button><button onClick={() => chooseTool("notes")}><FileText size={17} />Бележки</button><button onClick={() => chooseTool("actors")}><Users size={17} />Персонажи</button></div>
              <button className="flow-quiet" onClick={() => chooseTool("assistant")}>Помощ с резюмето</button>
            </Card>
          </div> : null}

          {view === "materials" ? <div className="flow-tabs" role="group" aria-label="Вид материали">{(["assets", "notes", "actors", "adventure"] as Tool[]).map(t => <button key={t} aria-pressed={tool === t} onClick={() => chooseTool(t)}>{titles[t]}</button>)}</div> : null}

          {view === "play" ? <>
            <div className="flow-play-tools">
              {scenes.length ? <label>Сцена<select aria-label="Сцена" value={scene?.id ?? ""} onChange={e => shared.setSelectedSceneId(e.target.value)}>{scenes.map(s => <option key={s.id} value={s.id}>{word(s.title)}</option>)}</select></label> : null}
              <div className="flow-tabs" role="group" aria-label="Инструменти за игра">{(["map", "notes", "actors", "combat"] as Tool[]).map(t => <button key={t} aria-pressed={tool === t} onClick={() => chooseTool(t)}>{t === "combat" ? <Swords size={15} /> : null}{titles[t]}</button>)}</div>
              <button className="flow-quiet" disabled={!creationReady} onClick={() => beginCreate("scene")}>Нова сцена</button>
            </div>
            <div className="flow-play-grid">
              <Card title={tool ? titles[tool] : "Игра"} className="flow-main-stage">{SelectedPanel ? <SelectedPanel {...shared} /> : null}</Card>
              <aside className="flow-play-rail"><Card title="Играчите виждат"><P.Player advancedInterface={shared.advancedInterface} /></Card><Card title="Бележки от играта"><P.Scribe {...shared} scribeMode="live" /></Card></aside>
            </div>
          </> : SelectedPanel ? <Card title={titles[tool!]} className="flow-tool-panel"><div className="flow-tool-heading">{view === "prep" ? <><span>{scene ? `Към сцена: ${scene.title}` : "Към тази сесия"}</span><button onClick={() => chooseTool(null)}>Затвори инструмента</button></> : null}</div><SelectedPanel {...shared} scribeMode={tool === "assistant" ? "review" : undefined} /></Card> : null}
        </>}
      </> : null}
    </main>
  </div>;
}
