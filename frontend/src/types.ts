export type ApiErrorEnvelope = {
  error: {
    code: string;
    message: string;
    details?: Array<Record<string, unknown>>;
  };
};

export type Health = {
  status: string;
  db: string;
  schema_version: string | null;
  db_path: string;
  time: string;
};

export type Meta = {
  app: string;
  version: string;
  db_path: string;
  schema_version: string | null;
  seed_version: string | null;
  expected_seed_version: string;
};

export type Campaign = {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
};

export type Session = {
  id: string;
  campaign_id: string;
  title: string;
  starts_at: string | null;
  ended_at: string | null;
  last_scene_id?: string | null;
  prep_notes?: string;
  recap?: string;
  open_questions?: string;
  resume_from?: string;
  ai_provider?: SessionAiProvider | null;
  created_at: string;
  updated_at: string;
};

export type Scene = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  title: string;
  summary: string | null;
  created_at: string;
  updated_at: string;
};

export type RuntimeState = {
  active_campaign_id: string | null;
  active_campaign_name: string | null;
  active_session_id: string | null;
  active_session_title: string | null;
  active_scene_id: string | null;
  active_scene_title: string | null;
  updated_at: string;
};

export type AssetKind = "map_image" | "handout_image" | "npc_portrait" | "item_image" | "scene_image" | "token_image";
export type AssetVisibility = "private" | "public_displayable";
export type DisplayFitMode = "fit" | "fill" | "stretch" | "actual_size";

export type GridSettings = {
  type: "square";
  visible: boolean;
  size_px: number;
  offset_x: number;
  offset_y: number;
  color: string;
  opacity: number;
};

export type FogMask = {
  id: string;
  campaign_id: string;
  scene_id: string;
  scene_map_id: string;
  enabled: boolean;
  revision: number;
  width: number;
  height: number;
  mask_url: string;
  updated_at: string;
};

export type FogPayload = {
  sight?: import("./map/sight").Sight;
  enabled: boolean;
  mask_id: string;
  mask_url: string;
  revision: number;
  width: number;
  height: number;
};

export type FogRectOperation = {
  type: "reveal_rect" | "hide_rect";
  rect: { x: number; y: number; width: number; height: number };
};

export type FogBrushOperation = {
  type: "reveal_brush" | "hide_brush";
  radius: number;
  points: Array<{ x: number; y: number }>;
};

export type FogAllOperation = {
  type: "reveal_all" | "hide_all";
};

export type FogOperation = FogRectOperation | FogBrushOperation | FogAllOperation;

export type FogOperationResult = {
  fog: FogMask;
  player_display: PlayerDisplayState | null;
};

export type TokenVisibility = "gm_only" | "player_visible" | "hidden_until_revealed";
export type LabelVisibility = "gm_only" | "player_visible" | "hidden";
export type TokenShape = "circle" | "square" | "portrait" | "marker";

export type TokenStyle = {
  shape: TokenShape;
  color: string;
  border_color: string;
  opacity: number;
};

export type Terrain = "obsidian-v1" | "table-v1" | import("./map/living/catalog").AtlasId;
export type Carving = {
  frame:string; head:string; hair:string; hat:string; coat:string; detail:string; hand:string; back:string;
  cloth:string; accent:string; timber:string; hair_color:string;
};
export type Miniature = `piece-${string}` | "hero" | keyof typeof import("./map/living/catalog").downfallPieces | "azure" | "red" | "wolf" | "chest";
export type Landing = { cell: number } | { x: number; y: number };
export type TerrainResult = {
  board: TokensResponse;
  route: number[];
  player_display: PlayerDisplayState | null;
};

export type SceneMapToken = {
  cast_key?: string | null;
  nickname?: string | null;
  surface?: string | null;
  miniature?: Miniature | null;
  carving?: Carving | null;
  id: string;
  campaign_id: string;
  scene_id: string;
  scene_map_id: string;
  entity_id: string | null;
  asset_id: string | null;
  asset_name: string | null;
  asset_visibility: AssetVisibility | null;
  asset_url: string | null;
  name: string;
  x: number;
  y: number;
  width: number;
  height: number;
  rotation: number;
  z_index: number;
  visibility: TokenVisibility;
  label_visibility: LabelVisibility;
  shape: TokenShape;
  color: string;
  border_color: string;
  opacity: number;
  status: Array<Record<string, unknown>>;
  created_at: string;
  updated_at: string;
};

export type CaseItem = Omit<SceneMapToken, "scene_id" | "scene_map_id"> & {
  scene_id: string | null;
  scene_map_id: string | null;
};

export type TokensResponse = {
  version?: string;
  tokens: SceneMapToken[];
  updated_at: string;
};

export type PublicMapToken = {
  tone?:number;
  surface?: string | null;
  miniature?: Miniature | null;
  carving?: Carving | null;
  id: string;
  entity_id: string | null;
  asset_id: string | null;
  asset_url: string | null;
  mime_type?: string;
  asset_width?: number;
  asset_height?: number;
  name: string | null;
  x: number;
  y: number;
  width: number;
  height: number;
  rotation: number;
  style: TokenStyle;
  status: Array<Record<string, unknown>>;
};

export type TokenMutationResult = {
  token: SceneMapToken;
  player_display: PlayerDisplayState | null;
};

export type TokenDeleteResult = {
  deleted_token_id: string;
  player_display: PlayerDisplayState | null;
};

export type NoteSummary = {
  id: string;
  campaign_id: string;
  source_id: string | null;
  session_id: string | null;
  scene_id: string | null;
  asset_id: string | null;
  title: string;
  tags: string[];
  source_label: string | null;
  recall_status: "private_prep" | "scoped_recall_eligible" | "archived";
  created_at: string;
  updated_at: string;
};

export type Note = NoteSummary & {
  private_body: string;
};

export type NotesResponse = {
  notes: NoteSummary[];
  updated_at: string;
};

export type AdventureSourceLifecycle = "imported" | "established" | "quarantined" | "failed";
export type AdventureSectionReviewStatus = "unreviewed" | "reviewed" | "quarantined";
export type AdventureSectionBlockType = "front_matter" | "adventure_section" | "appendix_reference" | "back_matter" | "unknown";

