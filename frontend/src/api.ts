import type {
  ApiErrorEnvelope,
  AdventureSectionBlockType,
  AdventureSectionDetail,
  AdventureSectionReviewStatus,
  AdventureSectionSearchResponse,
  AdventureSectionSummary,
  AdventureDependenciesResponse,
  AdventureDependencyCard,
  AdventureDependencyGenerateResponse,
  AdventureProgressResponse,
  AdventureSpineArtifact,
  AdventureSpineGenerateResponse,
  AdventureSpineResponse,
  AdventureSource,
  AdventureSourceDetail,
  AdventureSourceLifecycle,
  AdventureSourcesResponse,
  Asset,
  AssetBatchUploadResponse,
  AssetKind,
  AssetVisibility,
  BundledAssetPack,
  BundledMap,
  BundledMapCreateResult,
  Campaign,
  CampaignMemoryEntry,
  CampaignMemoryEntriesResponse,
  CombatantDeleteResult,
  CombatantDisposition,
  CombatantRecord,
  CombatEncounter,
  CombatEncounterStatus,
  CombatEncountersResponse,
  CustomFieldDefinition,
  CustomFieldsResponse,
  DisplayFitMode,
  EntitiesResponse,
  CharacterSheet,
  Carving, SheetPreview,
  CharacterSheetRecord,
  EntityRecord,
  EntityAlias,
  FogMask,
  FogOperation,
  FogOperationResult,
  Health,
  MapRecord,
  Meta,
  BuildBranchResult,
  PlayerSafeRecapResult,
  BuildRecapResult,
  LlmContextPackage,
  LlmProviderProfile,
  LlmProviderOptions,
  LlmParameterCapabilities,
  LlmParameterDefinition,
  CodexDeviceAuth,
  CodexDeviceAuthPoll,
  LlmProviderProfilesResponse,
  LlmRun,
  MemoryCandidate,
  MemoryCandidatesResponse,
  Note,
  NotesResponse,
  PlayerDisplayState,
  PrepContextPacketDetail,
  PrepContextPacketSummary,
  PrepMergedContextPacketDetail,
  PrepMergedContextPacketSummary,
  PrepMergedContextSelection,
  PrepDraftBlock,
  PrepDraftGenerateResponse,
  PrepDraftLatest,
  PrepDraftPacket,
  SessionPrepDraftBlock,
  SessionPrepDraftGenerateResponse,
  SessionPrepDraftLatest,
  SessionPrepDraftPacket,
  SavedSessionPrepBlock,
  SavedSessionPrepBlocksResponse,
  PublicSnippet,
  PublicSnippetsResponse,
  PublicSafetyWarningScanResult,
  SavedPrepBlock,
  SavedPrepBlocksResponse,
  PartyTrackerConfig,
  PlanningMarker,
  PlanningMarkersResponse,
  ProposalOption,
  ProposalSetDetail,
  ProposalSetsResponse,
  CaseItem,
  SceneMapToken,
  RuntimeState,
  Scene,
  SceneContext,
  SceneEntityRole,
  SceneStagedDisplayMode,
  SceneMap,
  Session,
  SessionRecap,
  SessionRecapsResponse,
  SessionTranscriptEvent,
  StorageArtifact,
  StorageStatus,
  TranscriptEventsResponse,
  RecallResult,
  TokenDeleteResult,
  TokenMutationResult,
  TokensResponse,
  Landing,
  TerrainResult,
  WidgetPatch,
  WorkspaceWidget,
  WorkspaceWidgetsResponse
} from "./types";

const rawBase = import.meta.env.VITE_API_BASE_URL ?? "";
const API_BASE = rawBase.endsWith("/") ? rawBase.slice(0, -1) : rawBase;

export class ApiError extends Error {
  code: string;
  status: number;
  details?: Array<Record<string, unknown>>;

  constructor(status: number, code: string, message: string, details?: Array<Record<string, unknown>>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: isFormData
        ? init?.headers
        : {
            "Content-Type": "application/json",
            ...(init?.headers ?? {})
          }
    });
  } catch (error) {
    throw new ApiError(0, "backend_unavailable", "Backend unavailable");
  }

  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const envelope = data as ApiErrorEnvelope | null;
    if (envelope?.error) {
      throw new ApiError(response.status, envelope.error.code, envelope.error.message, envelope.error.details);
    }
    throw new ApiError(response.status, "http_error", response.statusText || "Request failed");
  }
  return data as T;
}

