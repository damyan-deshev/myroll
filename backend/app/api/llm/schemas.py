from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import time
import unicodedata
import uuid
from typing import Annotated, Any
from urllib.parse import urlparse
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.errors import api_error
from backend.app.db.engine import session_for_settings
from backend.app.db.models import (
    AdventureDependencyCard,
    AdventureDependencyGenerationInput,
    AdventureDependencyGenerationScope,
    AdventureSource,
    AdventureSourceSection,
    AdventureSpineArtifact,
    AdventureSpineArtifactInput,
    AdventureSpineGenerationConfirmation,
    Campaign,
    CampaignMemoryEntry,
    Entity,
    EntityAlias,
    LlmContextPackage,
    LlmProviderProfile,
    LlmRun,
    MemoryCandidate,
    Note,
    PlanningMarker,
    PrepDraftBlock,
    PrepDraftGenerationRun,
    PrepDraftPacket,
    PrepDraftProviderConfirmation,
    PrepContextPacket,
    ProposalOption,
    ProposalSet,
    PublicSnippet,
    SavedPrepBlock,
    SavedSessionPrepBlock,
    Scene,
    ScribeSearchIndex,
    SessionRecap,
    SessionPrepDraftBlock,
    SessionPrepDraftGenerationRun,
    SessionPrepDraftPacket,
    SessionPrepDraftProviderConfirmation,
    SessionTranscriptEvent,
    PrepMergedContextPacket,
)
from backend.app.db.models import Session as CampaignSession
from backend.app.markdown_safety import sanitize_gm_private_markdown
from backend.app.public_safety import (
    SENSITIVITY_REASONS,
    private_reference_terms,
    public_content_hash,
    scan_public_safety_text,
    warning_ack_required,
)
from backend.app.review_rule_packs import PhraseRule, load_phrase_rules
from backend.app.adventure_import import safe_audit_reason, section_has_blocking_flags
from backend.app.scribe_corpus import (
    DEFAULT_LIMIT as RECALL_DEFAULT_LIMIT,
    MAX_LIMIT as RECALL_MAX_LIMIT,
    build_scribe_context_bundle,
    ensure_campaign_corpus_cards_current,
    CorpusUnavailableError,
    RecallPolicyError,
    recall_campaign_corpus,
)
from backend.app.time import utc_now_z
from backend.app.api.routes import (
    _json_load_array as _prep_json_load_array,
    _json_load_object as _prep_json_load_object,
    _mark_prep_merged_context_packets_stale_for_ref,
    _mark_prep_merged_context_packets_stale_for_session,
    _prep_packet_derived_state,
    _prep_merged_packet_derived_state,
)

PROVIDER_VENDORS = {"openai", "ollama", "lmstudio", "kobold", "openrouter", "custom"}

KEY_SOURCE_TYPES = {"none", "env"}

CONFORMANCE_LEVELS = {
    "unverified",
    "level_0_text_only",
    "level_1_json_best_effort",
    "level_2_json_validated",
    "level_3_tool_capable",
}

STRUCTURED_CONFORMANCE = {"level_1_json_best_effort", "level_2_json_validated", "level_3_tool_capable"}

ADVENTURE_SPINE_SECTION_TASK = "adventure.spine.section_summary"

ADVENTURE_SPINE_ROLLUP_GROUP_TASK = "adventure.spine.rollup_group_summary"

ADVENTURE_SPINE_ROLLUP_PART_TASK = "adventure.spine.rollup_part_summary"

ADVENTURE_SPINE_MODULE_TASK = "adventure.spine.module_spine"

ADVENTURE_SPINE_PROMPT_VERSION = "adventure_spine_section_v1"

ADVENTURE_SPINE_SCHEMA_VERSION = "adventure_spine_section_schema_v1"

ADVENTURE_SPINE_ROLLUP_GROUP_PROMPT_VERSION = "adventure_spine_rollup_group_v1"

ADVENTURE_SPINE_ROLLUP_GROUP_SCHEMA_VERSION = "adventure_spine_rollup_group_schema_v1"

ADVENTURE_SPINE_ROLLUP_PART_PROMPT_VERSION = "adventure_spine_rollup_part_v1"

ADVENTURE_SPINE_ROLLUP_PART_SCHEMA_VERSION = "adventure_spine_rollup_part_schema_v1"

ADVENTURE_SPINE_MODULE_PROMPT_VERSION = "adventure_spine_module_v1"

ADVENTURE_SPINE_MODULE_SCHEMA_VERSION = "adventure_spine_module_schema_v1"

ADVENTURE_DEPENDENCY_TASK = "adventure.dependency.suggestions"

ADVENTURE_DEPENDENCY_PROMPT_VERSION = "adventure_dependency_suggestions_v1"

ADVENTURE_DEPENDENCY_SCHEMA_VERSION = "adventure_dependency_suggestions_schema_v1"

ADVENTURE_PREP_DRAFT_TASK = "adventure.prep.draft_blocks"

PREP_DRAFT_PROMPT_VERSION = "adventure_prep_draft_blocks_v1_1"

PREP_DRAFT_SCHEMA_VERSION = "adventure_prep_draft_blocks_v1"

PREP_DRAFT_PROVIDER_VIEW_SCHEMA_VERSION = "prep_draft_provider_view_schema_v1"

PREP_DRAFT_TASK_FAMILY = "prep_draft_from_packet"

PREP_DRAFT_OUTPUT_POLICY = {"maxBlocks": 10}