export type AdventureSource = {
  id: string;
  campaign_id: string;
  title: string;
  original_filename: string | null;
  lifecycle_status: AdventureSourceLifecycle;
  import_revision: number;
  decoded_char_count: number;
  section_count: number;
  extraction_flags: string[];
  license_name: string | null;
  license_url: string | null;
  attribution_text: string | null;
  established_at: string | null;
  quarantined_at: string | null;
  created_at: string;
  updated_at: string;
};

export type AdventureSourcesResponse = {
  sources: AdventureSource[];
  updated_at: string;
};

export type AdventureSectionSummary = {
  id: string;
  campaign_id: string;
  source_id: string;
  parent_section_id: string | null;
  import_revision: number;
  order_index: number;
  depth: number;
  heading: string;
  heading_path: string[];
  body_hash: string;
  start_line: number | null;
  end_line: number | null;
  block_type: AdventureSectionBlockType;
  review_status: AdventureSectionReviewStatus;
  extraction_flags: string[];
  corpus_eligible: boolean;
  blocking_flags: string[];
  reviewed_at: string | null;
  quarantined_at: string | null;
  created_at: string;
  updated_at: string;
};

export type AdventureSourceDetail = {
  source: AdventureSource;
  sections: AdventureSectionSummary[];
  updated_at: string;
};

export type AdventureSectionDetail = AdventureSectionSummary & {
  body: string;
  preview_body: string;
};

export type AdventureSectionSearchResult = {
  section_id: string;
  source_id: string;
  heading: string;
  heading_path: string[];
  review_status: AdventureSectionReviewStatus;
  block_type: AdventureSectionBlockType;
  extraction_flags: string[];
  excerpt: string;
};

export type AdventureSectionSearchResponse = {
  source: AdventureSource;
  results: AdventureSectionSearchResult[];
  updated_at: string;
};

export type AdventureSpineArtifact = {
  id: string;
  campaign_id: string;
  source_id: string;
  source_section_id: string | null;
  llm_run_id: string | null;
  provider_profile_id: string | null;
  artifact_kind: "section_summary" | "chapter_summary" | "part_summary" | "module_spine";
  artifact_scope_key: string;
  is_current: boolean;
  superseded_at: string | null;
  review_status: "generated" | "reviewed" | "quarantined" | "failed";
  stale: boolean;
  usable: boolean;
  input_hash: string;
  provider_profile_hash: string;
  prompt_version: string;
  schema_version: string;
  source_refs: Array<Record<string, unknown>>;
  summary: {
    summary?: string;
    confidence?: string;
    items?: Array<{ kind?: string; text?: string; source_refs?: Array<Record<string, unknown>> }>;
  } & Record<string, unknown>;
  warnings: Array<Record<string, unknown>>;
  last_error_code: string | null;
  last_error_message: string | null;
  last_failed_run_id: string | null;
  created_at: string;
  updated_at: string;
};

export type AdventureSpineSectionStatus = {
  section_id: string;
  heading: string;
  heading_path: string[];
  review_status: AdventureSectionReviewStatus;
  blocking_flags: string[];
  status: string;
  artifact: AdventureSpineArtifact | null;
};

export type AdventureSpineRollupStatus = {
  scope_key: string;
  label: string;
  artifact_kind: "chapter_summary" | "part_summary" | "module_spine";
  status: "missing" | "generated" | "reviewed" | "stale" | "failed" | "quarantined" | "blocked" | string;
  coverage: "complete" | "partial" | string;
  usable: boolean;
  coverage_counts: Record<string, number>;
  artifact: AdventureSpineArtifact | null;
  latest_failed: { code?: string; message?: string | null; run_id?: string | null } | null;
};

export type AdventureSpineResponse = {
  source_id: string;
  source_lifecycle_status: AdventureSourceLifecycle;
  provider_profile_id: string | null;
  provider_profile_hash: string | null;
  provider_locality: "local" | "remote" | null;
  confirmation_required: boolean;
  rollup_confirmation_required: boolean;
  sections: AdventureSpineSectionStatus[];
  rollup_groups: AdventureSpineRollupStatus[];
  part_rollups: AdventureSpineRollupStatus[];
  module_spine: AdventureSpineRollupStatus | null;
  coverage: Record<string, unknown>;
  artifacts: AdventureSpineArtifact[];
  updated_at: string;
};

export type AdventureSpineGenerateResponse = {
  source_id: string;
  provider_profile_id: string;
  provider_profile_hash: string;
  provider_locality: "local" | "remote";
  generated: AdventureSpineArtifact[];
  skipped: Array<Record<string, unknown>>;
  failed: Array<Record<string, unknown>>;
  updated_at: string;
};

export type AdventureDependencyScopeStatus = {
  id: string | null;
  source_id: string;
  generation_scope_key: string;
  scope_type: "group" | "module" | string;
  status: "not_run" | "succeeded_with_cards" | "succeeded_zero_cards" | "failed" | "stale" | "blocked" | string;
  stale: boolean;
  zero_card_success: boolean;
  card_count: number;
  input_hash: string | null;
  provider_profile_hash: string | null;
  safe_error_code: string | null;
  safe_error_message: string | null;
  latest_failed: { code?: string; message?: string | null; run_id?: string | null } | null;
  coverage: Record<string, unknown>;
  updated_at: string | null;
};

export type AdventureDependencyCard = {
  id: string;
  campaign_id: string;
  source_id: string;
  generation_scope_id: string | null;
  generation_scope_key: string;
  llm_run_id: string | null;
  fingerprint: string;
  version: number;
  is_current_suggestion: boolean;
  superseded_at: string | null;
  superseded_by_card_id: string | null;
  prior_card_id: string | null;
  related_reviewed_card_id: string | null;
  review_status: "suggested" | "reviewed" | "quarantined" | "dismissed" | string;
  intent: "unknown" | "preserve" | "adapt" | "abandon" | "defer" | string;
  direction: "seeds" | "enables" | "unlocks" | "foreshadows" | "constrains" | string;
  suggested_impact: "critical" | "important" | "optional" | "unknown" | string;
  confidence: "low" | "medium" | "high" | "unknown" | string;
  stale: boolean;
  usability: string;
  source_anchor: Record<string, unknown>;
  target_anchor: Record<string, unknown>;
  source_refs: Array<Record<string, unknown>>;
  explanation: string;
  gm_question: string | null;
  warnings: Array<Record<string, unknown>>;
  created_at: string;
  updated_at: string;
};

