import { PackBar, useAdventure } from "./map/living/Adventure";
import { CharacterEditor } from "./CharacterEditor";
import {CombatSheet} from "./map/living/witchlight/Sheet";
import {Cast} from "./map/living/witchlight/Cast";
import {word,figureName,withNames,bookTitle,bgTitle,language} from "./map/living/witchlight/words";
import { useEffect, useMemo, useRef, useState } from "react";
import type { MouseEvent, PointerEvent, ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Rnd } from "react-rnd";
import {
  Activity,
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  CheckCircle2,
  CircleDashed,
  Download,
  Dices,
  Eye,
  EyeOff,
  ExternalLink,
  FileText,
  BookOpen,
  Image as ImageIcon,
  LayoutDashboard,
  Map,
  Minus,
  PanelTop,
  Paintbrush,
  Plus,
  Radio,
  RotateCcw,
  Search,
  Send,
  Swords,
  Trash2,
  Upload,
  Users,
  WifiOff
} from "lucide-react";
import { api, ApiError } from "./api";
import {
  broadcastTransportMessage,
  makeTransportMessage,
  parseTransportData,
  parseWindowMessage,
  PLAYER_DISPLAY_CHANNEL
} from "./playerDisplayTransport";
import { AtlasPicker, initialLevels } from "./map/living/AtlasPicker";
import { atlasEntry, DOWNFALL, LAKE, HOUSE, isPack, isJourney } from "./map/living/catalog";
import { FigureCase, SculpturePicker, type CaseControls } from "./map/living/FigureCase";
import { Vision, type VisionHandle } from "./map/Vision";
import { LivingMap } from "./map/living/LivingMap";
import { renderTokensFromSceneTokens } from "./map/tokenProjection";
import { MapRenderer } from "./map/MapRenderer";
import { clientToMapPoint, tokenDragPatch } from "./map/pointerGeometry";
import type { MapBounds } from "./map/pointerGeometry";
import { PlayerDisplayApp, PlayerDisplaySurface } from "./player-display/PlayerDisplayApp";
import { SafeMarkdownRenderer } from "./SafeMarkdownRenderer";
import { confirmDiscardUnsavedChanges, useUnsavedChanges } from "./unsavedChanges";
import { compatibleWorkspaceScene, readWorkspaceSelection, storeWorkspaceSelection } from "./workspaceSelection";
import type { WorkspaceSelection } from "./workspaceSelection";
import { useAdvancedInterface, setAdvancedInterface } from "./interfacePreferences";
import { GmWorkflow } from "./GmWorkflow";
import { AiSettings, sessionProviderProfile } from "./AiSettings";
import { PinnedParameters } from "./ModelParameters";
import "./workflow.css";
import "./map-workflow.css";
import "./assistant-workflow.css";
import "./session-journal.css";
import type {
  Asset,
  AdventureSectionBlockType,
  AdventureSectionSummary,
  AdventureSectionSearchResult,
  AdventureDependencyCard,
  AdventureEligibilitySection,
  AdventureJitDependencyCard,
  AdventureProgressOverlay,
  AdventureSpineArtifact,
  AdventureSource,
  AssetBatchUploadResult,
  AssetKind,
  AssetVisibility,
  BuildBranchResult,
  BuildRecapResult,
  BundledMap,
  Campaign,
  CombatantDisposition,
  CombatantRecord,
  CombatEncounter,
  CombatEncounterStatus,
  CustomFieldDefinition,
  CustomFieldType,
  DisplayFitMode,
  EntityKind,
  EntityRecord,
  FogMask,
  FogOperation,
  FogPayload,
  MapRecord,
  MapRenderPayload,
  MemoryCandidate,
  Note,
  PlayerDisplayState,
  PrepContextPacketDetail,
  PrepMergedContextPacketDetail,
  PrepMergedContextSelection,
  PrepDraftBlock,
  PrepDraftPacket,
  SessionPrepDraftBlock,
  SessionPrepDraftPacket,
  SavedPrepBlock,
  SavedSessionPrepBlock,
  PlanningMarker,
  PartyLayout,
  PartyTrackerConfig,
  ProposalOption,
  ProposalSetDetail,
  ProposalSetSummary,
  PublicSafetyWarning,
  PublicSnippet,
  RuntimeState,
  Scene,
  SceneEntityRole,
  SceneStagedDisplayMode,
  SceneMap,
  SceneMapToken,
  Session,
  SessionTranscriptEvent,
  StorageArtifact,
  WidgetPatch,
  WorkspaceWidget
} from "./types";

type SaveStatus = "saved" | "saving" | "error";
type PublicSafetyCurationAck = {
  kind: "recap" | "memory";
  id: string;
  contentHash: string;
  warnings: PublicSafetyWarning[];
};
type WidgetStatusMap = Record<string, SaveStatus>;

const placeholderCopy: Record<string, string> = {
  map_display: "Unwired placeholder. Future asset, map, and player-display slices will own this.",
  notes: "Unwired placeholder. Future notes/snippets slice will connect markdown and public reveals.",
  party_tracker: "Unwired placeholder. Future entities/custom fields slice will power party cards.",
  combat_tracker: "Unwired placeholder. Future combat state slice will power initiative and turns.",
  dice_roller: "Unwired placeholder. Future local tool slice will add roll parsing and history."
};

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return `${error.message} (${error.code})`;
  if (error instanceof Error) return error.message;
  return "Unknown error";
}

function memoryCandidateWarningLabel(candidate: MemoryCandidate, warning: string): string {
  if (warning === "candidate_body_resembles_planning_marker") {
    return "Candidate wording resembles planning marker";
  }
  if (warning === "direct_evidence_quote_has_uncertainty_language") {
    const detail = candidate.normalization_warning_details.find((item) => item.code === warning);
    const phrase = typeof detail?.matchedPhrase === "string" ? detail.matchedPhrase : null;
    return phrase
      ? `Evidence quote uses uncertainty language: ${phrase}`
      : "Evidence quote uses uncertainty language";
  }
  return warning;
}

export function App() {
  const path = window.location.pathname;
  const advanced = useAdvancedInterface();
  if (path === "/player") return <PlayerDisplayApp />;
  if (advanced) {
    if (path === "/gm/floating") return <FloatingGmShell />;
    if (path === "/gm/map") return <GmMapSurface />;
    if (path === "/gm/library") return <GmLibrarySurface />;
    if (path === "/gm/adventure") return <GmAdventureSurface />;
    if (path === "/gm/actors") return <GmActorsSurface />;
    if (path === "/gm/combat") return <GmCombatSurface />;
    if (path === "/gm/scene") return <GmSceneSurface />;
    if (path === "/gm/overview") return <GmOverviewSurface />;
  }
  return <GmWorkflowSurface />;
}

function GmWorkflowSurface() {
  const state = useGmWorkspaceState();
  return <GmWorkflow state={state} panels={{
    Map: MapDisplayWidget, Notes: NotesWidget, Assets: AssetLibraryWidget,
    Actors: PartyTrackerWidget, Combat: CombatTrackerWidget, Scribe: ScribeWidget,
    Adventure: AdventureWidget, Player: PlayerDisplayWidget,
    Storage: StorageDemoWidget, Backend: BackendStatusWidget
  }} />;
}

export type GmWorkspaceState = {
  campaignsQuery: ReturnType<typeof useQuery<Campaign[]>>;
  runtimeQuery: ReturnType<typeof useQuery<RuntimeState>>;
  sessionsQuery: ReturnType<typeof useQuery<Session[]>>;
  scenesQuery: ReturnType<typeof useQuery<Scene[]>>;
  shared: SharedWidgetProps;
};

export function useGmWorkspaceState(): GmWorkspaceState {
  const advancedInterface = useAdvancedInterface();
  const campaignsQuery = useQuery({ queryKey: ["campaigns"], queryFn: api.campaigns });
  const runtimeQuery = useQuery({ queryKey: ["runtime"], queryFn: api.runtime });
  const [selection, setSelection] = useState<WorkspaceSelection>(readWorkspaceSelection);
  const selectionRef = useRef(selection);
  const { campaignId: selectedCampaignId, sessionId: selectedSessionId, sceneId: selectedSceneId } = selection;

  function updateSelection(next: WorkspaceSelection) {
    if (JSON.stringify(selectionRef.current) === JSON.stringify(next)) return;
    selectionRef.current = next;
    storeWorkspaceSelection(next);
    setSelection(next);
  }

  useEffect(() => {
    if (!campaignsQuery.data) return;
    if (selectedCampaignId && campaignsQuery.data.some((campaign) => campaign.id === selectedCampaignId)) return;
    if (runtimeQuery.data === undefined && runtimeQuery.isFetching) return;
    const campaigns = campaignsQuery.data ?? [];
    const runtimeCampaignId = runtimeQuery.data?.active_campaign_id;
    const campaignId = campaigns.some((campaign) => campaign.id === runtimeCampaignId) ? runtimeCampaignId! : campaigns[0]?.id ?? null;
    updateSelection({ campaignId, sessionId: null, sceneId: null });
  }, [campaignsQuery.data, runtimeQuery.data, runtimeQuery.isFetching, selectedCampaignId]);

  const selectedCampaign = useMemo(
    () => campaignsQuery.data?.find((campaign) => campaign.id === selectedCampaignId) ?? null,
    [campaignsQuery.data, selectedCampaignId]
  );

  const sessionsQuery = useQuery({
    queryKey: ["sessions", selectedCampaignId],
    queryFn: () => api.sessions(selectedCampaignId!),
    enabled: Boolean(selectedCampaignId)
  });

  const scenesQuery = useQuery({
    queryKey: ["scenes", selectedCampaignId],
    queryFn: () => api.scenes(selectedCampaignId!),
    enabled: Boolean(selectedCampaignId)
  });

  useEffect(() => {
    if (!sessionsQuery.data || sessionsQuery.isFetching) return;
    const runtimeSessionId = runtimeQuery.data?.active_session_id;
    const sessions = sessionsQuery.data ?? [];
    // A campaign can have several scenes before its first session. Keep
    // the selected one while the scene query checks its membership.
    if (!sessions.length && selectedSessionId === null) return;
    if (selectedSessionId && sessions.some((session) => session.id === selectedSessionId)) return;
    if (runtimeQuery.data === undefined && runtimeQuery.isFetching) return;
    if (runtimeSessionId && sessions.some((session) => session.id === runtimeSessionId)) {
      updateSelection({ ...selectionRef.current, sessionId: runtimeSessionId, sceneId: null });
      return;
    }
    const latest = [...sessions].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
    updateSelection({ ...selectionRef.current, sessionId: latest?.id ?? null, sceneId: null });
  }, [runtimeQuery.data?.active_session_id, runtimeQuery.isFetching, selectedSessionId, sessionsQuery.data, sessionsQuery.isFetching]);

  useEffect(() => {
    if (!scenesQuery.data || scenesQuery.isFetching || !sessionsQuery.data || sessionsQuery.isFetching) return;
    // Wait until the session effect has reconciled the current campaign's session.
    if (selectedSessionId !== selectionRef.current.sessionId) return;
    const runtimeSceneId = runtimeQuery.data?.active_scene_id;
    const scenes = scenesQuery.data ?? [];
    if (runtimeQuery.data === undefined && runtimeQuery.isFetching && !scenes.some((scene) => scene.id === selectedSceneId && (scene.session_id === null || scene.session_id === selectedSessionId))) return;
    const rememberedSceneId = sessionsQuery.data.find((session) => session.id === selectedSessionId)?.last_scene_id;
    const scene = compatibleWorkspaceScene(scenes, selectedSessionId, [selectedSceneId, runtimeQuery.data?.active_session_id === selectedSessionId ? runtimeSceneId : null, rememberedSceneId]);
    updateSelection({ ...selectionRef.current, sceneId: scene?.id ?? null });
  }, [runtimeQuery.data?.active_scene_id, runtimeQuery.data?.active_session_id, runtimeQuery.isFetching, scenesQuery.data, scenesQuery.isFetching, sessionsQuery.data, sessionsQuery.isFetching, selectedSceneId, selectedSessionId]);

  function setSelectedCampaignId(id: string | null) {
    if (id === selectedCampaignId || !confirmDiscardUnsavedChanges()) return;
    updateSelection({ campaignId: id, sessionId: null, sceneId: null });
  }

  function setSelectedSessionId(id: string | null) {
    if (id === selectedSessionId || !confirmDiscardUnsavedChanges()) return;
    const rememberedSceneId = sessionsQuery.data?.find((session) => session.id === id)?.last_scene_id;
    const scene = compatibleWorkspaceScene(scenesQuery.data ?? [], id, [rememberedSceneId, selectedSceneId]);
    updateSelection({ ...selectionRef.current, sessionId: id, sceneId: scene?.id ?? null });
  }

  function setSelectedSceneId(id: string | null) {
    if (id === selectedSceneId || !confirmDiscardUnsavedChanges()) return;
    const scene = scenesQuery.data?.find((item) => item.id === id);
    updateSelection({ ...selectionRef.current, sceneId: id, sessionId: scene?.session_id ?? selectedSessionId });
  }

  const shared = {
    advancedInterface,
    campaigns: campaignsQuery.data ?? [],
    sessions: sessionsQuery.data ?? [],
    scenes: scenesQuery.data ?? [],
    runtime: runtimeQuery.data,
    selectedCampaign,
    selectedCampaignId,
    workspaceReady: Boolean(selectedCampaign && sessionsQuery.data && scenesQuery.data &&
      (selectedSessionId ? sessionsQuery.data.some((session) => session.id === selectedSessionId) : sessionsQuery.data.length === 0) &&
      selectedSceneId === (compatibleWorkspaceScene(scenesQuery.data, selectedSessionId, [selectedSceneId, runtimeQuery.data?.active_session_id === selectedSessionId ? runtimeQuery.data?.active_scene_id : null, sessionsQuery.data.find((session) => session.id === selectedSessionId)?.last_scene_id])?.id ?? null)),
    selectedSessionId: sessionsQuery.data?.some((session) => session.id === selectedSessionId) ? selectedSessionId : null,
    selectedSceneId: scenesQuery.data?.some((scene) => scene.id === selectedSceneId && (scene.session_id === null || scene.session_id === selectedSessionId)) ? selectedSceneId : null,
    setSelectedCampaignId,
    setSelectedSessionId,
    setSelectedSceneId
  };

  return { campaignsQuery, runtimeQuery, sessionsQuery, scenesQuery, shared };
}

function GmTopbar({
  title,
  runtimeQuery,
  workspace,
  action
}: {
  title: string;
  runtimeQuery: ReturnType<typeof useQuery<RuntimeState>>;
  workspace: SharedWidgetProps;
  action?: ReactNode;
}) {
  const path = window.location.pathname;
  const links = [
    { href: "/gm/prep", label: "Подготовка", icon: <BookOpen size={15} /> },
    { href: "/gm/play", label: "Игра", icon: <Dices size={15} /> },
    { href: "/gm/materials", label: "Материали", icon: <FileText size={15} /> }
  ];
  const advancedLinks = [
    ["/gm/overview", "Всички инструменти"], ["/gm/floating", "Floating workspace"],
    ["/gm/scene", "Scene orchestration"], ["/gm/map", "Map tools"],
    ["/gm/library", "Library tools"], ["/gm/adventure", "Adventure tools"],
    ["/gm/actors", "Actor tools"], ["/gm/combat", "Combat tools"]
  ];
  const workingContext = `Working: ${workspace.selectedCampaign?.name ?? "No campaign"} / ${workspace.sessions.find((session) => session.id === workspace.selectedSessionId)?.title ?? "No session"} / ${workspace.scenes.find((scene) => scene.id === workspace.selectedSceneId)?.title ?? "No compatible scene"}`;
  return (
    <>
    <header className="topbar">
      <div className="topbar-title">
        <span className="brand">Myroll</span>
        <span className="muted">{title}</span>
      </div>
      <nav className="surface-nav" aria-label="GM surfaces">
        {links.map((link) => (
          <a key={link.href} className={path === link.href ? "active" : ""} href={link.href}>
            {link.icon}
            {link.label}
          </a>
        ))}
      </nav>
      <div className="topbar-actions">
        {action}
        {runtimeQuery.isError ? <span className="status-pill danger"><WifiOff size={14} />Връзката е прекъсната</span> : null}
        <details className="legacy-advanced-menu"><summary aria-label="Настройки и още">⋯</summary><div className="flow-menu">
          <label className="flow-toggle"><input type="checkbox" checked={Boolean(workspace.advancedInterface)} onChange={event => setAdvancedInterface(event.target.checked)} />Advanced interface</label>
          {advancedLinks.map(([href, label]) => <a href={href} key={href}>{label}</a>)}
        </div></details>
      </div>
    </header>
    <div className="working-context" aria-label="Working context" title={workingContext}>{workingContext}</div>
    </>
  );
}

function WorkbenchPanel({
  kind,
  title,
  children,
  className = ""
}: {
  kind: string;
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`workbench-panel ${className}`} data-widget-kind={kind}>
      <div className="workbench-panel-title">
        <span>{title}</span>
      </div>
      <div className="workbench-panel-content">{children}</div>
    </section>
  );
}

function SurfaceUnavailable({ error }: { error: unknown }) {
  return (
    <div className="degraded">
      <WifiOff size={24} />
      <div>
        <strong>Workspace data unavailable</strong>
        <p>{errorMessage(error)}</p>
      </div>
    </div>
  );
}

function GmOverviewSurface() {
  const state = useGmWorkspaceState();
  const { shared, runtimeQuery, campaignsQuery } = state;
  const selectedScene = shared.scenes.find((scene) => scene.id === shared.selectedSceneId) ?? null;
  return (
    <div className="gm-shell gm-workbench-shell">
      <GmTopbar title="GM Overview" runtimeQuery={runtimeQuery} workspace={shared} />
      {campaignsQuery.isError ? <SurfaceUnavailable error={campaignsQuery.error} /> : null}
      <main className="gm-overview-grid">
        <aside className="gm-left-rail">
          <WorkbenchPanel kind="campaigns" title="Campaigns">
            <CampaignsWidget {...shared} />
          </WorkbenchPanel>
          <WorkbenchPanel kind="sessions" title="Sessions">
            <SessionsWidget {...shared} />
          </WorkbenchPanel>
          <WorkbenchPanel kind="scenes" title="Scenes">
            <ScenesWidget {...shared} />
          </WorkbenchPanel>
        </aside>
        <section className="gm-center-stage">
          <div className="hero-workbench-card">
            <span className="player-kicker">Working scene</span>
            <h1>{selectedScene?.title ?? "No scene selected"}</h1>
            <p>{selectedScene?.summary ?? "Choose or create a scene, then open a focused workbench for map, notes, actors, or combat."}</p>
            <div className="surface-launch-grid">
              <a href="/gm/map">
                <Map size={18} />
                <span>Open Map Workbench</span>
              </a>
              <a href="/gm/library">
                <FileText size={18} />
                <span>Open Library</span>
              </a>
              <a href="/gm/adventure">
                <BookOpen size={18} />
                <span>Open Adventure</span>
              </a>
              <a href="/gm/actors">
                <Users size={18} />
                <span>Open Actors</span>
              </a>
              <a href="/gm/combat">
                <Swords size={18} />
                <span>Open Combat</span>
              </a>
            </div>
          </div>
          <WorkbenchPanel kind="scene_context" title="Scene Context" className="scene-overview-panel">
            <SceneContextWidget {...shared} />
          </WorkbenchPanel>
        </section>
        <aside className="gm-right-rail">
          <WorkbenchPanel kind="scribe" title="Scribe">
            <ScribeWidget {...shared} />
          </WorkbenchPanel>
          <WorkbenchPanel kind="runtime" title="Runtime">
            <RuntimeWidget {...shared} />
          </WorkbenchPanel>
          <WorkbenchPanel kind="player_display" title="Player Display">
            <PlayerDisplayWidget />
          </WorkbenchPanel>
          <WorkbenchPanel kind="storage_demo" title="Storage / Demo">
            <StorageDemoWidget />
          </WorkbenchPanel>
          <WorkbenchPanel kind="backend_status" title="Backend Status">
            <BackendStatusWidget />
          </WorkbenchPanel>
        </aside>
      </main>
    </div>
  );
}

function GmMapSurface() {
  const { shared, runtimeQuery } = useGmWorkspaceState();
  return (
    <div className="gm-shell gm-workbench-shell">
      <GmTopbar title="Map Workbench" runtimeQuery={runtimeQuery} workspace={shared} />
      <main className="gm-map-surface">
        <section className="map-focus-panel" data-widget-kind="map_display">
          <div className="workbench-panel-title">
            <span>Map Display</span>
            <span className="muted">full surface</span>
          </div>
          <MapDisplayWidget {...shared} />
        </section>
        <aside className="map-inspector-rail">
          <WorkbenchPanel kind="player_display" title="Player Display">
            <PlayerDisplayWidget />
          </WorkbenchPanel>
          <WorkbenchPanel kind="scene_context" title="Scene Context">
            <SceneContextWidget {...shared} />
          </WorkbenchPanel>
        </aside>
      </main>
    </div>
  );
}

function GmLibrarySurface() {
  const { shared, runtimeQuery } = useGmWorkspaceState();
  return (
    <div className="gm-shell gm-workbench-shell">
      <GmTopbar title="Library" runtimeQuery={runtimeQuery} workspace={shared} />
      <main className="two-column-surface">
        <WorkbenchPanel kind="asset_library" title="Asset Library">
          <AssetLibraryWidget {...shared} />
        </WorkbenchPanel>
        <WorkbenchPanel kind="notes" title="Notes / Public Snippets">
          <NotesWidget {...shared} />
        </WorkbenchPanel>
      </main>
    </div>
  );
}

function GmAdventureSurface() {
  const { shared, runtimeQuery } = useGmWorkspaceState();
  return (
    <div className="gm-shell gm-workbench-shell">
      <GmTopbar title="Adventure Source" runtimeQuery={runtimeQuery} workspace={shared} />
      <main className="single-surface">
        <WorkbenchPanel kind="adventure" title="Adventure Source">
          <AdventureWidget {...shared} />
        </WorkbenchPanel>
      </main>
    </div>
  );
}

function GmActorsSurface() {
  const { shared, runtimeQuery } = useGmWorkspaceState();
  return (
    <div className="gm-shell gm-workbench-shell">
      <GmTopbar title="Actors" runtimeQuery={runtimeQuery} workspace={shared} />
      <main className="single-surface">
        <WorkbenchPanel kind="party_tracker" title="Party Tracker">
          <PartyTrackerWidget {...shared} />
        </WorkbenchPanel>
      </main>
    </div>
  );
}

function GmCombatSurface() {
  const { shared, runtimeQuery } = useGmWorkspaceState();
  return (
    <div className="gm-shell gm-workbench-shell">
      <GmTopbar title="Combat" runtimeQuery={runtimeQuery} workspace={shared} />
      <main className="single-surface">
        <WorkbenchPanel kind="combat_tracker" title="Combat Tracker">
          <CombatTrackerWidget {...shared} />
        </WorkbenchPanel>
      </main>
    </div>
  );
}

function GmSceneSurface() {
  const { shared, runtimeQuery } = useGmWorkspaceState();
  return (
    <div className="gm-shell gm-workbench-shell">
      <GmTopbar title="Scene Orchestration" runtimeQuery={runtimeQuery} workspace={shared} />
      <main className="two-column-surface scene-surface">
        <WorkbenchPanel kind="scene_context" title="Scene Context">
          <SceneContextWidget {...shared} />
        </WorkbenchPanel>
        <div className="stacked-panels">
          <WorkbenchPanel kind="runtime" title="Runtime">
            <RuntimeWidget {...shared} />
          </WorkbenchPanel>
          <WorkbenchPanel kind="player_display" title="Player Display">
            <PlayerDisplayWidget />
          </WorkbenchPanel>
        </div>
      </main>
    </div>
  );
}

function FloatingGmShell() {
  const queryClient = useQueryClient();
  const { shared, runtimeQuery } = useGmWorkspaceState();
  const widgetsQuery = useQuery({ queryKey: ["workspace-widgets"], queryFn: api.workspaceWidgets });
  const [localWidgets, setLocalWidgets] = useState<WorkspaceWidget[]>([]);
  const [saveStatus, setSaveStatus] = useState<WidgetStatusMap>({});

  useEffect(() => {
    if (widgetsQuery.data?.widgets) setLocalWidgets(widgetsQuery.data.widgets);
  }, [widgetsQuery.data]);

  const patchWidgetMutation = useMutation({
    mutationFn: ({ id, patch }: { id: string; patch: WidgetPatch }) => api.patchWorkspaceWidget(id, patch),
    onSuccess: (updated) => {
      setLocalWidgets((widgets) => widgets.map((widget) => (widget.id === updated.id ? updated : widget)));
      setSaveStatus((statuses) => ({ ...statuses, [updated.id]: "saved" }));
      void queryClient.invalidateQueries({ queryKey: ["workspace-widgets"] });
    },
    onError: (_error, variables) => {
      setSaveStatus((statuses) => ({ ...statuses, [variables.id]: "error" }));
    }
  });

  const resetWidgetsMutation = useMutation({
    mutationFn: api.resetWorkspaceWidgets,
    onSuccess: (data) => {
      setLocalWidgets(data.widgets);
      setSaveStatus({});
      void queryClient.invalidateQueries({ queryKey: ["workspace-widgets"] });
    }
  });

  function updateLocalWidget(id: string, patch: WidgetPatch) {
    setLocalWidgets((widgets) => applyWidgetPatch(widgets, id, patch));
  }

  function persistWidget(id: string, patch: WidgetPatch) {
    setSaveStatus((statuses) => ({ ...statuses, [id]: "saving" }));
    patchWidgetMutation.mutate({ id, patch });
  }

  return (
    <div className="gm-shell">
      <GmTopbar
        title="Floating Workspace"
        runtimeQuery={runtimeQuery}
        workspace={shared}
        action={
          <button className="icon-text" onClick={() => resetWidgetsMutation.mutate()} title="Reset workspace layout">
            <RotateCcw size={16} /> Reset layout
          </button>
        }
      />

      {widgetsQuery.isError ? (
        <div className="degraded">
          <WifiOff size={24} />
          <div>
            <strong>Workspace layout unavailable</strong>
            <p>{errorMessage(widgetsQuery.error)}</p>
          </div>
        </div>
      ) : null}

      <main className="workspace-canvas" aria-label="GM workspace canvas">
        {(localWidgets.length > 0 ? localWidgets : fallbackWidgets()).map((widget) => (
          <Rnd
            key={widget.id}
            bounds="parent"
            minWidth={220}
            minHeight={160}
            position={{ x: widget.x, y: widget.y }}
            size={{ width: widget.width, height: widget.height }}
            style={{ zIndex: widget.z_index }}
            dragHandleClassName="widget-titlebar"
            disableDragging={widget.locked}
            enableResizing={!widget.locked}
            onDrag={(_event, data) => updateLocalWidget(widget.id, { x: data.x, y: data.y })}
            onDragStop={(_event, data) => persistWidget(widget.id, { x: data.x, y: data.y })}
            onResize={(_event, _direction, ref, _delta, position) =>
              updateLocalWidget(widget.id, {
                width: Number.parseInt(ref.style.width, 10),
                height: Number.parseInt(ref.style.height, 10),
                x: position.x,
                y: position.y
              })
            }
            onResizeStop={(_event, _direction, ref, _delta, position) =>
              persistWidget(widget.id, {
                width: Number.parseInt(ref.style.width, 10),
                height: Number.parseInt(ref.style.height, 10),
                x: position.x,
                y: position.y
              })
            }
          >
            <WidgetFrame widget={widget} saveStatus={saveStatus[widget.id] ?? "saved"}>
              <WidgetBody widget={widget} shared={shared} />
            </WidgetFrame>
          </Rnd>
        ))}
      </main>
    </div>
  );
}

export function applyWidgetPatch(widgets: WorkspaceWidget[], id: string, patch: WidgetPatch): WorkspaceWidget[] {
  return widgets.map((widget) => (widget.id === id ? { ...widget, ...patch } : widget));
}

export function WidgetFrame({
  widget,
  saveStatus,
  children
}: {
  widget: WorkspaceWidget;
  saveStatus: SaveStatus;
  children: ReactNode;
}) {
  return (
    <section className="widget" data-widget-kind={widget.kind}>
      <div className="widget-titlebar">
        <span>{widget.title}</span>
        {saveStatus === "saving" ? <span className="save-indicator">Saving</span> : null}
        {saveStatus === "error" ? <span className="save-indicator error">Unsaved</span> : null}
      </div>
      <div className="widget-content">{children}</div>
    </section>
  );
}

export type SharedWidgetProps = {
  advancedInterface?: boolean;
  scribeMode?: "live" | "review" | "settings";
  campaigns: Campaign[];
  sessions: Session[];
  scenes: Scene[];
  runtime?: RuntimeState;
  selectedCampaign: Campaign | null;
  selectedCampaignId: string | null;
  workspaceReady?: boolean;
  selectedSessionId: string | null;
  selectedSceneId: string | null;
  setSelectedCampaignId: (id: string | null) => void;
  setSelectedSessionId: (id: string | null) => void;
  setSelectedSceneId: (id: string | null) => void;
};

function WidgetBody({ widget, shared }: { widget: WorkspaceWidget; shared: SharedWidgetProps }) {
  if (widget.kind === "map_display") return <MapDisplayWidget {...shared} />;
  if (widget.kind === "notes") return <NotesWidget {...shared} />;
  if (widget.kind === "party_tracker") return <PartyTrackerWidget {...shared} />;
  if (widget.kind === "combat_tracker") return <CombatTrackerWidget {...shared} />;
  if (widget.kind === "scene_context") return <SceneContextWidget {...shared} />;
  if (widget.kind === "scribe") return <ScribeWidget {...shared} />;
  if (widget.config.placeholder) return <PlaceholderWidget kind={widget.kind} />;
  switch (widget.kind) {
    case "backend_status":
      return <BackendStatusWidget />;
    case "campaigns":
      return <CampaignsWidget {...shared} />;
    case "sessions":
      return <SessionsWidget {...shared} />;
    case "scenes":
      return <ScenesWidget {...shared} />;
    case "runtime":
      return <RuntimeWidget {...shared} />;
    case "player_display":
      return <PlayerDisplayWidget />;
    case "asset_library":
      return <AssetLibraryWidget {...shared} />;
    case "storage_demo":
      return <StorageDemoWidget />;
    default:
      return <PlaceholderWidget kind={widget.kind} />;
  }
}

export function BackendStatusWidget() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 10_000, retry: false });
  const meta = useQuery({ queryKey: ["meta"], queryFn: api.meta, retry: false });
  if (health.isError || meta.isError) {
    return (
      <div className="empty-state danger">
        <WifiOff size={22} />
        <strong>Backend unavailable</strong>
        <span>{errorMessage(health.error ?? meta.error)}</span>
      </div>
    );
  }
  return (
    <div className="status-grid">
      <InfoRow label="App" value={meta.data?.app ?? "myroll"} />
      <InfoRow label="Backend" value={health.data?.status ?? "checking"} />
      <InfoRow label="DB" value={health.data?.db ?? "checking"} />
      <InfoRow label="Schema" value={meta.data?.schema_version ?? "unknown"} />
      <InfoRow label="Seed" value={meta.data?.seed_version ?? "unknown"} />
      <InfoRow label="Path" value={meta.data?.db_path ?? "-"} />
    </div>
  );
}

function formatBytes(value: number | undefined): string {
  if (value === undefined) return "-";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KiB`;
  if (value < 1024 * 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MiB`;
  return `${(value / 1024 / 1024 / 1024).toFixed(1)} GiB`;
}

function artifactLabel(artifact: StorageArtifact | null | undefined): string {
  if (!artifact) return "none";
  return `${artifact.archive_name} (${formatBytes(artifact.byte_size)})`;
}

export function StorageDemoWidget() {
  const advanced = useAdvancedInterface();
  const queryClient = useQueryClient();
  const statusQuery = useQuery({ queryKey: ["storage-status"], queryFn: api.storageStatus, refetchInterval: 15_000, retry: false });
  const backupMutation = useMutation({
    mutationFn: api.createStorageBackup,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["storage-status"] });
    }
  });
  const exportMutation = useMutation({
    mutationFn: () => api.createStorageExport(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["storage-status"] });
    }
  });

  if (statusQuery.isError) {
    return (
      <div className="empty-state danger">
        <WifiOff size={22} />
        <strong>Storage status unavailable</strong>
        <span>{errorMessage(statusQuery.error)}</span>
      </div>
    );
  }

  const latestExport = exportMutation.data ?? statusQuery.data?.latest_export ?? null;
  return (
    <div className="storage-widget">
      <div className="status-grid">
        {advanced ? <>
        <InfoRow label="Profile" value={statusQuery.data?.profile ?? "checking"} />
        <InfoRow label="DB" value={`${formatBytes(statusQuery.data?.db_size_bytes)} · ${statusQuery.data?.db_path ?? "-"}`} />
        <InfoRow label="Assets" value={`${formatBytes(statusQuery.data?.asset_size_bytes)} · ${statusQuery.data?.asset_dir ?? "-"}`} />
        <InfoRow label="Private map" value={statusQuery.data?.private_demo_name_map_active ? "active" : "inactive"} />
        </> : null}
        <InfoRow label="Backup" value={artifactLabel(statusQuery.data?.latest_backup)} />
        <InfoRow label="Export" value={artifactLabel(latestExport)} />
      </div>
      <div className="storage-actions">
        <button onClick={() => backupMutation.mutate()} disabled={backupMutation.isPending}>
          <CheckCircle2 size={15} /> Backup DB
        </button>
        <button onClick={() => exportMutation.mutate()} disabled={exportMutation.isPending}>
          <FileText size={15} /> Export
        </button>
        <button
          disabled={!latestExport?.download_url}
          onClick={() => {
            if (latestExport?.download_url) window.open(latestExport.download_url, "_blank", "noopener,noreferrer");
          }}
        >
          <Download size={15} /> Download
        </button>
      </div>
      {backupMutation.isError ? <ErrorLine error={backupMutation.error} /> : null}
      {exportMutation.isError ? <ErrorLine error={exportMutation.error} /> : null}
      {exportMutation.data ? <p className="muted-block">Created export: {exportMutation.data.archive_name}</p> : null}
    </div>
  );
}

function CampaignsWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const mutation = useMutation({
    mutationFn: ({ name }: { name: string; startedCampaignId: string | null }) => api.createCampaign({ name, description: "" }),
    onSuccess: (campaign, variables) => {
      setName((current) => current === variables.name ? "" : current);
      queryClient.setQueryData<Campaign[]>(["campaigns"], (items = []) => [...items.filter((item) => item.id !== campaign.id), campaign]);
      if (props.selectedCampaignId === variables.startedCampaignId) props.setSelectedCampaignId(campaign.id);
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    }
  });
  return (
    <div className="stack">
      <form
        className="inline-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim()) mutation.mutate({ name, startedCampaignId: props.selectedCampaignId });
        }}
      >
        <input value={name} onChange={(event) => setName(event.target.value)} placeholder="New campaign" />
        <button type="submit" disabled={mutation.isPending}>Create</button>
      </form>
      <EntityList
        items={props.campaigns}
        activeId={props.runtime?.active_campaign_id}
        selectedId={props.selectedCampaignId}
        label={(campaign) => campaign.name}
        onSelect={(campaign) => props.setSelectedCampaignId(campaign.id)}
      />
      {mutation.isError ? <ErrorLine error={mutation.error} /> : null}
    </div>
  );
}

function SessionsWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const mutation = useMutation({
    mutationFn: ({ campaignId, title }: { campaignId: string; title: string }) => api.createSession(campaignId, { title }),
    onSuccess: (session, variables) => {
      setTitle((current) => current === variables.title ? "" : current);
      queryClient.setQueryData<Session[]>(["sessions", variables.campaignId], (items = []) => [...items.filter((item) => item.id !== session.id), session]);
      if (props.selectedCampaignId === variables.campaignId) props.setSelectedSessionId(session.id);
      void queryClient.invalidateQueries({ queryKey: ["sessions", variables.campaignId] });
    }
  });
  if (!props.selectedCampaignId) return <EmptyText text="Select a campaign to manage sessions." />;
  return (
    <div className="stack">
      <form
        className="inline-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (title.trim()) mutation.mutate({ campaignId: props.selectedCampaignId!, title });
        }}
      >
        <input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="New session" />
        <button type="submit" disabled={mutation.isPending}>Create</button>
      </form>
      <EntityList
        items={props.sessions}
        activeId={props.runtime?.active_session_id}
        selectedId={props.selectedSessionId}
        label={(session) => session.title}
        onSelect={(session) => props.setSelectedSessionId(session.id)}
      />
      {mutation.isError ? <ErrorLine error={mutation.error} /> : null}
    </div>
  );
}

function ScenesWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const mutation = useMutation({
    mutationFn: ({ campaignId, title, sessionId }: { campaignId: string; title: string; sessionId: string | null }) =>
      api.createScene(campaignId, {
        title,
        summary: "",
        session_id: sessionId
      }),
    onSuccess: (scene, variables) => {
      setTitle((current) => current === variables.title ? "" : current);
      queryClient.setQueryData<Scene[]>(["scenes", variables.campaignId], (items = []) => [...items.filter((item) => item.id !== scene.id), scene]);
      if (props.selectedCampaignId === variables.campaignId && props.selectedSessionId === variables.sessionId) props.setSelectedSceneId(scene.id);
      void queryClient.invalidateQueries({ queryKey: ["scenes", variables.campaignId] });
    }
  });
  if (!props.selectedCampaignId) return <EmptyText text="Select a campaign to manage scenes." />;
  return (
    <div className="stack">
      <form
        className="inline-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (title.trim()) mutation.mutate({ campaignId: props.selectedCampaignId!, title, sessionId: props.selectedSessionId });
        }}
      >
        <input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="New scene" />
        <button type="submit" disabled={mutation.isPending}>Create</button>
      </form>
      <EntityList
        items={props.scenes}
        activeId={props.runtime?.active_scene_id}
        selectedId={props.selectedSceneId}
        label={(scene) => scene.title}
        onSelect={(scene) => props.setSelectedSceneId(scene.id)}
      />
      {mutation.isError ? <ErrorLine error={mutation.error} /> : null}
    </div>
  );
}

function RuntimeWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const activateCampaign = useMutation({
    mutationFn: (id: string) => api.activateCampaign(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["runtime"] })
  });
  const activateSession = useMutation({
    mutationFn: (id: string) => api.activateSession(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["runtime"] })
  });
  const activateScene = useMutation({
    mutationFn: (id: string) => api.activateScene(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["runtime"] })
  });
  const clearRuntime = useMutation({
    mutationFn: api.clearRuntime,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["runtime"] })
  });
  const selectedScene = props.scenes.find((scene) => scene.id === props.selectedSceneId) ?? null;
  return (
    <div className="stack">
      <div className="status-grid">
        <InfoRow label="Campaign" value={props.runtime?.active_campaign_name ?? "None"} />
        <InfoRow label="Session" value={props.runtime?.active_session_title ?? "None"} />
        <InfoRow label="Scene" value={props.runtime?.active_scene_title ?? "None"} />
      </div>
      <div className="button-grid">
        <button disabled={!props.selectedCampaignId} onClick={() => activateCampaign.mutate(props.selectedCampaignId!)}>
          Activate campaign
        </button>
        <button disabled={!props.selectedSessionId} onClick={() => activateSession.mutate(props.selectedSessionId!)}>
          Activate session
        </button>
        <button disabled={!selectedScene} onClick={() => selectedScene && activateScene.mutate(selectedScene.id)}>
          Activate scene
        </button>
        <button onClick={() => clearRuntime.mutate()}>Clear</button>
      </div>
      {[activateCampaign, activateSession, activateScene, clearRuntime].some((mutation) => mutation.isError) ? (
        <ErrorLine error={[activateCampaign, activateSession, activateScene, clearRuntime].find((m) => m.error)?.error} />
      ) : null}
    </div>
  );
}

function sourceRefLabel(ref: Record<string, unknown>): string {
  return `${String(ref.kind ?? "source")}:${String(ref.id ?? "").slice(0, 8)} · ${String(ref.lane ?? "lane")}`;
}

function sourceRefKey(ref: Record<string, unknown>): string {
  return `${String(ref.kind ?? "source")}:${String(ref.id ?? "")}`;
}

function proposalOptionLabel(status: ProposalOption["status"]): string {
  if (status === "selected") return "Selected";
  if (status === "rejected") return "Rejected by GM";
  if (status === "saved_for_later") return "Saved for later";
  if (status === "superseded") return "Not chosen in this pass";
  if (status === "canonized") return "Canonized via memory";
  return "Proposed";
}

function proposalWarningLabel(warning: Record<string, unknown>): string {
  const code = String(warning.code ?? "");
  if (code === "requested_slot_may_not_match") {
    const slot = typeof warning.slot === "number" ? warning.slot : String(warning.slot ?? "?");
    return `Requested option ${slot} may not match the GM instruction. Review before adopting.`;
  }
  if (code === "degraded_option_count") return "Degraded output: fewer than three valid options.";
  if (code === "malformed_option_discarded") return "Malformed option discarded during normalization.";
  return code || "Proposal normalization warning";
}

export function ScribeWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  // Provider profiles are global. Keep this editor outside the scoped Scribe instance.
  // undefined selects the initial profile; null explicitly means create a new one.
  const [providerId, setProviderId] = useState<string | null | undefined>(undefined);
  const [providerLabel, setProviderLabel] = useState("Local model");
  const [providerVendor, setProviderVendor] = useState<"openai" | "ollama" | "lmstudio" | "kobold" | "openrouter" | "custom">("custom");
  const [providerTransport, setProviderTransport] = useState<"chat_completions" | "openai_responses" | "codex">("chat_completions");
  const [providerBaseUrl, setProviderBaseUrl] = useState("http://127.0.0.1:11434/v1");
  const [providerModelId, setProviderModelId] = useState("llama3");
  const [providerKeySource, setProviderKeySource] = useState<"none" | "env">("none");
  const [providerKeyRef, setProviderKeyRef] = useState("MYROLL_LLM_API_KEY");
  const providersQuery = useQuery({ queryKey: ["llm-provider-profiles"], queryFn: api.llmProviderProfiles });
  const providers = providersQuery.data?.profiles ?? [];
  const selectedProvider = providerId === undefined ? providers[0] ?? null : providers.find((profile) => profile.id === providerId) ?? null;
  const providerDirty = selectedProvider ? (
    providerLabel !== selectedProvider.label || providerVendor !== selectedProvider.vendor ||
    providerTransport !== (selectedProvider.transport ?? "chat_completions") ||
    providerBaseUrl !== selectedProvider.base_url || providerModelId !== selectedProvider.model_id ||
    providerKeySource !== selectedProvider.key_source.type ||
    (providerKeySource === "env" && providerKeyRef !== (selectedProvider.key_source.ref ?? "MYROLL_LLM_API_KEY"))
  ) : (
    providerLabel !== "Local model" || providerVendor !== "custom" || providerTransport !== "chat_completions" || providerBaseUrl !== "http://127.0.0.1:11434/v1" ||
    providerModelId !== "llama3" || providerKeySource !== "none"
  );
  const providerSaveStatus = useUnsavedChanges(providerDirty, "Scribe provider");
  const providerSubmission = {
    targetId: selectedProvider?.id ?? null,
    fingerprint: JSON.stringify([providerLabel, providerVendor, providerTransport, providerBaseUrl, providerModelId, providerKeySource, providerKeyRef]),
    payload: {
      label: providerLabel, vendor: providerVendor, transport: providerTransport, base_url: providerBaseUrl, model_id: providerModelId,
      key_source: { type: providerKeySource, ref: providerKeySource === "env" ? providerKeyRef : null }
    }
  };
  const latestProviderDraft = useRef(providerSubmission);
  latestProviderDraft.current = providerSubmission;

  function loadProviderDraft(profile: NonNullable<typeof selectedProvider>) {
    setProviderId(profile.id);
    setProviderLabel(profile.label);
    setProviderVendor(profile.vendor);
    setProviderTransport(profile.transport ?? "chat_completions");
    setProviderBaseUrl(profile.base_url);
    setProviderModelId(profile.model_id);
    setProviderKeySource(profile.key_source.type);
    setProviderKeyRef(profile.key_source.ref ?? "MYROLL_LLM_API_KEY");
  }

  useEffect(() => {
    if (!selectedProvider) {
      if (providersQuery.data && providerId === undefined) setProviderId(null);
      return;
    }
    loadProviderDraft(selectedProvider);
  }, [selectedProvider?.id]);

  const saveProvider = useMutation({
    mutationFn: (submitted: typeof providerSubmission) => submitted.targetId
      ? api.patchLlmProviderProfile(submitted.targetId, submitted.payload)
      : api.createLlmProviderProfile(submitted.payload),
    onSuccess: (profile, submitted) => {
      queryClient.setQueryData<Awaited<ReturnType<typeof api.llmProviderProfiles>>>(["llm-provider-profiles"], (previous) => ({
        profiles: [...(previous?.profiles ?? []).filter((item) => item.id !== profile.id), profile],
        updated_at: profile.updated_at
      }));
      const current = latestProviderDraft.current;
      if (current.targetId === submitted.targetId && current.fingerprint === submitted.fingerprint) loadProviderDraft(profile);
      void queryClient.invalidateQueries({ queryKey: ["llm-provider-profiles"] });
    }
  });
  const testProvider = useMutation({
    mutationFn: () => api.testLlmProviderProfile(selectedProvider!.id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["llm-provider-profiles"] })
  });
  const providerPanel = (
    <details className="scribe-details" open={props.scribeMode === "settings" ? true : undefined}>
      <summary>{props.scribeMode === "settings" ? "AI доставчик" : "Provider"}</summary>
      <div className="scribe-provider-grid">
        <label>
          <span>Profile</span>
          <select value={selectedProvider?.id ?? ""} onChange={(event) => {
            if (providerDirty && !confirmDiscardUnsavedChanges()) return;
            setProviderId(event.target.value || null);
            if (!event.target.value) {
              setProviderLabel("Local model");
              setProviderVendor("custom");
              setProviderTransport("chat_completions");
              setProviderBaseUrl("http://127.0.0.1:11434/v1");
              setProviderModelId("llama3");
              setProviderKeySource("none");
              setProviderKeyRef("MYROLL_LLM_API_KEY");
            }
          }} aria-label="LLM provider profile">
            <option value="">New provider</option>
            {providers.map((profile) => <option key={profile.id} value={profile.id}>{profile.label} · {profile.conformance_level}</option>)}
          </select>
        </label>
        <label><span>Label</span><input value={providerLabel} onChange={(event) => setProviderLabel(event.target.value)} /></label>
        <label>
          <span>Vendor</span>
          <select value={providerVendor} onChange={(event) => setProviderVendor(event.target.value as typeof providerVendor)}>
            {["custom", "openai", "ollama", "lmstudio", "kobold", "openrouter"].map((vendor) => <option key={vendor} value={vendor}>{vendor}</option>)}
          </select>
        </label>
        <label><span>Base URL</span><input value={providerBaseUrl} onChange={(event) => setProviderBaseUrl(event.target.value)} /></label>
        <label><span>Transport</span><select value={providerTransport} onChange={(event) => setProviderTransport(event.target.value as typeof providerTransport)} aria-label="Provider transport"><option value="chat_completions">OpenAI-compatible Chat Completions</option><option value="openai_responses">OpenAI Responses API</option><option value="codex">Codex subscription</option></select></label>
        <label><span>Model</span><input value={providerModelId} onChange={(event) => setProviderModelId(event.target.value)} /></label>
        <label>
          <span>Key source</span>
          <select value={providerKeySource} onChange={(event) => setProviderKeySource(event.target.value as "none" | "env")}>
            <option value="none">none</option><option value="env">env</option>
          </select>
        </label>
        {providerKeySource === "env" ? <label><span>Env var</span><input value={providerKeyRef} onChange={(event) => setProviderKeyRef(event.target.value)} /></label> : null}
      </div>
      <div className="token-actions">
        <button onClick={() => {
          if (!selectedProvider) setProviderId(null);
          saveProvider.mutate(providerSubmission);
        }} disabled={!providerLabel.trim() || !providerBaseUrl.trim() || !providerModelId.trim() || saveProvider.isPending}>Save provider</button>
        <button onClick={() => selectedProvider && testProvider.mutate()} disabled={!selectedProvider || testProvider.isPending}>Test provider</button>
      </div>
      <p className="muted">Provider test sends a real request. API keys stay in the backend and are never returned to the browser.</p>
      <p className="muted" role="status">{providerSaveStatus}</p>
      {testProvider.data ? <p className="muted-block">{testProvider.data.message}</p> : null}
      {providersQuery.error || saveProvider.error || testProvider.error ? <ErrorLine error={providersQuery.error ?? saveProvider.error ?? testProvider.error} /> : null}
    </details>
  );

  // Old mutations may finish, but their callbacks belong to the unmounted scope.
  // No correction, reviewed package, draft, or safety acknowledgment can move to the new workspace.
  const session = props.sessions.find(item => item.id === props.selectedSessionId) ?? null;
  const scopeProvider = session?.ai_provider ? sessionProviderProfile(session.ai_provider) : props.advancedInterface ? selectedProvider : null;
  if (props.scribeMode === "settings") return <div className="scribe-widget"><AiSettings session={session} />{props.advancedInterface ? <details><summary>Разширени профили</summary>{providerPanel}</details> : null}</div>;
  if (props.workspaceReady === false && props.selectedCampaignId) return <p role="status">Loading Scribe working context…</p>;
  return <ScribeScopeWidget key={JSON.stringify([props.selectedCampaignId, props.selectedSessionId, props.selectedSceneId])} {...props} selectedProvider={scopeProvider} providerPanel={providerPanel} />;
}

function ScribeScopeWidget(props: SharedWidgetProps & {
  selectedProvider: Awaited<ReturnType<typeof api.llmProviderProfiles>>["profiles"][number] | null;
  providerPanel: ReactNode;
}) {
  const queryClient = useQueryClient();
  const selectedProvider = props.selectedProvider;
  const advanced = props.advancedInterface === true;
  const [recapOpen, setRecapOpen] = useState(false);
  const [playerTextOpen, setPlayerTextOpen] = useState(false);
  const recapVisible = advanced || (props.scribeMode === "review" && recapOpen);
  const playerTextVisible = advanced || (props.scribeMode === "review" && playerTextOpen);
  const [captureBody, setCaptureBody] = useState("");
  const [correctionTarget, setCorrectionTarget] = useState<SessionTranscriptEvent | null>(null);
  const [correctionBody, setCorrectionBody] = useState("");
  const latestCorrection = useRef({ targetId: correctionTarget?.id, body: correctionBody });
  latestCorrection.current = { targetId: correctionTarget?.id, body: correctionBody };
  const [gmInstruction, setGmInstruction] = useState("");
  const [recapVerifierEnabled, setRecapVerifierEnabled] = useState(false);
  const [contextPackage, setContextPackage] = useState<null | Awaited<ReturnType<typeof api.createContextPreview>>>(null);
  const [recapDraft, setRecapDraft] = useState<BuildRecapResult | null>(null);
  const [recapSourceRefs, setRecapSourceRefs] = useState<Array<Record<string, unknown>>>([]);
  const [recapTitle, setRecapTitle] = useState("");
  const [recapBody, setRecapBody] = useState("");
  const [recallQuery, setRecallQuery] = useState("");
  const [recallMode, setRecallMode] = useState("canon");
  const [aliasText, setAliasText] = useState("");
  const [inspectionOpen, setInspectionOpen] = useState(false);
  const [branchScope, setBranchScope] = useState<"campaign" | "session" | "scene">("scene");
  const [branchInstruction, setBranchInstruction] = useState("");
  const [branchContextPackage, setBranchContextPackage] = useState<null | Awaited<ReturnType<typeof api.createContextPreview>>>(null);
  const [branchDraft, setBranchDraft] = useState<BuildBranchResult | null>(null);
  const [selectedProposalSetId, setSelectedProposalSetId] = useState<string | null>(null);
  const [adoptOption, setAdoptOption] = useState<ProposalOption | null>(null);
  const [markerTitle, setMarkerTitle] = useState("");
  const [markerText, setMarkerText] = useState("");
  const [markerConfirmWarnings, setMarkerConfirmWarnings] = useState(false);
  const [linkedCandidateConfirmId, setLinkedCandidateConfirmId] = useState<string | null>(null);
  const [playerSafeInstruction, setPlayerSafeInstruction] = useState("");
  const [includeUnshownPublicSnippets, setIncludeUnshownPublicSnippets] = useState(false);
  const [excludedPublicSafeRefs, setExcludedPublicSafeRefs] = useState<string[]>([]);
  const [playerSafeContextPackage, setPlayerSafeContextPackage] = useState<null | Awaited<ReturnType<typeof api.createContextPreview>>>(null);
  const [playerSafeDraft, setPlayerSafeDraft] = useState<Awaited<ReturnType<typeof api.buildPlayerSafeRecap>> | null>(null);
  const [playerSafeTitle, setPlayerSafeTitle] = useState("");
  const [playerSafeBody, setPlayerSafeBody] = useState("");
  const [playerSafeSourceDraftHash, setPlayerSafeSourceDraftHash] = useState<string | null>(null);
  const [publicSafetyScan, setPublicSafetyScan] = useState<Awaited<ReturnType<typeof api.scanPublicSafetyWarnings>> | null>(null);
  const [publicSafetyAckHash, setPublicSafetyAckHash] = useState<string | null>(null);
  const [publicSafetyCurationAck, setPublicSafetyCurationAck] = useState<PublicSafetyCurationAck | null>(null);

  const transcriptQuery = useQuery({
    queryKey: ["scribe-transcript", props.selectedCampaignId, props.selectedSessionId],
    queryFn: () => api.transcriptEvents(props.selectedCampaignId!, props.selectedSessionId),
    enabled: Boolean(props.selectedCampaignId && props.selectedSessionId)
  });
  const candidatesQuery = useQuery({
    queryKey: ["memory-candidates", props.selectedCampaignId],
    queryFn: () => api.memoryCandidates(props.selectedCampaignId!),
    enabled: Boolean(advanced && props.selectedCampaignId)
  });
  const aliasesQuery = useQuery({
    queryKey: ["entity-aliases", props.selectedCampaignId],
    queryFn: () => api.entityAliases(props.selectedCampaignId!),
    enabled: Boolean(advanced && props.selectedCampaignId)
  });
  const proposalSetsQuery = useQuery({
    queryKey: ["proposal-sets", props.selectedCampaignId],
    queryFn: () => api.proposalSets(props.selectedCampaignId!),
    enabled: Boolean(advanced && props.selectedCampaignId)
  });
  const proposalDetailQuery = useQuery({
    queryKey: ["proposal-set", selectedProposalSetId],
    queryFn: () => api.proposalSet(selectedProposalSetId!),
    enabled: Boolean(advanced && selectedProposalSetId)
  });
  const planningMarkersQuery = useQuery({
    queryKey: ["planning-markers", props.selectedCampaignId],
    queryFn: () => api.planningMarkers(props.selectedCampaignId!),
    enabled: Boolean(advanced && props.selectedCampaignId)
  });
  const publicSnippetsQuery = useQuery({
    queryKey: ["public-snippets", props.selectedCampaignId],
    queryFn: () => api.publicSnippets(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const sessionRecapsQuery = useQuery({
    queryKey: ["session-recaps", props.selectedCampaignId, props.selectedSessionId],
    queryFn: () => api.sessionRecaps(props.selectedCampaignId!, props.selectedSessionId),
    enabled: Boolean(props.selectedCampaignId && props.selectedSessionId)
  });
  const memoryEntriesQuery = useQuery({
    queryKey: ["memory-entries", props.selectedCampaignId, props.selectedSessionId],
    queryFn: () => api.memoryEntries(props.selectedCampaignId!, props.selectedSessionId),
    enabled: Boolean(props.selectedCampaignId && props.selectedSessionId)
  });
  const recallResult = useMutation({
    mutationFn: () => api.recall(props.selectedCampaignId!, { query: recallQuery, mode: advanced ? recallMode : "canon_plus_reviewed", trace_visibility: advanced && recallMode === "debug_history" ? "gm_private" : "safe" })
  });

  const capture = useMutation({
    mutationFn: (body: string) =>
      api.createTranscriptEvent(props.selectedCampaignId!, {
        session_id: props.selectedSessionId!,
        scene_id: props.selectedSceneId,
        body,
        source: "typed"
      }),
    onSuccess: (_event, submittedBody) => {
      setCaptureBody((current) => current === submittedBody ? "" : current);
      setContextPackage(null);
      setBranchContextPackage(null);
      setRecapDraft(null);
      void queryClient.invalidateQueries({ queryKey: ["scribe-transcript", props.selectedCampaignId, props.selectedSessionId] });
    }
  });
  const correct = useMutation({
    mutationFn: (submitted: { targetId: string; body: string }) => api.correctTranscriptEvent(submitted.targetId, { body: submitted.body }),
    onSuccess: (_event, submitted) => {
      if (latestCorrection.current.targetId === submitted.targetId && latestCorrection.current.body === submitted.body) {
        setCorrectionTarget(null);
        setCorrectionBody("");
      }
      setContextPackage(null);
      setBranchContextPackage(null);
      setRecapDraft(null);
      void queryClient.invalidateQueries({ queryKey: ["scribe-transcript", props.selectedCampaignId, props.selectedSessionId] });
    }
  });
  const previewContext = useMutation({
    mutationFn: () =>
      api.createContextPreview(props.selectedCampaignId!, {
        session_id: props.selectedSessionId!,
        task_kind: "session.build_recap",
        visibility_mode: "gm_private",
        gm_instruction: gmInstruction
      }),
    onSuccess: (preview) => {
      setContextPackage(preview);
      setInspectionOpen(true);
    }
  });
  const previewBranchContext = useMutation({
    mutationFn: () =>
      api.createContextPreview(props.selectedCampaignId!, {
        session_id: branchScope === "campaign" ? null : props.selectedSessionId,
        scene_id: branchScope === "scene" ? props.selectedSceneId : null,
        task_kind: "scene.branch_directions",
        scope_kind: branchScope,
        visibility_mode: "gm_private",
        gm_instruction: branchInstruction
      }),
    onSuccess: (preview) => {
      setBranchContextPackage(preview);
      setBranchDraft(null);
    }
  });
  const previewPlayerSafeContext = useMutation({
    mutationFn: () =>
      api.createContextPreview(props.selectedCampaignId!, {
        session_id: props.selectedSessionId!,
        task_kind: "session.player_safe_recap",
        visibility_mode: "public_safe",
        gm_instruction: playerSafeInstruction,
        include_unshown_public_snippets: includeUnshownPublicSnippets,
        excluded_source_refs: excludedPublicSafeRefs
      }),
    onSuccess: (preview) => {
      setPlayerSafeContextPackage(preview);
      setPlayerSafeDraft(null);
      setPublicSafetyScan(null);
      setPublicSafetyAckHash(null);
    }
  });
  const reviewContext = useMutation({
    mutationFn: () => api.reviewContextPackage(contextPackage!.id),
    onSuccess: (preview) => setContextPackage(preview)
  });
  const reviewBranchContext = useMutation({
    mutationFn: () => api.reviewContextPackage(branchContextPackage!.id),
    onSuccess: (preview) => setBranchContextPackage(preview)
  });
  const reviewPlayerSafeContext = useMutation({
    mutationFn: () => api.reviewContextPackage(playerSafeContextPackage!.id),
    onSuccess: (preview) => setPlayerSafeContextPackage(preview)
  });
  const publicSafetyAckFromError = (error: unknown, kind: PublicSafetyCurationAck["kind"], id: string): boolean => {
    if (!(error instanceof ApiError) || error.code !== "public_safety_ack_required") return false;
    const detail = error.details?.[0];
    const contentHash = typeof detail?.content_hash === "string" ? detail.content_hash : null;
    const warnings = Array.isArray(detail?.warnings) ? (detail.warnings as PublicSafetyWarning[]) : [];
    if (!contentHash) return false;
    setPublicSafetyCurationAck({ kind, id, contentHash, warnings });
    return true;
  };
  const buildRecap = useMutation({
    mutationFn: async () => {
      const sourceRefs = contextPackage!.source_refs;
      const result = await api.buildSessionRecap(props.selectedCampaignId!, {
        session_id: props.selectedSessionId!,
        provider_profile_id: selectedProvider!.id,
        context_package_id: contextPackage!.id,
        verify: recapVerifierEnabled
      });
      return { result, sourceRefs };
    },
    onSuccess: ({ result, sourceRefs }) => {
      setRecapDraft(result);
      setRecapSourceRefs(sourceRefs);
      setRecapTitle(result.bundle.privateRecap?.title ?? "Session recap");
      setRecapBody(result.bundle.privateRecap?.bodyMarkdown ?? "");
      void queryClient.invalidateQueries({ queryKey: ["sessions", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["memory-candidates", props.selectedCampaignId] });
    }
  });
  const saveRecap = useMutation({
    mutationFn: () =>
      api.saveSessionRecap(props.selectedCampaignId!, {
        session_id: props.selectedSessionId!,
        title: recapTitle,
        body_markdown: recapBody,
        source_llm_run_id: recapDraft?.run.id ?? null,
        evidence_refs: recapSourceRefs
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["memory-candidates", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["session-recaps", props.selectedCampaignId, props.selectedSessionId] });
    }
  });
  const buildBranch = useMutation({
    mutationFn: () =>
      api.buildBranchDirections(props.selectedCampaignId!, {
        provider_profile_id: selectedProvider!.id,
        context_package_id: branchContextPackage!.id
      }),
    onSuccess: (result) => {
      setBranchDraft(result);
      void queryClient.invalidateQueries({ queryKey: ["sessions", props.selectedCampaignId] });
      setAdoptOption(null);
      setMarkerConfirmWarnings(false);
      if (result.proposal_set) setSelectedProposalSetId(result.proposal_set.proposal_set.id);
      void queryClient.invalidateQueries({ queryKey: ["proposal-sets", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["planning-markers", props.selectedCampaignId] });
    }
  });
  const buildPlayerSafe = useMutation({
    mutationFn: () =>
      api.buildPlayerSafeRecap(props.selectedCampaignId!, {
        session_id: props.selectedSessionId!,
        provider_profile_id: selectedProvider!.id,
        context_package_id: playerSafeContextPackage!.id
      }),
    onSuccess: (result) => {
      setPlayerSafeDraft(result);
      void queryClient.invalidateQueries({ queryKey: ["sessions", props.selectedCampaignId] });
      setPlayerSafeTitle(result.public_snippet_draft.title);
      setPlayerSafeBody(result.public_snippet_draft.bodyMarkdown);
      setPlayerSafeSourceDraftHash(result.source_draft_hash);
      setPublicSafetyScan(null);
      setPublicSafetyAckHash(null);
    }
  });
  const scanPlayerSafeDraft = useMutation({
    mutationFn: () => api.scanPublicSafetyWarnings(props.selectedCampaignId!, { title: playerSafeTitle, body_markdown: playerSafeBody }),
    onSuccess: (scan) => {
      setPublicSafetyScan(scan);
      setPublicSafetyAckHash(scan.ack_required ? null : scan.content_hash);
    }
  });
  const createPlayerSafeSnippet = useMutation({
    mutationFn: () =>
      api.createPublicSnippet(props.selectedCampaignId!, {
        title: playerSafeTitle,
        body: playerSafeBody,
        format: "markdown",
        creation_source: "llm_scribe",
        source_llm_run_id: playerSafeDraft!.run.id,
        source_draft_hash: playerSafeSourceDraftHash,
        warning_content_hash: publicSafetyScan?.content_hash ?? null,
        warning_ack_content_hash: publicSafetyAckHash
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["public-snippets", props.selectedCampaignId] });
    }
  });
  const patchRecapSafety = useMutation({
    mutationFn: ({ recapId, publicSafe, warningHash }: { recapId: string; publicSafe: boolean; warningHash?: string | null }) =>
      api.patchSessionRecapPublicSafety(recapId, {
        campaign_id: props.selectedCampaignId,
        public_safe: publicSafe,
        sensitivity_reason: publicSafe ? null : "private_note",
        warning_content_hash: warningHash ?? null,
        warning_ack_content_hash: warningHash ?? null
      }),
    onSuccess: () => {
      setPlayerSafeContextPackage(null);
      setPublicSafetyCurationAck(null);
      void queryClient.invalidateQueries({ queryKey: ["session-recaps", props.selectedCampaignId, props.selectedSessionId] });
    },
    onError: (error, variables) => publicSafetyAckFromError(error, "recap", variables.recapId)
  });
  const patchMemorySafety = useMutation({
    mutationFn: ({ entryId, publicSafe, warningHash }: { entryId: string; publicSafe: boolean; warningHash?: string | null }) =>
      api.patchMemoryEntryPublicSafety(entryId, {
        campaign_id: props.selectedCampaignId,
        public_safe: publicSafe,
        sensitivity_reason: publicSafe ? null : "private_note",
        warning_content_hash: warningHash ?? null,
        warning_ack_content_hash: warningHash ?? null
      }),
    onSuccess: () => {
      setPlayerSafeContextPackage(null);
      setPublicSafetyCurationAck(null);
      void queryClient.invalidateQueries({ queryKey: ["memory-entries", props.selectedCampaignId, props.selectedSessionId] });
    },
    onError: (error, variables) => publicSafetyAckFromError(error, "memory", variables.entryId)
  });
  const acceptCandidate = useMutation({
    mutationFn: (candidate: MemoryCandidate) =>
      api.acceptMemoryCandidate(candidate.id, {
        confirm_linked_marker_canonization: linkedCandidateConfirmId === candidate.id
      }),
    onSuccess: () => {
      setLinkedCandidateConfirmId(null);
      void queryClient.invalidateQueries({ queryKey: ["memory-candidates", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["memory-entries", props.selectedCampaignId, props.selectedSessionId] });
      void queryClient.invalidateQueries({ queryKey: ["proposal-sets", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["proposal-set", selectedProposalSetId] });
      void queryClient.invalidateQueries({ queryKey: ["planning-markers", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["scribe-recall", props.selectedCampaignId] });
    }
  });
  const rejectCandidate = useMutation({
    mutationFn: (candidateId: string) => api.rejectMemoryCandidate(candidateId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["memory-candidates", props.selectedCampaignId] })
  });
  const createAlias = useMutation({
    mutationFn: () => api.createEntityAlias(props.selectedCampaignId!, { alias_text: aliasText }),
    onSuccess: () => {
      setAliasText("");
      void queryClient.invalidateQueries({ queryKey: ["entity-aliases", props.selectedCampaignId] });
    }
  });
  const rejectOption = useMutation({
    mutationFn: (optionId: string) => api.rejectProposalOption(optionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["proposal-sets", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["proposal-set", selectedProposalSetId] });
    }
  });
  const saveOptionForLater = useMutation({
    mutationFn: (optionId: string) => api.saveProposalOptionForLater(optionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["proposal-sets", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["proposal-set", selectedProposalSetId] });
    }
  });
  const createPlanningMarker = useMutation({
    mutationFn: () =>
      api.createPlanningMarkerFromOption(adoptOption!.id, {
        title: markerTitle,
        marker_text: markerText,
        scope_kind: currentProposalDetail!.proposal_set.scope_kind,
        session_id: currentProposalDetail!.proposal_set.session_id,
        scene_id: currentProposalDetail!.proposal_set.scene_id,
        confirm_warnings: markerConfirmWarnings
      }),
    onSuccess: () => {
      setAdoptOption(null);
      setMarkerTitle("");
      setMarkerText("");
      setMarkerConfirmWarnings(false);
      void queryClient.invalidateQueries({ queryKey: ["proposal-sets", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["proposal-set", selectedProposalSetId] });
      void queryClient.invalidateQueries({ queryKey: ["planning-markers", props.selectedCampaignId] });
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === "marker_lint_confirmation_required") {
        setMarkerConfirmWarnings(true);
      }
    }
  });
  const expireMarker = useMutation({
    mutationFn: (markerId: string) => api.expirePlanningMarker(markerId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["proposal-sets", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["proposal-set", selectedProposalSetId] });
      void queryClient.invalidateQueries({ queryKey: ["planning-markers", props.selectedCampaignId] });
    }
  });
  const discardMarker = useMutation({
    mutationFn: (markerId: string) => api.discardPlanningMarker(markerId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["proposal-sets", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["proposal-set", selectedProposalSetId] });
      void queryClient.invalidateQueries({ queryKey: ["planning-markers", props.selectedCampaignId] });
    }
  });
  const markersById = new globalThis.Map((planningMarkersQuery.data?.planning_markers ?? []).map((marker) => [marker.id, marker]));
  const recapUnsaved = Boolean(recapDraft && (
    !saveRecap.data || saveRecap.data.title !== recapTitle || saveRecap.data.body_markdown !== recapBody
  ));
  const playerSafeUnsaved = Boolean(playerSafeDraft && (
    !createPlayerSafeSnippet.data || createPlayerSafeSnippet.data.title !== playerSafeTitle || createPlayerSafeSnippet.data.body !== playerSafeBody
  ));
  const draftSaveStatus = useUnsavedChanges(Boolean(
    captureBody.trim() || correctionTarget || recapUnsaved || playerSafeUnsaved || adoptOption || aliasText.trim() || gmInstruction.trim() || branchInstruction.trim() || playerSafeInstruction.trim()
  ), "Scribe drafts");

  function submitCapture() {
    if (!props.selectedCampaignId || !props.selectedSessionId || !captureBody.trim()) return;
    capture.mutate(captureBody);
  }

  if (!props.selectedCampaignId) return <EmptyText text="Select a campaign to use Scribe." />;
  if (!props.selectedSessionId) return <EmptyText text="Select or create a session before capturing notes." />;

  const activeError =
    transcriptQuery.error ??
    candidatesQuery.error ??
    aliasesQuery.error ??
    proposalSetsQuery.error ??
    proposalDetailQuery.error ??
    planningMarkersQuery.error ??
    publicSnippetsQuery.error ??
    sessionRecapsQuery.error ??
    memoryEntriesQuery.error ??
    capture.error ??
    correct.error ??
    previewContext.error ??
    previewBranchContext.error ??
    previewPlayerSafeContext.error ??
    reviewContext.error ??
    reviewBranchContext.error ??
    reviewPlayerSafeContext.error ??
    buildRecap.error ??
    buildBranch.error ??
    buildPlayerSafe.error ??
    scanPlayerSafeDraft.error ??
    createPlayerSafeSnippet.error ??
    patchRecapSafety.error ??
    patchMemorySafety.error ??
    saveRecap.error ??
    acceptCandidate.error ??
    rejectCandidate.error ??
    createAlias.error ??
    rejectOption.error ??
    saveOptionForLater.error ??
    createPlanningMarker.error ??
    expireMarker.error ??
    discardMarker.error ??
    recallResult.error;

  const projection = transcriptQuery.data?.projection ?? [];
  const pendingCandidates = (candidatesQuery.data?.candidates ?? []).filter((candidate) => candidate.status !== "accepted" && candidate.status !== "rejected");
  const proposalSets = proposalSetsQuery.data?.proposal_sets ?? [];
  const currentProposalDetail = selectedProposalSetId === branchDraft?.proposal_set?.proposal_set.id
    ? branchDraft.proposal_set
    : proposalDetailQuery.data ?? null;
  const proposalWarningsForOption = (option: ProposalOption) =>
    (currentProposalDetail?.normalization_warnings ?? []).filter(
      (warning) => warning.code === "requested_slot_may_not_match" && Number(warning.slot) - 1 === option.option_index
    );
  const activeMarkers = (planningMarkersQuery.data?.planning_markers ?? []).filter((marker) => marker.status === "active");
  const canonizedMarkers = (planningMarkersQuery.data?.planning_markers ?? []).filter((marker) => marker.status === "canonized");
  const publicSafeRecaps = sessionRecapsQuery.data?.recaps ?? [];
  const publicSafeMemoryEntries = memoryEntriesQuery.data?.entries ?? [];
  const publicSnippetArtifacts = publicSnippetsQuery.data?.snippets ?? [];
  const playerSafeAckRequired = publicSafetyScan?.ack_required ?? false;
  const playerSafeScanCurrent = Boolean(publicSafetyScan && publicSafetyScan.content_hash === publicSafetyAckHash);
  const branchScopeAvailable =
    branchScope === "campaign" ||
    (branchScope === "session" && Boolean(props.selectedSessionId)) ||
    (branchScope === "scene" && Boolean(props.selectedSceneId));

  return (
    <div className="scribe-widget">
      <div className="scribe-capture">
        <textarea
          value={captureBody}
          onChange={(event) => setCaptureBody(event.target.value)}
          onKeyDown={(event) => {
            if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
              event.preventDefault();
              submitCapture();
            }
          }}
          placeholder={advanced ? "Live DM note. Enter for newline, Cmd/Ctrl+Enter to save." : "Какво се случи? Запиши кратка бележка…"}
          aria-label="Live DM note"
        />
        <div className="token-actions">
          <button onClick={submitCapture} disabled={!captureBody.trim() || capture.isPending}>
            <CheckCircle2 size={14} /> {advanced ? "Save" : "Запази бележка"}
          </button>
          {advanced ? <button onClick={() => setInspectionOpen((open) => !open)}>
            <Search size={14} /> Inspect
          </button> : null}
        </div>
        <span className="muted">{advanced ? "⌘↵ to save · Enter keeps dictation/newlines safe" : "⌘/Ctrl + Enter записва · Enter добавя ред"}</span>
        {draftSaveStatus !== "Saved" ? <span className="muted" role="status">{draftSaveStatus}</span> : null}
        {capture.error ? (
          <div role="alert">
            <ErrorLine error={capture.error} />
            {capture.error instanceof ApiError && capture.error.code === "scene_session_mismatch" ? (
              <p>Select a scene belonging to this session, then save again. Your note remains here.</p>
            ) : null}
          </div>
        ) : null}
      </div>

      <div className="scribe-feed" aria-label="Live capture feed">
        {projection.slice(-4).map((event) => (
          <div key={event.id} className="scribe-feed-row">
            <span>#{event.order_index + 1}</span>
            <p>{event.body}</p>
            <button
              onClick={() => {
                if (correctionTarget && !confirmDiscardUnsavedChanges()) return;
                setCorrectionTarget(event);
                setCorrectionBody(event.body);
              }}
            >
              {advanced ? "Correct" : "Коригирай"}
            </button>
          </div>
        ))}
        {!projection.length ? <span className="muted">{advanced ? "No live captures yet." : "Тук ще останат бележките от играта."}</span> : null}
      </div>

      {correctionTarget ? (
        <div className="scribe-review-block">
          <strong>Correction for #{correctionTarget.order_index + 1}</strong>
          <textarea value={correctionBody} onChange={(event) => setCorrectionBody(event.target.value)} aria-label="Correction body" />
          {correct.error ? <div role="alert"><ErrorLine error={correct.error} /></div> : null}
          <div className="token-actions">
            <button onClick={() => correct.mutate({ targetId: correctionTarget.id, body: correctionBody })} disabled={!correctionBody.trim() || correct.isPending}>
              {advanced ? "Save correction" : "Запази корекция"}
            </button>
            <button onClick={() => { if (confirmDiscardUnsavedChanges()) setCorrectionTarget(null); }}>Cancel</button>
          </div>
        </div>
      ) : null}

      {!advanced && props.scribeMode === "review" ? <div className="assistant-task-actions">
        <button aria-expanded={recapOpen} onClick={() => setRecapOpen((open) => !open)}>Предложи резюме</button>
        <button aria-expanded={playerTextOpen} onClick={() => setPlayerTextOpen((open) => !open)}>Текст за играчите</button>
      </div> : null}

      {!advanced && props.scribeMode === "review" && publicSafeRecaps.length > 0 ? <details className="assistant-saved-recaps">
        <summary>Запазени резюмета за тази сесия</summary>
        <p className="muted">Лични чернови за преглед. Не са автоматично резюмето в дневника, потвърдени факти или текст за показване на играчите. Можеш да избереш и копираш нужния текст ръчно.</p>
        {publicSafeRecaps.map((recap) => <article key={recap.id} className="scribe-review-block">
          <h3>{recap.title}</h3>
          <span className="muted">{recap.source_llm_run_id ? "Запазена AI чернова" : "Запазена лична чернова"}</span>
          <SafeMarkdownRenderer body={recap.body_markdown} />
          <details><summary>Текст за копиране</summary><textarea readOnly value={recap.body_markdown} aria-label={`Текст на резюме: ${recap.title}`} /></details>
        </article>)}
      </details> : null}

      {recapVisible ? <section className="assistant-guided-task" aria-label="Резюме с AI помощ">
      {!advanced ? <>
        <h3>Предложи резюме</h3>
        <p className="muted">Прегледай включения материал, потвърди го и изпрати към избрания AI доставчик. После редактирай и запази черновата. Това не потвърждава нови факти и не показва текст на играчите.</p>
        {!selectedProvider ? <p role="status">За AI помощ избери доставчик и модел за тази сесия в ⋯ → AI настройки. Бележките и ръчното приключване работят и без AI.</p> : <p className="muted">Получател: {selectedProvider.label} · {selectedProvider.base_url} · {selectedProvider.model_id} · закрепен за тази сесия</p>}
      </> : null}
      {selectedProvider ? <PinnedParameters values={selectedProvider.generation_params} /> : null}
      <div className="scribe-actions-row">
        <button onClick={() => previewContext.mutate()} disabled={previewContext.isPending}>
          {advanced ? "Build Context Preview" : "1. Прегледай материала"}
        </button>
        <button onClick={() => reviewContext.mutate()} disabled={!contextPackage || contextPackage.review_status === "reviewed" || reviewContext.isPending}>
          {advanced ? "Review Context" : "2. Потвърди прегледа"}
        </button>
        <button
          onClick={() => buildRecap.mutate()}
          disabled={!selectedProvider || !contextPackage || contextPackage.review_status !== "reviewed" || buildRecap.isPending}
        >
          {advanced ? "Build Recap" : "3. Изпрати и предложи резюме"}
        </button>
      </div>

      {advanced ? props.providerPanel : null}

      <label className="scribe-instruction">
        <span>{advanced ? "GM instruction for recap" : "На какво да наблегне резюмето?"}</span>
        <textarea value={gmInstruction} onChange={(event) => {
          setGmInstruction(event.target.value);
          setContextPackage(null);
        }} placeholder={advanced ? "Optional focus for the recap." : "По желание"} />
      </label>
      {advanced ? <label className="checkbox-row">
        <input type="checkbox" checked={recapVerifierEnabled} onChange={(event) => setRecapVerifierEnabled(event.target.checked)} />
        <span>Run advisory LLM review after recap</span>
      </label> : null}

      {!advanced && contextPackage ? <div className="assistant-context-review">
        <strong>Материал за изпращане</strong>
        <p className="muted">Прегледай целия текст преди потвърждение. Бележките са лични за водещия.</p>
        {contextPackage.warnings.map((warning, index) => <p key={index} className="warning-card">{String(warning.message ?? warning.code ?? "Предупреждение")}</p>)}
        <textarea readOnly value={contextPackage.rendered_prompt} aria-label="Материал за AI резюме" />
        <span className="muted">{contextPackage.review_status === "reviewed" ? "Прегледът е потвърден. Следващото действие изпраща този материал към доставчика." : "Чака твоя преглед."}</span>
      </div> : null}

      {recapDraft ? (
        <div className="scribe-review-block">
          <strong>{advanced ? "Reviewed Recap Draft" : "Чернова на резюме — прегледай преди запазване"}</strong>
          <input value={recapTitle} onChange={(event) => setRecapTitle(event.target.value)} aria-label="Recap title" />
          <textarea value={recapBody} onChange={(event) => setRecapBody(event.target.value)} aria-label="Recap body" />
          <div className="token-actions">
            <button onClick={() => saveRecap.mutate()} disabled={!recapTitle.trim() || !recapBody.trim() || saveRecap.isPending}>
              {advanced ? "Save Recap" : "Запази резюмето"}
            </button>
            {advanced ? <span className="muted">{recapDraft.candidates.length} memory drafts · {recapDraft.rejected_drafts.length} validation rejects</span> : <span className="muted">Чернова за преглед. Записването не я превръща автоматично в потвърден факт.</span>}
          </div>
          {recapDraft.verification ? (
            <div className="muted-block">
              <strong>LLM review: {String(recapDraft.verification.verdict ?? "unknown")}</strong>
              {Array.isArray(recapDraft.verification.findings) && recapDraft.verification.findings.length ? (
                <ul>
                  {recapDraft.verification.findings.slice(0, 3).map((finding, index) => {
                    const item = finding as Record<string, unknown>;
                    return <li key={index}>{String(item.severity ?? "warning")}: {String(item.message ?? item.code ?? "Review finding")}</li>;
                  })}
                </ul>
              ) : (
                <p>No obvious reviewer findings. GM review still decides what becomes canon.</p>
              )}
            </div>
          ) : null}
        </div>
      ) : null}
      </section> : null}

      {advanced ? <div className="scribe-memory">
        <div className="section-heading">
          <strong>Memory Inbox</strong>
          <span className="muted">{pendingCandidates.length} pending</span>
        </div>
        {pendingCandidates.slice(0, 3).map((candidate: MemoryCandidate) => {
          const linkedMarker = candidate.source_planning_marker_id ? markersById.get(candidate.source_planning_marker_id) ?? null : null;
          const droppedLink = candidate.normalization_warnings.includes("planning_marker_link_ignored");
          const markerInactive = Boolean(candidate.source_planning_marker_id && (!linkedMarker || linkedMarker.status !== "active"));
          const editedLinkedCandidate = Boolean(candidate.source_planning_marker_id && candidate.status === "edited");
          return (
            <div key={candidate.id} className="scribe-candidate">
              <strong>{candidate.title}</strong>
              <p>{candidate.body}</p>
              <div className="scribe-source-list">
                <span className={candidate.claim_strength === "strong_inference" ? "status-pill warning" : "status-pill"}>
                  {candidate.claim_strength}
                </span>
                {linkedMarker ? <span className="status-pill warning">Proposed confirmation of planning direction</span> : null}
                {droppedLink ? <span className="status-pill warning">Planning marker link ignored</span> : null}
                {candidate.normalization_warnings
                  .filter((warning) => warning !== "planning_marker_link_ignored")
                  .map((warning) => (
                    <span key={warning} className="status-pill warning">
                      {memoryCandidateWarningLabel(candidate, warning)}
                    </span>
                  ))}
              </div>
              {linkedMarker ? (
                <div className="muted-block">
                  <strong>{linkedMarker.status === "canonized" ? "Canonized via memory" : "Planning marker"}</strong>
                  <p>{linkedMarker.title}: {linkedMarker.marker_text}</p>
                  <span className="muted">Marker status: {linkedMarker.status}{linkedMarker.source_proposal_option_id ? ` · Option ${linkedMarker.source_proposal_option_id.slice(0, 8)}` : " · No source option"}</span>
                </div>
              ) : candidate.source_planning_marker_id ? (
                <p className="muted-block">Source planning marker no longer available. Memory entry can only be accepted if the backend still considers the link valid.</p>
              ) : null}
              {candidate.evidence_refs.length ? (
                <details>
                  <summary>Played evidence refs</summary>
                  <div className="scribe-source-list">
                    {candidate.evidence_refs.map((ref, index) => (
                      <span key={index}>
                        {String(ref.kind ?? "source")}:{String(ref.id ?? "").slice(0, 8)}
                        {ref.quote ? ` · ${String(ref.quote).slice(0, 120)}` : ""}
                      </span>
                    ))}
                  </div>
                </details>
              ) : null}
              {editedLinkedCandidate ? (
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={linkedCandidateConfirmId === candidate.id}
                    onChange={(event) => setLinkedCandidateConfirmId(event.target.checked ? candidate.id : null)}
                  />
                  I understand this will canonize the linked planning marker.
                </label>
              ) : null}
              {markerInactive ? <p className="muted-block">Linked marker is no longer active; accept is disabled for this linked candidate.</p> : null}
              <div className="token-actions">
                <button onClick={() => acceptCandidate.mutate(candidate)} disabled={acceptCandidate.isPending || markerInactive || (editedLinkedCandidate && linkedCandidateConfirmId !== candidate.id)}>
                  Accept into Memory
                </button>
                <button onClick={() => rejectCandidate.mutate(candidate.id)} disabled={rejectCandidate.isPending}>
                  Reject
                </button>
                {linkedMarker && linkedMarker.status === "active" ? (
                  <button onClick={() => expireMarker.mutate(linkedMarker.id)} disabled={expireMarker.isPending}>
                    Expire linked planning marker
                  </button>
                ) : null}
              </div>
            </div>
          );
        })}
      </div> : null}

      <details className="scribe-recall assistant-history" open={advanced ? true : undefined}>
        <summary>{advanced ? "Recall" : "Търси в историята"}</summary>
        <div className="inline-form">
          <input value={recallQuery} onChange={(event) => setRecallQuery(event.target.value)} placeholder={advanced ? "Recall accepted memory" : "Име, място или случка…"} aria-label="Scribe recall query" />
          {advanced ? <select value={recallMode} onChange={(event) => setRecallMode(event.target.value)} aria-label="Recall mode">
            <option value="canon">Canon</option>
            <option value="canon_plus_reviewed">Canon + reviewed</option>
            <option value="played_evidence">Played evidence</option>
            <option value="planning">Planning</option>
            <option value="public_safe">Public-safe</option>
            <option value="debug_history">Debug/history</option>
          </select> : null}
          <button onClick={() => recallResult.mutate()} disabled={!recallQuery.trim() || recallResult.isPending}>
            {advanced ? "Recall" : "Търси"}
          </button>
        </div>
        {advanced && recallResult.data ? (
          <div className="muted-block">
            Evidence coverage: <strong>{recallResult.data.evidenceCoverage ?? "none"}</strong>
            {recallResult.data.summary?.matchStrategy ? ` · ${String(recallResult.data.summary.matchStrategy)}` : ""}
            {recallResult.data.summary?.truncated ? " · truncated" : ""}
          </div>
        ) : null}
        {recallResult.data?.hits.map((hit) => (
          <div key={`${hit.card_id ?? hit.source_kind}-${hit.source_id}`} className="scribe-hit">
            <strong>{hit.title}</strong>
            <p>{hit.excerpt}</p>
            {advanced ? <span className="muted">
              {hit.source_kind} · {hit.lane} · {hit.claim_role ?? "source"} · {hit.review_status ?? "review"} · {hit.visibility}
              {hit.match && "strategy" in hit.match ? ` · ${String(hit.match.strategy)}` : ""} · score {Math.round(hit.score * 10) / 10}
            </span> : <span className="muted">{hit.lane === "planning" ? "План — не е изиграно събитие" : hit.lane === "canon" ? "Потвърдена история" : "Източник от историята"}</span>}
            {advanced && hit.claim_role === "entity_shell" ? <span className="muted">entity shell · {hit.source_status ?? "navigational"} · navigational</span> : null}
          </div>
        ))}
        {advanced ? <div className="inline-form">
          <input value={aliasText} onChange={(event) => setAliasText(event.target.value)} placeholder="Add recall alias" aria-label="Recall alias" />
          <button onClick={() => createAlias.mutate()} disabled={!aliasText.trim() || createAlias.isPending}>
            Add alias
          </button>
        </div> : null}
        {advanced && aliasesQuery.data?.length ? <span className="muted">{aliasesQuery.data.length} campaign aliases</span> : null}
      </details>

      {playerTextVisible ? <div className="scribe-player-safe assistant-guided-task" aria-label="Player-safe recap">
        {!advanced ? <><h3>Текст за играчите</h3><p className="muted">Избери безопасния материал и прегледай точния текст преди изпращане. Запазването създава лична чернова; показването на играчите е отделно действие.</p>
          {selectedProvider ? <p className="muted">Получател: {selectedProvider.label} · {selectedProvider.base_url} · {selectedProvider.model_id} · закрепен за тази сесия</p> : <p role="status">Избери доставчик и модел за тази сесия в ⋯ → AI настройки, за да генерираш текст.</p>}
          {selectedProvider ? <PinnedParameters values={selectedProvider.generation_params} /> : null}
        </> : null}
        <div className="section-heading">
          <strong>{advanced ? "Player-Safe Recap" : "Преглед на съдържанието"}</strong>
          <span className="muted">{advanced ? "Eligible context is not guaranteed safe to publish" : "Избраният материал може да съдържа тайни."}</span>
        </div>
        <p className="muted-block">
          {advanced ? "public_safe means eligible for public-safe context, not publish-safe. Shown on player display does not prove players know it." : "Включването в този материал не доказва, че текстът е безопасен за показване. Дори показаното на екрана може да не е известно на играчите — провери го лично."}
        </p>

        <details className="scribe-details" open>
          <summary>{advanced ? "Curate public-safe sources" : "Избери материал за играчите"}</summary>
          <div className="scribe-proposal-grid">
            <div className="scribe-candidate">
              <strong>{advanced ? "Reviewed Recaps" : "Запазени резюмета"}</strong>
              <span className="muted">{advanced ? "Review full recap text before enabling; it may summarize private memory." : "Прочети цялото резюме преди включване: в него може да има лични бележки и тайни."}</span>
              {publicSafeRecaps.slice(0, 5).map((recap) => (
                <div key={recap.id} className="party-field-row">
                  <div className="assistant-curation-copy">
                    <strong>{recap.title}</strong>
                    <small className="muted">{recap.public_safe ? "Eligible for public-safe context" : "Private by default"}</small>
                    <details><summary>{advanced ? "Read full saved recap" : "Прочети цялото резюме"}</summary><SafeMarkdownRenderer body={recap.body_markdown} /></details>
                  </div>
                  <button onClick={() => patchRecapSafety.mutate({ recapId: recap.id, publicSafe: !recap.public_safe })} disabled={patchRecapSafety.isPending}>
                    {advanced ? recap.public_safe ? "Mark private" : "Mark eligible" : recap.public_safe ? "Изключи от материала" : "Включи след личен преглед"}
                  </button>
                </div>
              ))}
              {!publicSafeRecaps.length ? <span className="muted">No saved recaps for this session yet.</span> : null}
            </div>
            <div className="scribe-candidate">
              <strong>{advanced ? "Accepted Memory" : "Потвърдени факти"}</strong>
              <span className="muted">{advanced ? "No bulk enable in v1; review each memory entry." : "Провери всеки факт отделно, преди да го включиш."}</span>
              {publicSafeMemoryEntries.slice(0, 5).map((entry) => (
                <div key={entry.id} className="party-field-row">
                  <div className="assistant-curation-copy">
                    <strong>{entry.title}</strong>
                    <small className="muted">{entry.public_safe ? "Eligible for public-safe context" : "Private by default"}</small>
                    <details><summary>{advanced ? "Read full memory entry" : "Прочети целия факт"}</summary><SafeMarkdownRenderer body={entry.body} /></details>
                  </div>
                  <button onClick={() => patchMemorySafety.mutate({ entryId: entry.id, publicSafe: !entry.public_safe })} disabled={patchMemorySafety.isPending}>
                    {advanced ? entry.public_safe ? "Mark private" : "Mark eligible" : entry.public_safe ? "Изключи от материала" : "Включи след личен преглед"}
                  </button>
                </div>
              ))}
              {!publicSafeMemoryEntries.length ? <span className="muted">No accepted memory entries yet.</span> : null}
            </div>
          </div>
          {publicSafetyCurationAck ? (
            <div className="muted-block">
              <strong>Public-safety warnings require explicit acknowledgment.</strong>
              <div className="scribe-source-list">
                {publicSafetyCurationAck.warnings.map((warning, index) => (
                  <span key={index} className={warning.severity === "high" || warning.severity === "medium" ? "status-pill warning" : "status-pill"}>
                    {warning.severity}: {warning.code}
                  </span>
                ))}
              </div>
              <button
                onClick={() => {
                  if (publicSafetyCurationAck.kind === "recap") {
                    patchRecapSafety.mutate({ recapId: publicSafetyCurationAck.id, publicSafe: true, warningHash: publicSafetyCurationAck.contentHash });
                  } else {
                    patchMemorySafety.mutate({ entryId: publicSafetyCurationAck.id, publicSafe: true, warningHash: publicSafetyCurationAck.contentHash });
                  }
                }}
                disabled={patchRecapSafety.isPending || patchMemorySafety.isPending}
              >
                Acknowledge and mark eligible
              </button>
            </div>
          ) : null}
          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={includeUnshownPublicSnippets}
              onChange={(event) => {
                setIncludeUnshownPublicSnippets(event.target.checked);
                setPlayerSafeContextPackage(null);
                setPlayerSafeDraft(null);
              }}
            />
            Include unshown/manual public snippets
          </label>
          <div className="scribe-source-list">
            {publicSnippetArtifacts.slice(0, 6).map((snippet) => (
              <span key={snippet.id}>
                {snippet.title || "Untitled snippet"} · {snippet.creation_source === "manual" ? "manual artifact" : "Scribe-created"} ·{" "}
                {snippet.last_published_at ? "shown on display" : "not shown"}
              </span>
            ))}
          </div>
        </details>

        <label className="scribe-instruction">
          <span>{advanced ? "GM instruction for player-safe draft" : "Какво да включва текстът за играчите?"}</span>
          <textarea
            value={playerSafeInstruction}
            onChange={(event) => {
              setPlayerSafeInstruction(event.target.value);
              setPlayerSafeContextPackage(null);
              setPlayerSafeDraft(null);
            }}
            placeholder="Public-facing focus. With no curated sources, provide at least 40 characters."
          />
        </label>
        <div className="token-actions">
          <button onClick={() => previewPlayerSafeContext.mutate()} disabled={previewPlayerSafeContext.isPending}>
            {advanced ? "Preview Public-Safe Context" : "1. Прегледай избрания материал"}
          </button>
          <button
            onClick={() => reviewPlayerSafeContext.mutate()}
            disabled={!playerSafeContextPackage || playerSafeContextPackage.review_status === "reviewed" || reviewPlayerSafeContext.isPending}
          >
            {advanced ? "Review Public-Safe Context" : "2. Потвърди материала за играчите"}
          </button>
          <button
            onClick={() => buildPlayerSafe.mutate()}
            disabled={!selectedProvider || !playerSafeContextPackage || playerSafeContextPackage.review_status !== "reviewed" || buildPlayerSafe.isPending}
          >
            {advanced ? "Run Player-Safe Recap" : "3. Изпрати и предложи текст"}
          </button>
        </div>
        {playerSafeContextPackage ? (
          <div className="muted-block">
            {!advanced ? <textarea readOnly value={playerSafeContextPackage.rendered_prompt} aria-label="Материал за текст за играчите" /> : null}
            <InfoRow
              label="Public-safe context"
              value={`${playerSafeContextPackage.review_status} · ${playerSafeContextPackage.source_refs.length} included · ${playerSafeContextPackage.token_estimate} est. tokens`}
            />
            {playerSafeContextPackage.warnings.map((warning, index) => (
              <span key={index} className="status-pill warning">
                {String(warning.code ?? "warning")}
                {warning.message ? `: ${String(warning.message)}` : ""}
              </span>
            ))}
            <div className="scribe-source-list">
              {playerSafeContextPackage.source_refs.map((ref, index) => {
                const key = sourceRefKey(ref);
                return (
                  <button
                    key={`${key}-${index}`}
                    className="link-button"
                    onClick={() => {
                      setExcludedPublicSafeRefs((refs) => Array.from(new Set([...refs, key])));
                      setPlayerSafeContextPackage(null);
                    }}
                  >
                    Exclude {sourceRefLabel(ref)}
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        {playerSafeDraft ? (
          <div className="scribe-review-block">
            <div className="section-heading">
              <strong>Draft Public Snippet</strong>
              {playerSafeDraft.warnings.some((warning) => warning.code === "instruction_only_public_safe_draft") ? (
                <span className="status-pill warning">instruction_only_public_safe_draft</span>
              ) : (
                <span className="status-pill">GM review required</span>
              )}
            </div>
            <input
              value={playerSafeTitle}
              onChange={(event) => {
                setPlayerSafeTitle(event.target.value);
                setPublicSafetyScan(null);
                setPublicSafetyAckHash(null);
              }}
              aria-label="Player-safe snippet title"
            />
            <textarea
              value={playerSafeBody}
              onChange={(event) => {
                setPlayerSafeBody(event.target.value);
                setPublicSafetyScan(null);
                setPublicSafetyAckHash(null);
              }}
              aria-label="Player-safe snippet body"
            />
            <div className="snippet-preview" aria-label="Player-safe snippet preview">
              <span className="muted">Player display preview uses the same safe Markdown renderer.</span>
              <SafeMarkdownRenderer body={playerSafeBody} />
            </div>
            <div className="token-actions">
              <button onClick={() => scanPlayerSafeDraft.mutate()} disabled={!playerSafeBody.trim() || scanPlayerSafeDraft.isPending}>
                {advanced ? "Scan Warnings" : "Провери за предупреждения"}
              </button>
              {playerSafeAckRequired ? (
                <button onClick={() => setPublicSafetyAckHash(publicSafetyScan!.content_hash)} disabled={!publicSafetyScan || publicSafetyAckHash === publicSafetyScan.content_hash}>
                  {advanced ? "Acknowledge Warnings" : "Прегледах предупрежденията"}
                </button>
              ) : null}
              <button
                onClick={() => createPlayerSafeSnippet.mutate()}
                disabled={!playerSafeTitle.trim() || !playerSafeBody.trim() || !playerSafeScanCurrent || createPlayerSafeSnippet.isPending}
              >
                {advanced ? "Create PublicSnippet" : "Запази лична чернова за играчите"}
              </button>
            </div>
            {publicSafetyScan ? (
              <div className="scribe-source-list">
                {publicSafetyScan.warnings.length ? (
                  publicSafetyScan.warnings.map((warning, index) => (
                    <span key={index} className={warning.severity === "high" || warning.severity === "medium" ? "status-pill warning" : "status-pill"}>
                      {warning.severity}: {warning.code}{!advanced && warning.message ? ` · ${warning.message}` : ""}
                    </span>
                  ))
                ) : (
                  <span className="status-pill success">No deterministic warnings. This is not proof of safety.</span>
                )}
              </div>
            ) : (
              <p className="muted">Warning scan is required after every title/body edit.</p>
            )}
            {createPlayerSafeSnippet.data ? <p className="muted-block">Created snippet. It is not published until you use the existing display action.</p> : null}
          </div>
        ) : null}

        {advanced ? <details className="scribe-details">
          <summary>Player-Safe Diagnostics</summary>
          {playerSafeContextPackage ? (
            <>
              <InfoRow label="Hash" value={playerSafeContextPackage.source_ref_hash.slice(0, 16)} />
              <InfoRow label="Source classes" value={playerSafeContextPackage.source_classes.join(", ") || "none"} />
              <textarea readOnly value={playerSafeContextPackage.rendered_prompt || "Rendered prompt unavailable."} aria-label="Player-safe rendered prompt preview" />
            </>
          ) : (
            <span className="muted">Preview public-safe context to inspect sources and prompt.</span>
          )}
          {playerSafeDraft ? (
            <textarea readOnly value={JSON.stringify(playerSafeDraft, null, 2)} aria-label="Player-safe normalized output JSON" />
          ) : null}
        </details> : null}
      </div> : null}

      {advanced ? <div className="scribe-proposals" aria-label="Proposal cockpit">
        <div className="section-heading">
          <strong>Proposal Cockpit</strong>
          <span className="muted">Planning, not canon</span>
        </div>
        <div className="scribe-provider-grid">
          <label>
            <span>Scope</span>
            <select
              value={branchScope}
              onChange={(event) => {
                setBranchScope(event.target.value as typeof branchScope);
                setBranchContextPackage(null);
                setBranchDraft(null);
              }}
              aria-label="Branch proposal scope"
            >
              <option value="campaign">Campaign-wide</option>
              <option value="session" disabled={!props.selectedSessionId}>
                Current session
              </option>
              <option value="scene" disabled={!props.selectedSceneId}>
                Current scene
              </option>
            </select>
          </label>
          <label>
            <span>Branch focus</span>
            <textarea
              value={branchInstruction}
              onChange={(event) => {
                setBranchInstruction(event.target.value);
                setBranchContextPackage(null);
                setBranchDraft(null);
              }}
              placeholder="What kind of directions should Scribe explore?"
            />
          </label>
        </div>
        <div className="token-actions">
          <button onClick={() => previewBranchContext.mutate()} disabled={!branchScopeAvailable || previewBranchContext.isPending}>
            Preview Branch Context
          </button>
          <button
            onClick={() => reviewBranchContext.mutate()}
            disabled={!branchContextPackage || branchContextPackage.review_status === "reviewed" || reviewBranchContext.isPending}
          >
            Review Branch Context
          </button>
          <button
            onClick={() => buildBranch.mutate()}
            disabled={!selectedProvider || !branchContextPackage || branchContextPackage.review_status !== "reviewed" || buildBranch.isPending}
          >
            Run Branch Directions
          </button>
        </div>
        {!selectedProvider ? <p className="muted-block">Configure a provider before running branch directions.</p> : null}
        {selectedProvider && !["level_1_json_best_effort", "level_2_json_validated", "level_3_tool_capable"].includes(selectedProvider.conformance_level) ? (
          <p className="muted-block">Provider must pass structured JSON testing before branch directions.</p>
        ) : null}
        {branchContextPackage?.warnings?.length ? (
          <p className="muted-block">{String(branchContextPackage.warnings[0]?.message ?? "Campaign-wide branch directions work best with a specific focus.")}</p>
        ) : null}

        {currentProposalDetail ? (
          <div className="scribe-proposal-set">
            <div className="section-heading">
              <strong>{currentProposalDetail.proposal_set.title}</strong>
              <span className={currentProposalDetail.proposal_set.degraded ? "status-pill warning" : "status-pill"}>
                {currentProposalDetail.proposal_set.degraded ? `Degraded output: ${currentProposalDetail.proposal_set.option_count} options` : currentProposalDetail.proposal_set.status}
              </span>
            </div>
            {currentProposalDetail.normalization_warnings.length ? (
              <div className="muted-block">
                <strong>{currentProposalDetail.normalization_warnings.length} proposal review warning(s)</strong>
                <ul>
                  {currentProposalDetail.normalization_warnings.slice(0, 3).map((warning, index) => (
                    <li key={`${String(warning.code ?? "warning")}-${index}`}>{proposalWarningLabel(warning)}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            <div className="scribe-proposal-grid">
              {currentProposalDetail.options.map((option: ProposalOption) => {
                const optionWarnings = proposalWarningsForOption(option);
                return (
                  <div key={option.id} className="scribe-proposal-card">
                    <div className="section-heading">
                      <strong>{option.title}</strong>
                      <span className={option.active_planning_marker_id ? "status-pill success" : option.status === "rejected" ? "status-pill danger" : "status-pill"}>
                        {option.active_planning_marker_id ? "Active planning" : proposalOptionLabel(option.status)}
                      </span>
                    </div>
                    {optionWarnings.length ? (
                      <div className="muted-block">
                        <strong>Review this option before adopting</strong>
                        <ul>
                          {optionWarnings.map((warning, index) => (
                            <li key={`${String(warning.code ?? "warning")}-${index}`}>{proposalWarningLabel(warning)}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                    <p>{option.summary}</p>
                    <InfoRow label="Possible consequences if played" value={option.consequences || "Not specified"} />
                    <InfoRow label="May reveal" value={option.reveals || "Not specified"} />
                    <InfoRow label="Stays hidden" value={option.stays_hidden || "Not specified"} />
                    <details>
                      <summary>Draft body</summary>
                      <p>{option.body}</p>
                    </details>
                    <div className="muted-block">
                      <strong>Marker preview</strong>
                      <p>{option.planning_marker_text}</p>
                    </div>
                    <div className="token-actions">
                      <button
                        disabled={option.status === "canonized"}
                        onClick={() => {
                          setAdoptOption(option);
                          setMarkerTitle(option.title);
                          setMarkerText(option.planning_marker_text);
                          setMarkerConfirmWarnings(false);
                        }}
                      >
                        Adopt as Planning Direction
                      </button>
                      <button onClick={() => saveOptionForLater.mutate(option.id)} disabled={saveOptionForLater.isPending || Boolean(option.active_planning_marker_id) || option.status === "canonized"}>
                        Save for later
                      </button>
                      <button onClick={() => rejectOption.mutate(option.id)} disabled={rejectOption.isPending || Boolean(option.active_planning_marker_id) || option.status === "canonized"}>
                        Reject
                      </button>
                    </div>
                    {option.status === "canonized" ? <span className="muted">Canonized via memory; proposal actions are closed.</span> : null}
                    {option.active_planning_marker_id ? <span className="muted">Expire or discard the active marker before rejecting or saving this option.</span> : null}
                  </div>
                );
              })}
            </div>
          </div>
        ) : null}

        {adoptOption ? (
          <div className="scribe-review-block">
            <strong>Adopt planning marker</strong>
            <span className="status-pill warning">Planning, not canon</span>
            <input value={markerTitle} onChange={(event) => setMarkerTitle(event.target.value)} aria-label="Planning marker title" />
            <textarea value={markerText} onChange={(event) => setMarkerText(event.target.value)} aria-label="Planning marker text" />
            {markerText !== adoptOption.planning_marker_text ? (
              <details open>
                <summary>Edited from proposal</summary>
                <p>{adoptOption.planning_marker_text}</p>
              </details>
            ) : null}
            {markerText.length > 500 ? <p className="muted-block">Marker is over 500 characters. Keep planning context concise.</p> : null}
            {markerConfirmWarnings ? <p className="muted-block">Marker wording has planning/canon warnings. Confirm again to adopt anyway.</p> : null}
            <div className="token-actions">
              <button onClick={() => createPlanningMarker.mutate()} disabled={!markerTitle.trim() || !markerText.trim() || createPlanningMarker.isPending}>
                {markerConfirmWarnings ? "Confirm and Adopt" : "Create Planning Marker"}
              </button>
              <button onClick={() => setAdoptOption(null)}>Cancel</button>
            </div>
          </div>
        ) : null}

        <div className="scribe-memory">
          <div className="section-heading">
            <strong>Active Planning Markers</strong>
            <span className="muted">{activeMarkers.length} active</span>
          </div>
          {activeMarkers.map((marker: PlanningMarker) => (
            <div key={marker.id} className="scribe-candidate">
              <div className="section-heading">
                <strong>{marker.title}</strong>
                <span className="status-pill success">Active planning</span>
              </div>
              <p>{marker.marker_text}</p>
              {marker.edited_from_source ? <span className="muted">Edited from proposal</span> : null}
              {marker.lint_warnings.length ? <span className="status-pill warning">{marker.lint_warnings.length} warning(s)</span> : null}
              <div className="token-actions">
                <button onClick={() => expireMarker.mutate(marker.id)} disabled={expireMarker.isPending}>
                  Expire Marker
                </button>
                <button onClick={() => discardMarker.mutate(marker.id)} disabled={discardMarker.isPending}>
                  Discard Marker
                </button>
              </div>
            </div>
          ))}
          {canonizedMarkers.slice(0, 3).map((marker: PlanningMarker) => (
            <div key={marker.id} className="scribe-candidate">
              <div className="section-heading">
                <strong>{marker.title}</strong>
                <span className="status-pill">Canonized via memory</span>
              </div>
              <p>{marker.marker_text}</p>
              <span className="muted">
                {marker.canon_memory_entry_id ? `Memory ${marker.canon_memory_entry_id.slice(0, 8)}` : "Source planning marker no longer available"}
              </span>
            </div>
          ))}
        </div>

        <details className="scribe-details">
          <summary>Proposal History</summary>
          {proposalSets.map((proposalSet: ProposalSetSummary) => (
            <button key={proposalSet.id} className="link-button" onClick={() => {
              if (adoptOption && !confirmDiscardUnsavedChanges()) return;
              setSelectedProposalSetId(proposalSet.id);
              setAdoptOption(null);
              setMarkerTitle("");
              setMarkerText("");
              setMarkerConfirmWarnings(false);
            }}>
              {proposalSet.title} · {proposalSet.scope_kind} · {proposalSet.option_count} options
              {proposalSet.has_warnings ? ` · ${proposalSet.warning_count} warning(s)` : ""}
            </button>
          ))}
          {!proposalSets.length ? <span className="muted">No proposal sets yet.</span> : null}
        </details>

        <details className="scribe-details">
          <summary>Branch Diagnostics</summary>
          {branchContextPackage ? (
            <>
              <InfoRow label="Context" value={`${branchContextPackage.scope_kind} · ${branchContextPackage.review_status} · ${branchContextPackage.token_estimate} est. tokens`} />
              <InfoRow label="Source classes" value={branchContextPackage.source_classes.join(", ") || "none"} />
              <div className="scribe-source-list">
                {branchContextPackage.source_refs.map((ref, index) => (
                  <span key={`${String(ref.id)}-${index}`}>{sourceRefLabel(ref)}</span>
                ))}
              </div>
              <textarea readOnly value={branchContextPackage.rendered_prompt || "Rendered prompt unavailable."} aria-label="Branch rendered prompt preview" />
            </>
          ) : (
            <span className="muted">Preview branch context to inspect sources and prompt.</span>
          )}
          {branchDraft ? (
            <>
              <InfoRow label="Run" value={`${branchDraft.run.status} · ${branchDraft.run.duration_ms ?? "-"}ms`} />
              {branchDraft.run.parse_failure_reason ? <InfoRow label="Parse failure" value={branchDraft.run.parse_failure_reason} /> : null}
              <textarea readOnly value={JSON.stringify(branchDraft.proposal_set ?? branchDraft.warnings, null, 2)} aria-label="Branch normalized output JSON" />
            </>
          ) : null}
        </details>
      </div> : null}

      {advanced && inspectionOpen ? (
        <div className="scribe-inspection" aria-label="Scribe inspection mode">
          <div className="section-heading">
            <strong>Inspection Mode</strong>
            <span className="muted">GM-private</span>
          </div>
          {contextPackage ? (
            <>
              <InfoRow label="Context" value={`${contextPackage.review_status} · ${contextPackage.token_estimate} est. tokens`} />
              <InfoRow label="Hash" value={contextPackage.source_ref_hash.slice(0, 16)} />
              <div className="scribe-source-list">
                {contextPackage.source_refs.map((ref, index) => (
                  <span key={`${String(ref.id)}-${index}`}>{sourceRefLabel(ref)}</span>
                ))}
              </div>
              <textarea readOnly value={contextPackage.rendered_prompt} aria-label="Rendered prompt preview" />
            </>
          ) : (
            <span className="muted">Build a context preview to inspect sources and rendered prompt.</span>
          )}
          {recapDraft?.run ? (
            <>
              <InfoRow label="Run" value={`${recapDraft.run.status} · ${recapDraft.run.duration_ms ?? "-"}ms`} />
              {recapDraft.verification_run ? <InfoRow label="Verifier run" value={`${recapDraft.verification_run.status} · ${recapDraft.verification_run.duration_ms ?? "-"}ms`} /> : null}
              {recapDraft.run.parse_failure_reason ? <InfoRow label="Parse failure" value={recapDraft.run.parse_failure_reason} /> : null}
              <textarea readOnly value={JSON.stringify(recapDraft.bundle, null, 2)} aria-label="Normalized output JSON" />
              {recapDraft.verification ? <textarea readOnly value={JSON.stringify(recapDraft.verification, null, 2)} aria-label="LLM review JSON" /> : null}
            </>
          ) : null}
        </div>
      ) : null}

      {saveRecap.data ? <p className="muted-block">Saved recap: {saveRecap.data.title}</p> : null}
      {activeError ? <ErrorLine error={activeError} /> : null}
    </div>
  );
}

export function SceneContextWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const [entityId, setEntityId] = useState<string | null>(null);
  const [entityRole, setEntityRole] = useState<SceneEntityRole>("supporting");
  const [entityLinkNotes, setEntityLinkNotes] = useState("");
  const [snippetId, setSnippetId] = useState<string | null>(null);
  const [activeEncounterId, setActiveEncounterId] = useState<string | null>(null);
  const [stagedMode, setStagedMode] = useState<SceneStagedDisplayMode>("none");
  const [stagedSnippetId, setStagedSnippetId] = useState<string | null>(null);

  const contextQuery = useQuery({
    queryKey: ["scene-context", props.selectedSceneId],
    queryFn: () => api.sceneContext(props.selectedSceneId!),
    enabled: Boolean(props.selectedSceneId)
  });
  const entitiesQuery = useQuery({
    queryKey: ["entities", props.selectedCampaignId],
    queryFn: () => api.entities(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const snippetsQuery = useQuery({
    queryKey: ["public-snippets", props.selectedCampaignId],
    queryFn: () => api.publicSnippets(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const encountersQuery = useQuery({
    queryKey: ["combat-encounters", props.selectedCampaignId],
    queryFn: () => api.combatEncounters(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });

  const context = contextQuery.data;
  const sceneEncounters = useMemo(
    () => (encountersQuery.data?.encounters ?? []).filter((encounter) => encounter.scene_id === props.selectedSceneId),
    [encountersQuery.data, props.selectedSceneId]
  );
  const linkedEntityIds = useMemo(() => new Set((context?.entities ?? []).map((link) => link.entity_id)), [context?.entities]);
  const linkedSnippetIds = useMemo(
    () => new Set((context?.public_snippets ?? []).map((link) => link.public_snippet_id)),
    [context?.public_snippets]
  );
  const availableEntities = (entitiesQuery.data?.entities ?? []).filter((entity) => !linkedEntityIds.has(entity.id));
  const availableSnippets = (snippetsQuery.data?.snippets ?? []).filter((snippet) => !linkedSnippetIds.has(snippet.id));

  useEffect(() => {
    if (!context) return;
    setActiveEncounterId(context.context.active_encounter_id);
    setStagedMode(context.context.staged_display_mode);
    setStagedSnippetId(context.context.staged_public_snippet_id);
  }, [context]);

  useEffect(() => {
    if (entityId && availableEntities.some((entity) => entity.id === entityId)) return;
    setEntityId(availableEntities[0]?.id ?? null);
  }, [availableEntities, entityId]);

  useEffect(() => {
    if (snippetId && availableSnippets.some((snippet) => snippet.id === snippetId)) return;
    setSnippetId(availableSnippets[0]?.id ?? null);
  }, [availableSnippets, snippetId]);

  function refreshContext(data?: unknown) {
    if (data) queryClient.setQueryData(["scene-context", props.selectedSceneId], data);
    void queryClient.invalidateQueries({ queryKey: ["scene-context", props.selectedSceneId] });
  }

  const activateScene = useMutation({
    mutationFn: () => api.activateScene(props.selectedSceneId!),
    onSuccess: (runtime) => {
      queryClient.setQueryData(["runtime"], runtime);
      void queryClient.invalidateQueries({ queryKey: ["runtime"] });
    }
  });
  const saveContext = useMutation({
    mutationFn: () =>
      api.patchSceneContext(props.selectedSceneId!, {
        active_encounter_id: activeEncounterId,
        staged_display_mode: stagedMode,
        staged_public_snippet_id: stagedMode === "public_snippet" ? stagedSnippetId : null
      }),
    onSuccess: refreshContext
  });
  const linkEntity = useMutation({
    mutationFn: () =>
      api.linkSceneEntity(props.selectedSceneId!, {
        entity_id: entityId!,
        role: entityRole,
        notes: entityLinkNotes
      }),
    onSuccess: (data) => {
      setEntityLinkNotes("");
      refreshContext(data);
    }
  });
  const unlinkEntity = useMutation({
    mutationFn: (linkId: string) => api.unlinkSceneEntity(linkId),
    onSuccess: refreshContext
  });
  const linkSnippet = useMutation({
    mutationFn: () => api.linkScenePublicSnippet(props.selectedSceneId!, { public_snippet_id: snippetId! }),
    onSuccess: refreshContext
  });
  const unlinkSnippet = useMutation({
    mutationFn: (linkId: string) => api.unlinkScenePublicSnippet(linkId),
    onSuccess: refreshContext
  });
  const publishStagedDisplay = useMutation({
    mutationFn: () => api.publishSceneStagedDisplay(props.selectedSceneId!),
    onSuccess: (state) => {
      queryClient.setQueryData(["player-display"], state);
      broadcastDisplayChange(state);
      void queryClient.invalidateQueries({ queryKey: ["player-display"] });
    }
  });

  if (!props.selectedCampaignId || !props.selectedSceneId) return <EmptyText text="Select a campaign and scene to stage scene context." />;

  const error =
    contextQuery.error ??
    entitiesQuery.error ??
    snippetsQuery.error ??
    encountersQuery.error ??
    activateScene.error ??
    saveContext.error ??
    linkEntity.error ??
    unlinkEntity.error ??
    linkSnippet.error ??
    unlinkSnippet.error ??
    publishStagedDisplay.error;

  return (
    <div className="scene-context-widget">
      <div className="party-section">
        <strong>{context?.scene.title ?? props.scenes.find((scene) => scene.id === props.selectedSceneId)?.title ?? "Selected scene"}</strong>
        <div className="status-grid">
          <InfoRow label="Runtime scene" value={props.runtime?.active_scene_title ?? "None"} />
          <InfoRow label="Active map" value={context?.active_map?.map.name ?? "None"} />
          <InfoRow label="Linked notes" value={String(context?.notes.length ?? 0)} />
          <InfoRow label="Active encounter" value={context?.active_encounter?.title ?? "None"} />
        </div>
        <button onClick={() => activateScene.mutate()} disabled={activateScene.isPending}>
          <Eye size={14} /> Activate privately
        </button>
      </div>

      <div className="party-section">
        <strong>Linked notes</strong>
        {(context?.notes ?? []).length > 0 ? (
          <EntityList items={context?.notes ?? []} selectedId={null} label={(note) => note.title} onSelect={() => undefined} />
        ) : (
          <EmptyText text="No notes are linked through note.scene_id." />
        )}
      </div>

      <div className="party-section">
        <strong>Linked entities</strong>
        <div className="asset-list">
          {(context?.entities ?? []).map((link) => (
            <div key={link.id} className="party-field-row">
              <span>
                <strong>{link.entity.display_name || link.entity.name}</strong>
                <small className="muted">
                  {link.role} · {link.entity.kind}
                </small>
              </span>
              <button onClick={() => unlinkEntity.mutate(link.id)} disabled={unlinkEntity.isPending} title="Unlink entity">
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>
        <div className="inline-form">
          <select value={entityId ?? ""} onChange={(event) => setEntityId(event.target.value || null)} aria-label="Scene entity link">
            <option value="">No available entity</option>
            {availableEntities.map((entity) => (
              <option key={entity.id} value={entity.id}>
                {entity.display_name || entity.name}
              </option>
            ))}
          </select>
          <button onClick={() => linkEntity.mutate()} disabled={!entityId || linkEntity.isPending}>
            <Plus size={14} /> Link
          </button>
        </div>
        <div className="inline-form">
          <select value={entityRole} onChange={(event) => setEntityRole(event.target.value as SceneEntityRole)} aria-label="Scene entity role">
            {sceneEntityRoles.map((role) => (
              <option key={role} value={role}>
                {role}
              </option>
            ))}
          </select>
          <input value={entityLinkNotes} onChange={(event) => setEntityLinkNotes(event.target.value)} placeholder="GM-only link note" />
        </div>
      </div>

      <div className="party-section">
        <strong>Linked public snippets</strong>
        <div className="asset-list">
          {(context?.public_snippets ?? []).map((link) => (
            <div key={link.id} className="party-field-row">
              <span>
                <strong>{link.snippet.title || "Untitled snippet"}</strong>
                <small className="muted">{link.snippet.body.slice(0, 60)}</small>
              </span>
              <button onClick={() => unlinkSnippet.mutate(link.id)} disabled={unlinkSnippet.isPending} title="Unlink snippet">
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>
        <div className="inline-form">
          <select value={snippetId ?? ""} onChange={(event) => setSnippetId(event.target.value || null)} aria-label="Scene public snippet link">
            <option value="">No available snippet</option>
            {availableSnippets.map((snippet) => (
              <option key={snippet.id} value={snippet.id}>
                {snippet.title || "Untitled snippet"}
              </option>
            ))}
          </select>
          <button onClick={() => linkSnippet.mutate()} disabled={!snippetId || linkSnippet.isPending}>
            <Plus size={14} /> Link
          </button>
        </div>
      </div>

      <div className="party-section">
        <strong>Staged public display</strong>
        <label className="check-row">
          Active encounter
          <select value={activeEncounterId ?? ""} onChange={(event) => setActiveEncounterId(event.target.value || null)}>
            <option value="">No active encounter</option>
            {sceneEncounters.map((encounter) => (
              <option key={encounter.id} value={encounter.id}>
                {encounter.title}
              </option>
            ))}
          </select>
        </label>
        <div className="inline-form">
          <select value={stagedMode} onChange={(event) => setStagedMode(event.target.value as SceneStagedDisplayMode)} aria-label="Staged display mode">
            {sceneDisplayModes.map((mode) => (
              <option key={mode} value={mode}>
                {mode}
              </option>
            ))}
          </select>
          <button onClick={() => saveContext.mutate()} disabled={saveContext.isPending}>
            Save staging
          </button>
        </div>
        {stagedMode === "public_snippet" ? (
          <select
            value={stagedSnippetId ?? ""}
            onChange={(event) => setStagedSnippetId(event.target.value || null)}
            aria-label="Staged public snippet"
          >
            <option value="">No staged snippet</option>
            {(context?.public_snippets ?? []).map((link) => (
              <option key={link.public_snippet_id} value={link.public_snippet_id}>
                {link.snippet.title || "Untitled snippet"}
              </option>
            ))}
          </select>
        ) : null}
        <button
          className="publish-staged-button"
          onClick={() => publishStagedDisplay.mutate()}
          disabled={stagedMode === "none" || publishStagedDisplay.isPending}
        >
          <Send size={14} /> Publish staged display
        </button>
      </div>
      {error ? <ErrorLine error={error} /> : null}
    </div>
  );
}

const assetKinds: AssetKind[] = ["handout_image", "map_image", "scene_image", "npc_portrait", "token_image", "item_image"];
const assetVisibilities: AssetVisibility[] = ["private", "public_displayable"];
const fitModes: DisplayFitMode[] = ["fit", "fill", "stretch", "actual_size"];
const entityKinds: EntityKind[] = ["pc", "npc", "creature", "location", "item", "handout", "faction", "vehicle", "generic"];
const customFieldTypes: CustomFieldType[] = ["short_text", "long_text", "number", "boolean", "select", "multi_select", "radio", "resource", "image"];
const partyLayouts: PartyLayout[] = ["compact", "standard", "wide"];
const combatStatuses: CombatEncounterStatus[] = ["active", "paused", "ended"];
const combatDispositions: CombatantDisposition[] = ["pc", "ally", "neutral", "enemy", "hazard", "other"];
const sceneDisplayModes: SceneStagedDisplayMode[] = [
  "none",
  "blackout",
  "intermission",
  "scene_title",
  "active_map",
  "initiative",
  "public_snippet"
];
const sceneEntityRoles: SceneEntityRole[] = ["featured", "supporting", "location", "clue", "threat", "other"];

function splitTags(value: string): string[] {
  return value
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);
}

function broadcastDisplayChange(state: PlayerDisplayState, targetWindow?: Window | null) {
  broadcastTransportMessage(makeTransportMessage("display-state-changed", "gm-control", state), targetWindow);
}

export function AssetLibraryWidget(props: SharedWidgetProps) {
  return <AssetLibraryScope key={props.selectedCampaignId ?? "no-campaign"} {...props} />;
}

function AssetLibraryScope(props: SharedWidgetProps) {
  const advanced = Boolean(props.advancedInterface);
  const queryClient = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [kind, setKind] = useState<AssetKind>("handout_image");
  const [visibility, setVisibility] = useState<AssetVisibility>("private");
  const [tags, setTags] = useState("");
  const [autoCreateMaps, setAutoCreateMaps] = useState(false);
  const [batchResults, setBatchResults] = useState<AssetBatchUploadResult[]>([]);
  const [caption, setCaption] = useState("");
  const [sentCaption, setSentCaption] = useState("");
  const [fitMode, setFitMode] = useState<DisplayFitMode>("fit");
  const [selectedAssetId, setSelectedAssetId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [search, setSearch] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  const assetsQuery = useQuery({
    queryKey: ["assets", props.selectedCampaignId],
    queryFn: () => api.assets(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const selectedAsset = assetsQuery.data?.find(asset => asset.id === selectedAssetId) ?? assetsQuery.data?.[0] ?? null;
  const upload = useMutation({
    mutationFn: () => api.uploadAssetsBatch(props.selectedCampaignId!, {
      files, kind, visibility, tags, auto_create_maps: kind === "map_image" && autoCreateMaps
    }),
    onSuccess: response => {
      void queryClient.invalidateQueries({ queryKey: ["assets", props.selectedCampaignId] });
      if (response.results.some(result => result.map)) void queryClient.invalidateQueries({ queryKey: ["maps", props.selectedCampaignId] });
      if (!mounted.current) return;
      setBatchResults(response.results);
      // Keep failed files selected so the GM can retry a partial batch.
      const failed = new Set(response.results.filter(result => result.error).map(result => result.filename));
      setFiles(current => current.filter(file => failed.has(file.name)));
      if (!failed.size) {
        setTags(""); setAdding(false);
        if (fileInput.current) fileInput.current.value = "";
      }
      const firstAsset = response.results.find(result => result.asset)?.asset;
      if (firstAsset) setSelectedAssetId(firstAsset.id);
    }
  });
  const allowDisplay = useMutation({
    mutationFn: () => api.setAssetVisibility(selectedAsset!.id, "public_displayable"),
    onSuccess: saved => queryClient.setQueryData<Asset[]>(["assets", saved.campaign_id], (old = []) => old.map(item => item.id === saved.id ? saved : item))
  });
  const sendImage = useMutation({
    mutationFn: (draft: { asset: Asset; caption: string; fit: DisplayFitMode }) => api.playerDisplayShowImage({
      asset_id: draft.asset.id, title: draft.asset.name, caption: draft.caption || null, fit_mode: draft.fit
    }),
    onSuccess: (state, draft) => {
      queryClient.setQueryData(["player-display"], state);
      broadcastDisplayChange(state);
      if (mounted.current) setSentCaption(draft.caption);
    }
  });
  useUnsavedChanges(files.length > 0 || tags.trim().length > 0 || caption !== sentCaption || upload.isPending, "изображение");
  const error = upload.error ?? sendImage.error ?? allowDisplay.error ?? assetsQuery.error;
  const visibleAssets = (assetsQuery.data ?? []).filter(asset => `${asset.name} ${asset.tags.join(" ")}`.toLocaleLowerCase().includes(search.toLocaleLowerCase()));
  if (!props.selectedCampaignId) return <EmptyText text="Избери кампания, за да добавиш изображения." />;

  const uploadForm = <form className="asset-form" onSubmit={event => { event.preventDefault(); if (files.length && !upload.isPending) upload.mutate(); }}>
    <fieldset disabled={upload.isPending} className="flow-fieldset">
      <div className="inline-form"><input ref={fileInput} aria-label="Asset files" type="file" accept="image/png,image/jpeg,image/webp" multiple onChange={event => setFiles(Array.from(event.target.files ?? []))} />
        <button type="submit" disabled={!files.length || upload.isPending}><Upload size={14} />{advanced ? "Upload" : upload.isPending ? "Качване…" : "Качи"}</button></div>
      {!advanced ? <label className="checkbox-row"><input type="checkbox" checked={visibility === "public_displayable"} onChange={event => setVisibility(event.target.checked ? "public_displayable" : "private")} />Може да се показва на играчите</label> : null}
      {advanced ? <>
        <input aria-label="Asset tags" value={tags} onChange={event => setTags(event.target.value)} placeholder="tags, comma separated" />
        <div className="inline-form"><select aria-label="Asset kind" value={kind} onChange={event => { const next = event.target.value as AssetKind; setKind(next); if (next !== "map_image") setAutoCreateMaps(false); }}>{assetKinds.map(value => <option key={value} value={value}>{value}</option>)}</select>
        <select aria-label="Asset visibility" value={visibility} onChange={event => setVisibility(event.target.value as AssetVisibility)}>{assetVisibilities.map(value => <option key={value} value={value}>{value}</option>)}</select></div>
        {kind === "map_image" ? <label className="checkbox-row"><input aria-label="Auto-create maps" type="checkbox" checked={autoCreateMaps} onChange={event => setAutoCreateMaps(event.target.checked)} />Auto-create maps</label> : null}
      </> : <p className="muted">Качването запазва изображението в кампанията. Показва се само когато натиснеш „Покажи на играчите“.</p>}
    </fieldset>
  </form>;

  return <div className="stack">
    {!advanced ? <div className="flow-actions"><button onClick={() => setAdding(!adding)} aria-expanded={adding}><Plus size={15} />Добави изображения</button>
      {(assetsQuery.data?.length ?? 0) > 0 ? <input aria-label="Търси изображения" placeholder="Търси изображение…" value={search} onChange={event => setSearch(event.target.value)} /> : null}</div> : null}
    {advanced || adding || assetsQuery.data?.length === 0 ? uploadForm : null}
    {batchResults.length ? <details className="upload-results" open={batchResults.some(result => result.error)}><summary>Резултат от качването</summary>{batchResults.map((result, index) => <div key={`${result.filename}:${index}`} className={result.error ? "upload-result error" : "upload-result"}>
      {result.error ? <AlertTriangle size={14} /> : <CheckCircle2 size={14} />}<span><strong>{result.filename}</strong><small>{result.error ? result.error.message : result.map ? `Uploaded · map created: ${result.map.name}` : `Uploaded · ${result.asset?.name ?? "asset"}`}</small></span>
    </div>)}</details> : null}
    {assetsQuery.isLoading ? <p role="status">Зареждане на изображенията…</p> : null}
    <div className={advanced ? "asset-list" : "flow-asset-grid"}>
      {visibleAssets.map(asset => <button key={asset.id} className={asset.id === selectedAsset?.id ? "asset-row selected" : "asset-row"} onClick={() => {
        if (asset.id === selectedAsset?.id || upload.isPending || sendImage.isPending || !confirmDiscardUnsavedChanges()) return;
        setSelectedAssetId(asset.id); setCaption(""); setSentCaption(""); setFitMode("fit");
      }}>
        {advanced ? <ImageIcon size={16} /> : <img loading="lazy" src={`/api/assets/${asset.id}/blob`} alt="" />}
        <span><strong>{asset.name}</strong><small>{advanced ? `${asset.visibility} · ${asset.width ?? "?"}x${asset.height ?? "?"} · ${formatBytes(asset.byte_size)}` : asset.visibility === "public_displayable" ? "Разрешено за играчите" : "Само за теб"}</small></span>
      </button>)}
    </div>
    {search && !visibleAssets.length ? <p className="muted">Няма изображения с това име.</p> : null}
    {selectedAsset ? <div className="flow-asset-selected">
      {!advanced ? <><h3>{selectedAsset.name}</h3><img className="flow-asset-preview" src={`/api/assets/${selectedAsset.id}/blob`} alt={selectedAsset.name} /></> : null}
      <details open={advanced || undefined}><summary>Надпис и размер на екрана</summary><div className="flow-asset-details">
        <label>Надпис за играчите<input aria-label="Public caption" value={caption} onChange={event => setCaption(event.target.value)} placeholder="Незадължителен надпис" /></label>
        <label>Размер<select value={fitMode} onChange={event => setFitMode(event.target.value as DisplayFitMode)} aria-label="Image fit mode">{fitModes.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
      </div></details>
      {selectedAsset.visibility !== "public_displayable" ? <div className="flow-actions"><p className="muted">Това изображение е само за теб.</p><button disabled={allowDisplay.isPending} onClick={() => allowDisplay.mutate()}>Разреши показване</button></div> : null}
      <button className="flow-primary" onClick={() => sendImage.mutate({ asset: selectedAsset, caption, fit: fitMode })} disabled={selectedAsset.visibility !== "public_displayable" || sendImage.isPending}><Send size={14} />{advanced ? "Send to player" : "Покажи на играчите"}</button>
      {sendImage.isSuccess ? <small role="status">Показано на екрана за играчите.</small> : null}
    </div> : null}
    {error ? <ErrorLine error={error} /> : null}
  </div>;
}

export function NotesWidget(props: SharedWidgetProps) {
  if (props.selectedCampaignId && props.workspaceReady === false) return <EmptyText text="Loading working context…" />;
  return <NotesScopeWidget key={`${props.selectedCampaignId}:${props.selectedSessionId}:${props.selectedSceneId}`} {...props} />;
}

function NotesScopeWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const advancedInterface = props.advancedInterface ?? false;
  const defaultNoteSessionId = advancedInterface ? null : props.selectedSessionId;
  const defaultNoteSceneId = advancedInterface ? null : props.selectedSceneId;
  const [creatingNote, setCreatingNote] = useState(false);
  const [publicEditorOpen, setPublicEditorOpen] = useState(false);
  const [publicReviewedFingerprint, setPublicReviewedFingerprint] = useState<string | null>(null);
  const noteBodyRef = useRef<HTMLTextAreaElement | null>(null);
  const [selectedNoteId, setSelectedNoteId] = useState<string | null>(null);
  const [selectedSnippetId, setSelectedSnippetId] = useState<string | null>(null);
  const [noteTitle, setNoteTitle] = useState("");
  const [noteBody, setNoteBody] = useState("");
  const [noteTags, setNoteTags] = useState("");
  const [noteSessionId, setNoteSessionId] = useState<string | null>(defaultNoteSessionId);
  const [noteSceneId, setNoteSceneId] = useState<string | null>(defaultNoteSceneId);
  const [noteAssetId, setNoteAssetId] = useState<string | null>(null);
  const [snippetTitle, setSnippetTitle] = useState("");
  const [snippetBody, setSnippetBody] = useState("");
  const [selectedNoteText, setSelectedNoteText] = useState("");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [sceneOnly, setSceneOnly] = useState(true);
  const [noteBaseline, setNoteBaseline] = useState<Note | null>(null);
  const [snippetBaseline, setSnippetBaseline] = useState<PublicSnippet | null>(null);

  const notesQuery = useQuery({
    queryKey: ["notes", props.selectedCampaignId],
    queryFn: () => api.notes(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const noteQuery = useQuery({
    queryKey: ["note", selectedNoteId],
    queryFn: () => api.note(selectedNoteId!),
    enabled: Boolean(selectedNoteId)
  });
  const snippetsQuery = useQuery({
    queryKey: ["public-snippets", props.selectedCampaignId],
    queryFn: () => api.publicSnippets(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const assetsQuery = useQuery({
    queryKey: ["assets", props.selectedCampaignId],
    queryFn: () => api.assets(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });

  const visibleNotes = useMemo(() => {
    const notes = notesQuery.data?.notes ?? [];
    if (!sceneOnly || !props.selectedSceneId) return notes;
    return notes.filter((note) => note.scene_id === props.selectedSceneId);
  }, [notesQuery.data, props.selectedSceneId, sceneOnly]);

  const noteDirty = noteBaseline
    ? noteTitle !== noteBaseline.title || noteBody !== noteBaseline.private_body || noteTags !== noteBaseline.tags.join(", ") ||
      noteSessionId !== noteBaseline.session_id || noteSceneId !== noteBaseline.scene_id || noteAssetId !== noteBaseline.asset_id
    : Boolean(noteTitle || noteBody || noteTags || noteSessionId !== defaultNoteSessionId || noteSceneId !== defaultNoteSceneId || noteAssetId);
  const snippetDirty = snippetTitle !== (snippetBaseline?.title ?? "") || snippetBody !== (snippetBaseline?.body ?? "");
  const noteDraftStatus = useUnsavedChanges(noteDirty || Boolean(importFile), "Private note");
  const snippetDraftStatus = useUnsavedChanges(snippetDirty, "Public snippet");
  const noteFingerprint = JSON.stringify([noteTitle, noteBody, noteTags, noteSessionId, noteSceneId, noteAssetId]);
  const snippetFingerprint = JSON.stringify([snippetTitle, snippetBody, selectedNoteId]);
  const latestNoteDraft = useRef({ targetId: selectedNoteId, fingerprint: noteFingerprint, file: importFile });
  const latestSnippetDraft = useRef({ targetId: selectedSnippetId, fingerprint: snippetFingerprint });
  latestNoteDraft.current = { targetId: selectedNoteId, fingerprint: noteFingerprint, file: importFile };
  latestSnippetDraft.current = { targetId: selectedSnippetId, fingerprint: snippetFingerprint };
  type NoteSubmission = typeof latestNoteDraft.current;
  type SnippetSubmission = typeof latestSnippetDraft.current & { body?: string };

  function loadNoteDraft(note: Note) {
    setCreatingNote(false);
    setNoteBaseline(note);
    setNoteTitle(note.title);
    setNoteBody(note.private_body);
    setNoteTags(note.tags.join(", "));
    setNoteSessionId(note.session_id);
    setNoteSceneId(note.scene_id);
    setNoteAssetId(note.asset_id);
    setSelectedNoteText("");
  }

  function loadSnippetDraft(snippet: PublicSnippet) {
    setPublicReviewedFingerprint(null);
    setSnippetBaseline(snippet);
    setSnippetTitle(snippet.title ?? "");
    setSnippetBody(snippet.body);
  }

  useEffect(() => {
    if (creatingNote) return;
    const notes = visibleNotes;
    if (selectedNoteId && notes.some((note) => note.id === selectedNoteId)) return;
    if (noteDirty || importFile) return;
    setSelectedNoteId(notes[0]?.id ?? null);
  }, [selectedNoteId, visibleNotes, noteDirty, importFile, creatingNote]);

  useEffect(() => {
    const snippets = snippetsQuery.data?.snippets ?? [];
    if (selectedSnippetId && snippets.some((snippet) => snippet.id === selectedSnippetId)) return;
    if (snippetDirty) return;
    setSelectedSnippetId(snippets[0]?.id ?? null);
  }, [selectedSnippetId, snippetsQuery.data, snippetDirty]);

  useEffect(() => {
    if (!noteQuery.data) return;
    if (noteBaseline?.id === noteQuery.data.id && noteDirty) {
      setNoteBaseline(noteQuery.data);
      return;
    }
    loadNoteDraft(noteQuery.data);
  }, [noteQuery.data]);

  const selectedSnippet = useMemo(
    () => snippetsQuery.data?.snippets.find((snippet) => snippet.id === selectedSnippetId) ?? null,
    [selectedSnippetId, snippetsQuery.data]
  );

  useEffect(() => {
    if (!selectedSnippet) return;
    if (snippetBaseline?.id === selectedSnippet.id && snippetDirty) {
      setSnippetBaseline(selectedSnippet);
      return;
    }
    loadSnippetDraft(selectedSnippet);
  }, [selectedSnippet]);

  function refreshNotes(note: Note, submitted: NoteSubmission) {
    queryClient.setQueryData(["note", note.id], note);
    queryClient.setQueryData<Awaited<ReturnType<typeof api.notes>>>(["notes", note.campaign_id], (previous) => ({
      notes: [note, ...(previous?.notes ?? []).filter((item) => item.id !== note.id)],
      updated_at: note.updated_at
    }));
    const current = latestNoteDraft.current;
    if (current.targetId === submitted.targetId) {
      if (current.fingerprint === submitted.fingerprint && current.file === submitted.file) {
        setSelectedNoteId(note.id);
        loadNoteDraft(note);
        if (!advancedInterface && sceneOnly && props.selectedSceneId && note.scene_id !== props.selectedSceneId) setSceneOnly(false);
      } else if (current.targetId === note.id) {
        // The response saved an earlier draft of this record. Keep newer typing dirty.
        setNoteBaseline(note);
      }
    }
    void queryClient.invalidateQueries({ queryKey: ["notes", note.campaign_id] });
  }

  function refreshSnippets(snippet: PublicSnippet, submitted: SnippetSubmission) {
    queryClient.setQueryData<Awaited<ReturnType<typeof api.publicSnippets>>>(["public-snippets", snippet.campaign_id], (previous) => ({
      snippets: [snippet, ...(previous?.snippets ?? []).filter((item) => item.id !== snippet.id)],
      updated_at: snippet.updated_at
    }));
    const current = latestSnippetDraft.current;
    if (current.targetId === submitted.targetId) {
      if (current.fingerprint === submitted.fingerprint) {
        setSelectedSnippetId(snippet.id);
        loadSnippetDraft(snippet);
      } else if (current.targetId === snippet.id) {
        setSnippetBaseline(snippet);
      }
    }
    void queryClient.invalidateQueries({ queryKey: ["public-snippets", snippet.campaign_id] });
  }

  const createNote = useMutation({
    mutationFn: (_submitted: NoteSubmission) =>
      api.createNote(props.selectedCampaignId!, {
        title: noteTitle || "Untitled note",
        private_body: noteBody,
        tags: splitTags(noteTags),
        session_id: noteSessionId,
        scene_id: advancedInterface ? noteSceneId ?? (sceneOnly ? props.selectedSceneId : null) : noteSceneId,
        asset_id: noteAssetId
      }),
    onSuccess: refreshNotes
  });
  const saveNote = useMutation({
    mutationFn: (submitted: NoteSubmission) =>
      api.patchNote(submitted.targetId!, {
        title: noteTitle,
        private_body: noteBody,
        tags: splitTags(noteTags),
        session_id: noteSessionId,
        scene_id: noteSceneId,
        asset_id: noteAssetId
      }),
    onSuccess: refreshNotes
  });
  const uploadNote = useMutation({
    mutationFn: (submitted: NoteSubmission) =>
      api.importNoteUpload(props.selectedCampaignId!, {
        file: submitted.file!,
        title: noteTitle,
        tags: noteTags,
        session_id: noteSessionId,
        scene_id: advancedInterface ? noteSceneId ?? (sceneOnly ? props.selectedSceneId : null) : noteSceneId,
        asset_id: noteAssetId
      }),
    onSuccess: (note, submitted) => {
      const current = latestNoteDraft.current;
      if (current.targetId === submitted.targetId && current.fingerprint === submitted.fingerprint && current.file === submitted.file) {
        setImportFile(null);
      }
      refreshNotes(note, submitted);
    }
  });
  const createSnippet = useMutation({
    mutationFn: (submitted: SnippetSubmission) =>
      api.createPublicSnippet(props.selectedCampaignId!, {
        note_id: selectedNoteId,
        title: snippetTitle || noteTitle || null,
        body: submitted.body ?? snippetBody,
        format: "markdown"
      }),
    onSuccess: refreshSnippets
  });
  const saveSnippet = useMutation({
    mutationFn: async (submitted: SnippetSubmission) => {
      const payload = { title: snippetTitle || null, body: snippetBody, format: "markdown" as const };
      if (selectedSnippet?.creation_source !== "llm_scribe") {
        return api.patchPublicSnippet(submitted.targetId!, payload);
      }
      const scan = await api.scanPublicSafetyWarnings(props.selectedCampaignId!, { title: payload.title, body_markdown: payload.body });
      if (scan.ack_required && !window.confirm("Public-safety warnings were found for this LLM-sourced snippet. Save anyway?")) {
        throw new Error("Public snippet save cancelled");
      }
      return api.patchPublicSnippet(submitted.targetId!, {
        ...payload,
        warning_content_hash: scan.content_hash,
        warning_ack_content_hash: scan.content_hash
      });
    },
    onSuccess: refreshSnippets
  });
  const publishSnippet = useMutation({
    mutationFn: () => {
      if (snippetDirty || saveSnippet.isPending || snippetBaseline?.id !== selectedSnippetId) throw new Error("Save snippet changes before publishing.");
      if (!advancedInterface && publicReviewedFingerprint !== `${selectedSnippetId}:${snippetFingerprint}`) throw new Error("Прегледайте точния текст преди показване.");
      return api.playerDisplayShowSnippet(selectedSnippetId!);
    },
    onSuccess: (state) => {
      queryClient.setQueryData(["player-display"], state);
      broadcastDisplayChange(state);
      void queryClient.invalidateQueries({ queryKey: ["player-display"] });
    }
  });

  function updateSelectedText() {
    const element = noteBodyRef.current;
    if (!element) return;
    const text = element.value.slice(element.selectionStart, element.selectionEnd);
    setSelectedNoteText(text);
  }

  function readSelectedNoteText(): string {
    const element = noteBodyRef.current;
    if (!element) return "";
    return element.value.slice(element.selectionStart, element.selectionEnd);
  }

  function newNoteDraft() {
    if ((noteDirty || importFile) && !confirmDiscardUnsavedChanges()) return;
    setCreatingNote(true);
    setSelectedNoteId(null);
    setNoteBaseline(null);
    setNoteTitle("");
    setNoteBody("");
    setNoteTags("");
    setNoteSessionId(defaultNoteSessionId);
    setNoteSceneId(defaultNoteSceneId);
    setNoteAssetId(null);
    setImportFile(null);
    setSelectedNoteText("");
  }

  if (!props.selectedCampaignId) return <EmptyText text="Select a campaign to manage notes." />;

  const error =
    notesQuery.error ??
    noteQuery.error ??
    snippetsQuery.error ??
    assetsQuery.error ??
    createNote.error ??
    saveNote.error ??
    uploadNote.error ??
    createSnippet.error ??
    saveSnippet.error ??
    publishSnippet.error;

  return (
    <div className={`notes-widget ${advancedInterface ? "" : "notes-everyday"}`}>
      <div className="notes-columns">
        <div className="notes-list">
          <div className="section-heading">
            <strong>{advancedInterface ? "Notes" : "Бележки"}</strong>
            {!advancedInterface ? <button onClick={newNoteDraft}><Plus size={14} /> Нова бележка</button> : null}
            <label className="checkbox-row">
              <input type="checkbox" checked={sceneOnly} onChange={(event) => {
                if (noteDirty && !confirmDiscardUnsavedChanges()) return;
                setSceneOnly(event.target.checked);
              }} />
              {advancedInterface ? "Scene" : "Само тази сцена"}
            </label>
          </div>
          <EntityList
            items={visibleNotes}
            selectedId={selectedNoteId}
            label={(note) => note.title}
            onSelect={(note) => {
              if (note.id !== selectedNoteId && noteDirty && !confirmDiscardUnsavedChanges()) return;
              setCreatingNote(false);
              setSelectedNoteId(note.id);
            }}
          />
        </div>
        {advancedInterface || publicEditorOpen ? <div className="notes-list">
          <strong>{advancedInterface ? "Public snippets" : "Текстове за играчите"}</strong>
          <EntityList
            items={snippetsQuery.data?.snippets ?? []}
            selectedId={selectedSnippetId}
            label={(snippet) => snippet.title || "Untitled snippet"}
            onSelect={(snippet) => {
              if (snippet.id !== selectedSnippetId && snippetDirty && !confirmDiscardUnsavedChanges()) return;
              setSelectedSnippetId(snippet.id);
            }}
          />
        </div> : null}
      </div>

      <div className="notes-editor">
        <p className="muted" role="status">{noteDraftStatus}</p>
        <label>
          <span>{advancedInterface ? "Note title" : "Заглавие"}</span>
          <input aria-label="Note title" value={noteTitle} onChange={(event) => setNoteTitle(event.target.value)} placeholder={advancedInterface ? "Private note title" : "Заглавие на личната бележка"} />
        </label>
        <details className="note-metadata" open={advancedInterface || undefined}>
        <summary>{advancedInterface ? "Note properties" : "Свържи с… · етикети и материал"}</summary>
        <label>
          <span>Tags</span>
          <input value={noteTags} onChange={(event) => setNoteTags(event.target.value)} placeholder="private, clue" />
        </label>
        <div className="note-link-grid">
          <label>
            <span>Session</span>
            <select value={noteSessionId ?? ""} onChange={(event) => setNoteSessionId(event.target.value || null)} aria-label="Note session link">
              <option value="">No session</option>
              {props.sessions.map((session) => (
                <option key={session.id} value={session.id}>
                  {session.title}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Scene</span>
            <select value={noteSceneId ?? ""} onChange={(event) => setNoteSceneId(event.target.value || null)} aria-label="Note scene link">
              <option value="">No scene</option>
              {props.scenes.map((scene) => (
                <option key={scene.id} value={scene.id}>
                  {scene.title}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Asset</span>
            <select value={noteAssetId ?? ""} onChange={(event) => setNoteAssetId(event.target.value || null)} aria-label="Note asset link">
              <option value="">No asset</option>
              {(assetsQuery.data ?? []).map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        {!advancedInterface ? <div className="token-actions"><button onClick={() => { setNoteSessionId(null); setNoteSceneId(null); }}>За цялата кампания</button><button onClick={() => { setNoteSessionId(props.selectedSessionId); setNoteSceneId(props.selectedSceneId); }}>Към текущата сесия и сцена</button></div> : null}
        </details>
        {!advancedInterface ? <p className="muted">{noteSceneId ? "Бележка към сцената" : noteSessionId ? "Бележка към сесията" : "Обща бележка за кампанията"} · Личният текст остава само за водещия.</p> : null}
        <textarea
          ref={noteBodyRef}
          value={noteBody}
          onChange={(event) => setNoteBody(event.target.value)}
          onSelect={updateSelectedText}
          onKeyUp={updateSelectedText}
          onMouseUp={updateSelectedText}
          placeholder={advancedInterface ? "Private GM note. Select safe text to snapshot as public snippet." : "Планове, идеи и бележки за играта…"}
          aria-label="Private note body"
        />
        <div className="token-actions">
          {advancedInterface ? <button onClick={() => createNote.mutate(latestNoteDraft.current)} disabled={!noteTitle.trim() || createNote.isPending}>
            <Plus size={14} /> New note
          </button> : null}
          <button onClick={() => selectedNoteId || advancedInterface ? saveNote.mutate(latestNoteDraft.current) : createNote.mutate(latestNoteDraft.current)} disabled={(Boolean(selectedNoteId) && noteBaseline?.id !== selectedNoteId) || (advancedInterface && !selectedNoteId) || !noteTitle.trim() || saveNote.isPending || createNote.isPending}>
            {advancedInterface ? "Save note" : "Запази бележката"}
          </button>
          {!advancedInterface ? <button onClick={() => setPublicEditorOpen((open) => !open)} aria-expanded={publicEditorOpen}>Подготви текст за играчите</button> : null}
        </div>
      </div>

      <details className="note-import-details" open={advancedInterface || undefined}>
      <summary>{advancedInterface ? "Import note" : "Импорт от файл"}</summary>
      <div className="note-imports">
        <div className="inline-form">
          <input aria-label="Markdown note file" type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" onChange={(event) => setImportFile(event.target.files?.[0] ?? null)} />
          <button onClick={() => uploadNote.mutate(latestNoteDraft.current)} disabled={!importFile || uploadNote.isPending}>
            <Upload size={14} /> Import file
          </button>
        </div>
      </div>
      </details>

      {advancedInterface || publicEditorOpen ? <div className="snippet-editor">
        {!advancedInterface ? <><h3>Текст за играчите</h3><p className="muted">Това е отделен текст. Личната бележка не се показва. Изберете безопасен откъс от нея или напишете текста тук; запазете и прегледайте точния вариант преди показване.</p></> : null}
        {selectedSnippet?.safety_warnings.length ? <div className="muted-block" role="alert"><strong>Предупреждения за този текст</strong>{selectedSnippet.safety_warnings.map((warning, index) => <p key={index}>{String(warning.message ?? warning.code ?? "Прегледайте текста за тайни.")}</p>)}</div> : null}
        <p className="muted" role="status">{snippetDraftStatus}</p>
        <label>
          <span>{advancedInterface ? "Snippet title" : "Заглавие за играчите"}</span>
          <input aria-label="Snippet title" value={snippetTitle} onChange={(event) => { setSnippetTitle(event.target.value); setPublicReviewedFingerprint(null); }} placeholder={advancedInterface ? "Public title" : "Заглавие"} />
        </label>
        <textarea
          value={snippetBody}
          onChange={(event) => { setSnippetBody(event.target.value); setPublicReviewedFingerprint(null); }}
          placeholder={advancedInterface ? "Public snippet body only" : "Само текстът, който играчите могат да видят"}
          aria-label="Public snippet body"
        />
        <div className="token-actions">
          <button onClick={() => createSnippet.mutate(latestSnippetDraft.current)} disabled={!snippetBody.trim() || createSnippet.isPending}>
            {advancedInterface ? "Create snippet" : "Запази като нов текст"}
          </button>
          <button
            onClick={() => {
              const text = readSelectedNoteText();
              setSelectedNoteText(text);
              if (text.trim()) createSnippet.mutate({ ...latestSnippetDraft.current, body: text });
            }}
            disabled={!selectedNoteId || createSnippet.isPending}
          >
            {advancedInterface ? "Copy selection to snippet" : "Запази избрания откъс като нов текст"}
          </button>
          <button onClick={() => saveSnippet.mutate(latestSnippetDraft.current)} disabled={!selectedSnippetId || !snippetBody.trim() || saveSnippet.isPending}>
            {advancedInterface ? "Save snippet" : "Запази текста"}
          </button>
          <button onClick={() => publishSnippet.mutate()} disabled={!selectedSnippetId || snippetBaseline?.id !== selectedSnippetId || snippetDirty || saveSnippet.isPending || publishSnippet.isPending || (!advancedInterface && publicReviewedFingerprint !== `${selectedSnippetId}:${snippetFingerprint}`)}>
            <Send size={14} /> {advancedInterface ? "Publish" : "Покажи на играчите"}
          </button>
        </div>
        <div className="snippet-preview" aria-label="Public snippet preview">
          <span className="muted">{advancedInterface ? (snippetDirty ? "Unsaved preview. Save snippet before publishing this text." : "Saved preview. Publish sends this text to the player display.") : (snippetDirty ? "Незаписан преглед. Запазете текста преди показване." : "Точният записан текст за играчите. Показването ще замени текущия им екран.")}</span>
          <SafeMarkdownRenderer body={snippetBody} />
        </div>
        {!advancedInterface ? <label className="checkbox-row"><input type="checkbox" checked={publicReviewedFingerprint === `${selectedSnippetId}:${snippetFingerprint}`} disabled={snippetDirty || !selectedSnippetId} onChange={(event) => setPublicReviewedFingerprint(event.target.checked ? `${selectedSnippetId}:${snippetFingerprint}` : null)} /> Прегледах точния записан текст и е безопасен за играчите.</label> : null}
      </div> : null}
      {selectedNoteText.trim() ? <p className="muted">Selected text ready: {selectedNoteText.length} characters.</p> : null}
      {error ? <ErrorLine error={error} /> : null}
    </div>
  );
}

function fieldValueToDraft(field: CustomFieldDefinition, value: unknown): string {
  if (value === null || value === undefined) return "";
  if (field.field_type === "resource" && typeof value === "object") {
    const resource = value as { current?: unknown; max?: unknown };
    return `${resource.current ?? ""}/${resource.max ?? ""}`;
  }
  if (field.field_type === "multi_select" && Array.isArray(value)) return value.join(", ");
  return String(value);
}

function draftToFieldValue(field: CustomFieldDefinition, draft: string): unknown | null {
  const value = draft.trim();
  if (!value) return null;
  if (field.field_type === "number") return Number(value);
  if (field.field_type === "boolean") return value === "true";
  if (field.field_type === "multi_select") return splitTags(value);
  if (field.field_type === "resource") {
    const [current, maximum] = value.split("/");
    return { current: Number(current || 0), max: maximum ? Number(maximum) : undefined };
  }
  return value;
}

function formatPartyValue(value: unknown): string {
  if (value === null || value === undefined) return "";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") {
    const resource = value as { current?: unknown; max?: unknown };
    if ("current" in resource) return resource.max === undefined || resource.max === null ? String(resource.current) : `${resource.current}/${resource.max}`;
    return JSON.stringify(value);
  }
  return String(value);
}

function StatusBadge({ label, tone = "" }: { label: string; tone?: "danger" | "warn" | "ok" | "" }) {
  return <span className={`mini-badge ${tone}`}>{label}</span>;
}

export function AdventureWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const advanced = props.advancedInterface === true;
  const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
  const [selectedSectionId, setSelectedSectionId] = useState<string | null>(null);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importTitle, setImportTitle] = useState("");
  const [sourceTitle, setSourceTitle] = useState("");
  const [searchText, setSearchText] = useState("");
  const [spineProviderId, setSpineProviderId] = useState<string | null>(null);
  const [selectedPrepPacketId, setSelectedPrepPacketId] = useState<string | null>(null);
  const [selectedPrepDraftId, setSelectedPrepDraftId] = useState<string | null>(null);
  const [draftBlockEdits, setDraftBlockEdits] = useState<Record<string, { title: string; body_markdown: string }>>({});
  const [selectedDraftBlockIds, setSelectedDraftBlockIds] = useState<Record<string, boolean>>({});
  const [showArchivedSavedPrep, setShowArchivedSavedPrep] = useState(false);
  const [selectedMergedPacketId, setSelectedMergedPacketId] = useState<string | null>(null);
  const [selectedSessionPrepDraftId, setSelectedSessionPrepDraftId] = useState<string | null>(null);
  const [sessionPrepBlockEdits, setSessionPrepBlockEdits] = useState<Record<string, { title: string; body_markdown: string }>>({});
  const [selectedSessionPrepBlockIds, setSelectedSessionPrepBlockIds] = useState<Record<string, boolean>>({});
  const [showArchivedSavedSessionPrep, setShowArchivedSavedSessionPrep] = useState(false);
  const [mergeScopeKind, setMergeScopeKind] = useState<"campaign" | "session" | "scene">("campaign");
  const [mergeIncludeRecaps, setMergeIncludeRecaps] = useState(false);
  const [mergeIncludeTranscript, setMergeIncludeTranscript] = useState(false);
  const [mergeIncludeNotes, setMergeIncludeNotes] = useState(false);
  const [mergeIncludePlanning, setMergeIncludePlanning] = useState(false);
  const [mergeIncludeStaleSavedPrep, setMergeIncludeStaleSavedPrep] = useState(false);
  const [selectedMergeSavedPrepIds, setSelectedMergeSavedPrepIds] = useState<Record<string, boolean>>({});
  const [selectedMergeMemoryIds, setSelectedMergeMemoryIds] = useState<Record<string, boolean>>({});
  const [selectedMergeRecapIds, setSelectedMergeRecapIds] = useState<Record<string, boolean>>({});
  const [selectedMergeNoteIds, setSelectedMergeNoteIds] = useState<Record<string, boolean>>({});
  const [selectedMergePlanningIds, setSelectedMergePlanningIds] = useState<Record<string, boolean>>({});

  const sourcesQuery = useQuery({
    queryKey: ["adventure-sources", props.selectedCampaignId],
    queryFn: () => api.adventureSources(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const selectedSource = useMemo(
    () => sourcesQuery.data?.sources.find((source) => source.id === selectedSourceId) ??
      sourcesQuery.data?.sources.find(s=>s.title===(language==="bg"?bgTitle:bookTitle)) ?? sourcesQuery.data?.sources[0] ?? null,
    [selectedSourceId, sourcesQuery.data]
  );
  const writtenAdventure = [bookTitle,bgTitle,"Призмир · бележки на водещия"].includes(selectedSource?.title??"");
  const castNames = useQuery({
    queryKey: ["party-names", props.selectedCampaignId],
    queryFn: () => api.partyNames(props.selectedCampaignId!),
    enabled: writtenAdventure && !!props.selectedCampaignId
  });
  const readerText = (s:string) => writtenAdventure ? withNames(s,castNames.data?.names) : s;
  const sourceQuery = useQuery({
    queryKey: ["adventure-source", props.selectedCampaignId, selectedSource?.id],
    queryFn: () => api.adventureSource(props.selectedCampaignId!, selectedSource!.id),
    enabled: Boolean(props.selectedCampaignId && selectedSource?.id)
  });
  const searchQuery = useQuery({
    queryKey: ["adventure-section-search", props.selectedCampaignId, selectedSource?.id, searchText],
    queryFn: () => api.searchAdventureSections(props.selectedCampaignId!, selectedSource!.id, searchText),
    enabled: Boolean(props.selectedCampaignId && selectedSource?.id && searchText.trim()),
    gcTime: 0
  });
  const sectionQuery = useQuery({
    queryKey: ["adventure-section", props.selectedCampaignId, selectedSectionId],
    queryFn: () => api.adventureSection(props.selectedCampaignId!, selectedSectionId!),
    enabled: Boolean(props.selectedCampaignId && selectedSectionId),
    gcTime: 0
  });
  const providersQuery = useQuery({ queryKey: ["llm-provider-profiles"], queryFn: api.llmProviderProfiles });
  const spineProvider = useMemo(
    () => providersQuery.data?.profiles?.find((profile) => profile.id === spineProviderId) ?? providersQuery.data?.profiles?.[0] ?? null,
    [providersQuery.data, spineProviderId]
  );
  const spineQuery = useQuery({
    queryKey: ["adventure-spine", props.selectedCampaignId, selectedSource?.id, spineProvider?.id],
    queryFn: () => api.adventureSpine(props.selectedCampaignId!, selectedSource!.id, spineProvider?.id ?? null),
    enabled: Boolean(props.selectedCampaignId && selectedSource?.id && selectedSource.lifecycle_status === "established")
  });
  const dependencyQuery = useQuery({
    queryKey: ["adventure-dependencies", props.selectedCampaignId, selectedSource?.id, spineProvider?.id],
    queryFn: () => api.adventureDependencies(props.selectedCampaignId!, selectedSource!.id, spineProvider?.id ?? null),
    enabled: Boolean(advanced && props.selectedCampaignId && selectedSource?.id && selectedSource.lifecycle_status === "established")
  });
  const progressQuery = useQuery({
    queryKey: ["adventure-progress", props.selectedCampaignId, selectedSource?.id],
    queryFn: () => api.adventureProgress(props.selectedCampaignId!, selectedSource!.id),
    enabled: Boolean(props.selectedCampaignId && selectedSource?.id && selectedSource.lifecycle_status === "established"),
    gcTime: 0
  });
  const prepPacketLatestQuery = useQuery({
    queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id],
    queryFn: () => api.latestPrepContextPacket(props.selectedCampaignId!, selectedSource!.id),
    enabled: Boolean(advanced && props.selectedCampaignId && selectedSource?.id && selectedSource.lifecycle_status === "established"),
    retry: false,
    gcTime: 0
  });
  const prepPacketDetailQuery = useQuery({
    queryKey: ["prep-context-packet-detail", props.selectedCampaignId, selectedPrepPacketId],
    queryFn: () => api.prepContextPacket(props.selectedCampaignId!, selectedPrepPacketId!),
    enabled: Boolean(advanced && props.selectedCampaignId && selectedPrepPacketId),
    retry: false,
    gcTime: 0
  });
  const activePrepPacketId = selectedPrepPacketId ?? prepPacketLatestQuery.data?.id ?? null;
  const prepDraftLatestQuery = useQuery({
    queryKey: ["prep-draft-latest", props.selectedCampaignId, activePrepPacketId],
    queryFn: () => api.latestPrepDraft(props.selectedCampaignId!, activePrepPacketId!),
    enabled: Boolean(advanced && props.selectedCampaignId && activePrepPacketId),
    retry: false,
    gcTime: 0
  });
  const prepDraftDetailQuery = useQuery({
    queryKey: ["prep-draft-detail", props.selectedCampaignId, selectedPrepDraftId],
    queryFn: () => api.prepDraft(props.selectedCampaignId!, selectedPrepDraftId!),
    enabled: Boolean(advanced && props.selectedCampaignId && selectedPrepDraftId),
    retry: false,
    gcTime: 0
  });
  const savedPrepBlocksQuery = useQuery({
    queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id, showArchivedSavedPrep],
    queryFn: () => api.savedPrepBlocks(props.selectedCampaignId!, selectedSource!.id, showArchivedSavedPrep),
    enabled: Boolean(props.selectedCampaignId && selectedSource?.id && selectedSource.lifecycle_status === "established"),
    retry: false,
    gcTime: 0
  });
  const mergeScopeSessionId = mergeScopeKind === "campaign" ? null : props.selectedSessionId;
  const mergeScopeSceneId = mergeScopeKind === "scene" ? props.selectedSceneId : null;
  const mergeScopeValid =
    mergeScopeKind === "campaign" ||
    (mergeScopeKind === "session" && Boolean(props.selectedSessionId)) ||
    (mergeScopeKind === "scene" && Boolean(props.selectedSceneId));
  const mergeMemoryQuery = useQuery({
    queryKey: ["memory-entries", props.selectedCampaignId, mergeScopeKind === "campaign" ? null : props.selectedSessionId],
    queryFn: () => api.memoryEntries(props.selectedCampaignId!, mergeScopeKind === "campaign" ? null : props.selectedSessionId),
    enabled: Boolean(advanced && props.selectedCampaignId),
    retry: false
  });
  const mergeRecapsQuery = useQuery({
    queryKey: ["session-recaps", props.selectedCampaignId, mergeScopeKind === "campaign" ? null : props.selectedSessionId],
    queryFn: () => api.sessionRecaps(props.selectedCampaignId!, mergeScopeKind === "campaign" ? null : props.selectedSessionId),
    enabled: Boolean(advanced && props.selectedCampaignId && (mergeScopeKind === "campaign" || props.selectedSessionId)),
    retry: false
  });
  const mergeNotesQuery = useQuery({
    queryKey: ["notes", props.selectedCampaignId],
    queryFn: () => api.notes(props.selectedCampaignId!),
    enabled: Boolean(advanced && props.selectedCampaignId),
    retry: false
  });
  const mergePlanningQuery = useQuery({
    queryKey: ["planning-markers", props.selectedCampaignId],
    queryFn: () => api.planningMarkers(props.selectedCampaignId!),
    enabled: Boolean(advanced && props.selectedCampaignId),
    retry: false
  });
  const mergedLatestByScopeQuery = useQuery({
    queryKey: ["prep-merged-context-latest", props.selectedCampaignId, selectedSource?.id, mergeScopeKind, mergeScopeSessionId, mergeScopeSceneId],
    queryFn: () => api.latestPrepMergedContextPacket(props.selectedCampaignId!, selectedSource!.id, mergeScopeKind, mergeScopeSessionId, mergeScopeSceneId),
    enabled: Boolean(advanced && props.selectedCampaignId && selectedSource?.id && selectedSource.lifecycle_status === "established" && mergeScopeValid),
    retry: false,
    gcTime: 0
  });
  const mergedPacketDetailQuery = useQuery({
    queryKey: ["prep-merged-context-detail", props.selectedCampaignId, selectedMergedPacketId],
    queryFn: () => api.prepMergedContextPacket(props.selectedCampaignId!, selectedMergedPacketId!),
    enabled: Boolean(advanced && props.selectedCampaignId && selectedMergedPacketId),
    retry: false,
    gcTime: 0
  });
  const activeMergedPacketId = selectedMergedPacketId ?? mergedLatestByScopeQuery.data?.id ?? null;
  const sessionPrepLatestQuery = useQuery({
    queryKey: ["session-prep-draft-latest", props.selectedCampaignId, activeMergedPacketId],
    queryFn: () => api.latestSessionPrepDraft(props.selectedCampaignId!, activeMergedPacketId!),
    enabled: Boolean(advanced && props.selectedCampaignId && activeMergedPacketId),
    retry: false,
    gcTime: 0
  });
  const sessionPrepDraftDetailQuery = useQuery({
    queryKey: ["session-prep-draft-detail", props.selectedCampaignId, selectedSessionPrepDraftId],
    queryFn: () => api.sessionPrepDraft(props.selectedCampaignId!, selectedSessionPrepDraftId!),
    enabled: Boolean(advanced && props.selectedCampaignId && selectedSessionPrepDraftId),
    retry: false,
    gcTime: 0
  });
  const savedSessionPrepBlocksQuery = useQuery({
    queryKey: ["saved-session-prep-blocks", props.selectedCampaignId, selectedSource?.id, showArchivedSavedSessionPrep],
    queryFn: () => api.savedSessionPrepBlocks(props.selectedCampaignId!, selectedSource!.id, showArchivedSavedSessionPrep),
    enabled: Boolean(props.selectedCampaignId && selectedSource?.id && selectedSource.lifecycle_status === "established"),
    retry: false,
    gcTime: 0
  });

  const prepSessionId = mergedPacketDetailQuery.data?.session_id ?? mergedLatestByScopeQuery.data?.session_id ?? null;
  const prepSessionProvider = props.sessions.find(item => item.id === prepSessionId)?.ai_provider;
  const sessionPrepProvider = prepSessionProvider ? sessionProviderProfile(prepSessionProvider) : spineProvider;

  useEffect(() => {
    if (!selectedSource && sourcesQuery.data?.sources[0]) {
      setSelectedSourceId(sourcesQuery.data.sources[0].id);
    }
  }, [selectedSource, sourcesQuery.data]);

  useEffect(() => {
    setSourceTitle(selectedSource?.title ?? "");
    setSelectedSectionId(null);
    setSelectedPrepPacketId(null);
    setSelectedPrepDraftId(null);
    setDraftBlockEdits({});
    setSelectedDraftBlockIds({});
    setSelectedMergedPacketId(null);
    setSelectedSessionPrepDraftId(null);
    setSessionPrepBlockEdits({});
    setSelectedSessionPrepBlockIds({});
    setSelectedMergeSavedPrepIds({});
    setSelectedMergeMemoryIds({});
    setSelectedMergeRecapIds({});
    setSelectedMergeNoteIds({});
    setSelectedMergePlanningIds({});
    setSearchText("");
  }, [selectedSource?.id]);

  useEffect(() => {
    if (!spineProviderId && providersQuery.data?.profiles?.[0]) {
      setSpineProviderId(providersQuery.data.profiles[0].id);
    }
  }, [providersQuery.data, spineProviderId]);

  useEffect(() => {
    const sections = sourceQuery.data?.sections ?? [];
    if (selectedSectionId && sections.some((section) => section.id === selectedSectionId)) return;
    setSelectedSectionId(sections[0]?.id ?? null);
  }, [selectedSectionId, sourceQuery.data]);

  function invalidateMergedContextPackets() {
    void queryClient.invalidateQueries({
      predicate: (query) => typeof query.queryKey[0] === "string" && query.queryKey[0].startsWith("prep-merged-context")
    });
    void queryClient.invalidateQueries({
      predicate: (query) => typeof query.queryKey[0] === "string" && query.queryKey[0].startsWith("session-prep-draft")
    });
  }

  const uploadSource = useMutation({
    mutationFn: () => api.importAdventureSourceUpload(props.selectedCampaignId!, { file: importFile!, title: importTitle }),
    onSuccess: (detail) => {
      setImportFile(null);
      setImportTitle("");
      setSelectedSourceId(detail.source.id);
      queryClient.setQueryData(["adventure-source", props.selectedCampaignId, detail.source.id], detail);
      void queryClient.invalidateQueries({ queryKey: ["adventure-sources", props.selectedCampaignId] });
    }
  });
  const patchSource = useMutation({
    mutationFn: (payload: { title?: string; lifecycle_status?: "imported" | "established" | "quarantined" }) =>
      api.patchAdventureSource(props.selectedCampaignId!, selectedSource!.id, payload),
    onSuccess: (source) => {
      queryClient.setQueryData(["adventure-sources", props.selectedCampaignId], (old: { sources: AdventureSource[]; updated_at: string } | undefined) =>
        old ? { ...old, sources: old.sources.map((item) => (item.id === source.id ? source : item)), updated_at: source.updated_at } : old
      );
      void queryClient.invalidateQueries({ queryKey: ["adventure-source", props.selectedCampaignId, source.id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-progress", props.selectedCampaignId, source.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, source.id] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, source.id] });
      invalidateMergedContextPackets();
    }
  });
  const deleteSource = useMutation({
    mutationFn: () => api.deleteAdventureSource(props.selectedCampaignId!, selectedSource!.id),
    onSuccess: () => {
      const deletedId = selectedSource?.id;
      setSelectedSourceId(null);
      setSelectedSectionId(null);
      queryClient.removeQueries({ queryKey: ["adventure-source", props.selectedCampaignId, deletedId] });
      queryClient.removeQueries({ queryKey: ["adventure-section"] });
      queryClient.removeQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, deletedId] });
      queryClient.removeQueries({ queryKey: ["prep-context-packet-detail", props.selectedCampaignId] });
      queryClient.removeQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, deletedId] });
      queryClient.removeQueries({ predicate: (query) => typeof query.queryKey[0] === "string" && query.queryKey[0].startsWith("prep-merged-context") });
      queryClient.removeQueries({ predicate: (query) => typeof query.queryKey[0] === "string" && query.queryKey[0].startsWith("session-prep-draft") });
      void queryClient.invalidateQueries({ queryKey: ["adventure-sources", props.selectedCampaignId] });
    }
  });
  const patchSection = useMutation({
    mutationFn: (payload: { review_status?: "unreviewed" | "reviewed" | "quarantined"; block_type?: AdventureSectionBlockType }) =>
      api.patchAdventureSection(props.selectedCampaignId!, selectedSectionId!, payload),
    onSuccess: (section) => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-source", props.selectedCampaignId, section.source_id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-section-search", props.selectedCampaignId, section.source_id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-section", props.selectedCampaignId, section.id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-spine", props.selectedCampaignId, section.source_id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-progress", props.selectedCampaignId, section.source_id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, section.source_id] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, section.source_id] });
      invalidateMergedContextPackets();
    }
  });
  const generateSpine = useMutation({
    mutationFn: (payload: { confirm_provider_send: boolean; section_ids?: string[] }) =>
      api.generateAdventureSpineSectionSummaries(props.selectedCampaignId!, selectedSource!.id, {
        provider_profile_id: spineProvider!.id,
        confirm_provider_send: payload.confirm_provider_send,
        section_ids: payload.section_ids
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-spine", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-dependencies", props.selectedCampaignId, selectedSource?.id] });
    }
  });
  const generateRollup = useMutation({
    mutationFn: (payload: { mode: "groups" | "parts" | "module"; confirm_provider_send: boolean; scope_keys?: string[] }) => {
      const requestPayload = {
        provider_profile_id: spineProvider!.id,
        confirm_provider_send: payload.confirm_provider_send,
        scope_keys: payload.scope_keys
      };
      if (payload.mode === "parts") {
        return api.generateAdventureSpineRollupParts(props.selectedCampaignId!, selectedSource!.id, requestPayload);
      }
      if (payload.mode === "module") {
        return api.generateAdventureSpineModuleSpine(props.selectedCampaignId!, selectedSource!.id, requestPayload);
      }
      return api.generateAdventureSpineRollupGroups(props.selectedCampaignId!, selectedSource!.id, requestPayload);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-spine", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-dependencies", props.selectedCampaignId, selectedSource?.id] });
    }
  });
  const patchSpineArtifact = useMutation({
    mutationFn: (payload: { artifact: AdventureSpineArtifact; review_status: AdventureSpineArtifact["review_status"] }) =>
      api.patchAdventureSpineArtifact(props.selectedCampaignId!, payload.artifact.id, { review_status: payload.review_status }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-spine", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-dependencies", props.selectedCampaignId, selectedSource?.id] });
    }
  });
  const generateDependencies = useMutation({
    mutationFn: (payload: { confirm_provider_send: boolean; scope_keys?: string[] }) =>
      api.generateAdventureDependencySuggestions(props.selectedCampaignId!, selectedSource!.id, {
        provider_profile_id: spineProvider!.id,
        confirm_provider_send: payload.confirm_provider_send,
        scope_keys: payload.scope_keys
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-dependencies", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-progress", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      invalidateMergedContextPackets();
    }
  });
  const patchDependencyCard = useMutation({
    mutationFn: (payload: { card: AdventureDependencyCard; review_status?: AdventureDependencyCard["review_status"]; intent?: AdventureDependencyCard["intent"] }) =>
      api.patchAdventureDependencyCard(props.selectedCampaignId!, payload.card.id, { review_status: payload.review_status, intent: payload.intent }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-dependencies", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["adventure-progress", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      invalidateMergedContextPackets();
    }
  });
  const patchProgress = useMutation({
    mutationFn: (payload: {
      sectionId: string;
      patch: {
        stage?: "unreached" | "reached" | "current" | "cleared" | "skipped";
        modified?: boolean | null;
        blocked?: boolean | null;
        progress_needs_review?: boolean | null;
        clear_flags?: boolean;
        expected_version?: number;
      };
    }) => api.patchAdventureProgress(props.selectedCampaignId!, payload.sectionId, payload.patch),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-progress", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      invalidateMergedContextPackets();
    }
  });
  const upsertProgressPin = useMutation({
    mutationFn: (payload: { sectionId: string; pin_type: "pinned_next" | "manually_relevant" }) =>
      api.upsertAdventureProgressPin(props.selectedCampaignId!, payload.sectionId, { pin_type: payload.pin_type }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-progress", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      invalidateMergedContextPackets();
    }
  });
  const deleteProgressPin = useMutation({
    mutationFn: (payload: { sectionId: string; pin_type: "pinned_next" | "manually_relevant" }) =>
      api.deleteAdventureProgressPin(props.selectedCampaignId!, payload.sectionId, payload.pin_type),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["adventure-progress", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      invalidateMergedContextPackets();
    }
  });
  const buildPrepPacket = useMutation({
    mutationFn: () => api.createPrepContextPacketPreview(props.selectedCampaignId!, selectedSource!.id),
    onSuccess: (packet) => {
      setSelectedPrepPacketId(packet.id);
      queryClient.setQueryData(["prep-context-packet-detail", props.selectedCampaignId, packet.id], packet);
      queryClient.setQueryData(["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id], {
        ...packet,
        packet: undefined,
        input_refs: undefined,
        included_refs: undefined,
        excluded_diagnostics: undefined
      });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id] });
    }
  });
  const discardPrepPacket = useMutation({
    mutationFn: (packetId: string) => api.discardPrepContextPacket(props.selectedCampaignId!, packetId),
    onSuccess: () => {
      setSelectedPrepPacketId(null);
      setSelectedPrepDraftId(null);
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-latest", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-context-packet-detail", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-latest", props.selectedCampaignId] });
    }
  });
  const generatePrepDraft = useMutation({
    mutationFn: (payload: { confirm_provider_send: boolean }) =>
      api.generatePrepDraftBlocks(props.selectedCampaignId!, activePrepPacketId!, {
        provider_profile_id: spineProvider!.id,
        confirm_provider_send: payload.confirm_provider_send
      }),
    onSuccess: (result) => {
      if (result.latest_usable_draft_id) {
        setSelectedPrepDraftId(result.latest_usable_draft_id);
      }
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-latest", props.selectedCampaignId, activePrepPacketId] });
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-detail", props.selectedCampaignId] });
    }
  });
  const discardPrepDraft = useMutation({
    mutationFn: (draftId: string) => api.discardPrepDraft(props.selectedCampaignId!, draftId),
    onSuccess: () => {
      setSelectedPrepDraftId(null);
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-latest", props.selectedCampaignId, activePrepPacketId] });
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-detail", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
    }
  });
  const patchPrepDraftBlock = useMutation({
    mutationFn: (payload: { block: PrepDraftBlock; title?: string; body_markdown?: string; status?: "dismissed" }) =>
      api.patchPrepDraftBlock(props.selectedCampaignId!, payload.block.id, {
        title: payload.title,
        body_markdown: payload.body_markdown,
        status: payload.status
      }),
    onSuccess: (block) => {
      setDraftBlockEdits((old) => {
        const next = { ...old };
        delete next[block.id];
        return next;
      });
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-detail", props.selectedCampaignId, block.draft_id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-latest", props.selectedCampaignId, activePrepPacketId] });
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
    }
  });
  const savePrepDraftBlocks = useMutation({
    mutationFn: (blocks: PrepDraftBlock[]) =>
      api.savePrepDraftBlocks(props.selectedCampaignId!, selectedPrepDraftId!, {
        blocks: blocks.map((block) => ({
          block_id: block.id,
          edit_version: block.edit_version,
          content_hash: block.current_content_hash
        }))
      }),
    onSuccess: () => {
      setSelectedDraftBlockIds({});
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["prep-draft-detail", props.selectedCampaignId, selectedPrepDraftId] });
      invalidateMergedContextPackets();
    }
  });
  const archiveSavedPrepBlock = useMutation({
    mutationFn: (savedBlock: SavedPrepBlock) => api.archiveSavedPrepBlock(props.selectedCampaignId!, savedBlock.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["saved-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      invalidateMergedContextPackets();
    }
  });
  const buildMergedPrepPacket = useMutation({
    mutationFn: (payload: PrepMergedContextSelection) => api.createPrepMergedContextPacketPreview(props.selectedCampaignId!, payload),
    onSuccess: (packet) => {
      setSelectedMergedPacketId(packet.id);
      queryClient.setQueryData(["prep-merged-context-detail", props.selectedCampaignId, packet.id], packet);
      invalidateMergedContextPackets();
    }
  });
  const findLatestMatchingMergedPrepPacket = useMutation({
    mutationFn: (payload: PrepMergedContextSelection) => api.latestMatchingPrepMergedContextPacket(props.selectedCampaignId!, payload),
    onSuccess: (packet) => {
      setSelectedMergedPacketId(packet.id);
      void queryClient.invalidateQueries({ queryKey: ["prep-merged-context-detail", props.selectedCampaignId, packet.id] });
    }
  });
  const discardMergedPrepPacket = useMutation({
    mutationFn: (packetId: string) => api.discardPrepMergedContextPacket(props.selectedCampaignId!, packetId),
    onSuccess: () => {
      setSelectedMergedPacketId(null);
      invalidateMergedContextPackets();
    }
  });
  const generateSessionPrepDraft = useMutation({
    mutationFn: (payload: { confirm_provider_send: boolean }) =>
      api.generateSessionPrepDraftBlocks(props.selectedCampaignId!, activeMergedPacketId!, {
        provider_profile_id: sessionPrepProvider!.id,
        confirm_provider_send: payload.confirm_provider_send
      }),
    onSuccess: (result) => {
      if (result.latest_usable_draft_id) {
        setSelectedSessionPrepDraftId(result.latest_usable_draft_id);
      }
      void queryClient.invalidateQueries({ queryKey: ["session-prep-draft-latest", props.selectedCampaignId, activeMergedPacketId] });
      void queryClient.invalidateQueries({ queryKey: ["session-prep-draft-detail", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["sessions", props.selectedCampaignId] });
    }
  });
  const discardSessionPrepDraft = useMutation({
    mutationFn: (draftId: string) => api.discardSessionPrepDraft(props.selectedCampaignId!, draftId),
    onSuccess: () => {
      setSelectedSessionPrepDraftId(null);
      void queryClient.invalidateQueries({ queryKey: ["session-prep-draft-latest", props.selectedCampaignId, activeMergedPacketId] });
      void queryClient.invalidateQueries({ queryKey: ["session-prep-draft-detail", props.selectedCampaignId] });
    }
  });
  const patchSessionPrepDraftBlock = useMutation({
    mutationFn: (payload: { block: SessionPrepDraftBlock; title?: string; body_markdown?: string; status?: "dismissed" }) =>
      api.patchSessionPrepDraftBlock(props.selectedCampaignId!, payload.block.id, {
        title: payload.title,
        body_markdown: payload.body_markdown,
        status: payload.status
      }),
    onSuccess: (block) => {
      setSessionPrepBlockEdits((old) => {
        const next = { ...old };
        delete next[block.id];
        return next;
      });
      void queryClient.invalidateQueries({ queryKey: ["session-prep-draft-detail", props.selectedCampaignId, block.draft_id] });
      void queryClient.invalidateQueries({ queryKey: ["session-prep-draft-latest", props.selectedCampaignId, activeMergedPacketId] });
      void queryClient.invalidateQueries({ queryKey: ["saved-session-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
    }
  });
  const saveSessionPrepDraftBlocks = useMutation({
    mutationFn: (blocks: SessionPrepDraftBlock[]) =>
      api.saveSessionPrepDraftBlocks(props.selectedCampaignId!, selectedSessionPrepDraftId!, {
        blocks: blocks.map((block) => ({
          block_id: block.id,
          edit_version: block.edit_version,
          content_hash: block.current_content_hash
        }))
      }),
    onSuccess: () => {
      setSelectedSessionPrepBlockIds({});
      void queryClient.invalidateQueries({ queryKey: ["saved-session-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
      void queryClient.invalidateQueries({ queryKey: ["session-prep-draft-detail", props.selectedCampaignId, selectedSessionPrepDraftId] });
    }
  });
  const archiveSavedSessionPrepBlock = useMutation({
    mutationFn: (savedBlock: SavedSessionPrepBlock) => api.archiveSavedSessionPrepBlock(props.selectedCampaignId!, savedBlock.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["saved-session-prep-blocks", props.selectedCampaignId, selectedSource?.id] });
    }
  });

  if (!props.selectedCampaignId) return <EmptyText text="Select a campaign to import adventure-as-written material." />;

  const sections = sourceQuery.data?.sections ?? [];
  const searchResults = searchQuery.data?.results ?? [];
  const showingSearch = Boolean(searchText.trim());
  const listItems: Array<AdventureSectionSummary | AdventureSectionSearchResult> = showingSearch ? searchResults : sections;
  const error =
    sourcesQuery.error ??
    sourceQuery.error ??
    searchQuery.error ??
    sectionQuery.error ??
    providersQuery.error ??
    spineQuery.error ??
    dependencyQuery.error ??
    progressQuery.error ??
    prepDraftLatestQuery.error ??
    prepDraftDetailQuery.error ??
    uploadSource.error ??
    patchSource.error ??
    patchSection.error ??
    generateSpine.error ??
    generateRollup.error ??
    patchSpineArtifact.error ??
    generateDependencies.error ??
    patchDependencyCard.error ??
    patchProgress.error ??
    upsertProgressPin.error ??
    deleteProgressPin.error ??
    buildPrepPacket.error ??
    discardPrepPacket.error ??
    generatePrepDraft.error ??
    discardPrepDraft.error ??
    patchPrepDraftBlock.error ??
    savePrepDraftBlocks.error ??
    archiveSavedPrepBlock.error ??
    buildMergedPrepPacket.error ??
    findLatestMatchingMergedPrepPacket.error ??
    discardMergedPrepPacket.error ??
    generateSessionPrepDraft.error ??
    discardSessionPrepDraft.error ??
    patchSessionPrepDraftBlock.error ??
    saveSessionPrepDraftBlocks.error ??
    archiveSavedSessionPrepBlock.error ??
    sessionPrepLatestQuery.error ??
    sessionPrepDraftDetailQuery.error ??
    savedSessionPrepBlocksQuery.error ??
    mergedPacketDetailQuery.error ??
    mergeMemoryQuery.error ??
    mergeRecapsQuery.error ??
    mergeNotesQuery.error ??
    mergePlanningQuery.error ??
    savedPrepBlocksQuery.error ??
    deleteSource.error;

  function generateSectionSummaries(sectionIds?: string[]) {
    if (!spineProvider) return;
    let confirmed = false;
    if (spineQuery.data?.confirmation_required) {
      const locality = spineQuery.data.provider_locality ?? "remote";
      let destination = spineProvider.base_url;
      try {
        destination = new URL(spineProvider.base_url).host;
      } catch {
        destination = spineProvider.base_url;
      }
      const message =
        locality === "remote"
          ? `This will send selected adventure section text to provider ${spineProvider.label} at ${destination}. Continue?`
          : `This will send selected adventure section text to local provider ${spineProvider.label} at ${destination}. Continue?`;
      if (!window.confirm(message)) return;
      confirmed = true;
    }
    generateSpine.mutate({ confirm_provider_send: confirmed, section_ids: sectionIds });
  }

  function generateSpineRollup(mode: "groups" | "parts" | "module", scopeKeys?: string[]) {
    if (!spineProvider) return;
    let confirmed = false;
    if (spineQuery.data?.rollup_confirmation_required) {
      const locality = spineQuery.data.provider_locality ?? "remote";
      let destination = spineProvider.base_url;
      try {
        destination = new URL(spineProvider.base_url).host;
      } catch {
        destination = spineProvider.base_url;
      }
      const message =
        locality === "remote"
          ? `This will send generated adventure-derived summaries to provider ${spineProvider.label} at ${destination}. Continue?`
          : `This will send generated adventure-derived summaries to local provider ${spineProvider.label} at ${destination}. Continue?`;
      if (!window.confirm(message)) return;
      confirmed = true;
    }
    generateRollup.mutate({ mode, confirm_provider_send: confirmed, scope_keys: scopeKeys });
  }

  function generateDependencySuggestions(scopeKeys?: string[]) {
    if (!spineProvider) return;
    let confirmed = false;
    if (dependencyQuery.data?.confirmation_required) {
      const locality = dependencyQuery.data.provider_locality ?? "remote";
      let destination = spineProvider.base_url;
      try {
        destination = new URL(spineProvider.base_url).host;
      } catch {
        destination = spineProvider.base_url;
      }
      const message =
        locality === "remote"
          ? `This will send generated adventure-derived foresight to provider ${spineProvider.label} at ${destination}. Continue?`
          : `This will send generated adventure-derived foresight to local provider ${spineProvider.label} at ${destination}. Continue?`;
      if (!window.confirm(message)) return;
      confirmed = true;
    }
    generateDependencies.mutate({ confirm_provider_send: confirmed, scope_keys: scopeKeys });
  }

  function generatePrepDraftBlocks() {
    if (!spineProvider || !activePrepPacketId) return;
    let destination = spineProvider.base_url;
    try {
      destination = new URL(spineProvider.base_url).host;
    } catch {
      destination = spineProvider.base_url;
    }
    const message = `This will send GM-private prep packet content, potentially including raw eligible adventure text, to provider ${spineProvider.label} at ${destination}. Continue?`;
    if (!window.confirm(message)) return;
    generatePrepDraft.mutate({ confirm_provider_send: true });
  }

  function saveSelectedPrepBlocks() {
    const draft = prepDraftDetailQuery.data;
    if (!draft || !draft.usable_for_future_save) return;
    const blocks = draft.blocks.filter((block) => selectedDraftBlockIds[block.id] && block.status !== "dismissed");
    if (!blocks.length) return;
    savePrepDraftBlocks.mutate(blocks);
  }

  function saveSelectedSessionPrepBlocks() {
    const draft = sessionPrepDraftDetailQuery.data;
    if (!draft || !draft.usable_for_future_save) return;
    const blocks = draft.blocks.filter((block) => selectedSessionPrepBlockIds[block.id] && block.status !== "dismissed" && !block.redacted);
    if (!blocks.length) return;
    saveSessionPrepDraftBlocks.mutate(blocks);
  }

  function selectedIds(state: Record<string, boolean>): string[] {
    return Object.entries(state)
      .filter(([, selected]) => selected)
      .map(([id]) => id);
  }

  function mergeSelectionPayload(): PrepMergedContextSelection | null {
    if (!selectedSource || !mergeScopeValid) return null;
    const savedIds = savedPrepBlocks
      .filter((saved) => saved.status === "active" && selectedMergeSavedPrepIds[saved.id])
      .map((saved) => saved.id);
    if (!savedIds.length) return null;
    return {
      source_id: selectedSource.id,
      scope_kind: mergeScopeKind,
      session_id: mergeScopeSessionId,
      scene_id: mergeScopeSceneId,
      saved_prep_block_ids: savedIds,
      memory_ids: selectedIds(selectedMergeMemoryIds),
      recap_ids: selectedIds(selectedMergeRecapIds),
      planning_marker_ids: selectedIds(selectedMergePlanningIds),
      note_ids: selectedIds(selectedMergeNoteIds),
      include_scoped_defaults: {
        recaps: mergeIncludeRecaps,
        transcript: mergeIncludeTranscript,
        notes: mergeIncludeNotes,
        planning: mergeIncludePlanning
      },
      include_stale_saved_prep: mergeIncludeStaleSavedPrep
    };
  }

  function buildMergedPreview() {
    const payload = mergeSelectionPayload();
    if (!payload) return;
    buildMergedPrepPacket.mutate(payload);
  }

  function findLatestMatchingMergedPreview() {
    const payload = mergeSelectionPayload();
    if (!payload) return;
    findLatestMatchingMergedPrepPacket.mutate(payload);
  }

  function generateSessionPrepDraftBlocks() {
    if (!sessionPrepProvider || !activeMergedPacketId) return;
    let destination = sessionPrepProvider.base_url;
    try {
      destination = new URL(sessionPrepProvider.base_url).host;
    } catch {
      destination = sessionPrepProvider.base_url;
    }
    const message = `This will send GM-private merged prep context, potentially including campaign truth, reviewed recaps, transcript projections, GM notes, planning intent, and saved adventure prep, to provider ${sessionPrepProvider.label} (${sessionPrepProvider.model_id}) at ${destination}. Continue?`;
    if (!window.confirm(message)) return;
    generateSessionPrepDraft.mutate({ confirm_provider_send: true });
  }

  function dependencyAnchorLabel(anchor: Record<string, unknown>): string {
    const label = typeof anchor.label === "string" && anchor.label.trim() ? anchor.label.trim() : "";
    const sections = Array.isArray(anchor.section_ids) ? anchor.section_ids.length : 0;
    return label || (sections ? `${sections} section${sections === 1 ? "" : "s"}` : "Anchor");
  }

  function progressForSection(sectionId: string): AdventureProgressOverlay | null {
    return progressQuery.data?.overlays.find((overlay) => overlay.section_id === sectionId) ?? null;
  }

  function progressPinsForSection(sectionId: string): string[] {
    return (progressQuery.data?.pins ?? []).filter((pin) => pin.section_id === sectionId).map((pin) => pin.pin_type);
  }

  function candidateLabel(candidate: AdventureEligibilitySection): string {
    return candidate.heading_path.length ? candidate.heading_path.join(" > ") : candidate.heading;
  }

  function jitAnchorLabel(card: AdventureJitDependencyCard, side: "source_anchor" | "target_anchor"): string {
    return dependencyAnchorLabel(card[side]);
  }

  function packetScalar(value: unknown): string {
    if (value === null || value === undefined) return "";
    if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return String(value);
    if (Array.isArray(value)) return value.map((item) => packetScalar(item)).filter(Boolean).join(", ");
    return "";
  }

  function packetItemTitle(item: Record<string, unknown>): string {
    const title = packetScalar(item.title);
    const contentClass = packetScalar(item.content_class);
    return title || contentClass || packetScalar(item.packet_item_id) || "Packet item";
  }

  const latestPrepPacket = prepPacketLatestQuery.data;
  const prepPacketDetail: PrepContextPacketDetail | undefined = prepPacketDetailQuery.data;
  const prepBuckets: Record<string, Array<Record<string, unknown>>> = prepPacketDetail?.packet.buckets ?? {};
  const latestPrepDraft = prepDraftLatestQuery.data;
  const prepDraftDetail: PrepDraftPacket | undefined = prepDraftDetailQuery.data;
  const selectedSaveBlocks = (prepDraftDetail?.blocks ?? []).filter((block) => selectedDraftBlockIds[block.id] && block.status !== "dismissed");
  const savedPrepBlocks = savedPrepBlocksQuery.data?.saved_prep_blocks ?? [];
  const selectedMergedSavedPrepCount = savedPrepBlocks.filter((saved) => saved.status === "active" && selectedMergeSavedPrepIds[saved.id]).length;
  const mergeMemoryChoices = mergeMemoryQuery.data?.entries ?? [];
  const mergeRecapChoices = mergeRecapsQuery.data?.recaps ?? [];
  const mergeNoteChoices = (mergeNotesQuery.data?.notes ?? []).filter((note) => {
    if (note.recall_status === "archived") return false;
    if (mergeScopeKind === "scene") return note.scene_id === props.selectedSceneId;
    if (mergeScopeKind === "session") return note.session_id === props.selectedSessionId;
    return true;
  });
  const nowMs = Date.now();
  const mergePlanningChoices = (mergePlanningQuery.data?.planning_markers ?? []).filter((marker) => {
    if (marker.status !== "active") return false;
    if (marker.expires_at && Date.parse(marker.expires_at) <= nowMs) return false;
    if (mergeScopeKind === "scene") return marker.scope_kind === "campaign" || marker.scene_id === props.selectedSceneId || marker.session_id === props.selectedSessionId;
    if (mergeScopeKind === "session") return marker.scope_kind === "campaign" || marker.session_id === props.selectedSessionId;
    return marker.scope_kind === "campaign";
  });
  const latestMergedPacket = mergedLatestByScopeQuery.data;
  const mergedPacketDetail: PrepMergedContextPacketDetail | undefined = mergedPacketDetailQuery.data;
  const mergedBuckets: Record<string, Array<Record<string, unknown>>> = mergedPacketDetail?.packet.buckets ?? {};
  const mergeCanBuild = Boolean(selectedSource && mergeScopeValid && selectedMergedSavedPrepCount);
  const latestSessionPrepDraft = sessionPrepLatestQuery.data;
  const sessionPrepDraftDetail: SessionPrepDraftPacket | undefined = sessionPrepDraftDetailQuery.data;
  const selectedSessionSaveBlocks = (sessionPrepDraftDetail?.blocks ?? []).filter(
    (block) => selectedSessionPrepBlockIds[block.id] && block.status !== "dismissed" && !block.redacted
  );
  const savedSessionPrepBlocks = savedSessionPrepBlocksQuery.data?.saved_session_prep_blocks ?? [];
  const sourceReviewed = sections.some((section) => section.review_status === "reviewed");
  const selectedProgress = selectedSectionId ? progressForSection(selectedSectionId) : null;
  const progressLabels: Record<string, string> = { unreached: "Предстои", reached: "Посетено", current: "Тук сме", cleared: "Завършено", skipped: "Пропуснато" };
  const adventureDraftStatus = useUnsavedChanges(Boolean(
    importFile || importTitle.trim() || (selectedSource && sourceTitle !== selectedSource.title) ||
    Object.entries(draftBlockEdits).some(([id, edit]) => {
      const block = prepDraftDetail?.blocks.find((item) => item.id === id);
      return !block || edit.title !== block.current_title || edit.body_markdown !== block.current_body_markdown;
    }) || Object.entries(sessionPrepBlockEdits).some(([id, edit]) => {
      const block = sessionPrepDraftDetail?.blocks.find((item) => item.id === id);
      return !block || edit.title !== block.current_title || edit.body_markdown !== block.current_body_markdown;
    })
  ), "Adventure drafts");

  return (
    <div className={`adventure-widget${advanced ? "" : " adventure-simple"}`}>
      <div className="adventure-toolbar">
        <div className="inline-form">
          <input aria-label="Adventure title" value={importTitle} onChange={(event) => setImportTitle(event.target.value)} placeholder={advanced ? "Adventure title" : "Име на приключението"} />
          <input aria-label="Adventure markdown file" type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" onChange={(event) => setImportFile(event.target.files?.[0] ?? null)} />
          <button onClick={() => uploadSource.mutate()} disabled={!importFile || uploadSource.isPending}>
            <Upload size={14} /> {advanced ? "Import" : "Добави материал"}
          </button>
        </div>
        {adventureDraftStatus !== "Saved" ? <p className="muted" role="status">{adventureDraftStatus}</p> : null}
        {error ? <ErrorLine error={error} /> : null}
      </div>

      <div className="adventure-grid">
        <aside className="adventure-rail">
          <div className="section-heading">
            <strong>{advanced ? "Sources" : "Приключения"}</strong>
            <span className="muted">{sourcesQuery.data?.sources.length ?? 0}</span>
          </div>
          {(sourcesQuery.data?.sources.length ?? 0) === 0 ? <EmptyText text={advanced ? "Import a markdown adventure source to begin." : "Добави приключение като Markdown или текстов файл. После можеш да го четеш и да търсиш в него."} /> : null}
          <div className="entity-list">
            {(sourcesQuery.data?.sources ?? []).map((source) => (
              <button key={source.id} className={source.id === selectedSource?.id ? "entity selected" : "entity"} onClick={() => {
                if (source.id !== selectedSource?.id && !confirmDiscardUnsavedChanges()) return;
                setSelectedSourceId(source.id);
              }}>
                <span>{source.title===bookTitle?"Оригинал на английски":source.title}</span>
                <small>{new Date(source.created_at).toLocaleString()}{advanced ? ` · ${source.id.slice(0, 8)}` : ""}</small>
                <StatusBadge label={advanced ? source.lifecycle_status : source.lifecycle_status === "established" ? "За подготовка" : source.lifecycle_status === "quarantined" ? "Изключено от подготовката" : source.lifecycle_status === "failed" ? "Неуспешен импорт" : "За преглед"} tone={source.lifecycle_status === "established" ? "ok" : source.lifecycle_status === "quarantined" || source.lifecycle_status === "failed" ? "danger" : ""} />
              </button>
            ))}
          </div>
        </aside>

        <section className="adventure-sections">
          {selectedSource ? (
            <>
              <div className="adventure-source-editor">
                <label>
                  <span>{advanced ? "Source title" : "Име"}</span>
                  <input value={sourceTitle} onChange={(event) => setSourceTitle(event.target.value)} />
                </label>
                <div className="token-actions">
                  <button onClick={() => patchSource.mutate({ title: sourceTitle })} disabled={!sourceTitle.trim() || patchSource.isPending}>{advanced ? "Rename" : "Запази името"}</button>
                  <button onClick={() => patchSource.mutate({ lifecycle_status: "established" })} disabled={patchSource.isPending || (!advanced && (!sourceReviewed || selectedSource.lifecycle_status === "failed" || selectedSource.lifecycle_status === "established"))}>
                    {advanced ? "Establish" : selectedSource.lifecycle_status === "established" ? "Използва се за подготовка" : "Използвай за подготовка"}
                  </button>
                  <button onClick={() => patchSource.mutate({ lifecycle_status: "quarantined" })} disabled={patchSource.isPending}>
                    {advanced ? "Quarantine" : "Изключи от подготовката"}
                  </button>
                  <button
                    className="danger-button"
                    onClick={() => {
                      if (window.confirm(`Delete adventure source "${selectedSource.title}" imported ${new Date(selectedSource.created_at).toLocaleString()}? This purges stored text.`)) {
                        deleteSource.mutate();
                      }
                    }}
                    disabled={deleteSource.isPending}
                  >
                    <Trash2 size={14} /> {advanced ? "Delete" : "Изтрий материала"}
                  </button>
                </div>
              </div>
              {!advanced && selectedSource.lifecycle_status !== "established" ? <p className="assistant-next-step" role="status">
                {selectedSource.lifecycle_status === "failed" ? "Импортът е неуспешен. Провери файла и го добави отново." : sourceReviewed ? "Вече има прегледан раздел. Избери „Използвай за подготовка“, когато си готов. Това не го превръща в изиграна история." : "Първо отвори раздел, прочети го и избери „Прегледах този раздел“. После можеш да използваш приключението за подготовка. Четенето и търсенето работят и сега."}
              </p> : null}
              <label>
                <span>{advanced ? "Search this source" : "Търси в приключението"}</span>
                <input value={searchText} onChange={(event) => setSearchText(event.target.value)} placeholder={advanced ? "Names, places, clues..." : "Имена, места, следи…"} />
              </label>
              <div className="adventure-section-list">
                {listItems.map((item) => {
                  const id = "section_id" in item ? item.section_id : item.id;
                  const flags = item.extraction_flags ?? [];
                  const progress = progressForSection(id);
                  const pins = progressPinsForSection(id);
                  return (
                    <button key={id} className={id === selectedSectionId ? "entity selected" : "entity"} onClick={() => setSelectedSectionId(id)}>
                      <span style={{ paddingLeft: `${("depth" in item ? item.depth : 1) * 8}px` }}>{readerText(item.heading)}</span>
                      <small>{readerText(item.heading_path.join(" > "))}</small>
                      {advanced ? <span className="badge-row">
                        <StatusBadge label={item.review_status} tone={item.review_status === "quarantined" ? "danger" : item.review_status === "reviewed" ? "ok" : ""} />
                        <StatusBadge label={item.block_type} />
                        {progress ? <StatusBadge label={progress.stage} tone={progress.stage === "current" ? "ok" : progress.stale ? "warn" : ""} /> : null}
                        {progress?.modified ? <StatusBadge label="modified" tone="warn" /> : null}
                        {progress?.blocked ? <StatusBadge label="blocked" tone="warn" /> : null}
                        {progress?.progress_needs_review ? <StatusBadge label="progress review" tone="warn" /> : null}
                        {progress?.stale ? <StatusBadge label="progress stale" tone="warn" /> : null}
                        {pins.map((pin) => <StatusBadge key={pin} label={pin} tone="ok" />)}
                        {flags.slice(0, 2).map((flag) => <StatusBadge key={flag} label={flag} tone="warn" />)}
                      </span> : <span className="badge-row">
                        {item.review_status === "quarantined" ? <StatusBadge label="Изключен от подготовката" tone="warn" /> : item.review_status !== "reviewed" ? <StatusBadge label="За преглед" /> : null}
                        {progress && progress.stage !== "unreached" ? <StatusBadge label={progressLabels[progress.stage]} tone={progress.stage === "current" ? "ok" : ""} /> : null}
                        {progress?.stale || progress?.progress_needs_review ? <StatusBadge label="Провери отбелязания напредък" tone="warn" /> : null}
                      </span>}
                      {"excerpt" in item ? <small>{item.excerpt}</small> : null}
                    </button>
                  );
                })}
              </div>
            </>
          ) : (
            <EmptyText text={advanced ? "No adventure source selected." : "Избери приключение за четене."} />
          )}
        </section>

        <section className="adventure-preview">
          {sectionQuery.data ? (
            <>
              <div className="section-heading">
                <strong>{readerText(sectionQuery.data.heading)}</strong>
                {advanced ? <StatusBadge label={sectionQuery.data.corpus_eligible ? "corpus-searchable" : "browse-only"} tone={sectionQuery.data.corpus_eligible ? "ok" : "warn"} /> : null}
              </div>
              {sectionQuery.data.blocking_flags.length > 0 ? (
                <div className="warning-card">
                  <AlertTriangle size={15} />
                  <span>{advanced ? "Browse-only in this slice. Review does not make this section corpus-searchable." : "Този раздел може да се чете, но не се включва в AI подготовката заради проблем при извличането. Потвърждаването на прегледа не премахва проблема; използвай текста ръчно."}</span>
                </div>
              ) : null}
              <div className="token-actions">
                <button onClick={() => patchSection.mutate({ review_status: "reviewed" })} disabled={patchSection.isPending || (!advanced && sectionQuery.data.review_status === "reviewed")}>{advanced ? "Mark reviewed" : sectionQuery.data.review_status === "reviewed" ? "Разделът е прегледан" : "Прегледах този раздел"}</button>
                <button onClick={() => patchSection.mutate({ review_status: "quarantined" })} disabled={patchSection.isPending}>{advanced ? "Quarantine section" : "Изключи този раздел"}</button>
              </div>
              <SafeMarkdownRenderer body={readerText(sectionQuery.data.preview_body)} />
              {!advanced && selectedSource?.lifecycle_status === "established" ? <div className="assistant-progress">
                <strong>Докъде стигнахме</strong>
                {selectedProgress?.stale || selectedProgress?.progress_needs_review ? <p className="warning-card">Материалът или отбелязаният напредък се нуждаят от преглед. Прочети раздела, преди да продължиш.</p> : null}
                {selectedProgress?.blocked ? <p className="warning-card">Този раздел е отбелязан като блокиран. Провери плана, преди да го използваш.</p> : null}
                <label><span>Напредък за този раздел</span><select aria-label="Напредък за този раздел" value={selectedProgress?.stage ?? "unreached"} disabled={patchProgress.isPending} onChange={(event) => patchProgress.mutate({ sectionId: sectionQuery.data!.id, patch: { stage: event.target.value as "unreached" | "reached" | "current" | "cleared" | "skipped", expected_version: selectedProgress?.version || undefined } })}>
                  {Object.entries(progressLabels).map(([stage, label]) => <option key={stage} value={stage}>{label}</option>)}
                </select></label>
                <button onClick={() => upsertProgressPin.mutate({ sectionId: sectionQuery.data!.id, pin_type: "pinned_next" })} disabled={upsertProgressPin.isPending}>За следващата сесия</button>
                {progressPinsForSection(sectionQuery.data.id).includes("pinned_next") ? <button onClick={() => deleteProgressPin.mutate({ sectionId: sectionQuery.data!.id, pin_type: "pinned_next" })} disabled={deleteProgressPin.isPending}>Премахни от следващата сесия</button> : null}
              </div> : null}
            </>
          ) : (
            <EmptyText text={advanced ? "Select a section to inspect sanitized markdown." : "Избери раздел, за да прочетеш материала."} />
          )}

          {!advanced && selectedSource?.lifecycle_status === "established" ? <div className="assistant-saved-results">
            {(savedPrepBlocks.length > 0 || savedSessionPrepBlocks.length > 0) ? <details>
              <summary>Запазена подготовка</summary>
              <p className="muted">Лични бележки за подготовка — не са изиграна история и не се показват на играчите.</p>
              {[...savedPrepBlocks, ...savedSessionPrepBlocks].map((saved) => <article key={saved.id}>
                <h3>{saved.saved_title}</h3>
                {saved.status === "archived" ? <p className="muted">Архивирана подготовка</p> : null}
                {(saved.lineage.warnings.length > 0 || ("lineage_redacted_or_invalid" in saved.lineage && saved.lineage.lineage_redacted_or_invalid) || ("lineage_changed_after_save" in saved.lineage && saved.lineage.lineage_changed_after_save) || ("lineage_stale" in saved.lineage && saved.lineage.lineage_stale)) ? <p className="warning-card">Свързаният материал е променен или изисква преглед. Провери тази бележка преди употреба.</p> : null}
                {saved.warnings.length > 0 ? <p className="warning-card">Тази подготовка има предупреждения. Прегледай съдържанието преди употреба.</p> : null}
                <SafeMarkdownRenderer body={saved.saved_body_markdown} />
              </article>)}
            </details> : null}
            {(spineQuery.data?.artifacts ?? []).filter((artifact) => artifact.artifact_kind === "section_summary").length > 0 ? <details>
              <summary>Съществуващи резюмета на материала</summary>
              <p className="muted">AI предложения за прочит. Не са потвърдени факти от кампанията и не са текст за играчите.</p>
              {(spineQuery.data?.artifacts ?? []).filter((artifact) => artifact.artifact_kind === "section_summary").map((artifact) => <article key={artifact.id}>
                <h3>{artifact.summary.summary ?? "Резюме на раздел"}</h3>
                {artifact.stale || artifact.warnings.length > 0 || artifact.review_status !== "reviewed" ? <p className="warning-card">Провери това предложение спрямо оригиналния материал, преди да го използваш.</p> : null}
                <ul>{(artifact.summary.items ?? []).map((item, index) => <li key={index}>{item.text}</li>)}</ul>
              </article>)}
            </details> : null}
          </div> : null}

          {advanced && selectedSource?.lifecycle_status === "established" ? (
            <div className="spine-harness">
              <div className="section-heading">
                <strong>Spine Harness</strong>
                <StatusBadge label="GM-private" tone="warn" />
              </div>
              <p className="muted-block">Section summaries are Adventure Foresight: not campaign canon, not player-safe, and not prep.</p>
              <label>
                <span>Provider</span>
                <select value={spineProvider?.id ?? ""} onChange={(event) => setSpineProviderId(event.target.value || null)} aria-label="Spine provider profile">
                  {providersQuery.data?.profiles?.map((profile) => (
                    <option key={profile.id} value={profile.id}>
                      {profile.label} · {profile.conformance_level}
                    </option>
                  ))}
                </select>
              </label>
              <div className="token-actions">
                <button onClick={() => generateSectionSummaries()} disabled={!spineProvider || generateSpine.isPending}>
                  Generate eligible summaries
                </button>
                <button onClick={() => generateSpineRollup("groups")} disabled={!spineProvider || generateRollup.isPending || (spineQuery.data?.rollup_groups?.length ?? 0) === 0}>
                  Generate rollup groups
                </button>
                <button onClick={() => generateSpineRollup("parts")} disabled={!spineProvider || generateRollup.isPending || (spineQuery.data?.part_rollups?.length ?? 0) === 0}>
                  Generate parts
                </button>
                <button onClick={() => generateSpineRollup("module")} disabled={!spineProvider || generateRollup.isPending || !spineQuery.data?.module_spine || spineQuery.data.module_spine.status === "blocked"}>
                  Generate module spine
                </button>
              </div>
              {spineQuery.data?.confirmation_required && spineProvider ? (
                <div className="warning-card">
                  <AlertTriangle size={15} />
                  <span>This will send selected adventure section text to provider {spineProvider.label} before generation starts.</span>
                </div>
              ) : null}
              {spineQuery.data?.rollup_confirmation_required && spineProvider ? (
                <div className="warning-card">
                  <AlertTriangle size={15} />
                  <span>This will send generated adventure-derived summaries to provider {spineProvider.label} before rollup generation starts.</span>
                </div>
              ) : null}
              <div className="spine-status-grid">
                {(spineQuery.data?.sections ?? []).map((section) => (
                  <div key={section.section_id} className="spine-status-row">
                    <div>
                      <strong>{readerText(section.heading)}</strong>
                      <small>{readerText(section.heading_path.join(" > "))}</small>
                    </div>
                    <span className="badge-row">
                      <StatusBadge label={section.status} tone={section.status === "stale" || section.status.includes("blocking") ? "warn" : section.status === "reviewed" || section.status === "generated" ? "ok" : ""} />
                      {section.blocking_flags.slice(0, 2).map((flag) => <StatusBadge key={flag} label={flag} tone="warn" />)}
                    </span>
                    <button onClick={() => generateSectionSummaries([section.section_id])} disabled={!spineProvider || generateSpine.isPending || section.status.includes("not_") || section.status.includes("blocking")}>
                      Rerun
                    </button>
                  </div>
                ))}
              </div>
              {(spineQuery.data?.rollup_groups?.length ?? 0) > 0 || (spineQuery.data?.part_rollups?.length ?? 0) > 0 || spineQuery.data?.module_spine ? (
                <div className="spine-status-grid">
                  {[...(spineQuery.data?.rollup_groups ?? []), ...(spineQuery.data?.part_rollups ?? []), ...(spineQuery.data?.module_spine ? [spineQuery.data.module_spine] : [])].map((rollup) => (
                    <div key={rollup.scope_key} className="spine-status-row">
                      <div>
                        <strong>{rollup.artifact_kind === "chapter_summary" ? "Rollup group summary" : rollup.artifact_kind === "part_summary" ? "Part rollup" : "Module Spine"}</strong>
                        <small>{rollup.label}</small>
                        {rollup.latest_failed ? <small>Latest rerun failed: {rollup.latest_failed.message ?? rollup.latest_failed.code}</small> : null}
                      </div>
                      <span className="badge-row">
                        <StatusBadge label={rollup.status} tone={rollup.status === "stale" || rollup.status === "blocked" || rollup.latest_failed ? "warn" : rollup.status === "reviewed" || rollup.status === "generated" ? "ok" : ""} />
                        <StatusBadge label={rollup.coverage} tone={rollup.coverage === "partial" ? "warn" : "ok"} />
                        <StatusBadge label={rollup.usable ? "usable" : "not usable"} tone={rollup.usable ? "ok" : "warn"} />
                      </span>
                      <button
                        onClick={() =>
                          generateSpineRollup(
                            rollup.artifact_kind === "part_summary" ? "parts" : rollup.artifact_kind === "module_spine" ? "module" : "groups",
                            [rollup.scope_key]
                          )
                        }
                        disabled={!spineProvider || generateRollup.isPending || rollup.status === "blocked"}
                      >
                        Rerun
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}
              {(spineQuery.data?.artifacts ?? []).filter((artifact) => artifact.artifact_kind === "section_summary").map((artifact) => (
                <div key={artifact.id} className="spine-summary-card">
                  <div className="section-heading">
                    <strong>{artifact.summary.summary ?? "Generated section summary"}</strong>
                    <span className="badge-row">
                      <StatusBadge label="GM-private" tone="warn" />
                      <StatusBadge label="not campaign canon" tone="warn" />
                      <StatusBadge label={artifact.stale ? "stale" : artifact.review_status} tone={artifact.stale ? "warn" : artifact.review_status === "reviewed" ? "ok" : ""} />
                    </span>
                  </div>
                  <small>Confidence: {artifact.summary.confidence ?? "unknown"}</small>
                  {(artifact.summary.items ?? []).length > 0 ? (
                    <ul>
                      {(artifact.summary.items ?? []).map((item, index) => (
                        <li key={`${artifact.id}-${index}`}>
                          <strong>{item.kind ?? "item"}:</strong> {item.text}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {artifact.warnings.length > 0 ? (
                    <div className="warning-card">
                      <AlertTriangle size={15} />
                      <span>{artifact.warnings.length} generation warning{artifact.warnings.length === 1 ? "" : "s"}</span>
                    </div>
                  ) : null}
                  <div className="token-actions">
                    <button onClick={() => patchSpineArtifact.mutate({ artifact, review_status: "reviewed" })} disabled={artifact.stale || patchSpineArtifact.isPending}>
                      Review summary
                    </button>
                    <button onClick={() => patchSpineArtifact.mutate({ artifact, review_status: "quarantined" })} disabled={patchSpineArtifact.isPending}>
                      Quarantine summary
                    </button>
                  </div>
                </div>
              ))}
              <div className="dependency-harness">
                <div className="section-heading">
                  <strong>Dependency Cards</strong>
                  <span className="badge-row">
                    <StatusBadge label="GM-private" tone="warn" />
                    <StatusBadge label="not campaign canon" tone="warn" />
                  </span>
                </div>
                <p className="muted-block">Dependency Cards are conditional Adventure Foresight. They do not change prep, progress, memory, or player-safe output.</p>
                <div className="token-actions">
                  <button onClick={() => generateDependencySuggestions()} disabled={!spineProvider || generateDependencies.isPending || !dependencyQuery.data?.ready}>
                    Generate dependency suggestions
                  </button>
                </div>
                {dependencyQuery.data?.confirmation_required && spineProvider ? (
                  <div className="warning-card">
                    <AlertTriangle size={15} />
                    <span>This will send generated adventure-derived foresight to provider {spineProvider.label} before Dependency Card generation starts.</span>
                  </div>
                ) : null}
                {(dependencyQuery.data?.scope_statuses?.length ?? 0) > 0 ? (
                  <div className="spine-status-grid">
                    {(dependencyQuery.data?.scope_statuses ?? []).map((scope) => (
                      <div key={scope.generation_scope_key} className="spine-status-row">
                        <div>
                          <strong>{scope.scope_type === "module" ? "Module dependency scan" : "Group dependency scan"}</strong>
                          <small>{scope.generation_scope_key}</small>
                          {scope.latest_failed ? <small>Latest rerun failed: {scope.latest_failed.message ?? scope.latest_failed.code}</small> : null}
                        </div>
                        <span className="badge-row">
                          <StatusBadge label={scope.status} tone={scope.status === "failed" || scope.status === "stale" || scope.status === "blocked" ? "warn" : scope.status.includes("succeeded") ? "ok" : ""} />
                          <StatusBadge label={`${scope.card_count} cards`} tone={scope.card_count ? "ok" : ""} />
                        </span>
                        <button onClick={() => generateDependencySuggestions([scope.generation_scope_key])} disabled={!spineProvider || generateDependencies.isPending || scope.status === "blocked"}>
                          Rerun
                        </button>
                      </div>
                    ))}
                  </div>
                ) : null}
                {(dependencyQuery.data?.cards ?? []).map((card) => {
                  const stale = Boolean(card.stale);
                  const intentDisabled = stale || patchDependencyCard.isPending || card.review_status === "dismissed" || card.review_status === "quarantined";
                  return (
                    <div key={card.id} className="spine-summary-card">
                      <div className="section-heading">
                        <strong>{card.direction} · {dependencyAnchorLabel(card.source_anchor)} → {dependencyAnchorLabel(card.target_anchor)}</strong>
                        <span className="badge-row">
                          <StatusBadge label={card.review_status} tone={card.review_status === "reviewed" ? "ok" : card.review_status === "dismissed" || card.review_status === "quarantined" ? "warn" : ""} />
                          <StatusBadge label={stale ? "stale" : card.usability} tone={stale ? "warn" : card.usability === "current_advisory" || card.usability === "reviewable_suggestion" ? "ok" : "warn"} />
                          <StatusBadge label={`Potential impact if true: ${card.suggested_impact}`} tone={card.suggested_impact === "critical" || card.suggested_impact === "important" ? "warn" : ""} />
                          <StatusBadge label={`confidence: ${card.confidence}`} tone={card.confidence === "high" ? "ok" : ""} />
                        </span>
                      </div>
                      <p>{card.explanation}</p>
                      {card.gm_question ? <small>{card.gm_question}</small> : null}
                      <label>
                        <span>Intent</span>
                        <select
                          value={card.intent}
                          disabled={intentDisabled}
                          onChange={(event) => patchDependencyCard.mutate({ card, intent: event.target.value as AdventureDependencyCard["intent"] })}
                          aria-label={`Dependency intent ${card.id}`}
                        >
                          {["unknown", "preserve", "adapt", "abandon", "defer"].map((intent) => (
                            <option key={intent} value={intent}>{intent}</option>
                          ))}
                        </select>
                      </label>
                      <div className="token-actions">
                        <button onClick={() => patchDependencyCard.mutate({ card, review_status: "reviewed" })} disabled={stale || patchDependencyCard.isPending}>
                          Review card
                        </button>
                        <button onClick={() => patchDependencyCard.mutate({ card, review_status: "dismissed" })} disabled={patchDependencyCard.isPending}>
                          Dismiss
                        </button>
                        <button onClick={() => patchDependencyCard.mutate({ card, review_status: "quarantined" })} disabled={patchDependencyCard.isPending}>
                          Quarantine
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
              <div className="dependency-harness">
                <div className="section-heading">
                  <strong>Adventure Progress</strong>
                  <span className="badge-row">
                    <StatusBadge label="GM-private" tone="warn" />
                    <StatusBadge label="operational only" tone="warn" />
                  </span>
                </div>
                <p className="muted-block">Progress marks where this table is in the adventure. It is not memory, canon, or prep output.</p>
                <div className="spine-status-grid">
                  {(progressQuery.data?.overlays ?? []).map((overlay) => {
                    const section = sections.find((item) => item.id === overlay.section_id);
                    const pins = progressPinsForSection(overlay.section_id);
                    return (
                      <div key={overlay.section_id} className="spine-status-row">
                        <div>
                          <strong>{section?.heading ?? overlay.section_id.slice(0, 8)}</strong>
                          <small>v{overlay.version}{overlay.stale ? " · progress stale after source change" : ""}</small>
                        </div>
                        <span className="badge-row">
                          <StatusBadge label={overlay.stage} tone={overlay.stage === "current" ? "ok" : overlay.stale ? "warn" : ""} />
                          {overlay.modified ? <StatusBadge label="modified" tone="warn" /> : null}
                          {overlay.blocked ? <StatusBadge label="blocked" tone="warn" /> : null}
                          {overlay.progress_needs_review ? <StatusBadge label="progress review" tone="warn" /> : null}
                          {pins.map((pin) => <StatusBadge key={pin} label={pin} tone="ok" />)}
                        </span>
                        <div className="token-actions">
                          {(["unreached", "reached", "current", "cleared", "skipped"] as const).map((stage) => (
                            <button
                              key={stage}
                              onClick={() => patchProgress.mutate({ sectionId: overlay.section_id, patch: { stage, expected_version: overlay.version || undefined } })}
                              disabled={patchProgress.isPending}
                            >
                              {stage}
                            </button>
                          ))}
                          <button onClick={() => patchProgress.mutate({ sectionId: overlay.section_id, patch: { modified: !overlay.modified, expected_version: overlay.version || undefined } })} disabled={patchProgress.isPending}>
                            {overlay.modified ? "Clear modified" : "Mark modified"}
                          </button>
                          <button onClick={() => patchProgress.mutate({ sectionId: overlay.section_id, patch: { blocked: !overlay.blocked, expected_version: overlay.version || undefined } })} disabled={patchProgress.isPending}>
                            {overlay.blocked ? "Unblock" : "Block"}
                          </button>
                          <button onClick={() => patchProgress.mutate({ sectionId: overlay.section_id, patch: { progress_needs_review: !overlay.progress_needs_review, expected_version: overlay.version || undefined } })} disabled={patchProgress.isPending}>
                            {overlay.progress_needs_review ? "Clear progress review" : "Needs progress review"}
                          </button>
                          <button onClick={() => patchProgress.mutate({ sectionId: overlay.section_id, patch: { clear_flags: true, expected_version: overlay.version || undefined } })} disabled={patchProgress.isPending}>
                            Clear flags
                          </button>
                          <button onClick={() => upsertProgressPin.mutate({ sectionId: overlay.section_id, pin_type: "pinned_next" })} disabled={upsertProgressPin.isPending}>
                            Pin next
                          </button>
                          <button onClick={() => upsertProgressPin.mutate({ sectionId: overlay.section_id, pin_type: "manually_relevant" })} disabled={upsertProgressPin.isPending}>
                            Pin relevant
                          </button>
                          <button onClick={() => deleteProgressPin.mutate({ sectionId: overlay.section_id, pin_type: "pinned_next" })} disabled={deleteProgressPin.isPending}>
                            Unpin next
                          </button>
                          <button onClick={() => deleteProgressPin.mutate({ sectionId: overlay.section_id, pin_type: "manually_relevant" })} disabled={deleteProgressPin.isPending}>
                            Unpin relevant
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div className="spine-status-grid">
                  <div className="spine-summary-card">
                    <strong>Local eligible sections</strong>
                    {(progressQuery.data?.eligibility_window.local_sections ?? []).map((candidate) => (
                      <p key={candidate.section_id}>{candidateLabel(candidate)} · {candidate.inclusion_reasons.join(", ")}</p>
                    ))}
                    {(progressQuery.data?.eligibility_window.local_sections.length ?? 0) === 0 ? <small>No clean local sections are prep-eligible yet.</small> : null}
                  </div>
                  <div className="spine-summary-card">
                    <strong>Review-required sections</strong>
                    {(progressQuery.data?.eligibility_window.review_required_sections ?? []).map((candidate) => (
                      <p key={candidate.section_id}>{candidateLabel(candidate)} · {candidate.exclusion_reasons.join(", ")}</p>
                    ))}
                  </div>
                  <div className="spine-summary-card">
                    <strong>Metadata-only sections</strong>
                    {(progressQuery.data?.eligibility_window.metadata_only_sections ?? []).slice(0, 8).map((candidate) => (
                      <p key={candidate.section_id}>{candidateLabel(candidate)} · {candidate.stage}</p>
                    ))}
                  </div>
                  <div className="spine-summary-card">
                    <strong>Stale progress</strong>
                    {(progressQuery.data?.eligibility_window.stale_progress_sections ?? []).map((candidate) => (
                      <p key={candidate.section_id}>{candidateLabel(candidate)} · progress_stale_after_source_change</p>
                    ))}
                  </div>
                </div>
                <div className="spine-summary-card">
                  <div className="section-heading">
                    <strong>JIT Dependency Cards</strong>
                    <span className="badge-row">
                      <StatusBadge label={`${progressQuery.data?.eligibility_window.foresight_dependency_cards.length ?? 0} surfaced`} tone="ok" />
                      <StatusBadge label={`overflow reviewed ${progressQuery.data?.eligibility_window.overflow_counts.reviewed ?? 0}`} />
                      <StatusBadge label={`overflow suggested ${progressQuery.data?.eligibility_window.overflow_counts.suggested ?? 0}`} />
                      <StatusBadge label={`overflow module ${progressQuery.data?.eligibility_window.overflow_counts.module_only ?? 0}`} />
                    </span>
                  </div>
                  {(progressQuery.data?.eligibility_window.foresight_dependency_cards ?? []).map((card) => (
                    <div key={card.card_id} className="warning-card">
                      <AlertTriangle size={15} />
                      <span>
                        {card.direction}: {jitAnchorLabel(card, "source_anchor")} → {jitAnchorLabel(card, "target_anchor")} · {card.overlap_type} · {card.explanation}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="dependency-harness">
                <div className="section-heading">
                  <strong>Prep Context Packet Preview</strong>
                  <span className="badge-row">
                    <StatusBadge label="GM-private" tone="warn" />
                    <StatusBadge label="no provider call" tone="ok" />
                    {latestPrepPacket ? (
                      <StatusBadge
                        label={latestPrepPacket.usable_for_6b1 ? "usable snapshot" : latestPrepPacket.stale ? "stale snapshot" : latestPrepPacket.status}
                        tone={latestPrepPacket.usable_for_6b1 ? "ok" : "warn"}
                      />
                    ) : null}
                  </span>
                </div>
                <p className="muted-block">This is a scoped packet preview only. It does not draft prep, render a prompt, publish, or change canon.</p>
                <div className="token-actions">
                  <button onClick={() => buildPrepPacket.mutate()} disabled={buildPrepPacket.isPending || selectedSource.lifecycle_status !== "established"}>
                    Build preview packet
                  </button>
                  {latestPrepPacket ? (
                    <button onClick={() => setSelectedPrepPacketId(latestPrepPacket.id)} disabled={prepPacketDetailQuery.isFetching}>
                      View latest detail
                    </button>
                  ) : null}
                  {prepPacketDetail ? (
                    <button onClick={() => discardPrepPacket.mutate(prepPacketDetail.id)} disabled={discardPrepPacket.isPending || prepPacketDetail.status === "discarded"}>
                      Discard preview
                    </button>
                  ) : null}
                </div>
                {prepPacketLatestQuery.error instanceof ApiError && prepPacketLatestQuery.error.code !== "prep_context_packet_not_found" ? (
                  <ErrorLine error={prepPacketLatestQuery.error} />
                ) : null}
                {latestPrepPacket ? (
                  <div className="spine-summary-card">
                    <div className="badge-row">
                      <StatusBadge label={`status ${latestPrepPacket.status}`} tone={latestPrepPacket.status === "previewed" ? "ok" : "warn"} />
                      <StatusBadge label={`packet ${String(latestPrepPacket.packet_hash ?? "").slice(0, 10) || "pending"}`} />
                      <StatusBadge label={`window ${String(latestPrepPacket.eligibility_window_hash ?? "").slice(0, 10) || "pending"}`} />
                    </div>
                    {(latestPrepPacket.stale_reasons ?? []).length ? (
                      <small>Stale reasons: {latestPrepPacket.stale_reasons.join(", ")}</small>
                    ) : (
                      <small>Latest packet is current against the eligibility window.</small>
                    )}
                  </div>
                ) : (
                  <EmptyText text="No prep context packet preview has been built for this source." />
                )}
	                {prepPacketDetail ? (
	                  <div className="spine-status-grid">
                    {Object.entries(prepBuckets).map(([bucket, items]) => (
                      <div key={bucket} className="spine-summary-card">
                        <div className="section-heading">
                          <strong>{bucket.replace(/_/g, " ")}</strong>
                          <StatusBadge label={`${items.length}`} />
                        </div>
                        {items.slice(0, 6).map((item) => {
                          const payload = item.payload && typeof item.payload === "object" ? (item.payload as Record<string, unknown>) : {};
                          const truncation = item.truncation && typeof item.truncation === "object" ? (item.truncation as Record<string, unknown>) : {};
                          return (
                            <div key={packetScalar(item.packet_item_id)} className="warning-card">
                              <FileText size={15} />
                              <span>
                                {packetItemTitle(item)} · {packetScalar(item.content_class)}
                                {packetScalar(payload.heading) ? ` · ${packetScalar(payload.heading)}` : ""}
                                {truncation.truncated ? ` · truncated ${packetScalar(truncation.boundary_type)}` : ""}
                              </span>
                            </div>
                          );
                        })}
                        {items.length > 6 ? <small>{items.length - 6} additional items in this bucket.</small> : null}
                      </div>
                    ))}
                    <div className="spine-summary-card">
                      <strong>Budget summary</strong>
                      <pre className="json-preview">{JSON.stringify(prepPacketDetail.packet.budget_summary ?? {}, null, 2)}</pre>
                    </div>
                    <div className="spine-summary-card">
                      <strong>Full excluded diagnostics</strong>
                      <small>{prepPacketDetail.excluded_diagnostics.length} GM-private diagnostics in detail.</small>
                      {(prepPacketDetail.excluded_diagnostics ?? []).slice(0, 5).map((diagnostic, index) => (
                        <p key={`${packetScalar(diagnostic.code)}-${index}`}>{packetScalar(diagnostic.code) || "diagnostic"}</p>
                      ))}
	                    </div>
	                  </div>
	                ) : null}
	                <div className="spine-summary-card">
	                  <div className="section-heading">
	                    <strong>Adventure Prep Draft Blocks</strong>
	                    <span className="badge-row">
	                      <StatusBadge label="GM-private" tone="warn" />
	                      <StatusBadge label="draft-only" tone="warn" />
	                      {latestPrepDraft ? <StatusBadge label={`generation ${latestPrepDraft.latest_generation_status}`} tone={latestPrepDraft.latest_generation_status === "failed" ? "warn" : latestPrepDraft.latest_generation_status === "succeeded" ? "ok" : ""} /> : null}
	                    </span>
	                  </div>
	                  <p className="muted-block">Draft blocks are generated from the exact packet preview. They are not prep notes, canon, memory, or player-safe material.</p>
	                  <div className="token-actions">
	                    <button
	                      onClick={() => generatePrepDraftBlocks()}
	                      disabled={!spineProvider || !activePrepPacketId || !latestPrepPacket?.usable_for_6b1 || generatePrepDraft.isPending || latestPrepDraft?.latest_generation_status === "running"}
	                    >
	                      Generate draft blocks
	                    </button>
	                    {latestPrepDraft?.latest_usable_draft_id ? (
	                      <button onClick={() => setSelectedPrepDraftId(latestPrepDraft.latest_usable_draft_id)} disabled={prepDraftDetailQuery.isFetching}>
	                        View latest draft
	                      </button>
	                    ) : null}
	                    {prepDraftDetail ? (
	                      <button onClick={() => discardPrepDraft.mutate(prepDraftDetail.id)} disabled={discardPrepDraft.isPending || prepDraftDetail.status === "discarded"}>
	                        Discard draft
	                      </button>
	                    ) : null}
	                    {prepDraftDetail ? (
	                      <button
	                        onClick={() => saveSelectedPrepBlocks()}
	                        disabled={!prepDraftDetail.usable_for_future_save || !selectedSaveBlocks.length || savePrepDraftBlocks.isPending}
	                      >
	                        Save selected as private prep
	                      </button>
	                    ) : null}
	                  </div>
	                  {latestPrepDraft?.latest_safe_error_message ? (
	                    <div className="warning-card">
	                      <AlertTriangle size={15} />
	                      <span>
	                        {latestPrepDraft.latest_rerun_failed_preserved_draft ? "Latest rerun failed; previous draft preserved. " : ""}
	                        {latestPrepDraft.latest_safe_error_message}
	                      </span>
	                    </div>
	                  ) : null}
	                  {latestPrepDraft?.latest_generation ? (
	                    <div className="badge-row">
	                      <StatusBadge label={`packet ${latestPrepDraft.latest_generation.packet_hash.slice(0, 10)}`} />
	                      <StatusBadge label={`provider ${latestPrepDraft.latest_generation.provider_payload_hash.slice(0, 10)}`} />
	                      <StatusBadge label={`prompt ${latestPrepDraft.latest_generation.rendered_prompt_hash.slice(0, 10)}`} />
	                    </div>
	                  ) : null}
	                  {(latestPrepDraft?.packet_stale_reasons ?? []).length ? <small>Packet provenance warnings: {latestPrepDraft?.packet_stale_reasons.join(", ")}</small> : null}
	                  {prepDraftDetail ? (
	                    <>
	                    {!prepDraftDetail.usable_for_future_save ? (
	                      <div className="warning-card">
	                        <AlertTriangle size={15} />
	                        <span>Save disabled: packet/draft lineage is not currently usable for saved prep.</span>
	                      </div>
	                    ) : null}
	                    <div className="spine-status-grid">
	                      {prepDraftDetail.blocks.map((block) => {
	                        const edit = draftBlockEdits[block.id] ?? { title: block.current_title, body_markdown: block.current_body_markdown };
	                        const dismissed = block.status === "dismissed";
	                        return (
	                          <div key={block.id} className="spine-summary-card">
	                            <div className="section-heading">
	                              <label className="inline-check">
	                                <input
	                                  type="checkbox"
	                                  checked={Boolean(selectedDraftBlockIds[block.id])}
	                                  onChange={(event) => setSelectedDraftBlockIds((old) => ({ ...old, [block.id]: event.target.checked }))}
	                                  disabled={dismissed || !prepDraftDetail.usable_for_future_save}
	                                />
	                                <strong>{block.block_type.replace(/_/g, " ")}</strong>
	                              </label>
	                              <span className="badge-row">
	                                <StatusBadge label={block.stance.replace(/_/g, " ")} />
	                                <StatusBadge label={block.status} tone={dismissed ? "warn" : "ok"} />
	                                <StatusBadge label={`v${block.edit_version}`} />
	                                <StatusBadge label={`hash ${block.current_content_hash.slice(0, 8)}`} />
	                              </span>
	                            </div>
	                            <small>Packet items: {block.packet_item_ids.join(", ")}</small>
	                            {(block.warnings ?? []).length ? (
	                              <small>Warnings: {block.warnings.map((warning) => packetScalar(warning.code)).filter(Boolean).join(", ")}</small>
	                            ) : null}
	                            <label>
	                              <span>Title</span>
	                              <input
	                                value={edit.title}
	                                onChange={(event) => setDraftBlockEdits((old) => ({ ...old, [block.id]: { ...edit, title: event.target.value } }))}
	                                disabled={dismissed}
	                              />
	                            </label>
	                            <label>
	                              <span>Body</span>
	                              <textarea
	                                value={edit.body_markdown}
	                                onChange={(event) => setDraftBlockEdits((old) => ({ ...old, [block.id]: { ...edit, body_markdown: event.target.value } }))}
	                                disabled={dismissed}
	                              />
	                            </label>
	                            <SafeMarkdownRenderer body={edit.body_markdown} />
	                            <div className="token-actions">
	                              <button
	                                onClick={() => patchPrepDraftBlock.mutate({ block, title: edit.title, body_markdown: edit.body_markdown })}
	                                disabled={dismissed || patchPrepDraftBlock.isPending}
	                              >
	                                Save draft edit
	                              </button>
	                              <button onClick={() => patchPrepDraftBlock.mutate({ block, status: "dismissed" })} disabled={dismissed || patchPrepDraftBlock.isPending}>
	                                Dismiss block
	                              </button>
	                            </div>
	                          </div>
	                        );
	                      })}
	                    </div>
	                    </>
	                  ) : latestPrepDraft?.draft_exists ? (
	                    <small>Select the latest draft to inspect editable blocks.</small>
	                  ) : (
	                    <small>No draft blocks generated for this packet.</small>
	                  )}
	                  <div className="spine-summary-card">
	                    <div className="section-heading">
	                      <strong>Saved private prep</strong>
	                      <span className="badge-row">
	                        <StatusBadge label="GM-private" tone="warn" />
	                        <StatusBadge label="not evidence" tone="warn" />
	                        <label className="inline-check">
	                          <input type="checkbox" checked={showArchivedSavedPrep} onChange={(event) => setShowArchivedSavedPrep(event.target.checked)} />
	                          <span>Show archived</span>
	                        </label>
	                      </span>
	                    </div>
	                    {savedPrepBlocks.length ? (
	                      <div className="spine-status-grid">
	                        {savedPrepBlocks.map((saved) => (
	                          <div key={saved.id} className="spine-summary-card">
	                            <div className="section-heading">
	                              <label className="inline-check">
	                                <input
	                                  type="checkbox"
	                                  checked={Boolean(selectedMergeSavedPrepIds[saved.id])}
	                                  onChange={(event) => setSelectedMergeSavedPrepIds((old) => ({ ...old, [saved.id]: event.target.checked }))}
	                                  disabled={saved.status !== "active"}
	                                />
	                                <strong>{saved.saved_prep_type.replace(/_/g, " ")}</strong>
	                              </label>
	                              <span className="badge-row">
	                                <StatusBadge label={saved.status} tone={saved.status === "active" ? "ok" : "warn"} />
	                                <StatusBadge label={`draft v${saved.draft_block_edit_version}`} />
	                                {saved.lineage.lineage_stale ? <StatusBadge label="stale lineage" tone="warn" /> : <StatusBadge label="lineage current" tone="ok" />}
	                              </span>
	                            </div>
	                            <small>Original: {saved.original_block_type.replace(/_/g, " ")} · {saved.original_stance.replace(/_/g, " ")}</small>
	                            {(saved.warnings ?? []).length ? (
	                              <small>Warnings: {saved.warnings.map((warning) => packetScalar(warning.code)).filter(Boolean).join(", ")}</small>
	                            ) : null}
	                            {saved.lineage.warnings.length ? <small>Lineage: {saved.lineage.warnings.join(", ")}</small> : null}
	                            <strong>{saved.saved_title}</strong>
	                            <SafeMarkdownRenderer body={saved.saved_body_markdown} />
	                            <small>GM-private / not campaign canon / not evidence / not player-safe.</small>
	                            <div className="token-actions">
	                              <button onClick={() => archiveSavedPrepBlock.mutate(saved)} disabled={saved.status === "archived" || archiveSavedPrepBlock.isPending}>
	                                Archive
	                              </button>
	                            </div>
	                          </div>
	                        ))}
	                      </div>
	                    ) : (
	                      <EmptyText text="No saved private prep snapshots for this source." />
	                    )}
	                  </div>
	                  <div className="spine-summary-card">
	                    <div className="section-heading">
	                      <strong>GM-Private Prep Context Merge Preview</strong>
	                      <span className="badge-row">
	                        <StatusBadge label="GM-private" tone="warn" />
	                        <StatusBadge label="merge is not reconciliation" tone="warn" />
	                        {latestMergedPacket ? <StatusBadge label={latestMergedPacket.usable_for_6b4 ? "usable preview" : latestMergedPacket.redacted ? "redacted" : latestMergedPacket.stale ? "stale" : latestMergedPacket.status} tone={latestMergedPacket.usable_for_6b4 ? "ok" : "warn"} /> : null}
	                      </span>
	                    </div>
	                    <p className="muted-block">This merges selected saved adventure prep with explicitly selected or narrowly scoped campaign lanes. It does not draft, resolve conflicts, update canon, or publish.</p>
	                    <div className="inline-form">
	                      <label>
	                        <span>Scope</span>
	                        <select value={mergeScopeKind} onChange={(event) => setMergeScopeKind(event.target.value as "campaign" | "session" | "scene")}>
	                          <option value="campaign">Campaign</option>
	                          <option value="session" disabled={!props.selectedSessionId}>Session</option>
	                          <option value="scene" disabled={!props.selectedSceneId}>Scene</option>
	                        </select>
	                      </label>
	                      <label className="inline-check">
	                        <input type="checkbox" checked={mergeIncludeRecaps} onChange={(event) => setMergeIncludeRecaps(event.target.checked)} />
	                        <span>Scoped recaps</span>
	                      </label>
	                      <label className="inline-check">
	                        <input type="checkbox" checked={mergeIncludeTranscript} onChange={(event) => setMergeIncludeTranscript(event.target.checked)} disabled={mergeScopeKind === "campaign"} />
	                        <span>Transcript projection</span>
	                      </label>
	                      <label className="inline-check">
	                        <input type="checkbox" checked={mergeIncludeNotes} onChange={(event) => setMergeIncludeNotes(event.target.checked)} disabled={mergeScopeKind === "campaign"} />
	                        <span>Scoped notes</span>
	                      </label>
	                      <label className="inline-check">
	                        <input type="checkbox" checked={mergeIncludePlanning} onChange={(event) => setMergeIncludePlanning(event.target.checked)} />
	                        <span>Active planning</span>
	                      </label>
	                      <label className="inline-check">
	                        <input type="checkbox" checked={mergeIncludeStaleSavedPrep} onChange={(event) => setMergeIncludeStaleSavedPrep(event.target.checked)} />
	                        <span>Allow stale saved prep with warnings</span>
	                      </label>
	                    </div>
	                    <div className="spine-status-grid">
	                      <div className="spine-summary-card">
	                        <strong>Explicit accepted memory</strong>
	                        <small>Accepted memory is explicit-only in v1.</small>
	                        {mergeMemoryChoices.slice(0, 6).map((entry) => (
	                          <label key={entry.id} className="inline-check">
	                            <input
	                              type="checkbox"
	                              checked={Boolean(selectedMergeMemoryIds[entry.id])}
	                              onChange={(event) => setSelectedMergeMemoryIds((old) => ({ ...old, [entry.id]: event.target.checked }))}
	                            />
	                            <span>{entry.title}</span>
	                          </label>
	                        ))}
	                        {mergeMemoryChoices.length > 6 ? <small>{mergeMemoryChoices.length - 6} additional memory entries not shown.</small> : null}
	                      </div>
	                      <div className="spine-summary-card">
	                        <strong>Explicit recaps</strong>
	                        {mergeRecapChoices.slice(0, 6).map((recap) => (
	                          <label key={recap.id} className="inline-check">
	                            <input
	                              type="checkbox"
	                              checked={Boolean(selectedMergeRecapIds[recap.id])}
	                              onChange={(event) => setSelectedMergeRecapIds((old) => ({ ...old, [recap.id]: event.target.checked }))}
	                            />
	                            <span>{recap.title}</span>
	                          </label>
	                        ))}
	                        {mergeRecapChoices.length > 6 ? <small>{mergeRecapChoices.length - 6} additional recaps not shown.</small> : null}
	                      </div>
	                      <div className="spine-summary-card">
	                        <strong>Explicit GM notes</strong>
	                        {mergeNoteChoices.slice(0, 6).map((note) => (
	                          <label key={note.id} className="inline-check">
	                            <input
	                              type="checkbox"
	                              checked={Boolean(selectedMergeNoteIds[note.id])}
	                              onChange={(event) => setSelectedMergeNoteIds((old) => ({ ...old, [note.id]: event.target.checked }))}
	                            />
	                            <span>{note.title}</span>
	                          </label>
	                        ))}
	                        {mergeNoteChoices.length > 6 ? <small>{mergeNoteChoices.length - 6} additional notes not shown.</small> : null}
	                      </div>
	                      <div className="spine-summary-card">
	                        <strong>Explicit planning markers</strong>
	                        {mergePlanningChoices.slice(0, 6).map((marker) => (
	                          <label key={marker.id} className="inline-check">
	                            <input
	                              type="checkbox"
	                              checked={Boolean(selectedMergePlanningIds[marker.id])}
	                              onChange={(event) => setSelectedMergePlanningIds((old) => ({ ...old, [marker.id]: event.target.checked }))}
	                            />
	                            <span>{marker.title}</span>
	                          </label>
	                        ))}
	                        {mergePlanningChoices.length > 6 ? <small>{mergePlanningChoices.length - 6} additional active markers not shown.</small> : null}
	                      </div>
	                    </div>
	                    <div className="token-actions">
	                      <button onClick={buildMergedPreview} disabled={!mergeCanBuild || buildMergedPrepPacket.isPending}>
	                        Build merge preview
	                      </button>
	                      <button onClick={findLatestMatchingMergedPreview} disabled={!mergeCanBuild || findLatestMatchingMergedPrepPacket.isPending}>
	                        Find latest matching selection
	                      </button>
	                      {latestMergedPacket ? (
	                        <button onClick={() => setSelectedMergedPacketId(latestMergedPacket.id)} disabled={mergedPacketDetailQuery.isFetching}>
	                          View latest for scope
	                        </button>
	                      ) : null}
	                      {mergedPacketDetail ? (
	                        <button onClick={() => discardMergedPrepPacket.mutate(mergedPacketDetail.id)} disabled={discardMergedPrepPacket.isPending || mergedPacketDetail.status === "discarded"}>
	                          Discard merge preview
	                        </button>
	                      ) : null}
	                    </div>
	                    {!mergeCanBuild ? <small>Select at least one active saved prep block and a valid scope to build a merge preview.</small> : null}
	                    {mergedLatestByScopeQuery.error instanceof ApiError && mergedLatestByScopeQuery.error.code !== "prep_merged_context_packet_not_found" ? (
	                      <ErrorLine error={mergedLatestByScopeQuery.error} />
	                    ) : null}
	                    {latestMergedPacket ? (
	                      <div className="spine-summary-card">
	                        <div className="badge-row">
	                          <StatusBadge label={`status ${latestMergedPacket.status}`} tone={latestMergedPacket.status === "previewed" ? "ok" : "warn"} />
	                          <StatusBadge label={`packet ${String(latestMergedPacket.packet_hash ?? "").slice(0, 10) || "pending"}`} />
	                          <StatusBadge label={`scope ${String(latestMergedPacket.scope_hash ?? "").slice(0, 10) || "pending"}`} />
	                          <StatusBadge label={`selection ${String(latestMergedPacket.selection_hash ?? "").slice(0, 10) || "pending"}`} />
	                          {latestMergedPacket.redacted ? <StatusBadge label="redacted" tone="warn" /> : null}
	                        </div>
	                        {(latestMergedPacket.stale_reasons ?? []).length ? <small>Stale reasons: {latestMergedPacket.stale_reasons.join(", ")}</small> : <small>Latest merged preview is current for this scope.</small>}
	                      </div>
	                    ) : (
	                      <EmptyText text="No merged prep context preview exists for this scope yet." />
	                    )}
	                    {mergedPacketDetail ? (
	                      <div className="spine-status-grid">
	                        {Object.entries(mergedBuckets).map(([bucket, items]) => (
	                          <div key={bucket} className="spine-summary-card">
	                            <div className="section-heading">
	                              <strong>{bucket.replace(/_/g, " ")}</strong>
	                              <StatusBadge label={`${items.length}`} />
	                            </div>
	                            {items.slice(0, 6).map((item) => {
	                              const payload = item.payload && typeof item.payload === "object" ? (item.payload as Record<string, unknown>) : {};
	                              const warnings = Array.isArray(item.warnings) ? item.warnings.map((warning) => packetScalar(warning)).filter(Boolean) : [];
	                              return (
	                                <div key={packetScalar(item.merged_packet_item_id)} className="warning-card">
	                                  <FileText size={15} />
	                                  <span>
	                                    {packetItemTitle(item)} · {packetScalar(item.authority_label)}
	                                    {packetScalar(payload.title) ? ` · ${packetScalar(payload.title)}` : ""}
	                                    {warnings.length ? ` · warnings: ${warnings.join(", ")}` : ""}
	                                  </span>
	                                </div>
	                              );
	                            })}
	                            {items.length > 6 ? <small>{items.length - 6} additional items in this lane.</small> : null}
	                          </div>
	                        ))}
	                        <div className="spine-summary-card">
	                          <strong>Budget summary</strong>
	                          <pre className="json-preview">{JSON.stringify(mergedPacketDetail.packet.budget_summary ?? {}, null, 2)}</pre>
	                        </div>
	                        <div className="spine-summary-card">
	                          <strong>Merge diagnostics</strong>
	                          <small>{mergedPacketDetail.merge_diagnostics.length} unresolved diagnostics.</small>
	                          {(mergedPacketDetail.merge_diagnostics ?? []).slice(0, 6).map((diagnostic, index) => (
	                            <p key={`${packetScalar(diagnostic.diagnostic_type)}-${index}`}>
	                              {packetScalar(diagnostic.diagnostic_type)} · {packetScalar(diagnostic.conflict_type) || packetScalar(diagnostic.why_flagged)}
	                            </p>
	                          ))}
	                        </div>
	                      </div>
	                    ) : null}
	                    <div className="spine-summary-card">
	                      <div className="section-heading">
	                        <strong>GM-Private Session Prep Draft</strong>
	                        <span className="badge-row">
	                          <StatusBadge label="draft-only" tone="warn" />
	                          <StatusBadge label="not canon" tone="warn" />
	                          {latestSessionPrepDraft ? <StatusBadge label={`generation ${latestSessionPrepDraft.latest_generation_status}`} tone={latestSessionPrepDraft.latest_generation_status === "failed" ? "warn" : latestSessionPrepDraft.latest_generation_status === "succeeded" ? "ok" : ""} /> : null}
	                        </span>
	                      </div>
	                      <p className="muted-block">Generates cited GM-private session prep draft blocks from the exact merged packet. It does not save prep, write Notes, publish, update canon, memory, progress, or planning.</p>
	                      {prepSessionProvider ? <p className="muted">Закрепен получател за сесията: {prepSessionProvider.label} · {prepSessionProvider.model_id} · {prepSessionProvider.base_url}</p> : null}
	                      {prepSessionProvider ? <PinnedParameters values={prepSessionProvider.generation_params} /> : null}
	                      <div className="token-actions">
	                        <button
	                          onClick={() => generateSessionPrepDraftBlocks()}
	                          disabled={!sessionPrepProvider || !activeMergedPacketId || !latestMergedPacket?.usable_for_6b4 || generateSessionPrepDraft.isPending || latestSessionPrepDraft?.latest_generation_status === "running"}
	                        >
	                          Generate session prep draft
	                        </button>
	                        {latestSessionPrepDraft?.latest_usable_draft_id ? (
	                          <button onClick={() => setSelectedSessionPrepDraftId(latestSessionPrepDraft.latest_usable_draft_id)} disabled={sessionPrepDraftDetailQuery.isFetching}>
	                            View latest session draft
	                          </button>
	                        ) : null}
	                        {sessionPrepDraftDetail ? (
	                          <button onClick={() => discardSessionPrepDraft.mutate(sessionPrepDraftDetail.id)} disabled={discardSessionPrepDraft.isPending || sessionPrepDraftDetail.status === "discarded"}>
	                            Discard session draft
	                          </button>
	                        ) : null}
	                        {sessionPrepDraftDetail ? (
	                          <button
	                            onClick={() => saveSelectedSessionPrepBlocks()}
	                            disabled={!sessionPrepDraftDetail.usable_for_future_save || !selectedSessionSaveBlocks.length || saveSessionPrepDraftBlocks.isPending}
	                          >
	                            Save selected as private session prep
	                          </button>
	                        ) : null}
	                      </div>
	                      {latestSessionPrepDraft?.latest_safe_error_message ? (
	                        <div className="warning-card">
	                          <AlertTriangle size={15} />
	                          <span>
	                            {latestSessionPrepDraft.previous_draft_preserved ? "Latest rerun failed; previous draft preserved. " : ""}
	                            {latestSessionPrepDraft.latest_safe_error_message}
	                          </span>
	                        </div>
	                      ) : null}
	                      {latestSessionPrepDraft?.latest_generation ? (
	                        <div className="badge-row">
	                          <StatusBadge label={`merged ${latestSessionPrepDraft.latest_generation.merged_packet_hash.slice(0, 10)}`} />
	                          <StatusBadge label={`provider ${latestSessionPrepDraft.latest_generation.provider_payload_hash.slice(0, 10)}`} />
	                          <StatusBadge label={`prompt ${latestSessionPrepDraft.latest_generation.rendered_prompt_hash.slice(0, 10)}`} />
	                        </div>
	                      ) : null}
	                      {(latestSessionPrepDraft?.packet_stale_reasons ?? []).length ? <small>Packet provenance warnings: {latestSessionPrepDraft?.packet_stale_reasons.join(", ")}</small> : null}
	                      {sessionPrepDraftDetail ? (
	                        <div className="spine-status-grid">
	                          {!sessionPrepDraftDetail.usable_for_future_save ? (
	                            <div className="warning-card">
	                              <AlertTriangle size={15} />
	                              <span>This draft cannot be saved as session prep until stale, discarded, or redacted lineage is refreshed.</span>
	                            </div>
	                          ) : null}
	                          {sessionPrepDraftDetail.blocks.map((block) => {
	                            const edit = sessionPrepBlockEdits[block.id] ?? { title: block.current_title, body_markdown: block.current_body_markdown };
	                            const dismissed = block.status === "dismissed";
	                            return (
	                              <div key={block.id} className="spine-summary-card">
	                                <div className="section-heading">
	                                  <strong>{block.block_type.replace(/_/g, " ")}</strong>
	                                  <span className="badge-row">
	                                    <StatusBadge label={block.stance.replace(/_/g, " ")} />
	                                    <StatusBadge label={block.status} tone={dismissed ? "warn" : "ok"} />
	                                    <StatusBadge label={`v${block.edit_version}`} />
	                                    {block.redacted ? <StatusBadge label="redacted" tone="warn" /> : null}
	                                  </span>
	                                </div>
	                                <label className="checkbox-row">
	                                  <input
	                                    type="checkbox"
	                                    checked={Boolean(selectedSessionPrepBlockIds[block.id])}
	                                    onChange={(event) => setSelectedSessionPrepBlockIds((old) => ({ ...old, [block.id]: event.target.checked }))}
	                                    disabled={dismissed || block.redacted || !sessionPrepDraftDetail.usable_for_future_save}
	                                  />
	                                  <span>Save this exact draft block version</span>
	                                </label>
	                                <small>Authorities: {block.used_authority_labels.join(", ") || "none"}</small>
	                                <small>Citations: {block.merged_packet_item_ids.join(", ")}</small>
	                                {block.authority_notes.length ? (
	                                  <small>{block.authority_notes.map((note) => `${packetScalar(note.authority_label)}: ${packetScalar(note.note)}`).join(" · ")}</small>
	                                ) : null}
	                                {(block.warnings ?? []).length ? (
	                                  <small>Warnings: {block.warnings.map((warning) => packetScalar(warning.code)).filter(Boolean).join(", ")}</small>
	                                ) : null}
	                                <label>
	                                  <span>Title</span>
	                                  <input
	                                    value={edit.title}
	                                    onChange={(event) => setSessionPrepBlockEdits((old) => ({ ...old, [block.id]: { ...edit, title: event.target.value } }))}
	                                    disabled={dismissed || block.redacted}
	                                  />
	                                </label>
	                                <label>
	                                  <span>Body</span>
	                                  <textarea
	                                    value={edit.body_markdown}
	                                    onChange={(event) => setSessionPrepBlockEdits((old) => ({ ...old, [block.id]: { ...edit, body_markdown: event.target.value } }))}
	                                    disabled={dismissed || block.redacted}
	                                  />
	                                </label>
	                                <SafeMarkdownRenderer body={edit.body_markdown} />
	                                <div className="token-actions">
	                                  <button
	                                    onClick={() => patchSessionPrepDraftBlock.mutate({ block, title: edit.title, body_markdown: edit.body_markdown })}
	                                    disabled={dismissed || block.redacted || patchSessionPrepDraftBlock.isPending}
	                                  >
	                                    Save draft edit
	                                  </button>
	                                  <button onClick={() => patchSessionPrepDraftBlock.mutate({ block, status: "dismissed" })} disabled={dismissed || block.redacted || patchSessionPrepDraftBlock.isPending}>
	                                    Dismiss block
	                                  </button>
	                                </div>
	                              </div>
	                            );
	                          })}
	                        </div>
	                      ) : latestSessionPrepDraft?.draft_exists ? (
	                        <small>Select the latest session draft to inspect editable blocks.</small>
	                      ) : (
	                        <small>No session prep draft generated for this merged packet.</small>
	                      )}
	                      <div className="spine-summary-card">
	                        <div className="section-heading">
	                          <strong>Saved Session Prep</strong>
	                          <span className="badge-row">
	                            <StatusBadge label="GM-private" tone="warn" />
	                            <StatusBadge label="not canon" tone="warn" />
	                            <StatusBadge label="not evidence" tone="warn" />
	                          </span>
	                        </div>
	                        <p className="muted-block">Saved session prep is operational prep only. It is not a Note, memory, campaign truth, player-safe text, or provider context.</p>
	                        <label className="checkbox-row">
	                          <input type="checkbox" checked={showArchivedSavedSessionPrep} onChange={(event) => setShowArchivedSavedSessionPrep(event.target.checked)} />
	                          <span>Show archived saved session prep</span>
	                        </label>
	                        {savedSessionPrepBlocks.length ? (
	                          <div className="spine-status-grid">
	                            {savedSessionPrepBlocks.map((saved) => (
	                              <div key={saved.id} className="spine-summary-card">
	                                <div className="section-heading">
	                                  <strong>{saved.saved_session_prep_type.replace(/_/g, " ")}</strong>
	                                  <span className="badge-row">
	                                    <StatusBadge label={saved.status} tone={saved.status === "archived" ? "warn" : "ok"} />
	                                    <StatusBadge label={`v${saved.draft_block_edit_version}`} />
	                                    {saved.lineage.lineage_changed_after_save ? <StatusBadge label="lineage changed" tone="warn" /> : null}
	                                    {saved.lineage.lineage_redacted_or_invalid ? <StatusBadge label="lineage invalid" tone="warn" /> : null}
	                                    {saved.lineage.usable_as_saved_prep ? <StatusBadge label="usable snapshot" tone="ok" /> : <StatusBadge label="not active usable" tone="warn" />}
	                                  </span>
	                                </div>
	                                <small>GM-private / operational prep / not campaign canon / not evidence / not player-safe</small>
	                                <small>Authorities: {saved.used_authority_labels.join(", ") || "none"}</small>
	                                <small>Citations: {saved.merged_packet_item_ids.join(", ")}</small>
	                                {saved.authority_notes.length ? (
	                                  <small>{saved.authority_notes.map((note) => `${packetScalar(note.authority_label)}: ${packetScalar(note.note)}`).join(" · ")}</small>
	                                ) : null}
	                                {saved.lineage.warnings.length ? <small>Lineage: {saved.lineage.warnings.join(", ")}</small> : null}
	                                {(saved.warnings ?? []).length ? (
	                                  <small>Warnings: {saved.warnings.map((warning) => packetScalar(warning.code)).filter(Boolean).join(", ")}</small>
	                                ) : null}
	                                <strong>{saved.saved_title}</strong>
	                                <SafeMarkdownRenderer body={saved.saved_body_markdown} />
	                                <div className="token-actions">
	                                  <button
	                                    onClick={() => archiveSavedSessionPrepBlock.mutate(saved)}
	                                    disabled={saved.status === "archived" || archiveSavedSessionPrepBlock.isPending}
	                                  >
	                                    Archive saved snapshot
	                                  </button>
	                                </div>
	                              </div>
	                            ))}
	                          </div>
	                        ) : (
	                          <small>No saved session prep snapshots for this source.</small>
	                        )}
	                      </div>
	                    </div>
	                  </div>
	                </div>
	              </div>
	            </div>
	          ) : null}
        </section>
      </div>
    </div>
  );
}

export function PartyTrackerWidget(props: SharedWidgetProps) {
  if (props.selectedCampaignId && props.workspaceReady === false) return <EmptyText text="Resolving working context…" />;
  return <ScopedPartyTrackerWidget key={props.selectedCampaignId ?? "no-campaign"} {...props} />;
}

function ScopedPartyTrackerWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const advanced = props.advancedInterface === true;
  const [sheetTarget, setSheetTarget] = useState<string | null>(null);
  const [creatingEntity, setCreatingEntity] = useState(false);
  const [selectedEntityId, setSelectedEntityId] = useState<string | null>(null);
  const [selectedFieldId, setSelectedFieldId] = useState<string | null>(null);
  const [creatingField, setCreatingField] = useState(false);
  const [entityKind, setEntityKind] = useState<EntityKind>("pc");
  const [entityName, setEntityName] = useState("");
  const [entityDisplayName, setEntityDisplayName] = useState("");
  const [entityVisibility, setEntityVisibility] = useState<"private" | "public_known">("private");
  const [entityPortraitId, setEntityPortraitId] = useState<string | null>(null);
  const [entityTags, setEntityTags] = useState("");
  const [entityNotes, setEntityNotes] = useState("");
  const [fieldKey, setFieldKey] = useState("");
  const [fieldLabel, setFieldLabel] = useState("");
  const [fieldType, setFieldType] = useState<CustomFieldType>("short_text");
  const [fieldAppliesTo, setFieldAppliesTo] = useState<EntityKind[]>(["pc"]);
  const [fieldOptions, setFieldOptions] = useState("");
  const [fieldDefaultValue, setFieldDefaultValue] = useState("");
  const [fieldPublicByDefault, setFieldPublicByDefault] = useState(false);
  const [fieldRequired, setFieldRequired] = useState(false);
  const [fieldSortOrder, setFieldSortOrder] = useState(0);
  const [fieldValueDrafts, setFieldValueDrafts] = useState<Record<string, string>>({});
  const [memberIds, setMemberIds] = useState<string[]>([]);
  const [partyFieldState, setPartyFieldState] = useState<Record<string, { selected: boolean; public_visible: boolean }>>({});
  const [partyLayout, setPartyLayout] = useState<PartyLayout>("standard");
  const entityDraft = JSON.stringify([entityKind, entityName, entityDisplayName, entityVisibility, entityPortraitId, splitTags(entityTags), entityNotes]);
  const fieldDraft = JSON.stringify([fieldKey, fieldLabel, fieldType, fieldAppliesTo, splitTags(fieldOptions), fieldDefaultValue, fieldPublicByDefault, fieldRequired, fieldSortOrder]);
  const valuesDraft = JSON.stringify(fieldValueDrafts);
  const partyDraft = JSON.stringify([partyLayout, memberIds, partyFieldState]);
  const entityBaseline = useRef(entityDraft);
  const fieldBaseline = useRef(fieldDraft);
  const valuesBaseline = useRef(valuesDraft);
  const partyBaseline = useRef(partyDraft);
  const loadedEntityId = useRef<string | null>(null);
  const loadedValuesId = useRef<string | null>(null);
  const loadedFieldId = useRef<string | null>(null);
  const entityDirty = entityDraft !== entityBaseline.current;
  const fieldDirty = fieldDraft !== fieldBaseline.current;
  const valuesDirty = valuesDraft !== valuesBaseline.current;
  const partyDirty = partyDraft !== partyBaseline.current;
  const entitySaveStatus = useUnsavedChanges(entityDirty, "Actor metadata");
  const fieldSaveStatus = useUnsavedChanges(fieldDirty, "Custom field definition");
  const valuesSaveStatus = useUnsavedChanges(valuesDirty, "Actor field values");
  const partySaveStatus = useUnsavedChanges(partyDirty, "Party configuration");

  const entitiesQuery = useQuery({
    queryKey: ["entities", props.selectedCampaignId],
    queryFn: () => api.entities(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const fieldsQuery = useQuery({
    queryKey: ["custom-fields", props.selectedCampaignId],
    queryFn: () => api.customFields(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const partyQuery = useQuery({
    queryKey: ["party-tracker", props.selectedCampaignId],
    queryFn: () => api.partyTracker(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const assetsQuery = useQuery({
    queryKey: ["assets", props.selectedCampaignId],
    queryFn: () => api.assets(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });

  const entities = entitiesQuery.data?.entities ?? [];
  const fields = fieldsQuery.data?.fields ?? [];
  const party = partyQuery.data;
  const selectedEntity = useMemo(() => creatingEntity ? null : entities.find((entity) => entity.id === selectedEntityId) ?? null, [creatingEntity, entities, selectedEntityId]);
  const selectedField = useMemo(() => (creatingField ? null : fields.find((field) => field.id === selectedFieldId) ?? null), [creatingField, fields, selectedFieldId]);
  const portraitAssets = (assetsQuery.data ?? []).filter((asset) => asset.kind === "npc_portrait" || asset.kind === "handout_image" || asset.kind === "scene_image");

  useEffect(() => {
    if (creatingEntity) return;
    if (selectedEntityId && entities.some((entity) => entity.id === selectedEntityId)) return;
    if (entityDirty || valuesDirty) return;
    setSelectedEntityId(entities[0]?.id ?? null);
  }, [creatingEntity, entities, selectedEntityId]);

  useEffect(() => {
    if (creatingField) return;
    if (selectedFieldId && fields.some((field) => field.id === selectedFieldId)) return;
    if (fieldDirty) return;
    setSelectedFieldId(fields[0]?.id ?? null);
  }, [creatingField, fields, selectedFieldId]);

  useEffect(() => {
    if (!selectedEntity) return;
    if (loadedEntityId.current === selectedEntity.id && entityDirty) return;
    loadedEntityId.current = selectedEntity.id;
    entityBaseline.current = JSON.stringify([selectedEntity.kind, selectedEntity.name, selectedEntity.display_name ?? "", selectedEntity.visibility, selectedEntity.portrait_asset_id, selectedEntity.tags, selectedEntity.notes]);
    setEntityKind(selectedEntity.kind);
    setEntityName(selectedEntity.name);
    setEntityDisplayName(selectedEntity.display_name ?? "");
    setEntityVisibility(selectedEntity.visibility);
    setEntityPortraitId(selectedEntity.portrait_asset_id);
    setEntityTags(selectedEntity.tags.join(", "));
    setEntityNotes(selectedEntity.notes);
  }, [selectedEntity]);

  useEffect(() => {
    if (!selectedEntity) return;
    if (loadedValuesId.current === selectedEntity.id && valuesDirty) return;
    loadedValuesId.current = selectedEntity.id;
    const nextDrafts: Record<string, string> = {};
    for (const field of fields) nextDrafts[field.key] = fieldValueToDraft(field, selectedEntity.field_values[field.key] ?? field.default_value);
    valuesBaseline.current = JSON.stringify(nextDrafts);
    setFieldValueDrafts(nextDrafts);
  }, [fields, selectedEntity]);

  useEffect(() => {
    if (!selectedField) return;
    if (loadedFieldId.current === selectedField.id && fieldDirty) return;
    loadedFieldId.current = selectedField.id;
    fieldBaseline.current = JSON.stringify([selectedField.key, selectedField.label, selectedField.field_type, selectedField.applies_to, selectedField.options, fieldValueToDraft(selectedField, selectedField.default_value), selectedField.public_by_default, selectedField.required, selectedField.sort_order]);
    setFieldKey(selectedField.key);
    setFieldLabel(selectedField.label);
    setFieldType(selectedField.field_type);
    setFieldAppliesTo(selectedField.applies_to);
    setFieldOptions(selectedField.options.join(", "));
    setFieldDefaultValue(fieldValueToDraft(selectedField, selectedField.default_value));
    setFieldPublicByDefault(selectedField.public_by_default);
    setFieldRequired(selectedField.required);
    setFieldSortOrder(selectedField.sort_order);
  }, [selectedField]);

  useEffect(() => {
    if (!party) return;
    if (partyDirty) return;
    setPartyLayout(party.layout);
    setMemberIds(party.members.map((member) => member.entity_id));
    const next: Record<string, { selected: boolean; public_visible: boolean }> = {};
    for (const field of fields) next[field.id] = { selected: false, public_visible: field.public_by_default };
    for (const partyField of party.fields) next[partyField.field_definition_id] = { selected: true, public_visible: partyField.public_visible };
    partyBaseline.current = JSON.stringify([party.layout, party.members.map((member) => member.entity_id), next]);
    setPartyFieldState(next);
  }, [fields, party]);

  function invalidatePartyData(entity?: EntityRecord) {
    void queryClient.invalidateQueries({ queryKey: ["vision"] });
    void queryClient.invalidateQueries({ queryKey: ["player-display"] });
    if (entity) queryClient.setQueryData<{ entities: EntityRecord[] }>(["entities", props.selectedCampaignId], (current) => ({ entities: [...(current?.entities ?? []).filter((item) => item.id !== entity.id), entity] }));
    void queryClient.invalidateQueries({ queryKey: ["entities", props.selectedCampaignId] });
    void queryClient.invalidateQueries({ queryKey: ["party-tracker", props.selectedCampaignId] });
  }

  function invalidateFields(field?: CustomFieldDefinition, select = true) {
    void queryClient.invalidateQueries({ queryKey: ["vision"] });
    void queryClient.invalidateQueries({ queryKey: ["player-display"] });
    if (select) {
      setCreatingField(false);
      if (field) setSelectedFieldId(field.id);
    }
    if (field) queryClient.setQueryData<{ fields: CustomFieldDefinition[] }>(["custom-fields", props.selectedCampaignId], (current) => ({ fields: [...(current?.fields ?? []).filter((item) => item.id !== field.id), field] }));
    void queryClient.invalidateQueries({ queryKey: ["custom-fields", props.selectedCampaignId] });
    void queryClient.invalidateQueries({ queryKey: ["party-tracker", props.selectedCampaignId] });
  }

  const createEntity = useMutation({
    onMutate: () => entityDraft,
    mutationFn: () =>
      api.createEntity(props.selectedCampaignId!, {
        kind: entityKind,
        name: entityName,
        display_name: entityDisplayName || null,
        visibility: entityVisibility,
        portrait_asset_id: entityPortraitId,
        tags: splitTags(entityTags),
        notes: entityNotes
      }),
    onSuccess: (entity, _variables, submittedDraft) => {
      if (entityDraft === submittedDraft) {
        entityBaseline.current = JSON.stringify([entity.kind, entity.name, entity.display_name ?? "", entity.visibility, entity.portrait_asset_id, entity.tags, entity.notes]);
        setCreatingEntity(false);
        setSelectedEntityId(entity.id);
      }
      invalidatePartyData(entity);
    }
  });
  const saveEntity = useMutation({
    mutationFn: () =>
      api.patchEntity(selectedEntityId!, {
        kind: entityKind,
        name: entityName,
        display_name: entityDisplayName || null,
        visibility: entityVisibility,
        portrait_asset_id: entityPortraitId,
        tags: splitTags(entityTags),
        notes: entityNotes
      }),
    onSuccess: (entity) => {
      if (selectedEntityId === entity.id) entityBaseline.current = JSON.stringify([entity.kind, entity.name, entity.display_name ?? "", entity.visibility, entity.portrait_asset_id, entity.tags, entity.notes]);
      invalidatePartyData(entity);
    }
  });
  const createField = useMutation({
    onMutate: () => fieldDraft,
    mutationFn: () =>
      api.createCustomField(props.selectedCampaignId!, {
        key: fieldKey,
        label: fieldLabel,
        field_type: fieldType,
        applies_to: fieldAppliesTo,
        required: fieldRequired,
        default_value: draftToFieldValue({ ...(selectedField ?? fields[0]), field_type: fieldType, options: splitTags(fieldOptions) } as CustomFieldDefinition, fieldDefaultValue),
        options: splitTags(fieldOptions),
        public_by_default: fieldPublicByDefault,
        sort_order: fieldSortOrder
      }),
    onSuccess: (field, _variables, submittedDraft) => {
      if (fieldDraft === submittedDraft) fieldBaseline.current = JSON.stringify([field.key, field.label, field.field_type, field.applies_to, field.options, fieldValueToDraft(field, field.default_value), field.public_by_default, field.required, field.sort_order]);
      invalidateFields(field, fieldDraft === submittedDraft);
    }
  });
  const saveField = useMutation({
    mutationFn: () =>
      api.patchCustomField(selectedFieldId!, {
        label: fieldLabel,
        applies_to: fieldAppliesTo,
        required: fieldRequired,
        default_value: draftToFieldValue(selectedField!, fieldDefaultValue),
        options: splitTags(fieldOptions),
        public_by_default: fieldPublicByDefault,
        sort_order: fieldSortOrder
      }),
    onSuccess: (field) => {
      fieldBaseline.current = JSON.stringify([field.key, field.label, field.field_type, field.applies_to, field.options, fieldValueToDraft(field, field.default_value), field.public_by_default, field.required, field.sort_order]);
      invalidateFields(field);
    }
  });
  const saveFieldValues = useMutation({
    mutationFn: () => {
      const values: Record<string, unknown | null> = {};
      for (const field of fields.filter((item) => item.applies_to.includes(entityKind))) {
        values[field.key] = draftToFieldValue(field, fieldValueDrafts[field.key] ?? "");
      }
      return api.patchEntityFieldValues(selectedEntityId!, values);
    },
    onSuccess: (entity) => {
      if (selectedEntityId === entity.id) {
        const savedValues: Record<string, string> = {};
        for (const field of fields) savedValues[field.key] = fieldValueToDraft(field, entity.field_values[field.key] ?? field.default_value);
        valuesBaseline.current = JSON.stringify(savedValues);
      }
      invalidatePartyData(entity);
    }
  });
  const saveParty = useMutation({
    onMutate: () => partyDraft,
    mutationFn: () =>
      api.patchPartyTracker(props.selectedCampaignId!, {
        layout: partyLayout,
        member_ids: memberIds,
        fields: fields
          .filter((field) => partyFieldState[field.id]?.selected)
          .map((field) => ({ field_definition_id: field.id, public_visible: Boolean(partyFieldState[field.id]?.public_visible) }))
      }),
    onSuccess: (result, _variables, submittedDraft) => {
      const savedFields: Record<string, { selected: boolean; public_visible: boolean }> = {};
      for (const field of fields) savedFields[field.id] = { selected: false, public_visible: field.public_by_default };
      for (const field of result.fields) savedFields[field.field_definition_id] = { selected: true, public_visible: field.public_visible };
      partyBaseline.current = JSON.stringify([result.layout, result.members.map((member) => member.entity_id), savedFields]);
      if (partyDraft === submittedDraft) {
        setPartyLayout(result.layout);
        setMemberIds(result.members.map((member) => member.entity_id));
        setPartyFieldState(savedFields);
      }
      queryClient.setQueryData(["party-tracker", props.selectedCampaignId], result);
    }
  });
  const publishParty = useMutation({
    mutationFn: () => api.playerDisplayShowParty(props.selectedCampaignId!),
    onSuccess: (state) => {
      queryClient.setQueryData(["player-display"], state);
      broadcastDisplayChange(state);
      void queryClient.invalidateQueries({ queryKey: ["player-display"] });
    }
  });

  if (!props.selectedCampaignId) return <EmptyText text="Select a campaign to manage party entities." />;

  const error =
    entitiesQuery.error ??
    fieldsQuery.error ??
    partyQuery.error ??
    assetsQuery.error ??
    createEntity.error ??
    saveEntity.error ??
    createField.error ??
    saveField.error ??
    saveFieldValues.error ??
    saveParty.error ??
    publishParty.error;

  const partyMembers = memberIds.map((id) => entities.find((entity) => entity.id === id)).filter((entity): entity is EntityRecord => Boolean(entity));
  const partyFields = fields.filter((field) => partyFieldState[field.id]?.selected);

  function beginNewActor() {
    if ((entityDirty || valuesDirty) && !confirmDiscardUnsavedChanges()) return;
    setCreatingEntity(true);
    setSelectedEntityId(null);
    loadedEntityId.current = null;
    loadedValuesId.current = null;
    entityBaseline.current = JSON.stringify(["npc", "", "", "private", null, [], ""]);
    valuesBaseline.current = JSON.stringify({});
    setEntityKind("npc");
    setEntityName("");
    setEntityDisplayName("");
    setEntityVisibility("private");
    setEntityPortraitId(null);
    setEntityTags("");
    setEntityNotes("");
    setFieldValueDrafts({});
  }

  const sheetBusy = createEntity.isPending || saveEntity.isPending || saveFieldValues.isPending;
  function openSheet(target: string) {
    if (sheetBusy || ((entityDirty || valuesDirty) && !confirmDiscardUnsavedChanges())) return;
    setSheetTarget(target);
  }

  return (
    <div className={`party-widget${advanced ? "" : " actors-simple"}`}>
      {sheetTarget && <CharacterEditor key={sheetTarget} campaign={props.selectedCampaignId}
        session={props.sessions.find(s=>s.id===props.selectedSessionId)}
        entityId={sheetTarget==="new"?undefined:sheetTarget}
        portraitId={entities.find(e=>e.id===sheetTarget)?.portrait_asset_id}
        close={()=>setSheetTarget(null)} saved={entity=>{
          loadedEntityId.current=null;
          loadedValuesId.current=null;
          setCreatingEntity(false);
          invalidatePartyData(entity);
          void queryClient.invalidateQueries({queryKey:["figure-case",props.selectedCampaignId]});
          void queryClient.invalidateQueries({queryKey:["scene-map-tokens"]});
          setSelectedEntityId(entity.id);
          setSheetTarget(null);
        }}/>}
      <div className="notes-columns">
        <div className="notes-list">
          <strong>{advanced ? "Entities" : "Персонажи и материали"}</strong>
          {!advanced ? <button onClick={beginNewActor} disabled={createEntity.isPending || saveEntity.isPending || saveFieldValues.isPending}><Plus size={14} /> Нов персонаж</button> : null}
          <button type="button" onClick={()=>openSheet("new")} disabled={sheetBusy}><Upload size={15}/> Импортирай лист</button>
          <EntityList items={entities} selectedId={selectedEntityId} label={(entity) => advanced ? `${entity.name} · ${entity.kind}` : entity.name} onSelect={(entity) => {
            if (createEntity.isPending || saveEntity.isPending || saveFieldValues.isPending || entity.id === selectedEntityId) return;
            if ((entityDirty || valuesDirty) && !confirmDiscardUnsavedChanges()) return;
            setCreatingEntity(false);
            setSelectedEntityId(entity.id);
          }} />
        </div>
        {advanced ? <div className="notes-list">
          <strong>Fields</strong>
          <EntityList
            items={fields}
            selectedId={creatingField ? null : selectedFieldId}
            label={(field) => `${field.label} · ${field.field_type}`}
            onSelect={(field) => {
              if (createField.isPending || saveField.isPending || field.id === selectedFieldId) return;
              if (fieldDirty && !confirmDiscardUnsavedChanges()) return;
              setCreatingField(false);
              setSelectedFieldId(field.id);
            }}
          />
        </div> : null}
      </div>

      {advanced || selectedEntity || creatingEntity ? <div className="party-section">
        <strong>{advanced ? "Entity" : creatingEntity ? "Нов персонаж" : "Бележки за персонажа"}</strong>
        {selectedEntity?.kind==="pc" && <button type="button" disabled={sheetBusy} onClick={()=>openSheet(selectedEntity.id)}><BookOpen size={15}/> Лист на героя</button>}
        <small role="status">{entitySaveStatus}</small>
        <div className="token-grid">

          <label>
            <span>{advanced ? "Name" : "Име"}</span>
            <input value={entityName} onChange={(event) => setEntityName(event.target.value)} aria-label="Entity name" />
          </label>

          <label>
            <span>{advanced ? "Portrait" : "Портрет"}</span>
            <select value={entityPortraitId ?? ""} onChange={(event) => setEntityPortraitId(event.target.value || null)} aria-label="Entity portrait">
              <option value="">{advanced ? "No portrait" : "Без портрет"}</option>
              {portraitAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.name} · {asset.visibility}
                </option>
              ))}
            </select>
          </label>

        </div>
        <details className="assistant-actor-metadata" open={advanced ? true : undefined}>
          <summary>{advanced ? "Actor metadata" : "Още за персонажа"}</summary>
          <div className="token-grid">
            <label>
            <span>{advanced ? "Kind" : "Вид"}</span>
            <select value={entityKind} onChange={(event) => setEntityKind(event.target.value as EntityKind)} aria-label="Entity kind">
              {entityKinds.map((kind) => (
                <option key={kind} value={kind}>
                  {kind}
                </option>
              ))}
            </select>
          </label>
            <label>
            <span>{advanced ? "Display" : "Име пред играчите"}</span>
            <input value={entityDisplayName} onChange={(event) => setEntityDisplayName(event.target.value)} aria-label="Entity display name" />
          </label>
            <label>
            <span>{advanced ? "Visibility" : "Какво знаят играчите"}</span>
            <select value={entityVisibility} onChange={(event) => setEntityVisibility(event.target.value as "private" | "public_known")} aria-label="Entity visibility">
              <option value="private">{advanced ? "Private" : "Лично за водещия"}</option>
              <option value="public_known">{advanced ? "Public known" : "Познат на играчите"}</option>
            </select>
          </label>
            <label>
            <span>{advanced ? "Tags" : "Етикети"}</span>
            <input value={entityTags} onChange={(event) => setEntityTags(event.target.value)} aria-label="Entity tags" />
          </label>
          </div>
        </details>
        <textarea value={entityNotes} onChange={(event) => setEntityNotes(event.target.value)} placeholder={advanced ? "Private entity notes" : "Лични бележки за водещия"} aria-label="Entity notes" />
        <div className="token-actions">
          {advanced || creatingEntity ? <button onClick={() => { if (!valuesDirty || confirmDiscardUnsavedChanges()) createEntity.mutate(); }} disabled={!entityName.trim() || createEntity.isPending || saveEntity.isPending || saveFieldValues.isPending}>
            <Plus size={14} /> {advanced ? "New entity" : "Създай персонажа"}
          </button> : null}
          {advanced || selectedEntity ? <button onClick={() => saveEntity.mutate()} disabled={!selectedEntityId || !entityName.trim() || saveEntity.isPending || createEntity.isPending}>
            {advanced ? "Save entity" : "Запази персонажа"}
          </button> : null}
        </div>
      </div> : <EmptyText text="Добави персонаж с име, портрет и лична бележка. Останалите подробности могат да почакат." />}

      {advanced ? <div className="party-section">
        <strong>Custom field</strong>
        <small role="status">{fieldSaveStatus}</small>
        <div className="token-grid">
          <label>
            <span>Key</span>
            <input value={fieldKey} onChange={(event) => setFieldKey(event.target.value)} aria-label="Custom field key" disabled={Boolean(selectedField)} />
          </label>
          <label>
            <span>Label</span>
            <input value={fieldLabel} onChange={(event) => setFieldLabel(event.target.value)} aria-label="Custom field label" />
          </label>
          <label>
            <span>Type</span>
            <select value={fieldType} onChange={(event) => setFieldType(event.target.value as CustomFieldType)} aria-label="Custom field type" disabled={Boolean(selectedField)}>
              {customFieldTypes.map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Applies</span>
            <input value={fieldAppliesTo.join(", ")} onChange={(event) => setFieldAppliesTo(splitTags(event.target.value) as EntityKind[])} aria-label="Custom field applies to" />
          </label>
          <label>
            <span>Options</span>
            <input value={fieldOptions} onChange={(event) => setFieldOptions(event.target.value)} aria-label="Custom field options" />
          </label>
          <label>
            <span>Default</span>
            <input value={fieldDefaultValue} onChange={(event) => setFieldDefaultValue(event.target.value)} aria-label="Custom field default value" />
          </label>
          <label>
            <span>Sort</span>
            <input type="number" value={fieldSortOrder} onChange={(event) => setFieldSortOrder(Number(event.target.value))} aria-label="Custom field sort order" />
          </label>
          <label className="check-row">
            <input type="checkbox" checked={fieldPublicByDefault} onChange={(event) => setFieldPublicByDefault(event.target.checked)} />
            <span>Public by default</span>
          </label>
          <label className="check-row">
            <input type="checkbox" checked={fieldRequired} onChange={(event) => setFieldRequired(event.target.checked)} />
            <span>Required</span>
          </label>
        </div>
        <div className="token-actions">
          <button onClick={() => createField.mutate()} disabled={!fieldKey.trim() || !fieldLabel.trim() || createField.isPending || saveField.isPending}>
            <Plus size={14} /> New field
          </button>
          <button onClick={() => saveField.mutate()} disabled={!selectedFieldId || !fieldLabel.trim() || saveField.isPending || createField.isPending}>
            Save field
          </button>
          <button
            disabled={createField.isPending || saveField.isPending}
            onClick={() => {
              if (fieldDirty && !confirmDiscardUnsavedChanges()) return;
              fieldBaseline.current = JSON.stringify(["", "", "short_text", ["pc"], [], "", false, false, 0]);
              loadedFieldId.current = null;
              setCreatingField(true);
              setSelectedFieldId(null);
              setFieldKey("");
              setFieldLabel("");
              setFieldType("short_text");
              setFieldAppliesTo(["pc"]);
              setFieldOptions("");
              setFieldDefaultValue("");
              setFieldPublicByDefault(false);
              setFieldRequired(false);
              setFieldSortOrder(0);
            }}
          >
            Clear field form
          </button>
        </div>
      </div> : null}

      {(advanced || selectedEntity) && fields.some((field) => field.applies_to.includes(entityKind)) ? <div className="party-section">
        <strong>{advanced ? "Values" : "Свойства на персонажа"}</strong>
        <small role="status">{valuesSaveStatus}</small>
        <div className="token-grid">
          {fields
            .filter((field) => field.applies_to.includes(entityKind))
            .map((field) => (
              <label key={field.id}>
                <span>{field.label}</span>
                {field.field_type === "boolean" ? (
                  <select value={fieldValueDrafts[field.key] ?? ""} onChange={(event) => setFieldValueDrafts((current) => ({ ...current, [field.key]: event.target.value }))}>
                    <option value="">Unset</option>
                    <option value="true">True</option>
                    <option value="false">False</option>
                  </select>
                ) : field.field_type === "select" || field.field_type === "radio" ? (
                  <select value={fieldValueDrafts[field.key] ?? ""} onChange={(event) => setFieldValueDrafts((current) => ({ ...current, [field.key]: event.target.value }))}>
                    <option value="">Unset</option>
                    {field.options.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                ) : field.field_type === "image" ? (
                  <select value={fieldValueDrafts[field.key] ?? ""} onChange={(event) => setFieldValueDrafts((current) => ({ ...current, [field.key]: event.target.value }))}>
                    <option value="">Unset</option>
                    {portraitAssets.map((asset) => (
                      <option key={asset.id} value={asset.id}>
                        {asset.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    value={fieldValueDrafts[field.key] ?? ""}
                    onChange={(event) => setFieldValueDrafts((current) => ({ ...current, [field.key]: event.target.value }))}
                    placeholder={field.field_type === "resource" ? "current/max" : field.field_type}
                  />
                )}
              </label>
            ))}
        </div>
        <button onClick={() => saveFieldValues.mutate()} disabled={!selectedEntityId || saveFieldValues.isPending}>
          {advanced ? "Save values" : "Запази свойствата"}
        </button>
      </div> : null}

      <details className="party-section assistant-party-setup" open={advanced ? true : undefined}>
        <summary>{advanced ? "Party tracker" : "Група и показване на играчите"}</summary>
        <small role="status">{partySaveStatus}</small>
        <div className="token-actions">
          <select value={partyLayout} onChange={(event) => setPartyLayout(event.target.value as PartyLayout)} aria-label="Party layout">
            {partyLayouts.map((layout) => (
              <option key={layout} value={layout}>
                {layout}
              </option>
            ))}
          </select>
          <button
            onClick={() => selectedEntity && selectedEntity.kind === "pc" && !memberIds.includes(selectedEntity.id) && setMemberIds((current) => [...current, selectedEntity.id])}
            disabled={!selectedEntity || selectedEntity.kind !== "pc"}
          >
            {advanced ? "Add selected PC" : "Добави избрания герой"}
          </button>
          <button onClick={() => saveParty.mutate()} disabled={saveParty.isPending}>
            {advanced ? "Save party" : "Запази групата"}
          </button>
          <button onClick={() => publishParty.mutate()} disabled={publishParty.isPending || partyDirty} title={partyDirty ? "Save party changes before publishing." : undefined}>
            <Send size={14} /> {advanced ? "Publish party" : "Покажи групата на играчите"}
          </button>
        </div>
        <div className="party-roster">
          {partyMembers.map((entity) => (
            <button key={entity.id} className="entity selected" onClick={() => setMemberIds((current) => current.filter((id) => id !== entity.id))}>
              <span>{entity.display_name || entity.name}</span>
              <Trash2 size={13} />
            </button>
          ))}
        </div>
        <div className="party-field-list">
          {fields.map((field) => {
            const state = partyFieldState[field.id] ?? { selected: false, public_visible: field.public_by_default };
            return (
              <div key={field.id} className="party-field-row">
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={state.selected}
                    onChange={(event) => setPartyFieldState((current) => ({ ...current, [field.id]: { ...state, selected: event.target.checked } }))}
                  />
                  <span>{field.label}</span>
                </label>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={state.public_visible}
                    onChange={(event) => setPartyFieldState((current) => ({ ...current, [field.id]: { ...state, public_visible: event.target.checked } }))}
                  />
                  <span>{advanced ? "Public" : "Видимо за играчите"}</span>
                </label>
              </div>
            );
          })}
        </div>
        <div className={`party-card-preview layout-${partyLayout}`}>
          {partyMembers.map((entity) => (
            <div key={entity.id} className="party-card">
              <strong>{entity.display_name || entity.name}</strong>
              {advanced ? <span>{entity.kind} · {entity.visibility}</span> : null}
              {partyFields.map((field) => (
                <span key={field.id}>
                  {field.label}: {formatPartyValue(entity.field_values[field.key]) || "unset"}
                </span>
              ))}
            </div>
          ))}
        </div>
      </details>
      {error ? <ErrorLine error={error} /> : null}
    </div>
  );
}

function statusItemLabel(item: string | { label: string } | unknown): string {
  if (typeof item === "string") return item;
  if (item && typeof item === "object" && "label" in item && typeof (item as { label?: unknown }).label === "string") {
    return (item as { label: string }).label;
  }
  return "";
}

function statusDraft(items: Array<string | { label: string }> = []): string {
  return items.map(statusItemLabel).filter(Boolean).join(", ");
}

function conditionsDraft(items: Array<Record<string, unknown>> = []): string {
  return items
    .map((item) => (typeof item.label === "string" ? item.label : ""))
    .filter(Boolean)
    .join(", ");
}

function draftToConditionObjects(value: string): Array<Record<string, unknown>> {
  return splitTags(value).map((label) => ({ label }));
}

function draftToPublicStatus(value: string): Array<string> {
  return splitTags(value);
}

function numberOrNull(value: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function CombatTrackerWidget(props: SharedWidgetProps) {
  if (props.selectedCampaignId && props.workspaceReady === false) return <EmptyText text="Loading working context…" />;
  return <CombatScopeWidget key={props.selectedCampaignId} {...props} />;
}

function CombatScopeWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const advanced = props.advancedInterface === true;
  const [encounterSetupOpen, setEncounterSetupOpen] = useState(false);
  const [combatantEditorOpen, setCombatantEditorOpen] = useState(false);
  const [selectedEncounterId, setSelectedEncounterId] = useState<string | null>(null);
  const [selectedCombatantId, setSelectedCombatantId] = useState<string | null>(null);
  const [encounterTitle, setEncounterTitle] = useState("");
  const [encounterStatus, setEncounterStatus] = useState<CombatEncounterStatus>("active");
  const [combatantName, setCombatantName] = useState("");
  const [combatantDisposition, setCombatantDisposition] = useState<CombatantDisposition>("enemy");
  const [combatantEntityId, setCombatantEntityId] = useState<string | null>(null);
  const [sheetKey,setSheetKey]=useState<string|null>(null);
  const [combatantTokenId, setCombatantTokenId] = useState<string | null>(null);
  const [initiative, setInitiative] = useState("");
  const [armorClass, setArmorClass] = useState("");
  const [hpCurrent, setHpCurrent] = useState("");
  const [hpMax, setHpMax] = useState("");
  const [hpTemp, setHpTemp] = useState("0");
  const [conditions, setConditions] = useState("");
  const [publicStatus, setPublicStatus] = useState("");
  const [combatNotes, setCombatNotes] = useState("");
  const [publicVisible, setPublicVisible] = useState(false);
  const [isDefeated, setIsDefeated] = useState(false);
  const [encounterBaseline, setEncounterBaseline] = useState<CombatEncounter | null>(null);
  const [combatantBaseline, setCombatantBaseline] = useState<CombatantRecord | null>(null);
  const [preserveUnselectedEncounterDraft, setPreserveUnselectedEncounterDraft] = useState(false);
  const [preserveUnselectedCombatantDraft, setPreserveUnselectedCombatantDraft] = useState(false);
  const combatantEncounterRef = useRef<string | null>(null);
  const manualEncounterSceneRef = useRef<string | null | undefined>(undefined);

  const encountersQuery = useQuery({
    queryKey: ["combat-encounters", props.selectedCampaignId],
    queryFn: () => api.combatEncounters(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const sceneContextQuery = useQuery({
    queryKey: ["scene-context", props.selectedSceneId],
    queryFn: () => api.sceneContext(props.selectedSceneId!),
    enabled: Boolean(props.selectedSceneId)
  });
  const entitiesQuery = useQuery({
    queryKey: ["entities", props.selectedCampaignId],
    queryFn: () => api.entities(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const selectedSceneBelongsToCampaign = Boolean(
    props.selectedCampaignId &&
      props.selectedSceneId &&
      props.scenes.some((scene) => scene.id === props.selectedSceneId && scene.campaign_id === props.selectedCampaignId)
  );
  const sceneMapsQuery = useQuery({
    queryKey: ["scene-maps", props.selectedCampaignId, props.selectedSceneId],
    queryFn: () => api.sceneMaps(props.selectedCampaignId!, props.selectedSceneId!),
    enabled: selectedSceneBelongsToCampaign
  });

  const selectedSceneMap = sceneMapsQuery.data?.find((sceneMap) => sceneMap.is_active) ?? sceneMapsQuery.data?.[0] ?? null;
  const tokensQuery = useQuery({
    queryKey: ["scene-map-tokens", selectedSceneMap?.id],
    queryFn: () => api.sceneMapTokens(selectedSceneMap!.id),
    enabled: Boolean(selectedSceneMap?.id)
  });

  const encounters = encountersQuery.data?.encounters ?? [];
  const selectedEncounter = useMemo(
    () => encounters.find((encounter) => encounter.id === selectedEncounterId) ?? (!selectedEncounterId && !preserveUnselectedEncounterDraft ? encounters[0] ?? null : null),
    [encounters, preserveUnselectedEncounterDraft, selectedEncounterId]
  );
  const selectedCombatant = useMemo(
    () => selectedEncounter?.combatants.find((combatant) => combatant.id === selectedCombatantId) ?? (!selectedCombatantId && !preserveUnselectedCombatantDraft ? selectedEncounter?.combatants[0] ?? null : null),
    [preserveUnselectedCombatantDraft, selectedCombatantId, selectedEncounter]
  );
  const entities = entitiesQuery.data?.entities ?? [];
  const tokens = tokensQuery.data?.tokens ?? [];
  const encounterDirty = encounterTitle !== (encounterBaseline?.title ?? "") || encounterStatus !== (encounterBaseline?.status ?? "active");
  const combatantDirty = combatantBaseline ? (
    sheetKey !== (combatantBaseline.cast_key??null) || combatantName !== combatantBaseline.name || combatantDisposition !== combatantBaseline.disposition ||
    combatantEntityId !== combatantBaseline.entity_id || combatantTokenId !== combatantBaseline.token_id ||
    initiative !== (combatantBaseline.initiative === null ? "" : String(combatantBaseline.initiative)) ||
    armorClass !== (combatantBaseline.armor_class === null ? "" : String(combatantBaseline.armor_class)) ||
    hpCurrent !== (combatantBaseline.hp_current === null ? "" : String(combatantBaseline.hp_current)) ||
    hpMax !== (combatantBaseline.hp_max === null ? "" : String(combatantBaseline.hp_max)) ||
    hpTemp !== String(combatantBaseline.hp_temp) || conditions !== conditionsDraft(combatantBaseline.conditions) ||
    publicStatus !== statusDraft(combatantBaseline.public_status) || combatNotes !== combatantBaseline.notes ||
    publicVisible !== combatantBaseline.public_visible || isDefeated !== combatantBaseline.is_defeated
  ) : Boolean(combatantName || combatantDisposition !== "enemy" || combatantEntityId || combatantTokenId || initiative || armorClass || hpCurrent || hpMax ||
    hpTemp !== "0" || conditions || publicStatus || combatNotes || publicVisible || isDefeated);
  const encounterDraftStatus = useUnsavedChanges(encounterDirty, "Encounter");
  const combatantDraftStatus = useUnsavedChanges(combatantDirty, "Combatant");
  const encounterFingerprint = JSON.stringify([encounterTitle, encounterStatus]);
  const combatantFingerprint = JSON.stringify([sheetKey, combatantName, combatantDisposition, combatantEntityId, combatantTokenId, initiative, armorClass, hpCurrent, hpMax, hpTemp, conditions, publicStatus, combatNotes, publicVisible, isDefeated]);
  const latestDraftRef = useRef({ encounterId: selectedEncounter?.id, combatantId: selectedCombatant?.id, encounterFingerprint, combatantFingerprint, sceneId: props.selectedSceneId });
  latestDraftRef.current = { encounterId: selectedEncounter?.id, combatantId: selectedCombatant?.id, encounterFingerprint, combatantFingerprint, sceneId: props.selectedSceneId };
  function captureCombatDraft() {
    return { ...latestDraftRef.current, combatantIds: selectedEncounter?.combatants.map((item) => item.id) ?? [] };
  }
  const contextEncounterId = sceneContextQuery.data?.context?.active_encounter_id;
  const contextEncounterAvailable = encounters.some((encounter) => encounter.id === contextEncounterId);

  useEffect(() => {
    if (contextEncounterId && contextEncounterAvailable && manualEncounterSceneRef.current !== props.selectedSceneId && !encounterDirty && !combatantDirty) {
      setSelectedEncounterId(contextEncounterId);
    }
  }, [contextEncounterId, contextEncounterAvailable, props.selectedSceneId]);

  useEffect(() => {
    if (preserveUnselectedEncounterDraft) return;
    if (selectedEncounterId && encounters.some((encounter) => encounter.id === selectedEncounterId)) return;
    if (encounterDirty || combatantDirty) return;
    setSelectedEncounterId(contextEncounterAvailable ? contextEncounterId! : encounters[0]?.id ?? null);
  }, [contextEncounterAvailable, contextEncounterId, encounters, preserveUnselectedEncounterDraft, selectedEncounterId]);

  useEffect(() => {
    if (!selectedEncounter) return;
    if (encounterBaseline?.id === selectedEncounter.id && encounterDirty) return;
    loadEncounterDraft(selectedEncounter);
  }, [selectedEncounter]);

  useEffect(() => {
    if (!selectedEncounter) return;
    if (preserveUnselectedCombatantDraft) return;
    if (selectedCombatantId && selectedEncounter.combatants.some((combatant) => combatant.id === selectedCombatantId)) return;
    if (combatantDirty && combatantEncounterRef.current === selectedEncounter.id) return;
    setSelectedCombatantId(selectedEncounter.combatants[0]?.id ?? null);
  }, [preserveUnselectedCombatantDraft, selectedCombatantId, selectedEncounter]);

  useEffect(() => {
    const changedEncounter = Boolean(combatantEncounterRef.current && combatantEncounterRef.current !== selectedEncounter?.id);
    combatantEncounterRef.current = selectedEncounter?.id ?? null;
    if (!selectedCombatant) {
      if (selectedEncounter && (changedEncounter || (combatantBaseline && !selectedCombatantId))) clearCombatantDraft();
      return;
    }
    if (combatantBaseline?.id === selectedCombatant.id && combatantDirty) return;
    loadCombatantDraft(selectedCombatant);
  }, [selectedCombatant, selectedEncounter?.id]);

  function clearCombatantDraft() {
    setPreserveUnselectedCombatantDraft(false);
    setCombatantBaseline(null);
    setCombatantName("");
    setCombatantDisposition("enemy");
    setCombatantEntityId(null);
    setSheetKey(null);
    setCombatantTokenId(null);
    setInitiative("");
    setArmorClass("");
    setHpCurrent("");
    setHpMax("");
    setHpTemp("0");
    setConditions("");
    setPublicStatus("");
    setCombatNotes("");
    setPublicVisible(false);
    setIsDefeated(false);
  }

  function beginNewEncounter() {
    if ((encounterDirty || combatantDirty) && !confirmDiscardUnsavedChanges()) return;
    manualEncounterSceneRef.current = props.selectedSceneId;
    setSelectedEncounterId(null);
    setPreserveUnselectedEncounterDraft(true);
    setEncounterBaseline(null);
    setEncounterTitle("");
    setEncounterStatus("active");
    setSelectedCombatantId(null);
    clearCombatantDraft();
    setCombatantEditorOpen(false);
    setEncounterSetupOpen(true);
  }

  function beginNewCombatant() {
    if (combatantDirty && !confirmDiscardUnsavedChanges()) return;
    setSelectedCombatantId(null);
    clearCombatantDraft();
    setPreserveUnselectedCombatantDraft(true);
    setCombatantEditorOpen(true);
  }

  function loadEncounterDraft(encounter: CombatEncounter) {
    setEncounterBaseline(encounter);
    setEncounterTitle(encounter.title);
    setEncounterStatus(encounter.status);
  }

  function loadCombatantDraft(combatant: CombatantRecord) {
    setCombatantBaseline(combatant);
    setCombatantName(combatant.name);
    setCombatantDisposition(combatant.disposition);
    setCombatantEntityId(combatant.entity_id);
    setSheetKey(combatant.cast_key??null);
    setCombatantTokenId(combatant.token_id);
    setInitiative(combatant.initiative === null ? "" : String(combatant.initiative));
    setArmorClass(combatant.armor_class === null ? "" : String(combatant.armor_class));
    setHpCurrent(combatant.hp_current === null ? "" : String(combatant.hp_current));
    setHpMax(combatant.hp_max === null ? "" : String(combatant.hp_max));
    setHpTemp(String(combatant.hp_temp));
    setConditions(conditionsDraft(combatant.conditions));
    setPublicStatus(statusDraft(combatant.public_status));
    setCombatNotes(combatant.notes);
    setPublicVisible(combatant.public_visible);
    setIsDefeated(combatant.is_defeated);
  }

  function refreshEncounter(encounter: CombatEncounter) {
    queryClient.setQueryData(["combat-encounters", props.selectedCampaignId], (old: { encounters: CombatEncounter[]; updated_at: string } | undefined) => ({
      encounters: old?.encounters.some((item) => item.id === encounter.id)
        ? old.encounters.map((item) => item.id === encounter.id ? encounter : item)
        : [...(old?.encounters ?? []), encounter],
      updated_at: encounter.updated_at
    }));
    void queryClient.invalidateQueries({ queryKey: ["combat-encounters", props.selectedCampaignId] });
  }

  const createEncounter = useMutation({
    onMutate: captureCombatDraft,
    mutationFn: () =>
      api.createCombatEncounter(props.selectedCampaignId!, {
        title: encounterTitle || "New encounter",
        status: encounterStatus,
        session_id: props.selectedSessionId,
        scene_id: props.selectedSceneId
      }),
    onSuccess: (encounter, _variables, submitted) => {
      const latest = latestDraftRef.current;
      if (submitted && latest.encounterId === submitted.encounterId && latest.sceneId === submitted.sceneId && latest.encounterFingerprint === submitted.encounterFingerprint && latest.combatantFingerprint === submitted.combatantFingerprint) {
        setPreserveUnselectedEncounterDraft(false);
        loadEncounterDraft(encounter);
        setSelectedEncounterId(encounter.id);
        setSelectedCombatantId(null);
        clearCombatantDraft();
      } else if (!latest.encounterId) {
        setPreserveUnselectedEncounterDraft(true);
      }
      refreshEncounter(encounter);
    }
  });
  const saveEncounter = useMutation({
    onMutate: captureCombatDraft,
    mutationFn: () =>
      api.patchCombatEncounter(selectedEncounter!.id, {
        title: encounterTitle,
        status: encounterStatus
      }),
    onSuccess: (encounter, _variables, submitted) => {
      if (latestDraftRef.current.encounterId === encounter.id) {
        if (latestDraftRef.current.encounterFingerprint === submitted?.encounterFingerprint) loadEncounterDraft(encounter);
        else setEncounterBaseline(encounter);
      }
      refreshEncounter(encounter);
    }
  });
  const createCombatant = useMutation({
    onMutate: captureCombatDraft,
    mutationFn: () =>
      api.createCombatant(selectedEncounter!.id, {
        name: combatantName || null,
        disposition: combatantDisposition,
        entity_id: combatantEntityId,
        ...(sheetKey || combatantBaseline?.cast_key ? {cast_key:sheetKey}:{}),
        token_id: combatantTokenId,
        initiative: numberOrNull(initiative),
        armor_class: numberOrNull(armorClass),
        hp_current: numberOrNull(hpCurrent),
        hp_max: numberOrNull(hpMax),
        hp_temp: numberOrNull(hpTemp) ?? 0,
        conditions: draftToConditionObjects(conditions),
        public_status: draftToPublicStatus(publicStatus),
        notes: combatNotes,
        public_visible: publicVisible,
        is_defeated: isDefeated
      }),
    onSuccess: (encounter, _variables, submitted) => {
      const created = encounter.combatants.find((item) => !submitted?.combatantIds.includes(item.id));
      if (created && latestDraftRef.current.encounterId === encounter.id && latestDraftRef.current.combatantId === submitted?.combatantId && latestDraftRef.current.combatantFingerprint === submitted?.combatantFingerprint) {
        setPreserveUnselectedCombatantDraft(false);
        setSelectedCombatantId(created.id);
        loadCombatantDraft(created);
      } else if (latestDraftRef.current.encounterId === encounter.id && !latestDraftRef.current.combatantId) {
        setPreserveUnselectedCombatantDraft(true);
      }
      refreshEncounter(encounter);
    }
  });
  const saveCombatant = useMutation({
    onMutate: captureCombatDraft,
    mutationFn: () =>
      api.patchCombatant(selectedCombatant!.id, {
        name: combatantName,
        disposition: combatantDisposition,
        entity_id: combatantEntityId,
        ...(sheetKey || combatantBaseline?.cast_key ? {cast_key:sheetKey}:{}),
        token_id: combatantTokenId,
        initiative: numberOrNull(initiative),
        armor_class: numberOrNull(armorClass),
        hp_current: numberOrNull(hpCurrent),
        hp_max: numberOrNull(hpMax),
        hp_temp: numberOrNull(hpTemp) ?? 0,
        conditions: draftToConditionObjects(conditions),
        public_status: draftToPublicStatus(publicStatus),
        notes: combatNotes,
        public_visible: publicVisible,
        is_defeated: isDefeated
      }),
    onSuccess: (encounter, _variables, submitted) => {
      const saved = encounter.combatants.find((item) => item.id === submitted?.combatantId);
      if (saved && latestDraftRef.current.encounterId === encounter.id && latestDraftRef.current.combatantId === saved.id) {
        if (latestDraftRef.current.combatantFingerprint === submitted?.combatantFingerprint) loadCombatantDraft(saved);
        else setCombatantBaseline(saved);
      }
      refreshEncounter(encounter);
    }
  });
  const deleteCombatant = useMutation({
    onMutate: captureCombatDraft,
    mutationFn: () => api.deleteCombatant(selectedCombatant!.id),
    onSuccess: (result, _variables, submitted) => {
      if (latestDraftRef.current.encounterId === result.encounter.id && latestDraftRef.current.combatantId === submitted?.combatantId) {
        setSelectedCombatantId(null);
        clearCombatantDraft();
      }
      refreshEncounter(result.encounter);
    }
  });
  const reorder = useMutation({
    mutationFn: (ids: string[]) => api.reorderCombatants(selectedEncounter!.id, ids),
    onSuccess: refreshEncounter
  });
  const nextTurn = useMutation({
    mutationFn: () => api.nextCombatTurn(selectedEncounter!.id),
    onSuccess: refreshEncounter
  });
  const previousTurn = useMutation({
    mutationFn: () => api.previousCombatTurn(selectedEncounter!.id),
    onSuccess: refreshEncounter
  });
  const publishInitiative = useMutation({
    mutationFn: () => api.playerDisplayShowInitiative(selectedEncounter!.id),
    onSuccess: (state) => {
      queryClient.setQueryData(["player-display"], state);
      broadcastDisplayChange(state);
      void queryClient.invalidateQueries({ queryKey: ["player-display"] });
    }
  });

  function moveCombatant(combatant: CombatantRecord, direction: -1 | 1) {
    if (!selectedEncounter) return;
    const ids = selectedEncounter.combatants.map((item) => item.id);
    const index = ids.indexOf(combatant.id);
    const nextIndex = index + direction;
    if (index < 0 || nextIndex < 0 || nextIndex >= ids.length) return;
    const next = [...ids];
    [next[index], next[nextIndex]] = [next[nextIndex], next[index]];
    reorder.mutate(next);
  }

  if (!props.selectedCampaignId) return <EmptyText text="Select a campaign to manage combat." />;

  const error =
    encountersQuery.error ??
    sceneContextQuery.error ??
    entitiesQuery.error ??
    sceneMapsQuery.error ??
    tokensQuery.error ??
    createEncounter.error ??
    saveEncounter.error ??
    createCombatant.error ??
    saveCombatant.error ??
    deleteCombatant.error ??
    reorder.error ??
    nextTurn.error ??
    previousTurn.error ??
    publishInitiative.error;

  return (
    <div className={`combat-widget${advanced ? "" : " combat-simple"}`}>
      {!advanced ? <section className="assistant-combat-live" aria-label="Текуща битка">
        <div className="section-heading"><h3>{selectedEncounter?.title ?? "Битка"}</h3><button onClick={beginNewEncounter} disabled={createEncounter.isPending || saveEncounter.isPending}>Нова битка</button></div>
        {encounters.length > 0 ? <label><span>Избери битка</span><select aria-label="Избери битка" value={selectedEncounter?.id ?? ""} onChange={(event) => {
          if ((encounterDirty || combatantDirty) && !confirmDiscardUnsavedChanges()) return;
          manualEncounterSceneRef.current = props.selectedSceneId;
          setPreserveUnselectedEncounterDraft(false);
          setSelectedEncounterId(event.target.value);
          setCombatantEditorOpen(false);
        }}>
          <option value="" disabled>Нова битка</option>
          {encounters.map((encounter) => <option key={encounter.id} value={encounter.id}>{encounter.title}</option>)}
        </select></label> : <p className="muted">Създай битка, когато ти потрябва. После добави участници и проследявай реда им.</p>}
        {selectedEncounter ? <>
          <p>Рунд {selectedEncounter.round} · На ход: <strong>{selectedEncounter.combatants.find((item) => item.id === selectedEncounter.active_combatant_id)?.name ?? "Няма участник"}</strong></p>
          <div className="token-actions">
            <button onClick={() => previousTurn.mutate()} disabled={previousTurn.isPending || !selectedEncounter.combatants.length}>Предишен ход</button>
            <button onClick={() => nextTurn.mutate()} disabled={nextTurn.isPending || !selectedEncounter.combatants.length}>Следващ ход</button>
            <button onClick={beginNewCombatant} disabled={createCombatant.isPending || saveCombatant.isPending || deleteCombatant.isPending}>Добави участник</button>
            <button onClick={() => publishInitiative.mutate()} disabled={publishInitiative.isPending || encounterDirty || combatantDirty} title={encounterDirty || combatantDirty ? "Първо запази промените по битката и участниците." : undefined}><Send size={14} /> Покажи реда на играчите</button>
          </div>
          {encounterDirty || combatantDirty ? <p role="status" className="muted">Има незапазени промени. Запази ги преди показване на играчите.</p> : null}
          <div className="combat-order-list">
            {selectedEncounter.combatants.map((combatant) => <div key={combatant.id} className={`combat-order-row ${combatant.id === selectedEncounter.active_combatant_id ? "active" : ""}`}>
              <button onClick={() => {
                if (combatant.id !== selectedCombatant?.id && combatantDirty && !confirmDiscardUnsavedChanges()) return;
                setPreserveUnselectedCombatantDraft(false);
                setSelectedCombatantId(combatant.id);
                setCombatantEditorOpen(true);
              }}>
                <strong>{combatant.name}{combatant.id === selectedEncounter.active_combatant_id ? " · На ход" : ""}</strong>
                <span>Инициатива {combatant.initiative ?? "—"} · HP {combatant.hp_current ?? "—"}/{combatant.hp_max ?? "—"} · AC {combatant.armor_class ?? "—"}{combatant.is_defeated ? " · Победен" : ""}</span>
                {combatant.conditions.length > 0 ? <span>{conditionsDraft(combatant.conditions)}</span> : null}
              </button>
              <button aria-label={`Премести ${combatant.name} нагоре`} onClick={() => moveCombatant(combatant, -1)} disabled={reorder.isPending}>↑</button>
              <button aria-label={`Премести ${combatant.name} надолу`} onClick={() => moveCombatant(combatant, 1)} disabled={reorder.isPending}>↓</button>
            </div>)}
          </div>
          {!selectedEncounter.combatants.length ? <p className="muted">Добави участници с име и инициатива. HP, AC и състоянията могат да се попълнят по-късно.</p> : null}
          <button className="link-button" aria-expanded={encounterSetupOpen} onClick={() => setEncounterSetupOpen((open) => !open)}>Настройки на битката</button>
        </> : null}
      </section> : null}
      {advanced ? <div className="notes-columns">
        <div className="notes-list">
          <strong>Encounters</strong>
          <EntityList
            items={encounters}
            selectedId={selectedEncounter?.id ?? null}
            label={(encounter) => `${encounter.title} · round ${encounter.round}`}
            onSelect={(encounter) => {
              if (encounter.id !== selectedEncounter?.id && (encounterDirty || combatantDirty) && !confirmDiscardUnsavedChanges()) return;
              manualEncounterSceneRef.current = props.selectedSceneId;
              setPreserveUnselectedEncounterDraft(false);
              setSelectedEncounterId(encounter.id);
            }}
          />
        </div>
        <div className="notes-list">
          <strong>Combatants</strong>
          <EntityList
            items={selectedEncounter?.combatants ?? []}
            selectedId={selectedCombatant?.id ?? null}
            label={(combatant) => `${combatant.order_index + 1}. ${combatant.name} · ${combatant.disposition}`}
            onSelect={(combatant) => {
              if (combatant.id !== selectedCombatant?.id && combatantDirty && !confirmDiscardUnsavedChanges()) return;
              setPreserveUnselectedCombatantDraft(false);
              setSelectedCombatantId(combatant.id);
            }}
          />
        </div>
      </div> : null}

      {advanced || encounterSetupOpen ? <div className="party-section">
        <strong>{advanced ? "Encounter" : selectedEncounter ? "Настройки на битката" : "Нова битка"}</strong>
        <p className="muted" role="status">{encounterDraftStatus}</p>
        {advanced ? <p className="muted">Linked scene: {props.scenes.find((scene) => scene.id === selectedEncounter?.scene_id)?.title ?? "None"}. Saving keeps this link.</p> : null}
        <div className="token-grid">
          <label>
            <span>{advanced ? "Title" : "Име на битката"}</span>
            <input value={encounterTitle} onChange={(event) => setEncounterTitle(event.target.value)} aria-label="Encounter title" />
          </label>
          <label>
            <span>{advanced ? "Status" : "Състояние"}</span>
            <select value={encounterStatus} onChange={(event) => setEncounterStatus(event.target.value as CombatEncounterStatus)} aria-label="Encounter status">
              {combatStatuses.map((statusValue) => (
                <option key={statusValue} value={statusValue}>
                  {advanced ? statusValue : { active: "В ход", paused: "На пауза", ended: "Приключена" }[statusValue]}
                </option>
              ))}
            </select>
          </label>
          {advanced ? <><InfoRow label="Round" value={String(selectedEncounter?.round ?? 1)} />
          <InfoRow label="Active" value={selectedEncounter?.combatants.find((item) => item.id === selectedEncounter.active_combatant_id)?.name ?? "None"} /></> : null}
        </div>
        <div className="token-actions">
          {advanced || !selectedEncounter ? <button onClick={() => { if (!combatantDirty || confirmDiscardUnsavedChanges()) createEncounter.mutate(); }} disabled={!encounterTitle.trim() || createEncounter.isPending || saveEncounter.isPending}>
            <Plus size={14} /> {advanced ? "New encounter" : "Създай битката"}
          </button> : null}
          {advanced || selectedEncounter ? <button onClick={() => saveEncounter.mutate()} disabled={!selectedEncounter || !encounterTitle.trim() || saveEncounter.isPending || createEncounter.isPending}>
            {advanced ? "Save encounter" : "Запази битката"}
          </button> : null}
          {advanced ? <><button onClick={() => previousTurn.mutate()} disabled={!selectedEncounter || previousTurn.isPending}>
            Previous turn
          </button>
          <button onClick={() => nextTurn.mutate()} disabled={!selectedEncounter || nextTurn.isPending}>
            Next turn
          </button>
          <button onClick={() => publishInitiative.mutate()} disabled={!selectedEncounter || publishInitiative.isPending}>
            <Send size={14} /> Publish initiative
          </button>
          </> : null}
        </div>
      </div> : null}

      {advanced || (combatantEditorOpen && selectedEncounter) ? <div className="party-section">
        <strong>{advanced ? "Combatant" : selectedCombatant ? `Участник: ${selectedCombatant.name}` : "Нов участник"}</strong>
        <p className="muted" role="status">{combatantDraftStatus}</p>
        {props.selectedCampaignId && (sheetKey||sceneMapsQuery.data?.some(m=>isPack(m.map.terrain)||isJourney(m.map.terrain)||[LAKE,DOWNFALL,HOUSE].includes(m.map.terrain??""))) &&
        <CombatSheet campaign={props.selectedCampaignId}
          key={selectedCombatant?.id??"new"}
          actor={sheetKey??tokens.find(t=>t.id===combatantTokenId)?.cast_key}
          apply={(actor,name,stats)=>{
            setSheetKey(actor);
            setCombatantName(name);
            const matching=tokens.find(t=>t.cast_key===actor);
            setCombatantTokenId(matching?.id??(actor===sheetKey?combatantTokenId:null));
            if(stats.ac)setArmorClass(stats.ac);
            if(stats.hp){setHpMax(stats.hp);if(hpCurrent==="")setHpCurrent(stats.hp)}
          }}/>
        }
        {sheetKey&&<button type="button" onClick={()=>setSheetKey(null)}>Отвържи бойните данни</button>}
        <fieldset disabled={deleteCombatant.isPending} style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}>
        <div className="token-grid">
          <label>
            <span>{advanced ? "Name" : "Име"}</span>
            <input value={combatantName} readOnly={!!sheetKey} onChange={(event) => setCombatantName(event.target.value)} aria-label="Combatant name" />
          </label>
          <label>
            <span>{advanced ? "Disposition" : "Страна в битката"}</span>
            <select value={combatantDisposition} onChange={(event) => setCombatantDisposition(event.target.value as CombatantDisposition)} aria-label="Combatant disposition">
              {combatDispositions.map((disposition) => (
                <option key={disposition} value={disposition}>
                  {advanced ? disposition : { pc: "Герой на играч", ally: "Съюзник", neutral: "Неутрален", enemy: "Противник", hazard: "Опасност", other: "Друго" }[disposition]}
                </option>
              ))}
            </select>
          </label>

          <label>
            <span>{advanced ? "Initiative" : "Инициатива"}</span>
            <input type="number" value={initiative} onChange={(event) => setInitiative(event.target.value)} aria-label="Combatant initiative" />
          </label>
          <label>
            <span>AC</span>
            <input type="number" value={armorClass} onChange={(event) => setArmorClass(event.target.value)} aria-label="Combatant AC" />
          </label>
          <label>
            <span>HP</span>
            <input value={hpCurrent} onChange={(event) => setHpCurrent(event.target.value)} aria-label="Combatant HP current" />
          </label>
          <label>
            <span>{advanced ? "Max HP" : "Максимални HP"}</span>
            <input value={hpMax} onChange={(event) => setHpMax(event.target.value)} aria-label="Combatant HP max" />
          </label>
          <label>
            <span>{advanced ? "Temp HP" : "Временни HP"}</span>
            <input value={hpTemp} onChange={(event) => setHpTemp(event.target.value)} aria-label="Combatant temp HP" />
          </label>
          <label>
            <span>{advanced ? "Public status" : "Състояние за играчите"}</span>
            <input value={publicStatus} onChange={(event) => setPublicStatus(event.target.value)} aria-label="Combatant public status" />
          </label>
          <label>
            <span>{advanced ? "Private conditions" : "Лични състояния"}</span>
            <input value={conditions} onChange={(event) => setConditions(event.target.value)} aria-label="Combatant private conditions" />
          </label>
          <label className="check-row">
            <input type="checkbox" checked={publicVisible} onChange={(event) => setPublicVisible(event.target.checked)} />
            <span>{advanced ? "Public initiative" : "Показвай в реда за играчите"}</span>
          </label>
          <label className="check-row">
            <input type="checkbox" checked={isDefeated} onChange={(event) => setIsDefeated(event.target.checked)} />
            <span>{advanced ? "Defeated" : "Победен"}</span>
          </label>
        </div>
        <details className="assistant-combat-links" open={advanced ? true : undefined}>
          <summary>{advanced ? "Combatant links" : "Свързан персонаж и маркер"}</summary>
          <div className="token-grid">
            <label>
            <span>{advanced ? "Entity" : "Персонаж"}</span>
            <select value={combatantEntityId ?? ""} onChange={(event) => setCombatantEntityId(event.target.value || null)} aria-label="Combatant entity">
              <option value="">Manual</option>
              {entities.map((entity) => (
                <option key={entity.id} value={entity.id}>
                  {entity.name} · {entity.kind}
                </option>
              ))}
            </select>
          </label>
            <label>
            <span>{advanced ? "Token" : "Маркер"}</span>
            <select value={combatantTokenId ?? ""} onChange={(event) => setCombatantTokenId(event.target.value || null)} aria-label="Combatant token">
              <option value="">No token</option>
              {tokens.map((token) => (
                <option key={token.id} value={token.id}>
                  {figureName(token)} · {token.visibility==="gm_only"?"Водещ":token.visibility==="player_visible"?"Видим":"Мъгла"}
                </option>
              ))}
            </select>
          </label>
          </div>
        </details>
        <textarea value={combatNotes} onChange={(event) => setCombatNotes(event.target.value)} placeholder={advanced ? "Private combat notes" : "Лични бележки за битката"} aria-label="Combatant notes" />
        </fieldset>
        <div className="token-actions">
          {advanced || !selectedCombatant ? <button onClick={() => createCombatant.mutate()} disabled={!selectedEncounter || (!advanced && !combatantName.trim() && !combatantEntityId && !combatantTokenId) || createCombatant.isPending || saveCombatant.isPending || deleteCombatant.isPending}>
            <Plus size={14} /> {advanced ? "Add combatant" : "Добави в битката"}
          </button> : null}
          {advanced || selectedCombatant ? <><button onClick={() => saveCombatant.mutate()} disabled={!selectedCombatant || !combatantName.trim() || saveCombatant.isPending || createCombatant.isPending || deleteCombatant.isPending}>
            {advanced ? "Save combatant" : "Запази участника"}
          </button>
          <button onClick={() => deleteCombatant.mutate()} disabled={!selectedCombatant || deleteCombatant.isPending || createCombatant.isPending || saveCombatant.isPending}>
            <Trash2 size={14} /> {advanced ? "Delete combatant" : "Премахни участника"}
          </button>
          </> : null}
        </div>
      </div> : null}

      {advanced ? <div className="combat-order-list">
        {(selectedEncounter?.combatants ?? []).map((combatant) => (
          <div key={combatant.id} className={`combat-order-row ${combatant.id === selectedEncounter?.active_combatant_id ? "active" : ""}`}>
            <button onClick={() => {
              if (combatant.id !== selectedCombatant?.id && combatantDirty && !confirmDiscardUnsavedChanges()) return;
              setPreserveUnselectedCombatantDraft(false);
              setSelectedCombatantId(combatant.id);
            }}>
              <strong>{combatant.name}</strong>
              <span>
                {combatant.initiative ?? "-"} · {combatant.disposition}
                {combatant.public_visible ? " · public" : " · private"}
                {combatant.is_defeated ? " · defeated" : ""}
              </span>
            </button>
            <button aria-label={`Move ${combatant.name} up`} onClick={() => moveCombatant(combatant, -1)} disabled={reorder.isPending}>
              ↑
            </button>
            <button aria-label={`Move ${combatant.name} down`} onClick={() => moveCombatant(combatant, 1)} disabled={reorder.isPending}>
              ↓
            </button>
          </div>
        ))}
      </div> : null}
      {error ? <ErrorLine error={error} /> : null}
    </div>
  );
}

function mapPayloadFromSceneMap(sceneMap: SceneMap, fog?: FogMask | null, tokens?: SceneMapToken[]): MapRenderPayload {
  const fogPayload =
    fog && fog.enabled
      ? {
          enabled: true,
          mask_id: fog.id,
          mask_url: fog.mask_url,
          revision: fog.revision,
          width: fog.width,
          height: fog.height
        }
      : undefined;
  return {
    type: "map",
    scene_map_id: sceneMap.id,
    map_id: sceneMap.map_id,
    asset_id: sceneMap.map.asset_id,
    asset_url: sceneMap.map.asset_url,
    width: sceneMap.map.width,
    height: sceneMap.map.height,
    title: sceneMap.map.name,
    fit_mode: sceneMap.player_fit_mode,
    grid: {
      type: "square",
      visible: sceneMap.player_grid_visible && sceneMap.map.grid_enabled,
      size_px: sceneMap.map.grid_size_px,
      offset_x: sceneMap.map.grid_offset_x,
      offset_y: sceneMap.map.grid_offset_y,
      color: sceneMap.map.grid_color,
      opacity: sceneMap.map.grid_opacity
    },
    fog: fogPayload,
    tokens: renderTokensFromSceneTokens(tokens)
  };
}

export function MapDisplayWidget(props: SharedWidgetProps) {
  if (props.selectedCampaignId && props.workspaceReady === false) return <EmptyText text="Loading working context…" />;
  return <MapScopeWidget key={`${props.selectedCampaignId}:${props.selectedSessionId}:${props.selectedSceneId}`} {...props} />;
}

function MapScopeWidget(props: SharedWidgetProps) {
  const queryClient = useQueryClient();
  const advancedInterface = props.advancedInterface ?? false;
  const [mapPickerOpen, setMapPickerOpen] = useState(() => !!initialLevels());
  const pickerCreatedSceneRef = useRef<Scene | null>(null);
  const tokenToolsRef = useRef<HTMLDetailsElement | null>(null);
  const mountedRef = useRef(false);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);
  const [selectedAssetId, setSelectedAssetId] = useState<string | null>(null);
  const [selectedMapId, setSelectedMapId] = useState<string | null>(null);
  const [drawing, setDrawing] = useState<{map:string,id:string}>();
  const [arrival, setArrival] = useState<{id:string;section:string}>();
  const [threshold, setThreshold] = useState("hatch");
  const [selectedSceneMapId, setSelectedSceneMapId] = useState<string | null>(null);
  const [selectedBundledPackId, setSelectedBundledPackId] = useState<string | null>(null);
  const [bundledCollection, setBundledCollection] = useState("");
  const [bundledCategory, setBundledCategory] = useState("");
  const [bundledSearch, setBundledSearch] = useState("");
  const [selectedBundledMapId, setSelectedBundledMapId] = useState<string | null>(null);
  const [gridSize, setGridSize] = useState(70);
  const [gridOffsetX, setGridOffsetX] = useState(0);
  const [gridOffsetY, setGridOffsetY] = useState(0);
  const [gridColor, setGridColor] = useState("#FFFFFF");
  const [gridOpacity, setGridOpacity] = useState(0.35);
  const [gridEnabled, setGridEnabled] = useState(false);
  const [playerFitMode, setPlayerFitMode] = useState<DisplayFitMode>("fit");
  const [playerGridVisible, setPlayerGridVisible] = useState(true);
  const [fogTool, setFogTool] = useState<"rect" | "brush">("rect");
  const [fogMode, setFogMode] = useState<"reveal" | "hide">("reveal");
  const [brushRadius, setBrushRadius] = useState(24);
  const [fogSaveStatus, setFogSaveStatus] = useState<SaveStatus>("saved");
  const [selectedTokenId, setSelectedTokenId] = useState<string | null>(null);
  const [tokenName, setTokenName] = useState("Token");
  const [tokenVisibility, setTokenVisibility] = useState<SceneMapToken["visibility"]>("gm_only");
  const [tokenLabelVisibility, setTokenLabelVisibility] = useState<SceneMapToken["label_visibility"]>("gm_only");
  const [miniature, setMiniature] = useState<SceneMapToken["miniature"]>(null);
  const [tokenShape, setTokenShape] = useState<SceneMapToken["shape"]>("circle");
  const [tokenColor, setTokenColor] = useState("#D94841");
  const [tokenBorderColor, setTokenBorderColor] = useState("#FFFFFF");
  const [tokenOpacity, setTokenOpacity] = useState(1);
  const [tokenWidth, setTokenWidth] = useState(70);
  const [tokenHeight, setTokenHeight] = useState(70);
  const [tokenRotation, setTokenRotation] = useState(0);
  const [selectedTokenAssetId, setSelectedTokenAssetId] = useState<string | null>(null);
  const [selectedTokenEntityId, setSelectedTokenEntityId] = useState<string | null>(null);
  const [tokenSaveStatus, setTokenSaveStatus] = useState<SaveStatus>("saved");
  const [localTokens, setLocalTokens] = useState<SceneMapToken[]>([]);
  const [placingToken, setPlacingToken] = useState(false);
  const [gridBaseline, setGridBaseline] = useState<MapRecord | null>(null);
  const [playerSettingsBaseline, setPlayerSettingsBaseline] = useState<SceneMap | null>(null);
  const [tokenBaseline, setTokenBaseline] = useState<SceneMapToken | null>(null);
  const [draftFog, setDraftFog] = useState<
    | { kind: "rect"; start: { x: number; y: number }; current: { x: number; y: number } }
    | { kind: "brush"; points: Array<{ x: number; y: number }> }
    | null
  >(null);
  const dragRef = useRef<typeof draftFog>(null);
  const visionRef = useRef<VisionHandle>(null);
  const tokenDragRef = useRef<
    | {
        kind: "move" | "resize";
        tokenId: string;
        start: { x: number; y: number };
        token: SceneMapToken;
        bounds: MapBounds;
      }
    | null
  >(null);

  const assetsQuery = useQuery({
    queryKey: ["assets", props.selectedCampaignId],
    queryFn: () => api.assets(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const entitiesQuery = useQuery({
    queryKey: ["entities", props.selectedCampaignId],
    queryFn: () => api.entities(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const mapsQuery = useQuery({
    queryKey: ["maps", props.selectedCampaignId],
    queryFn: () => api.maps(props.selectedCampaignId!),
    enabled: Boolean(props.selectedCampaignId)
  });
  const selectedSceneBelongsToCampaign = Boolean(
    props.selectedCampaignId &&
      props.selectedSceneId &&
      props.scenes.some((scene) => scene.id === props.selectedSceneId && scene.campaign_id === props.selectedCampaignId)
  );
  const sceneMapsQuery = useQuery({
    queryKey: ["scene-maps", props.selectedCampaignId, props.selectedSceneId],
    queryFn: () => api.sceneMaps(props.selectedCampaignId!, props.selectedSceneId!),
    enabled: selectedSceneBelongsToCampaign
  });
  const bundledPacksQuery = useQuery({
    queryKey: ["bundled-asset-packs"],
    queryFn: api.bundledAssetPacks
  });
  const bundledMapsQuery = useQuery({
    queryKey: ["bundled-asset-packs", selectedBundledPackId, "maps"],
    queryFn: () => api.bundledAssetPackMaps(selectedBundledPackId!),
    enabled: Boolean(selectedBundledPackId)
  });

  const mapAssets = useMemo(() => (assetsQuery.data ?? []).filter((asset) => asset.kind === "map_image"), [assetsQuery.data]);
  const tokenAssets = useMemo(
    () => (assetsQuery.data ?? []).filter((asset) => asset.kind !== "map_image" && asset.width && asset.height),
    [assetsQuery.data]
  );
  const selectedBundledPack = useMemo(
    () => bundledPacksQuery.data?.find((pack) => pack.id === selectedBundledPackId) ?? bundledPacksQuery.data?.[0] ?? null,
    [bundledPacksQuery.data, selectedBundledPackId]
  );
  const bundledCollectionOptions = useMemo(
    () => Array.from(new Set((bundledMapsQuery.data ?? []).map((map) => map.collection))).sort((a, b) => a.localeCompare(b)),
    [bundledMapsQuery.data]
  );
  const bundledCategoryOptions = useMemo(() => {
    const options = (bundledMapsQuery.data ?? [])
      .filter((map) => !bundledCollection || map.collection === bundledCollection)
      .reduce<Array<{ key: string; label: string }>>((items, map) => {
        if (items.some((item) => item.key === map.category_key)) return items;
        return [...items, { key: map.category_key, label: `${map.category_label} · ${map.group}` }];
      }, []);
    return options.sort((a, b) => a.label.localeCompare(b.label));
  }, [bundledCollection, bundledMapsQuery.data]);
  const featuredCourt = bundledMapsQuery.data?.find((map) => map.terrain === "obsidian-v1");
  const filteredBundledMaps = useMemo(() => {
    const search = bundledSearch.trim().toLowerCase();
    return (bundledMapsQuery.data ?? [])
      .filter((map) => !bundledCollection || map.collection === bundledCollection)
      .filter((map) => !bundledCategory || map.category_key === bundledCategory)
      .filter((map) => {
        if (!search) return true;
        const vertical = atlasEntry(map.terrain);
        const haystack = [vertical && `3D ${vertical.title} ${vertical.levels} нива ${vertical.about}`, map.title, map.collection, map.group, map.category_label, ...map.tags, map.terrain === "obsidian-v1" ? "3D Обсидиановият двор" : ""].join(" ").toLowerCase();
        return haystack.includes(search);
      })
      .sort((a, b) => a.title.localeCompare(b.title));
  }, [bundledCategory, bundledCollection, bundledMapsQuery.data, bundledSearch]);
  const selectedBundledMap = useMemo(
    () => filteredBundledMaps.find((map) => map.id === selectedBundledMapId) ?? filteredBundledMaps[0] ?? null,
    [filteredBundledMaps, selectedBundledMapId]
  );
  const tokenEntities = entitiesQuery.data?.entities ?? [];
  const selectedMap = useMemo(
    () => mapsQuery.data?.find((map) => map.id === selectedMapId) ?? mapsQuery.data?.[0] ?? null,
    [mapsQuery.data, selectedMapId]
  );
  const activeSceneMap = sceneMapsQuery.data?.find((sceneMap) => sceneMap.is_active) ?? null;
  const selectedSceneMap = useMemo(
    () =>
      sceneMapsQuery.data?.find((sceneMap) => sceneMap.id === selectedSceneMapId) ??
      activeSceneMap ??
      sceneMapsQuery.data?.[0] ??
      null,
    [activeSceneMap, sceneMapsQuery.data, selectedSceneMapId]
  );
  const selectedAtlas = atlasEntry(selectedSceneMap?.map.terrain);
  const {data:adventure}=useAdventure(props.selectedCampaignId);
  const packArea=Object.keys(adventure?.maps??{}).find(k=>adventure?.maps[k]===selectedSceneMap?.map_id);
  const adventureBoard=packArea&&adventure?adventure.boards[packArea]:undefined;
  function openBoard(key:string,shot:string) {
    const map=mapsQuery.data?.find(m=>m.id===adventure?.maps[key]);
    if(map)startMapChoice({kind:"campaign",map,section:"spot-"+shot});
  }
  const relief = !!selectedSceneMap?.view_relief && !!selectedAtlas?.reliefId;
  const atlasLevels = isJourney(selectedAtlas?.id) ? "Призмир" : selectedAtlas?.id === DOWNFALL || selectedAtlas?.id === LAKE ? word("Hither") : selectedAtlas ? `${selectedAtlas.levels} нива` : "";
  const { data: display } = useQuery({
    queryKey: ["player-display"],
    queryFn: api.playerDisplay,
    refetchInterval: 2_000,
    retry: false
  });
  const showingMap = display?.mode === "map" && display.payload.scene_map_id === selectedSceneMap?.id;
  const screenStatus = !display ? "Свързване…"
    : display.mode === "blackout" ? "Скрит екран"
    : showingMap ? `На екрана · ${display.payload.terrain ? "3D" : "2D"}${display.payload.fog ? " · мъгла" : ""}`
    : `На екрана · ${display.title ?? "друга сцена"}`;
  const fogQuery = useQuery({
    queryKey: ["scene-map-fog", selectedSceneMap?.id],
    queryFn: () => api.sceneMapFog(selectedSceneMap!.id),
    enabled: Boolean(selectedSceneMap?.id)
  });
  const tokensQuery = useQuery({
    queryKey: ["scene-map-tokens", selectedSceneMap?.id],
    queryFn: () => api.sceneMapTokens(selectedSceneMap!.id),
    enabled: Boolean(selectedSceneMap?.id)
  });

  useEffect(() => {
    if (!selectedAssetId && mapAssets[0]) setSelectedAssetId(mapAssets[0].id);
  }, [mapAssets, selectedAssetId]);

  useEffect(() => {
    const packs = bundledPacksQuery.data ?? [];
    if (!packs.length) {
      setSelectedBundledPackId(null);
      return;
    }
    if (!selectedBundledPackId || !packs.some((pack) => pack.id === selectedBundledPackId)) {
      const requested = initialLevels() && new URLSearchParams(location.search).get("pack");
      setSelectedBundledPackId(packs.find((pack) => pack.id === requested)?.id ?? packs[0].id);
    }
  }, [bundledPacksQuery.data, selectedBundledPackId]);

  useEffect(() => {
    setBundledCollection("");
    setBundledCategory("");
    setBundledSearch("");
    setSelectedBundledMapId(null);
  }, [selectedBundledPackId]);

  useEffect(() => {
    if (bundledCategory && !bundledCategoryOptions.some((option) => option.key === bundledCategory)) {
      setBundledCategory("");
    }
  }, [bundledCategory, bundledCategoryOptions]);

  useEffect(() => {
    if (!filteredBundledMaps.length) {
      setSelectedBundledMapId(null);
      return;
    }
    if (!selectedBundledMapId || !filteredBundledMaps.some((map) => map.id === selectedBundledMapId)) {
      setSelectedBundledMapId(filteredBundledMaps[0].id);
    }
  }, [filteredBundledMaps, selectedBundledMapId]);

  useEffect(() => {
    if (selectedMap) {
      if (gridBaseline?.id === selectedMap.id && gridDirty) return;
      loadGridDraft(selectedMap);
    }
  }, [selectedMap]);

  useEffect(() => {
    if (selectedSceneMap) {
      if (playerSettingsBaseline?.id !== selectedSceneMap.id || !playerSettingsDirty) loadPlayerSettingsDraft(selectedSceneMap);
    }
  }, [selectedSceneMap]);

  useEffect(() => {
    if (selectedSceneMap) setSelectedMapId(selectedSceneMap.map_id);
  }, [selectedSceneMap?.id, selectedSceneMap?.map_id]);

  const [flatTrayOpen,setFlatTrayOpen]=useState(false);
  // Placement and packing both require the complete board version.
  useEffect(() => {
    if ((selectedSceneMap?.view_3d || flatTrayOpen) && selectedSceneMap && tokensQuery.data && !tokensQuery.data.version) {
      void queryClient.invalidateQueries({ queryKey: ["scene-map-tokens", selectedSceneMap.id] });
    }
  }, [selectedSceneMap?.view_3d, selectedSceneMap?.id, tokensQuery.data, queryClient, flatTrayOpen]);

  useEffect(() => {
    setLocalTokens(tokensQuery.data?.tokens ?? []);
  }, [tokensQuery.data]);

  useEffect(() => {
    if (!selectedTokenId && localTokens[0]) setSelectedTokenId(localTokens[0].id);
    if (selectedTokenId && !localTokens.some((token) => token.id === selectedTokenId)) {
      setSelectedTokenId(localTokens[0]?.id ?? null);
    }
  }, [localTokens, selectedTokenId]);

  const selectedToken = useMemo(
    () => localTokens.find((token) => token.id === selectedTokenId) ?? null,
    [localTokens, selectedTokenId]
  );

  const gridDirty = Boolean(gridBaseline && (gridEnabled !== gridBaseline.grid_enabled || gridSize !== gridBaseline.grid_size_px ||
    gridOffsetX !== gridBaseline.grid_offset_x || gridOffsetY !== gridBaseline.grid_offset_y ||
    gridColor !== gridBaseline.grid_color || gridOpacity !== gridBaseline.grid_opacity));
  const playerSettingsDirty = Boolean(playerSettingsBaseline && (playerFitMode !== playerSettingsBaseline.player_fit_mode ||
    playerGridVisible !== playerSettingsBaseline.player_grid_visible));
  const tokenDirty = miniature !== (tokenBaseline?.miniature ?? null) || tokenName !== (tokenBaseline?.name ?? "Token") || tokenVisibility !== (tokenBaseline?.visibility ?? "gm_only") ||
    tokenLabelVisibility !== (tokenBaseline?.label_visibility ?? "gm_only") || tokenShape !== (tokenBaseline?.shape ?? "circle") ||
    tokenColor !== (tokenBaseline?.color ?? "#D94841") || tokenBorderColor !== (tokenBaseline?.border_color ?? "#FFFFFF") ||
    tokenOpacity !== (tokenBaseline?.opacity ?? 1) || tokenWidth !== (tokenBaseline?.width ?? 70) ||
    tokenHeight !== (tokenBaseline?.height ?? 70) || tokenRotation !== (tokenBaseline?.rotation ?? 0) ||
    selectedTokenAssetId !== (tokenBaseline?.asset_id ?? null) || selectedTokenEntityId !== (tokenBaseline?.entity_id ?? null);
  const gridDraftStatus = useUnsavedChanges(gridDirty, "Map grid");
  const playerSettingsDraftStatus = useUnsavedChanges(playerSettingsDirty, "Map player settings");
  const tokenDraftStatus = useUnsavedChanges(tokenDirty, "Token");
  const gridDraft = {
    grid_enabled: gridEnabled, grid_size_px: gridSize, grid_offset_x: gridOffsetX,
    grid_offset_y: gridOffsetY, grid_color: gridColor, grid_opacity: gridOpacity
  };
  const playerSettingsDraft = { player_fit_mode: playerFitMode, player_grid_visible: playerGridVisible };
  const tokenDraftFingerprint = JSON.stringify([
    tokenName, tokenVisibility, tokenLabelVisibility, miniature, tokenShape, tokenColor, tokenBorderColor,
    tokenOpacity, tokenWidth, tokenHeight, tokenRotation, selectedTokenAssetId, selectedTokenEntityId
  ]);
  // Mutation callbacks may finish after record selection, further typing, or a scope remount.
  const latestDraftRef = useRef({
    mapId: selectedMap?.id, sceneMapId: selectedSceneMap?.id, tokenId: selectedToken?.id,
    gridFingerprint: JSON.stringify(gridDraft), playerFingerprint: JSON.stringify(playerSettingsDraft), tokenFingerprint: tokenDraftFingerprint
  });
  latestDraftRef.current = {
    mapId: selectedMap?.id, sceneMapId: selectedSceneMap?.id, tokenId: selectedToken?.id,
    gridFingerprint: JSON.stringify(gridDraft), playerFingerprint: JSON.stringify(playerSettingsDraft), tokenFingerprint: tokenDraftFingerprint
  };

  function sameMapEditor(snapshot: typeof latestDraftRef.current) {
    const current = latestDraftRef.current;
    return mountedRef.current && current.mapId === snapshot.mapId && current.sceneMapId === snapshot.sceneMapId &&
      current.tokenId === snapshot.tokenId && current.gridFingerprint === snapshot.gridFingerprint &&
      current.playerFingerprint === snapshot.playerFingerprint && current.tokenFingerprint === snapshot.tokenFingerprint;
  }

  function cacheSceneMap(sceneMap: SceneMap) {
    queryClient.setQueryData<SceneMap[]>(["scene-maps", sceneMap.campaign_id, sceneMap.scene_id], (old) => [
      ...(old ?? []).filter((item) => item.id !== sceneMap.id).map((item) => sceneMap.is_active ? { ...item, is_active: false } : item),
      sceneMap
    ]);
  }

  function cacheMap(map: MapRecord) {
    queryClient.setQueryData<MapRecord[]>(["maps", map.campaign_id], (old) => [
      ...(old ?? []).filter((item) => item.id !== map.id), map
    ]);
  }

  function loadGridDraft(map: MapRecord) {
    setGridBaseline(map);
    setGridEnabled(map.grid_enabled);
    setGridSize(map.grid_size_px);
    setGridOffsetX(map.grid_offset_x);
    setGridOffsetY(map.grid_offset_y);
    setGridColor(map.grid_color);
    setGridOpacity(map.grid_opacity);
  }

  function loadPlayerSettingsDraft(sceneMap: SceneMap) {
    setPlayerSettingsBaseline(sceneMap);
    setPlayerFitMode(sceneMap.player_fit_mode);
    setPlayerGridVisible(sceneMap.player_grid_visible);
  }

  function loadTokenDraft(token: SceneMapToken) {
    setTokenBaseline(token);
    setTokenName(token.name);
    setTokenVisibility(token.visibility);
    setTokenLabelVisibility(token.label_visibility);
    setTokenShape(token.shape);
    setMiniature(token.miniature ?? null);
    setTokenColor(token.color);
    setTokenBorderColor(token.border_color);
    setTokenOpacity(token.opacity);
    setTokenWidth(token.width);
    setTokenHeight(token.height);
    setTokenRotation(token.rotation);
    setSelectedTokenAssetId(token.asset_id);
    setSelectedTokenEntityId(token.entity_id);
  }

  useEffect(() => {
    if (!selectedToken) return;
    if (tokenBaseline?.id === selectedToken.id && tokenDirty && !tokenDragRef.current) return;
    loadTokenDraft(selectedToken);
  }, [selectedToken]);

  function reconcileToken(token: SceneMapToken) {
    if (mountedRef.current && latestDraftRef.current.sceneMapId === token.scene_map_id) setLocalTokens((current) => {
      const index = current.findIndex((item) => item.id === token.id);
      if (index === -1) return [...current, token].sort((a, b) => a.z_index - b.z_index || a.name.localeCompare(b.name));
      const next = [...current];
      next[index] = token;
      return next.sort((a, b) => a.z_index - b.z_index || a.name.localeCompare(b.name));
    });
    queryClient.setQueryData(["scene-map-tokens", token.scene_map_id], (old: unknown) => {
      if (!old || typeof old !== "object") return old;
      const response = old as { tokens?: SceneMapToken[]; updated_at?: string };
      const tokens = response.tokens ?? [];
      const index = tokens.findIndex((item) => item.id === token.id);
      const next = index === -1 ? [...tokens, token] : tokens.map((item) => (item.id === token.id ? token : item));
      return { ...response, version: undefined, tokens: next.sort((a, b) => a.z_index - b.z_index || a.name.localeCompare(b.name)), updated_at: token.updated_at };
    });
    void queryClient.invalidateQueries({ queryKey: ["vision", token.scene_map_id] });
  }

  function applyPlayerDisplayResult(state: PlayerDisplayState | null) {
    if (!state) return;
    queryClient.setQueryData(["player-display"], state);
    broadcastDisplayChange(state);
    void queryClient.invalidateQueries({ queryKey: ["player-display"] });
  }

  function tokenPayloadAt(point?: { x: number; y: number }) {
    return {
      name: tokenName || "Token",
      x: point?.x,
      y: point?.y,
      width: tokenWidth,
      height: tokenHeight,
      rotation: tokenRotation,
      visibility: tokenVisibility,
      label_visibility: tokenLabelVisibility,
      shape: tokenShape,
      miniature,
      color: tokenColor,
      border_color: tokenBorderColor,
      opacity: tokenOpacity,
      asset_id: selectedTokenAssetId || null,
      entity_id: selectedTokenEntityId || null
    };
  }

  const createMap = useMutation({
    mutationFn: (submitted: { campaignId: string; assetId: string; name: string; editor: typeof latestDraftRef.current }) =>
      api.createMap(submitted.campaignId, { asset_id: submitted.assetId, name: submitted.name }),
    onSuccess: (map, submitted) => {
      if (sameMapEditor(submitted.editor)) {
        setSelectedMapId(map.id);
        loadGridDraft(map);
      }
      cacheMap(map);
    }
  });
  const addBundledMap = useMutation({
    mutationFn: (submitted: { campaignId: string; packId: string; assetId: string; editor: typeof latestDraftRef.current }) =>
      api.addBundledMapToCampaign(submitted.campaignId, {
        pack_id: submitted.packId,
        asset_id: submitted.assetId
      }),
    onSuccess: (result, submitted) => {
      if (sameMapEditor(submitted.editor)) {
        setSelectedAssetId(result.asset.id);
        setSelectedMapId(result.map.id);
        loadGridDraft(result.map);
      }
      queryClient.setQueryData<Asset[]>(["assets", result.asset.campaign_id], (old) => [
        ...(old ?? []).filter((item) => item.id !== result.asset.id), result.asset
      ]);
      cacheMap(result.map);
    }
  });
  const assignMap = useMutation({
    mutationFn: (submitted: { campaignId: string; sceneId: string; mapId: string; payload: typeof playerSettingsDraft; editor: typeof latestDraftRef.current }) =>
      api.assignSceneMap(submitted.campaignId, submitted.sceneId, {
        map_id: submitted.mapId,
        is_active: true,
        ...submitted.payload
      }),
    onSuccess: (sceneMap, submitted) => {
      if (sameMapEditor(submitted.editor)) setSelectedSceneMapId(sceneMap.id);
      else if (mountedRef.current && latestDraftRef.current.sceneMapId) setSelectedSceneMapId(latestDraftRef.current.sceneMapId);
      cacheSceneMap(sceneMap);
    }
  });
  const activateMap = useMutation({
    mutationFn: (submitted: { sceneMapId: string; editor: typeof latestDraftRef.current }) => api.activateSceneMap(submitted.sceneMapId),
    onSuccess: (sceneMap, submitted) => {
      if (sameMapEditor(submitted.editor)) setSelectedSceneMapId(sceneMap.id);
      else if (mountedRef.current && latestDraftRef.current.sceneMapId) setSelectedSceneMapId(latestDraftRef.current.sceneMapId);
      cacheSceneMap(sceneMap);
    }
  });
  const saveGrid = useMutation({
    mutationFn: ({ mapId, payload }: { mapId: string; payload: typeof gridDraft }) => api.patchMapGrid(mapId, payload),
    onSuccess: (map, submitted) => {
      if (mountedRef.current && latestDraftRef.current.mapId === map.id) {
        if (latestDraftRef.current.gridFingerprint === JSON.stringify(submitted.payload)) loadGridDraft(map);
        else setGridBaseline(map);
      }
      queryClient.setQueryData<MapRecord[]>(["maps", map.campaign_id], (old) => old?.map((item) => item.id === map.id ? map : item));
      queryClient.setQueriesData<SceneMap[]>({ queryKey: ["scene-maps", map.campaign_id] }, (old) => old?.map((item) => item.map_id === map.id ? { ...item, map } : item));
    }
  });
  const savePlayerSettings = useMutation({
    mutationFn: ({ sceneMapId, payload }: { sceneMapId: string; payload: typeof playerSettingsDraft }) => api.patchSceneMap(sceneMapId, payload),
    onSuccess: (sceneMap, submitted) => {
      if (mountedRef.current && latestDraftRef.current.sceneMapId === sceneMap.id) {
        if (latestDraftRef.current.playerFingerprint === JSON.stringify(submitted.payload)) loadPlayerSettingsDraft(sceneMap);
        else setPlayerSettingsBaseline(sceneMap);
      }
      queryClient.setQueryData<SceneMap[]>(["scene-maps", sceneMap.campaign_id, sceneMap.scene_id], (old) => old?.map((item) => item.id === sceneMap.id ? sceneMap : item));
    }
  });
  const toggleTerrain = useMutation({
    mutationFn: ({ map, natural }: { map: SceneMap; natural?: boolean }) =>
      api.patchSceneMap(map.id, natural === undefined ? { view_3d: !map.view_3d } : { view_3d: true, view_relief: natural }),
    onSuccess: cacheSceneMap
  });
  const sendMap = useMutation({
    // Publish the saved record. Unsaved grid/token/player drafts remain private.
    mutationFn: (sceneMapId: string) => api.playerDisplayShowMap(sceneMapId),
    onSuccess: (state) => {
      queryClient.setQueryData(["player-display"], state);
      broadcastDisplayChange(state);
      void queryClient.invalidateQueries({ queryKey: ["player-display"] });
    }
  });
  const enableFog = useMutation({
    mutationFn: () => api.enableSceneMapFog(selectedSceneMap!.id),
    onMutate: () => setFogSaveStatus("saving"),
    onSuccess: async (fog) => {
      setFogSaveStatus("saved");
      queryClient.setQueryData(["scene-map-fog", fog.scene_map_id], fog);
      // Enabling fog can update a currently published map while keeping FogMaskOut stable.
      const state = await queryClient.fetchQuery({ queryKey: ["player-display"], queryFn: api.playerDisplay });
      broadcastDisplayChange(state);
    },
    onError: () => setFogSaveStatus("error")
  });
  const applyFog = useMutation({
    mutationFn: (operations: FogOperation[]) => api.applySceneMapFogOperations(selectedSceneMap!.id, operations),
    onMutate: () => setFogSaveStatus("saving"),
    onSuccess: (result) => {
      setFogSaveStatus("saved");
      setDraftFog(null);
      dragRef.current = null;
      queryClient.setQueryData(["scene-map-fog", result.fog.scene_map_id], result.fog);
      if (result.player_display) {
        queryClient.setQueryData(["player-display"], result.player_display);
        broadcastDisplayChange(result.player_display);
      }
    },
    onError: () => setFogSaveStatus("error")
  });
  const createToken = useMutation({
    mutationFn: (submitted: { sceneMapId: string; payload: ReturnType<typeof tokenPayloadAt>; editor: typeof latestDraftRef.current }) =>
      api.createSceneMapToken(submitted.sceneMapId, submitted.payload),
    onMutate: () => setTokenSaveStatus("saving"),
    onSuccess: (result, submitted) => {
      const current = latestDraftRef.current;
      if (mountedRef.current && current.sceneMapId === submitted.sceneMapId && current.tokenId === submitted.editor.tokenId && current.tokenFingerprint === submitted.editor.tokenFingerprint) {
        setTokenSaveStatus("saved");
        setPlacingToken(false);
        setSelectedTokenId(result.token.id);
        loadTokenDraft(result.token);
      }
      reconcileToken(result.token);
      applyPlayerDisplayResult(result.player_display);
    },
    onError: () => setTokenSaveStatus("error")
  });
  function createTokenAt(point?: { x: number; y: number }) {
    if (selectedSceneMap) createToken.mutate({ sceneMapId: selectedSceneMap.id, payload: tokenPayloadAt(point), editor: latestDraftRef.current });
  }
  const patchToken = useMutation({
    mutationFn: ({ tokenId, payload }: { tokenId: string; payload: Partial<SceneMapToken> }) => api.patchToken(tokenId, payload),
    onMutate: () => {
      setTokenSaveStatus("saving");
      return { fingerprint: latestDraftRef.current.tokenFingerprint };
    },
    onSuccess: (result, _submitted, context) => {
      if (mountedRef.current && latestDraftRef.current.sceneMapId === result.token.scene_map_id && latestDraftRef.current.tokenId === result.token.id) {
        setTokenSaveStatus("saved");
        if (latestDraftRef.current.tokenFingerprint === context?.fingerprint) loadTokenDraft(result.token);
        else setTokenBaseline(result.token);
      }
      reconcileToken(result.token);
      applyPlayerDisplayResult(result.player_display);
    },
    onError: (_error, submitted) => {
      if (mountedRef.current && latestDraftRef.current.tokenId === submitted.tokenId) setTokenSaveStatus("error");
    }
  });
  const deleteToken = useMutation({
    mutationFn: (submitted: { tokenId: string; sceneMapId: string }) => api.deleteToken(submitted.tokenId),
    onMutate: () => setTokenSaveStatus("saving"),
    onSuccess: (result, submitted) => {
      if (mountedRef.current && latestDraftRef.current.sceneMapId === submitted.sceneMapId) {
        setTokenSaveStatus("saved");
        setLocalTokens((current) => current.filter((token) => token.id !== result.deleted_token_id));
        setSelectedTokenId((current) => (current === result.deleted_token_id ? null : current));
      }
      queryClient.setQueryData<{ tokens: SceneMapToken[]; updated_at: string }>(["scene-map-tokens", submitted.sceneMapId], (old) =>
        old ? { ...old, version: undefined, tokens: old.tokens.filter((token) => token.id !== result.deleted_token_id) } : old);
      void queryClient.invalidateQueries({ queryKey: ["figure-case", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["vision", submitted.sceneMapId] });
      applyPlayerDisplayResult(result.player_display);
    },
    onError: (_error, submitted) => {
      if (mountedRef.current && latestDraftRef.current.sceneMapId === submitted.sceneMapId) setTokenSaveStatus("error");
    }
  });
  const caseQuery=useQuery({
    queryKey:["figure-case",props.selectedCampaignId],
    queryFn:()=>api.figureCase(props.selectedCampaignId!),
    enabled:!!selectedSceneMap
  });
  const changeCase=useMutation({
    mutationFn:({token,landing,link,version}:{token:import("./types").CaseItem,landing?:import("./types").Landing,link:SceneMap,version:string})=>
      api.changeCase(link.id,version,token,!!link.view_relief,landing),
    onSuccess:(result,{link})=>{
      queryClient.setQueryData(["figure-case",link.campaign_id],result.stored);
      queryClient.setQueryData(["scene-map-tokens",link.id],result.board);
      applyPlayerDisplayResult(result.player_display);
      setDrawing(undefined);
    },
    onError:(_error,{link})=>{
      void queryClient.invalidateQueries({queryKey:["figure-case",link.campaign_id]});
      void queryClient.invalidateQueries({queryKey:["scene-map-tokens",link.id]});
    }
  });
  const tray:CaseControls={
    items:caseQuery.data??[],table:tokensQuery.data?.tokens??[],
    pending:changeCase.isPending||!tokensQuery.data?.version,
    error:changeCase.error?.message??caseQuery.error?.message,
    transfer:(token,landing)=>{
      if(!tokensQuery.data?.version||!selectedSceneMap||changeCase.isPending)return;
      if(tokenDirty&&!confirmDiscardUnsavedChanges())return;
      changeCase.mutate({token,landing,link:selectedSceneMap,version:tokensQuery.data.version});
    }
  };
  const placingPiece=drawing?.map===selectedSceneMap?.id&&drawing&&!selectedSceneMap?.view_3d?tray.items.find(t=>t.id===drawing.id):undefined;
  const previewPayload = useMemo(() => {
    if (!selectedSceneMap) return null;
    const payload = mapPayloadFromSceneMap(selectedSceneMap, fogQuery.data, localTokens);
    return {
      ...payload,
      fit_mode: playerFitMode,
      grid: {
        ...payload.grid,
        visible: gridEnabled,
        size_px: gridSize,
        offset_x: gridOffsetX,
        offset_y: gridOffsetY,
        color: gridColor,
        opacity: gridOpacity
      }
    };
  }, [fogQuery.data, gridColor, gridEnabled, gridOffsetX, gridOffsetY, gridOpacity, gridSize, localTokens, playerFitMode, selectedSceneMap]);

  const chooseMap = useMutation({
    mutationFn: async (choice: { kind: "campaign"; map: MapRecord; section?:string } | { kind: "bundled"; packId: string; assetId: string; living?: boolean; relief?: boolean; section?:string } | { kind: "upload"; file: File } | { kind: "asset"; asset: Asset }) => {
      const campaignId = props.selectedCampaignId!;
      const editor = latestDraftRef.current;
      let map: MapRecord;
      if (choice.kind === "campaign") map = choice.map;
      else if (choice.kind === "bundled") {
        const result = await api.addBundledMapToCampaign(campaignId, { pack_id: choice.packId, asset_id: choice.assetId });
        queryClient.setQueryData<Asset[]>(["assets", campaignId], (items = []) => [...items.filter((item) => item.id !== result.asset.id), result.asset]);
        map = result.map;
      } else {
        const asset = choice.kind === "asset" ? choice.asset : await api.uploadAsset(campaignId, {
          file: choice.file, kind: "map_image", visibility: "public_displayable", name: choice.file.name
        });
        queryClient.setQueryData<Asset[]>(["assets", campaignId], (items = []) => [...items.filter((item) => item.id !== asset.id), asset]);
        map = (mapsQuery.data ?? []).find((item) => item.asset_id === asset.id) ?? await api.createMap(campaignId, { asset_id: asset.id, name: asset.name });
      }
      // A late picker operation must not change the user's newly selected workspace.
      if (!sameMapEditor(editor)) { cacheMap(map); return null; }
      let scene = selectedSceneBelongsToCampaign ? props.scenes.find((item) => item.id === props.selectedSceneId)! : pickerCreatedSceneRef.current;
      const createdScene = !selectedSceneBelongsToCampaign;
      if (!scene) {
        scene = await api.createScene(campaignId, { title: map.name, session_id: props.selectedSessionId });
        pickerCreatedSceneRef.current = scene;
      }
      if (!sameMapEditor(editor)) {
        cacheMap(map);
        if (createdScene && !mountedRef.current) void queryClient.invalidateQueries({ queryKey: ["scenes", campaignId] });
        return null;
      }
      const savedSceneMaps = queryClient.getQueryData<SceneMap[]>(["scene-maps", campaignId, scene.id]) ?? [];
      const existingSceneMap = savedSceneMaps.find((item) => item.map_id === map.id);
      // Persist the working map choice so returning to this scene keeps it.
      // Activating this link does not activate runtime context or publish a display.
      let sceneMap = existingSceneMap
        ? existingSceneMap.is_active ? existingSceneMap : await api.activateSceneMap(existingSceneMap.id)
        : await api.assignSceneMap(campaignId, scene.id, {
          map_id: map.id, is_active: true, player_fit_mode: "fit", player_grid_visible: true
        });
      if (choice.kind === "bundled" && choice.living !== undefined && (choice.living !== sceneMap.view_3d || !!choice.relief !== !!sceneMap.view_relief)) {
        sceneMap = await api.patchSceneMap(sceneMap.id, { view_3d: choice.living, view_relief: !!choice.relief });
      }
      return { scene, sceneMap, map, editor, createdScene, section:choice.kind==="bundled"||choice.kind==="campaign"?choice.section:undefined };
    },
    onSuccess: (result) => {
      if (!result) return;
      const canSelect = sameMapEditor(result.editor);
      cacheMap(result.map);
      cacheSceneMap(result.sceneMap);
      if (result.createdScene && (canSelect || !mountedRef.current)) queryClient.setQueryData<Scene[]>(["scenes", result.scene.campaign_id], (items = []) => [...items.filter((item) => item.id !== result.scene.id), result.scene]);
      if (!canSelect) return;
      setSelectedMapId(result.map.id);
      setSelectedSceneMapId(result.sceneMap.id);
      setArrival(result.section ? {id:result.sceneMap.id,section:result.section} : undefined);
      loadGridDraft(result.map);
      loadPlayerSettingsDraft(result.sceneMap);
      if (initialLevels()) {
        const url = new URL(location.href);
        url.searchParams.delete("levels");
        history.replaceState(history.state, "", url);
      }
      setMapPickerOpen(false);
      if (result.scene.id !== props.selectedSceneId) props.setSelectedSceneId(result.scene.id);
    },
    onError: () => {
      // Preserve completed upload/import stages for a retry; never publish them.
      void queryClient.invalidateQueries({ queryKey: ["maps", props.selectedCampaignId] });
      void queryClient.invalidateQueries({ queryKey: ["assets", props.selectedCampaignId] });
    }
  });

  function startMapChoice(choice: Parameters<typeof chooseMap.mutate>[0]) {
    if (chooseMap.isPending) return;
    if ((gridDirty || playerSettingsDirty || tokenDirty) && !confirmDiscardUnsavedChanges()) return;
    // Keep the current canvas stable if the user edits while an import is in flight.
    if (selectedSceneMap) setSelectedSceneMapId(selectedSceneMap.id);
    chooseMap.mutate(choice);
  }

  useEffect(() => {
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") cancelTokenDrag();
    };
    window.addEventListener("keydown", escape);
    window.addEventListener("blur", cancelTokenDrag);
    return () => {
      window.removeEventListener("keydown", escape);
      window.removeEventListener("blur", cancelTokenDrag);
    };
  }, [selectedSceneMap?.id]);

  if (!props.selectedCampaignId) {
    return <EmptyText text="Изберете кампания, за да добавите карта." />;
  }
  const error =
    assetsQuery.error ??
    entitiesQuery.error ??
    mapsQuery.error ??
    sceneMapsQuery.error ??
    bundledPacksQuery.error ??
    bundledMapsQuery.error ??
    tokensQuery.error ??
    createMap.error ??
    addBundledMap.error ??
    assignMap.error ??
    activateMap.error ??
    saveGrid.error ??
    savePlayerSettings.error ??
    sendMap.error ??
    enableFog.error ??
    applyFog.error ??
    createToken.error ??
    patchToken.error ??
    deleteToken.error ??
    chooseMap.error;

  function clampGridSize(value: number) {
    if (!Number.isFinite(value)) return 70;
    return Math.max(4, Math.min(500, Math.round(value)));
  }

  function adjustGridSize(delta: number) {
    setGridSize((value) => clampGridSize(value + delta));
  }

  function adjustGridOffset(dx: number, dy: number) {
    setGridOffsetX((value) => value + dx);
    setGridOffsetY((value) => value + dy);
  }

  function pointFromClient(element: HTMLElement, clientX: number, clientY: number): { x: number; y: number } | null {
    if (!previewPayload) return null;
    const stage = element.closest<HTMLElement>(".map-stage");
    if (!stage) return null;
    return clientToMapPoint(stage.getBoundingClientRect(), previewPayload, { x: clientX, y: clientY });
  }

  function pointFromEvent(event: PointerEvent<HTMLElement> | MouseEvent<HTMLElement>): { x: number; y: number } | null {
    return pointFromClient(event.currentTarget, event.clientX, event.clientY);
  }

  function operationFromDraft(draft: typeof draftFog): FogOperation | null {
    if (!draft) return null;
    if (draft.kind === "rect") {
      return {
        type: `${fogMode}_rect` as "reveal_rect" | "hide_rect",
        rect: {
          x: draft.start.x,
          y: draft.start.y,
          width: draft.current.x - draft.start.x,
          height: draft.current.y - draft.start.y
        }
      };
    }
    return {
      type: `${fogMode}_brush` as "reveal_brush" | "hide_brush",
      radius: brushRadius,
      points: draft.points
    };
  }

  function commitFogDraft(draft: typeof draftFog) {
    const operation = operationFromDraft(draft);
    if (operation) applyFog.mutate([operation]);
  }

  function handleFogPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (dragRef.current) return;
    if (!fogQuery.data?.enabled || applyFog.isPending) return;
    const point = pointFromEvent(event);
    if (!point) return;
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // The draft still works without capture; pointer-up will commit if it reaches the layer.
    }
    const draft = fogTool === "rect" ? { kind: "rect" as const, start: point, current: point } : { kind: "brush" as const, points: [point] };
    dragRef.current = draft;
    setDraftFog(draft);
    setFogSaveStatus("saved");
  }

  function handleFogPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (!dragRef.current) return;
    const point = pointFromEvent(event);
    if (!point) return;
    const draft =
      dragRef.current.kind === "rect"
        ? { ...dragRef.current, current: point }
        : { ...dragRef.current, points: [...dragRef.current.points, point].slice(-512) };
    dragRef.current = draft;
    setDraftFog(draft);
  }

  function handleFogPointerUp(event: PointerEvent<HTMLDivElement>) {
    if (!dragRef.current) return;
    const draft = dragRef.current;
    dragRef.current = null;
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      // Pointer capture may already be gone in browser automation or after cancelled drags.
    }
    commitFogDraft(draft);
  }

  function handleFogMouseDown(event: MouseEvent<HTMLDivElement>) {
    if (dragRef.current) return;
    if (!fogQuery.data?.enabled || applyFog.isPending) return;
    const point = pointFromEvent(event);
    if (!point) return;
    const draft = fogTool === "rect" ? { kind: "rect" as const, start: point, current: point } : { kind: "brush" as const, points: [point] };
    dragRef.current = draft;
    setDraftFog(draft);
    setFogSaveStatus("saved");
  }

  function handleFogMouseMove(event: MouseEvent<HTMLDivElement>) {
    if (!dragRef.current || event.buttons !== 1) return;
    const point = pointFromEvent(event);
    if (!point) return;
    const draft =
      dragRef.current.kind === "rect"
        ? { ...dragRef.current, current: point }
        : { ...dragRef.current, points: [...dragRef.current.points, point].slice(-512) };
    dragRef.current = draft;
    setDraftFog(draft);
  }

  function handleFogMouseUp() {
    if (!dragRef.current) return;
    const draft = dragRef.current;
    dragRef.current = null;
    commitFogDraft(draft);
  }

  function updateLocalToken(tokenId: string, patch: Partial<SceneMapToken>) {
    setLocalTokens((current) => current.map((token) => (token.id === tokenId ? { ...token, ...patch } : token)));
  }

  function handleTokenPointerDown(event: PointerEvent<HTMLElement>, token: SceneMapToken, kind: "move" | "resize") {
    if (!previewPayload || patchToken.isPending) return;
    event.preventDefault();
    event.stopPropagation();
    if (tokenDirty && !confirmDiscardUnsavedChanges()) return;
    if (tokenToolsRef.current) tokenToolsRef.current.open = true;
    loadTokenDraft(token);
    setSelectedTokenId(token.id);
    const bounds = event.currentTarget.closest<HTMLElement>(".map-stage")?.getBoundingClientRect();
    if (!bounds) return;
    const point = clientToMapPoint(bounds, previewPayload, { x: event.clientX, y: event.clientY }, false);
    if (!point) return;
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // Pointer capture is best effort in browser automation.
    }
    tokenDragRef.current = { kind, tokenId: token.id, start: point, token, bounds };
    setTokenSaveStatus("saved");
  }

  function handleTokenPointerMove(event: PointerEvent<HTMLElement>) {
    const drag = tokenDragRef.current;
    if (!drag || !previewPayload) return;
    event.preventDefault();
    event.stopPropagation();
    const point = clientToMapPoint(drag.bounds, previewPayload, { x: event.clientX, y: event.clientY }, false);
    if (!point) return;
    const next = tokenDragPatch(drag.kind, drag.token, drag.start, point, previewPayload);
    if (next.x !== undefined && next.y !== undefined) visionRef.current?.aim(drag.tokenId, { x: next.x, y: next.y });
    updateLocalToken(drag.tokenId, next);
  }

  function handleTokenPointerUp(event: PointerEvent<HTMLElement>) {
    const drag = tokenDragRef.current;
    if (!drag || !previewPayload) return;
    event.preventDefault();
    event.stopPropagation();
    visionRef.current?.aim(drag.tokenId, null);
    tokenDragRef.current = null;
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      // Pointer capture may already be gone.
    }
    const point = clientToMapPoint(drag.bounds, previewPayload, { x: event.clientX, y: event.clientY }, false);
    if (!point) return;
    const payload = tokenDragPatch(drag.kind, drag.token, drag.start, point, previewPayload);
    updateLocalToken(drag.tokenId, payload);
    patchToken.mutate({ tokenId: drag.tokenId, payload });
  }

  function handleTokenPointerCancel(event: PointerEvent<HTMLElement>) {
    event.stopPropagation();
    cancelTokenDrag();
  }

  function cancelTokenDrag() {
    const drag = tokenDragRef.current;
    tokenDragRef.current = null;
    if (drag) visionRef.current?.aim(drag.tokenId, null);
    if (drag) updateLocalToken(drag.tokenId, drag.token);
  }

  function saveSelectedToken() {
    if (!selectedToken) return;
    patchToken.mutate({
      tokenId: selectedToken.id,
      payload: {
        name: tokenName,
        width: tokenWidth,
        height: tokenHeight,
        rotation: tokenRotation,
        visibility: tokenVisibility,
        label_visibility: tokenLabelVisibility,
        shape: tokenShape,
        miniature,
        color: tokenColor,
        border_color: tokenBorderColor,
        opacity: tokenOpacity,
        asset_id: selectedTokenAssetId,
        entity_id: selectedTokenEntityId
      }
    });
  }

  function reloadTokens() {
    if (tokenDirty && !confirmDiscardUnsavedChanges()) return;
    if (selectedToken) loadTokenDraft(selectedToken);
    setTokenSaveStatus("saved");
    void tokensQuery.refetch();
  }

  const tokenInteractionLayer =
    previewPayload && localTokens.length ? (
      <div className="token-interaction-layer" aria-label="Token interaction layer">
        {localTokens.map((token) => (
          <div
            key={token.id}
            className={`token-hitbox ${selectedTokenId === token.id ? "selected" : ""}`}
            style={{
              left: `${(token.x / previewPayload.width) * 100}%`,
              top: `${(token.y / previewPayload.height) * 100}%`,
              width: `${(token.width / previewPayload.width) * 100}%`,
              height: `${(token.height / previewPayload.height) * 100}%`,
              transform: `translate(-50%, -50%) rotate(${token.rotation}deg)`
            }}
            onPointerDown={(event) => handleTokenPointerDown(event, token, "move")}
            onPointerMove={handleTokenPointerMove}
            onPointerUp={handleTokenPointerUp}
            onPointerCancel={handleTokenPointerCancel}
          >
            <span
              className="token-resize-handle"
              onPointerDown={(event) => handleTokenPointerDown(event, token, "resize")}
              onPointerMove={handleTokenPointerMove}
              onPointerUp={handleTokenPointerUp}
              onPointerCancel={handleTokenPointerCancel}
            />
          </div>
        ))}
      </div>
    ) : null;

  const tokenPlacementLayer =
    (placingToken || placingPiece) && previewPayload ? (
      <div
        className="token-placement-layer"
        onPointerDown={(event) => {
          const point = pointFromEvent(event);
          if (point && placingPiece) tray.transfer(placingPiece,point);
          else if (point) createTokenAt(point);
        }}
      />
    ) : null;

  const fogLayer =
    previewPayload && fogQuery.data?.enabled ? (
      <div
        className={`fog-interaction mode-${fogMode}`}
        onPointerDown={handleFogPointerDown}
        onPointerMove={handleFogPointerMove}
        onPointerUp={handleFogPointerUp}
        onPointerCancel={() => {
          dragRef.current = null;
        }}
        onMouseDown={handleFogMouseDown}
        onMouseMove={handleFogMouseMove}
        onMouseUp={handleFogMouseUp}
      >
        {draftFog ? (
          <svg viewBox={`0 0 ${previewPayload.width} ${previewPayload.height}`} aria-hidden="true">
            {draftFog.kind === "rect" ? (
              <rect
                x={Math.min(draftFog.start.x, draftFog.current.x)}
                y={Math.min(draftFog.start.y, draftFog.current.y)}
                width={Math.abs(draftFog.current.x - draftFog.start.x)}
                height={Math.abs(draftFog.current.y - draftFog.start.y)}
              />
            ) : (
              <>
                <polyline points={draftFog.points.map((point) => `${point.x},${point.y}`).join(" ")} />
                {draftFog.points.map((point, index) => (
                  <circle key={`${point.x}-${point.y}-${index}`} cx={point.x} cy={point.y} r={brushRadius} />
                ))}
              </>
            )}
          </svg>
        ) : null}
      </div>
    ) : null;

  return (
    <div className="map-widget">
      <div className="map-primary-actions">
        <div><strong>{selectedSceneMap?.view_3d && selectedAtlas ? `${selectedAtlas.title} · ${relief ? "Релеф" : atlasLevels}` : selectedSceneMap?.view_3d && selectedSceneMap.map.terrain === "obsidian-v1" ? "Обсидиановият двор" : word(selectedSceneMap?.map.name ?? "Карта за играта")}</strong><p className="muted" role="status">{screenStatus}</p></div>
        {adventure && !packArea && <button onClick={()=>{const start=adventure.places[adventure.start];openBoard(start.board,start.shot)}}>Към приключението</button>}
        {props.selectedCampaignId && (adventure||isJourney(selectedAtlas?.id)||selectedAtlas?.id===LAKE||selectedAtlas?.id===HOUSE||selectedAtlas?.id===DOWNFALL||tray.items.some(t=>t.cast_key)||tray.table.some(t=>t.cast_key)) && <Cast key={props.selectedCampaignId} campaign={props.selectedCampaignId} display={applyPlayerDisplayResult}/>}
        <button onClick={() => setMapPickerOpen((value) => !value)} aria-expanded={mapPickerOpen} disabled={chooseMap.isPending}>
          <Plus size={14} /> {selectedSceneMap ? "Смени карта" : "Добави карта"}
        </button>
        {selectedSceneMap && <button
          disabled={toggleTerrain.isPending || sendMap.isPending}
          onClick={() => toggleTerrain.mutate({ map: selectedSceneMap })}>
          {selectedSceneMap.view_3d ? "2D карта" : relief ? "Релеф" : selectedAtlas ? `3D · ${atlasLevels}` : selectedSceneMap.map.terrain === "obsidian-v1" ? "3D двор" : "3D маса"}
        </button>}
        {selectedSceneMap && selectedAtlas?.reliefId && <button
          disabled={toggleTerrain.isPending || sendMap.isPending}
          onClick={() => toggleTerrain.mutate({ map: selectedSceneMap, natural: !relief })}>
          {relief ? `3D · ${atlasLevels}` : "Релеф"}
        </button>}
        {toggleTerrain.isError && <span role="alert">Изгледът не беше записан.</span>}
        <a className="player-screen-link" href="/player" target="myroll-player-display">
          <ExternalLink size={14} /> Отвори /player
        </a>
        {sendMap.isError && <span role="alert">Картата не беше показана.</span>}
        <button onClick={() => selectedSceneMap && sendMap.mutate(selectedSceneMap.id)} disabled={!selectedSceneMap || sendMap.isPending || toggleTerrain.isPending}>
          <Send size={14} /> Покажи на играчите
        </button>
        {(gridDirty || playerSettingsDirty || tokenDirty) ? <span className="map-publish-note" role="status">Показва се последният записан вариант. Запазете промените, за да ги покажете.</span> : null}
      </div>
      {packArea && props.selectedCampaignId && !selectedSceneMap?.view_3d && <PackBar area={packArea} campaign={props.selectedCampaignId} go={openBoard}/>}
      {advancedInterface ? <div className="map-controls">
        <label>
          <span>Map image asset</span>
          <select
            aria-label="Map image asset"
            value={selectedAssetId ?? ""}
            onChange={(event) => setSelectedAssetId(event.target.value || null)}
          >
            <option value="">No map image assets</option>
            {mapAssets.map((asset) => (
              <option key={asset.id} value={asset.id}>
                {word(asset.name)} · {asset.visibility}
              </option>
            ))}
          </select>
        </label>
        <button onClick={() => selectedAssetId && createMap.mutate({ campaignId: props.selectedCampaignId!, assetId: selectedAssetId, name: mapAssets.find((asset) => asset.id === selectedAssetId)?.name ?? "Map", editor: latestDraftRef.current })} disabled={!selectedAssetId || createMap.isPending}>
          Create map
        </button>
        <label>
          <span>Campaign maps</span>
          <select
            aria-label="Campaign maps"
            value={selectedMap?.id ?? ""}
            onChange={(event) => {
              if (gridDirty && !confirmDiscardUnsavedChanges()) return;
              setSelectedMapId(event.target.value || null);
            }}
          >
            <option value="">No maps</option>
            {(mapsQuery.data ?? []).map((map) => (
              <option key={map.id} value={map.id}>
                {word(map.name)}
              </option>
            ))}
          </select>
        </label>
        <button onClick={() => selectedMap && assignMap.mutate({ campaignId: props.selectedCampaignId!, sceneId: props.selectedSceneId!, mapId: selectedMap.id, payload: playerSettingsDraft, editor: latestDraftRef.current })} disabled={!selectedMap || !selectedSceneBelongsToCampaign || assignMap.isPending}>
          Assign active
        </button>
        <label>
          <span>Scene maps</span>
          <select
            aria-label="Scene maps"
            value={selectedSceneMap?.id ?? ""}
            onChange={(event) => {
              if ((gridDirty || playerSettingsDirty || tokenDirty) && !confirmDiscardUnsavedChanges()) return;
              setSelectedSceneMapId(event.target.value || null);
            }}
          >
            <option value="">No scene maps</option>
            {(sceneMapsQuery.data ?? []).map((sceneMap) => (
              <option key={sceneMap.id} value={sceneMap.id}>
                {sceneMap.is_active ? "Active · " : ""}
                {word(sceneMap.map.name)}
              </option>
            ))}
          </select>
        </label>
        <button onClick={() => selectedSceneMap && activateMap.mutate({ sceneMapId: selectedSceneMap.id, editor: latestDraftRef.current })} disabled={!selectedSceneMap || selectedSceneMap.is_active || activateMap.isPending}>
          Activate scene map
        </button>
      </div> : null}
      {mapPickerOpen || advancedInterface ? <div className="map-picker" aria-label="Избор на карта" aria-busy={chooseMap.isPending}>
        <AtlasPicker key={selectedBundledPackId} maps={bundledMapsQuery.data ?? []} disabled={chooseMap.isPending}
          onSelect={(map, living, relief) => startMapChoice({ kind: "bundled", packId: map.pack_id, assetId: map.id, living, relief })} />
        {!adventure && bundledPacksQuery.data?.some((pack) => pack.id === "witchlight-journey-v1") && (
          <button type="button" className="downfall-feature" disabled={chooseMap.isPending}
            onClick={() => startMapChoice({ kind: "bundled", packId: "witchlight-journey-v1", assetId: "witchlight.carnival", living: true })}>
            <img src="/terrain/witchlight/witch-carnival-v1.jpg" alt="" />
            <span>Карнавалът „Вещерска светлина“ <small>Билетна каса · Призмир · Петте глави</small></span>
          </button>
        )}
        {!adventure && bundledPacksQuery.data?.some((pack) => pack.id === "witchlight-journey-v1") && (
          <button type="button" className="downfall-feature" disabled={chooseMap.isPending}
            onClick={() => startMapChoice({ kind: "bundled", packId: "witchlight-journey-v1", assetId: "witchlight.farm", living: true })}>
            <img src="/terrain/witchlight/witch-farm-v1.jpg" alt="" />
            <span><strong>Стопанството на Мадрик</strong><small>Поръчението на вещера · Завръщане за наградата</small></span>
          </button>
        )}
        {!adventure && bundledPacksQuery.data?.some((pack) => pack.id === "witchlight-v1") && (
          <button type="button" className="downfall-feature" disabled={chooseMap.isPending}
            onClick={() => startMapChoice({ kind: "bundled", packId: "witchlight-v1", assetId: "witchlight.downfall.d4-d6", living: true })}>
            <img src="/terrain/downfall-v1/preview.jpg" alt="" />
            <span><strong>Даунфол · D4–D6</strong><small>Фабриката, мостът и беседката · 33 подвижни фигурки</small></span>
          </button>
        )}
        {!adventure && bundledPacksQuery.data?.some((pack) => pack.id === "witchlight-v1") && (
          <button type="button" className="downfall-feature lake-feature" disabled={chooseMap.isPending}
            onClick={() => startMapChoice({ kind: "bundled", packId: "witchlight-v1", assetId: "witchlight.downfall.lake", living: true })}>
            <img src="/terrain/downfall-v1/lake.jpg" alt="" />
            <span><strong>Даунфол · D1–D19</strong><small>Цялото езеро · 89 фигурки · четирите простора</small></span>
          </button>
        )}
        {!adventure && bundledPacksQuery.data?.some((pack) => pack.id === "witchlight-v1") && (
          <button type="button" className="downfall-feature house-feature" disabled={chooseMap.isPending}
            onClick={() => startMapChoice({ kind: "bundled", packId: "witchlight-v1", assetId: "witchlight.downfall.cottage", living: true })}>
            <img src="/terrain/downfall-v1/cottage.jpg" alt="" />
            <span><strong>Колибата на Бавлорна · B1–B19</strong><small>Три етажа · 41 фигурки и предмети</small></span>
          </button>
        )}
        {featuredCourt && <button type="button" className="living-feature" disabled={chooseMap.isPending}
          onClick={() => startMapChoice({ kind: "bundled", packId: featuredCourt.pack_id, assetId: featuredCourt.id, living: true })}>
          <img src="/terrain/obsidian-v1/preview.jpg" alt="" />
          <span><strong>Обсидиановият двор · 3D</strong><small>Двор, мост и галерия над лавата</small></span>
        </button>}
        {!advancedInterface ? <>
          <div className="fog-header"><strong>Избор на карта</strong><button onClick={() => setMapPickerOpen(false)}>Затвори</button></div>
          <label className="map-upload"><span>Качи изображение на карта</span><input type="file" accept="image/*" aria-label="Качи карта" disabled={chooseMap.isPending} onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) startMapChoice({ kind: "upload", file });
            event.target.value = "";
          }} /></label>
          <p className="muted">Картата се добавя към текущата сесия. {selectedSceneBelongsToCampaign ? "Използва се избраната сцена." : "Ще създадем сцена за картата автоматично."} Показването на играчите е отделно действие.</p>
          <h4>Карти в кампанията</h4>
          <div className="map-choice-gallery">
            {(mapsQuery.data ?? []).filter((map) => map.name.toLocaleLowerCase().includes(bundledSearch.toLocaleLowerCase())).map((map) => <button className="map-choice-card" key={map.id} disabled={chooseMap.isPending} onClick={() => startMapChoice({ kind: "campaign", map })}>
              <img src={map.asset_url} alt="" loading="lazy" /><strong>{word(map.name)}</strong><span>Използвай карта</span>
            </button>)}
            {mapAssets.filter((asset) => !(mapsQuery.data ?? []).some((map) => map.asset_id === asset.id)).map((asset) => <button className="map-choice-card" key={asset.id} disabled={chooseMap.isPending} onClick={() => startMapChoice({ kind: "asset", asset })}><strong>{word(asset.name)}</strong><span>Използвай изображение</span></button>)}
          </div>
          {!mapsQuery.data?.length && !mapAssets.length ? <p className="muted">Още няма карти в кампанията. Качете файл или изберете готова карта.</p> : null}
        </> : null}
      <div className="bundled-map-browser">
        <div className="fog-header">
          <strong>{advancedInterface ? "Bundled maps" : "Готови карти"}</strong>
          <span className="muted">{selectedBundledPack ? `${selectedBundledPack.asset_count} ${advancedInterface ? "maps" : "карти"}` : advancedInterface ? "No bundled packs" : "Няма готови комплекти"}</span>
        </div>
        <div className="bundled-map-grid">
          <label>
            <span>{advancedInterface ? "Pack" : "Комплект"}</span>
            <select
              aria-label="Bundled asset pack"
              value={selectedBundledPack?.id ?? ""}
              onChange={(event) => setSelectedBundledPackId(event.target.value || null)}
            >
              <option value="">{advancedInterface ? "No bundled packs" : "Няма готови комплекти"}</option>
              {(bundledPacksQuery.data ?? []).map((pack) => (
                <option key={pack.id} value={pack.id}>
                  {word(pack.title)}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{advancedInterface ? "Collection" : "Колекция"}</span>
            <select value={bundledCollection} onChange={(event) => setBundledCollection(event.target.value)} aria-label="Bundled collection">
              <option value="">{advancedInterface ? "All collections" : "Всички колекции"}</option>
              {bundledCollectionOptions.map((collection) => (
                <option key={collection} value={collection}>
                  {collection}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{advancedInterface ? "Category" : "Категория"}</span>
            <select value={bundledCategory} onChange={(event) => setBundledCategory(event.target.value)} aria-label="Bundled category">
              <option value="">{advancedInterface ? "All categories" : "Всички категории"}</option>
              {bundledCategoryOptions.map((category) => (
                <option key={category.key} value={category.key}>
                  {category.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>{advancedInterface ? "Search" : "Търсене"}</span>
            <span className="input-with-icon">
              <Search size={14} />
              <input
                aria-label="Bundled map search"
                value={bundledSearch}
                onChange={(event) => setBundledSearch(event.target.value)}
                placeholder={advancedInterface ? "name, tag, category" : "име, етикет, категория"}
              />
            </span>
          </label>
          {advancedInterface ? <label className="bundled-map-select">
            <span>Map</span>
            <select
              aria-label="Bundled map"
              value={selectedBundledMap?.id ?? ""}
              onChange={(event) => setSelectedBundledMapId(event.target.value || null)}
            >
              <option value="">No bundled maps</option>
              {filteredBundledMaps.map((map) => (
                <option key={map.id} value={map.id}>
                  {word(map.title)} · {map.grid.px_per_cell}px
                </option>
              ))}
            </select>
          </label> : null}
          <button
            onClick={() => selectedBundledPack && selectedBundledMap && (advancedInterface ? addBundledMap.mutate({ campaignId: props.selectedCampaignId!, packId: selectedBundledPack.id, assetId: selectedBundledMap.id, editor: latestDraftRef.current }) : startMapChoice({ kind: "bundled", packId: selectedBundledPack.id, assetId: selectedBundledMap.id }))}
            disabled={!selectedBundledPack || !selectedBundledMap || addBundledMap.isPending || chooseMap.isPending}
          >
            <Plus size={14} /> {advancedInterface ? "Add to campaign" : "Използвай избраната карта"}
          </button>
        </div>
        {selectedBundledMap ? (
          <p className="muted">
            {selectedBundledMap.collection} · {selectedBundledMap.category_label} · {selectedBundledMap.width}x{selectedBundledMap.height}
          </p>
        ) : null}
        {!advancedInterface ? <div className="map-choice-gallery" aria-label="Галерия с готови карти">
          {filteredBundledMaps.map((map) => <button type="button" className={`map-choice-card ${selectedBundledMap?.id === map.id ? "selected" : ""}`} key={map.id} aria-pressed={selectedBundledMap?.id === map.id} onClick={() => setSelectedBundledMapId(map.id)}>
            <img src={api.bundledMapPreviewUrl(map.pack_id, map.id)} loading="lazy" alt="" /><strong>{word(map.title)}</strong>{atlasEntry(map.terrain) && <span>3D · {atlasEntry(map.terrain)?.levels} нива</span>}<span>{word(map.category_label)} · {map.width} × {map.height}</span>
          </button>)}
          {!filteredBundledMaps.length && !bundledMapsQuery.isPending ? <p className="muted">Няма карти за това търсене.</p> : null}
        </div> : null}
      </div>
      {chooseMap.isPending ? <p role="status">Добавяме картата към играта…</p> : null}
      {chooseMap.isError ? <p role="alert">Картата не е свързана. Опитайте избора отново; вече добавените файлове остават в кампанията.</p> : null}
      </div> : null}
      {previewPayload || advancedInterface ? <>
      {previewPayload && selectedSceneMap?.view_3d ? (
        <LivingMap
          payload={{ ...previewPayload, decor:adventureBoard?.decor, terrain: relief ? selectedAtlas?.reliefId : selectedSceneMap.map.terrain,
            tokens: renderTokensFromSceneTokens(tokensQuery.data?.tokens) }}
          edit={{
            look: (id, target) => visionRef.current?.aim(id, target),
            tray, campaignId: selectedSceneMap.campaign_id,
            initialSection: arrival?.id===selectedSceneMap.id ? arrival.section : undefined,
            visit: packArea?openBoard:(key, spot) => startMapChoice({
              kind: "bundled", packId: key === "lake" || key === "house" ? "witchlight-v1" : "witchlight-journey-v1",
              assetId: key === "lake" ? "witchlight.downfall.lake" : key === "house" ? "witchlight.downfall.cottage" : "witchlight." + key,
              section: key === "lake" || key === "house" ? spot : "spot-" + spot, living: true
            }),
            threshold, setThreshold,
            cross: async (version,passage,tokenId) => {
              const editor=latestDraftRef.current;
              const {campaign_id,id}=selectedSceneMap;
              const destination=selectedAtlas?.id===HOUSE?LAKE:HOUSE;
              const packTarget=adventureBoard?.passages[passage]?.target;
              let map=packTarget ? mapsQuery.data?.find(m=>m.id===adventure?.maps[packTarget]) : sceneMapsQuery.data?.find(m=>m.map.terrain===destination)?.map;
              if(packArea&&!map)return;
              if(!map){
                const asset_id=destination===HOUSE?"witchlight.downfall.cottage":"witchlight.downfall.lake";
                map=(await api.addBundledMapToCampaign(campaign_id,{pack_id:"witchlight-v1",asset_id})).map;
                cacheMap(map);
                void queryClient.invalidateQueries({queryKey:["assets",campaign_id]});
              }
              if(!sameMapEditor(editor)) return;
              const result=await api.crossThreshold(id,version,map.id,passage,tokenId);
              const target=result.destination;
              queryClient.setQueryData(["scene-map-tokens",id],result.source);
              queryClient.setQueryData(["scene-map-tokens",target.id],result.arrivals);
              cacheSceneMap(target);
              applyPlayerDisplayResult(result.player_display);
              if(tokenId||!sameMapEditor(editor))return;
              setArrival({id:target.id,section:result.section});
              setSelectedMapId(target.map_id);
              setSelectedSceneMapId(target.id);
              loadGridDraft(target.map);
              loadPlayerSettingsDraft(target);
            },
            version: tokensQuery.data?.version,
            tokens: tokensQuery.data?.tokens ?? [],
            submit: (version, move) => move
              ? api.moveMiniature(selectedSceneMap.id, version, move.id, move.target, relief)
              : api.addCompany(selectedSceneMap.id, version, relief),
            commit: (result) => {
              queryClient.setQueryData(["scene-map-tokens", selectedSceneMap.id], result.board);
              applyPlayerDisplayResult(result.player_display);
            },
            refresh: () => {
              void queryClient.invalidateQueries({ queryKey: ["scene-map-tokens", selectedSceneMap.id] });
              void queryClient.invalidateQueries({ queryKey: ["scene-maps", selectedSceneMap.campaign_id, selectedSceneMap.scene_id] });
            }
          }}
        />
      ) : previewPayload ? <MapRenderer
        payload={previewPayload}
        renderMode="gm"
        interactionLayer={
          <>
            {fogLayer}
            {tokenInteractionLayer}
            {tokenPlacementLayer}
          </>
        }
      /> : null}
      {selectedSceneMap && !selectedSceneMap.view_3d && <div className="case-flat">
        <FigureCase key={selectedSceneMap.id} tray={tray} onOpen={setFlatTrayOpen} select={piece=>{setPlacingToken(false);setDrawing({map:selectedSceneMap.id,id:piece.id});
          requestAnimationFrame(()=>document.querySelector(".token-placement-layer")?.scrollIntoView({block:"center"}));}}/>
        {placingPiece&&<button type="button" onClick={()=>setDrawing(undefined)}>{figureName(placingPiece)} · Отказ</button>}
      </div>}
      {previewPayload && selectedSceneMap && <Vision ref={visionRef} figureName={figureName} key={selectedSceneMap.id}
        payload={previewPayload} view={[selectedSceneMap.view_3d, relief, showingMap ? display.payload.terrain ?? "2d" : "private"].join("/")}
        tokens={tokensQuery.data?.tokens ?? []} revision={tokensQuery.data?.version ?? tokensQuery.data?.updated_at}
        apply={applyPlayerDisplayResult} />}
      <details className="map-context-details" open={advancedInterface || undefined}>
      <summary>Мъгла и разкриване</summary>
      <div className="fog-editor">
        <div className="fog-header">
          <strong>{advancedInterface ? "Fog" : "Скриване на картата"}</strong>
          <span className={`fog-save-status status-${fogSaveStatus}`}>
            {fogSaveStatus === "saved" ? "Saved" : fogSaveStatus === "saving" ? "Saving" : "Unsaved"}
          </span>
        </div>
        <div className="fog-actions">
          <button onClick={() => enableFog.mutate()} disabled={!selectedSceneMap || enableFog.isPending || fogQuery.data?.enabled}>
            <EyeOff size={14} /> {advancedInterface ? "Enable hidden fog" : "Започни със скрита карта"}
          </button>
          <select aria-label="Fog tool" value={fogTool} onChange={(event) => setFogTool(event.target.value as "rect" | "brush")}>
            <option value="rect">{advancedInterface ? "Rectangle" : "Правоъгълник"}</option>
            <option value="brush">{advancedInterface ? "Brush" : "Четка"}</option>
          </select>
          <select aria-label="Fog mode" value={fogMode} onChange={(event) => setFogMode(event.target.value as "reveal" | "hide")}>
            <option value="reveal">{advancedInterface ? "Reveal" : "Разкрий"}</option>
            <option value="hide">{advancedInterface ? "Hide" : "Скрий"}</option>
          </select>
          <label>
            <span>Brush</span>
            <input
              aria-label="Brush radius"
              type="number"
              min={1}
              max={500}
              value={brushRadius}
              onChange={(event) => setBrushRadius(Number(event.target.value))}
            />
          </label>
        </div>
        <div className="fog-actions">
          <button
            onClick={() => applyFog.mutate([{ type: "reveal_all" }])}
            disabled={!fogQuery.data?.enabled || applyFog.isPending}
          >
            <Eye size={14} /> {advancedInterface ? "Reveal all" : "Разкрий всичко"}
          </button>
          <button
            onClick={() => applyFog.mutate([{ type: "hide_all" }])}
            disabled={!fogQuery.data?.enabled || applyFog.isPending}
          >
            <EyeOff size={14} /> {advancedInterface ? "Hide all" : "Скрий всичко"}
          </button>
          {fogSaveStatus === "error" || advancedInterface ? <button onClick={() => commitFogDraft(draftFog)} disabled={!draftFog || applyFog.isPending}>
            <Paintbrush size={14} /> Retry save
          </button> : null}
          {fogSaveStatus === "error" || fogQuery.isError || advancedInterface ? <button
            onClick={() => {
              setDraftFog(null);
              dragRef.current = null;
              setFogSaveStatus("saved");
              void fogQuery.refetch();
            }}
            disabled={!selectedSceneMap}
          >
            <RotateCcw size={14} /> Reload fog
          </button> : null}
        </div>
        <p className="muted">
          {fogQuery.data?.enabled
            ? `${fogMode === "reveal" ? "Разкрий" : "Скрий"} област с влачене върху плана. ${showingMap ? "Промените се виждат веднага на общия екран." : "Натисни „Покажи на играчите“, когато си готов."}`
            : "Започни със скрита карта, за да разкриваш части от нея."}
        </p>
        {selectedSceneMap?.view_3d && fogLayer && (
          <MapRenderer payload={previewPayload} renderMode="gm" interactionLayer={fogLayer} />
        )}
      </div>
      </details>
      <details ref={tokenToolsRef} className="map-context-details" open={advancedInterface || undefined}>
      <summary>Жетони</summary>
      <div className="token-editor">
        <div className="fog-header">
          <strong>{advancedInterface ? "Tokens" : "Жетони"}</strong>
          <span className={`fog-save-status status-${tokenSaveStatus}`}>
            {tokenSaveStatus === "saving" ? "Saving" : tokenSaveStatus === "error" ? "Save failed" : tokenDirty ? "Unsaved" : "Saved"}
          </span>
        </div>
        <p className="muted" role="status">{tokenDraftStatus}</p>
        <div className="token-actions">
          <button onClick={() => createTokenAt()} disabled={!selectedSceneMap || createToken.isPending}>
            <Plus size={14} /> {advancedInterface ? "Create center" : "Добави жетон"}
          </button>
          {!selectedSceneMap?.view_3d && <button onClick={() => setPlacingToken((value) => !value)} disabled={!selectedSceneMap || createToken.isPending}>
            <Map size={14} /> {advancedInterface ? (placingToken ? "Click map..." : "Create by click") : (placingToken ? "Посочи място на картата…" : "Постави на картата")}
          </button>}
          {tokenSaveStatus === "error" || tokensQuery.isError || advancedInterface ? <button onClick={reloadTokens} disabled={!selectedSceneMap || tokensQuery.isFetching}>
            <RotateCcw size={14} /> Reload tokens
          </button> : null}
          <button onClick={() => selectedToken && selectedSceneMap && deleteToken.mutate({ tokenId: selectedToken.id, sceneMapId: selectedSceneMap.id })} disabled={!selectedToken || deleteToken.isPending}>
            <Trash2 size={14} /> Delete
          </button>
        </div>
        <div className="token-grid">
          <label>
            <span>Жетон</span>
            <select value={selectedTokenId ?? ""} onChange={(event) => {
              if (tokenDirty && !confirmDiscardUnsavedChanges()) return;
              setSelectedTokenId(event.target.value || null);
            }} aria-label="Token">
              <option value="">Без избран жетон</option>
              {localTokens.map((token) => (
                <option key={token.id} value={token.id}>
                  {figureName(token)} · {token.visibility==="gm_only"?"Водещ":token.visibility==="player_visible"?"Видим":"Мъгла"}
                </option>
              ))}
            </select>
          </label>
          <SculpturePicker value={miniature} choose={setMiniature} carving={selectedToken?.carving} />
          <label>
            <span>Име</span>
            {selectedToken?.cast_key && props.selectedCampaignId ? <Cast key={selectedToken.cast_key} campaign={props.selectedCampaignId} display={applyPlayerDisplayResult} actor={selectedToken.cast_key}/> : <input value={tokenName} onChange={(event) => setTokenName(event.target.value)} aria-label="Token name" />}
          </label>
          <label>
            <span>Видимост</span>
            <select
              value={tokenVisibility}
              onChange={(event) => setTokenVisibility(event.target.value as SceneMapToken["visibility"])}
              aria-label="Token visibility"
            >
              <option value="gm_only">Само водещият</option>
              <option value="player_visible">Вижда се от играчите</option>
              <option value="hidden_until_revealed">Скрит до разкриване</option>
            </select>
          </label>
        </div>
        <details className="map-context-details" open={advancedInterface || undefined}>
          <summary>Подробности за избрания жетон</summary>
          <div className="token-grid">
          <label>
            <span>Надпис</span>
            <select
              value={tokenLabelVisibility}
              onChange={(event) => setTokenLabelVisibility(event.target.value as SceneMapToken["label_visibility"])}
              aria-label="Token label visibility"
            >
              <option value="gm_only">Само водещият</option>
              <option value="player_visible">Вижда се от играчите</option>
              <option value="hidden">Скрит</option>
            </select>
          </label>
          <label>
            <span>Форма</span>
            <select value={tokenShape} onChange={(event) => setTokenShape(event.target.value as SceneMapToken["shape"])} aria-label="Token shape">
              <option value="circle">Кръг</option>
              <option value="square">Квадрат</option>
              <option value="marker">Знак</option>
              <option value="portrait">Портрет</option>
            </select>
          </label>
          <label>
            <span>Портрет</span>
            <select
              value={selectedTokenAssetId ?? ""}
              onChange={(event) => setSelectedTokenAssetId(event.target.value || null)}
              aria-label="Token portrait asset"
            >
              <option value="">Без портрет</option>
              {tokenAssets.map((asset) => (
                <option key={asset.id} value={asset.id}>
                  {asset.name} · {asset.visibility}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Персонаж или обект</span>
            <select
              value={selectedTokenEntityId ?? ""}
              onChange={(event) => setSelectedTokenEntityId(event.target.value || null)}
              aria-label="Token entity"
              disabled={!!selectedToken?.carving}
            >
              <option value="">Самостоятелна фигурка</option>
              {tokenEntities.map((entity) => (
                <option key={entity.id} value={entity.id}>
                  {entity.name} · {entity.kind}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span>Ширина</span>
            <input type="number" min={8} max={1000} value={tokenWidth} onChange={(event) => setTokenWidth(Number(event.target.value))} aria-label="Token width" />
          </label>
          <label>
            <span>Височина</span>
            <input type="number" min={8} max={1000} value={tokenHeight} onChange={(event) => setTokenHeight(Number(event.target.value))} aria-label="Token height" />
          </label>
          <label>
            <span>Ъгъл</span>
            <input type="number" value={tokenRotation} onChange={(event) => setTokenRotation(Number(event.target.value))} aria-label="Token rotation" />
          </label>
          <label>
            <span>Цвят</span>
            <input value={tokenColor} onChange={(event) => setTokenColor(event.target.value)} aria-label="Token color" />
          </label>
          <label>
            <span>Контур</span>
            <input value={tokenBorderColor} onChange={(event) => setTokenBorderColor(event.target.value)} aria-label="Token border color" />
          </label>
          <label>
            <span>Плътност</span>
            <input
              type="number"
              min={0}
              max={1}
              step={0.05}
              value={tokenOpacity}
              onChange={(event) => setTokenOpacity(Number(event.target.value))}
              aria-label="Token opacity"
            />
          </label>
        </div>
        </details>
        <div className="token-actions">
          <button onClick={saveSelectedToken} disabled={!selectedToken || patchToken.isPending}>
            {advancedInterface ? "Save token" : "Запази жетона"}
          </button>
          {selectedToken ? (
            <span className="muted">
              {selectedSceneMap?.view_3d
                ? "Влачи от картата или от списъка с фигури."
                : `Center ${Math.round(selectedToken.x)}, ${Math.round(selectedToken.y)} · drag token to move, corner to resize.`}
            </span>
          ) : (
            <span className="muted">Create a token or select one from the map.</span>
          )}
        </div>
      </div>
      </details>
      <details className="map-context-details" open={advancedInterface || undefined}>
      <summary>Мрежа и настройки за екрана</summary>
      <div className="grid-editor">
        <label className="checkbox-row">
          <input type="checkbox" checked={gridEnabled} onChange={(event) => setGridEnabled(event.target.checked)} /> GM grid
        </label>
        <label>
          <span>Size</span>
          <input
            aria-label="Grid size"
            type="number"
            min={4}
            max={500}
            value={gridSize}
            onChange={(event) => setGridSize(clampGridSize(Number(event.target.value)))}
          />
        </label>
        <div className="grid-stepper" aria-label="Grid size controls">
          <button type="button" aria-label="Decrease grid size by 5" onClick={() => adjustGridSize(-5)}>
            <Minus size={14} /> 5
          </button>
          <button type="button" aria-label="Decrease grid size by 1" onClick={() => adjustGridSize(-1)}>
            <Minus size={14} /> 1
          </button>
          <button type="button" aria-label="Increase grid size by 1" onClick={() => adjustGridSize(1)}>
            <Plus size={14} /> 1
          </button>
          <button type="button" aria-label="Increase grid size by 5" onClick={() => adjustGridSize(5)}>
            <Plus size={14} /> 5
          </button>
        </div>
        <label>
          <span>X</span>
          <input aria-label="Grid offset X" type="number" value={gridOffsetX} onChange={(event) => setGridOffsetX(Number(event.target.value))} />
        </label>
        <label>
          <span>Y</span>
          <input aria-label="Grid offset Y" type="number" value={gridOffsetY} onChange={(event) => setGridOffsetY(Number(event.target.value))} />
        </label>
        <div className="grid-nudge" aria-label="Grid nudge 1px">
          <button type="button" aria-label="Nudge grid up 1px" onClick={() => adjustGridOffset(0, -1)}>
            <ArrowUp size={14} />
          </button>
          <button type="button" aria-label="Nudge grid left 1px" onClick={() => adjustGridOffset(-1, 0)}>
            <ArrowLeft size={14} />
          </button>
          <button type="button" aria-label="Nudge grid right 1px" onClick={() => adjustGridOffset(1, 0)}>
            <ArrowRight size={14} />
          </button>
          <button type="button" aria-label="Nudge grid down 1px" onClick={() => adjustGridOffset(0, 1)}>
            <ArrowDown size={14} />
          </button>
        </div>
        <div className="grid-nudge" aria-label="Grid nudge 10px">
          <button type="button" aria-label="Nudge grid up 10px" onClick={() => adjustGridOffset(0, -10)}>
            <ArrowUp size={14} />
          </button>
          <button type="button" aria-label="Nudge grid left 10px" onClick={() => adjustGridOffset(-10, 0)}>
            <ArrowLeft size={14} />
          </button>
          <button type="button" aria-label="Nudge grid right 10px" onClick={() => adjustGridOffset(10, 0)}>
            <ArrowRight size={14} />
          </button>
          <button type="button" aria-label="Nudge grid down 10px" onClick={() => adjustGridOffset(0, 10)}>
            <ArrowDown size={14} />
          </button>
        </div>
        <label>
          <span>Color</span>
          <input aria-label="Grid color" value={gridColor} onChange={(event) => setGridColor(event.target.value)} />
        </label>
        <label>
          <span>Opacity</span>
          <input
            aria-label="Grid opacity"
            type="number"
            min={0}
            max={1}
            step={0.05}
            value={gridOpacity}
            onChange={(event) => setGridOpacity(Number(event.target.value))}
          />
        </label>
        <button onClick={() => selectedMap && saveGrid.mutate({ mapId: selectedMap.id, payload: gridDraft })} disabled={!selectedMap || saveGrid.isPending}>
          {advancedInterface ? "Save grid" : "Запази мрежата"}
        </button>
        <span className="muted" role="status">{gridDraftStatus}</span>
      </div>
      <div className="asset-send">
        <select value={playerFitMode} onChange={(event) => setPlayerFitMode(event.target.value as DisplayFitMode)} aria-label="Map fit mode">
          {fitModes.map((value) => (
            <option key={value} value={value}>
              {value}
            </option>
          ))}
        </select>
        <label className="checkbox-row">
          <input type="checkbox" checked={playerGridVisible} onChange={(event) => setPlayerGridVisible(event.target.checked)} /> Player grid
        </label>
        <button onClick={() => selectedSceneMap && savePlayerSettings.mutate({ sceneMapId: selectedSceneMap.id, payload: playerSettingsDraft })} disabled={!selectedSceneMap || savePlayerSettings.isPending}>
          {advancedInterface ? "Save player" : "Запази настройките за играчите"}
        </button>
        <span className="muted" role="status">{playerSettingsDraftStatus}</span>
      </div>
      </details>
      </> : <div className="map-empty-state"><Map size={36} /><h3>Добавете карта, когато ви е нужна</h3><p>Изберете готова карта или качете своя. {selectedSceneBelongsToCampaign ? "Ще я свържем с избраната сцена." : "Ще създадем сцена за нея в текущата сесия."}</p><p className="muted">Картата остава лична до „Покажи на играчите“.</p></div>}
      {error ? <ErrorLine error={error} /> : null}
    </div>
  );
}

type DisplayConnectionStatus = "unopened" | "connected" | "stale" | "disconnected";

function useDisplayHeartbeat() {
  const [heartbeat, setHeartbeat] = useState<{ displayWindowId: string; sentAt: string; revision: number } | null>(null);
  useEffect(() => {
    function accept(message: ReturnType<typeof parseTransportData>) {
      if (!message || message.type !== "heartbeat") return;
      setHeartbeat({
        displayWindowId: message.displayWindowId,
        sentAt: message.sentAt,
        revision: message.revision
      });
    }

    const channel = typeof BroadcastChannel === "undefined" ? null : new BroadcastChannel(PLAYER_DISPLAY_CHANNEL);
    if (channel) channel.onmessage = (event) => accept(parseTransportData(event.data));
    const onMessage = (event: MessageEvent) => accept(parseWindowMessage(event, window.location.origin));
    window.addEventListener("message", onMessage);
    return () => {
      channel?.close();
      window.removeEventListener("message", onMessage);
    };
  }, []);
  return heartbeat;
}

const resumeKey = "myroll.lastProjection.v1";
type LastProjection = { campaign: string; scene: string; map: string; terrain: string; revision: number };
function lastProjection(): LastProjection | null {
  try {
    return JSON.parse(sessionStorage.getItem(resumeKey) ?? "null");
  } catch {
    return null;
  }
}

export function PlayerDisplayWidget({ advancedInterface = false }: { advancedInterface?: boolean } = {}) {
  const queryClient = useQueryClient();
  const displayQuery = useQuery({
    queryKey: ["player-display"],
    queryFn: api.playerDisplay,
    refetchInterval: 2_000,
    retry: false
  });
  const current = displayQuery.data;
  const [last, setLast] = useState(lastProjection);
  const hidden = current?.mode === "blackout" || current?.mode === "intermission";
  const previous = last && last.revision === current?.revision ? last : null;
  const campaign = previous?.campaign ?? current?.active_campaign_id;
  const scene = previous?.scene ?? current?.active_scene_id;
  const maps = useQuery({
    queryKey: ["scene-maps", campaign, scene],
    queryFn: () => api.sceneMaps(campaign!, scene!),
    enabled: Boolean(hidden && campaign && scene)
  });
  const target = previous ? maps.data?.find(m => m.id === previous.map) : maps.data?.find(m => m.is_active);
  const heartbeat = useDisplayHeartbeat();
  const [now, setNow] = useState(() => Date.now());
  const [opened, setOpened] = useState(false);
  const [playerWindow, setPlayerWindow] = useState<Window | null>(null);
  const [openError, setOpenError] = useState("");
  const previewRef = useRef<HTMLDivElement>(null);
  const [previewWidth, setPreviewWidth] = useState(280);
  const [remote, setRemote] = useState<HTMLDivElement | null>(null);

  useEffect(() => {
    if (advancedInterface || !previewRef.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(entries => setPreviewWidth(entries[0]?.contentRect.width || 280));
    observer.observe(previewRef.current);
    return () => observer.disconnect();
  }, [advancedInterface]);

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1_000);
    return () => window.clearInterval(id);
  }, []);

  const status = useMemo<DisplayConnectionStatus>(() => {
    if (heartbeat) {
      const age = now - Date.parse(heartbeat.sentAt);
      if (age <= 3_000) return "connected";
      return "stale";
    }
    const knownWindowClosed = opened && playerWindow?.closed;
    if (knownWindowClosed) return "disconnected";
    return opened ? "disconnected" : "unopened";
  }, [heartbeat, now, opened, playerWindow]);

  function broadcast(state: PlayerDisplayState) {
    broadcastDisplayChange(state, playerWindow);
  }

  function mutateDisplay(action: () => Promise<PlayerDisplayState>) {
    return {
      mutationFn: action,
      onSuccess: (state: PlayerDisplayState) => {
        queryClient.setQueryData(["player-display"], state);
        broadcast(state);
        void queryClient.invalidateQueries({ queryKey: ["player-display"] });
      }
    };
  }

  async function cover(action: () => Promise<PlayerDisplayState>) {
    const state = await action();
    const id = current?.payload.scene_map_id;
    const layout = (current?.payload.fog as { sight?: { layout?: string } } | undefined)?.sight?.layout;
    const projection = String(current?.payload.terrain ?? (layout ? `2d:${layout}` : "2d"));
    const remembered = current?.mode === "map" && typeof id === "string" && current.active_campaign_id && current.active_scene_id
      ? { map: id, campaign: current.active_campaign_id, scene: current.active_scene_id, terrain: projection }
      : previous;
    if (remembered && current && state.revision === current.revision + 1) {
      const entry = { ...remembered, revision: state.revision };
      setLast(entry);
      try { sessionStorage.setItem(resumeKey, JSON.stringify(entry)); } catch { /* The in-memory shortcut still works. */ }
    }
    return state;
  }
  const blackout = useMutation(mutateDisplay(() => cover(api.playerDisplayBlackout)));
  const intermission = useMutation(mutateDisplay(() => cover(api.playerDisplayIntermission)));
  const resume = useMutation(mutateDisplay(() => api.playerDisplayShowMap(target!.id, previous?.terrain)));
  const sceneTitle = useMutation(mutateDisplay(() => api.playerDisplayShowSceneTitle()));
  const identify = useMutation(mutateDisplay(api.playerDisplayIdentify));

  function openPlayer() {
    setOpenError("");
    const url = new URL("/player", window.location.href);
    const openedWindow = window.open(url.toString(), "myroll-player-display");
    if (openedWindow) {
      setOpened(true);
      setPlayerWindow(openedWindow);
      openedWindow.focus();
      if (displayQuery.data) broadcast(displayQuery.data);
    } else setOpenError("Браузърът блокира новия прозорец. Разреши изскачащите прозорци за Myroll и опитай пак.");
  }

  const error = resume.error ?? blackout.error ?? intermission.error ?? sceneTitle.error ?? identify.error ?? displayQuery.error;
  const heartbeatAge = heartbeat ? Math.max(0, Math.round((now - Date.parse(heartbeat.sentAt)) / 1000)) : null;
  const busy = resume.isPending || blackout.isPending || intermission.isPending || sceneTitle.isPending || identify.isPending;
  const showAgain = hidden && target ? <button disabled={busy} onClick={() => resume.mutate()} title={word(target.map.name)}><Eye size={14} />Покажи картата</button> : null;

  if (!advancedInterface) {
    const display = displayQuery.data;
    const modeLabels: Record<string, string> = { blackout: "Скрит екран", intermission: "Пауза", scene_title: "Заглавие на сцена", image: "Изображение", map: "Карта", text: "Текст", party: "Персонажи", initiative: "Инициатива" };
    return <div className="stack">
      <div className="flow-display-state"><strong>{modeLabels[display?.mode ?? ""] ?? "Свързване…"}</strong><small>{status === "connected" ? "Свързан екран" : status === "stale" ? "Връзката се бави" : "Няма свързан екран"}</small></div>
      <div ref={previewRef} className="flow-player-preview" aria-label="Преглед на публичния екран">
        {display ? <div className="flow-player-preview-stage" style={{ transform: `scale(${previewWidth / 1280})` }}><PlayerDisplaySurface remote={remote} state={display} now={now} reconnecting={displayQuery.isError} /></div> : <p>Зареждане…</p>}
      </div>
      <div className="projection-host" ref={setRemote} />
      {showAgain && target && <small>{word(target.map.name)}</small>}
      {display?.mode === "map" && !!display.payload.terrain
        ? <small>Влачи за завъртане · Shift за местене · Скрол за мащаб</small>
        : display?.mode !== "blackout" && display?.mode !== "intermission" && display?.title ? <small>{display.mode === "map" ? word(display.title) : display.title}</small> : null}
      <div className="flow-actions flow-display-actions"><button aria-label="Отвори екрана" onClick={openPlayer}><ExternalLink size={14} />Отвори</button>{display?.mode === "blackout" && showAgain ? showAgain : <button disabled={busy || !display || display.mode === "blackout"} onClick={() => blackout.mutate()}><EyeOff size={14} />Скрий</button>}{display?.mode === "intermission" && showAgain ? showAgain : <button disabled={busy || !display} onClick={() => intermission.mutate()}>Пауза</button>}</div>
      <details><summary>Още за екрана</summary><button disabled={busy || !display} onClick={() => identify.mutate()}>Разпознай екрана</button></details>
      {openError ? <p role="alert">{openError}</p> : null}
      {error ? <ErrorLine error={error} /> : null}
    </div>;
  }

  return (
    <div className="stack">
      <div className="status-grid">
        <InfoRow label="Mode" value={displayQuery.data?.mode ?? "unknown"} />
        <InfoRow label="Title" value={displayQuery.data?.title ?? "None"} />
        <InfoRow label="Status" value={status} />
        <InfoRow label="Heartbeat" value={heartbeatAge === null ? "None" : `${heartbeatAge}s ago`} />
      </div>
      <div className="button-grid">
        <button onClick={openPlayer}>
          <ExternalLink size={14} /> Open / Reconnect
        </button>
        <button onClick={() => identify.mutate()} disabled={!displayQuery.data}>
          <Radio size={14} /> Identify
        </button>
        {showAgain}
        <button disabled={busy || hidden} onClick={() => blackout.mutate()}>Blackout</button>
        <button onClick={() => intermission.mutate()}>Intermission</button>
        <button className="wide-button" onClick={() => sceneTitle.mutate()}>
          Show active scene
        </button>
      </div>
      {error ? <ErrorLine error={error} /> : null}
    </div>
  );
}

function PlaceholderWidget({ kind }: { kind: string }) {
  const Icon = kind === "notes" ? FileText : kind === "party_tracker" ? Users : kind === "combat_tracker" ? Swords : kind === "dice_roller" ? Dices : Map;
  return (
    <div className="placeholder">
      <Icon size={26} />
      <strong>Not wired yet</strong>
      <span>{placeholderCopy[kind] ?? "Future widget placeholder."}</span>
    </div>
  );
}

function EntityList<T extends { id: string }>({
  items,
  activeId,
  selectedId,
  label,
  onSelect
}: {
  items: T[];
  activeId?: string | null;
  selectedId?: string | null;
  label: (item: T) => string;
  onSelect: (item: T) => void;
}) {
  if (items.length === 0) return <EmptyText text="Nothing here yet." />;
  return (
    <div className="entity-list">
      {items.map((item) => (
        <button
          key={item.id}
          className={item.id === activeId ? "entity active" : item.id === selectedId ? "entity selected" : "entity"}
          onClick={() => onSelect(item)}
        >
          <span>{label(item)}</span>
          {item.id === activeId ? <Activity size={14} /> : null}
        </button>
      ))}
    </div>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="info-row">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function EmptyText({ text }: { text: string }) {
  return <p className="muted-block">{text}</p>;
}

function ErrorLine({ error }: { error: unknown }) {
  return (
    <div className="error-line">
      <AlertTriangle size={14} />
      {errorMessage(error)}
    </div>
  );
}

function fallbackWidgets(): WorkspaceWidget[] {
  const now = new Date().toISOString();
  return [
    {
      id: "fallback-status",
      scope_type: "global",
      scope_id: null,
      kind: "backend_status",
      title: "Backend Status",
      x: 24,
      y: 72,
      width: 340,
      height: 230,
      z_index: 1,
      locked: false,
      minimized: false,
      config: {},
      created_at: now,
      updated_at: now
    }
  ];
}