SESSION_PREP_DRAFT_TASK = "session.prep.draft_blocks"

SESSION_PREP_DRAFT_PROMPT_VERSION = "session_prep_draft_blocks_v1"

SESSION_PREP_DRAFT_SCHEMA_VERSION = "session_prep_draft_blocks_v1"

SESSION_PREP_PROVIDER_VIEW_SCHEMA_VERSION = "session_prep_provider_view_schema_v1"

SESSION_PREP_PROVIDER_VIEW_POLICY_VERSION = "session_prep_provider_view_policy_v1"

SESSION_PREP_DRAFT_TASK_FAMILY = "session_prep_draft_from_merged_packet"

SESSION_PREP_DRAFT_OUTPUT_POLICY = {"maxBlocks": 12}

ADVENTURE_SPINE_ARTIFACT_KINDS = {"section_summary", "chapter_summary", "part_summary", "module_spine"}

ADVENTURE_SPINE_REVIEW_STATUSES = {"generated", "reviewed", "quarantined", "failed"}

ADVENTURE_SPINE_CONFIRMATION_TASK_FAMILIES = {"section_source_text", "derived_rollup", "dependency_suggestions"}

ROLLUP_GROUPING_POLICY_VERSION = "rollup_grouping_v1"

ROLLUP_DEFAULT_PROMPT_CHARS = 80_000

ROLLUP_DEFAULT_GROUP_INPUTS = 50

ROLLUP_DEFAULT_MODULE_INPUTS = 80

DEPENDENCY_GROUP_CARD_CAP = 6

DEPENDENCY_MODULE_CARD_CAP = 8

DEPENDENCY_REQUEST_CARD_CAP = 40

DEPENDENCY_GROUP_FORESHADOW_CAP = 2

DEPENDENCY_MODULE_FORESHADOW_CAP = 3

DEPENDENCY_DIRECTIONS = {"seeds", "enables", "unlocks", "foreshadows", "constrains"}

DEPENDENCY_IMPACTS = {"critical", "important", "optional", "unknown"}

DEPENDENCY_CONFIDENCES = {"low", "medium", "high", "unknown"}

DEPENDENCY_REVIEW_STATUSES = {"suggested", "reviewed", "quarantined", "dismissed"}

DEPENDENCY_INTENTS = {"unknown", "preserve", "adapt", "abandon", "defer"}

PREP_DRAFT_BLOCK_STANCES = {
    "adventure_as_written": "adventure_expectation",
    "blocked_review_note": "review_warning",
    "dependency_warning": "review_warning",
    "foreshadowing_opportunity": "possible_prep_idea",
    "gm_question": "gm_question",
    "speculative_prep": "possible_prep_idea",
}

SAVED_PREP_TYPE_BY_DRAFT_TYPE = {
    "adventure_as_written": "adventure_note",
    "blocked_review_note": "review_warning",
    "dependency_warning": "dependency_note",
    "foreshadowing_opportunity": "foreshadowing_note",
    "gm_question": "gm_question",
    "speculative_prep": "speculative_note",
}

SAVED_PREP_WARNING_TYPES = {"review_warning", "dependency_note", "speculative_note"}

PREP_DRAFT_BLOCK_CAPS = {
    "total": 10,
    "dependency_warning": 3,
    "foreshadowing_opportunity": 2,
    "gm_question": 3,
    "speculative_prep": 2,
}

PREP_DRAFT_FORBIDDEN_FIELDS = {
    "canon_change",
    "progress_change",
    "prep_action",
    "memory_evidence",
    "public_safe",
    "must_preserve",
    "intent",
    "save_to_prep",
    "publish",
    "canon",
    "played_event_claim",
}

SESSION_PREP_DRAFT_BLOCK_STANCES = {
    "session_overview": "prep_overview",
    "strong_start": "prep_opening",
    "scene_prep": "prep_scene",
    "npc_or_faction_focus": "prep_focus",
    "canon_reminder": "campaign_truth_reminder",
    "recap_reminder": "reviewed_summary_reminder",
    "adventure_expectation": "adventure_expectation",
    "planning_option": "planning_option",
    "dependency_warning": "review_warning",
    "conflict_or_review_warning": "review_warning",
    "gm_question": "gm_question",
}

SAVED_SESSION_PREP_TYPE_BY_DRAFT_TYPE = {
    "session_overview": "session_overview_note",
    "strong_start": "strong_start_note",
    "scene_prep": "scene_prep_note",
    "npc_or_faction_focus": "npc_or_faction_note",
    "canon_reminder": "canon_reminder_note",
    "recap_reminder": "recap_reminder_note",
    "adventure_expectation": "adventure_expectation_note",
    "planning_option": "planning_option_note",
    "dependency_warning": "dependency_warning_note",
    "conflict_or_review_warning": "conflict_review_note",
    "gm_question": "gm_question_note",
}

SESSION_PREP_DRAFT_BLOCK_CAPS = {
    "total": 12,
    "scene_prep": 4,
    "gm_question": 3,
    "warning_blocks": 3,
    "planning_option": 2,
    "dependency_warning": 2,
    "canon_reminder": 3,
    "recap_reminder": 3,
    "adventure_expectation": 3,
}

SESSION_PREP_PROVIDER_VIEW_CAPS = {
    "scope_metadata": 1,
    "saved_adventure_prep": 8,
    "campaign_truth_memory": 5,
    "reviewed_recaps": 2,
    "played_evidence": 8,
    "gm_private_notes": 3,
    "planning_markers": 4,
    "merge_diagnostics": 6,
    "max_item_chars": 2500,
}