export type AdventureDependenciesResponse = {
  source_id: string;
  source_lifecycle_status: AdventureSourceLifecycle;
  provider_profile_id: string | null;
  provider_profile_hash: string | null;
  provider_locality: "local" | "remote" | null;
  confirmation_required: boolean;
  ready: boolean;
  scope_statuses: AdventureDependencyScopeStatus[];
  cards: AdventureDependencyCard[];
  stale_count: number;
  zero_card_warnings: Array<Record<string, unknown>>;
  coverage: Record<string, unknown>;
  updated_at: string;
};

export type AdventureDependencyGenerateResponse = {
  source_id: string;
  provider_profile_id: string;
  provider_profile_hash: string;
  provider_locality: "local" | "remote";
  generated: AdventureDependencyCard[];
  updated: AdventureDependencyCard[];
  linked_prior: AdventureDependencyCard[];
  skipped: Array<Record<string, unknown>>;
  failed: Array<Record<string, unknown>>;
  scope_statuses: AdventureDependencyScopeStatus[];
  updated_at: string;
};

export type AdventureProgressOverlay = {
  id: string | null;
  campaign_id: string;
  source_id: string;
  section_id: string;
  stage: "unreached" | "reached" | "current" | "cleared" | "skipped" | string;
  modified: boolean;
  blocked: boolean;
  progress_needs_review: boolean;
  import_revision: number;
  section_body_hash: string;
  stale: boolean;
  version: number;
  updated_by: string | null;
  updated_at: string | null;
  created_at: string | null;
};

export type AdventureProgressPin = {
  id: string;
  campaign_id: string;
  source_id: string;
  section_id: string;
  pin_type: "pinned_next" | "manually_relevant" | string;
  reason: string | null;
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
};

export type AdventureEligibilitySection = {
  section_id: string;
  source_id: string;
  heading: string;
  heading_path: string[];
  order_index: number;
  stage: string;
  pins: string[];
  flags: Record<string, boolean>;
  raw_text_eligible: boolean;
  metadata_only: boolean;
  blocked_review_required: boolean;
  diagnostic_only: boolean;
  foresight_anchor_eligible: boolean;
  stale_progress: boolean;
  inclusion_reasons: string[];
  exclusion_reasons: string[];
};

export type AdventureJitDependencyCard = {
  card_id: string;
  generation_scope_key: string;
  review_status: string;
  intent: string;
  direction: string;
  suggested_impact: string;
  confidence: string;
  source_anchor: Record<string, unknown>;
  target_anchor: Record<string, unknown>;
  explanation: string;
  gm_question: string | null;
  overlap_type: string;
  overlap_section_ids: string[];
  ranking_reasons: string[];
};

export type AdventureProgressResponse = {
  source: AdventureSource;
  overlays: AdventureProgressOverlay[];
  pins: AdventureProgressPin[];
  recent_events: Array<Record<string, unknown>>;
  eligibility_window: {
    local_sections: AdventureEligibilitySection[];
    review_required_sections: AdventureEligibilitySection[];
    metadata_only_sections: AdventureEligibilitySection[];
    diagnostic_only_sections: AdventureEligibilitySection[];
    stale_progress_sections: AdventureEligibilitySection[];
    excluded_sections: AdventureEligibilitySection[];
    foresight_dependency_cards: AdventureJitDependencyCard[];
    overflow_counts: Record<string, number>;
    diagnostics: Array<Record<string, unknown>>;
  };
  updated_at: string;
};

export type PrepContextPacketSummary = {
  id: string;
  campaign_id: string;
  source_id: string;
  packet_kind: "prep_context_preview" | string;
  status: "previewed" | "stale" | "discarded" | string;
  packet_hash: string;
  eligibility_window_hash: string;
  schema_version: string;
  eligibility_policy_version: string;
  window_schema_version: string;
  policy_version: string;
  caps_version: string;
  stale: boolean;
  usable_for_6b1: boolean;
  stale_reasons: string[];
  safe_diagnostic_counts: Record<string, unknown>;
  budget_summary: Record<string, unknown>;
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
};

export type PrepContextPacketDetail = PrepContextPacketSummary & {
  packet: {
    buckets?: Record<string, Array<Record<string, unknown>>>;
    budget_summary?: Record<string, unknown>;
    provenance_summary?: Record<string, unknown>;
    [key: string]: unknown;
  };
  input_refs: Record<string, unknown>;
  included_refs: Array<Record<string, unknown>>;
  excluded_diagnostics: Array<Record<string, unknown>>;
};

export type PrepMergedContextSelection = {
  source_id: string;
  scope_kind: "campaign" | "session" | "scene";
  session_id?: string | null;
  scene_id?: string | null;
  saved_prep_block_ids: string[];
  memory_ids?: string[];
  recap_ids?: string[];
  planning_marker_ids?: string[];
  note_ids?: string[];
  include_scoped_defaults?: {
    recaps?: boolean;
    transcript?: boolean;
    notes?: boolean;
    planning?: boolean;
  };
  include_stale_saved_prep?: boolean;
};

export type PrepMergedContextPacketSummary = {
  id: string;
  campaign_id: string;
  source_id: string;
  session_id: string | null;
  scene_id: string | null;
  packet_kind: "prep_merged_context_preview" | string;
  scope_kind: "campaign" | "session" | "scene" | string;
  status: "previewed" | "stale" | "discarded" | string;
  packet_hash: string;
  scope_hash: string;
  selection_hash: string;
  lane_hashes: Record<string, unknown>;
  schema_version: string;
  policy_version: string;
  caps_version: string;
  stale: boolean;
  usable_for_6b4: boolean;
  stale_reasons: string[];
  redacted: boolean;
  original_packet_hash: string | null;
  current_redacted_packet_hash: string | null;
  redaction_reasons: string[];
  safe_diagnostic_counts: Record<string, unknown>;
  budget_summary: Record<string, unknown>;
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
};