export const api = {
  health: () => request<Health>("/health"),
  meta: () => request<Meta>("/api/meta"),
  storageStatus: () => request<StorageStatus>("/api/storage/status"),
  createStorageBackup: () => request<StorageArtifact>("/api/storage/backup", { method: "POST" }),
  createStorageExport: (payload?: { include_llm_history?: boolean }) =>
    request<StorageArtifact>(`/api/storage/export${payload?.include_llm_history ? "?include_llm_history=true" : ""}`, { method: "POST" }),
  runtime: () => request<RuntimeState>("/api/runtime"),
  campaigns: () => request<Campaign[]>("/api/campaigns"),
  createCampaign: (payload: { name: string; description?: string }) =>
    request<Campaign>("/api/campaigns", { method: "POST", body: JSON.stringify(payload) }),
  assets: (campaignId: string) => request<Asset[]>(`/api/campaigns/${campaignId}/assets`),
  setAssetVisibility: (assetId: string, visibility: "private" | "public_displayable") =>
    request<Asset>(`/api/assets/${assetId}/visibility`, { method: "PATCH", body: JSON.stringify({ visibility }) }),
  notes: (campaignId: string) => request<NotesResponse>(`/api/campaigns/${campaignId}/notes`),
  createNote: (
    campaignId: string,
    payload: { title: string; private_body?: string; tags?: string[]; session_id?: string | null; scene_id?: string | null; asset_id?: string | null; recall_status?: "private_prep" | "scoped_recall_eligible" | "archived" }
  ) =>
    request<Note>(`/api/campaigns/${campaignId}/notes`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  note: (noteId: string) => request<Note>(`/api/notes/${noteId}`),
  patchNote: (
    noteId: string,
    payload: Partial<Pick<Note, "title" | "private_body" | "tags" | "session_id" | "scene_id" | "asset_id" | "recall_status">>
  ) =>
    request<Note>(`/api/notes/${noteId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  importNoteUpload: (
    campaignId: string,
    payload: {
      file: File;
      title?: string;
      tags?: string;
      session_id?: string | null;
      scene_id?: string | null;
      asset_id?: string | null;
    }
  ) => {
    const body = new FormData();
    body.append("file", payload.file);
    if (payload.title) body.append("title", payload.title);
    if (payload.tags) body.append("tags", payload.tags);
    if (payload.session_id) body.append("session_id", payload.session_id);
    if (payload.scene_id) body.append("scene_id", payload.scene_id);
    if (payload.asset_id) body.append("asset_id", payload.asset_id);
    return request<Note>(`/api/campaigns/${campaignId}/notes/import-upload`, { method: "POST", body });
  },
  adventureSources: (campaignId: string) => request<AdventureSourcesResponse>(`/api/campaigns/${campaignId}/adventure-sources`),
  importAdventureSourceUpload: (
    campaignId: string,
    payload: { file: File; title?: string; license_name?: string; license_url?: string; attribution_text?: string }
  ) => {
    const body = new FormData();
    body.append("file", payload.file);
    if (payload.title) body.append("title", payload.title);
    if (payload.license_name) body.append("license_name", payload.license_name);
    if (payload.license_url) body.append("license_url", payload.license_url);
    if (payload.attribution_text) body.append("attribution_text", payload.attribution_text);
    return request<AdventureSourceDetail>(`/api/campaigns/${campaignId}/adventure-sources/import-upload`, { method: "POST", body });
  },
  adventureSource: (campaignId: string, sourceId: string) =>
    request<AdventureSourceDetail>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}`),
  patchAdventureSource: (
    campaignId: string,
    sourceId: string,
    payload: Partial<Pick<AdventureSource, "title" | "license_name" | "license_url" | "attribution_text">> & {
      lifecycle_status?: AdventureSourceLifecycle;
      audit_reason?: string | null;
    }
  ) =>
    request<AdventureSource>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  deleteAdventureSource: (campaignId: string, sourceId: string) =>
    request<void>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}`, { method: "DELETE" }),
  searchAdventureSections: (campaignId: string, sourceId: string, query: string) =>
    request<AdventureSectionSearchResponse>(
      `/api/campaigns/${campaignId}/adventure-sources/${sourceId}/sections/search?q=${encodeURIComponent(query)}`
    ),
  adventureSection: (campaignId: string, sectionId: string) =>
    request<AdventureSectionDetail>(`/api/campaigns/${campaignId}/adventure-sections/${sectionId}`),
  patchAdventureSection: (
    campaignId: string,
    sectionId: string,
    payload: { review_status?: AdventureSectionReviewStatus; block_type?: AdventureSectionBlockType; audit_reason?: string | null }
  ) =>
    request<AdventureSectionSummary>(`/api/campaigns/${campaignId}/adventure-sections/${sectionId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  adventureSpine: (campaignId: string, sourceId: string, providerProfileId?: string | null) => {
    const query = providerProfileId ? `?provider_profile_id=${encodeURIComponent(providerProfileId)}` : "";
    return request<AdventureSpineResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/spine${query}`);
  },
  generateAdventureSpineSectionSummaries: (
    campaignId: string,
    sourceId: string,
    payload: { provider_profile_id: string; section_ids?: string[]; confirm_provider_send?: boolean }
  ) =>
    request<AdventureSpineGenerateResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/spine/section-summaries`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  generateAdventureSpineRollupGroups: (
    campaignId: string,
    sourceId: string,
    payload: { provider_profile_id: string; scope_keys?: string[]; confirm_provider_send?: boolean }
  ) =>
    request<AdventureSpineGenerateResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/spine/rollup-groups`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  generateAdventureSpineRollupParts: (
    campaignId: string,
    sourceId: string,
    payload: { provider_profile_id: string; scope_keys?: string[]; confirm_provider_send?: boolean }
  ) =>
    request<AdventureSpineGenerateResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/spine/rollup-parts`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  generateAdventureSpineModuleSpine: (
    campaignId: string,
    sourceId: string,
    payload: { provider_profile_id: string; scope_keys?: string[]; confirm_provider_send?: boolean }
  ) =>
    request<AdventureSpineGenerateResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/spine/module-spine`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchAdventureSpineArtifact: (
    campaignId: string,
    artifactId: string,
    payload: { review_status?: AdventureSpineArtifact["review_status"]; audit_reason?: string | null }
  ) =>
    request<AdventureSpineArtifact>(`/api/campaigns/${campaignId}/adventure-spine-artifacts/${artifactId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  adventureDependencies: (campaignId: string, sourceId: string, providerProfileId?: string | null) => {
    const query = providerProfileId ? `?provider_profile_id=${encodeURIComponent(providerProfileId)}` : "";
    return request<AdventureDependenciesResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/dependencies${query}`);
  },
  generateAdventureDependencySuggestions: (
    campaignId: string,
    sourceId: string,
    payload: { provider_profile_id: string; scope_keys?: string[]; confirm_provider_send?: boolean }
  ) =>
    request<AdventureDependencyGenerateResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/dependencies/suggestions`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchAdventureDependencyCard: (
    campaignId: string,
    cardId: string,
    payload: { review_status?: AdventureDependencyCard["review_status"]; intent?: AdventureDependencyCard["intent"]; audit_reason?: string | null }
  ) =>
    request<AdventureDependencyCard>(`/api/campaigns/${campaignId}/adventure-dependency-cards/${cardId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  adventureProgress: (campaignId: string, sourceId: string) =>
    request<AdventureProgressResponse>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/progress`),
  patchAdventureProgress: (
    campaignId: string,
    sectionId: string,
    payload: {
      stage?: "unreached" | "reached" | "current" | "cleared" | "skipped";
      modified?: boolean | null;
      blocked?: boolean | null;
      progress_needs_review?: boolean | null;
      clear_flags?: boolean;
      expected_version?: number;
      audit_reason?: string | null;
    }
  ) =>
    request<AdventureProgressResponse["overlays"][number]>(`/api/campaigns/${campaignId}/adventure-sections/${sectionId}/progress`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  upsertAdventureProgressPin: (
    campaignId: string,
    sectionId: string,
    payload: { pin_type: "pinned_next" | "manually_relevant"; reason?: string | null }
  ) =>
    request<AdventureProgressResponse["pins"][number]>(`/api/campaigns/${campaignId}/adventure-sections/${sectionId}/pins`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  deleteAdventureProgressPin: (campaignId: string, sectionId: string, pinType: "pinned_next" | "manually_relevant") =>
    request<void>(`/api/campaigns/${campaignId}/adventure-sections/${sectionId}/pins/${pinType}`, { method: "DELETE" }),
  createPrepContextPacketPreview: (campaignId: string, sourceId: string) =>
    request<PrepContextPacketDetail>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/prep-context-packets/preview`, {
      method: "POST"
    }),
  latestPrepContextPacket: (campaignId: string, sourceId: string) =>
    request<PrepContextPacketSummary>(`/api/campaigns/${campaignId}/adventure-sources/${sourceId}/prep-context-packets/latest`),
  prepContextPacket: (campaignId: string, packetId: string, includeDiscarded = false) =>
    request<PrepContextPacketDetail>(
      `/api/campaigns/${campaignId}/prep-context-packets/${packetId}${includeDiscarded ? "?include_discarded=true" : ""}`
    ),
  discardPrepContextPacket: (campaignId: string, packetId: string) =>
    request<PrepContextPacketSummary>(`/api/campaigns/${campaignId}/prep-context-packets/${packetId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "discarded" })
    }),
  createPrepMergedContextPacketPreview: (campaignId: string, payload: PrepMergedContextSelection) =>
    request<PrepMergedContextPacketDetail>(`/api/campaigns/${campaignId}/prep-merged-context-packets/preview`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  latestMatchingPrepMergedContextPacket: (campaignId: string, payload: PrepMergedContextSelection) =>
    request<PrepMergedContextPacketSummary>(`/api/campaigns/${campaignId}/prep-merged-context-packets/latest-match`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  latestPrepMergedContextPacket: (
    campaignId: string,
    sourceId: string,
    scopeKind: "campaign" | "session" | "scene",
    sessionId?: string | null,
    sceneId?: string | null
  ) => {
    const params = new URLSearchParams({ scope_kind: scopeKind });
    if (sessionId) params.set("session_id", sessionId);
    if (sceneId) params.set("scene_id", sceneId);
    return request<PrepMergedContextPacketSummary>(
      `/api/campaigns/${campaignId}/adventure-sources/${sourceId}/prep-merged-context-packets/latest?${params.toString()}`
    );
  },
  prepMergedContextPacket: (campaignId: string, packetId: string, includeDiscarded = false) =>
    request<PrepMergedContextPacketDetail>(
      `/api/campaigns/${campaignId}/prep-merged-context-packets/${packetId}${includeDiscarded ? "?include_discarded=true" : ""}`
    ),
  discardPrepMergedContextPacket: (campaignId: string, packetId: string) =>
    request<PrepMergedContextPacketSummary>(`/api/campaigns/${campaignId}/prep-merged-context-packets/${packetId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "discarded" })
    }),
  generatePrepDraftBlocks: (campaignId: string, packetId: string, payload: { provider_profile_id: string; confirm_provider_send?: boolean }) =>
    request<PrepDraftGenerateResponse>(`/api/campaigns/${campaignId}/prep-context-packets/${packetId}/prep-drafts/generate`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  latestPrepDraft: (campaignId: string, packetId: string) =>
    request<PrepDraftLatest>(`/api/campaigns/${campaignId}/prep-context-packets/${packetId}/prep-drafts/latest`),
  prepDraft: (campaignId: string, draftId: string, includeDiscarded = false) =>
    request<PrepDraftPacket>(`/api/campaigns/${campaignId}/prep-drafts/${draftId}${includeDiscarded ? "?include_discarded=true" : ""}`),
  discardPrepDraft: (campaignId: string, draftId: string) =>
    request<PrepDraftPacket>(`/api/campaigns/${campaignId}/prep-drafts/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "discarded" })
    }),
  patchPrepDraftBlock: (campaignId: string, blockId: string, payload: { title?: string; body_markdown?: string; status?: "dismissed"; audit_reason?: string | null }) =>
    request<PrepDraftBlock>(`/api/campaigns/${campaignId}/prep-draft-blocks/${blockId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  savePrepDraftBlocks: (
    campaignId: string,
    draftId: string,
    payload: { blocks: Array<{ block_id: string; edit_version: number; content_hash: string }> }
  ) =>
    request<SavedPrepBlocksResponse>(`/api/campaigns/${campaignId}/prep-drafts/${draftId}/saved-prep-blocks`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  savedPrepBlocks: (campaignId: string, sourceId: string, includeArchived = false) =>
    request<SavedPrepBlocksResponse>(
      `/api/campaigns/${campaignId}/adventure-sources/${sourceId}/saved-prep-blocks${includeArchived ? "?include_archived=true" : ""}`
    ),
  savedPrepBlock: (campaignId: string, savedBlockId: string) =>
    request<SavedPrepBlock>(`/api/campaigns/${campaignId}/saved-prep-blocks/${savedBlockId}`),
  archiveSavedPrepBlock: (campaignId: string, savedBlockId: string) =>
    request<SavedPrepBlock>(`/api/campaigns/${campaignId}/saved-prep-blocks/${savedBlockId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "archived" })
    }),
  generateSessionPrepDraftBlocks: (campaignId: string, mergedPacketId: string, payload: { provider_profile_id: string; confirm_provider_send?: boolean }) =>
    request<SessionPrepDraftGenerateResponse>(`/api/campaigns/${campaignId}/prep-merged-context-packets/${mergedPacketId}/session-prep-drafts/generate`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  latestSessionPrepDraft: (campaignId: string, mergedPacketId: string) =>
    request<SessionPrepDraftLatest>(`/api/campaigns/${campaignId}/prep-merged-context-packets/${mergedPacketId}/session-prep-drafts/latest`),
  sessionPrepDraft: (campaignId: string, draftId: string, includeDiscarded = false) =>
    request<SessionPrepDraftPacket>(`/api/campaigns/${campaignId}/session-prep-drafts/${draftId}${includeDiscarded ? "?include_discarded=true" : ""}`),
  discardSessionPrepDraft: (campaignId: string, draftId: string) =>
    request<SessionPrepDraftPacket>(`/api/campaigns/${campaignId}/session-prep-drafts/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "discarded" })
    }),
  patchSessionPrepDraftBlock: (campaignId: string, blockId: string, payload: { title?: string; body_markdown?: string; status?: "dismissed"; audit_reason?: string | null }) =>
    request<SessionPrepDraftBlock>(`/api/campaigns/${campaignId}/session-prep-draft-blocks/${blockId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  saveSessionPrepDraftBlocks: (
    campaignId: string,
    draftId: string,
    payload: { blocks: Array<{ block_id: string; edit_version: number; content_hash: string }> }
  ) =>
    request<SavedSessionPrepBlocksResponse>(`/api/campaigns/${campaignId}/session-prep-drafts/${draftId}/saved-session-prep-blocks`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  savedSessionPrepBlocks: (campaignId: string, sourceId: string, includeArchived = false) =>
    request<SavedSessionPrepBlocksResponse>(
      `/api/campaigns/${campaignId}/adventure-sources/${sourceId}/saved-session-prep-blocks${includeArchived ? "?include_archived=true" : ""}`
    ),
  savedSessionPrepBlock: (campaignId: string, savedBlockId: string) =>
    request<SavedSessionPrepBlock>(`/api/campaigns/${campaignId}/saved-session-prep-blocks/${savedBlockId}`),
  archiveSavedSessionPrepBlock: (campaignId: string, savedBlockId: string) =>
    request<SavedSessionPrepBlock>(`/api/campaigns/${campaignId}/saved-session-prep-blocks/${savedBlockId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "archived" })
    }),
  publicSnippets: (campaignId: string) => request<PublicSnippetsResponse>(`/api/campaigns/${campaignId}/public-snippets`),
  createPublicSnippet: (
    campaignId: string,
    payload: {
      note_id?: string | null;
      title?: string | null;
      body: string;
      format?: "markdown";
      creation_source?: "manual" | "llm_scribe";
      source_llm_run_id?: string | null;
      source_draft_hash?: string | null;
      warning_content_hash?: string | null;
      warning_ack_content_hash?: string | null;
    }
  ) =>
    request<PublicSnippet>(`/api/campaigns/${campaignId}/public-snippets`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchPublicSnippet: (
    snippetId: string,
    payload: Partial<Pick<PublicSnippet, "title" | "body" | "format">> & {
      warning_content_hash?: string | null;
      warning_ack_content_hash?: string | null;
    }
  ) =>
    request<PublicSnippet>(`/api/public-snippets/${snippetId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  transcriptEvents: (campaignId: string, sessionId?: string | null) =>
    request<TranscriptEventsResponse>(`/api/campaigns/${campaignId}/scribe/transcript-events${sessionId ? `?session_id=${sessionId}` : ""}`),
  createTranscriptEvent: (
    campaignId: string,
    payload: { session_id: string; scene_id?: string | null; body: string; source?: string }
  ) =>
    request<SessionTranscriptEvent>(`/api/campaigns/${campaignId}/scribe/transcript-events`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  correctTranscriptEvent: (eventId: string, payload: { body: string }) =>
    request<SessionTranscriptEvent>(`/api/scribe/transcript-events/${eventId}/correct`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  llmProviderProfiles: () => request<LlmProviderProfilesResponse>("/api/llm/provider-profiles"),
  llmProviderOptions: () => request<LlmProviderOptions>("/api/llm/options"),
  llmParameters: (payload: {
    vendor: LlmProviderProfile["vendor"]; transport: NonNullable<LlmProviderProfile["transport"]>;
    base_url: string; model_id: string; key_source: { type: "none" | "env"; ref?: string | null };
    parameter_capabilities?: Record<string, LlmParameterDefinition>;
  }) => request<LlmParameterCapabilities>("/api/llm/parameters", { method: "POST", body: JSON.stringify(payload) }),
  beginCodexDeviceAuth: () => request<CodexDeviceAuth>("/api/llm/codex/device-auth", { method: "POST" }),
  pollCodexDeviceAuth: (attemptId: string) => request<CodexDeviceAuthPoll>(`/api/llm/codex/device-auth/${encodeURIComponent(attemptId)}/poll`, { method: "POST" }),
  bindSessionAiProvider: (sessionId: string, providerProfileId: string, expectedProfileUpdatedAt?: string) => request<Session>(`/api/sessions/${sessionId}/ai-provider`, {
    method: "POST",
    body: JSON.stringify({ provider_profile_id: providerProfileId, ...(expectedProfileUpdatedAt ? { expected_profile_updated_at: expectedProfileUpdatedAt } : {}) })
  }),
  createLlmProviderProfile: (payload: {
    label: string;
    vendor: LlmProviderProfile["vendor"];
    transport?: LlmProviderProfile["transport"];
    generation_params?: Record<string, unknown>;
    parameter_capabilities?: Record<string, LlmParameterDefinition>;
    base_url: string;
    model_id: string;
    key_source: { type: "none" | "env"; ref?: string | null };
  }) =>
    request<LlmProviderProfile>("/api/llm/provider-profiles", {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchLlmProviderProfile: (
    profileId: string,
    payload: Partial<Pick<LlmProviderProfile, "label" | "vendor" | "transport" | "base_url" | "model_id" | "generation_params" | "parameter_capabilities">> & {
      key_source?: { type: "none" | "env"; ref?: string | null };
    }
  ) =>
    request<LlmProviderProfile>(`/api/llm/provider-profiles/${profileId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  testLlmProviderProfile: (profileId: string) =>
    request<{ profile: LlmProviderProfile; ok: boolean; conformance_level: string; message: string; metadata: Record<string, unknown> }>(
      `/api/llm/provider-profiles/${profileId}/test`,
      { method: "POST" }
    ),
  createContextPreview: (
    campaignId: string,
    payload: {
      session_id?: string | null;
      scene_id?: string | null;
      task_kind?: string;
      scope_kind?: "campaign" | "session" | "scene";
      visibility_mode?: "gm_private" | "public_safe";
      gm_instruction?: string;
      include_unshown_public_snippets?: boolean;
      excluded_source_refs?: string[];
    }
  ) =>
    request<LlmContextPackage>(`/api/campaigns/${campaignId}/llm/context-preview`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  reviewContextPackage: (packageId: string) =>
    request<LlmContextPackage>(`/api/llm/context-packages/${packageId}/review`, { method: "POST" }),
  buildSessionRecap: (
    campaignId: string,
    payload: { session_id: string; provider_profile_id: string; context_package_id: string; verify?: boolean }
  ) =>
    request<BuildRecapResult>(`/api/campaigns/${campaignId}/llm/session-recap/build`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  buildBranchDirections: (campaignId: string, payload: { provider_profile_id: string; context_package_id: string }) =>
    request<BuildBranchResult>(`/api/campaigns/${campaignId}/llm/branch-directions/build`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  buildPlayerSafeRecap: (
    campaignId: string,
    payload: { session_id: string; provider_profile_id: string; context_package_id: string }
  ) =>
    request<PlayerSafeRecapResult>(`/api/campaigns/${campaignId}/llm/player-safe-recap/build`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  scanPublicSafetyWarnings: (campaignId: string, payload: { title?: string | null; body_markdown: string }) =>
    request<PublicSafetyWarningScanResult>(`/api/campaigns/${campaignId}/scribe/public-safety-warnings`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  proposalSets: (campaignId: string) => request<ProposalSetsResponse>(`/api/campaigns/${campaignId}/proposal-sets`),
  proposalSet: (proposalSetId: string) => request<ProposalSetDetail>(`/api/proposal-sets/${proposalSetId}`),
  selectProposalOption: (optionId: string) =>
    request<ProposalOption>(`/api/proposal-options/${optionId}/select`, { method: "POST" }),
  rejectProposalOption: (optionId: string) =>
    request<ProposalOption>(`/api/proposal-options/${optionId}/reject`, { method: "POST" }),
  saveProposalOptionForLater: (optionId: string) =>
    request<ProposalOption>(`/api/proposal-options/${optionId}/save-for-later`, { method: "POST" }),
  createPlanningMarkerFromOption: (
    optionId: string,
    payload: {
      title: string;
      marker_text: string;
      scope_kind?: "campaign" | "session" | "scene" | null;
      session_id?: string | null;
      scene_id?: string | null;
      expires_at?: string | null;
      confirm_warnings?: boolean;
    }
  ) =>
    request<PlanningMarker>(`/api/proposal-options/${optionId}/create-planning-marker`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  planningMarkers: (campaignId: string) => request<PlanningMarkersResponse>(`/api/campaigns/${campaignId}/planning-markers`),
  patchPlanningMarker: (
    markerId: string,
    payload: Partial<Pick<PlanningMarker, "title" | "marker_text" | "expires_at">> & { confirm_warnings?: boolean }
  ) =>
    request<PlanningMarker>(`/api/planning-markers/${markerId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  expirePlanningMarker: (markerId: string) =>
    request<PlanningMarker>(`/api/planning-markers/${markerId}/expire`, { method: "POST" }),
  discardPlanningMarker: (markerId: string) =>
    request<PlanningMarker>(`/api/planning-markers/${markerId}/discard`, { method: "POST" }),
  saveSessionRecap: (
    campaignId: string,
    payload: { session_id: string; title: string; body_markdown: string; source_llm_run_id?: string | null; evidence_refs?: Array<Record<string, unknown>> }
  ) =>
    request<SessionRecap>(`/api/campaigns/${campaignId}/scribe/session-recaps`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  sessionRecaps: (campaignId: string, sessionId?: string | null) =>
    request<SessionRecapsResponse>(`/api/campaigns/${campaignId}/scribe/session-recaps${sessionId ? `?session_id=${sessionId}` : ""}`),
  patchSessionRecapPublicSafety: (
    recapId: string,
    payload: {
      campaign_id?: string | null;
      public_safe: boolean;
      sensitivity_reason?: string | null;
      warning_content_hash?: string | null;
      warning_ack_content_hash?: string | null;
    }
  ) =>
    request<SessionRecap>(`/api/scribe/session-recaps/${recapId}/public-safety`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  memoryEntries: (campaignId: string, sessionId?: string | null) =>
    request<CampaignMemoryEntriesResponse>(`/api/campaigns/${campaignId}/scribe/memory-entries${sessionId ? `?session_id=${sessionId}` : ""}`),
  patchMemoryEntryPublicSafety: (
    entryId: string,
    payload: {
      campaign_id?: string | null;
      public_safe: boolean;
      sensitivity_reason?: string | null;
      warning_content_hash?: string | null;
      warning_ack_content_hash?: string | null;
    }
  ) =>
    request<CampaignMemoryEntry>(`/api/scribe/memory-entries/${entryId}/public-safety`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  memoryCandidates: (campaignId: string) => request<MemoryCandidatesResponse>(`/api/campaigns/${campaignId}/scribe/memory-candidates`),
  editMemoryCandidate: (candidateId: string, payload: Partial<Pick<MemoryCandidate, "title" | "body">>) =>
    request<MemoryCandidate>(`/api/scribe/memory-candidates/${candidateId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  acceptMemoryCandidate: (candidateId: string, payload?: { confirm_linked_marker_canonization?: boolean }) =>
    request<CampaignMemoryEntry>(`/api/scribe/memory-candidates/${candidateId}/accept`, {
      method: "POST",
      body: payload ? JSON.stringify(payload) : undefined
    }),
  rejectMemoryCandidate: (candidateId: string) =>
    request<MemoryCandidate>(`/api/scribe/memory-candidates/${candidateId}/reject`, { method: "POST" }),
  entityAliases: (campaignId: string) => request<EntityAlias[]>(`/api/campaigns/${campaignId}/scribe/aliases`),
  createEntityAlias: (campaignId: string, payload: { alias_text: string; entity_id?: string | null; language?: string | null }) =>
    request<EntityAlias>(`/api/campaigns/${campaignId}/scribe/aliases`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  recall: (campaignId: string, payload: { query: string; include_draft?: boolean; mode?: string; limit?: number; trace_visibility?: string }) =>
    request<RecallResult>(`/api/campaigns/${campaignId}/scribe/recall`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  characterSheet: (campaign:string,id:string) => request<CharacterSheetRecord>(`/api/campaigns/${campaign}/character-sheets/${id}`),
  characterPortrait: (id:string) => `${API_BASE}/api/assets/${id}/blob`,
  readCharacterSheet: (campaign:string, body:FormData,signal:AbortSignal) =>
    request<SheetPreview>(`/api/campaigns/${campaign}/character-sheets/preview`, {method:"POST",body,signal}),
  saveCharacterSheet: (campaign:string, sheet:CharacterSheet, id?:string, version?:string, figure?:Carving) =>
    request<CharacterSheetRecord & {entity:EntityRecord}>(`/api/campaigns/${campaign}/character-sheets${id?"/"+id:""}`, {
      method:id?"PUT":"POST", body:JSON.stringify({sheet, version, figure})
    }),
  entities: (campaignId: string) => request<EntitiesResponse>(`/api/campaigns/${campaignId}/entities`),
  createEntity: (
    campaignId: string,
    payload: Partial<Pick<EntityRecord, "kind" | "name" | "display_name" | "visibility" | "portrait_asset_id" | "tags" | "notes">>
  ) =>
    request<EntityRecord>(`/api/campaigns/${campaignId}/entities`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  entity: (entityId: string) => request<EntityRecord>(`/api/entities/${entityId}`),
  patchEntity: (
    entityId: string,
    payload: Partial<Pick<EntityRecord, "kind" | "name" | "display_name" | "visibility" | "portrait_asset_id" | "tags" | "notes">>
  ) =>
    request<EntityRecord>(`/api/entities/${entityId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  customFields: (campaignId: string) => request<CustomFieldsResponse>(`/api/campaigns/${campaignId}/custom-fields`),
  createCustomField: (
    campaignId: string,
    payload: Pick<
      CustomFieldDefinition,
      "key" | "label" | "field_type" | "applies_to" | "required" | "default_value" | "options" | "public_by_default" | "sort_order"
    >
  ) =>
    request<CustomFieldDefinition>(`/api/campaigns/${campaignId}/custom-fields`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchCustomField: (
    fieldId: string,
    payload: Partial<Pick<CustomFieldDefinition, "label" | "applies_to" | "required" | "default_value" | "options" | "public_by_default" | "sort_order">>
  ) =>
    request<CustomFieldDefinition>(`/api/custom-fields/${fieldId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  patchEntityFieldValues: (entityId: string, values: Record<string, unknown | null>) =>
    request<EntityRecord>(`/api/entities/${entityId}/field-values`, {
      method: "PATCH",
      body: JSON.stringify({ values })
    }),
  partyTracker: (campaignId: string) => request<PartyTrackerConfig>(`/api/campaigns/${campaignId}/party-tracker`),
  patchPartyTracker: (
    campaignId: string,
    payload: { layout?: string; member_ids?: string[]; fields?: Array<{ field_definition_id: string; public_visible: boolean }> }
  ) =>
    request<PartyTrackerConfig>(`/api/campaigns/${campaignId}/party-tracker`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  combatEncounters: (campaignId: string) => request<CombatEncountersResponse>(`/api/campaigns/${campaignId}/combat-encounters`),
  createCombatEncounter: (
    campaignId: string,
    payload: { title: string; session_id?: string | null; scene_id?: string | null; status?: CombatEncounterStatus }
  ) =>
    request<CombatEncounter>(`/api/campaigns/${campaignId}/combat-encounters`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  combatEncounter: (encounterId: string) => request<CombatEncounter>(`/api/combat-encounters/${encounterId}`),
  patchCombatEncounter: (
    encounterId: string,
    payload: Partial<Pick<CombatEncounter, "title" | "session_id" | "scene_id" | "status" | "round" | "active_combatant_id">>
  ) =>
    request<CombatEncounter>(`/api/combat-encounters/${encounterId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  npcSheet:(campaign:string,key:string,lang:string)=>request<import("./types").NpcProfile>(
    `/api/campaigns/${campaign}/npc-sheets/${encodeURIComponent(key)}?lang=${lang}`),
  saveNpcSheet:(campaign:string,key:string,version:number,overrides:Record<string,string>,lang:string,command?:import("./types").SheetCommand)=>
    request<import("./types").NpcProfile>(`/api/campaigns/${campaign}/npc-sheets/${encodeURIComponent(key)}?lang=${lang}`,{
      method:"PUT",body:JSON.stringify({version,overrides,...command})
    }),
  createCombatant: (
    encounterId: string,
    payload: {
      cast_key?:string|null;
      entity_id?: string | null;
      token_id?: string | null;
      name?: string | null;
      disposition?: CombatantDisposition | null;
      initiative?: number | null;
      armor_class?: number | null;
      hp_current?: number | null;
      hp_max?: number | null;
      hp_temp?: number;
      conditions?: Array<Record<string, unknown>>;
      public_status?: Array<string | { label: string }>;
      notes?: string;
      public_visible?: boolean | null;
      is_defeated?: boolean;
    }
  ) =>
    request<CombatEncounter>(`/api/combat-encounters/${encounterId}/combatants`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchCombatant: (combatantId: string, payload: Partial<CombatantRecord>) =>
    request<CombatEncounter>(`/api/combatants/${combatantId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  deleteCombatant: (combatantId: string) => request<CombatantDeleteResult>(`/api/combatants/${combatantId}`, { method: "DELETE" }),
  reorderCombatants: (encounterId: string, combatantIds: string[]) =>
    request<CombatEncounter>(`/api/combat-encounters/${encounterId}/reorder`, {
      method: "POST",
      body: JSON.stringify({ combatant_ids: combatantIds })
    }),
  nextCombatTurn: (encounterId: string) =>
    request<CombatEncounter>(`/api/combat-encounters/${encounterId}/next-turn`, { method: "POST" }),
  previousCombatTurn: (encounterId: string) =>
    request<CombatEncounter>(`/api/combat-encounters/${encounterId}/previous-turn`, { method: "POST" }),
  uploadAsset: (
    campaignId: string,
    payload: {
      file: File;
      kind: AssetKind;
      visibility: AssetVisibility;
      name?: string;
      tags?: string;
    }
  ) => {
    const body = new FormData();
    body.append("file", payload.file);
    body.append("kind", payload.kind);
    body.append("visibility", payload.visibility);
    if (payload.name) body.append("name", payload.name);
    if (payload.tags) body.append("tags", payload.tags);
    return request<Asset>(`/api/campaigns/${campaignId}/assets/upload`, { method: "POST", body });
  },
  uploadAssetsBatch: (
    campaignId: string,
    payload: {
      files: File[];
      kind: AssetKind;
      visibility: AssetVisibility;
      tags?: string;
      auto_create_maps?: boolean;
    }
  ) => {
    const body = new FormData();
    payload.files.forEach((file) => body.append("files", file));
    body.append("kind", payload.kind);
    body.append("visibility", payload.visibility);
    if (payload.tags) body.append("tags", payload.tags);
    body.append("auto_create_maps", payload.auto_create_maps ? "true" : "false");
    return request<AssetBatchUploadResponse>(`/api/campaigns/${campaignId}/assets/upload-batch`, { method: "POST", body });
  },
  bundledAssetPacks: () => request<BundledAssetPack[]>("/api/bundled-asset-packs"),
  bundledAssetPackMaps: (packId: string) => request<BundledMap[]>(`/api/bundled-asset-packs/${encodeURIComponent(packId)}/maps`),
  searchBundledMaps: (packId: string, search: { query: string } | { similar_to: string }, signal: AbortSignal) =>
    request<{ available: boolean; indexing: boolean; ids: string[] }>(`/api/bundled-asset-packs/${encodeURIComponent(packId)}/search`, {
      method: "POST",
      body: JSON.stringify(search),
      signal
    }),
  bundledMapPreviewUrl: (packId: string, assetId: string) =>
    `/api/bundled-asset-packs/${encodeURIComponent(packId)}/maps/${encodeURIComponent(assetId)}/preview`,
  addBundledMapToCampaign: (campaignId: string, payload: { pack_id: string; asset_id: string; name?: string | null }) =>
    request<BundledMapCreateResult>(`/api/campaigns/${campaignId}/bundled-maps`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  maps: (campaignId: string) => request<MapRecord[]>(`/api/campaigns/${campaignId}/maps`),
  createMap: (campaignId: string, payload: { asset_id: string; name?: string | null }) =>
    request<MapRecord>(`/api/campaigns/${campaignId}/maps`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  sceneMaps: (campaignId: string, sceneId: string) =>
    request<SceneMap[]>(`/api/campaigns/${campaignId}/scenes/${sceneId}/maps`),
  assignSceneMap: (
    campaignId: string,
    sceneId: string,
    payload: { map_id: string; is_active?: boolean; player_fit_mode?: DisplayFitMode; player_grid_visible?: boolean }
  ) =>
    request<SceneMap>(`/api/campaigns/${campaignId}/scenes/${sceneId}/maps`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchMapGrid: (
    mapId: string,
    payload: {
      grid_enabled?: boolean;
      grid_size_px?: number;
      grid_offset_x?: number;
      grid_offset_y?: number;
      grid_color?: string;
      grid_opacity?: number;
    }
  ) =>
    request<MapRecord>(`/api/maps/${mapId}/grid`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  patchSceneMap: (sceneMapId: string, payload: { view_3d?: boolean; view_relief?: boolean; player_fit_mode?: DisplayFitMode; player_grid_visible?: boolean }) =>
    request<SceneMap>(`/api/scene-maps/${sceneMapId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  activateSceneMap: (sceneMapId: string) =>
    request<SceneMap>(`/api/scene-maps/${sceneMapId}/activate`, { method: "POST" }),
  vision: (id:string) => request<import("./map/sight").VisionEditor>(`/api/scene-maps/${id}/vision`),
  saveVision: (id:string,draft:import("./map/sight").Draft) => request<import("./map/sight").SavedVision>(`/api/scene-maps/${id}/vision`,{method:"PUT",body:JSON.stringify(draft)}),
  look: (id:string,signal:AbortSignal,draft?:import("./map/sight").Draft,look?:import("./map/sight").Look) =>
    request<import("./map/sight").Preview|null>(`/api/scene-maps/${id}/vision/preview`,{method:"POST",body:JSON.stringify({draft,look}),signal}),
  sceneMapFog: (sceneMapId: string) => request<FogMask | null>(`/api/scene-maps/${sceneMapId}/fog`),
  enableSceneMapFog: (sceneMapId: string) =>
    request<FogMask>(`/api/scene-maps/${sceneMapId}/fog/enable`, { method: "POST" }),
  applySceneMapFogOperations: (sceneMapId: string, operations: FogOperation[]) =>
    request<FogOperationResult>(`/api/scene-maps/${sceneMapId}/fog/operations`, {
      method: "POST",
      body: JSON.stringify({ operations })
    }),
  crossThreshold: (sceneMapId:string,version:string,mapId:string,passage:string,tokenId?:string) =>
    request<{source: TokensResponse; arrivals: TokensResponse; destination:SceneMap; section:string; player_display:PlayerDisplayState|null}>(`/api/scene-maps/${sceneMapId}/terrain/cross`,{
      method:"POST",body:JSON.stringify({version,map_id:mapId,passage,token_id:tokenId})
    }),
  moveMiniature: (sceneMapId: string, version: string, tokenId: string, landing: Landing, relief = false) =>
    request<TerrainResult>(`/api/scene-maps/${sceneMapId}/terrain/move`, {
      method: "POST",
      body: JSON.stringify({ version, token_id: tokenId, ...landing, relief })
    }),
  addCompany: (sceneMapId: string, version: string, relief = false) =>
    request<TerrainResult>(`/api/scene-maps/${sceneMapId}/terrain/company`, {
      method: "POST",
      body: JSON.stringify({ version, relief })
    }),
  partyNames: (campaignId: string) =>
    request<import("./types").PartyNames>(`/api/campaigns/${campaignId}/party-names`),
  nameCharacter: (campaignId: string, key: string, name: string | null, version: number) =>
    request<import("./types").PartyNames & {player_display:PlayerDisplayState|null}>(
      `/api/campaigns/${campaignId}/party-names/${encodeURIComponent(key)}`,
      {method:"PUT",body:JSON.stringify({name,version})}),
  figureCase: (campaignId: string) => request<CaseItem[]>(`/api/campaigns/${campaignId}/figure-case`),
  changeCase: (mapId: string, version: string, piece: CaseItem, relief: boolean, landing?: Landing) =>
    request<TerrainResult & {stored: CaseItem[]}>(`/api/scene-maps/${mapId}/figure-case`, {
      method: "POST",
      body: JSON.stringify({version, token_id:piece.id, updated_at:piece.updated_at, relief, store: !landing, ...landing})
    }),
  sceneMapTokens: (sceneMapId: string) => request<TokensResponse>(`/api/scene-maps/${sceneMapId}/tokens`),
  createSceneMapToken: (
    sceneMapId: string,
    payload: Partial<
      Pick<
        SceneMapToken,
        | "miniature"
        | "name"
        | "x"
        | "y"
        | "width"
        | "height"
        | "rotation"
        | "z_index"
        | "visibility"
        | "label_visibility"
        | "shape"
        | "color"
        | "border_color"
        | "opacity"
        | "asset_id"
        | "entity_id"
        | "status"
      >
    >
  ) =>
    request<TokenMutationResult>(`/api/scene-maps/${sceneMapId}/tokens`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  patchToken: (
    tokenId: string,
    payload: Partial<
      Pick<
        SceneMapToken,
        | "miniature"
        | "name"
        | "x"
        | "y"
        | "width"
        | "height"
        | "rotation"
        | "z_index"
        | "visibility"
        | "label_visibility"
        | "shape"
        | "color"
        | "border_color"
        | "opacity"
        | "asset_id"
        | "entity_id"
        | "status"
      >
    >
  ) =>
    request<TokenMutationResult>(`/api/tokens/${tokenId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  deleteToken: (tokenId: string) => request<TokenDeleteResult>(`/api/tokens/${tokenId}`, { method: "DELETE" }),
  sessions: (campaignId: string) => request<Session[]>(`/api/campaigns/${campaignId}/sessions`),
  patchSession: (sessionId: string, payload: Partial<Pick<Session, "title" | "prep_notes" | "recap" | "open_questions" | "resume_from">>) =>
    request<Session>(`/api/sessions/${sessionId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  startSession: (sessionId: string, payload: { scene_id?: string | null } = {}) =>
    request<Session>(`/api/sessions/${sessionId}/start`, { method: "POST", body: JSON.stringify(payload) }),
  finishSession: (sessionId: string, payload: Partial<Pick<Session, "recap" | "open_questions" | "resume_from">> & { scene_id?: string | null } = {}) =>
    request<Session>(`/api/sessions/${sessionId}/finish`, { method: "POST", body: JSON.stringify(payload) }),
  createSession: (campaignId: string, payload: { title: string }) =>
    request<Session>(`/api/campaigns/${campaignId}/sessions`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  scenes: (campaignId: string) => request<Scene[]>(`/api/campaigns/${campaignId}/scenes`),
  createScene: (campaignId: string, payload: { title: string; summary?: string; session_id?: string | null }) =>
    request<Scene>(`/api/campaigns/${campaignId}/scenes`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  sceneContext: (sceneId: string) => request<SceneContext>(`/api/scenes/${sceneId}/context`),
  patchSceneContext: (
    sceneId: string,
    payload: {
      active_encounter_id?: string | null;
      staged_display_mode?: SceneStagedDisplayMode | null;
      staged_public_snippet_id?: string | null;
    }
  ) =>
    request<SceneContext>(`/api/scenes/${sceneId}/context`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  linkSceneEntity: (
    sceneId: string,
    payload: { entity_id: string; role?: SceneEntityRole; sort_order?: number; notes?: string }
  ) =>
    request<SceneContext>(`/api/scenes/${sceneId}/entity-links`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  unlinkSceneEntity: (linkId: string) =>
    request<SceneContext>(`/api/scene-entity-links/${linkId}`, { method: "DELETE" }),
  linkScenePublicSnippet: (sceneId: string, payload: { public_snippet_id: string; sort_order?: number }) =>
    request<SceneContext>(`/api/scenes/${sceneId}/public-snippet-links`, {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  unlinkScenePublicSnippet: (linkId: string) =>
    request<SceneContext>(`/api/scene-public-snippet-links/${linkId}`, { method: "DELETE" }),
  publishSceneStagedDisplay: (sceneId: string) =>
    request<PlayerDisplayState>(`/api/scenes/${sceneId}/publish-staged-display`, { method: "POST" }),
  activateCampaign: (campaignId: string) =>
    request<RuntimeState>("/api/runtime/activate-campaign", {
      method: "POST",
      body: JSON.stringify({ campaign_id: campaignId })
    }),
  activateSession: (sessionId: string) =>
    request<RuntimeState>("/api/runtime/activate-session", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId })
    }),
  activateScene: (sceneId: string) =>
    request<RuntimeState>("/api/runtime/activate-scene", {
      method: "POST",
      body: JSON.stringify({ scene_id: sceneId })
    }),
  clearRuntime: () => request<RuntimeState>("/api/runtime/clear", { method: "POST" }),
  playerDisplay: () => request<PlayerDisplayState>("/api/player-display"),
  playerDisplayBlackout: () => request<PlayerDisplayState>("/api/player-display/blackout", { method: "POST" }),
  playerDisplayIntermission: () => request<PlayerDisplayState>("/api/player-display/intermission", { method: "POST" }),
  playerDisplayShowSceneTitle: (sceneId?: string | null) =>
    request<PlayerDisplayState>("/api/player-display/show-scene-title", {
      method: "POST",
      body: sceneId ? JSON.stringify({ scene_id: sceneId }) : undefined
    }),
  playerDisplayShowImage: (payload: {
    asset_id: string;
    title?: string | null;
    caption?: string | null;
    fit_mode?: DisplayFitMode;
  }) =>
    request<PlayerDisplayState>("/api/player-display/show-image", {
      method: "POST",
      body: JSON.stringify(payload)
    }),
  playerDisplayShowMap: (sceneMapId?: string | null, resumeTerrain?: string) =>
    request<PlayerDisplayState>("/api/player-display/show-map", {
      method: "POST",
      body: sceneMapId ? JSON.stringify({ scene_map_id: sceneMapId, resume_terrain: resumeTerrain }) : undefined
    }),
  playerDisplayShowSnippet: (snippetId: string) =>
    request<PlayerDisplayState>("/api/player-display/show-snippet", {
      method: "POST",
      body: JSON.stringify({ snippet_id: snippetId })
    }),
  playerDisplayShowParty: (campaignId: string) =>
    request<PlayerDisplayState>("/api/player-display/show-party", {
      method: "POST",
      body: JSON.stringify({ campaign_id: campaignId })
    }),
  playerDisplayShowInitiative: (encounterId: string) =>
    request<PlayerDisplayState>("/api/player-display/show-initiative", {
      method: "POST",
      body: JSON.stringify({ encounter_id: encounterId })
    }),
  playerDisplayIdentify: () => request<PlayerDisplayState>("/api/player-display/identify", { method: "POST" }),
  workspaceWidgets: () => request<WorkspaceWidgetsResponse>("/api/workspace/widgets"),
  patchWorkspaceWidget: (widgetId: string, payload: WidgetPatch) =>
    request<WorkspaceWidget>(`/api/workspace/widgets/${widgetId}`, {
      method: "PATCH",
      body: JSON.stringify(payload)
    }),
  resetWorkspaceWidgets: () => request<WorkspaceWidgetsResponse>("/api/workspace/widgets/reset", { method: "POST" })
};