SESSION_PREP_DRAFT_FORBIDDEN_FIELDS = {
    "canon_change",
    "memory_evidence",
    "progress_change",
    "planning_marker_creation",
    "prep_action",
    "save_to_prep",
    "publish",
    "player_safe",
    "public_safe",
    "played_event_claim",
    "proposed_resolution",
    "resolution",
    "suggestedAction",
    "must_preserve",
    "intent",
    "canon",
}

DEPENDENCY_FORBIDDEN_FIELDS = {
    "canon_change",
    "progress_change",
    "prep_action",
    "memory_evidence",
    "must_preserve",
    "intent",
    "preserve",
    "adapt",
    "abandon",
    "replace",
    "canon",
    "player_safe",
}

ROLLUP_FORBIDDEN_RELATION_FIELDS = {
    "depends_on",
    "dependency",
    "dependencies",
    "unlocks",
    "required_for",
    "requires",
    "preserve",
    "adapt",
    "abandon",
    "breaks",
    "broken_by",
    "failure_mode",
}

CLAIM_STRENGTHS = {"directly_evidenced", "strong_inference", "weak_inference", "gm_review_required"}

MEMORY_ACCEPT_STRENGTHS = {"directly_evidenced", "strong_inference"}

SCOPE_KINDS = {"campaign", "session", "scene"}

SOURCE_CLASSES = {"campaign", "session", "scene", "note", "memory_entry", "planning_marker", "transcript_event", "manual", "public_snippet", "entity"}

PROPOSAL_OPTION_STATUSES = {"proposed", "selected", "rejected", "saved_for_later", "superseded", "canonized"}

PLANNING_MARKER_STATUSES = {"active", "expired", "superseded", "canonized", "discarded"}

CANONISH_MARKER_PATTERNS = (
    r"\bhappened\b",
    r"\bwas\b",
    r"\bwere\b",
    r"\brevealed\b",
    r"\bbetrayed\b",
    r"\bkilled\b",
    r"\bdied\b",
    r"\bmurdered\b",
)

DIRECT_EVIDENCE_REVIEW_WARNING_PHRASES = load_phrase_rules(
    "speculative_language.json",
    "directEvidenceReviewWarnings",
    allowed_codes={"direct_evidence_quote_has_uncertainty_language"},
)


def _trim_required(value: object) -> object:
    if isinstance(value, str):
        return value.strip()
    return value