export type PrepMergedContextPacketDetail = PrepMergedContextPacketSummary & {
  packet: {
    buckets?: Record<string, Array<Record<string, unknown>>>;
    budget_summary?: Record<string, unknown>;
    provenance_summary?: Record<string, unknown>;
    [key: string]: unknown;
  };
  input_refs: Record<string, unknown>;
  included_refs: Array<Record<string, unknown>>;
  merge_diagnostics: Array<Record<string, unknown>>;
  excluded_diagnostics: Array<Record<string, unknown>>;
};

export type PrepDraftGenerationRun = {
  id: string | null;
  packet_id: string;
  llm_run_id: string | null;
  provider_profile_id: string | null;
  packet_hash: string;
  provider_view_schema_version: string;
  provider_payload_hash: string;
  rendered_prompt_hash: string;
  prompt_version: string;
  schema_version: string;
  provider_profile_hash: string;
  provider_locality: string;
  generation_params: Record<string, unknown>;
  status: "running" | "succeeded" | "failed" | string;
  safe_error_code: string | null;
  safe_error_message: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type PrepDraftBlock = {
  id: string;
  draft_id: string;
  block_order: number;
  block_type: string;
  stance: string;
  generated_title: string;
  generated_body_markdown: string;
  current_title: string;
  current_body_markdown: string;
  packet_item_ids: string[];
  source_refs: Array<Record<string, unknown>>;
  warnings: Array<Record<string, unknown>>;
  status: "draft" | "dismissed" | string;
  edit_version: number;
  current_content_hash: string;
  edited_by: string | null;
  edited_at: string | null;
  dismissed_by: string | null;
  dismissed_at: string | null;
  audit_reason: string | null;
  created_at: string;
  updated_at: string;
};

export type PrepDraftPacket = {
  id: string;
  campaign_id: string;
  source_id: string;
  packet_id: string;
  generation_run_id: string | null;
  llm_run_id: string | null;
  provider_profile_id: string | null;
  packet_hash: string;
  provider_profile_hash: string;
  provider_payload_hash: string;
  rendered_prompt_hash: string;
  prompt_version: string;
  schema_version: string;
  status: "draft" | "discarded" | string;
  normalization_warnings: Array<Record<string, unknown>>;
  packet_current_state: string;
  draft_based_on_stale_packet: boolean;
  draft_based_on_discarded_packet: boolean;
  usable_for_future_save: boolean;
  packet_stale_reasons: string[];
  blocks: PrepDraftBlock[];
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
};

export type PrepDraftLatest = {
  packet_id: string;
  draft_exists: boolean;
  latest_generation_status: "not_run" | "running" | "succeeded" | "failed" | string;
  latest_generation: PrepDraftGenerationRun | null;
  latest_safe_error_code: string | null;
  latest_safe_error_message: string | null;
  latest_usable_draft_id: string | null;
  latest_usable_draft: PrepDraftPacket | null;
  latest_rerun_failed_preserved_draft: boolean;
  packet_current_state: string;
  draft_based_on_stale_packet: boolean;
  draft_based_on_discarded_packet: boolean;
  usable_for_future_save: boolean;
  packet_stale_reasons: string[];
  updated_at: string;
};

export type PrepDraftGenerateResponse = PrepDraftLatest & {
  provider_profile_id: string;
  provider_profile_hash: string;
  provider_locality: string;
  confirmation_required: boolean;
};

export type SessionPrepDraftGenerationRun = {
  id: string | null;
  merged_packet_id: string;
  llm_run_id: string | null;
  provider_profile_id: string | null;
  merged_packet_hash: string;
  provider_view_schema_version: string;
  provider_view_policy_version: string;
  provider_payload_hash: string;
  rendered_prompt_hash: string;
  prompt_version: string;
  schema_version: string;
  provider_profile_hash: string;
  provider_locality: string;
  generation_params: Record<string, unknown>;
  status: "running" | "succeeded" | "failed" | string;
  safe_error_code: string | null;
  safe_error_message: string | null;
  created_at: string | null;
  updated_at: string | null;
};

export type SessionPrepDraftBlock = {
  id: string;
  draft_id: string;
  block_order: number;
  block_type: string;
  stance: string;
  generated_title: string;
  generated_body_markdown: string;
  current_title: string;
  current_body_markdown: string;
  merged_packet_item_ids: string[];
  used_authority_labels: string[];
  authority_notes: Array<Record<string, unknown>>;
  source_refs: Array<Record<string, unknown>>;
  warnings: Array<Record<string, unknown>>;
  raw_provider_fields: Record<string, unknown>;
  status: "draft" | "dismissed" | string;
  edit_version: number;
  current_content_hash: string;
  redacted: boolean;
  redaction_reasons: string[];
  edited_by: string | null;
  edited_at: string | null;
  dismissed_by: string | null;
  dismissed_at: string | null;
  audit_reason: string | null;
  created_at: string;
  updated_at: string;
};

export type SessionPrepDraftPacket = {
  id: string;
  campaign_id: string;
  source_id: string;
  session_id: string | null;
  scene_id: string | null;
  merged_packet_id: string;
  generation_run_id: string | null;
  llm_run_id: string | null;
  provider_profile_id: string | null;
  merged_packet_hash: string;
  provider_profile_hash: string;
  provider_payload_hash: string;
  rendered_prompt_hash: string;
  prompt_version: string;
  schema_version: string;
  status: "draft" | "discarded" | string;
  normalization_warnings: Array<Record<string, unknown>>;
  redacted: boolean;
  redaction_reasons: string[];
  packet_current_state: string;
  draft_based_on_stale_packet: boolean;
  draft_based_on_discarded_packet: boolean;
  draft_based_on_redacted_packet: boolean;
  usable_for_future_save: boolean;
  packet_stale_reasons: string[];
  usable_block_count: number;
  blocks: SessionPrepDraftBlock[];
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
};

export type SessionPrepDraftLatest = {
  merged_packet_id: string;
  draft_exists: boolean;
  latest_generation_status: "not_run" | "running" | "succeeded" | "failed" | string;
  latest_generation: SessionPrepDraftGenerationRun | null;
  latest_failed_run_id: string | null;
  latest_safe_error_code: string | null;
  latest_safe_error_message: string | null;
  latest_usable_draft_id: string | null;
  latest_usable_draft: SessionPrepDraftPacket | null;
  previous_draft_preserved: boolean;
  usable_block_count: number;
  packet_current_state: string;
  draft_based_on_stale_packet: boolean;
  draft_based_on_discarded_packet: boolean;
  draft_based_on_redacted_packet: boolean;
  usable_for_future_save: boolean;
  packet_stale_reasons: string[];
  updated_at: string;
};

export type SessionPrepDraftGenerateResponse = SessionPrepDraftLatest & {
  provider_profile_id: string;
  provider_profile_hash: string;
  provider_locality: string;
  confirmation_required: boolean;
};

export type SavedSessionPrepBlockLineage = {
  source_state: string;
  merged_packet_state: string;
  draft_status: string;
  draft_block_status: string;
  draft_block_current_edit_version: number | null;
  draft_block_current_content_hash: string | null;
  source_established: boolean;
  lineage_changed_after_save: boolean;
  lineage_redacted_or_invalid: boolean;
  usable_as_saved_prep: boolean;
  warnings: string[];
};

export type SavedSessionPrepBlock = {
  id: string;
  campaign_id: string;
  source_id: string;
  session_id: string | null;
  scene_id: string | null;
  merged_packet_id: string;
  merged_packet_hash: string;
  draft_id: string;
  generation_run_id: string | null;
  draft_block_id: string;
  draft_block_edit_version: number;
  draft_block_content_hash: string;
  saved_title: string;
  saved_body_markdown: string;
  saved_session_prep_type: string;
  original_block_type: string;
  original_stance: string;
  merged_packet_item_ids: string[];
  used_authority_labels: string[];
  authority_notes: Array<Record<string, unknown>>;
  source_refs: Array<Record<string, unknown>>;
  warnings: Array<Record<string, unknown>>;
  derived_flags: Record<string, unknown>;
  status: "active" | "archived" | string;
  redacted: boolean;
  redaction_reasons: string[];
  lineage: SavedSessionPrepBlockLineage;
  saved_by: string | null;
  saved_at: string;
  archived_by: string | null;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SavedSessionPrepBlocksResponse = {
  saved_session_prep_blocks: SavedSessionPrepBlock[];
  updated_at: string;
};

export type SavedPrepBlockLineage = {
  source_state: string;
  packet_state: string;
  draft_status: string;
  draft_block_status: string;
  draft_block_current_edit_version: number | null;
  draft_block_current_content_hash: string | null;
  source_established: boolean;
  lineage_stale: boolean;
  warnings: string[];
};

export type SavedPrepBlock = {
  id: string;
  campaign_id: string;
  source_id: string;
  packet_id: string;
  packet_hash: string;
  draft_id: string;
  draft_block_id: string;
  draft_block_edit_version: number;
  draft_block_content_hash: string;
  saved_title: string;
  saved_body_markdown: string;
  saved_prep_type: string;
  original_block_type: string;
  original_stance: string;
  packet_item_ids: string[];
  source_refs: Array<Record<string, unknown>>;
  warnings: Array<Record<string, unknown>>;
  derived_flags: Record<string, unknown>;
  status: "active" | "archived" | string;
  lineage: SavedPrepBlockLineage;
  saved_by: string | null;
  saved_at: string;
  archived_by: string | null;
  archived_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SavedPrepBlocksResponse = {
  saved_prep_blocks: SavedPrepBlock[];
  updated_at: string;
};

export type PublicSnippet = {
  id: string;
  campaign_id: string;
  note_id: string | null;
  title: string | null;
  body: string;
  format: "markdown";
  creation_source: "manual" | "llm_scribe";
  source_llm_run_id: string | null;
  source_draft_hash: string | null;
  safety_warnings: Array<Record<string, unknown>>;
  last_published_at: string | null;
  publication_count: number;
  created_at: string;
  updated_at: string;
};

export type PublicSnippetsResponse = {
  snippets: PublicSnippet[];
  updated_at: string;
};

export type EntityKind = "pc" | "npc" | "creature" | "location" | "item" | "handout" | "faction" | "vehicle" | "generic";
export type EntityVisibility = "private" | "public_known";
export type CustomFieldType = "short_text" | "long_text" | "number" | "boolean" | "select" | "multi_select" | "radio" | "resource" | "image";
export type PartyLayout = "compact" | "standard" | "wide";

export type CharacterSheet = Record<string, string | number | boolean>;
export type SheetPreview = { sheet: CharacterSheet; figure?: Carving | null };
export type CharacterSheetRecord = SheetPreview & {version:string; has_sheet:boolean; figure_location?:"case"|"board"|null};

export type EntityRecord = {
  id: string;
  campaign_id: string;
  kind: EntityKind;
  name: string;
  display_name: string | null;
  visibility: EntityVisibility;
  portrait_asset_id: string | null;
  portrait_asset_name: string | null;
  portrait_asset_visibility: AssetVisibility | null;
  tags: string[];
  notes: string;
  field_values: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type EntitiesResponse = {
  entities: EntityRecord[];
  updated_at: string;
};

export type CustomFieldDefinition = {
  id: string;
  campaign_id: string;
  key: string;
  label: string;
  field_type: CustomFieldType;
  applies_to: EntityKind[];
  required: boolean;
  default_value: unknown | null;
  options: string[];
  public_by_default: boolean;
  sort_order: number;
  created_at: string;
  updated_at: string;
};

export type CustomFieldsResponse = {
  fields: CustomFieldDefinition[];
  updated_at: string;
};

export type PartyMember = {
  id: string;
  entity_id: string;
  sort_order: number;
  entity: EntityRecord;
};

export type PartyField = {
  id: string;
  field_definition_id: string;
  sort_order: number;
  public_visible: boolean;
  field: CustomFieldDefinition;
};

export type PartyTrackerConfig = {
  id: string;
  campaign_id: string;
  layout: PartyLayout;
  members: PartyMember[];
  fields: PartyField[];
  updated_at: string;
};

export type PublicPartyField = {
  key: string;
  label: string;
  type: CustomFieldType;
  value: unknown;
};

export type PublicPartyCard = {
  entity_id: string;
  display_name: string;
  kind: EntityKind;
  portrait_asset_id: string | null;
  portrait_url: string | null;
  fields: PublicPartyField[];
};

export type CombatEncounterStatus = "active" | "paused" | "ended";
export type CombatantDisposition = "pc" | "ally" | "neutral" | "enemy" | "hazard" | "other";

export type PartyNames = {
  actors?:Record<string,{label:string,en:string,places:string[],also:string[],sculpt:string}>|null;
  names: Record<string, (string | null)[]>;
  extra_cast: Record<string, string>;
  version_titles: Record<string, string[]>;
};
export type SheetCommand = {operation: "select"|"rename"|"copy"|"delete"|"save"; target?:string; title?:string};
export type NpcProfile = {
  base:Record<string,string>; defaults:Record<string,string>; overrides:Record<string,string>;
  version:number; section:string|null; active:string; label:string;
  variants:{id:string;title:string; imported:boolean}[];
};
export type CombatantRecord = {
  cast_key?: string|null;
  id: string;
  campaign_id: string;
  encounter_id: string;
  entity_id: string | null;
  token_id: string | null;
  name: string;
  disposition: CombatantDisposition;
  initiative: number | null;
  order_index: number;
  armor_class: number | null;
  hp_current: number | null;
  hp_max: number | null;
  hp_temp: number;
  conditions: Array<Record<string, unknown>>;
  public_status: Array<string | { label: string }>;
  notes: string;
  public_visible: boolean;
  is_defeated: boolean;
  portrait_asset_id: string | null;
  portrait_asset_name: string | null;
  created_at: string;
  updated_at: string;
};

export type CombatEncounter = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  scene_id: string | null;
  title: string;
  status: CombatEncounterStatus;
  round: number;
  active_combatant_id: string | null;
  combatants: CombatantRecord[];
  created_at: string;
  updated_at: string;
};

export type CombatEncountersResponse = {
  encounters: CombatEncounter[];
  updated_at: string;
};

export type CombatantDeleteResult = {
  deleted_combatant_id: string;
  encounter: CombatEncounter;
};

export type SceneStagedDisplayMode =
  | "none"
  | "blackout"
  | "intermission"
  | "scene_title"
  | "active_map"
  | "initiative"
  | "public_snippet";

export type SceneEntityRole = "featured" | "supporting" | "location" | "clue" | "threat" | "other";

export type SceneContextConfig = {
  id: string;
  campaign_id: string;
  scene_id: string;
  active_encounter_id: string | null;
  staged_display_mode: SceneStagedDisplayMode;
  staged_public_snippet_id: string | null;
  created_at: string;
  updated_at: string;
};

export type SceneEntityLink = {
  id: string;
  campaign_id: string;
  scene_id: string;
  entity_id: string;
  role: SceneEntityRole;
  sort_order: number;
  notes: string;
  entity: EntityRecord;
  created_at: string;
  updated_at: string;
};

export type ScenePublicSnippetLink = {
  id: string;
  campaign_id: string;
  scene_id: string;
  public_snippet_id: string;
  sort_order: number;
  snippet: PublicSnippet;
  created_at: string;
  updated_at: string;
};

export type SceneContext = {
  scene: Scene;
  context: SceneContextConfig;
  active_map: SceneMap | null;
  notes: NoteSummary[];
  public_snippets: ScenePublicSnippetLink[];
  entities: SceneEntityLink[];
  active_encounter: CombatEncounter | null;
  updated_at: string;
};

export type PublicInitiativeCombatant = {
  id: string;
  name: string;
  disposition: CombatantDisposition;
  initiative: number | null;
  is_active: boolean;
  portrait_asset_id: string | null;
  portrait_url: string | null;
  public_status: Array<string | { label: string }>;
};

export type Asset = {
  id: string;
  campaign_id: string;
  kind: AssetKind;
  visibility: AssetVisibility;
  name: string;
  mime_type: string;
  byte_size: number;
  checksum: string;
  relative_path: string;
  original_filename: string | null;
  width: number | null;
  height: number | null;
  duration_ms: number | null;
  tags: string[];
  created_at: string;
  updated_at: string;
};

export type MapRecord = {
  terrain?: Terrain;
  id: string;
  campaign_id: string;
  asset_id: string;
  asset_name: string | null;
  asset_visibility: AssetVisibility | null;
  asset_url: string;
  name: string;
  width: number;
  height: number;
  grid_enabled: boolean;
  grid_size_px: number;
  grid_offset_x: number;
  grid_offset_y: number;
  grid_color: string;
  grid_opacity: number;
  created_at: string;
  updated_at: string;
};

export type AssetBatchUploadResult = {
  filename: string;
  asset: Asset | null;
  map: MapRecord | null;
  error: { code: string; message: string } | null;
};

export type AssetBatchUploadResponse = {
  results: AssetBatchUploadResult[];
};

export type BundledGrid = {
  cols: number;
  rows: number;
  feet_per_cell: number;
  px_per_cell: number;
  offset_x: number;
  offset_y: number;
};

export type BundledAssetPack = {
  id: string;
  title: string;
  asset_count: number;
  category_count: number;
  collections: string[];
};

export type BundledMap = {
  terrain?: Terrain;
  id: string;
  pack_id: string;
  title: string;
  collection: string;
  group: string;
  category_key: string;
  category_label: string;
  width: number;
  height: number;
  tags: string[];
  grid: BundledGrid;
};

export type BundledMapCreateResult = {
  asset: Asset;
  map: MapRecord;
  created_asset: boolean;
  created_map: boolean;
};

export type SceneMap = {
  view_3d?: boolean;
  view_relief?: boolean;
  id: string;
  campaign_id: string;
  scene_id: string;
  map_id: string;
  is_active: boolean;
  player_fit_mode: DisplayFitMode;
  player_grid_visible: boolean;
  map: MapRecord;
  created_at: string;
  updated_at: string;
};

export type MapRenderPayload = {
  decor?:string[];
  terrain?: Terrain;
  type: "map";
  scene_map_id: string;
  map_id: string;
  asset_id: string;
  asset_url: string;
  mime_type?: string;
  width: number;
  height: number;
  title: string;
  fit_mode: DisplayFitMode;
  grid: GridSettings;
  fog?: FogPayload;
  tokens?: PublicMapToken[];
};

export type PlayerDisplayMode = "blackout" | "intermission" | "scene_title" | "image" | "map" | "text" | "party" | "initiative";

export type PlayerDisplayState = {
  mode: PlayerDisplayMode;
  title: string | null;
  subtitle: string | null;
  active_campaign_id: string | null;
  active_campaign_name: string | null;
  active_session_id: string | null;
  active_session_title: string | null;
  active_scene_id: string | null;
  active_scene_title: string | null;
  payload: Record<string, unknown>;
  revision: number;
  identify_revision: number;
  identify_until: string | null;
  updated_at: string;
};

export type WorkspaceWidget = {
  id: string;
  scope_type: string;
  scope_id: string | null;
  kind: string;
  title: string;
  x: number;
  y: number;
  width: number;
  height: number;
  z_index: number;
  locked: boolean;
  minimized: boolean;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
};

export type WorkspaceWidgetsResponse = {
  widgets: WorkspaceWidget[];
  updated_at: string;
};

export type WidgetPatch = Partial<
  Pick<WorkspaceWidget, "x" | "y" | "width" | "height" | "z_index" | "locked" | "minimized">
>;

export type StorageArtifact = {
  archive_name: string;
  byte_size: number;
  created_at: string;
  download_url: string | null;
};

export type StorageStatus = {
  profile: string;
  db_path: string;
  asset_dir: string;
  backup_dir: string;
  export_dir: string;
  db_size_bytes: number;
  asset_size_bytes: number;
  latest_backup: StorageArtifact | null;
  latest_export: StorageArtifact | null;
  schema_version: string | null;
  seed_version: string | null;
  expected_seed_version: string;
  private_demo_name_map_active: boolean;
};

export type SessionTranscriptEvent = {
  id: string;
  campaign_id: string;
  session_id: string;
  scene_id: string | null;
  corrects_event_id: string | null;
  event_type: "live_dm_note" | "correction";
  body: string;
  source: string;
  public_safe: boolean;
  order_index: number;
  created_at: string;
  updated_at: string;
  corrected_by_event_id: string | null;
};

export type TranscriptEventsResponse = {
  events: SessionTranscriptEvent[];
  projection: SessionTranscriptEvent[];
  updated_at: string;
};

export type LlmTransport = "chat_completions" | "openai_responses" | "codex";
export type LlmParameterDefinition = { type: "string" | "number" | "integer" | "boolean" | "array"; enum?: unknown[]; minimum?: number; maximum?: number; default?: unknown };
export type LlmParameterCapabilities = {
  model_id: string; transport: LlmTransport; status: "verified" | "unverified" | "partial";
  source: { kind: "provider_live" | "docs_snapshot" | "manual_unverified" | "unavailable"; url: string | null; checked_at: string; message: string };
  parameters: Record<string, LlmParameterDefinition>; defaults: Record<string, unknown>; warnings: string[];
};

export type LlmProviderProfile = {
  id: string;
  label: string;
  vendor: "openai" | "ollama" | "lmstudio" | "kobold" | "openrouter" | "custom";
  transport?: LlmTransport;
  generation_params?: Record<string, unknown>;
  parameter_capabilities?: Record<string, LlmParameterDefinition>;
  base_url: string;
  model_id: string;
  key_source: { type: "none" | "env"; ref: string | null };
  conformance_level: string;
  capabilities: Record<string, unknown>;
  last_probe_result: Record<string, unknown> | null;
  probed_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SessionAiProvider = Pick<LlmProviderProfile, "label" | "vendor" | "base_url" | "model_id" | "key_source" | "conformance_level" | "capabilities" | "generation_params" | "parameter_capabilities"> & {
  provider_profile_id: string;
  transport: LlmTransport;
  bound_at: string;
};

export type LlmProviderChoice = {
  id: "openai_api" | "codex" | "openai_compatible";
  label: string;
  transport: LlmTransport;
  vendor: LlmProviderProfile["vendor"];
  base_url: string;
  key_source: { type: "none" | "env"; ref?: string | null };
  available: boolean;
  status: string;
  message: string;
  default_model_id: string;
  models: string[];
};

export type LlmProviderOptions = { default_model_id: string; choices: LlmProviderChoice[] };
export type CodexDeviceAuth = { attempt_id: string; user_code: string; verification_uri: string; interval: number; expires_at: number };
export type CodexDeviceAuthPoll = { status: "pending" | "connected" | "expired"; interval: number; message: string };

export type LlmProviderProfilesResponse = {
  profiles: LlmProviderProfile[];
  updated_at: string;
};

export type LlmContextPackage = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  scene_id: string | null;
  task_kind: string;
  scope_kind: "campaign" | "session" | "scene";
  visibility_mode: "gm_private" | "public_safe";
  gm_instruction: string;
  source_refs: Array<Record<string, unknown>>;
  rendered_prompt: string;
  source_ref_hash: string;
  source_classes: string[];
  context_options: Record<string, unknown>;
  warnings: Array<Record<string, unknown>>;
  review_status: "unreviewed" | "reviewed";
  reviewed_at: string | null;
  reviewed_by: string | null;
  token_estimate: number;
  created_at: string;
  updated_at: string;
};

export type LlmRun = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  provider_profile_id: string | null;
  context_package_id: string | null;
  parent_run_id: string | null;
  task_kind: string;
  status: "running" | "succeeded" | "failed" | "canceled";
  error_code: string | null;
  error_message: string | null;
  parse_failure_reason: string | null;
  repair_attempted: boolean;
  request_metadata: Record<string, unknown>;
  response_text: string | null;
  normalized_output: Record<string, unknown> | null;
  prompt_tokens_estimate: number | null;
  duration_ms: number | null;
  cancel_requested_at: string | null;
  created_at: string;
  updated_at: string;
};

export type SessionRecap = {
  id: string;
  campaign_id: string;
  session_id: string;
  source_llm_run_id: string | null;
  title: string;
  body_markdown: string;
  evidence_refs: Array<Record<string, unknown>>;
  public_safe: boolean;
  sensitivity_reason: string | null;
  created_at: string;
  updated_at: string;
};

export type SessionRecapsResponse = {
  recaps: SessionRecap[];
  updated_at: string;
};

export type MemoryCandidate = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  source_llm_run_id: string | null;
  source_recap_id: string | null;
  source_planning_marker_id: string | null;
  source_proposal_option_id: string | null;
  status: "draft" | "edited" | "accepted" | "rejected";
  title: string;
  body: string;
  claim_strength: "directly_evidenced" | "strong_inference" | "weak_inference" | "gm_review_required";
  evidence_refs: Array<Record<string, unknown>>;
  validation_errors: string[];
  normalization_warnings: string[];
  normalization_warning_details: Array<Record<string, unknown>>;
  edited_from_candidate_id: string | null;
  applied_memory_entry_id: string | null;
  created_at: string;
  updated_at: string;
};

export type MemoryCandidatesResponse = {
  candidates: MemoryCandidate[];
  updated_at: string;
};

export type CampaignMemoryEntry = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  source_candidate_id: string | null;
  source_planning_marker_id: string | null;
  source_proposal_option_id: string | null;
  title: string;
  body: string;
  evidence_refs: Array<Record<string, unknown>>;
  tags: string[];
  public_safe: boolean;
  sensitivity_reason: string | null;
  created_at: string;
  updated_at: string;
};

export type CampaignMemoryEntriesResponse = {
  entries: CampaignMemoryEntry[];
  updated_at: string;
};

export type BuildRecapResult = {
  run: LlmRun;
  bundle: {
    privateRecap?: { title?: string; bodyMarkdown?: string; keyMoments?: Array<Record<string, unknown>> };
    memoryCandidateDrafts?: Array<Record<string, unknown>>;
    continuityWarnings?: Array<Record<string, unknown>>;
    unresolvedThreads?: string[];
  };
  candidates: MemoryCandidate[];
  rejected_drafts: Array<Record<string, unknown>>;
  verification?: Record<string, unknown> | null;
  verification_run?: LlmRun | null;
};

export type ProposalOption = {
  id: string;
  proposal_set_id: string;
  option_index: number;
  stable_option_key: string;
  title: string;
  summary: string;
  body: string;
  consequences: string;
  reveals: string;
  stays_hidden: string;
  proposed_delta: Record<string, unknown>;
  planning_marker_text: string;
  status: "proposed" | "selected" | "rejected" | "saved_for_later" | "superseded" | "canonized";
  selected_at: string | null;
  canonized_at: string | null;
  active_planning_marker_id: string | null;
  created_at: string;
  updated_at: string;
};

export type PlanningMarker = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  scene_id: string | null;
  source_proposal_option_id: string | null;
  scope_kind: "campaign" | "session" | "scene";
  status: "active" | "expired" | "superseded" | "canonized" | "discarded";
  title: string;
  marker_text: string;
  original_marker_text: string | null;
  lint_warnings: string[];
  provenance: Record<string, unknown>;
  edited_at: string | null;
  edited_from_source: boolean;
  expires_at: string | null;
  canonized_at: string | null;
  canon_memory_entry_id: string | null;
  created_at: string;
  updated_at: string;
};