def _trim_optional(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class TranscriptEventCreate(BaseModel):
    session_id: UUID
    scene_id: UUID | None = None
    body: str = Field(min_length=1, max_length=12000)
    source: str = Field(default="typed", max_length=40)

    @field_validator("body", mode="before")
    @classmethod
    def trim_body(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("source", mode="before")
    @classmethod
    def trim_source(cls, value: object) -> object:
        return _trim_required(value)

class TranscriptCorrectionCreate(BaseModel):
    body: str = Field(min_length=1, max_length=12000)

    @field_validator("body", mode="before")
    @classmethod
    def trim_body(cls, value: object) -> object:
        return _trim_required(value)

class TranscriptEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    campaign_id: str
    session_id: str
    scene_id: str | None
    corrects_event_id: str | None
    event_type: str
    body: str
    source: str
    public_safe: bool
    order_index: int
    created_at: str
    updated_at: str
    corrected_by_event_id: str | None = None

class TranscriptEventsOut(BaseModel):
    events: list[TranscriptEventOut]
    projection: list[TranscriptEventOut]
    updated_at: str

class KeySourceIn(BaseModel):
    type: str = "none"
    ref: str | None = None

class LlmProviderProfileIn(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    vendor: str = "custom"
    base_url: str = Field(min_length=1, max_length=500)
    model_id: str = Field(min_length=1, max_length=200)
    transport: str = "chat_completions"
    generation_params: dict[str, object] = Field(default_factory=dict)
    parameter_capabilities: dict[str, object] | None = None
    key_source: KeySourceIn = Field(default_factory=KeySourceIn)

    @field_validator("label", "vendor", "base_url", "model_id", mode="before")
    @classmethod
    def trim_required(cls, value: object) -> object:
        return _trim_required(value)

class LlmProviderProfilePatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    vendor: str | None = None
    base_url: str | None = Field(default=None, min_length=1, max_length=500)
    model_id: str | None = Field(default=None, min_length=1, max_length=200)
    transport: str | None = None
    generation_params: dict[str, object] | None = None
    parameter_capabilities: dict[str, object] | None = None
    key_source: KeySourceIn | None = None

    @field_validator("label", "vendor", "base_url", "model_id", mode="before")
    @classmethod
    def trim_optional(cls, value: object) -> object:
        return _trim_optional(value)

class LlmProviderProfileOut(BaseModel):
    id: str
    label: str
    vendor: str
    base_url: str
    model_id: str
    transport: str = "chat_completions"
    generation_params: dict[str, object] = Field(default_factory=dict)
    key_source: dict[str, str | None]
    conformance_level: str
    capabilities: dict[str, object]
    last_probe_result: dict[str, object] | None
    probed_at: str | None
    created_at: str
    updated_at: str

class LlmProviderProfilesOut(BaseModel):
    profiles: list[LlmProviderProfileOut]
    updated_at: str

class ProviderTestOut(BaseModel):
    profile: LlmProviderProfileOut
    ok: bool
    conformance_level: str
    message: str
    metadata: dict[str, object]

class ContextPreviewCreate(BaseModel):
    session_id: UUID | None = None
    scene_id: UUID | None = None
    task_kind: str = "session.build_recap"
    scope_kind: str = "session"
    visibility_mode: str = "gm_private"
    gm_instruction: str = Field(default="", max_length=4000)
    include_unshown_public_snippets: bool = False
    excluded_source_refs: list[str] = Field(default_factory=list)

    @field_validator("task_kind", "scope_kind", "visibility_mode", "gm_instruction", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_required(value) if isinstance(value, str) else value

class ContextPackageOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str | None
    scene_id: str | None
    task_kind: str
    scope_kind: str
    visibility_mode: str
    gm_instruction: str
    source_refs: list[dict[str, object]]
    rendered_prompt: str
    source_ref_hash: str
    source_classes: list[str]
    context_options: dict[str, object]
    warnings: list[dict[str, object]]
    review_status: str
    reviewed_at: str | None
    reviewed_by: str | None
    token_estimate: int
    created_at: str
    updated_at: str

class LlmRunOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str | None
    provider_profile_id: str | None
    context_package_id: str | None
    parent_run_id: str | None
    task_kind: str
    status: str
    error_code: str | None
    error_message: str | None
    parse_failure_reason: str | None
    repair_attempted: bool
    request_metadata: dict[str, object]
    response_text: str | None
    normalized_output: dict[str, object] | None
    prompt_tokens_estimate: int | None
    duration_ms: int | None
    cancel_requested_at: str | None
    created_at: str
    updated_at: str

class AdventureSpineArtifactOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    source_section_id: str | None
    llm_run_id: str | None
    provider_profile_id: str | None
    artifact_kind: str
    artifact_scope_key: str
    is_current: bool
    superseded_at: str | None
    review_status: str
    stale: bool
    usable: bool = False
    input_hash: str
    provider_profile_hash: str
    prompt_version: str
    schema_version: str
    source_refs: list[dict[str, object]]
    summary: dict[str, object]
    warnings: list[dict[str, object]]
    last_error_code: str | None = None
    last_error_message: str | None = None
    last_failed_run_id: str | None = None
    created_at: str
    updated_at: str

class AdventureSpineSectionStatusOut(BaseModel):
    section_id: str
    heading: str
    heading_path: list[str]
    review_status: str
    blocking_flags: list[str]
    status: str
    artifact: AdventureSpineArtifactOut | None = None

class AdventureSpineRollupStatusOut(BaseModel):
    scope_key: str
    label: str
    artifact_kind: str
    status: str
    coverage: str
    usable: bool
    coverage_counts: dict[str, int]
    artifact: AdventureSpineArtifactOut | None = None
    latest_failed: dict[str, object] | None = None

class AdventureSpineOut(BaseModel):
    source_id: str
    source_lifecycle_status: str
    provider_profile_id: str | None = None
    provider_profile_hash: str | None = None
    provider_locality: str | None = None
    confirmation_required: bool = False
    rollup_confirmation_required: bool = False
    sections: list[AdventureSpineSectionStatusOut]
    rollup_groups: list[AdventureSpineRollupStatusOut] = Field(default_factory=list)
    part_rollups: list[AdventureSpineRollupStatusOut] = Field(default_factory=list)
    module_spine: AdventureSpineRollupStatusOut | None = None
    coverage: dict[str, object] = Field(default_factory=dict)
    artifacts: list[AdventureSpineArtifactOut]
    updated_at: str

class AdventureSpineGenerateIn(BaseModel):
    provider_profile_id: UUID
    section_ids: list[UUID] = Field(default_factory=list)
    confirm_provider_send: bool = False

class AdventureSpineRollupGenerateIn(BaseModel):
    provider_profile_id: UUID
    scope_keys: list[str] = Field(default_factory=list, max_length=200)
    confirm_provider_send: bool = False

    @field_validator("scope_keys", mode="before")
    @classmethod
    def normalize_scope_keys(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        return [str(item).strip() for item in value if str(item).strip()]

class AdventureSpineGenerateOut(BaseModel):
    source_id: str
    provider_profile_id: str
    provider_profile_hash: str
    provider_locality: str
    generated: list[AdventureSpineArtifactOut]
    skipped: list[dict[str, object]]
    failed: list[dict[str, object]]
    updated_at: str

class AdventureSpineArtifactPatch(BaseModel):
    review_status: str | None = Field(default=None, max_length=40)
    audit_reason: str | None = Field(default=None, max_length=500)

class AdventureDependencyGenerationScopeOut(BaseModel):
    id: str | None = None
    source_id: str
    generation_scope_key: str
    scope_type: str
    status: str
    stale: bool = False
    zero_card_success: bool = False
    card_count: int = 0
    input_hash: str | None = None
    provider_profile_hash: str | None = None
    safe_error_code: str | None = None
    safe_error_message: str | None = None
    latest_failed: dict[str, object] | None = None
    coverage: dict[str, object] = Field(default_factory=dict)
    updated_at: str | None = None

class AdventureDependencyCardOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    generation_scope_id: str | None
    generation_scope_key: str
    llm_run_id: str | None
    fingerprint: str
    version: int
    is_current_suggestion: bool
    superseded_at: str | None
    superseded_by_card_id: str | None
    prior_card_id: str | None
    related_reviewed_card_id: str | None
    review_status: str
    intent: str
    direction: str
    suggested_impact: str
    confidence: str
    stale: bool
    usability: str
    source_anchor: dict[str, object]
    target_anchor: dict[str, object]
    source_refs: list[dict[str, object]]
    explanation: str
    gm_question: str | None
    warnings: list[dict[str, object]]
    created_at: str
    updated_at: str

class AdventureDependenciesOut(BaseModel):
    source_id: str
    source_lifecycle_status: str
    provider_profile_id: str | None = None
    provider_profile_hash: str | None = None
    provider_locality: str | None = None
    confirmation_required: bool = False
    ready: bool = False
    scope_statuses: list[AdventureDependencyGenerationScopeOut]
    cards: list[AdventureDependencyCardOut]
    stale_count: int = 0
    zero_card_warnings: list[dict[str, object]] = Field(default_factory=list)
    coverage: dict[str, object] = Field(default_factory=dict)
    updated_at: str

class AdventureDependencyGenerateIn(BaseModel):
    provider_profile_id: UUID
    scope_keys: list[str] = Field(default_factory=list, max_length=200)
    confirm_provider_send: bool = False

    @field_validator("scope_keys", mode="before")
    @classmethod
    def normalize_scope_keys(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        return [str(item).strip() for item in value if str(item).strip()]

class AdventureDependencyGenerateOut(BaseModel):
    source_id: str
    provider_profile_id: str
    provider_profile_hash: str
    provider_locality: str
    generated: list[AdventureDependencyCardOut]
    updated: list[AdventureDependencyCardOut]
    linked_prior: list[AdventureDependencyCardOut]
    skipped: list[dict[str, object]]
    failed: list[dict[str, object]]
    scope_statuses: list[AdventureDependencyGenerationScopeOut]
    updated_at: str

class AdventureDependencyCardPatch(BaseModel):
    review_status: str | None = Field(default=None, max_length=40)
    intent: str | None = Field(default=None, max_length=40)
    audit_reason: str | None = Field(default=None, max_length=500)

class PrepDraftGenerateIn(BaseModel):
    provider_profile_id: UUID
    confirm_provider_send: bool = False

class PrepDraftGenerationRunOut(BaseModel):
    id: str | None = None
    packet_id: str
    llm_run_id: str | None = None
    provider_profile_id: str | None = None
    packet_hash: str
    provider_view_schema_version: str
    provider_payload_hash: str
    rendered_prompt_hash: str
    prompt_version: str
    schema_version: str
    provider_profile_hash: str
    provider_locality: str
    generation_params: dict[str, object]
    status: str
    safe_error_code: str | None = None
    safe_error_message: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

class PrepDraftBlockOut(BaseModel):
    id: str
    draft_id: str
    block_order: int
    block_type: str
    stance: str
    generated_title: str
    generated_body_markdown: str
    current_title: str
    current_body_markdown: str
    packet_item_ids: list[str]
    source_refs: list[dict[str, object]]
    warnings: list[dict[str, object]]
    status: str
    edit_version: int
    current_content_hash: str
    edited_by: str | None = None
    edited_at: str | None = None
    dismissed_by: str | None = None
    dismissed_at: str | None = None
    audit_reason: str | None = None
    created_at: str
    updated_at: str

class PrepDraftPacketOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    packet_id: str
    generation_run_id: str | None
    llm_run_id: str | None
    provider_profile_id: str | None
    packet_hash: str
    provider_profile_hash: str
    provider_payload_hash: str
    rendered_prompt_hash: str
    prompt_version: str
    schema_version: str
    status: str
    normalization_warnings: list[dict[str, object]]
    packet_current_state: str
    draft_based_on_stale_packet: bool
    draft_based_on_discarded_packet: bool
    usable_for_future_save: bool
    packet_stale_reasons: list[str]
    blocks: list[PrepDraftBlockOut] = Field(default_factory=list)
    created_by: str | None = None
    updated_by: str | None = None
    created_at: str
    updated_at: str

class PrepDraftLatestOut(BaseModel):
    packet_id: str
    draft_exists: bool
    latest_generation_status: str
    latest_generation: PrepDraftGenerationRunOut | None = None
    latest_safe_error_code: str | None = None
    latest_safe_error_message: str | None = None
    latest_usable_draft_id: str | None = None
    latest_usable_draft: PrepDraftPacketOut | None = None
    latest_rerun_failed_preserved_draft: bool = False
    packet_current_state: str
    draft_based_on_stale_packet: bool
    draft_based_on_discarded_packet: bool
    usable_for_future_save: bool
    packet_stale_reasons: list[str]
    updated_at: str

class PrepDraftGenerateOut(PrepDraftLatestOut):
    provider_profile_id: str
    provider_profile_hash: str
    provider_locality: str
    confirmation_required: bool = False

class PrepDraftPacketPatch(BaseModel):
    status: str = Field(max_length=40)

    @field_validator("status", mode="before")
    @classmethod
    def trim_status(cls, value: object) -> object:
        return _trim_required(value)

class PrepDraftBlockPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    body_markdown: str | None = Field(default=None, min_length=1, max_length=20000)
    status: str | None = Field(default=None, max_length=40)
    audit_reason: str | None = Field(default=None, max_length=500)

    @field_validator("title", "body_markdown", "status", "audit_reason", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value)

class SessionPrepDraftGenerateIn(BaseModel):
    provider_profile_id: UUID
    confirm_provider_send: bool = False

class SessionPrepDraftGenerationRunOut(BaseModel):
    id: str | None = None
    merged_packet_id: str
    llm_run_id: str | None = None
    provider_profile_id: str | None = None
    merged_packet_hash: str
    provider_view_schema_version: str
    provider_view_policy_version: str
    provider_payload_hash: str
    rendered_prompt_hash: str
    prompt_version: str
    schema_version: str
    provider_profile_hash: str
    provider_locality: str
    generation_params: dict[str, object]
    status: str
    safe_error_code: str | None = None
    safe_error_message: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

class SessionPrepDraftBlockOut(BaseModel):
    id: str
    draft_id: str
    block_order: int
    block_type: str
    stance: str
    generated_title: str
    generated_body_markdown: str
    current_title: str
    current_body_markdown: str
    merged_packet_item_ids: list[str]
    used_authority_labels: list[str]
    authority_notes: list[dict[str, object]]
    source_refs: list[dict[str, object]]
    warnings: list[dict[str, object]]
    raw_provider_fields: dict[str, object]
    status: str
    edit_version: int
    current_content_hash: str
    redacted: bool
    redaction_reasons: list[str]
    edited_by: str | None = None
    edited_at: str | None = None
    dismissed_by: str | None = None
    dismissed_at: str | None = None
    audit_reason: str | None = None
    created_at: str
    updated_at: str

class SessionPrepDraftPacketOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    session_id: str | None
    scene_id: str | None
    merged_packet_id: str
    generation_run_id: str | None
    llm_run_id: str | None
    provider_profile_id: str | None
    merged_packet_hash: str
    provider_profile_hash: str
    provider_payload_hash: str
    rendered_prompt_hash: str
    prompt_version: str
    schema_version: str
    status: str
    normalization_warnings: list[dict[str, object]]
    redacted: bool
    redaction_reasons: list[str]
    packet_current_state: str
    draft_based_on_stale_packet: bool
    draft_based_on_discarded_packet: bool
    draft_based_on_redacted_packet: bool
    usable_for_future_save: bool
    packet_stale_reasons: list[str]
    usable_block_count: int
    blocks: list[SessionPrepDraftBlockOut] = Field(default_factory=list)
    created_by: str | None = None
    updated_by: str | None = None
    created_at: str
    updated_at: str

class SessionPrepDraftLatestOut(BaseModel):
    merged_packet_id: str
    draft_exists: bool
    latest_generation_status: str
    latest_generation: SessionPrepDraftGenerationRunOut | None = None
    latest_failed_run_id: str | None = None
    latest_safe_error_code: str | None = None
    latest_safe_error_message: str | None = None
    latest_usable_draft_id: str | None = None
    latest_usable_draft: SessionPrepDraftPacketOut | None = None
    previous_draft_preserved: bool = False
    usable_block_count: int = 0
    packet_current_state: str
    draft_based_on_stale_packet: bool
    draft_based_on_discarded_packet: bool
    draft_based_on_redacted_packet: bool
    usable_for_future_save: bool
    packet_stale_reasons: list[str]
    updated_at: str

class SessionPrepDraftGenerateOut(SessionPrepDraftLatestOut):
    provider_profile_id: str
    provider_profile_hash: str
    provider_locality: str
    confirmation_required: bool = False

class SessionPrepDraftPacketPatch(BaseModel):
    status: str = Field(max_length=40)

    @field_validator("status", mode="before")
    @classmethod
    def trim_status(cls, value: object) -> object:
        return _trim_required(value)

class SessionPrepDraftBlockPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=240)
    body_markdown: str | None = Field(default=None, min_length=1, max_length=24000)
    status: str | None = Field(default=None, max_length=40)
    audit_reason: str | None = Field(default=None, max_length=500)

    @field_validator("title", "body_markdown", "status", "audit_reason", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value)

class SavedSessionPrepBlockSelectionIn(BaseModel):
    block_id: UUID
    edit_version: int = Field(ge=1)
    content_hash: str = Field(min_length=32, max_length=128)

    @field_validator("content_hash", mode="before")
    @classmethod
    def trim_hash(cls, value: object) -> object:
        return _trim_required(value)

class SavedSessionPrepBlocksCreateIn(BaseModel):
    blocks: list[SavedSessionPrepBlockSelectionIn] = Field(min_length=1, max_length=20)

class SavedSessionPrepBlockLineageOut(BaseModel):
    source_state: str
    merged_packet_state: str
    draft_status: str
    draft_block_status: str
    draft_block_current_edit_version: int | None = None
    draft_block_current_content_hash: str | None = None
    source_established: bool
    lineage_changed_after_save: bool
    lineage_redacted_or_invalid: bool
    usable_as_saved_prep: bool
    warnings: list[str]

class SavedSessionPrepBlockOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    session_id: str | None
    scene_id: str | None
    merged_packet_id: str
    merged_packet_hash: str
    draft_id: str
    generation_run_id: str | None
    draft_block_id: str
    draft_block_edit_version: int
    draft_block_content_hash: str
    saved_title: str
    saved_body_markdown: str
    saved_session_prep_type: str
    original_block_type: str
    original_stance: str
    merged_packet_item_ids: list[str]
    used_authority_labels: list[str]
    authority_notes: list[dict[str, object]]
    source_refs: list[dict[str, object]]
    warnings: list[dict[str, object]]
    derived_flags: dict[str, object]
    status: str
    redacted: bool
    redaction_reasons: list[str]
    lineage: SavedSessionPrepBlockLineageOut
    saved_by: str | None = None
    saved_at: str
    archived_by: str | None = None
    archived_at: str | None = None
    created_at: str
    updated_at: str

class SavedSessionPrepBlocksOut(BaseModel):
    saved_session_prep_blocks: list[SavedSessionPrepBlockOut]
    updated_at: str

class SavedSessionPrepBlockPatch(BaseModel):
    status: str = Field(max_length=40)

    @field_validator("status", mode="before")
    @classmethod
    def trim_status(cls, value: object) -> object:
        return _trim_required(value)

class SavedPrepBlockSelectionIn(BaseModel):
    block_id: UUID
    edit_version: int = Field(ge=1)
    content_hash: str = Field(min_length=32, max_length=128)

    @field_validator("content_hash", mode="before")
    @classmethod
    def trim_hash(cls, value: object) -> object:
        return _trim_required(value)

class SavedPrepBlocksCreateIn(BaseModel):
    blocks: list[SavedPrepBlockSelectionIn] = Field(min_length=1, max_length=20)

class SavedPrepBlockLineageOut(BaseModel):
    source_state: str
    packet_state: str
    draft_status: str
    draft_block_status: str
    draft_block_current_edit_version: int | None = None
    draft_block_current_content_hash: str | None = None
    source_established: bool
    lineage_stale: bool
    warnings: list[str]

class SavedPrepBlockOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    packet_id: str
    packet_hash: str
    draft_id: str
    draft_block_id: str
    draft_block_edit_version: int
    draft_block_content_hash: str
    saved_title: str
    saved_body_markdown: str
    saved_prep_type: str
    original_block_type: str
    original_stance: str
    packet_item_ids: list[str]
    source_refs: list[dict[str, object]]
    warnings: list[dict[str, object]]
    derived_flags: dict[str, object]
    status: str
    lineage: SavedPrepBlockLineageOut
    saved_by: str | None = None
    saved_at: str
    archived_by: str | None = None
    archived_at: str | None = None
    created_at: str
    updated_at: str

class SavedPrepBlocksOut(BaseModel):
    saved_prep_blocks: list[SavedPrepBlockOut]
    updated_at: str

class SavedPrepBlockPatch(BaseModel):
    status: str = Field(max_length=40)

    @field_validator("status", mode="before")
    @classmethod
    def trim_status(cls, value: object) -> object:
        return _trim_required(value)

class BuildRecapIn(BaseModel):
    session_id: UUID
    provider_profile_id: UUID
    context_package_id: UUID
    verify: bool = False

class BuildPlayerSafeRecapIn(BaseModel):
    session_id: UUID
    provider_profile_id: UUID
    context_package_id: UUID

class PublicSafetyWarningScanIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    body_markdown: str = Field(min_length=1, max_length=20000)

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        return _trim_optional(value)

    @field_validator("body_markdown", mode="before")
    @classmethod
    def trim_body(cls, value: object) -> object:
        return _trim_required(value)

class PublicSafetyWarningScanOut(BaseModel):
    warnings: list[dict[str, object]]
    content_hash: str
    ack_required: bool

class PublicSafetyPatchIn(BaseModel):
    campaign_id: UUID
    public_safe: bool
    sensitivity_reason: str | None = Field(default=None, max_length=80)
    warning_content_hash: str | None = Field(default=None, max_length=128)
    warning_ack_content_hash: str | None = Field(default=None, max_length=128)

    @field_validator("sensitivity_reason", "warning_content_hash", "warning_ack_content_hash", mode="before")
    @classmethod
    def trim_reason(cls, value: object) -> object:
        return _trim_optional(value)

class SaveRecapIn(BaseModel):
    session_id: UUID
    title: str = Field(min_length=1, max_length=200)
    body_markdown: str = Field(min_length=1, max_length=60000)
    source_llm_run_id: UUID | None = None
    evidence_refs: list[dict[str, object]] = Field(default_factory=list)

    @field_validator("title", "body_markdown", mode="before")
    @classmethod
    def trim_required(cls, value: object) -> object:
        return _trim_required(value)

class SessionRecapOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str
    source_llm_run_id: str | None
    title: str
    body_markdown: str
    evidence_refs: list[dict[str, object]]
    public_safe: bool
    sensitivity_reason: str | None
    created_at: str
    updated_at: str

class MemoryCandidateEditIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=12000)

    @field_validator("title", "body", mode="before")
    @classmethod
    def trim_optional(cls, value: object) -> object:
        return _trim_optional(value)

class MemoryCandidateAcceptIn(BaseModel):
    confirm_linked_marker_canonization: bool = False

class MemoryCandidateOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str | None
    source_llm_run_id: str | None
    source_recap_id: str | None
    source_planning_marker_id: str | None
    source_proposal_option_id: str | None
    status: str
    title: str
    body: str
    claim_strength: str
    evidence_refs: list[dict[str, object]]
    validation_errors: list[str]
    normalization_warnings: list[str]
    normalization_warning_details: list[dict[str, object]]
    edited_from_candidate_id: str | None
    applied_memory_entry_id: str | None
    created_at: str
    updated_at: str

class CampaignMemoryEntryOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str | None
    source_candidate_id: str | None
    source_planning_marker_id: str | None
    source_proposal_option_id: str | None
    title: str
    body: str
    evidence_refs: list[dict[str, object]]
    tags: list[str]
    public_safe: bool
    sensitivity_reason: str | None
    created_at: str
    updated_at: str

class MemoryCandidatesOut(BaseModel):
    candidates: list[MemoryCandidateOut]
    updated_at: str

class BuildRecapOut(BaseModel):
    run: LlmRunOut
    bundle: dict[str, object]
    candidates: list[MemoryCandidateOut]
    rejected_drafts: list[dict[str, object]]
    verification: dict[str, object] | None = None
    verification_run: LlmRunOut | None = None

class BuildPlayerSafeRecapOut(BaseModel):
    run: LlmRunOut
    public_snippet_draft: dict[str, str]
    source_draft_hash: str
    warnings: list[dict[str, object]]

class SessionRecapsOut(BaseModel):
    recaps: list[SessionRecapOut]
    updated_at: str

class CampaignMemoryEntriesOut(BaseModel):
    entries: list[CampaignMemoryEntryOut]
    updated_at: str

class EntityAliasIn(BaseModel):
    alias_text: str = Field(min_length=1, max_length=160)
    entity_id: UUID | None = None
    language: str | None = Field(default=None, max_length=20)

    @field_validator("alias_text", "language", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value) if isinstance(value, str) else value

class EntityAliasOut(BaseModel):
    id: str
    campaign_id: str
    entity_id: str | None
    alias_text: str
    normalized_alias: str
    language: str | None
    source: str
    source_ref: dict[str, object] | None
    confidence: str
    created_at: str
    updated_at: str

class RecallIn(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    include_draft: bool = False
    mode: str = Field(default="canon", max_length=40)
    limit: int = Field(default=RECALL_DEFAULT_LIMIT, ge=1, le=RECALL_MAX_LIMIT)
    trace_visibility: str = Field(default="safe", max_length=40)

    @field_validator("query", "mode", "trace_visibility", mode="before")
    @classmethod
    def trim_query(cls, value: object) -> object:
        return _trim_required(value)

class RecallHitOut(BaseModel):
    card_id: str | None = None
    source_kind: str
    source_id: str
    source_revision: str
    source_hash: str | None = None
    card_variant: str | None = None
    title: str
    excerpt: str
    lane: str
    visibility: str
    review_status: str | None = None
    source_status: str | None = None
    claim_role: str | None = None
    score: float
    match: dict[str, object] | None = None
    admissibility: str | None = None

class RecallOut(BaseModel):
    query: str
    expanded_terms: list[str]
    hits: list[RecallHitOut]
    policy: dict[str, object] = Field(default_factory=dict)
    summary: dict[str, object] = Field(default_factory=dict)
    evidenceCoverage: str = "none"
    trace: dict[str, object] | None = None
    assembly: list[dict[str, object]] = Field(default_factory=list)

class BuildBranchIn(BaseModel):
    provider_profile_id: UUID
    context_package_id: UUID

class ProposalOptionOut(BaseModel):
    id: str
    proposal_set_id: str
    option_index: int
    stable_option_key: str
    title: str
    summary: str
    body: str
    consequences: str
    reveals: str
    stays_hidden: str
    proposed_delta: dict[str, object]
    planning_marker_text: str
    status: str
    selected_at: str | None
    canonized_at: str | None
    active_planning_marker_id: str | None = None
    created_at: str
    updated_at: str

class PlanningMarkerOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str | None
    scene_id: str | None
    source_proposal_option_id: str | None
    scope_kind: str
    status: str
    title: str
    marker_text: str
    original_marker_text: str | None
    lint_warnings: list[str]
    provenance: dict[str, object]
    edited_at: str | None
    edited_from_source: bool
    expires_at: str | None
    canonized_at: str | None = None
    canon_memory_entry_id: str | None = None
    created_at: str
    updated_at: str

class ProposalSetSummaryOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str | None
    scene_id: str | None
    llm_run_id: str | None
    context_package_id: str | None
    task_kind: str
    scope_kind: str
    title: str
    status: str
    option_count: int
    selected_count: int
    active_marker_count: int
    rejected_count: int
    saved_count: int
    has_warnings: bool
    warning_count: int
    degraded: bool
    repair_attempted: bool
    created_at: str
    updated_at: str

class ProposalSetsOut(BaseModel):
    proposal_sets: list[ProposalSetSummaryOut]
    updated_at: str

class ProposalSetDetailOut(BaseModel):
    proposal_set: ProposalSetSummaryOut
    options: list[ProposalOptionOut]
    planning_markers: list[PlanningMarkerOut]
    run: LlmRunOut | None
    context_package: ContextPackageOut | None
    normalization_warnings: list[dict[str, object]]

class BuildBranchOut(BaseModel):
    run: LlmRunOut
    proposal_set: ProposalSetDetailOut | None
    rejected_options: list[dict[str, object]]
    warnings: list[dict[str, object]]

class PlanningMarkerCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    marker_text: str = Field(min_length=1, max_length=1000)
    scope_kind: str | None = None
    session_id: UUID | None = None
    scene_id: UUID | None = None
    expires_at: str | None = Field(default=None, max_length=80)
    confirm_warnings: bool = False

    @field_validator("title", "marker_text", "scope_kind", "expires_at", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value) if isinstance(value, str) else value

class PlanningMarkerPatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    marker_text: str | None = Field(default=None, min_length=1, max_length=1000)
    expires_at: str | None = Field(default=None, max_length=80)
    confirm_warnings: bool = False

    @field_validator("title", "marker_text", "expires_at", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value) if isinstance(value, str) else value

class PlanningMarkersOut(BaseModel):
    planning_markers: list[PlanningMarkerOut]
    updated_at: str

__all__ = [name for name in globals() if not name.startswith("__")]