export type ProposalSetSummary = {
  id: string;
  campaign_id: string;
  session_id: string | null;
  scene_id: string | null;
  llm_run_id: string | null;
  context_package_id: string | null;
  task_kind: string;
  scope_kind: "campaign" | "session" | "scene";
  title: string;
  status: string;
  option_count: number;
  selected_count: number;
  active_marker_count: number;
  rejected_count: number;
  saved_count: number;
  has_warnings: boolean;
  warning_count: number;
  degraded: boolean;
  repair_attempted: boolean;
  created_at: string;
  updated_at: string;
};

export type ProposalSetsResponse = {
  proposal_sets: ProposalSetSummary[];
  updated_at: string;
};

export type ProposalSetDetail = {
  proposal_set: ProposalSetSummary;
  options: ProposalOption[];
  planning_markers: PlanningMarker[];
  run: LlmRun | null;
  context_package: LlmContextPackage | null;
  normalization_warnings: Array<Record<string, unknown>>;
};

export type BuildBranchResult = {
  run: LlmRun;
  proposal_set: ProposalSetDetail | null;
  rejected_options: Array<Record<string, unknown>>;
  warnings: Array<Record<string, unknown>>;
};

export type PlayerSafeRecapResult = {
  run: LlmRun;
  public_snippet_draft: { title: string; bodyMarkdown: string };
  source_draft_hash: string;
  warnings: Array<Record<string, unknown>>;
};

export type PublicSafetyWarning = {
  code: string;
  severity: "low" | "medium" | "high" | string;
  message: string;
  matched_text?: string;
};

export type PublicSafetyWarningScanResult = {
  warnings: PublicSafetyWarning[];
  content_hash: string;
  ack_required: boolean;
};

export type PlanningMarkersResponse = {
  planning_markers: PlanningMarker[];
  updated_at: string;
};

export type EntityAlias = {
  id: string;
  campaign_id: string;
  entity_id: string | null;
  alias_text: string;
  normalized_alias: string;
  language: string | null;
  source: string;
  source_ref: Record<string, unknown> | null;
  confidence: string;
  created_at: string;
  updated_at: string;
};

export type RecallResult = {
  query: string;
  expanded_terms: string[];
  hits: Array<{
    card_id?: string | null;
    source_kind: string;
    source_id: string;
    source_revision: string;
    source_hash?: string | null;
    card_variant?: string | null;
    title: string;
    excerpt: string;
    lane: string;
    visibility: string;
    review_status?: string | null;
    source_status?: string | null;
    claim_role?: string | null;
    score: number;
    match?: { strategy?: string; matched_terms?: string[] } | Record<string, unknown> | null;
    admissibility?: string | null;
  }>;
  policy?: Record<string, unknown>;
  summary?: Record<string, unknown>;
  evidenceCoverage?: "none" | "weak" | "partial" | "sufficient" | string;
  trace?: Record<string, unknown> | null;
  assembly?: Array<Record<string, unknown>>;
};
