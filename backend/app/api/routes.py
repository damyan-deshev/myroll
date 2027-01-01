from __future__ import annotations

import uuid
import json
import hashlib
import math
import re
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import bindparam, delete, func, select, text, update
from sqlalchemy.orm import Session

from backend.app import adventure_pack as packs
from backend.app import character_figures, character_sheets, map_search, npc_sheets, terrain, vision
from backend.app.legacy_boards import bavlorna, downfall_lake, witchlight
from backend.app.sight_geometry import imported_plan
from backend.app.api.errors import api_error
from backend.app.asset_store import AssetImportError, resolve_asset_path, store_image_path, store_image_stream
from backend.app.bundled_assets import BundledAssetPackError, BundledMap, find_bundled_map, load_bundled_packs
from backend.app.db.engine import assert_database_ok, session_for_settings
from backend.app.db.meta import get_app_meta, get_schema_version
from backend.app.db.models import (
    AppRuntime,
    AdventureDependencyCard,
    AdventureDependencyGenerationScope,
    AdventureProgressEvent,
    AdventureProgressOverlay,
    AdventureProgressPin,
    AdventureSource,
    AdventureSourceDeletionTombstone,
    AdventureSourceSection,
    AdventureSpineArtifactInput,
    AdventureSpineArtifact,
    Asset,
    Campaign,
    CampaignMap,
    CharacterFigure,
    CombatEncounter,
    Combatant,
    CustomFieldDefinition,
    CustomFieldValue,
    CampaignMemoryEntry,
    Entity,
    LlmRun,
    Note,
    NoteSource,
    PartyTrackerConfig,
    PartyTrackerField,
    PartyTrackerMember,
    PlayerDisplayRuntime,
    PrepDraftBlock,
    PrepDraftGenerationRun,
    PrepDraftPacket,
    PrepDraftProviderConfirmation,
    PrepContextPacket,
    PrepMergedContextPacket,
    PlanningMarker,
    PublicSnippet,
    SavedPrepBlock,
    SavedSessionPrepBlock,
    Scene,
    SceneContext,
    SceneEntityLink,
    SceneMap,
    SceneMapFogMask,
    SceneMapToken,
    ScenePublicSnippetLink,
    ScribeCorpusCard,
    SessionRecap,
    SessionPrepDraftBlock,
    SessionPrepDraftGenerationRun,
    SessionPrepDraftPacket,
    SessionPrepDraftProviderConfirmation,
    SessionTranscriptEvent,
    WorkspaceWidget,
)
from backend.app.adventure_import import (
    BLOCKING_EXTRACTION_FLAGS,
    MAX_ADVENTURE_CORPUS_BODY_CHARS,
    MAX_ADVENTURE_EXCERPT_CHARS,
    MAX_ADVENTURE_PREVIEW_CHARS,
    MAX_ADVENTURE_UPLOAD_BYTES,
    AdventureImportError,
    decode_adventure_bytes,
    hash_text,
    parse_adventure_markdown,
    safe_audit_reason,
    safe_display_text,
    sanitize_adventure_markdown_for_preview,
    sanitize_adventure_query,
    section_has_blocking_flags,
    validate_adventure_suffix,
)
from backend.app.db.models import Session as CampaignSession
from backend.app.db.seed import DEMO_SEED_VERSION, PLAYER_DISPLAY_ID, RUNTIME_ID, SEED_META_KEY
from backend.app.db.seed_ids import deterministic_uuid
from backend.app.fog_store import (
    FogPoint,
    FogRect,
    FogStoreError,
    apply_all,
    apply_brush,
    apply_rect,
    create_hidden_mask,
    fog_relative_path,
    load_mask,
    resolve_fog_path,
    save_mask_atomic,
)
from backend.app.public_safety import (
    private_reference_terms,
    sanitize_public_markdown,
    scan_public_safety_text,
    warning_ack_required,
    warnings_for_storage,
)
from backend.app.storage_export import (
    StorageExportError,
    backup_database,
    create_export_archive,
    directory_size,
    iso_from_timestamp,
    latest_file,
    profile_hint,
)
from backend.app.scribe_corpus import rebuild_campaign_corpus
from backend.app.time import to_utc_z, utc_now, utc_now_z
from backend.app.session_ai import bind_session_provider
from backend.app.workspace_defaults import DEFAULT_WIDGET_IDS, DEFAULT_WORKSPACE_WIDGETS


router = APIRouter()

IMAGE_ASSET_KINDS = {"map_image", "handout_image", "npc_portrait", "item_image", "scene_image", "token_image"}
ASSET_VISIBILITIES = {"private", "public_displayable"}
DISPLAY_FIT_MODES = {"fit", "fill", "stretch", "actual_size"}
TOKEN_VISIBILITIES = {"gm_only", "player_visible", "hidden_until_revealed"}
LABEL_VISIBILITIES = {"gm_only", "player_visible", "hidden"}
TOKEN_SHAPES = {"circle", "square", "portrait", "marker"}
ENTITY_KINDS = {"pc", "npc", "creature", "location", "item", "handout", "faction", "vehicle", "generic"}
ENTITY_VISIBILITIES = {"private", "public_known"}
CUSTOM_FIELD_TYPES = {"short_text", "long_text", "number", "boolean", "select", "multi_select", "radio", "resource", "image"}
PARTY_LAYOUTS = {"compact", "standard", "wide"}
COMBAT_STATUSES = {"active", "paused", "ended"}
COMBAT_DISPOSITIONS = {"pc", "ally", "neutral", "enemy", "hazard", "other"}
SCENE_STAGED_DISPLAY_MODES = {"none", "blackout", "intermission", "scene_title", "active_map", "initiative", "public_snippet"}
NOTE_RECALL_STATUSES = {"private_prep", "scoped_recall_eligible", "archived"}
SCENE_ENTITY_ROLES = {"featured", "supporting", "location", "clue", "threat", "other"}
NOTE_SOURCE_KINDS = {"internal", "imported_markdown"}
SNIPPET_FORMATS = {"markdown"}
MARKDOWN_IMPORT_SUFFIXES = {".md", ".markdown", ".txt"}
MAX_MARKDOWN_IMPORT_BYTES = 2 * 1024 * 1024
ADVENTURE_SOURCE_LIFECYCLES = {"imported", "established", "quarantined", "failed"}
ADVENTURE_SECTION_REVIEW_STATUSES = {"unreviewed", "reviewed", "quarantined"}
ADVENTURE_SECTION_BLOCK_TYPES = {"front_matter", "adventure_section", "appendix_reference", "back_matter", "unknown"}
ADVENTURE_PROGRESS_STAGES = {"unreached", "reached", "current", "cleared", "skipped"}
ADVENTURE_PROGRESS_FLAGS = ("modified", "blocked", "progress_needs_review")
ADVENTURE_PROGRESS_PIN_TYPES = {"pinned_next", "manually_relevant"}
ADVENTURE_JIT_REVIEWED_INTENTS = {"preserve", "adapt", "defer"}
PREP_CONTEXT_PACKET_SCHEMA_VERSION = "prep_context_packet_schema_v1"
PREP_CONTEXT_ELIGIBILITY_POLICY_VERSION = "adventure_progress_eligibility_policy_v1"
PREP_CONTEXT_WINDOW_SCHEMA_VERSION = "adventure_progress_window_schema_v1"
PREP_CONTEXT_PACKET_POLICY_VERSION = "prep_context_packet_policy_v1"
PREP_CONTEXT_PACKET_CAPS_VERSION = "prep_context_packet_caps_v1"
PREP_CONTEXT_PACKET_KIND = "prep_context_preview"
PREP_MERGED_CONTEXT_PACKET_SCHEMA_VERSION = "prep_merged_context_packet_schema_v1"
PREP_MERGED_CONTEXT_PACKET_POLICY_VERSION = "prep_merged_context_policy_v1"
PREP_MERGED_CONTEXT_PACKET_CAPS_VERSION = "prep_merged_context_caps_v1"
PREP_MERGED_CONTEXT_PACKET_KIND = "prep_merged_context_preview"
PREP_CONTEXT_PACKET_CAPS = {
    "max_raw_sections": 6,
    "max_raw_section_chars": 6000,
    "max_total_raw_chars": 24000,
    "max_pinned_next_raw_sections": 3,
    "max_manually_relevant_raw_sections": 3,
    "max_review_required_items": 6,
    "max_progress_metadata_items": 8,
    "max_dependency_cards": 8,
    "max_suggested_dependency_cards": 3,
    "max_optional_foreshadowing_cards": 2,
    "max_excluded_diagnostics": 20,
}
PREP_MERGED_CONTEXT_CAPS = {
    "max_saved_prep": 12,
    "max_memory": 6,
    "max_recaps": 3,
    "max_session_recaps": 2,
    "max_transcript": 12,
    "max_notes": 5,
    "max_planning": 6,
    "max_merge_diagnostics": 12,
    "max_excluded_diagnostics": 20,
    "max_item_chars": 3000,
}
HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
FIELD_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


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


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    created_at: str
    updated_at: str


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("description", mode="before")
    @classmethod
    def trim_description(cls, value: object) -> object:
        return _trim_optional(value)


class StorageArtifactOut(BaseModel):
    archive_name: str
    byte_size: int
    created_at: str
    download_url: str | None = None


class StorageStatusOut(BaseModel):
    profile: str
    db_path: str
    asset_dir: str
    backup_dir: str
    export_dir: str
    db_size_bytes: int
    asset_size_bytes: int
    latest_backup: StorageArtifactOut | None
    latest_export: StorageArtifactOut | None
    schema_version: str | None
    seed_version: str | None
    expected_seed_version: str
    private_demo_name_map_active: bool


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    campaign_id: str
    title: str
    starts_at: str | None
    ended_at: str | None
    last_scene_id: str | None
    prep_notes: str
    recap: str
    open_questions: str
    resume_from: str
    ai_provider: dict[str, object] | None = Field(default=None, validation_alias="ai_provider_json")
    created_at: str
    updated_at: str

    @field_validator("ai_provider", mode="before")
    @classmethod
    def parse_ai_provider(cls, value: object) -> object:
        return json.loads(value) if isinstance(value, str) else value


class SessionCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        return _trim_required(value)


class SessionJournalFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recap: str = ""
    open_questions: str = ""
    resume_from: str = ""


class SessionFinishIn(SessionJournalFields):
    scene_id: UUID | None = None


class SessionPatch(SessionJournalFields):
    title: str = Field(default="", min_length=1, max_length=160)
    prep_notes: str = ""

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        return _trim_required(value)


class SessionStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_id: UUID | None = None


class SessionAiProviderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider_profile_id: UUID
    expected_profile_updated_at: str | None = None


class SceneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    campaign_id: str
    session_id: str | None
    title: str
    summary: str | None
    created_at: str
    updated_at: str


class SceneCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    summary: str | None = Field(default=None, max_length=4000)
    session_id: UUID | None = None

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("summary", mode="before")
    @classmethod
    def trim_summary(cls, value: object) -> object:
        return _trim_optional(value)


class ActivateCampaignIn(BaseModel):
    campaign_id: UUID


class ActivateSessionIn(BaseModel):
    session_id: UUID


class ActivateSceneIn(BaseModel):
    scene_id: UUID


class RuntimeOut(BaseModel):
    active_campaign_id: str | None
    active_campaign_name: str | None
    active_session_id: str | None
    active_session_title: str | None
    active_scene_id: str | None
    active_scene_title: str | None
    updated_at: str


class WorkspaceWidgetOut(BaseModel):
    id: str
    scope_type: str
    scope_id: str | None
    kind: str
    title: str
    x: int
    y: int
    width: int
    height: int
    z_index: int
    locked: bool
    minimized: bool
    config: dict[str, object]
    created_at: str
    updated_at: str


class WorkspaceWidgetsOut(BaseModel):
    widgets: list[WorkspaceWidgetOut]
    updated_at: str


class WorkspaceWidgetPatch(BaseModel):
    x: int | None = Field(default=None, ge=0, le=10000)
    y: int | None = Field(default=None, ge=0, le=10000)
    width: int | None = Field(default=None, ge=220, le=2400)
    height: int | None = Field(default=None, ge=160, le=1800)
    z_index: int | None = Field(default=None, ge=0, le=100000)
    locked: bool | None = None
    minimized: bool | None = None


class ShowSceneTitleIn(BaseModel):
    scene_id: UUID | None = None


class PlayerDisplayOut(BaseModel):
    mode: str
    title: str | None
    subtitle: str | None
    active_campaign_id: str | None
    active_campaign_name: str | None
    active_session_id: str | None
    active_session_title: str | None
    active_scene_id: str | None
    active_scene_title: str | None
    payload: dict[str, object]
    revision: int
    identify_revision: int
    identify_until: str | None
    updated_at: str


class AssetOut(BaseModel):
    id: str
    campaign_id: str
    kind: str
    visibility: str
    name: str
    mime_type: str
    byte_size: int
    checksum: str
    relative_path: str
    original_filename: str | None
    width: int | None
    height: int | None
    duration_ms: int | None
    tags: list[str]
    created_at: str
    updated_at: str


class AssetVisibilityPatch(BaseModel):
    visibility: Literal["private", "public_displayable"]


class ShowImageIn(BaseModel):
    asset_id: UUID
    title: str | None = Field(default=None, max_length=160)
    caption: str | None = Field(default=None, max_length=4000)
    fit_mode: str = "fit"

    @field_validator("title", "caption", mode="before")
    @classmethod
    def trim_copy(cls, value: object) -> object:
        return _trim_optional(value)

    @field_validator("fit_mode", mode="before")
    @classmethod
    def trim_fit_mode(cls, value: object) -> object:
        return _trim_required(value)


class MapOut(BaseModel):
    terrain: str
    id: str
    campaign_id: str
    asset_id: str
    asset_name: str | None
    asset_visibility: str | None
    asset_url: str
    name: str
    width: int
    height: int
    grid_enabled: bool
    grid_size_px: int
    grid_offset_x: float
    grid_offset_y: float
    grid_color: str
    grid_opacity: float
    created_at: str
    updated_at: str


class AssetBatchErrorOut(BaseModel):
    code: str
    message: str


class AssetBatchItemOut(BaseModel):
    filename: str
    asset: AssetOut | None = None
    map: MapOut | None = None
    error: AssetBatchErrorOut | None = None


class AssetBatchUploadOut(BaseModel):
    results: list[AssetBatchItemOut]


class BundledGridOut(BaseModel):
    cols: int
    rows: int
    feet_per_cell: int
    px_per_cell: int
    offset_x: float
    offset_y: float


class BundledPackOut(BaseModel):
    id: str
    title: str
    asset_count: int
    category_count: int
    collections: list[str]


class BundledMapOut(BaseModel):
    terrain: str
    id: str
    pack_id: str
    title: str
    collection: str
    group: str
    category_key: str
    category_label: str
    width: int
    height: int
    tags: list[str]
    grid: BundledGridOut


class BundledMapSearch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str | None = Field(default=None, min_length=1, max_length=300)
    similar_to: str | None = Field(default=None, min_length=1, max_length=240)


class BundledMapMatches(BaseModel):
    available: bool
    indexing: bool
    ids: list[str]


class BundledMapCreate(BaseModel):
    pack_id: str = Field(min_length=1, max_length=160)
    asset_id: str = Field(min_length=1, max_length=240)
    name: str | None = Field(default=None, max_length=160)

    @field_validator("pack_id", "asset_id", mode="before")
    @classmethod
    def trim_required_fields(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("name", mode="before")
    @classmethod
    def trim_optional_name(cls, value: object) -> object:
        return _trim_optional(value)


class BundledMapCreateOut(BaseModel):
    asset: AssetOut
    map: MapOut
    created_asset: bool
    created_map: bool


class MapCreate(BaseModel):
    asset_id: UUID
    name: str | None = Field(default=None, max_length=160)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: object) -> object:
        return _trim_optional(value)


class MapGridPatch(BaseModel):
    grid_enabled: bool | None = None
    grid_size_px: int | None = Field(default=None, ge=4, le=500)
    grid_offset_x: float | None = None
    grid_offset_y: float | None = None
    grid_color: str | None = None
    grid_opacity: float | None = Field(default=None, ge=0, le=1)

    @field_validator("grid_color", mode="before")
    @classmethod
    def trim_color(cls, value: object) -> object:
        return _trim_optional(value)


class SceneMapOut(BaseModel):
    view_3d: bool
    view_relief: bool
    id: str
    campaign_id: str
    scene_id: str
    map_id: str
    is_active: bool
    player_fit_mode: str
    player_grid_visible: bool
    map: MapOut
    created_at: str
    updated_at: str


class SceneMapCreate(BaseModel):
    map_id: UUID
    is_active: bool = False
    player_fit_mode: str = "fit"
    player_grid_visible: bool = True

    @field_validator("player_fit_mode", mode="before")
    @classmethod
    def trim_fit_mode(cls, value: object) -> object:
        return _trim_required(value)


class SceneMapPatch(BaseModel):
    view_3d: bool | None = None
    view_relief: bool | None = None
    player_fit_mode: str | None = None
    player_grid_visible: bool | None = None

    @field_validator("player_fit_mode", mode="before")
    @classmethod
    def trim_fit_mode(cls, value: object) -> object:
        return _trim_optional(value)


class ShowMapIn(BaseModel):
    scene_map_id: UUID | None = None
    resume_terrain: str | None = Field(default=None, max_length=160)


class FogMaskOut(BaseModel):
    id: str
    campaign_id: str
    scene_id: str
    scene_map_id: str
    enabled: bool
    revision: int
    width: int
    height: int
    mask_url: str
    updated_at: str


class FogPointIn(BaseModel):
    x: float
    y: float


class FogRectIn(BaseModel):
    x: float
    y: float
    width: float
    height: float


class FogOperationIn(BaseModel):
    type: str
    rect: FogRectIn | None = None
    points: list[FogPointIn] | None = None
    radius: float | None = None

    @field_validator("type", mode="before")
    @classmethod
    def trim_type(cls, value: object) -> object:
        return _trim_required(value)


class FogOperationsIn(BaseModel):
    operations: list[FogOperationIn] = Field(min_length=1, max_length=16)


class FogOperationResultOut(BaseModel):
    fog: FogMaskOut
    player_display: PlayerDisplayOut | None


class TokenOut(BaseModel):
    carving: character_figures.Design | None = None
    cast_key: str | None = None
    nickname: str | None = None
    surface: str | None
    miniature: terrain.ModelId | Literal["hero"] | None
    id: str
    campaign_id: str
    scene_id: str
    scene_map_id: str
    entity_id: str | None
    asset_id: str | None
    asset_name: str | None
    asset_visibility: str | None
    asset_url: str | None
    name: str
    x: float
    y: float
    width: float
    height: float
    rotation: float
    z_index: int
    visibility: str
    label_visibility: str
    shape: str
    color: str
    border_color: str
    opacity: float
    status: list[dict[str, object]]
    created_at: str
    updated_at: str


class CaseItem(TokenOut):
    scene_id: str | None
    scene_map_id: str | None


class TokensOut(BaseModel):
    version: str
    tokens: list[TokenOut]
    updated_at: str


class TerrainResult(BaseModel):
    board: TokensOut
    route: list[int]  # Kept empty for clients that expect the original response shape.
    player_display: PlayerDisplayOut | None


class Crossing(terrain.BoardRequest):
    map_id: UUID
    passage: str
    token_id: UUID | None = None


class CrossingOut(BaseModel):
    source: TokensOut
    destination: SceneMapOut
    arrivals: TokensOut
    player_display: PlayerDisplayOut | None
    section: str


class TokenMutationOut(BaseModel):
    token: TokenOut
    player_display: PlayerDisplayOut | None


class TokenDeleteOut(BaseModel):
    deleted_token_id: str
    player_display: PlayerDisplayOut | None


class TokenCreate(BaseModel):
    miniature: terrain.ModelId | None = None
    name: str = Field(default="Token", min_length=1, max_length=160)
    x: float | None = None
    y: float | None = None
    width: float = Field(default=70, gt=0, le=1000)
    height: float = Field(default=70, gt=0, le=1000)
    rotation: float = 0
    z_index: int = Field(default=0, ge=-10000, le=10000)
    visibility: str = "gm_only"
    label_visibility: str = "gm_only"
    shape: str = "circle"
    color: str = "#D94841"
    border_color: str = "#FFFFFF"
    opacity: float = Field(default=1, ge=0, le=1)
    asset_id: UUID | None = None
    entity_id: str | None = Field(default=None, max_length=160)
    status: list[dict[str, object]] = Field(default_factory=list, max_length=20)

    @field_validator("name", "visibility", "label_visibility", "shape", "color", "border_color", mode="before")
    @classmethod
    def trim_required_token_fields(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("entity_id", mode="before")
    @classmethod
    def trim_entity_id(cls, value: object) -> object:
        return _trim_optional(value)


class TokenPatch(BaseModel):
    miniature: terrain.ModelId | Literal["hero"] | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    x: float | None = None
    y: float | None = None
    width: float | None = Field(default=None, gt=0, le=1000)
    height: float | None = Field(default=None, gt=0, le=1000)
    rotation: float | None = None
    z_index: int | None = Field(default=None, ge=-10000, le=10000)
    visibility: str | None = None
    label_visibility: str | None = None
    shape: str | None = None
    color: str | None = None
    border_color: str | None = None
    opacity: float | None = Field(default=None, ge=0, le=1)
    asset_id: UUID | None = None
    entity_id: str | None = Field(default=None, max_length=160)
    status: list[dict[str, object]] | None = Field(default=None, max_length=20)

    @field_validator("name", "visibility", "label_visibility", "shape", "color", "border_color", mode="before")
    @classmethod
    def trim_optional_token_fields(cls, value: object) -> object:
        return _trim_optional(value)

    @field_validator("entity_id", mode="before")
    @classmethod
    def trim_entity_id(cls, value: object) -> object:
        return _trim_optional(value)


class EntityOut(BaseModel):
    id: str
    campaign_id: str
    kind: str
    name: str
    display_name: str | None
    visibility: str
    portrait_asset_id: str | None
    portrait_asset_name: str | None
    portrait_asset_visibility: str | None
    tags: list[str]
    notes: str
    field_values: dict[str, object]
    created_at: str
    updated_at: str


class EntitiesOut(BaseModel):
    entities: list[EntityOut]
    updated_at: str


class EntityCreate(BaseModel):
    kind: str = "pc"
    name: str = Field(min_length=1, max_length=160)
    display_name: str | None = Field(default=None, max_length=160)
    visibility: str = "private"
    portrait_asset_id: UUID | None = None
    tags: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=20_000)

    @field_validator("kind", "name", "visibility", mode="before")
    @classmethod
    def trim_required_fields(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("display_name", mode="before")
    @classmethod
    def trim_display_name(cls, value: object) -> object:
        return _trim_optional(value)


class EntityPatch(BaseModel):
    kind: str | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    display_name: str | None = Field(default=None, max_length=160)
    visibility: str | None = None
    portrait_asset_id: UUID | None = None
    tags: list[str] | None = None
    notes: str | None = Field(default=None, max_length=20_000)

    @field_validator("kind", "name", "visibility", mode="before")
    @classmethod
    def trim_required_optional_fields(cls, value: object) -> object:
        return _trim_optional(value)

    @field_validator("display_name", mode="before")
    @classmethod
    def trim_display_name(cls, value: object) -> object:
        return _trim_optional(value)


class CustomFieldDefinitionOut(BaseModel):
    id: str
    campaign_id: str
    key: str
    label: str
    field_type: str
    applies_to: list[str]
    required: bool
    default_value: object | None
    options: list[str]
    public_by_default: bool
    sort_order: int
    created_at: str
    updated_at: str


class CustomFieldsOut(BaseModel):
    fields: list[CustomFieldDefinitionOut]
    updated_at: str


class CustomFieldCreate(BaseModel):
    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=160)
    field_type: str = "short_text"
    applies_to: list[str] = Field(default_factory=lambda: ["pc"])
    required: bool = False
    default_value: object | None = None
    options: list[str] = Field(default_factory=list)
    public_by_default: bool = False
    sort_order: int = Field(default=0, ge=-10000, le=10000)

    @field_validator("key", "label", "field_type", mode="before")
    @classmethod
    def trim_required_fields(cls, value: object) -> object:
        return _trim_required(value)


class CustomFieldPatch(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=160)
    applies_to: list[str] | None = None
    required: bool | None = None
    default_value: object | None = None
    options: list[str] | None = None
    public_by_default: bool | None = None
    sort_order: int | None = Field(default=None, ge=-10000, le=10000)

    @field_validator("label", mode="before")
    @classmethod
    def trim_label(cls, value: object) -> object:
        return _trim_optional(value)


class FieldValuesPatch(BaseModel):
    values: dict[str, object | None] = Field(default_factory=dict)


class PartyMemberOut(BaseModel):
    id: str
    entity_id: str
    sort_order: int
    entity: EntityOut


class PartyFieldOut(BaseModel):
    id: str
    field_definition_id: str
    sort_order: int
    public_visible: bool
    field: CustomFieldDefinitionOut


class PartyTrackerOut(BaseModel):
    id: str
    campaign_id: str
    layout: str
    members: list[PartyMemberOut]
    fields: list[PartyFieldOut]
    updated_at: str


class PartyFieldPatchIn(BaseModel):
    field_definition_id: UUID
    public_visible: bool = False


class PartyTrackerPatch(BaseModel):
    layout: str | None = None
    member_ids: list[UUID] | None = None
    fields: list[PartyFieldPatchIn] | None = None

    @field_validator("layout", mode="before")
    @classmethod
    def trim_layout(cls, value: object) -> object:
        return _trim_optional(value)


class ShowPartyIn(BaseModel):
    campaign_id: UUID | None = None


class CombatantOut(BaseModel):
    cast_key: str | None = None
    id: str
    campaign_id: str
    encounter_id: str
    entity_id: str | None
    token_id: str | None
    name: str
    disposition: str
    initiative: float | None
    order_index: int
    armor_class: int | None
    hp_current: int | None
    hp_max: int | None
    hp_temp: int
    conditions: list[dict[str, object]]
    public_status: list[object]
    notes: str
    public_visible: bool
    is_defeated: bool
    portrait_asset_id: str | None
    portrait_asset_name: str | None
    created_at: str
    updated_at: str


class CombatEncounterOut(BaseModel):
    id: str
    campaign_id: str
    session_id: str | None
    scene_id: str | None
    title: str
    status: str
    round: int
    active_combatant_id: str | None
    combatants: list[CombatantOut]
    created_at: str
    updated_at: str


class CombatEncountersOut(BaseModel):
    encounters: list[CombatEncounterOut]
    updated_at: str


class CombatEncounterCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    session_id: UUID | None = None
    scene_id: UUID | None = None
    status: str = "active"

    @field_validator("title", "status", mode="before")
    @classmethod
    def trim_required_fields(cls, value: object) -> object:
        return _trim_required(value)


class CombatEncounterPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    session_id: UUID | None = None
    scene_id: UUID | None = None
    status: str | None = None
    round: int | None = Field(default=None, ge=1, le=10_000)
    active_combatant_id: UUID | None = None

    @field_validator("title", "status", mode="before")
    @classmethod
    def trim_optional_fields(cls, value: object) -> object:
        return _trim_optional(value)


class CombatantCreate(BaseModel):
    cast_key: str | None = None
    entity_id: UUID | None = None
    token_id: UUID | None = None
    name: str | None = Field(default=None, max_length=160)
    disposition: str | None = None
    initiative: float | None = Field(default=None, ge=-100, le=100)
    armor_class: int | None = Field(default=None, ge=0, le=100)
    hp_current: int | None = Field(default=None, ge=-1000, le=10000)
    hp_max: int | None = Field(default=None, ge=0, le=10000)
    hp_temp: int = Field(default=0, ge=0, le=10000)
    conditions: list[dict[str, object]] = Field(default_factory=list, max_length=20)
    public_status: list[object] = Field(default_factory=list, max_length=12)
    notes: str = Field(default="", max_length=4000)
    public_visible: bool | None = None
    is_defeated: bool = False

    @field_validator("name", "disposition", mode="before")
    @classmethod
    def trim_fields(cls, value: object) -> object:
        return _trim_optional(value)


class CombatantPatch(BaseModel):
    cast_key: str | None = None
    entity_id: UUID | None = None
    token_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    disposition: str | None = None
    initiative: float | None = Field(default=None, ge=-100, le=100)
    order_index: int | None = Field(default=None, ge=0, le=10000)
    armor_class: int | None = Field(default=None, ge=0, le=100)
    hp_current: int | None = Field(default=None, ge=-1000, le=10000)
    hp_max: int | None = Field(default=None, ge=0, le=10000)
    hp_temp: int | None = Field(default=None, ge=0, le=10000)
    conditions: list[dict[str, object]] | None = Field(default=None, max_length=20)
    public_status: list[object] | None = Field(default=None, max_length=12)
    notes: str | None = Field(default=None, max_length=4000)
    public_visible: bool | None = None
    is_defeated: bool | None = None

    @field_validator("name", "disposition", mode="before")
    @classmethod
    def trim_optional_fields(cls, value: object) -> object:
        return _trim_optional(value)


class CombatReorderIn(BaseModel):
    combatant_ids: list[UUID] = Field(min_length=1, max_length=200)


class CombatantDeleteOut(BaseModel):
    deleted_combatant_id: str
    encounter: CombatEncounterOut


class ShowInitiativeIn(BaseModel):
    encounter_id: UUID


class NoteSummaryOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str | None
    session_id: str | None
    scene_id: str | None
    asset_id: str | None
    title: str
    tags: list[str]
    source_label: str | None
    recall_status: str
    created_at: str
    updated_at: str


class NoteOut(NoteSummaryOut):
    private_body: str


class NotesOut(BaseModel):
    notes: list[NoteSummaryOut]
    updated_at: str


class AdventureSourceOut(BaseModel):
    id: str
    campaign_id: str
    title: str
    original_filename: str | None
    lifecycle_status: str
    import_revision: int
    decoded_char_count: int
    section_count: int
    extraction_flags: list[str]
    license_name: str | None
    license_url: str | None
    attribution_text: str | None
    established_at: str | None
    quarantined_at: str | None
    created_at: str
    updated_at: str


class AdventureSourcesOut(BaseModel):
    sources: list[AdventureSourceOut]
    updated_at: str


class AdventureSectionSummaryOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    parent_section_id: str | None
    import_revision: int
    order_index: int
    depth: int
    heading: str
    heading_path: list[str]
    body_hash: str
    start_line: int | None
    end_line: int | None
    block_type: str
    review_status: str
    extraction_flags: list[str]
    corpus_eligible: bool
    blocking_flags: list[str]
    reviewed_at: str | None
    quarantined_at: str | None
    created_at: str
    updated_at: str


class AdventureSourceDetailOut(BaseModel):
    source: AdventureSourceOut
    sections: list[AdventureSectionSummaryOut]
    updated_at: str


class AdventureSectionDetailOut(AdventureSectionSummaryOut):
    body: str
    preview_body: str


class AdventureSectionSearchOut(BaseModel):
    source: AdventureSourceOut
    results: list[dict[str, object]]
    updated_at: str


class AdventureSourcePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    lifecycle_status: str | None = Field(default=None, max_length=40)
    license_name: str | None = Field(default=None, max_length=160)
    license_url: str | None = Field(default=None, max_length=500)
    attribution_text: str | None = Field(default=None, max_length=4000)
    audit_reason: str | None = Field(default=None, max_length=500)

    @field_validator("title", "lifecycle_status", "license_name", "license_url", "attribution_text", "audit_reason", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value)


class AdventureSectionPatch(BaseModel):
    review_status: str | None = Field(default=None, max_length=40)
    block_type: str | None = Field(default=None, max_length=40)
    audit_reason: str | None = Field(default=None, max_length=500)

    @field_validator("review_status", "block_type", "audit_reason", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value)


class AdventureProgressOverlayOut(BaseModel):
    id: str | None = None
    campaign_id: str
    source_id: str
    section_id: str
    stage: str
    modified: bool
    blocked: bool
    progress_needs_review: bool
    import_revision: int
    section_body_hash: str
    stale: bool
    version: int
    updated_by: str | None = None
    updated_at: str | None = None
    created_at: str | None = None


class AdventureProgressPinOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    section_id: str
    pin_type: str
    reason: str | None
    created_by: str | None
    updated_by: str | None
    created_at: str
    updated_at: str


class AdventureProgressEventOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    section_id: str
    overlay_id: str | None
    pin_id: str | None
    action: str
    actor: str | None
    before: dict[str, object]
    after: dict[str, object]
    reason: str | None
    created_at: str


class AdventureEligibilitySectionOut(BaseModel):
    section_id: str
    source_id: str
    heading: str
    heading_path: list[str]
    order_index: int
    stage: str
    pins: list[str]
    flags: dict[str, bool]
    raw_text_eligible: bool
    metadata_only: bool
    blocked_review_required: bool
    diagnostic_only: bool
    foresight_anchor_eligible: bool
    stale_progress: bool
    inclusion_reasons: list[str] = Field(default_factory=list)
    exclusion_reasons: list[str] = Field(default_factory=list)


class AdventureJitDependencyCardOut(BaseModel):
    card_id: str
    generation_scope_key: str
    review_status: str
    intent: str
    direction: str
    suggested_impact: str
    confidence: str
    source_anchor: dict[str, object]
    target_anchor: dict[str, object]
    explanation: str
    gm_question: str | None
    overlap_type: str
    overlap_section_ids: list[str]
    ranking_reasons: list[str]


class AdventureProgressWindowOut(BaseModel):
    local_sections: list[AdventureEligibilitySectionOut]
    review_required_sections: list[AdventureEligibilitySectionOut]
    metadata_only_sections: list[AdventureEligibilitySectionOut]
    diagnostic_only_sections: list[AdventureEligibilitySectionOut]
    stale_progress_sections: list[AdventureEligibilitySectionOut]
    excluded_sections: list[AdventureEligibilitySectionOut]
    foresight_dependency_cards: list[AdventureJitDependencyCardOut]
    overflow_counts: dict[str, int]
    diagnostics: list[dict[str, object]]


class AdventureProgressOut(BaseModel):
    source: AdventureSourceOut
    overlays: list[AdventureProgressOverlayOut]
    pins: list[AdventureProgressPinOut]
    recent_events: list[AdventureProgressEventOut]
    eligibility_window: AdventureProgressWindowOut
    updated_at: str


class AdventureProgressPatch(BaseModel):
    stage: str | None = Field(default=None, max_length=40)
    modified: bool | None = None
    blocked: bool | None = None
    progress_needs_review: bool | None = None
    clear_flags: bool = False
    expected_version: int | None = Field(default=None, ge=1)
    audit_reason: str | None = Field(default=None, max_length=500)

    @field_validator("stage", "audit_reason", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value)


class AdventureProgressPinIn(BaseModel):
    pin_type: str = Field(max_length=40)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("pin_type", "reason", mode="before")
    @classmethod
    def trim_values(cls, value: object) -> object:
        return _trim_optional(value) if value is not None else value


class PrepContextPacketSummaryOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    packet_kind: str
    status: str
    packet_hash: str
    eligibility_window_hash: str
    schema_version: str
    eligibility_policy_version: str
    window_schema_version: str
    policy_version: str
    caps_version: str
    stale: bool
    usable_for_6b1: bool
    stale_reasons: list[str]
    safe_diagnostic_counts: dict[str, object]
    budget_summary: dict[str, object]
    created_by: str | None = None
    updated_by: str | None = None
    created_at: str
    updated_at: str


class PrepContextPacketDetailOut(PrepContextPacketSummaryOut):
    packet: dict[str, object]
    input_refs: dict[str, object]
    included_refs: list[dict[str, object]]
    excluded_diagnostics: list[dict[str, object]]


class PrepContextPacketPatch(BaseModel):
    status: str = Field(max_length=40)

    @field_validator("status", mode="before")
    @classmethod
    def trim_status(cls, value: object) -> object:
        return _trim_required(value)


class PrepMergedContextDefaultsIn(BaseModel):
    recaps: bool = False
    transcript: bool = False
    notes: bool = False
    planning: bool = False


class PrepMergedContextPacketCreate(BaseModel):
    source_id: UUID
    scope_kind: str = Field(max_length=40)
    session_id: UUID | None = None
    scene_id: UUID | None = None
    saved_prep_block_ids: list[UUID] = Field(min_length=1, max_length=12)
    memory_ids: list[UUID] = Field(default_factory=list, max_length=6)
    recap_ids: list[UUID] = Field(default_factory=list, max_length=12)
    planning_marker_ids: list[UUID] = Field(default_factory=list, max_length=12)
    note_ids: list[UUID] = Field(default_factory=list, max_length=12)
    include_scoped_defaults: PrepMergedContextDefaultsIn = Field(default_factory=PrepMergedContextDefaultsIn)
    include_stale_saved_prep: bool = False

    @field_validator("scope_kind", mode="before")
    @classmethod
    def trim_scope_kind(cls, value: object) -> object:
        return _trim_required(value)


class PrepMergedContextPacketSummaryOut(BaseModel):
    id: str
    campaign_id: str
    source_id: str
    session_id: str | None
    scene_id: str | None
    packet_kind: str
    scope_kind: str
    status: str
    packet_hash: str
    scope_hash: str
    selection_hash: str
    lane_hashes: dict[str, object]
    schema_version: str
    policy_version: str
    caps_version: str
    stale: bool
    usable_for_6b4: bool
    stale_reasons: list[str]
    redacted: bool
    original_packet_hash: str | None
    current_redacted_packet_hash: str | None
    redaction_reasons: list[str]
    safe_diagnostic_counts: dict[str, object]
    budget_summary: dict[str, object]
    created_by: str | None = None
    updated_by: str | None = None
    created_at: str
    updated_at: str


class PrepMergedContextPacketDetailOut(PrepMergedContextPacketSummaryOut):
    packet: dict[str, object]
    input_refs: dict[str, object]
    included_refs: list[dict[str, object]]
    merge_diagnostics: list[dict[str, object]]
    excluded_diagnostics: list[dict[str, object]]


class PrepMergedContextPacketPatch(BaseModel):
    status: str = Field(max_length=40)

    @field_validator("status", mode="before")
    @classmethod
    def trim_status(cls, value: object) -> object:
        return _trim_required(value)


class NoteCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    private_body: str = Field(default="", max_length=200_000)
    tags: list[str] = Field(default_factory=list)
    session_id: UUID | None = None
    scene_id: UUID | None = None
    asset_id: UUID | None = None
    recall_status: str = "private_prep"

    @field_validator("title", "recall_status", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        return _trim_required(value)


class NotePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    private_body: str | None = Field(default=None, max_length=200_000)
    tags: list[str] | None = None
    session_id: UUID | None = None
    scene_id: UUID | None = None
    asset_id: UUID | None = None
    recall_status: str | None = None

    @field_validator("title", "recall_status", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        return _trim_optional(value)


class PublicSnippetOut(BaseModel):
    id: str
    campaign_id: str
    note_id: str | None
    title: str | None
    body: str
    format: str
    creation_source: str
    source_llm_run_id: str | None
    source_draft_hash: str | None
    safety_warnings: list[dict[str, object]]
    last_published_at: str | None
    publication_count: int
    created_at: str
    updated_at: str


class PublicSnippetsOut(BaseModel):
    snippets: list[PublicSnippetOut]
    updated_at: str


class PublicSnippetCreate(BaseModel):
    note_id: UUID | None = None
    title: str | None = Field(default=None, max_length=160)
    body: str = Field(min_length=1, max_length=8000)
    format: str = "markdown"
    creation_source: str = "manual"
    source_llm_run_id: UUID | None = None
    source_draft_hash: str | None = Field(default=None, max_length=128)
    warning_content_hash: str | None = Field(default=None, max_length=128)
    warning_ack_content_hash: str | None = Field(default=None, max_length=128)

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        return _trim_optional(value)

    @field_validator("body", "format", "creation_source", mode="before")
    @classmethod
    def trim_required_fields(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("source_draft_hash", "warning_content_hash", "warning_ack_content_hash", mode="before")
    @classmethod
    def trim_optional_fields(cls, value: object) -> object:
        return _trim_optional(value)


class PublicSnippetPatch(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    body: str | None = Field(default=None, min_length=1, max_length=8000)
    format: str | None = None
    warning_content_hash: str | None = Field(default=None, max_length=128)
    warning_ack_content_hash: str | None = Field(default=None, max_length=128)

    @field_validator("title", "body", "format", "warning_content_hash", "warning_ack_content_hash", mode="before")
    @classmethod
    def trim_fields(cls, value: object) -> object:
        return _trim_optional(value)


class ShowSnippetIn(BaseModel):
    snippet_id: UUID


class SceneContextConfigOut(BaseModel):
    id: str
    campaign_id: str
    scene_id: str
    active_encounter_id: str | None
    staged_display_mode: str
    staged_public_snippet_id: str | None
    created_at: str
    updated_at: str


class SceneEntityLinkOut(BaseModel):
    id: str
    campaign_id: str
    scene_id: str
    entity_id: str
    role: str
    sort_order: int
    notes: str
    entity: EntityOut
    created_at: str
    updated_at: str


class ScenePublicSnippetLinkOut(BaseModel):
    id: str
    campaign_id: str
    scene_id: str
    public_snippet_id: str
    sort_order: int
    snippet: PublicSnippetOut
    created_at: str
    updated_at: str


class SceneContextOut(BaseModel):
    scene: SceneOut
    context: SceneContextConfigOut
    active_map: SceneMapOut | None
    notes: list[NoteSummaryOut]
    public_snippets: list[ScenePublicSnippetLinkOut]
    entities: list[SceneEntityLinkOut]
    active_encounter: CombatEncounterOut | None
    updated_at: str


class SceneContextPatch(BaseModel):
    active_encounter_id: UUID | None = None
    staged_display_mode: str | None = None
    staged_public_snippet_id: UUID | None = None

    @field_validator("staged_display_mode", mode="before")
    @classmethod
    def trim_display_mode(cls, value: object) -> object:
        return _trim_optional(value)


class SceneEntityLinkCreate(BaseModel):
    entity_id: UUID
    role: str = "supporting"
    sort_order: int = Field(default=0, ge=0, le=10000)
    notes: str = Field(default="", max_length=2000)

    @field_validator("role", mode="before")
    @classmethod
    def trim_role(cls, value: object) -> object:
        return _trim_required(value)

    @field_validator("notes", mode="before")
    @classmethod
    def trim_notes(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class ScenePublicSnippetLinkCreate(BaseModel):
    public_snippet_id: UUID
    sort_order: int = Field(default=0, ge=0, le=10000)


def get_db(request: Request):
    yield from session_for_settings(request.app.state.settings)


DbSession = Annotated[Session, Depends(get_db)]


def _new_id() -> str:
    return str(uuid.uuid4())


def _require_campaign(db: Session, campaign_id: UUID | str) -> Campaign:
    campaign = db.get(Campaign, str(campaign_id))
    if campaign is None:
        raise api_error(404, "campaign_not_found", "Campaign not found")
    return campaign


def _require_session(db: Session, session_id: UUID | str) -> CampaignSession:
    session = db.get(CampaignSession, str(session_id))
    if session is None:
        raise api_error(404, "session_not_found", "Session not found")
    return session


def _require_scene(db: Session, scene_id: UUID | str) -> Scene:
    scene = db.get(Scene, str(scene_id))
    if scene is None:
        raise api_error(404, "scene_not_found", "Scene not found")
    return scene


def _require_asset(db: Session, asset_id: UUID | str) -> Asset:
    asset = db.get(Asset, str(asset_id))
    if asset is None:
        raise api_error(404, "asset_not_found", "Asset not found")
    return asset


def _require_map(db: Session, map_id: UUID | str) -> CampaignMap:
    campaign_map = db.get(CampaignMap, str(map_id))
    if campaign_map is None:
        raise api_error(404, "map_not_found", "Map not found")
    return campaign_map


def _require_scene_map(db: Session, scene_map_id: UUID | str) -> SceneMap:
    scene_map = db.get(SceneMap, str(scene_map_id))
    if scene_map is None:
        raise api_error(404, "scene_map_not_found", "Scene map not found")
    return scene_map


def _require_fog_mask(db: Session, fog_mask_id: UUID | str) -> SceneMapFogMask:
    fog = db.get(SceneMapFogMask, str(fog_mask_id))
    if fog is None:
        raise api_error(404, "fog_mask_not_found", "Fog mask not found")
    return fog


def _require_token(db: Session, token_id: UUID | str) -> SceneMapToken:
    token = db.get(SceneMapToken, str(token_id))
    if token is None or token.boxed_unit is not None:
        raise api_error(404, "token_not_found", "Token not found")
    return token


def _require_note(db: Session, note_id: UUID | str) -> Note:
    note = db.get(Note, str(note_id))
    if note is None:
        raise api_error(404, "note_not_found", "Note not found")
    return note


def _request_actor(request: Request | None) -> str:
    if request is None:
        return "local_gm"
    actor = request.headers.get("x-myroll-actor") or request.headers.get("x-myroll-user") or "local_gm"
    return safe_display_text(actor, fallback="local_gm", limit=80)


def _require_gm_request(request: Request) -> str:
    # Local-first trust model: absent a multi-user auth layer, same-origin/local
    # requests are treated as GM. The role headers only prevent explicit
    # player/viewer surfaces from calling GM-private adventure APIs.
    role = (request.headers.get("x-myroll-role") or request.headers.get("x-myroll-actor-role") or "gm").strip().lower()
    if role in {"player", "observer", "viewer"}:
        raise api_error(403, "gm_role_required", "Adventure sources are GM-private")
    return _request_actor(request)


def _require_adventure_source(db: Session, source_id: UUID | str, campaign_id: UUID | str | None = None) -> AdventureSource:
    source = db.get(AdventureSource, str(source_id))
    if source is None:
        raise api_error(404, "adventure_source_not_found", "Adventure source not found")
    if campaign_id is not None and source.campaign_id != str(campaign_id):
        raise api_error(404, "adventure_source_not_found", "Adventure source not found")
    return source


def _require_adventure_section(db: Session, section_id: UUID | str, campaign_id: UUID | str | None = None) -> AdventureSourceSection:
    section = db.get(AdventureSourceSection, str(section_id))
    if section is None:
        raise api_error(404, "adventure_section_not_found", "Adventure section not found")
    if campaign_id is not None and section.campaign_id != str(campaign_id):
        raise api_error(404, "adventure_section_not_found", "Adventure section not found")
    return section


def _require_public_snippet(db: Session, snippet_id: UUID | str) -> PublicSnippet:
    snippet = db.get(PublicSnippet, str(snippet_id))
    if snippet is None:
        raise api_error(404, "public_snippet_not_found", "Public snippet not found")
    return snippet


def _require_entity(db: Session, entity_id: UUID | str) -> Entity:
    entity = db.get(Entity, str(entity_id))
    if entity is None:
        raise api_error(404, "entity_not_found", "Entity not found")
    return entity


def _require_custom_field(db: Session, field_id: UUID | str) -> CustomFieldDefinition:
    field = db.get(CustomFieldDefinition, str(field_id))
    if field is None:
        raise api_error(404, "custom_field_not_found", "Custom field not found")
    return field


def _require_combat_encounter(db: Session, encounter_id: UUID | str) -> CombatEncounter:
    encounter = db.get(CombatEncounter, str(encounter_id))
    if encounter is None:
        raise api_error(404, "combat_encounter_not_found", "Combat encounter not found")
    return encounter


def _require_combatant(db: Session, combatant_id: UUID | str) -> Combatant:
    combatant = db.get(Combatant, str(combatant_id))
    if combatant is None:
        raise api_error(404, "combatant_not_found", "Combatant not found")
    return combatant


def _require_scene_entity_link(db: Session, link_id: UUID | str) -> SceneEntityLink:
    link = db.get(SceneEntityLink, str(link_id))
    if link is None:
        raise api_error(404, "scene_entity_link_not_found", "Scene entity link not found")
    return link


def _require_scene_public_snippet_link(db: Session, link_id: UUID | str) -> ScenePublicSnippetLink:
    link = db.get(ScenePublicSnippetLink, str(link_id))
    if link is None:
        raise api_error(404, "scene_public_snippet_link_not_found", "Scene public snippet link not found")
    return link


def _require_image_asset_kind(kind: str) -> str:
    if kind not in IMAGE_ASSET_KINDS:
        raise api_error(400, "invalid_asset_kind", "Asset kind must be an image kind")
    return kind


def _require_asset_visibility(visibility: str) -> str:
    if visibility not in ASSET_VISIBILITIES:
        raise api_error(400, "invalid_asset_visibility", "Asset visibility is invalid")
    return visibility


def _require_fit_mode(value: str) -> str:
    if value not in DISPLAY_FIT_MODES:
        raise api_error(400, "invalid_fit_mode", "Fit mode is invalid")
    return value


def _normalize_hex_color(value: str) -> str:
    color = value.strip()
    if not HEX_COLOR_RE.fullmatch(color):
        raise api_error(400, "invalid_grid_color", "Grid color must be a hex color")
    hex_value = color[1:]
    if len(hex_value) == 3:
        hex_value = "".join(character * 2 for character in hex_value)
    return f"#{hex_value.upper()}"


def _normalize_token_color(value: str) -> str:
    try:
        return _normalize_hex_color(value)
    except Exception as error:
        if getattr(error, "status_code", None) == 400:
            raise api_error(400, "invalid_token_color", "Token color must be a hex color") from error
        raise


def _require_finite(value: float, code: str, message: str) -> float:
    if not math.isfinite(value):
        raise api_error(400, code, message)
    return value


def _normalize_rotation(value: float) -> float:
    rotation = _require_finite(float(value), "invalid_token_rotation", "Token rotation must be finite")
    return rotation % 360


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _require_token_visibility(value: str) -> str:
    if value not in TOKEN_VISIBILITIES:
        raise api_error(400, "invalid_token_visibility", "Token visibility is invalid")
    return value


def _require_label_visibility(value: str) -> str:
    if value not in LABEL_VISIBILITIES:
        raise api_error(400, "invalid_label_visibility", "Token label visibility is invalid")
    return value


def _require_token_shape(value: str) -> str:
    if value not in TOKEN_SHAPES:
        raise api_error(400, "invalid_token_shape", "Token shape is invalid")
    return value


def _clean_asset_name(value: str | None, fallback: str | None) -> str:
    name = (value or "").strip()
    if not name and fallback:
        name = Path(fallback).stem.strip()
    if not name:
        name = "Image asset"
    return name[:160]


def _normalize_tags(tags: list[str] | str | None) -> list[str]:
    values = tags.split(",") if isinstance(tags, str) else tags or []
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in values:
        tag = str(raw).strip()
        if not tag:
            continue
        tag = tag[:64]
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(tag)
        if len(normalized) >= 30:
            break
    return normalized


def _parse_tags_json(value: str | None) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(tag) for tag in parsed if isinstance(tag, str)]


def _parse_json_list(value: str | None) -> list[dict[str, object]]:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [item for item in parsed if isinstance(item, dict)]


def _normalize_public_status(value: list[object] | None) -> list[object]:
    normalized: list[object] = []
    for item in value or []:
        if isinstance(item, str):
            label = item.strip()
        elif isinstance(item, dict) and set(item.keys()) <= {"label"} and isinstance(item.get("label"), str):
            label = str(item["label"]).strip()
        else:
            raise api_error(400, "invalid_public_status", "Public status accepts only strings or { label } objects")
        if not label:
            continue
        if len(label) > 80:
            raise api_error(400, "invalid_public_status", "Public status labels must be 80 characters or fewer")
        normalized.append({"label": label} if isinstance(item, dict) else label)
        if len(normalized) >= 12:
            break
    return normalized


def _parse_public_status_json(value: str | None) -> list[object]:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    return _normalize_public_status(parsed if isinstance(parsed, list) else [])


def _note_source_id(campaign_id: str, kind: str, name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:note-source:{campaign_id}:{kind}:{name}"))


def _require_snippet_format(value: str) -> str:
    if value not in SNIPPET_FORMATS:
        raise api_error(400, "invalid_snippet_format", "Snippet format is invalid")
    return value


def _require_note_recall_status(value: str) -> str:
    if value not in NOTE_RECALL_STATUSES:
        raise api_error(400, "invalid_note_recall_status", "Note recall status is invalid")
    return value


def _validate_public_snippet_provenance(
    db: Session,
    *,
    campaign_id: str,
    payload: PublicSnippetCreate,
) -> tuple[str, str | None, str | None, list[dict[str, str]]]:
    creation_source = payload.creation_source or "manual"
    if creation_source not in {"manual", "llm_scribe"}:
        raise api_error(400, "invalid_snippet_creation_source", "Public snippet creation source is invalid")

    source_run_id = str(payload.source_llm_run_id) if payload.source_llm_run_id else None
    if source_run_id is not None and creation_source != "llm_scribe":
        raise api_error(400, "invalid_snippet_creation_source", "LLM source run requires llm_scribe creation source")
    if creation_source == "llm_scribe":
        if source_run_id is None:
            raise api_error(400, "source_llm_run_required", "LLM-sourced snippets require a source run")
        run = db.get(LlmRun, source_run_id)
        if run is None or run.campaign_id != campaign_id:
            raise api_error(400, "source_llm_run_campaign_mismatch", "Source run does not belong to campaign")
        if not run.task_kind.startswith("session.player_safe_recap") or run.status != "succeeded":
            raise api_error(400, "source_llm_run_invalid", "Source run is not a successful player-safe recap run")
        safety_warnings = _validate_public_snippet_text_safety(
            db,
            campaign_id=campaign_id,
            title=payload.title,
            body=payload.body,
            warning_content_hash=payload.warning_content_hash,
            warning_ack_content_hash=payload.warning_ack_content_hash,
        )
        return creation_source, source_run_id, payload.source_draft_hash, safety_warnings

    return "manual", None, None, []


def _validate_public_snippet_text_safety(
    db: Session,
    *,
    campaign_id: str,
    title: str | None,
    body: str,
    warning_content_hash: str | None,
    warning_ack_content_hash: str | None,
) -> list[dict[str, str]]:
    warnings, content_hash = scan_public_safety_text(
        title=title,
        body_markdown=body,
        private_terms=private_reference_terms(db, campaign_id),
    )
    if warning_content_hash != content_hash:
        raise api_error(409, "public_safety_scan_stale", "Public-safety warning scan must match the submitted text")
    if warning_ack_required(warnings) and warning_ack_content_hash != content_hash:
        raise api_error(409, "public_safety_ack_required", "Public-safety warnings must be acknowledged for this exact text")
    return warnings_for_storage(warnings)


def _note_source_if_missing(db: Session, campaign_id: str, *, kind: str, name: str, now: str) -> NoteSource:
    source_id = _note_source_id(campaign_id, kind, name)
    source = db.get(NoteSource, source_id)
    if source is not None:
        return source
    source = NoteSource(
        id=source_id,
        campaign_id=campaign_id,
        kind=kind,
        name=name[:160],
        readonly=False,
        created_at=now,
        updated_at=now,
    )
    db.add(source)
    db.flush()
    return source


def _validate_note_links(
    db: Session,
    campaign_id: str,
    *,
    session_id: UUID | str | None,
    scene_id: UUID | str | None,
    asset_id: UUID | str | None,
) -> tuple[str | None, str | None, str | None]:
    resolved_session_id = str(session_id) if session_id is not None else None
    resolved_scene_id = str(scene_id) if scene_id is not None else None
    resolved_asset_id = str(asset_id) if asset_id is not None else None
    if resolved_session_id is not None:
        session = _require_session(db, resolved_session_id)
        if session.campaign_id != campaign_id:
            raise api_error(400, "session_campaign_mismatch", "Session does not belong to campaign")
    if resolved_scene_id is not None:
        scene = _require_scene(db, resolved_scene_id)
        if scene.campaign_id != campaign_id:
            raise api_error(400, "scene_campaign_mismatch", "Scene does not belong to campaign")
    if resolved_asset_id is not None:
        asset = _require_asset(db, resolved_asset_id)
        if asset.campaign_id != campaign_id:
            raise api_error(400, "asset_campaign_mismatch", "Asset does not belong to campaign")
    return resolved_session_id, resolved_scene_id, resolved_asset_id


def _note_summary_out(note: Note) -> NoteSummaryOut:
    return NoteSummaryOut(
        id=note.id,
        campaign_id=note.campaign_id,
        source_id=note.source_id,
        session_id=note.session_id,
        scene_id=note.scene_id,
        asset_id=note.asset_id,
        title=note.title,
        tags=_parse_tags_json(note.tags_json),
        source_label=note.source_label,
        recall_status=note.recall_status,
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


def _json_load_list(value: str | None) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed]


def _json_load_object(value: str | None) -> dict[str, object]:
    try:
        parsed = json.loads(value or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _json_load_array(value: str | None) -> list[object]:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def _json_dump_safe(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _adventure_source_out(source: AdventureSource) -> AdventureSourceOut:
    return AdventureSourceOut(
        id=source.id,
        campaign_id=source.campaign_id,
        title=source.title,
        original_filename=source.original_filename,
        lifecycle_status=source.lifecycle_status,
        import_revision=source.import_revision,
        decoded_char_count=source.decoded_char_count,
        section_count=source.section_count,
        extraction_flags=_json_load_list(source.extraction_flags_json),
        license_name=source.license_name,
        license_url=source.license_url,
        attribution_text=source.attribution_text,
        established_at=source.established_at,
        quarantined_at=source.quarantined_at,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def _adventure_section_flags(section: AdventureSourceSection) -> list[str]:
    return _json_load_list(section.extraction_flags_json)


def _adventure_section_blocking_flags(section: AdventureSourceSection) -> list[str]:
    return sorted(set(_adventure_section_flags(section)) & BLOCKING_EXTRACTION_FLAGS)


def _adventure_section_corpus_eligible(db: Session, section: AdventureSourceSection) -> bool:
    source = db.get(AdventureSource, section.source_id)
    return bool(
        source is not None
        and source.lifecycle_status == "established"
        and section.review_status == "reviewed"
        and not section_has_blocking_flags(section.extraction_flags_json)
        and len(section.body) <= MAX_ADVENTURE_CORPUS_BODY_CHARS
    )


def _adventure_section_summary_out(db: Session, section: AdventureSourceSection) -> AdventureSectionSummaryOut:
    return AdventureSectionSummaryOut(
        id=section.id,
        campaign_id=section.campaign_id,
        source_id=section.source_id,
        parent_section_id=section.parent_section_id,
        import_revision=section.import_revision,
        order_index=section.order_index,
        depth=section.depth,
        heading=section.heading,
        heading_path=_json_load_list(section.heading_path_json),
        body_hash=section.body_hash,
        start_line=section.start_line,
        end_line=section.end_line,
        block_type=section.block_type,
        review_status=section.review_status,
        extraction_flags=_adventure_section_flags(section),
        corpus_eligible=_adventure_section_corpus_eligible(db, section),
        blocking_flags=_adventure_section_blocking_flags(section),
        reviewed_at=section.reviewed_at,
        quarantined_at=section.quarantined_at,
        created_at=section.created_at,
        updated_at=section.updated_at,
    )


def _adventure_section_detail_out(db: Session, section: AdventureSourceSection) -> AdventureSectionDetailOut:
    summary = _adventure_section_summary_out(db, section).model_dump()
    return AdventureSectionDetailOut(
        **summary,
        body=section.body,
        preview_body=sanitize_adventure_markdown_for_preview(section.body),
    )


def _validate_adventure_progress_stage(value: str) -> str:
    if value not in ADVENTURE_PROGRESS_STAGES:
        raise api_error(400, "invalid_adventure_progress_stage", "Adventure progress stage is invalid")
    return value


def _validate_adventure_progress_pin_type(value: str) -> str:
    if value not in ADVENTURE_PROGRESS_PIN_TYPES:
        raise api_error(400, "invalid_adventure_progress_pin_type", "Adventure progress pin type is invalid")
    return value


def _progress_flags(overlay: AdventureProgressOverlay | None) -> dict[str, bool]:
    return {
        "modified": bool(overlay.modified) if overlay is not None else False,
        "blocked": bool(overlay.blocked) if overlay is not None else False,
        "progress_needs_review": bool(overlay.progress_needs_review) if overlay is not None else False,
    }


def _progress_overlay_state(overlay: AdventureProgressOverlay | None, section: AdventureSourceSection) -> dict[str, object]:
    return {
        "id": overlay.id if overlay is not None else None,
        "stage": overlay.stage if overlay is not None else "unreached",
        "modified": bool(overlay.modified) if overlay is not None else False,
        "blocked": bool(overlay.blocked) if overlay is not None else False,
        "progress_needs_review": bool(overlay.progress_needs_review) if overlay is not None else False,
        "import_revision": overlay.import_revision if overlay is not None else section.import_revision,
        "section_body_hash": overlay.section_body_hash if overlay is not None else section.body_hash,
        "stale": bool(overlay.stale) if overlay is not None else False,
        "version": overlay.version if overlay is not None else 0,
    }


def _progress_pin_state(pin: AdventureProgressPin | None, *, section: AdventureSourceSection, pin_type: str) -> dict[str, object]:
    return {
        "id": pin.id if pin is not None else None,
        "pin_type": pin_type,
        "reason": pin.reason if pin is not None else None,
        "section_id": section.id,
    }


def _progress_event_out(event: AdventureProgressEvent) -> AdventureProgressEventOut:
    return AdventureProgressEventOut(
        id=event.id,
        campaign_id=event.campaign_id,
        source_id=event.source_id,
        section_id=event.section_id,
        overlay_id=event.overlay_id,
        pin_id=event.pin_id,
        action=event.action,
        actor=event.actor,
        before=_json_load_object(event.before_json),
        after=_json_load_object(event.after_json),
        reason=event.reason,
        created_at=event.created_at,
    )


def _progress_overlay_out(overlay: AdventureProgressOverlay | None, section: AdventureSourceSection) -> AdventureProgressOverlayOut:
    state = _progress_overlay_state(overlay, section)
    return AdventureProgressOverlayOut(
        id=str(state.get("id")) if state.get("id") else None,
        campaign_id=section.campaign_id,
        source_id=section.source_id,
        section_id=section.id,
        stage=str(state["stage"]),
        modified=bool(state["modified"]),
        blocked=bool(state["blocked"]),
        progress_needs_review=bool(state["progress_needs_review"]),
        import_revision=int(state["import_revision"]),
        section_body_hash=str(state["section_body_hash"]),
        stale=bool(state["stale"]),
        version=int(state["version"]),
        updated_by=overlay.updated_by if overlay is not None else None,
        updated_at=overlay.updated_at if overlay is not None else None,
        created_at=overlay.created_at if overlay is not None else None,
    )


def _progress_pin_out(pin: AdventureProgressPin) -> AdventureProgressPinOut:
    return AdventureProgressPinOut(
        id=pin.id,
        campaign_id=pin.campaign_id,
        source_id=pin.source_id,
        section_id=pin.section_id,
        pin_type=pin.pin_type,
        reason=pin.reason,
        created_by=pin.created_by,
        updated_by=pin.updated_by,
        created_at=pin.created_at,
        updated_at=pin.updated_at,
    )


def _ensure_progress_overlay(
    db: Session,
    *,
    section: AdventureSourceSection,
    actor: str | None,
    now: str,
) -> AdventureProgressOverlay:
    overlay = db.scalar(
        select(AdventureProgressOverlay).where(
            AdventureProgressOverlay.campaign_id == section.campaign_id,
            AdventureProgressOverlay.source_id == section.source_id,
            AdventureProgressOverlay.section_id == section.id,
        )
    )
    if overlay is not None:
        return overlay
    overlay = AdventureProgressOverlay(
        id=_new_id(),
        campaign_id=section.campaign_id,
        source_id=section.source_id,
        section_id=section.id,
        stage="unreached",
        modified=False,
        blocked=False,
        progress_needs_review=False,
        import_revision=section.import_revision,
        section_body_hash=section.body_hash,
        stale=False,
        version=1,
        updated_by=actor,
        created_at=now,
        updated_at=now,
    )
    db.add(overlay)
    db.flush()
    return overlay


def _record_progress_event(
    db: Session,
    *,
    section: AdventureSourceSection,
    action: str,
    actor: str | None,
    before: dict[str, object],
    after: dict[str, object],
    reason: str | None,
    now: str,
    overlay_id: str | None = None,
    pin_id: str | None = None,
) -> AdventureProgressEvent:
    event = AdventureProgressEvent(
        id=_new_id(),
        campaign_id=section.campaign_id,
        source_id=section.source_id,
        section_id=section.id,
        overlay_id=overlay_id,
        pin_id=pin_id,
        action=action,
        actor=actor,
        before_json=_json_dump_safe(before),
        after_json=_json_dump_safe(after),
        reason=reason,
        created_at=now,
    )
    db.add(event)
    return event


def _progress_base_exclusion_reasons(
    *,
    source: AdventureSource,
    section: AdventureSourceSection,
    overlay: AdventureProgressOverlay | None,
) -> tuple[list[str], bool]:
    reasons: list[str] = []
    stale_progress = False
    if source.lifecycle_status != "established":
        reasons.append("source_not_established")
    if section.review_status == "unreviewed":
        reasons.append("section_unreviewed")
    elif section.review_status == "quarantined":
        reasons.append("section_quarantined")
    blocking_flags = _adventure_section_blocking_flags(section)
    if blocking_flags:
        reasons.extend(f"blocking_flag:{flag}" for flag in blocking_flags)
    if overlay is not None:
        if overlay.stale or overlay.import_revision != section.import_revision or overlay.section_body_hash != section.body_hash:
            stale_progress = True
            reasons.append("progress_stale_after_source_change")
    return reasons, stale_progress


def _section_is_clean_for_progress(
    *,
    source: AdventureSource,
    section: AdventureSourceSection,
    overlay: AdventureProgressOverlay | None,
) -> bool:
    reasons, stale_progress = _progress_base_exclusion_reasons(source=source, section=section, overlay=overlay)
    return not reasons and not stale_progress and overlay is not None and not overlay.blocked


def _eligibility_section_candidate(
    *,
    source: AdventureSource,
    section: AdventureSourceSection,
    overlay: AdventureProgressOverlay | None,
    pins: set[str],
) -> AdventureEligibilitySectionOut:
    stage = overlay.stage if overlay is not None else "unreached"
    flags = _progress_flags(overlay)
    base_reasons, stale_progress = _progress_base_exclusion_reasons(source=source, section=section, overlay=overlay)
    clean_state = (
        source.lifecycle_status == "established"
        and section.review_status == "reviewed"
        and not _adventure_section_blocking_flags(section)
        and not stale_progress
    )
    blocked = flags["blocked"]
    raw_text_eligible = False
    metadata_only = False
    blocked_review_required = False
    diagnostic_only = False
    foresight_anchor_eligible = False
    inclusion_reasons: list[str] = []
    exclusion_reasons = list(base_reasons)

    has_pin_next = "pinned_next" in pins
    has_manual = "manually_relevant" in pins

    if stale_progress:
        metadata_only = True
        diagnostic_only = True
    if has_manual:
        inclusion_reasons.append("manually_relevant")
        if clean_state and not blocked:
            raw_text_eligible = True
            foresight_anchor_eligible = True
        elif clean_state and blocked:
            blocked_review_required = True
            foresight_anchor_eligible = True
            exclusion_reasons.append("manually_relevant_but_blocked")
        else:
            diagnostic_only = True
    if has_pin_next:
        inclusion_reasons.append("pinned_next")
        if clean_state and not blocked:
            raw_text_eligible = True
            foresight_anchor_eligible = True
        elif clean_state and blocked and not has_manual:
            blocked_review_required = True
            diagnostic_only = True
            exclusion_reasons.append("pinned_next_but_blocked")

    if stage == "current":
        inclusion_reasons.append("current")
        if clean_state and not blocked:
            raw_text_eligible = True
            foresight_anchor_eligible = True
        elif clean_state and blocked and not has_manual:
            blocked_review_required = True
            diagnostic_only = True
            exclusion_reasons.append("current_but_blocked")
    elif stage == "reached":
        inclusion_reasons.append("reached")
        metadata_only = True
        if clean_state and flags["modified"]:
            blocked_review_required = True
            foresight_anchor_eligible = True
            exclusion_reasons.append("reached_modified_requires_review")
        if clean_state and flags["progress_needs_review"]:
            blocked_review_required = True
            foresight_anchor_eligible = True
            exclusion_reasons.append("reached_progress_needs_review")
        if clean_state and blocked and not has_manual:
            diagnostic_only = True
            foresight_anchor_eligible = False
            exclusion_reasons.append("reached_blocked")
    elif stage in {"cleared", "skipped"}:
        inclusion_reasons.append(stage)
        metadata_only = True
    elif stage == "unreached" and not pins and not stale_progress:
        exclusion_reasons.append("outside_progress_window")

    if raw_text_eligible:
        metadata_only = False
        diagnostic_only = False
        blocked_review_required = False
    if blocked_review_required:
        raw_text_eligible = False
        metadata_only = False
        diagnostic_only = False
    if not clean_state and not has_manual:
        foresight_anchor_eligible = False
    if stale_progress:
        raw_text_eligible = False
        foresight_anchor_eligible = False
    if source.lifecycle_status != "established":
        raw_text_eligible = False
        foresight_anchor_eligible = False

    return AdventureEligibilitySectionOut(
        section_id=section.id,
        source_id=section.source_id,
        heading=section.heading,
        heading_path=_json_load_list(section.heading_path_json),
        order_index=section.order_index,
        stage=stage,
        pins=sorted(pins),
        flags=flags,
        raw_text_eligible=raw_text_eligible,
        metadata_only=metadata_only,
        blocked_review_required=blocked_review_required,
        diagnostic_only=diagnostic_only,
        foresight_anchor_eligible=foresight_anchor_eligible,
        stale_progress=stale_progress,
        inclusion_reasons=sorted(set(inclusion_reasons)),
        exclusion_reasons=sorted(set(exclusion_reasons)),
    )


def _anchor_section_ids(anchor: dict[str, object]) -> set[str]:
    raw = anchor.get("section_ids", anchor.get("sectionIds", []))
    if isinstance(raw, str):
        return {raw}
    if isinstance(raw, list):
        return {str(item) for item in raw if str(item)}
    return set()


def _anchor_artifact_ids(anchor: dict[str, object]) -> set[str]:
    refs = anchor.get("artifact_refs", anchor.get("artifactRefs", []))
    artifact_ids: set[str] = set()
    if isinstance(refs, list):
        for ref in refs:
            if isinstance(ref, dict) and ref.get("artifact_id"):
                artifact_ids.add(str(ref["artifact_id"]))
    return artifact_ids


def _artifact_underlying_section_ids(db: Session, artifact_id: str, *, seen: set[str] | None = None) -> set[str]:
    visited = seen or set()
    if artifact_id in visited:
        return set()
    visited.add(artifact_id)
    artifact = db.get(AdventureSpineArtifact, artifact_id)
    if artifact is None:
        return set()
    section_ids: set[str] = set()
    if artifact.source_section_id:
        section_ids.add(artifact.source_section_id)
    input_ids = [
        str(row[0])
        for row in db.execute(
            select(AdventureSpineArtifactInput.input_artifact_id).where(
                AdventureSpineArtifactInput.parent_artifact_id == artifact.id,
                AdventureSpineArtifactInput.included.is_(True),
                AdventureSpineArtifactInput.input_artifact_id.is_not(None),
            )
        )
    ]
    for input_id in input_ids:
        section_ids.update(_artifact_underlying_section_ids(db, input_id, seen=visited))
    return section_ids


def _dependency_card_jit_candidate(
    db: Session,
    *,
    card: AdventureDependencyCard,
    source_order: dict[str, int],
    anchor_section_ids: set[str],
) -> tuple[AdventureJitDependencyCardOut, tuple[object, ...], str] | None:
    if card.stale or card.review_status in {"dismissed", "quarantined"}:
        return None
    if card.review_status == "suggested" and not card.is_current_suggestion:
        return None
    source_anchor = _json_load_object(card.source_anchor_json)
    target_anchor = _json_load_object(card.target_anchor_json)
    direct_sections = (_anchor_section_ids(source_anchor) | _anchor_section_ids(target_anchor)) & anchor_section_ids
    artifact_sections: set[str] = set()
    for artifact_id in _anchor_artifact_ids(source_anchor) | _anchor_artifact_ids(target_anchor):
        artifact_sections.update(_artifact_underlying_section_ids(db, artifact_id))
    group_sections = artifact_sections & anchor_section_ids
    overlap_type = "none"
    overlap_sections: set[str] = set()
    if direct_sections:
        overlap_type = "direct_section"
        overlap_sections = direct_sections
    elif group_sections:
        overlap_type = "group"
        overlap_sections = group_sections
    else:
        module_only = False
        for anchor in (source_anchor, target_anchor):
            for artifact_id in _anchor_artifact_ids(anchor):
                artifact = db.get(AdventureSpineArtifact, artifact_id)
                if artifact is not None and artifact.artifact_kind == "module_spine":
                    module_only = True
        if module_only and card.review_status == "reviewed" and card.intent in ADVENTURE_JIT_REVIEWED_INTENTS:
            overlap_type = "module_only"
        else:
            return None

    ranking_reasons: list[str] = [overlap_type]
    if card.review_status == "reviewed" and card.intent in ADVENTURE_JIT_REVIEWED_INTENTS:
        priority = 0
        ranking_reasons.append("reviewed_with_intent")
    elif card.review_status == "reviewed":
        priority = 1
        ranking_reasons.append("reviewed")
    elif card.confidence == "high" and card.suggested_impact in {"critical", "important"}:
        priority = 2
        ranking_reasons.append("suggested_high_impact")
    elif card.confidence == "medium":
        priority = 3
        ranking_reasons.append("suggested_medium")
    else:
        priority = 4
        ranking_reasons.append("optional_or_foreshadowing")
    if card.direction == "foreshadows" or card.suggested_impact == "optional":
        ranking_reasons.append("optional_foreshadowing")
    overlap_rank = 0 if overlap_type == "direct_section" else 1 if overlap_type == "group" else 2
    order_rank = min((source_order.get(section_id, 1_000_000) for section_id in overlap_sections), default=1_000_000)
    sort_key = (priority, overlap_rank, order_rank, card.created_at, card.fingerprint)
    return (
        AdventureJitDependencyCardOut(
            card_id=card.id,
            generation_scope_key=card.generation_scope_key,
            review_status=card.review_status,
            intent=card.intent,
            direction=card.direction,
            suggested_impact=card.suggested_impact,
            confidence=card.confidence,
            source_anchor=source_anchor,
            target_anchor=target_anchor,
            explanation=card.explanation,
            gm_question=card.gm_question,
            overlap_type=overlap_type,
            overlap_section_ids=sorted(overlap_sections),
            ranking_reasons=ranking_reasons,
        ),
        sort_key,
        overlap_type,
    )


def _select_jit_dependency_cards(
    db: Session,
    *,
    source: AdventureSource,
    sections: list[AdventureSourceSection],
    anchor_section_ids: set[str],
) -> tuple[list[AdventureJitDependencyCardOut], dict[str, int]]:
    if source.lifecycle_status != "established" or not anchor_section_ids:
        return [], {"reviewed": 0, "suggested": 0, "module_only": 0}
    source_order = {section.id: section.order_index for section in sections}
    candidates: list[tuple[AdventureJitDependencyCardOut, tuple[object, ...], str]] = []
    for card in db.scalars(
        select(AdventureDependencyCard)
        .where(AdventureDependencyCard.source_id == source.id)
        .order_by(AdventureDependencyCard.created_at, AdventureDependencyCard.id)
    ):
        candidate = _dependency_card_jit_candidate(db, card=card, source_order=source_order, anchor_section_ids=anchor_section_ids)
        if candidate is not None:
            candidates.append(candidate)
    candidates.sort(key=lambda item: item[1])
    selected: list[AdventureJitDependencyCardOut] = []
    counts = {"reviewed": 0, "suggested": 0, "optional": 0, "suggested_optional": 0, "module_only": 0}
    overflow = {"reviewed": 0, "suggested": 0, "module_only": 0}
    for candidate, _sort_key, overlap_type in candidates:
        is_suggested = candidate.review_status == "suggested"
        is_reviewed = candidate.review_status == "reviewed"
        is_optional = candidate.direction == "foreshadows" or candidate.suggested_impact == "optional"
        is_module_only = overlap_type == "module_only"
        blocked = False
        if len(selected) >= 8:
            blocked = True
        if is_suggested and counts["suggested"] >= 3:
            blocked = True
        if is_optional and counts["optional"] >= 2:
            blocked = True
        if is_suggested and is_optional and counts["suggested_optional"] >= 1:
            blocked = True
        if is_module_only and counts["module_only"] >= 1:
            blocked = True
        if blocked:
            if is_module_only:
                overflow["module_only"] += 1
            elif is_reviewed:
                overflow["reviewed"] += 1
            else:
                overflow["suggested"] += 1
            continue
        selected.append(candidate)
        if is_reviewed:
            counts["reviewed"] += 1
        if is_suggested:
            counts["suggested"] += 1
        if is_optional:
            counts["optional"] += 1
        if is_suggested and is_optional:
            counts["suggested_optional"] += 1
        if is_module_only:
            counts["module_only"] += 1
    return selected, overflow


def _adventure_progress_response(db: Session, *, source: AdventureSource) -> AdventureProgressOut:
    sections = list(
        db.scalars(
            select(AdventureSourceSection)
            .where(AdventureSourceSection.source_id == source.id)
            .order_by(AdventureSourceSection.order_index, AdventureSourceSection.id)
        )
    )
    overlays = {
        overlay.section_id: overlay
        for overlay in db.scalars(select(AdventureProgressOverlay).where(AdventureProgressOverlay.source_id == source.id))
    }
    pins_by_section: dict[str, set[str]] = {section.id: set() for section in sections}
    pins = list(
        db.scalars(
            select(AdventureProgressPin)
            .where(AdventureProgressPin.source_id == source.id)
            .order_by(AdventureProgressPin.created_at, AdventureProgressPin.id)
        )
    )
    for pin in pins:
        pins_by_section.setdefault(pin.section_id, set()).add(pin.pin_type)
    candidates = [
        _eligibility_section_candidate(
            source=source,
            section=section,
            overlay=overlays.get(section.id),
            pins=pins_by_section.get(section.id, set()),
        )
        for section in sections
    ]
    anchor_ids = {candidate.section_id for candidate in candidates if candidate.foresight_anchor_eligible}
    jit_cards, overflow_counts = _select_jit_dependency_cards(db, source=source, sections=sections, anchor_section_ids=anchor_ids)
    local_sections = [candidate for candidate in candidates if candidate.raw_text_eligible]
    review_required = [candidate for candidate in candidates if candidate.blocked_review_required]
    metadata_only = [candidate for candidate in candidates if candidate.metadata_only and not candidate.raw_text_eligible]
    diagnostic_only = [candidate for candidate in candidates if candidate.diagnostic_only and not candidate.raw_text_eligible]
    stale_rows = [candidate for candidate in candidates if candidate.stale_progress]
    excluded = [
        candidate
        for candidate in candidates
        if not candidate.raw_text_eligible
        and not candidate.metadata_only
        and not candidate.blocked_review_required
        and not candidate.diagnostic_only
        and candidate.exclusion_reasons
    ]
    recent_events = list(
        db.scalars(
            select(AdventureProgressEvent)
            .where(AdventureProgressEvent.source_id == source.id)
            .order_by(AdventureProgressEvent.created_at.desc(), AdventureProgressEvent.id.desc())
            .limit(50)
        )
    )
    updated_at = max(
        [source.updated_at, *(overlay.updated_at for overlay in overlays.values()), *(pin.updated_at for pin in pins), *(event.created_at for event in recent_events)],
        default=source.updated_at,
    )
    return AdventureProgressOut(
        source=_adventure_source_out(source),
        overlays=[_progress_overlay_out(overlays.get(section.id), section) for section in sections],
        pins=[_progress_pin_out(pin) for pin in pins],
        recent_events=[_progress_event_out(event) for event in recent_events],
        eligibility_window=AdventureProgressWindowOut(
            local_sections=local_sections,
            review_required_sections=review_required,
            metadata_only_sections=metadata_only,
            diagnostic_only_sections=diagnostic_only,
            stale_progress_sections=stale_rows,
            excluded_sections=excluded,
            foresight_dependency_cards=jit_cards,
            overflow_counts=overflow_counts,
            diagnostics=[
                {"code": "progress_overlay_operational_only", "severity": "info"},
                {"code": "local_retrieval_and_foresight_retrieval_split", "severity": "info"},
            ],
        ),
        updated_at=updated_at,
    )


def _prep_canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _prep_semantic_hash(value: object) -> str:
    return hashlib.sha256(_prep_canonical_json(value).encode("utf-8")).hexdigest()


def _prep_section_ref(section: AdventureSourceSection | None, *, section_id: str | None = None) -> dict[str, object]:
    if section is None:
        return {
            "kind": "adventure_section",
            "section_id": str(section_id or ""),
            "available": False,
        }
    return {
        "kind": "adventure_section",
        "source_id": section.source_id,
        "section_id": section.id,
        "import_revision": section.import_revision,
        "body_hash": section.body_hash,
        "order_index": section.order_index,
        "heading_path": _json_load_list(section.heading_path_json),
        "review_status": section.review_status,
        "block_type": section.block_type,
    }


def _prep_candidate_ref(
    candidate: AdventureEligibilitySectionOut,
    section: AdventureSourceSection | None,
) -> dict[str, object]:
    return {
        **_prep_section_ref(section, section_id=candidate.section_id),
        "stage": candidate.stage,
        "pins": list(candidate.pins),
        "flags": dict(candidate.flags),
        "raw_text_eligible": candidate.raw_text_eligible,
        "metadata_only": candidate.metadata_only,
        "blocked_review_required": candidate.blocked_review_required,
        "diagnostic_only": candidate.diagnostic_only,
        "foresight_anchor_eligible": candidate.foresight_anchor_eligible,
        "stale_progress": candidate.stale_progress,
        "inclusion_reasons": list(candidate.inclusion_reasons),
        "exclusion_reasons": list(candidate.exclusion_reasons),
    }


def _prep_item_id(bucket: str, content_class: str, source_refs: list[dict[str, object]], order_payload: dict[str, object]) -> str:
    digest = _prep_semantic_hash(
        {
            "bucket": bucket,
            "content_class": content_class,
            "source_refs": source_refs,
            "order": order_payload,
        }
    )[:20]
    return f"pci_{digest}"


def _truncate_packet_text(text_value: str, *, per_item_cap: int, remaining_total: int) -> tuple[str, dict[str, object]]:
    original_count = len(text_value)
    cap = max(0, min(per_item_cap, remaining_total))
    if original_count <= cap:
        return text_value, {
            "truncated": False,
            "original_char_count": original_count,
            "included_char_count": original_count,
            "reason": None,
            "boundary_type": "none",
        }
    if cap <= 0:
        return "", {
            "truncated": True,
            "original_char_count": original_count,
            "included_char_count": 0,
            "reason": "packet_raw_text_budget_exhausted",
            "boundary_type": "char",
        }
    boundary_type = "char"
    cutoff = cap
    paragraph_cutoff = text_value.rfind("\n\n", 0, cap + 1)
    if paragraph_cutoff >= max(200, int(cap * 0.55)):
        cutoff = paragraph_cutoff
        boundary_type = "paragraph"
    else:
        line_cutoff = text_value.rfind("\n", 0, cap + 1)
        if line_cutoff >= max(200, int(cap * 0.65)):
            cutoff = line_cutoff
            boundary_type = "block"
    included = text_value[:cutoff].rstrip()
    return included, {
        "truncated": True,
        "original_char_count": original_count,
        "included_char_count": len(included),
        "reason": "packet_raw_text_cap",
        "boundary_type": boundary_type,
    }


def _prep_packet_item(
    *,
    bucket: str,
    content_class: str,
    title: str,
    source_refs: list[dict[str, object]],
    inclusion_reason: str,
    eligibility_category: str,
    order_index: int,
    contains_raw_text: bool,
    payload: dict[str, object],
    truncation: dict[str, object] | None = None,
    warnings: list[str] | None = None,
) -> dict[str, object]:
    order_payload = {"order_index": order_index, "title": title, "payload_hash": _prep_semantic_hash(payload)}
    return {
        "packet_item_id": _prep_item_id(bucket, content_class, source_refs, order_payload),
        "bucket": bucket,
        "content_class": content_class,
        "title": title,
        "source_refs": source_refs,
        "inclusion_reason": inclusion_reason,
        "eligibility_category": eligibility_category,
        "order_index": order_index,
        "contains_raw_text": contains_raw_text,
        "truncation": truncation
        or {
            "truncated": False,
            "original_char_count": 0,
            "included_char_count": 0,
            "reason": None,
            "boundary_type": "none",
        },
        "warnings": warnings or [],
        "payload": payload,
    }


def _prep_dependency_ref(card: AdventureJitDependencyCardOut) -> dict[str, object]:
    return {
        "kind": "adventure_dependency_card",
        "card_id": card.card_id,
        "generation_scope_key": card.generation_scope_key,
        "review_status": card.review_status,
        "intent": card.intent,
        "direction": card.direction,
        "suggested_impact": card.suggested_impact,
        "confidence": card.confidence,
        "overlap_section_ids": list(card.overlap_section_ids),
    }


def _prep_safe_diagnostic_counts(diagnostics: list[dict[str, object]]) -> dict[str, object]:
    counts: dict[str, int] = {}
    for diagnostic in diagnostics:
        code = str(diagnostic.get("code") or diagnostic.get("reason") or "unknown")
        counts[code] = counts.get(code, 0) + 1
    return {"total": len(diagnostics), "by_code": counts}


def _bucket_raw_candidates(window: AdventureProgressWindowOut) -> dict[str, list[AdventureEligibilitySectionOut]]:
    current: list[AdventureEligibilitySectionOut] = []
    pinned_next: list[AdventureEligibilitySectionOut] = []
    manually_relevant: list[AdventureEligibilitySectionOut] = []
    seen: set[str] = set()
    for candidate in window.local_sections:
        pins = set(candidate.pins)
        if candidate.stage == "current":
            current.append(candidate)
            seen.add(candidate.section_id)
        elif "pinned_next" in pins:
            pinned_next.append(candidate)
            seen.add(candidate.section_id)
        elif "manually_relevant" in pins:
            manually_relevant.append(candidate)
            seen.add(candidate.section_id)
    for candidate in window.local_sections:
        if candidate.section_id not in seen and "pinned_next" in set(candidate.pins):
            pinned_next.append(candidate)
            seen.add(candidate.section_id)
        if candidate.section_id not in seen and "manually_relevant" in set(candidate.pins):
            manually_relevant.append(candidate)
            seen.add(candidate.section_id)
    return {
        "current_sections": current,
        "pinned_next_sections": pinned_next,
        "manually_relevant_sections": manually_relevant,
    }


def _build_prep_context_packet_payload(db: Session, *, source: AdventureSource) -> dict[str, object]:
    progress = _adventure_progress_response(db, source=source)
    window = progress.eligibility_window
    sections = list(
        db.scalars(
            select(AdventureSourceSection)
            .where(AdventureSourceSection.source_id == source.id)
            .order_by(AdventureSourceSection.order_index, AdventureSourceSection.id)
        )
    )
    section_by_id = {section.id: section for section in sections}
    caps = dict(PREP_CONTEXT_PACKET_CAPS)
    bucket_items: dict[str, list[dict[str, object]]] = {
        "current_sections": [],
        "pinned_next_sections": [],
        "manually_relevant_sections": [],
        "review_required_sections": [],
        "progress_metadata": [],
        "jit_adventure_foresight": [],
        "excluded_diagnostics": [],
    }
    included_refs: list[dict[str, object]] = []
    omitted_refs: list[dict[str, object]] = []
    overflow_counts: dict[str, int] = {
        "raw_sections": 0,
        "pinned_next_sections": 0,
        "manually_relevant_sections": 0,
        "review_required_sections": 0,
        "progress_metadata": 0,
        "jit_adventure_foresight": 0,
        "excluded_diagnostics": 0,
    }
    truncation_count = 0
    total_raw_chars = 0
    raw_sections_included = 0

    raw_buckets = _bucket_raw_candidates(window)
    for bucket in ("current_sections", "pinned_next_sections", "manually_relevant_sections"):
        bucket_cap = None
        if bucket == "pinned_next_sections":
            bucket_cap = int(caps["max_pinned_next_raw_sections"])
        elif bucket == "manually_relevant_sections":
            bucket_cap = int(caps["max_manually_relevant_raw_sections"])
        bucket_count = 0
        for candidate in raw_buckets[bucket]:
            section = section_by_id.get(candidate.section_id)
            ref = _prep_candidate_ref(candidate, section)
            if section is None:
                omitted_refs.append({**ref, "omission_reason": "section_unavailable"})
                overflow_counts["raw_sections"] += 1
                continue
            if raw_sections_included >= int(caps["max_raw_sections"]):
                omitted_refs.append({**ref, "omission_reason": "packet_raw_section_cap"})
                overflow_counts["raw_sections"] += 1
                continue
            if bucket_cap is not None and bucket_count >= bucket_cap:
                omitted_refs.append({**ref, "omission_reason": f"packet_{bucket}_cap"})
                overflow_counts[bucket] += 1
                continue
            remaining = int(caps["max_total_raw_chars"]) - total_raw_chars
            body, truncation = _truncate_packet_text(
                section.body,
                per_item_cap=int(caps["max_raw_section_chars"]),
                remaining_total=remaining,
            )
            if not body and section.body:
                omitted_refs.append({**ref, "omission_reason": "packet_raw_text_budget_exhausted"})
                overflow_counts["raw_sections"] += 1
                continue
            total_raw_chars += len(body)
            raw_sections_included += 1
            bucket_count += 1
            if truncation.get("truncated"):
                truncation_count += 1
            item = _prep_packet_item(
                bucket=bucket,
                content_class="raw_adventure_text",
                title=candidate.heading,
                source_refs=[ref],
                inclusion_reason=(candidate.inclusion_reasons[0] if candidate.inclusion_reasons else bucket),
                eligibility_category="raw_text_eligible",
                order_index=section.order_index,
                contains_raw_text=True,
                truncation=truncation,
                payload={
                    "section_id": section.id,
                    "heading": candidate.heading,
                    "heading_path": candidate.heading_path,
                    "body": body,
                    "source_revision": section.import_revision,
                    "body_hash": section.body_hash,
                },
            )
            bucket_items[bucket].append(item)
            included_refs.append(ref)

    for index, candidate in enumerate(window.review_required_sections):
        section = section_by_id.get(candidate.section_id)
        ref = _prep_candidate_ref(candidate, section)
        if len(bucket_items["review_required_sections"]) >= int(caps["max_review_required_items"]):
            omitted_refs.append({**ref, "omission_reason": "packet_review_required_cap"})
            overflow_counts["review_required_sections"] += 1
            continue
        item = _prep_packet_item(
            bucket="review_required_sections",
            content_class="blocked_review_required",
            title=candidate.heading,
            source_refs=[ref],
            inclusion_reason=(candidate.inclusion_reasons[0] if candidate.inclusion_reasons else "review_required"),
            eligibility_category="blocked_review_required",
            order_index=section.order_index if section else index,
            contains_raw_text=False,
            payload={
                "section_id": candidate.section_id,
                "heading": candidate.heading,
                "heading_path": candidate.heading_path,
                "reasons": candidate.inclusion_reasons + candidate.exclusion_reasons,
                "flags": candidate.flags,
            },
        )
        bucket_items["review_required_sections"].append(item)
        included_refs.append(ref)

    metadata_candidates = [
        *window.metadata_only_sections,
        *window.stale_progress_sections,
        *window.diagnostic_only_sections,
    ]
    seen_metadata: set[str] = set()
    for index, candidate in enumerate(metadata_candidates):
        if candidate.section_id in seen_metadata:
            continue
        seen_metadata.add(candidate.section_id)
        section = section_by_id.get(candidate.section_id)
        ref = _prep_candidate_ref(candidate, section)
        if len(bucket_items["progress_metadata"]) >= int(caps["max_progress_metadata_items"]):
            omitted_refs.append({**ref, "omission_reason": "packet_progress_metadata_cap"})
            overflow_counts["progress_metadata"] += 1
            continue
        content_class = "diagnostic_only" if candidate.diagnostic_only or candidate.stale_progress else "progress_metadata"
        item = _prep_packet_item(
            bucket="progress_metadata",
            content_class=content_class,
            title=candidate.heading,
            source_refs=[ref],
            inclusion_reason=(candidate.inclusion_reasons[0] if candidate.inclusion_reasons else "progress_metadata"),
            eligibility_category="metadata_only",
            order_index=section.order_index if section else index,
            contains_raw_text=False,
            payload={
                "section_id": candidate.section_id,
                "heading": candidate.heading,
                "heading_path": candidate.heading_path,
                "stage": candidate.stage,
                "pins": candidate.pins,
                "flags": candidate.flags,
                "stale_progress": candidate.stale_progress,
                "reasons": candidate.inclusion_reasons + candidate.exclusion_reasons,
            },
        )
        bucket_items["progress_metadata"].append(item)
        included_refs.append(ref)

    dependency_counts = {"suggested": 0, "optional": 0}
    for index, card in enumerate(window.foresight_dependency_cards):
        ref = _prep_dependency_ref(card)
        is_suggested = card.review_status == "suggested"
        is_optional = card.direction == "foreshadows" or card.suggested_impact == "optional"
        if len(bucket_items["jit_adventure_foresight"]) >= int(caps["max_dependency_cards"]):
            omitted_refs.append({**ref, "omission_reason": "packet_dependency_card_cap"})
            overflow_counts["jit_adventure_foresight"] += 1
            continue
        if is_suggested and dependency_counts["suggested"] >= int(caps["max_suggested_dependency_cards"]):
            omitted_refs.append({**ref, "omission_reason": "packet_suggested_dependency_cap"})
            overflow_counts["jit_adventure_foresight"] += 1
            continue
        if is_optional and dependency_counts["optional"] >= int(caps["max_optional_foreshadowing_cards"]):
            omitted_refs.append({**ref, "omission_reason": "packet_optional_dependency_cap"})
            overflow_counts["jit_adventure_foresight"] += 1
            continue
        item = _prep_packet_item(
            bucket="jit_adventure_foresight",
            content_class="dependency_foresight",
            title=f"{card.direction}: {card.suggested_impact}",
            source_refs=[ref],
            inclusion_reason=(card.ranking_reasons[0] if card.ranking_reasons else "jit_dependency_overlap"),
            eligibility_category="advisory_foresight",
            order_index=index,
            contains_raw_text=False,
            payload={
                "label": "JIT Adventure Foresight",
                "card_id": card.card_id,
                "review_status": card.review_status,
                "intent": card.intent,
                "suggested_impact": card.suggested_impact,
                "confidence": card.confidence,
                "direction": card.direction,
                "source_anchor": card.source_anchor,
                "target_anchor": card.target_anchor,
                "explanation": card.explanation,
                "gm_question": card.gm_question,
                "overlap_type": card.overlap_type,
                "overlap_section_ids": card.overlap_section_ids,
            },
            warnings=["suggested_impact_is_not_gm_intent"] if card.review_status == "suggested" else [],
        )
        bucket_items["jit_adventure_foresight"].append(item)
        included_refs.append(ref)
        if is_suggested:
            dependency_counts["suggested"] += 1
        if is_optional:
            dependency_counts["optional"] += 1

    full_diagnostics: list[dict[str, object]] = []
    for candidate in window.excluded_sections:
        section = section_by_id.get(candidate.section_id)
        full_diagnostics.append(
            {
                "code": "section_excluded_from_prep_context_packet",
                "section": _prep_candidate_ref(candidate, section),
                "reasons": candidate.exclusion_reasons,
            }
        )
    for ref in omitted_refs:
        full_diagnostics.append({"code": "packet_cap_omission", "ref": ref, "reason": ref.get("omission_reason")})
    for diagnostic in window.diagnostics:
        full_diagnostics.append({"code": str(diagnostic.get("code") or "progress_window_diagnostic"), "diagnostic": diagnostic})
    for index, diagnostic in enumerate(full_diagnostics):
        if len(bucket_items["excluded_diagnostics"]) >= int(caps["max_excluded_diagnostics"]):
            overflow_counts["excluded_diagnostics"] += 1
            continue
        source_refs = [diagnostic["ref"]] if isinstance(diagnostic.get("ref"), dict) else []
        item = _prep_packet_item(
            bucket="excluded_diagnostics",
            content_class="diagnostic_only",
            title=str(diagnostic.get("code") or "diagnostic"),
            source_refs=source_refs,
            inclusion_reason="gm_private_excluded_diagnostic",
            eligibility_category="diagnostic_only",
            order_index=index,
            contains_raw_text=False,
            payload=diagnostic,
        )
        bucket_items["excluded_diagnostics"].append(item)

    budget_summary: dict[str, object] = {
        "policy_version": PREP_CONTEXT_PACKET_POLICY_VERSION,
        "caps_version": PREP_CONTEXT_PACKET_CAPS_VERSION,
        "caps": caps,
        "included_counts": {bucket: len(items) for bucket, items in bucket_items.items()},
        "overflow_counts": overflow_counts,
        "raw_text": {
            "included_sections": raw_sections_included,
            "included_chars": total_raw_chars,
            "truncated_items": truncation_count,
        },
    }
    provenance_summary: dict[str, object] = {
        "source": {
            "source_id": source.id,
            "campaign_id": source.campaign_id,
            "title": source.title,
            "lifecycle_status": source.lifecycle_status,
            "import_revision": source.import_revision,
            "source_hash": source.source_hash,
        },
        "versions": {
            "schema_version": PREP_CONTEXT_PACKET_SCHEMA_VERSION,
            "eligibility_policy_version": PREP_CONTEXT_ELIGIBILITY_POLICY_VERSION,
            "window_schema_version": PREP_CONTEXT_WINDOW_SCHEMA_VERSION,
            "policy_version": PREP_CONTEXT_PACKET_POLICY_VERSION,
            "caps_version": PREP_CONTEXT_PACKET_CAPS_VERSION,
        },
        "content_classes": [
            "raw_adventure_text",
            "adventure_metadata",
            "blocked_review_required",
            "dependency_foresight",
            "progress_metadata",
            "diagnostic_only",
        ],
    }
    input_refs: dict[str, object] = {
        "eligibility_window_input_refs": [
            _prep_candidate_ref(candidate, section_by_id.get(candidate.section_id))
            for candidate in [
                *window.local_sections,
                *window.review_required_sections,
                *window.metadata_only_sections,
                *window.diagnostic_only_sections,
                *window.stale_progress_sections,
                *window.excluded_sections,
            ]
        ],
        "jit_dependency_refs": [_prep_dependency_ref(card) for card in window.foresight_dependency_cards],
        "included_refs": included_refs,
        "excluded_refs": [
            _prep_candidate_ref(candidate, section_by_id.get(candidate.section_id)) for candidate in window.excluded_sections
        ],
        "omitted_by_caps": omitted_refs,
        "policy_reasons": {
            "assembly_source": "adventure_progress_eligibility_window_only",
            "no_global_adventure_search": True,
            "blocked_review_required_is_metadata_only": True,
        },
    }
    eligibility_hash_payload = {
        "versions": provenance_summary["versions"],
        "jit_policy": {
            "ranking_and_caps": "adventure_progress_jit_v1",
            "packet_dependency_caps": {
                "max_dependency_cards": caps["max_dependency_cards"],
                "max_suggested_dependency_cards": caps["max_suggested_dependency_cards"],
                "max_optional_foreshadowing_cards": caps["max_optional_foreshadowing_cards"],
            },
        },
        "category_rules": {
            "raw_text_requires_raw_text_eligible": True,
            "blocked_review_required_metadata_only": True,
            "foresight_uses_jit_window": True,
        },
        "input_refs": input_refs,
        "overflow_counts": overflow_counts,
        "ordering": {
            "raw_bucket_order": ["current_sections", "pinned_next_sections", "manually_relevant_sections"],
            "section_order": "adventure_source_sections.order_index",
            "dependency_order": "progress_window_jit_order",
        },
    }
    packet = {
        "packet_kind": PREP_CONTEXT_PACKET_KIND,
        "schema_version": PREP_CONTEXT_PACKET_SCHEMA_VERSION,
        "policy_version": PREP_CONTEXT_PACKET_POLICY_VERSION,
        "caps_version": PREP_CONTEXT_PACKET_CAPS_VERSION,
        "source": provenance_summary["source"],
        "buckets": bucket_items,
        "budget_summary": budget_summary,
        "provenance_summary": provenance_summary,
    }
    eligibility_window_hash = _prep_semantic_hash(eligibility_hash_payload)
    packet_hash = _prep_semantic_hash(
        {
            "packet": packet,
            "input_refs": input_refs,
            "excluded_diagnostics": full_diagnostics,
        }
    )
    return {
        "packet": packet,
        "input_refs": input_refs,
        "included_refs": included_refs,
        "excluded_diagnostics": full_diagnostics,
        "safe_diagnostic_counts": _prep_safe_diagnostic_counts(full_diagnostics),
        "eligibility_window_hash": eligibility_window_hash,
        "packet_hash": packet_hash,
    }


def _dedupe_uuid_strings(values: list[UUID]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        text_value = str(value)
        if text_value not in seen:
            seen.add(text_value)
            out.append(text_value)
    return out


def _prep_merged_scope_payload(
    db: Session,
    *,
    campaign_id: str,
    payload: PrepMergedContextPacketCreate,
) -> tuple[AdventureSource, str | None, str | None, dict[str, object]]:
    scope_kind = payload.scope_kind
    if scope_kind not in {"campaign", "session", "scene"}:
        raise api_error(400, "invalid_prep_merged_context_scope", "Merged prep context scope is invalid")
    source = _require_adventure_source(db, payload.source_id, campaign_id)
    if source.lifecycle_status != "established":
        raise api_error(409, "adventure_source_not_established", "Merged prep context requires an established Adventure Source")
    session_id: str | None = None
    scene_id: str | None = None
    session_title: str | None = None
    scene_title: str | None = None
    if scope_kind == "campaign":
        if payload.session_id is not None or payload.scene_id is not None:
            raise api_error(400, "invalid_prep_merged_context_scope", "Campaign merge scope cannot include session or scene ids")
    elif scope_kind == "session":
        if payload.session_id is None or payload.scene_id is not None:
            raise api_error(400, "invalid_prep_merged_context_scope", "Session merge scope requires only session_id")
        session = _require_session(db, payload.session_id)
        if session.campaign_id != campaign_id:
            raise api_error(404, "session_not_found", "Session not found")
        session_id = session.id
        session_title = session.title
    else:
        if payload.scene_id is None:
            raise api_error(400, "invalid_prep_merged_context_scope", "Scene merge scope requires scene_id")
        scene = _require_scene(db, payload.scene_id)
        if scene.campaign_id != campaign_id:
            raise api_error(404, "scene_not_found", "Scene not found")
        if payload.session_id is not None and scene.session_id != str(payload.session_id):
            raise api_error(400, "scene_session_mismatch", "Scene does not belong to the requested session")
        scene_id = scene.id
        scene_title = scene.title
        session_id = scene.session_id
        if session_id:
            session = _require_session(db, session_id)
            session_title = session.title
    scope = {
        "scope_kind": scope_kind,
        "campaign_id": campaign_id,
        "source_id": source.id,
        "session_id": session_id,
        "session_title": session_title,
        "scene_id": scene_id,
        "scene_title": scene_title,
    }
    return source, session_id, scene_id, scope


def _prep_merged_selection_payload(payload: PrepMergedContextPacketCreate, *, source_id: str, session_id: str | None, scene_id: str | None) -> dict[str, object]:
    return {
        "source_id": source_id,
        "session_id": session_id,
        "scene_id": scene_id,
        "saved_prep_block_ids": _dedupe_uuid_strings(payload.saved_prep_block_ids),
        "memory_ids": _dedupe_uuid_strings(payload.memory_ids),
        "recap_ids": _dedupe_uuid_strings(payload.recap_ids),
        "planning_marker_ids": _dedupe_uuid_strings(payload.planning_marker_ids),
        "note_ids": _dedupe_uuid_strings(payload.note_ids),
        "include_scoped_defaults": payload.include_scoped_defaults.model_dump(),
        "include_stale_saved_prep": payload.include_stale_saved_prep,
    }


def _merged_packet_item_id(lane: str, authority_label: str, source_refs: list[dict[str, object]], payload: dict[str, object], order_index: int) -> str:
    digest = _prep_semantic_hash(
        {
            "lane": lane,
            "authority_label": authority_label,
            "source_refs": source_refs,
            "payload_hash": _prep_semantic_hash(payload),
            "order_index": order_index,
        }
    )[:20]
    return f"mci_{digest}"


def _merged_item(
    *,
    lane: str,
    authority_label: str,
    title: str,
    source_refs: list[dict[str, object]],
    inclusion_reason: str,
    order_index: int,
    payload: dict[str, object],
    content_class: str = "metadata",
    warnings: list[str] | None = None,
    contains_raw_text: bool = False,
    truncation: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "merged_packet_item_id": _merged_packet_item_id(lane, authority_label, source_refs, payload, order_index),
        "lane": lane,
        "authority_label": authority_label,
        "content_class": content_class,
        "title": title,
        "source_refs": source_refs,
        "inclusion_reason": inclusion_reason,
        "order_index": order_index,
        "contains_raw_text": contains_raw_text,
        "warnings": warnings or [],
        "truncation": truncation
        or {
            "truncated": False,
            "original_char_count": 0,
            "included_char_count": 0,
            "reason": None,
            "boundary_type": "none",
        },
        "payload": payload,
    }


def _truncate_merge_text(value: str) -> tuple[str, dict[str, object]]:
    return _truncate_packet_text(
        value,
        per_item_cap=int(PREP_MERGED_CONTEXT_CAPS["max_item_chars"]),
        remaining_total=int(PREP_MERGED_CONTEXT_CAPS["max_item_chars"]),
    )


def _prep_draft_block_content_hash_for_merge(block: PrepDraftBlock) -> str:
    payload = {
        "currentTitle": block.current_title,
        "currentBodyMarkdown": block.current_body_markdown,
        "blockType": block.block_type,
        "stance": block.stance,
        "packetItemIds": [str(item) for item in _json_load_array(block.packet_item_ids_json)],
        "warnings": [item for item in _json_load_array(block.warnings_json) if isinstance(item, dict)],
        "editVersion": block.edit_version,
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _saved_prep_lineage_warnings_for_merge(db: Session, saved: SavedPrepBlock) -> list[str]:
    warnings: list[str] = []
    source = db.get(AdventureSource, saved.source_id)
    if source is None or source.lifecycle_status != "established":
        warnings.append("source_not_established")
    packet = db.get(PrepContextPacket, saved.packet_id)
    if packet is None:
        warnings.append("prep_context_packet_deleted")
    else:
        packet_state = _prep_packet_derived_state(db, packet)
        if packet.status == "discarded":
            warnings.append("prep_context_packet_discarded")
        if bool(packet_state.get("stale")):
            warnings.extend(str(item) for item in packet_state.get("stale_reasons", []))
    draft = db.get(PrepDraftPacket, saved.draft_id)
    if draft is None:
        warnings.append("prep_draft_deleted")
    elif draft.status == "discarded":
        warnings.append("prep_draft_discarded")
    block = db.get(PrepDraftBlock, saved.draft_block_id)
    if block is None:
        warnings.append("prep_draft_block_deleted")
    else:
        if block.status == "dismissed":
            warnings.append("prep_draft_block_dismissed")
        if block.edit_version != saved.draft_block_edit_version or _prep_draft_block_content_hash_for_merge(block) != saved.draft_block_content_hash:
            warnings.append("prep_draft_block_changed_after_save")
    return list(dict.fromkeys(warnings))


def _merged_source_ref(kind: str, obj_id: str, revision: str | int | None = None, **extra: object) -> dict[str, object]:
    ref: dict[str, object] = {"kind": kind, "id": obj_id}
    if revision is not None:
        ref["revision"] = revision
    ref.update(extra)
    return ref


def _fetch_ordered_by_ids(db: Session, model: object, ids: list[str]) -> list[object]:
    if not ids:
        return []
    rows = {getattr(row, "id"): row for row in db.scalars(select(model).where(model.id.in_(ids)))}  # type: ignore[attr-defined]
    return [rows[item] for item in ids if item in rows]


def _active_planning_marker(marker: PlanningMarker, *, now: str) -> bool:
    return marker.status == "active" and (marker.expires_at is None or marker.expires_at > now)


def _planning_scope_compatible(marker: PlanningMarker, *, scope_kind: str, session_id: str | None, scene_id: str | None) -> bool:
    if marker.scope_kind == "campaign":
        return True
    if marker.scope_kind == "session":
        return scope_kind in {"session", "scene"} and marker.session_id == session_id
    if marker.scope_kind == "scene":
        return scope_kind == "scene" and marker.scene_id == scene_id
    return False


def _merge_ref_key(ref: dict[str, object]) -> tuple[str, str]:
    return (str(ref.get("kind") or ""), str(ref.get("id") or ref.get("section_id") or ref.get("card_id") or ""))


def _add_merged_row(
    rows: list[object],
    row: object,
    *,
    explicit: bool,
    inclusion_reasons: dict[str, str],
    also_default: set[str],
) -> None:
    row_id = str(getattr(row, "id"))
    if row_id not in {str(getattr(existing, "id")) for existing in rows}:
        rows.append(row)
        inclusion_reasons[row_id] = "explicit" if explicit else "scoped_default"
    elif not explicit and inclusion_reasons.get(row_id) == "explicit":
        also_default.add(row_id)


def _build_prep_merged_context_packet_payload(
    db: Session,
    *,
    campaign_id: str,
    payload: PrepMergedContextPacketCreate,
) -> dict[str, object]:
    now = utc_now_z()
    source, session_id, scene_id, scope = _prep_merged_scope_payload(db, campaign_id=campaign_id, payload=payload)
    selection = _prep_merged_selection_payload(payload, source_id=source.id, session_id=session_id, scene_id=scene_id)
    caps = dict(PREP_MERGED_CONTEXT_CAPS)
    buckets: dict[str, list[dict[str, object]]] = {
        "scope_metadata": [],
        "saved_adventure_prep": [],
        "campaign_truth_memory": [],
        "reviewed_recaps": [],
        "played_evidence": [],
        "gm_private_notes": [],
        "planning_markers": [],
        "merge_diagnostics": [],
        "excluded_diagnostics": [],
    }
    included_refs: list[dict[str, object]] = []
    excluded_diagnostics: list[dict[str, object]] = []
    merge_diagnostics: list[dict[str, object]] = []
    overflow_counts: dict[str, int] = {lane: 0 for lane in buckets}
    input_refs: dict[str, object] = {"scope": scope, "selection": selection, "included_refs": [], "excluded_refs": []}

    scope_payload = {
        "scope_kind": scope["scope_kind"],
        "campaign_id": campaign_id,
        "source_id": source.id,
        "source_title": source.title,
        "session_id": session_id,
        "session_title": scope.get("session_title"),
        "scene_id": scene_id,
        "scene_title": scope.get("scene_title"),
        "selected_saved_prep_block_ids": selection["saved_prep_block_ids"],
    }
    scope_ref = _merged_source_ref("prep_merge_scope", f"{campaign_id}:{source.id}:{scope['scope_kind']}", None)
    buckets["scope_metadata"].append(
        _merged_item(
            lane="scope_metadata",
            authority_label="operational_scope",
            title="Merge scope",
            source_refs=[scope_ref],
            inclusion_reason="operational_scope",
            order_index=0,
            payload=scope_payload,
            content_class="operational_scope",
        )
    )
    included_refs.append(scope_ref)

    saved_ids = _dedupe_uuid_strings(payload.saved_prep_block_ids)
    saved_rows = _fetch_ordered_by_ids(db, SavedPrepBlock, saved_ids)
    if len(saved_rows) != len(saved_ids):
        raise api_error(404, "saved_prep_block_not_found", "One or more saved prep blocks were not found")
    for index, row_obj in enumerate(saved_rows[: int(caps["max_saved_prep"])]):
        saved = row_obj  # type: ignore[assignment]
        if saved.campaign_id != campaign_id or saved.source_id != source.id:
            raise api_error(404, "saved_prep_block_not_found", "Saved prep block not found")
        if saved.status != "active":
            raise api_error(409, "saved_prep_block_not_active", "Merged prep context requires active saved prep blocks")
        lineage_warnings = _saved_prep_lineage_warnings_for_merge(db, saved)
        if lineage_warnings and not payload.include_stale_saved_prep:
            raise api_error(409, "stale_saved_prep_selected", "Selected saved prep has stale lineage", details={"saved_prep_block_id": saved.id, "warnings": lineage_warnings})
        warning_codes = [str(item.get("code")) for item in _json_load_array(saved.warnings_json) if isinstance(item, dict)]
        ref = _merged_source_ref(
            "saved_prep_block",
            saved.id,
            saved.updated_at,
            saved_prep_type=saved.saved_prep_type,
            draft_block_content_hash=saved.draft_block_content_hash,
            status=saved.status,
        )
        body, truncation = _truncate_merge_text(saved.saved_body_markdown)
        payload_body = {
            "saved_prep_block_id": saved.id,
            "saved_prep_type": saved.saved_prep_type,
            "original_block_type": saved.original_block_type,
            "original_stance": saved.original_stance,
            "title": saved.saved_title,
            "body_markdown": body,
            "packet_item_ids": _json_load_array(saved.packet_item_ids_json),
            "source_refs": _json_load_array(saved.source_refs_json),
            "lineage_warnings": lineage_warnings,
        }
        buckets["saved_adventure_prep"].append(
            _merged_item(
                lane="saved_adventure_prep",
                authority_label="adventure_operational_prep",
                title=saved.saved_title,
                source_refs=[ref],
                inclusion_reason="explicit",
                order_index=index,
                payload=payload_body,
                content_class=saved.saved_prep_type,
                warnings=[*warning_codes, *lineage_warnings],
                contains_raw_text=True,
                truncation=truncation,
            )
        )
        included_refs.append(ref)
        if lineage_warnings:
            merge_diagnostics.append(
                {
                    "diagnostic_type": "conflict",
                    "conflict_type": "stale_saved_prep_lineage",
                    "involved_refs": [ref],
                    "authority_labels": ["adventure_operational_prep"],
                    "why_flagged": "Selected saved prep has stale lineage.",
                    "confidence": "high",
                    "resolution_status": "unresolved",
                    "warnings": lineage_warnings,
                }
            )
        if "review_required_not_clean_prep" in warning_codes or "saved_prep_not_clean_adventure_prep" in warning_codes:
            merge_diagnostics.append(
                {
                    "diagnostic_type": "conflict",
                    "conflict_type": "review_required_saved_prep",
                    "involved_refs": [ref],
                    "authority_labels": ["adventure_operational_prep"],
                    "why_flagged": "Saved prep carries a review-required or not-clean-prep warning.",
                    "confidence": "high",
                    "resolution_status": "unresolved",
                }
            )
    if len(saved_rows) > int(caps["max_saved_prep"]):
        overflow_counts["saved_adventure_prep"] = len(saved_rows) - int(caps["max_saved_prep"])

    memory_ids = _dedupe_uuid_strings(payload.memory_ids)
    memory_rows = _fetch_ordered_by_ids(db, CampaignMemoryEntry, memory_ids)
    if len(memory_rows) != len(memory_ids):
        raise api_error(404, "memory_entry_not_found", "One or more memory entries were not found")
    for index, row_obj in enumerate(memory_rows[: int(caps["max_memory"])]):
        entry = row_obj  # type: ignore[assignment]
        if entry.campaign_id != campaign_id:
            raise api_error(404, "memory_entry_not_found", "Memory entry not found")
        if session_id is not None and entry.session_id not in {None, session_id}:
            raise api_error(400, "memory_scope_mismatch", "Memory entry is outside the selected merge scope")
        ref = _merged_source_ref("campaign_memory_entry", entry.id, entry.updated_at, session_id=entry.session_id)
        body, truncation = _truncate_merge_text(entry.body)
        buckets["campaign_truth_memory"].append(
            _merged_item(
                lane="campaign_truth_memory",
                authority_label="campaign_truth",
                title=entry.title,
                source_refs=[ref],
                inclusion_reason="explicit",
                order_index=index,
                payload={"memory_entry_id": entry.id, "title": entry.title, "body": body, "evidence_refs": _json_load_array(entry.evidence_refs_json), "tags": _json_load_array(entry.tags_json)},
                content_class="accepted_memory",
                contains_raw_text=True,
                truncation=truncation,
            )
        )
        included_refs.append(ref)
    if len(memory_rows) > int(caps["max_memory"]):
        overflow_counts["campaign_truth_memory"] = len(memory_rows) - int(caps["max_memory"])

    recap_inclusion: dict[str, str] = {}
    recap_default_ids: set[str] = set()
    recaps: list[SessionRecap] = []
    for row_obj in _fetch_ordered_by_ids(db, SessionRecap, _dedupe_uuid_strings(payload.recap_ids)):
        recap = row_obj  # type: ignore[assignment]
        if recap.campaign_id != campaign_id:
            raise api_error(404, "session_recap_not_found", "Session recap not found")
        if session_id is not None and recap.session_id != session_id:
            raise api_error(400, "recap_scope_mismatch", "Session recap is outside the selected merge scope")
        _add_merged_row(recaps, recap, explicit=True, inclusion_reasons=recap_inclusion, also_default=recap_default_ids)
    if payload.include_scoped_defaults.recaps:
        statement = select(SessionRecap).where(SessionRecap.campaign_id == campaign_id)
        recap_cap = int(caps["max_recaps"])
        if session_id is not None:
            statement = statement.where(SessionRecap.session_id == session_id)
            recap_cap = int(caps["max_session_recaps"])
        for recap in db.scalars(statement.order_by(SessionRecap.updated_at.desc(), SessionRecap.id).limit(recap_cap)):
            _add_merged_row(recaps, recap, explicit=False, inclusion_reasons=recap_inclusion, also_default=recap_default_ids)
    for index, recap in enumerate(recaps[: int(caps["max_recaps"])]):
        ref = _merged_source_ref("session_recap", recap.id, recap.updated_at, session_id=recap.session_id)
        body, truncation = _truncate_merge_text(recap.body_markdown)
        buckets["reviewed_recaps"].append(
            _merged_item(
                lane="reviewed_recaps",
                authority_label="reviewed_summary",
                title=recap.title,
                source_refs=[ref],
                inclusion_reason=recap_inclusion.get(recap.id, "explicit"),
                order_index=index,
                payload={"session_recap_id": recap.id, "session_id": recap.session_id, "title": recap.title, "body_markdown": body, "evidence_refs": _json_load_array(recap.evidence_refs_json), "also_matched_default": recap.id in recap_default_ids},
                content_class="reviewed_recap",
                contains_raw_text=True,
                truncation=truncation,
            )
        )
        included_refs.append(ref)
    if len(recaps) > int(caps["max_recaps"]):
        overflow_counts["reviewed_recaps"] = len(recaps) - int(caps["max_recaps"])

    if payload.include_scoped_defaults.transcript:
        if session_id is None:
            excluded_diagnostics.append({"code": "transcript_default_requires_session_scope", "lane": "played_evidence"})
        else:
            events = list(
                db.scalars(
                    select(SessionTranscriptEvent)
                    .where(SessionTranscriptEvent.campaign_id == campaign_id, SessionTranscriptEvent.session_id == session_id)
                    .order_by(SessionTranscriptEvent.order_index, SessionTranscriptEvent.created_at, SessionTranscriptEvent.id)
                )
            )
            corrected = {event.corrects_event_id for event in events if event.corrects_event_id and event.event_type == "correction"}
            projection = [event for event in events if event.id not in corrected]
            if scene_id is not None:
                projection = [event for event in projection if event.scene_id == scene_id]
            for index, event in enumerate(projection[: int(caps["max_transcript"])]):
                ref = _merged_source_ref("session_transcript_event", event.id, event.updated_at, session_id=event.session_id, scene_id=event.scene_id, order_index=event.order_index)
                body, truncation = _truncate_merge_text(event.body)
                buckets["played_evidence"].append(
                    _merged_item(
                        lane="played_evidence",
                        authority_label="played_evidence",
                        title=f"Transcript event #{event.order_index + 1}",
                        source_refs=[ref],
                        inclusion_reason="scoped_default",
                        order_index=index,
                        payload={"transcript_event_id": event.id, "session_id": event.session_id, "scene_id": event.scene_id, "event_type": event.event_type, "body": body},
                        content_class="transcript_projection",
                        contains_raw_text=True,
                        truncation=truncation,
                    )
                )
                included_refs.append(ref)
            if len(projection) > int(caps["max_transcript"]):
                overflow_counts["played_evidence"] = len(projection) - int(caps["max_transcript"])

    note_inclusion: dict[str, str] = {}
    note_default_ids: set[str] = set()
    notes: list[Note] = []
    for row_obj in _fetch_ordered_by_ids(db, Note, _dedupe_uuid_strings(payload.note_ids)):
        note = row_obj  # type: ignore[assignment]
        if note.campaign_id != campaign_id or note.recall_status == "archived":
            raise api_error(404, "note_not_found", "Note not found")
        if scene_id is not None and note.scene_id != scene_id:
            raise api_error(400, "note_scope_mismatch", "Note is outside the selected merge scope")
        if scene_id is None and session_id is not None and note.session_id != session_id:
            raise api_error(400, "note_scope_mismatch", "Note is outside the selected merge scope")
        _add_merged_row(notes, note, explicit=True, inclusion_reasons=note_inclusion, also_default=note_default_ids)
    if payload.include_scoped_defaults.notes:
        statement = select(Note).where(Note.campaign_id == campaign_id, Note.recall_status != "archived")
        if scene_id is not None:
            statement = statement.where(Note.scene_id == scene_id)
        elif session_id is not None:
            statement = statement.where(Note.session_id == session_id)
        else:
            statement = statement.where(text("0 = 1"))
        for note in db.scalars(statement.order_by(Note.updated_at.desc(), Note.id).limit(int(caps["max_notes"]))):
            _add_merged_row(notes, note, explicit=False, inclusion_reasons=note_inclusion, also_default=note_default_ids)
    for index, note in enumerate(notes[: int(caps["max_notes"])]):
        ref = _merged_source_ref("note", note.id, note.updated_at, session_id=note.session_id, scene_id=note.scene_id, recall_status=note.recall_status)
        body, truncation = _truncate_merge_text(note.private_body)
        buckets["gm_private_notes"].append(
            _merged_item(
                lane="gm_private_notes",
                authority_label="gm_private_note",
                title=note.title,
                source_refs=[ref],
                inclusion_reason=note_inclusion.get(note.id, "explicit"),
                order_index=index,
                payload={"note_id": note.id, "title": note.title, "private_body": body, "tags": _json_load_array(note.tags_json), "also_matched_default": note.id in note_default_ids},
                content_class="gm_private_note",
                contains_raw_text=True,
                truncation=truncation,
            )
        )
        included_refs.append(ref)
    if len(notes) > int(caps["max_notes"]):
        overflow_counts["gm_private_notes"] = len(notes) - int(caps["max_notes"])

    planning_inclusion: dict[str, str] = {}
    planning_default_ids: set[str] = set()
    planning: list[PlanningMarker] = []
    for row_obj in _fetch_ordered_by_ids(db, PlanningMarker, _dedupe_uuid_strings(payload.planning_marker_ids)):
        marker = row_obj  # type: ignore[assignment]
        if marker.campaign_id != campaign_id:
            raise api_error(404, "planning_marker_not_found", "Planning marker not found")
        if not _active_planning_marker(marker, now=now) or not _planning_scope_compatible(marker, scope_kind=payload.scope_kind, session_id=session_id, scene_id=scene_id):
            raise api_error(400, "planning_marker_scope_mismatch", "Planning marker is not active or scope-compatible")
        _add_merged_row(planning, marker, explicit=True, inclusion_reasons=planning_inclusion, also_default=planning_default_ids)
    if payload.include_scoped_defaults.planning:
        for marker in db.scalars(select(PlanningMarker).where(PlanningMarker.campaign_id == campaign_id).order_by(PlanningMarker.updated_at.desc(), PlanningMarker.id)):
            if _active_planning_marker(marker, now=now) and _planning_scope_compatible(marker, scope_kind=payload.scope_kind, session_id=session_id, scene_id=scene_id):
                _add_merged_row(planning, marker, explicit=False, inclusion_reasons=planning_inclusion, also_default=planning_default_ids)
            if len(planning) >= int(caps["max_planning"]):
                break
    included_memory_ids = {str(getattr(item, "id")) for item in memory_rows}
    for index, marker in enumerate(planning[: int(caps["max_planning"])]):
        ref = _merged_source_ref("planning_marker", marker.id, marker.updated_at, session_id=marker.session_id, scene_id=marker.scene_id, status=marker.status)
        body, truncation = _truncate_merge_text(marker.marker_text)
        buckets["planning_markers"].append(
            _merged_item(
                lane="planning_markers",
                authority_label="planning_intent",
                title=marker.title,
                source_refs=[ref],
                inclusion_reason=planning_inclusion.get(marker.id, "explicit"),
                order_index=index,
                payload={"planning_marker_id": marker.id, "scope_kind": marker.scope_kind, "status": marker.status, "title": marker.title, "marker_text": body, "provenance": _json_load_object(marker.provenance_json), "canon_memory_entry_id": marker.canon_memory_entry_id, "also_matched_default": marker.id in planning_default_ids},
                content_class="planning_intent",
                contains_raw_text=True,
                truncation=truncation,
            )
        )
        included_refs.append(ref)
        if marker.canon_memory_entry_id and marker.canon_memory_entry_id in included_memory_ids:
            merge_diagnostics.append(
                {
                    "diagnostic_type": "conflict",
                    "conflict_type": "planning_marker_linked_to_memory",
                    "involved_refs": [ref, _merged_source_ref("campaign_memory_entry", marker.canon_memory_entry_id)],
                    "authority_labels": ["planning_intent", "campaign_truth"],
                    "why_flagged": "Planning marker is explicitly linked to an accepted memory item.",
                    "confidence": "high",
                    "resolution_status": "unresolved",
                }
            )
    if len(planning) > int(caps["max_planning"]):
        overflow_counts["planning_markers"] = len(planning) - int(caps["max_planning"])

    saved_source_ref_keys: set[tuple[str, str]] = set()
    for item in buckets["saved_adventure_prep"]:
        item_payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
        payload_refs = item_payload.get("source_refs") if isinstance(item_payload, dict) else []
        if isinstance(payload_refs, list):
            for ref in payload_refs:
                if isinstance(ref, dict):
                    saved_source_ref_keys.add(_merge_ref_key(ref))
    for lane in ("campaign_truth_memory", "reviewed_recaps", "planning_markers"):
        for item in buckets[lane]:
            item_payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
            refs = item_payload.get("evidence_refs") if isinstance(item_payload, dict) else []
            if not isinstance(refs, list):
                refs = item.get("source_refs", []) if isinstance(item.get("source_refs"), list) else []
            for ref in refs:
                if isinstance(ref, dict) and _merge_ref_key(ref) in saved_source_ref_keys:
                    merge_diagnostics.append(
                        {
                            "diagnostic_type": "related_refs_review",
                            "involved_refs": [ref],
                            "authority_labels": ["adventure_operational_prep", str(item.get("authority_label") or "")],
                            "why_flagged": "Saved prep and campaign lane share an explicit source/provenance ref.",
                            "confidence": "medium",
                            "resolution_status": "unresolved",
                        }
                    )

    for index, diagnostic in enumerate(merge_diagnostics[: int(caps["max_merge_diagnostics"])]):
        buckets["merge_diagnostics"].append(
            _merged_item(
                lane="merge_diagnostics",
                authority_label="diagnostic_only",
                title=str(diagnostic.get("conflict_type") or diagnostic.get("diagnostic_type") or "diagnostic"),
                source_refs=[ref for ref in diagnostic.get("involved_refs", []) if isinstance(ref, dict)],
                inclusion_reason="merge_diagnostic",
                order_index=index,
                payload=diagnostic,
                content_class="diagnostic_only",
            )
        )
    if len(merge_diagnostics) > int(caps["max_merge_diagnostics"]):
        overflow_counts["merge_diagnostics"] = len(merge_diagnostics) - int(caps["max_merge_diagnostics"])
    for index, diagnostic in enumerate(excluded_diagnostics[: int(caps["max_excluded_diagnostics"])]):
        buckets["excluded_diagnostics"].append(
            _merged_item(
                lane="excluded_diagnostics",
                authority_label="diagnostic_only",
                title=str(diagnostic.get("code") or "excluded"),
                source_refs=[],
                inclusion_reason="excluded_diagnostic",
                order_index=index,
                payload=diagnostic,
                content_class="diagnostic_only",
            )
        )
    if len(excluded_diagnostics) > int(caps["max_excluded_diagnostics"]):
        overflow_counts["excluded_diagnostics"] = len(excluded_diagnostics) - int(caps["max_excluded_diagnostics"])

    lane_hashes = {lane: _prep_semantic_hash(items) for lane, items in buckets.items()}
    budget_summary = {
        "policy_version": PREP_MERGED_CONTEXT_PACKET_POLICY_VERSION,
        "caps_version": PREP_MERGED_CONTEXT_PACKET_CAPS_VERSION,
        "caps": caps,
        "included_counts": {lane: len(items) for lane, items in buckets.items()},
        "overflow_counts": overflow_counts,
    }
    provenance_summary = {
        "versions": {
            "schema_version": PREP_MERGED_CONTEXT_PACKET_SCHEMA_VERSION,
            "policy_version": PREP_MERGED_CONTEXT_PACKET_POLICY_VERSION,
            "caps_version": PREP_MERGED_CONTEXT_PACKET_CAPS_VERSION,
        },
        "source": {"source_id": source.id, "campaign_id": campaign_id, "title": source.title, "lifecycle_status": source.lifecycle_status, "import_revision": source.import_revision, "source_hash": source.source_hash},
        "selection": selection,
        "lane_hashes": lane_hashes,
    }
    packet = {
        "packet_kind": PREP_MERGED_CONTEXT_PACKET_KIND,
        "schema_version": PREP_MERGED_CONTEXT_PACKET_SCHEMA_VERSION,
        "policy_version": PREP_MERGED_CONTEXT_PACKET_POLICY_VERSION,
        "caps_version": PREP_MERGED_CONTEXT_PACKET_CAPS_VERSION,
        "scope": scope,
        "buckets": buckets,
        "budget_summary": budget_summary,
        "provenance_summary": provenance_summary,
    }
    input_refs["included_refs"] = included_refs
    input_refs["excluded_refs"] = excluded_diagnostics
    scope_hash = _prep_semantic_hash({"scope": scope, "versions": provenance_summary["versions"]})
    selection_hash = _prep_semantic_hash({"selection": selection, "scope_hash": scope_hash})
    packet_hash = _prep_semantic_hash({"packet": packet, "input_refs": input_refs, "merge_diagnostics": merge_diagnostics, "excluded_diagnostics": excluded_diagnostics})
    return {
        "source": source,
        "session_id": session_id,
        "scene_id": scene_id,
        "scope_hash": scope_hash,
        "selection_hash": selection_hash,
        "packet_hash": packet_hash,
        "lane_hashes": lane_hashes,
        "packet": packet,
        "input_refs": input_refs,
        "included_refs": included_refs,
        "merge_diagnostics": merge_diagnostics,
        "excluded_diagnostics": excluded_diagnostics,
        "safe_diagnostic_counts": _prep_safe_diagnostic_counts([*merge_diagnostics, *excluded_diagnostics]),
    }


def _mark_prep_merged_context_packets_stale_for_source(db: Session, *, source_id: str) -> None:
    db.execute(
        update(PrepMergedContextPacket)
        .where(PrepMergedContextPacket.source_id == source_id, PrepMergedContextPacket.status == "previewed")
        .values(status="stale", updated_at=utc_now_z())
    )


def _mark_prep_merged_context_packets_stale_for_ref(db: Session, *, ref_id: str) -> None:
    db.execute(
        update(PrepMergedContextPacket)
        .where(PrepMergedContextPacket.packet_json.like(f"%{ref_id}%"), PrepMergedContextPacket.status == "previewed")
        .values(status="stale", updated_at=utc_now_z())
    )


def _mark_prep_merged_context_packets_stale_for_session(db: Session, *, campaign_id: str, session_id: str) -> None:
    db.execute(
        update(PrepMergedContextPacket)
        .where(
            PrepMergedContextPacket.campaign_id == campaign_id,
            PrepMergedContextPacket.session_id == session_id,
            PrepMergedContextPacket.status == "previewed",
        )
        .values(status="stale", updated_at=utc_now_z())
    )


def _redact_session_prep_draft_lineage(
    db: Session,
    *,
    reason: str,
    ref_id: str | None = None,
    source_id: str | None = None,
    merged_packet_id: str | None = None,
    deletion_correlation_id: str | None = None,
) -> None:
    draft_ids: set[str] = set()
    saved_ids: set[str] = set()
    run_ids: set[str] = set()
    if source_id is not None:
        draft_ids.update(str(row[0]) for row in db.execute(select(SessionPrepDraftPacket.id).where(SessionPrepDraftPacket.source_id == source_id)))
        saved_ids.update(str(row[0]) for row in db.execute(select(SavedSessionPrepBlock.id).where(SavedSessionPrepBlock.source_id == source_id)))
        run_ids.update(str(row[0]) for row in db.execute(select(SessionPrepDraftGenerationRun.llm_run_id).where(SessionPrepDraftGenerationRun.source_id == source_id, SessionPrepDraftGenerationRun.llm_run_id.is_not(None))))
    if merged_packet_id is not None:
        draft_ids.update(str(row[0]) for row in db.execute(select(SessionPrepDraftPacket.id).where(SessionPrepDraftPacket.merged_packet_id == merged_packet_id)))
        saved_ids.update(str(row[0]) for row in db.execute(select(SavedSessionPrepBlock.id).where(SavedSessionPrepBlock.merged_packet_id == merged_packet_id)))
        run_ids.update(str(row[0]) for row in db.execute(select(SessionPrepDraftGenerationRun.llm_run_id).where(SessionPrepDraftGenerationRun.merged_packet_id == merged_packet_id, SessionPrepDraftGenerationRun.llm_run_id.is_not(None))))
    if ref_id is not None:
        draft_ids.update(
            str(row[0])
            for row in db.execute(
                select(SessionPrepDraftBlock.draft_id).where(SessionPrepDraftBlock.source_refs_json.like(f"%{ref_id}%"))
            )
        )
        saved_ids.update(
            str(row[0])
            for row in db.execute(
                select(SavedSessionPrepBlock.id).where(SavedSessionPrepBlock.source_refs_json.like(f"%{ref_id}%"))
            )
        )
    if draft_ids:
        run_ids.update(
            str(row[0])
            for row in db.execute(
                select(SessionPrepDraftPacket.llm_run_id).where(
                    SessionPrepDraftPacket.id.in_(draft_ids),
                    SessionPrepDraftPacket.llm_run_id.is_not(None),
                )
            )
        )
        run_ids.update(
            str(row[0])
            for row in db.execute(
                select(SessionPrepDraftGenerationRun.llm_run_id).where(
                    SessionPrepDraftGenerationRun.merged_packet_id.in_(
                        select(SessionPrepDraftPacket.merged_packet_id).where(SessionPrepDraftPacket.id.in_(draft_ids))
                    ),
                    SessionPrepDraftGenerationRun.llm_run_id.is_not(None),
                )
            )
        )
    if source_id is not None:
        for run in db.scalars(select(LlmRun).where(LlmRun.task_kind.like("session.prep.%"))):
            try:
                metadata = json.loads(run.request_metadata_json or "{}")
            except json.JSONDecodeError:
                metadata = {}
            if isinstance(metadata, dict) and metadata.get("adventureSourceId") == source_id:
                run_ids.add(run.id)
    now = utc_now_z()
    reason_payload = [reason]
    for draft in db.scalars(select(SessionPrepDraftPacket).where(SessionPrepDraftPacket.id.in_(draft_ids))) if draft_ids else []:
        draft.redacted = True
        draft.redacted_at = now
        existing = [str(item) for item in _json_load_array(draft.redaction_reasons_json)]
        draft.redaction_reasons_json = _prep_canonical_json(list(dict.fromkeys([*existing, *reason_payload])))
        draft.updated_at = now
    for block in db.scalars(select(SessionPrepDraftBlock).where(SessionPrepDraftBlock.draft_id.in_(draft_ids))) if draft_ids else []:
        block.generated_title = "[redacted]"
        block.generated_body_markdown = "[redacted]"
        block.current_title = "[redacted]"
        block.current_body_markdown = "[redacted]"
        block.source_refs_json = "[]"
        block.warnings_json = _prep_canonical_json([{"code": "session_prep_draft_lineage_redacted", "reason": reason}])
        block.raw_provider_fields_json = "{}"
        block.redacted = True
        block.redacted_at = now
        existing = [str(item) for item in _json_load_array(block.redaction_reasons_json)]
        block.redaction_reasons_json = _prep_canonical_json(list(dict.fromkeys([*existing, *reason_payload])))
        block.updated_at = now
    for saved in db.scalars(select(SavedSessionPrepBlock).where(SavedSessionPrepBlock.id.in_(saved_ids))) if saved_ids else []:
        saved.saved_title = "[redacted]"
        saved.saved_body_markdown = "[redacted]"
        saved.source_refs_json = "[]"
        saved.warnings_json = _prep_canonical_json([{"code": "saved_session_prep_lineage_redacted", "reason": reason}])
        saved.derived_flags_json = _prep_canonical_json({"lineageRedacted": True, "notCampaignTruth": True, "notEvidence": True, "notPlayerSafe": True})
        saved.redacted = True
        saved.redacted_at = now
        existing = [str(item) for item in _json_load_array(saved.redaction_reasons_json)]
        saved.redaction_reasons_json = _prep_canonical_json(list(dict.fromkeys([*existing, *reason_payload])))
        saved.updated_at = now
    for run in db.scalars(select(LlmRun).where(LlmRun.id.in_(run_ids))) if run_ids else []:
        if not run.task_kind.startswith("session.prep."):
            continue
        run.request_metadata_json = json.dumps(
            {
                "payloadRedacted": True,
                "redactionReason": reason,
                "deletionCorrelationId": deletion_correlation_id,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        run.request_json = None
        run.response_text = None
        run.normalized_output_json = None
        run.error_message = None
        run.parse_failure_reason = None
        run.prompt_tokens_estimate = None
        run.updated_at = now


def _redact_prep_merged_context_note_items(db: Session, *, note_id: str, reason: str) -> None:
    packets = list(db.scalars(select(PrepMergedContextPacket).where(PrepMergedContextPacket.packet_json.like(f"%{note_id}%"))))
    now = utc_now_z()
    for packet in packets:
        packet_payload = _json_load_object(packet.packet_json)
        changed = False
        buckets = packet_payload.get("buckets")
        if isinstance(buckets, dict):
            note_items = buckets.get("gm_private_notes")
            if isinstance(note_items, list):
                for item in note_items:
                    if not isinstance(item, dict):
                        continue
                    source_refs = item.get("source_refs")
                    if not isinstance(source_refs, list) or not any(isinstance(ref, dict) and ref.get("kind") == "note" and ref.get("id") == note_id for ref in source_refs):
                        continue
                    item["title"] = "Redacted note"
                    item["contains_raw_text"] = False
                    warnings = item.get("warnings") if isinstance(item.get("warnings"), list) else []
                    item["warnings"] = [*warnings, "note_payload_redacted"]
                    item_payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
                    item["payload"] = {
                        "note_id": note_id,
                        "redacted": True,
                        "redaction_reason": reason,
                        "original_payload_hash": _prep_semantic_hash(item_payload),
                    }
                    changed = True
        if not changed:
            continue
        if packet.original_packet_hash is None:
            packet.original_packet_hash = packet.packet_hash
        packet.packet_json = _prep_canonical_json(packet_payload)
        packet.current_redacted_packet_hash = _prep_semantic_hash(packet_payload)
        reasons = [str(item) for item in _json_load_array(packet.redaction_reasons_json)]
        if reason not in reasons:
            reasons.append(reason)
        packet.redaction_reasons_json = _prep_canonical_json(reasons)
        packet.redacted = True
        packet.redacted_at = now
        if packet.status == "previewed":
            packet.status = "stale"
        packet.updated_at = now
        _redact_session_prep_draft_lineage(db, reason=reason, ref_id=note_id, merged_packet_id=packet.id)


def _prep_merged_packet_derived_state(db: Session, packet: PrepMergedContextPacket) -> dict[str, object]:
    stale_reasons: list[str] = []
    if packet.schema_version != PREP_MERGED_CONTEXT_PACKET_SCHEMA_VERSION:
        stale_reasons.append("merged_packet_schema_version_changed")
    if packet.policy_version != PREP_MERGED_CONTEXT_PACKET_POLICY_VERSION:
        stale_reasons.append("merged_packet_policy_version_changed")
    if packet.caps_version != PREP_MERGED_CONTEXT_PACKET_CAPS_VERSION:
        stale_reasons.append("merged_packet_caps_version_changed")
    source = db.get(AdventureSource, packet.source_id)
    if source is None:
        stale_reasons.append("adventure_source_unavailable")
    elif source.lifecycle_status != "established":
        stale_reasons.append("adventure_source_not_established")
    if packet.status == "stale":
        stale_reasons.append("persisted_stale_marker")
    if packet.status == "discarded":
        stale_reasons.append("packet_discarded")
    if packet.redacted:
        stale_reasons.append("packet_redacted")
    for ref in _json_load_array(packet.included_refs_json):
        if not isinstance(ref, dict):
            continue
        kind = str(ref.get("kind") or "")
        ref_id = str(ref.get("id") or "")
        revision = ref.get("revision")
        if kind == "prep_merge_scope":
            continue
        model = {
            "saved_prep_block": SavedPrepBlock,
            "campaign_memory_entry": CampaignMemoryEntry,
            "session_recap": SessionRecap,
            "session_transcript_event": SessionTranscriptEvent,
            "note": Note,
            "planning_marker": PlanningMarker,
        }.get(kind)
        row = db.get(model, ref_id) if model and ref_id else None
        if row is None:
            stale_reasons.append(f"{kind}_missing")
            continue
        current_revision = getattr(row, "updated_at", None)
        if revision is not None and current_revision != revision:
            stale_reasons.append(f"{kind}_changed")
        if kind == "saved_prep_block":
            saved = row
            if saved.status != "active":
                stale_reasons.append("saved_prep_block_not_active")
            stale_reasons.extend(f"saved_prep_{warning}" for warning in _saved_prep_lineage_warnings_for_merge(db, saved))
        elif kind == "note" and row.recall_status == "archived":
            stale_reasons.append("note_archived")
        elif kind == "planning_marker" and not _active_planning_marker(row, now=utc_now_z()):
            stale_reasons.append("planning_marker_not_active")
        elif kind == "session_transcript_event":
            correction = db.scalar(select(SessionTranscriptEvent).where(SessionTranscriptEvent.corrects_event_id == ref_id).limit(1))
            if correction is not None:
                stale_reasons.append("session_transcript_event_corrected")
    stale = any(reason != "packet_discarded" for reason in stale_reasons)
    return {
        "stale": stale,
        "usable_for_6b4": packet.status == "previewed" and not stale_reasons and not packet.redacted,
        "stale_reasons": sorted(set(stale_reasons)),
    }


def _prep_merged_packet_summary_out(db: Session, packet: PrepMergedContextPacket) -> PrepMergedContextPacketSummaryOut:
    state = _prep_merged_packet_derived_state(db, packet)
    packet_payload = _json_load_object(packet.packet_json)
    return PrepMergedContextPacketSummaryOut(
        id=packet.id,
        campaign_id=packet.campaign_id,
        source_id=packet.source_id,
        session_id=packet.session_id,
        scene_id=packet.scene_id,
        packet_kind=packet.packet_kind,
        scope_kind=packet.scope_kind,
        status=packet.status,
        packet_hash=packet.packet_hash,
        scope_hash=packet.scope_hash,
        selection_hash=packet.selection_hash,
        lane_hashes=_json_load_object(packet.lane_hashes_json),
        schema_version=packet.schema_version,
        policy_version=packet.policy_version,
        caps_version=packet.caps_version,
        stale=bool(state["stale"]),
        usable_for_6b4=bool(state["usable_for_6b4"]),
        stale_reasons=[str(item) for item in state["stale_reasons"]],
        redacted=packet.redacted,
        original_packet_hash=packet.original_packet_hash,
        current_redacted_packet_hash=packet.current_redacted_packet_hash,
        redaction_reasons=[str(item) for item in _json_load_array(packet.redaction_reasons_json)],
        safe_diagnostic_counts=_json_load_object(packet.safe_diagnostic_counts_json),
        budget_summary=packet_payload.get("budget_summary") if isinstance(packet_payload.get("budget_summary"), dict) else {},
        created_by=packet.created_by,
        updated_by=packet.updated_by,
        created_at=packet.created_at,
        updated_at=packet.updated_at,
    )


def _prep_merged_packet_detail_out(db: Session, packet: PrepMergedContextPacket) -> PrepMergedContextPacketDetailOut:
    summary = _prep_merged_packet_summary_out(db, packet)
    return PrepMergedContextPacketDetailOut(
        **summary.model_dump(),
        packet=_json_load_object(packet.packet_json),
        input_refs=_json_load_object(packet.input_refs_json),
        included_refs=[item for item in _json_load_array(packet.included_refs_json) if isinstance(item, dict)],
        merge_diagnostics=[item for item in _json_load_array(packet.merge_diagnostics_json) if isinstance(item, dict)],
        excluded_diagnostics=[item for item in _json_load_array(packet.excluded_diagnostics_json) if isinstance(item, dict)],
    )


def _mark_prep_context_packets_stale(db: Session, *, source_id: str) -> None:
    db.execute(
        update(PrepContextPacket)
        .where(PrepContextPacket.source_id == source_id, PrepContextPacket.status == "previewed")
        .values(status="stale", updated_at=utc_now_z())
    )


def _prep_packet_derived_state(
    db: Session,
    packet: PrepContextPacket,
    *,
    recomputed: dict[str, object] | None = None,
) -> dict[str, object]:
    stale_reasons: list[str] = []
    source = db.get(AdventureSource, packet.source_id)
    if source is None:
        stale_reasons.append("adventure_source_unavailable")
    else:
        if source.lifecycle_status != "established":
            stale_reasons.append("adventure_source_not_established")
        try:
            current = recomputed or _build_prep_context_packet_payload(db, source=source)
            if str(current.get("eligibility_window_hash")) != packet.eligibility_window_hash:
                stale_reasons.append("eligibility_window_hash_mismatch")
            if str(current.get("packet_hash")) != packet.packet_hash:
                stale_reasons.append("packet_hash_mismatch")
        except Exception:
            stale_reasons.append("packet_recompute_failed")
    if packet.status == "stale":
        stale_reasons.append("persisted_stale_marker")
    if packet.status == "discarded":
        stale_reasons.append("packet_discarded")
    stale = any(reason != "packet_discarded" for reason in stale_reasons)
    usable = packet.status == "previewed" and not stale_reasons
    return {"stale": stale, "usable_for_6b1": usable, "stale_reasons": sorted(set(stale_reasons))}


def _prep_packet_summary_out(
    db: Session,
    packet: PrepContextPacket,
    *,
    recomputed: dict[str, object] | None = None,
) -> PrepContextPacketSummaryOut:
    derived = _prep_packet_derived_state(db, packet, recomputed=recomputed)
    packet_payload = _json_load_object(packet.packet_json)
    budget_summary = packet_payload.get("budget_summary")
    return PrepContextPacketSummaryOut(
        id=packet.id,
        campaign_id=packet.campaign_id,
        source_id=packet.source_id,
        packet_kind=packet.packet_kind,
        status=packet.status,
        packet_hash=packet.packet_hash,
        eligibility_window_hash=packet.eligibility_window_hash,
        schema_version=packet.schema_version,
        eligibility_policy_version=packet.eligibility_policy_version,
        window_schema_version=packet.window_schema_version,
        policy_version=packet.policy_version,
        caps_version=packet.caps_version,
        stale=bool(derived["stale"]),
        usable_for_6b1=bool(derived["usable_for_6b1"]),
        stale_reasons=list(derived["stale_reasons"]),
        safe_diagnostic_counts=_json_load_object(packet.safe_diagnostic_counts_json),
        budget_summary=budget_summary if isinstance(budget_summary, dict) else {},
        created_by=packet.created_by,
        updated_by=packet.updated_by,
        created_at=packet.created_at,
        updated_at=packet.updated_at,
    )


def _prep_packet_detail_out(
    db: Session,
    packet: PrepContextPacket,
    *,
    recomputed: dict[str, object] | None = None,
) -> PrepContextPacketDetailOut:
    summary = _prep_packet_summary_out(db, packet, recomputed=recomputed)
    return PrepContextPacketDetailOut(
        **summary.model_dump(),
        packet=_json_load_object(packet.packet_json),
        input_refs=_json_load_object(packet.input_refs_json),
        included_refs=[item for item in _json_load_array(packet.included_refs_json) if isinstance(item, dict)],
        excluded_diagnostics=[item for item in _json_load_array(packet.excluded_diagnostics_json) if isinstance(item, dict)],
    )


def _upsert_adventure_section_fts(db: Session, section: AdventureSourceSection) -> None:
    db.execute(text("DELETE FROM adventure_source_sections_fts WHERE section_id = :section_id"), {"section_id": section.id})
    db.execute(
        text(
            """
            INSERT INTO adventure_source_sections_fts(section_id, campaign_id, source_id, title, body)
            VALUES (:section_id, :campaign_id, :source_id, :title, :body)
            """
        ),
        {
            "section_id": section.id,
            "campaign_id": section.campaign_id,
            "source_id": section.source_id,
            "title": section.heading,
            "body": section.body,
        },
    )


def _delete_adventure_source_fts(db: Session, source_id: str) -> None:
    db.execute(text("DELETE FROM adventure_source_sections_fts WHERE source_id = :source_id"), {"source_id": source_id})


def _delete_adventure_source_cards(db: Session, source_id: str) -> None:
    card_ids = [
        row[0]
        for row in db.execute(
            select(ScribeCorpusCard.id).where(
                ScribeCorpusCard.source_kind == "adventure_source_section",
                ScribeCorpusCard.provenance_json.like(f"%{source_id}%"),
            )
        )
    ]
    if card_ids:
        db.execute(text("DELETE FROM scribe_corpus_cards_fts WHERE card_id IN :card_ids").bindparams(bindparam("card_ids", expanding=True)), {"card_ids": card_ids})
        db.execute(delete(ScribeCorpusCard).where(ScribeCorpusCard.id.in_(card_ids)))


def _mark_adventure_spine_stale(db: Session, *, source_id: str | None = None, section_id: str | None = None) -> None:
    now = utc_now_z()
    statement = update(AdventureSpineArtifact).values(stale=True, updated_at=now)
    dependency_scope_statement = update(AdventureDependencyGenerationScope).values(stale=True, updated_at=now)
    dependency_card_statement = update(AdventureDependencyCard).values(stale=True, updated_at=now)
    progress_statement = update(AdventureProgressOverlay).values(stale=True, updated_at=now)
    if section_id is not None:
        source_row = db.get(AdventureSourceSection, section_id)
        if source_row is None:
            statement = statement.where(AdventureSpineArtifact.source_section_id == section_id)
            dependency_scope_statement = None
            dependency_card_statement = None
            progress_statement = progress_statement.where(AdventureProgressOverlay.section_id == section_id)
        else:
            statement = statement.where(AdventureSpineArtifact.source_id == source_row.source_id)
            dependency_scope_statement = dependency_scope_statement.where(AdventureDependencyGenerationScope.source_id == source_row.source_id)
            dependency_card_statement = dependency_card_statement.where(AdventureDependencyCard.source_id == source_row.source_id)
            progress_statement = progress_statement.where(AdventureProgressOverlay.section_id == section_id)
    elif source_id is not None:
        statement = statement.where(AdventureSpineArtifact.source_id == source_id)
        dependency_scope_statement = dependency_scope_statement.where(AdventureDependencyGenerationScope.source_id == source_id)
        dependency_card_statement = dependency_card_statement.where(AdventureDependencyCard.source_id == source_id)
        progress_statement = progress_statement.where(AdventureProgressOverlay.source_id == source_id)
    else:
        return
    db.execute(statement)
    db.execute(progress_statement)
    if dependency_scope_statement is not None and dependency_card_statement is not None:
        db.execute(dependency_scope_statement)
        db.execute(dependency_card_statement)


def _redact_adventure_foresight_runs_for_source(db: Session, *, source_id: str, deletion_correlation_id: str) -> None:
    run_ids = {
        row[0]
        for row in db.execute(
            select(AdventureSpineArtifact.llm_run_id).where(
                AdventureSpineArtifact.source_id == source_id,
                AdventureSpineArtifact.llm_run_id.is_not(None),
            )
        )
    }
    for run in db.scalars(select(LlmRun).where(LlmRun.task_kind.like("adventure.spine.%"))):
        try:
            metadata = json.loads(run.request_metadata_json or "{}")
        except json.JSONDecodeError:
            metadata = {}
        if isinstance(metadata, dict) and metadata.get("adventureSourceId") == source_id:
            run_ids.add(run.id)
    for run in db.scalars(select(LlmRun).where(LlmRun.task_kind.like("adventure.dependency.%"))):
        try:
            metadata = json.loads(run.request_metadata_json or "{}")
        except json.JSONDecodeError:
            metadata = {}
        if isinstance(metadata, dict) and metadata.get("adventureSourceId") == source_id:
            run_ids.add(run.id)
    for run_id in db.scalars(
        select(PrepDraftGenerationRun.llm_run_id).where(
            PrepDraftGenerationRun.source_id == source_id,
            PrepDraftGenerationRun.llm_run_id.is_not(None),
        )
    ):
        run_ids.add(str(run_id))
    for run_id in db.scalars(
        select(SessionPrepDraftGenerationRun.llm_run_id).where(
            SessionPrepDraftGenerationRun.source_id == source_id,
            SessionPrepDraftGenerationRun.llm_run_id.is_not(None),
        )
    ):
        run_ids.add(str(run_id))
    for run in db.scalars(select(LlmRun).where(LlmRun.task_kind.like("adventure.prep.%"))):
        try:
            metadata = json.loads(run.request_metadata_json or "{}")
        except json.JSONDecodeError:
            metadata = {}
        if isinstance(metadata, dict) and metadata.get("adventureSourceId") == source_id:
            run_ids.add(run.id)
    for run in db.scalars(select(LlmRun).where(LlmRun.task_kind.like("session.prep.%"))):
        try:
            metadata = json.loads(run.request_metadata_json or "{}")
        except json.JSONDecodeError:
            metadata = {}
        if isinstance(metadata, dict) and metadata.get("adventureSourceId") == source_id:
            run_ids.add(run.id)
    if not run_ids:
        return
    now = utc_now_z()
    for run in db.scalars(select(LlmRun).where(LlmRun.id.in_(run_ids))):
        if not (
            run.task_kind.startswith("adventure.spine.")
            or run.task_kind.startswith("adventure.dependency.")
            or run.task_kind.startswith("adventure.prep.")
            or run.task_kind.startswith("session.prep.")
        ):
            continue
        run.request_metadata_json = json.dumps(
            {
                "payloadRedacted": True,
                "redactionReason": "adventure_source_deleted",
                "deletionCorrelationId": deletion_correlation_id,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        run.request_json = None
        run.response_text = None
        run.normalized_output_json = None
        run.error_message = None
        run.parse_failure_reason = None
        run.prompt_tokens_estimate = None
        run.updated_at = now


def _note_out(note: Note) -> NoteOut:
    summary = _note_summary_out(note)
    return NoteOut(**summary.model_dump(), private_body=note.private_body)


def _notes_response(db: Session, campaign_id: str) -> NotesOut:
    notes = list(
        db.scalars(
            select(Note)
            .where(Note.campaign_id == campaign_id)
            .order_by(Note.updated_at.desc(), Note.title, Note.id)
        )
    )
    updated_at = max((note.updated_at for note in notes), default=utc_now_z())
    return NotesOut(notes=[_note_summary_out(note) for note in notes], updated_at=updated_at)


def _public_snippet_out(snippet: PublicSnippet) -> PublicSnippetOut:
    return PublicSnippetOut(
        id=snippet.id,
        campaign_id=snippet.campaign_id,
        note_id=snippet.note_id,
        title=snippet.title,
        body=snippet.body,
        format=snippet.format,
        creation_source=snippet.creation_source,
        source_llm_run_id=snippet.source_llm_run_id,
        source_draft_hash=snippet.source_draft_hash,
        safety_warnings=json.loads(snippet.safety_warnings_json or "[]"),
        last_published_at=snippet.last_published_at,
        publication_count=snippet.publication_count,
        created_at=snippet.created_at,
        updated_at=snippet.updated_at,
    )


def _public_snippets_response(db: Session, campaign_id: str) -> PublicSnippetsOut:
    snippets = list(
        db.scalars(
            select(PublicSnippet)
            .where(PublicSnippet.campaign_id == campaign_id)
            .order_by(PublicSnippet.updated_at.desc(), PublicSnippet.title, PublicSnippet.id)
        )
    )
    updated_at = max((snippet.updated_at for snippet in snippets), default=utc_now_z())
    return PublicSnippetsOut(snippets=[_public_snippet_out(snippet) for snippet in snippets], updated_at=updated_at)


def _scene_out(scene: Scene) -> SceneOut:
    return SceneOut(
        id=scene.id,
        campaign_id=scene.campaign_id,
        session_id=scene.session_id,
        title=scene.title,
        summary=scene.summary,
        created_at=scene.created_at,
        updated_at=scene.updated_at,
    )


def _scene_context_id(scene_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:scene-context:{scene_id}"))


def _require_scene_staged_display_mode(value: str) -> str:
    if value not in SCENE_STAGED_DISPLAY_MODES:
        raise api_error(400, "invalid_staged_display_mode", "Staged display mode is invalid")
    return value


def _require_scene_entity_role(value: str) -> str:
    if value not in SCENE_ENTITY_ROLES:
        raise api_error(400, "invalid_scene_entity_role", "Scene entity role is invalid")
    return value


def _ensure_scene_context(db: Session, scene: Scene) -> SceneContext:
    context = db.scalars(select(SceneContext).where(SceneContext.scene_id == scene.id)).one_or_none()
    if context is not None:
        return context
    now = utc_now_z()
    context = SceneContext(
        id=_scene_context_id(scene.id),
        campaign_id=scene.campaign_id,
        scene_id=scene.id,
        active_encounter_id=None,
        staged_display_mode="none",
        staged_public_snippet_id=None,
        created_at=now,
        updated_at=now,
    )
    db.add(context)
    db.flush()
    return context


def _active_scene_map(db: Session, scene_id: str) -> SceneMap | None:
    return db.scalars(select(SceneMap).where(SceneMap.scene_id == scene_id, SceneMap.is_active.is_(True))).one_or_none()


def _scene_entity_link_out(db: Session, link: SceneEntityLink) -> SceneEntityLinkOut:
    entity = _require_entity(db, link.entity_id)
    return SceneEntityLinkOut(
        id=link.id,
        campaign_id=link.campaign_id,
        scene_id=link.scene_id,
        entity_id=link.entity_id,
        role=link.role,
        sort_order=link.sort_order,
        notes=link.notes,
        entity=_entity_out(db, entity),
        created_at=link.created_at,
        updated_at=link.updated_at,
    )


def _scene_public_snippet_link_out(link: ScenePublicSnippetLink, snippet: PublicSnippet) -> ScenePublicSnippetLinkOut:
    return ScenePublicSnippetLinkOut(
        id=link.id,
        campaign_id=link.campaign_id,
        scene_id=link.scene_id,
        public_snippet_id=link.public_snippet_id,
        sort_order=link.sort_order,
        snippet=_public_snippet_out(snippet),
        created_at=link.created_at,
        updated_at=link.updated_at,
    )


def _scene_public_snippet_link(
    db: Session,
    scene_id: str,
    public_snippet_id: UUID | str,
) -> ScenePublicSnippetLink | None:
    return db.scalars(
        select(ScenePublicSnippetLink).where(
            ScenePublicSnippetLink.scene_id == scene_id,
            ScenePublicSnippetLink.public_snippet_id == str(public_snippet_id),
        )
    ).one_or_none()


def _scene_context_config_out(context: SceneContext) -> SceneContextConfigOut:
    return SceneContextConfigOut(
        id=context.id,
        campaign_id=context.campaign_id,
        scene_id=context.scene_id,
        active_encounter_id=context.active_encounter_id,
        staged_display_mode=context.staged_display_mode,
        staged_public_snippet_id=context.staged_public_snippet_id,
        created_at=context.created_at,
        updated_at=context.updated_at,
    )


def _scene_context_response(db: Session, scene: Scene) -> SceneContextOut:
    context = _ensure_scene_context(db, scene)
    active_scene_map = _active_scene_map(db, scene.id)
    notes = list(
        db.scalars(
            select(Note)
            .where(Note.scene_id == scene.id)
            .order_by(Note.updated_at.desc(), Note.title, Note.id)
        )
    )
    entity_links = list(
        db.scalars(
            select(SceneEntityLink)
            .where(SceneEntityLink.scene_id == scene.id)
            .order_by(SceneEntityLink.sort_order, SceneEntityLink.role, SceneEntityLink.id)
        )
    )
    snippet_links = list(
        db.scalars(
            select(ScenePublicSnippetLink)
            .where(ScenePublicSnippetLink.scene_id == scene.id)
            .order_by(ScenePublicSnippetLink.sort_order, ScenePublicSnippetLink.id)
        )
    )
    snippet_link_out: list[ScenePublicSnippetLinkOut] = []
    for link in snippet_links:
        snippet = db.get(PublicSnippet, link.public_snippet_id)
        if snippet is not None:
            snippet_link_out.append(_scene_public_snippet_link_out(link, snippet))
    active_encounter = db.get(CombatEncounter, context.active_encounter_id) if context.active_encounter_id else None
    updated_candidates = [
        scene.updated_at,
        context.updated_at,
        *(note.updated_at for note in notes),
        *(link.updated_at for link in entity_links),
        *(link.updated_at for link in snippet_links),
    ]
    if active_scene_map is not None:
        updated_candidates.append(active_scene_map.updated_at)
    if active_encounter is not None:
        updated_candidates.append(active_encounter.updated_at)
    return SceneContextOut(
        scene=_scene_out(scene),
        context=_scene_context_config_out(context),
        active_map=_scene_map_out(db, active_scene_map) if active_scene_map is not None else None,
        notes=[_note_summary_out(note) for note in notes],
        public_snippets=snippet_link_out,
        entities=[_scene_entity_link_out(db, link) for link in entity_links],
        active_encounter=_combat_encounter_out(db, active_encounter) if active_encounter is not None else None,
        updated_at=max(updated_candidates),
    )


def _validate_scene_context_patch(db: Session, scene: Scene, context: SceneContext, data: dict[str, object]) -> None:
    if "active_encounter_id" in data:
        if data["active_encounter_id"] is None:
            context.active_encounter_id = None
        else:
            encounter = _require_combat_encounter(db, data["active_encounter_id"])
            if encounter.campaign_id != scene.campaign_id:
                raise api_error(400, "combat_encounter_campaign_mismatch", "Combat encounter does not belong to scene campaign")
            if encounter.scene_id != scene.id:
                raise api_error(400, "combat_encounter_scene_mismatch", "Combat encounter is not linked to this scene")
            context.active_encounter_id = encounter.id
    if "staged_display_mode" in data and data["staged_display_mode"] is not None:
        context.staged_display_mode = _require_scene_staged_display_mode(str(data["staged_display_mode"]))
    if "staged_public_snippet_id" in data:
        if data["staged_public_snippet_id"] is None:
            context.staged_public_snippet_id = None
        else:
            snippet = _require_public_snippet(db, data["staged_public_snippet_id"])
            if snippet.campaign_id != scene.campaign_id:
                raise api_error(400, "public_snippet_campaign_mismatch", "Public snippet does not belong to scene campaign")
            if _scene_public_snippet_link(db, scene.id, snippet.id) is None:
                raise api_error(400, "public_snippet_not_linked_to_scene", "Public snippet is not linked to this scene")
            context.staged_public_snippet_id = snippet.id
    context.updated_at = utc_now_z()


def _decode_markdown_bytes(content: bytes) -> str:
    if len(content) > MAX_MARKDOWN_IMPORT_BYTES:
        raise api_error(413, "markdown_file_too_large", "Markdown import is too large")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise api_error(400, "markdown_decode_failed", "Markdown import must be UTF-8") from error


def _validate_markdown_suffix(name: str) -> None:
    if Path(name).suffix.lower() not in MARKDOWN_IMPORT_SUFFIXES:
        raise api_error(400, "unsupported_markdown_extension", "Markdown import must be .md, .markdown, or .txt")


def serialize_snippet_for_player_display(snippet: PublicSnippet) -> dict[str, object]:
    return {
        "type": "public_snippet",
        "snippet_id": snippet.id,
        "title": snippet.title,
        "body": sanitize_public_markdown(snippet.body),
        "format": snippet.format,
    }


def _apply_text_display(display: PlayerDisplayRuntime, db: Session, snippet: PublicSnippet) -> None:
    campaign = db.get(Campaign, snippet.campaign_id)
    now = utc_now_z()
    display.mode = "text"
    display.active_campaign_id = snippet.campaign_id
    display.active_session_id = None
    display.active_scene_id = None
    display.title = snippet.title
    display.subtitle = campaign.name if campaign else None
    display.payload_json = json.dumps(serialize_snippet_for_player_display(snippet))
    display.revision += 1
    display.updated_at = now
    snippet.last_published_at = now
    snippet.publication_count += 1
    snippet.updated_at = now


def _public_party_value_payload(db: Session, field: CustomFieldDefinition, value: object) -> dict[str, object] | None:
    public_value = value
    if field.field_type == "image":
        asset = db.get(Asset, str(value))
        if (
            asset is None
            or asset.visibility != "public_displayable"
            or asset.kind not in IMAGE_ASSET_KINDS
            or not asset.mime_type.startswith("image/")
        ):
            return None
        public_value = {
            "asset_id": asset.id,
            "asset_url": f"/api/player-display/assets/{asset.id}/blob",
            "name": asset.name,
            "mime_type": asset.mime_type,
            "width": asset.width,
            "height": asset.height,
        }
    return {
        "key": field.key,
        "label": field.label,
        "type": field.field_type,
        "value": public_value,
    }


def _create_public_party_payload(db: Session, campaign_id: str) -> dict[str, object]:
    config = _party_config_for_campaign(db, campaign_id)
    if config is None:
        raise api_error(404, "party_tracker_not_configured", "Party tracker is not configured")
    party_fields = list(
        db.scalars(
            select(PartyTrackerField)
            .where(PartyTrackerField.config_id == config.id, PartyTrackerField.public_visible.is_(True))
            .order_by(PartyTrackerField.sort_order, PartyTrackerField.id)
        )
    )
    fields = [db.get(CustomFieldDefinition, party_field.field_definition_id) for party_field in party_fields]
    fields = [field for field in fields if field is not None]
    members = list(
        db.scalars(
            select(PartyTrackerMember)
            .where(PartyTrackerMember.config_id == config.id)
            .order_by(PartyTrackerMember.sort_order, PartyTrackerMember.id)
        )
    )
    cards: list[dict[str, object]] = []
    for member in members:
        entity = db.get(Entity, member.entity_id)
        if entity is None or entity.visibility != "public_known":
            continue
        values = _field_values_for_entity(db, entity)
        card_fields: list[dict[str, object]] = []
        for field in fields:
            if entity.kind not in _field_applies_to(field):
                continue
            value = values.get(field.key, _field_default_value(field))
            if value is None:
                continue
            public_field = _public_party_value_payload(db, field, value)
            if public_field is not None:
                card_fields.append(public_field)
        card: dict[str, object] = {
            "entity_id": entity.id,
            "display_name": entity.display_name or entity.name,
            "kind": entity.kind,
            "portrait_asset_id": None,
            "portrait_url": None,
            "fields": card_fields,
        }
        asset = db.get(Asset, entity.portrait_asset_id) if entity.portrait_asset_id else None
        if (
            asset is not None
            and asset.visibility == "public_displayable"
            and asset.kind in IMAGE_ASSET_KINDS
            and asset.mime_type.startswith("image/")
        ):
            card["portrait_asset_id"] = asset.id
            card["portrait_url"] = f"/api/player-display/assets/{asset.id}/blob"
        cards.append(card)
    return {
        "type": "party",
        "campaign_id": campaign_id,
        "layout": config.layout,
        "cards": cards,
    }


def _apply_party_display(display: PlayerDisplayRuntime, db: Session, campaign_id: str) -> None:
    campaign = _require_campaign(db, campaign_id)
    public_payload = _create_public_party_payload(db, campaign_id)
    display.mode = "party"
    display.active_campaign_id = campaign_id
    display.active_session_id = None
    display.active_scene_id = None
    display.title = "Party"
    display.subtitle = campaign.name
    display.payload_json = json.dumps(public_payload)
    display.revision += 1
    display.updated_at = utc_now_z()


def _create_note_record(
    db: Session,
    *,
    campaign_id: str,
    title: str,
    private_body: str,
    tags: list[str] | str | None,
    session_id: UUID | str | None,
    scene_id: UUID | str | None,
    asset_id: UUID | str | None,
    source_kind: str,
    source_name: str,
    source_label: str | None,
    recall_status: str = "private_prep",
) -> Note:
    now = utc_now_z()
    resolved_session_id, resolved_scene_id, resolved_asset_id = _validate_note_links(
        db,
        campaign_id,
        session_id=session_id,
        scene_id=scene_id,
        asset_id=asset_id,
    )
    source = _note_source_if_missing(db, campaign_id, kind=source_kind, name=source_name, now=now)
    note = Note(
        id=_new_id(),
        campaign_id=campaign_id,
        source_id=source.id,
        session_id=resolved_session_id,
        scene_id=resolved_scene_id,
        asset_id=resolved_asset_id,
        title=title,
        private_body=private_body,
        tags_json=json.dumps(_normalize_tags(tags)),
        source_label=source_label,
        recall_status=_require_note_recall_status(recall_status),
        created_at=now,
        updated_at=now,
    )
    db.add(note)
    return note


def _party_config_id(campaign_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:party-tracker:{campaign_id}"))


def _require_entity_kind(value: str) -> str:
    if value not in ENTITY_KINDS:
        raise api_error(400, "invalid_entity_kind", "Entity kind is invalid")
    return value


def _require_entity_visibility(value: str) -> str:
    if value not in ENTITY_VISIBILITIES:
        raise api_error(400, "invalid_entity_visibility", "Entity visibility is invalid")
    return value


def _require_field_type(value: str) -> str:
    if value not in CUSTOM_FIELD_TYPES:
        raise api_error(400, "invalid_custom_field_type", "Custom field type is invalid")
    return value


def _require_party_layout(value: str) -> str:
    if value not in PARTY_LAYOUTS:
        raise api_error(400, "invalid_party_layout", "Party layout is invalid")
    return value


def _normalize_field_key(value: str) -> str:
    key = value.strip().lower().replace("-", "_").replace(" ", "_")
    key = re.sub(r"[^a-z0-9_]", "", key)
    if not FIELD_KEY_RE.fullmatch(key):
        raise api_error(400, "invalid_custom_field_key", "Custom field key must be a lowercase slug")
    return key


def _normalize_entity_kinds(values: list[str] | None) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in values or ["pc"]:
        kind = _require_entity_kind(str(raw).strip())
        if kind not in seen:
            normalized.append(kind)
            seen.add(kind)
    if not normalized:
        raise api_error(400, "custom_field_applies_to_empty", "Custom field must apply to at least one entity kind")
    return normalized


def _normalize_options(values: list[str] | None) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in values or []:
        option = str(raw).strip()[:80]
        if not option:
            continue
        key = option.lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(option)
        if len(normalized) >= 30:
            break
    return normalized


def _parse_string_list_json(value: str | None) -> list[str]:
    try:
        parsed = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [str(item) for item in parsed if isinstance(item, str)]


def _validate_portrait_asset(db: Session, campaign_id: str, asset_id: UUID | str | None) -> Asset | None:
    if asset_id is None:
        return None
    asset = _require_asset(db, asset_id)
    if asset.campaign_id != campaign_id:
        raise api_error(400, "asset_campaign_mismatch", "Asset does not belong to campaign")
    if asset.kind not in IMAGE_ASSET_KINDS or not asset.mime_type.startswith("image/"):
        raise api_error(400, "asset_not_displayable_image", "Asset is not a displayable image")
    if asset.width is None or asset.height is None:
        raise api_error(400, "asset_missing_image_metadata", "Asset is missing image metadata")
    return asset


def _validate_entity_reference(db: Session, campaign_id: str, entity_id: str | None) -> Entity | None:
    if entity_id is None:
        return None
    entity = _require_entity(db, entity_id)
    if entity.campaign_id != campaign_id:
        raise api_error(400, "entity_campaign_mismatch", "Entity does not belong to campaign")
    return entity


def _field_options(field: CustomFieldDefinition) -> list[str]:
    return _parse_string_list_json(field.options_json)


def _field_applies_to(field: CustomFieldDefinition) -> list[str]:
    return _parse_string_list_json(field.applies_to_json)


def _field_default_value(field: CustomFieldDefinition) -> object | None:
    if field.default_value_json is None:
        return None
    try:
        return json.loads(field.default_value_json)
    except json.JSONDecodeError:
        return None


def _field_out(field: CustomFieldDefinition) -> CustomFieldDefinitionOut:
    return CustomFieldDefinitionOut(
        id=field.id,
        campaign_id=field.campaign_id,
        key=field.key,
        label=field.label,
        field_type=field.field_type,
        applies_to=_field_applies_to(field),
        required=field.required,
        default_value=_field_default_value(field),
        options=_field_options(field),
        public_by_default=field.public_by_default,
        sort_order=field.sort_order,
        created_at=field.created_at,
        updated_at=field.updated_at,
    )


def _value_for_field(db: Session, campaign_id: str, field: CustomFieldDefinition, value: object | None) -> object | None:
    field_type = _require_field_type(field.field_type)
    if value is None:
        return None
    if field_type == "short_text":
        return str(value).strip()[:240]
    if field_type == "long_text":
        return str(value)[:4000]
    if field_type == "number":
        try:
            number = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError) as error:
            raise api_error(400, "invalid_field_value", "Number field value is invalid") from error
        if not math.isfinite(number):
            raise api_error(400, "invalid_field_value", "Number field value must be finite")
        return number
    if field_type == "boolean":
        if not isinstance(value, bool):
            raise api_error(400, "invalid_field_value", "Boolean field value is invalid")
        return value
    if field_type in {"select", "radio"}:
        option = str(value).strip()
        if option not in _field_options(field):
            raise api_error(400, "invalid_field_value", "Selected option is invalid")
        return option
    if field_type == "multi_select":
        if not isinstance(value, list):
            raise api_error(400, "invalid_field_value", "Multi-select field value is invalid")
        allowed = set(_field_options(field))
        selected: list[str] = []
        for raw in value:
            option = str(raw).strip()
            if option not in allowed:
                raise api_error(400, "invalid_field_value", "Selected option is invalid")
            if option not in selected:
                selected.append(option)
        return selected
    if field_type == "resource":
        if not isinstance(value, dict):
            raise api_error(400, "invalid_field_value", "Resource field value is invalid")
        try:
            current = float(value.get("current", 0))
            maximum_raw = value.get("max")
            maximum = float(maximum_raw) if maximum_raw is not None and maximum_raw != "" else None
        except (TypeError, ValueError) as error:
            raise api_error(400, "invalid_field_value", "Resource field value is invalid") from error
        if not math.isfinite(current) or (maximum is not None and not math.isfinite(maximum)):
            raise api_error(400, "invalid_field_value", "Resource values must be finite")
        payload: dict[str, object] = {"current": current}
        if maximum is not None:
            payload["max"] = maximum
        return payload
    if field_type == "image":
        asset = _validate_portrait_asset(db, campaign_id, str(value))
        return asset.id if asset else None
    raise api_error(400, "invalid_custom_field_type", "Custom field type is invalid")


def _validate_custom_field_definition_payload(
    db: Session,
    campaign_id: str,
    *,
    field_type: str,
    applies_to: list[str],
    options: list[str],
    default_value: object | None,
) -> tuple[str, list[str], list[str], object | None]:
    normalized_type = _require_field_type(field_type)
    normalized_applies_to = _normalize_entity_kinds(applies_to)
    normalized_options = _normalize_options(options)
    if normalized_type in {"select", "multi_select", "radio"} and not normalized_options:
        raise api_error(400, "custom_field_options_required", "Select-style fields require options")
    if normalized_type not in {"select", "multi_select", "radio"} and normalized_options:
        normalized_options = []
    fake_field = CustomFieldDefinition(
        id="validation",
        campaign_id=campaign_id,
        key="validation",
        label="Validation",
        field_type=normalized_type,
        applies_to_json=json.dumps(normalized_applies_to),
        required=False,
        default_value_json=None,
        options_json=json.dumps(normalized_options),
        public_by_default=False,
        sort_order=0,
        created_at=utc_now_z(),
        updated_at=utc_now_z(),
    )
    normalized_default = _value_for_field(db, campaign_id, fake_field, default_value) if default_value is not None else None
    return normalized_type, normalized_applies_to, normalized_options, normalized_default


def _field_values_for_entity(db: Session, entity: Entity) -> dict[str, object]:
    fields = {
        field.id: field
        for field in db.scalars(
            select(CustomFieldDefinition)
            .where(CustomFieldDefinition.campaign_id == entity.campaign_id)
            .order_by(CustomFieldDefinition.sort_order, CustomFieldDefinition.label, CustomFieldDefinition.id)
        )
    }
    values: dict[str, object] = {}
    for row in db.scalars(select(CustomFieldValue).where(CustomFieldValue.entity_id == entity.id)):
        field = fields.get(row.field_definition_id)
        if field is None:
            continue
        try:
            values[field.key] = json.loads(row.value_json)
        except json.JSONDecodeError:
            continue
    return values


def _entity_out(db: Session, entity: Entity) -> EntityOut:
    asset = db.get(Asset, entity.portrait_asset_id) if entity.portrait_asset_id else None
    return EntityOut(
        id=entity.id,
        campaign_id=entity.campaign_id,
        kind=entity.kind,
        name=entity.name,
        display_name=entity.display_name,
        visibility=entity.visibility,
        portrait_asset_id=entity.portrait_asset_id,
        portrait_asset_name=asset.name if asset else None,
        portrait_asset_visibility=asset.visibility if asset else None,
        tags=_parse_tags_json(entity.tags_json),
        notes=entity.notes,
        field_values=_field_values_for_entity(db, entity),
        created_at=entity.created_at,
        updated_at=entity.updated_at,
    )


def _entities_response(db: Session, campaign_id: str) -> EntitiesOut:
    entities = list(
        db.scalars(
            select(Entity)
            .where(Entity.campaign_id == campaign_id)
            .order_by(Entity.kind, Entity.name, Entity.id)
        )
    )
    updated_at = max((entity.updated_at for entity in entities), default=utc_now_z())
    return EntitiesOut(entities=[_entity_out(db, entity) for entity in entities], updated_at=updated_at)


def _custom_fields_response(db: Session, campaign_id: str) -> CustomFieldsOut:
    fields = list(
        db.scalars(
            select(CustomFieldDefinition)
            .where(CustomFieldDefinition.campaign_id == campaign_id)
            .order_by(CustomFieldDefinition.sort_order, CustomFieldDefinition.label, CustomFieldDefinition.id)
        )
    )
    updated_at = max((field.updated_at for field in fields), default=utc_now_z())
    return CustomFieldsOut(fields=[_field_out(field) for field in fields], updated_at=updated_at)


def _party_config_for_campaign(db: Session, campaign_id: str) -> PartyTrackerConfig | None:
    return db.scalars(select(PartyTrackerConfig).where(PartyTrackerConfig.campaign_id == campaign_id)).one_or_none()


def _ensure_party_config(db: Session, campaign_id: str) -> PartyTrackerConfig:
    config = _party_config_for_campaign(db, campaign_id)
    if config is not None:
        return config
    now = utc_now_z()
    config = PartyTrackerConfig(
        id=_party_config_id(campaign_id),
        campaign_id=campaign_id,
        layout="standard",
        created_at=now,
        updated_at=now,
    )
    db.add(config)
    db.flush()
    return config


def _party_tracker_out(db: Session, campaign_id: str) -> PartyTrackerOut:
    config = _party_config_for_campaign(db, campaign_id)
    if config is None:
        now = utc_now_z()
        return PartyTrackerOut(id=_party_config_id(campaign_id), campaign_id=campaign_id, layout="standard", members=[], fields=[], updated_at=now)
    members = list(
        db.scalars(
            select(PartyTrackerMember)
            .where(PartyTrackerMember.config_id == config.id)
            .order_by(PartyTrackerMember.sort_order, PartyTrackerMember.id)
        )
    )
    fields = list(
        db.scalars(
            select(PartyTrackerField)
            .where(PartyTrackerField.config_id == config.id)
            .order_by(PartyTrackerField.sort_order, PartyTrackerField.id)
        )
    )
    member_out: list[PartyMemberOut] = []
    for member in members:
        entity = db.get(Entity, member.entity_id)
        if entity is not None:
            member_out.append(PartyMemberOut(id=member.id, entity_id=member.entity_id, sort_order=member.sort_order, entity=_entity_out(db, entity)))
    field_out: list[PartyFieldOut] = []
    for party_field in fields:
        field = db.get(CustomFieldDefinition, party_field.field_definition_id)
        if field is not None:
            field_out.append(
                PartyFieldOut(
                    id=party_field.id,
                    field_definition_id=party_field.field_definition_id,
                    sort_order=party_field.sort_order,
                    public_visible=party_field.public_visible,
                    field=_field_out(field),
                )
            )
    updated_candidates = [config.updated_at, *(member.entity.updated_at for member in member_out), *(field.field.updated_at for field in field_out)]
    return PartyTrackerOut(
        id=config.id,
        campaign_id=campaign_id,
        layout=config.layout,
        members=member_out,
        fields=field_out,
        updated_at=max(updated_candidates),
    )


def _require_combat_status(value: str) -> str:
    if value not in COMBAT_STATUSES:
        raise api_error(400, "invalid_combat_status", "Combat encounter status is invalid")
    return value


def _require_combat_disposition(value: str) -> str:
    if value not in COMBAT_DISPOSITIONS:
        raise api_error(400, "invalid_combatant_disposition", "Combatant disposition is invalid")
    return value


def _validate_combat_links(
    db: Session,
    campaign_id: str,
    *,
    session_id: UUID | str | None,
    scene_id: UUID | str | None,
) -> tuple[str | None, str | None]:
    resolved_session_id = str(session_id) if session_id is not None else None
    resolved_scene_id = str(scene_id) if scene_id is not None else None
    if resolved_session_id is not None:
        session = _require_session(db, resolved_session_id)
        if session.campaign_id != campaign_id:
            raise api_error(400, "session_campaign_mismatch", "Session does not belong to campaign")
    if resolved_scene_id is not None:
        scene = _require_scene(db, resolved_scene_id)
        if scene.campaign_id != campaign_id:
            raise api_error(400, "scene_campaign_mismatch", "Scene does not belong to campaign")
    return resolved_session_id, resolved_scene_id


def _validate_combatant_refs(
    db: Session,
    campaign_id: str,
    *,
    entity_id: UUID | str | None,
    token_id: UUID | str | None,
) -> tuple[Entity | None, SceneMapToken | None]:
    entity = _validate_entity_reference(db, campaign_id, str(entity_id) if entity_id is not None else None)
    token = None
    if token_id is not None:
        token = _require_token(db, token_id)
        if token.campaign_id != campaign_id:
            raise api_error(400, "token_campaign_mismatch", "Token does not belong to campaign")
    return entity, token


def _default_combatant_name(entity: Entity | None, token: SceneMapToken | None, fallback: str | None) -> str:
    if fallback:
        return fallback
    if entity is not None:
        return entity.display_name or entity.name
    if token is not None:
        return token.name
    return "Combatant"


def _default_combatant_disposition(entity: Entity | None, fallback: str | None) -> str:
    if fallback is not None:
        return _require_combat_disposition(fallback)
    if entity is not None and entity.kind == "pc":
        return "pc"
    if entity is not None and entity.kind in {"npc", "creature"}:
        return "enemy"
    return "enemy"


def _default_public_visible(entity: Entity | None, token: SceneMapToken | None, explicit: bool | None) -> bool:
    if explicit is not None:
        return explicit
    if entity is not None and entity.visibility == "public_known":
        return True
    if token is not None and token.visibility == "player_visible":
        return True
    return False


def _combatants_for_encounter(db: Session, encounter_id: str) -> list[Combatant]:
    return list(
        db.scalars(
            select(Combatant)
            .where(Combatant.encounter_id == encounter_id)
            .order_by(Combatant.order_index, Combatant.initiative.desc().nullslast(), Combatant.name, Combatant.id)
        )
    )


def _combatant_portrait_asset(db: Session, combatant: Combatant) -> Asset | None:
    entity = db.get(Entity, combatant.entity_id) if combatant.entity_id else None
    token = db.get(SceneMapToken, combatant.token_id) if combatant.token_id else None
    asset = db.get(Asset, entity.portrait_asset_id) if entity and entity.portrait_asset_id else None
    if asset is None and token and token.asset_id:
        asset = db.get(Asset, token.asset_id)
    if asset is None or asset.kind not in IMAGE_ASSET_KINDS or not asset.mime_type.startswith("image/"):
        return None
    return asset


def _combatant_out(db: Session, combatant: Combatant) -> CombatantOut:
    portrait = _combatant_portrait_asset(db, combatant)
    return CombatantOut(
        id=combatant.id,
        campaign_id=combatant.campaign_id,
        encounter_id=combatant.encounter_id,
        entity_id=combatant.entity_id,
        cast_key=combatant.cast_key,
        token_id=combatant.token_id,
        name=_initiative_name(db, combatant),
        disposition=combatant.disposition,
        initiative=combatant.initiative,
        order_index=combatant.order_index,
        armor_class=combatant.armor_class,
        hp_current=combatant.hp_current,
        hp_max=combatant.hp_max,
        hp_temp=combatant.hp_temp,
        conditions=_parse_json_list(combatant.conditions_json),
        public_status=_parse_public_status_json(combatant.public_status_json),
        notes=combatant.notes,
        public_visible=combatant.public_visible,
        is_defeated=combatant.is_defeated,
        portrait_asset_id=portrait.id if portrait else None,
        portrait_asset_name=portrait.name if portrait else None,
        created_at=combatant.created_at,
        updated_at=combatant.updated_at,
    )


def _combat_encounter_out(db: Session, encounter: CombatEncounter) -> CombatEncounterOut:
    return CombatEncounterOut(
        id=encounter.id,
        campaign_id=encounter.campaign_id,
        session_id=encounter.session_id,
        scene_id=encounter.scene_id,
        title=encounter.title,
        status=encounter.status,
        round=encounter.round,
        active_combatant_id=encounter.active_combatant_id,
        combatants=[_combatant_out(db, combatant) for combatant in _combatants_for_encounter(db, encounter.id)],
        created_at=encounter.created_at,
        updated_at=encounter.updated_at,
    )


def _combat_encounters_response(db: Session, campaign_id: str) -> CombatEncountersOut:
    encounters = list(
        db.scalars(
            select(CombatEncounter)
            .where(CombatEncounter.campaign_id == campaign_id)
            .order_by(CombatEncounter.updated_at.desc(), CombatEncounter.title, CombatEncounter.id)
        )
    )
    updated_at = max((encounter.updated_at for encounter in encounters), default=utc_now_z())
    return CombatEncountersOut(encounters=[_combat_encounter_out(db, encounter) for encounter in encounters], updated_at=updated_at)


def _apply_combatant_patch_data(db: Session, combatant: Combatant, data: dict[str, object]) -> None:
    if "cast_key" in data:
        combatant.cast_key = _check_character(data["cast_key"], db, combatant.campaign_id)
    if data.get("token_id") and str(data["token_id"]) == combatant.token_id:
        # A boxed combatant is still in this encounter.
        if "entity_id" in data:
            entity = _validate_entity_reference(db, combatant.campaign_id, str(data["entity_id"]) if data["entity_id"] else None)
            combatant.entity_id = entity.id if entity else None
    elif "entity_id" in data or "token_id" in data:
        entity, token = _validate_combatant_refs(
            db,
            combatant.campaign_id,
            entity_id=data.get("entity_id", combatant.entity_id),
            token_id=data.get("token_id", combatant.token_id),
        )
        combatant.entity_id = entity.id if entity else None
        combatant.token_id = token.id if token else None
    if "disposition" in data and data["disposition"] is not None:
        combatant.disposition = _require_combat_disposition(str(data["disposition"]))
    if "conditions" in data and data["conditions"] is not None:
        combatant.conditions_json = json.dumps(data["conditions"])
    if "public_status" in data and data["public_status"] is not None:
        combatant.public_status_json = json.dumps(_normalize_public_status(data["public_status"]))  # type: ignore[arg-type]
    for key in ("initiative", "armor_class", "hp_current", "hp_max"):
        if key in data:
            setattr(combatant, key, data[key])
    for key in ("name", "order_index", "hp_temp", "notes", "public_visible", "is_defeated"):
        if key in data and data[key] is not None:
            setattr(combatant, key, data[key])
    combatant.updated_at = utc_now_z()


def _advance_combat_turn(encounter: CombatEncounter, direction: int, combatants: list[Combatant]) -> None:
    eligible = [combatant for combatant in combatants if not combatant.is_defeated]
    if not eligible:
        encounter.active_combatant_id = None
        encounter.updated_at = utc_now_z()
        return
    # Keep the cursor in the complete order so defeating the current combatant
    # does not restart the round at the first eligible combatant.
    current_index = next((index for index, combatant in enumerate(combatants) if combatant.id == encounter.active_combatant_id), None)
    if current_index is None:
        target = eligible[0] if direction >= 0 else eligible[-1]
    else:
        step = 1 if direction >= 0 else -1
        for offset in range(1, len(combatants) + 1):
            candidate_index = current_index + step * offset
            target = combatants[candidate_index % len(combatants)]
            if not target.is_defeated:
                if candidate_index >= len(combatants):
                    encounter.round += 1
                elif candidate_index < 0:
                    encounter.round = max(1, encounter.round - 1)
                break
    encounter.active_combatant_id = target.id
    encounter.updated_at = utc_now_z()


def _initiative_portrait_payload(db: Session, combatant: Combatant) -> tuple[str | None, str | None]:
    asset = _combatant_portrait_asset(db, combatant)
    if (
        asset is not None
        and asset.visibility == "public_displayable"
        and asset.kind in IMAGE_ASSET_KINDS
        and asset.mime_type.startswith("image/")
    ):
        return asset.id, f"/api/player-display/assets/{asset.id}/blob"
    return None, None


def _create_public_initiative_payload(db: Session, encounter: CombatEncounter) -> dict[str, object]:
    public_combatants: list[dict[str, object]] = []
    for combatant in _combatants_for_encounter(db, encounter.id):
        if not combatant.public_visible:
            continue
        portrait_asset_id, portrait_url = _initiative_portrait_payload(db, combatant)
        public_combatants.append(
            {
                "id": combatant.id,
                "name": _initiative_name(db, combatant),
                "disposition": combatant.disposition,
                "initiative": combatant.initiative,
                "is_active": combatant.id == encounter.active_combatant_id,
                "portrait_asset_id": portrait_asset_id,
                "portrait_url": portrait_url,
                "public_status": _parse_public_status_json(combatant.public_status_json),
            }
        )
    return {
        "type": "initiative",
        "encounter_id": encounter.id,
        "round": encounter.round,
        "active_combatant_id": encounter.active_combatant_id,
        "combatants": public_combatants,
    }


def _apply_initiative_display(display: PlayerDisplayRuntime, db: Session, encounter: CombatEncounter) -> None:
    _require_campaign(db, encounter.campaign_id)
    public_payload = _create_public_initiative_payload(db, encounter)
    display.mode = "initiative"
    display.active_campaign_id = encounter.campaign_id
    display.active_session_id = encounter.session_id
    display.active_scene_id = encounter.scene_id
    display.title = "Initiative"
    display.subtitle = encounter.title
    display.payload_json = json.dumps(public_payload)
    display.revision += 1
    display.updated_at = utc_now_z()


def _asset_out(asset: Asset) -> AssetOut:
    return AssetOut(
        id=asset.id,
        campaign_id=asset.campaign_id,
        kind=asset.kind,
        visibility=asset.visibility,
        name=asset.name,
        mime_type=asset.mime_type,
        byte_size=asset.byte_size,
        checksum=asset.checksum,
        relative_path=asset.relative_path,
        original_filename=asset.original_filename,
        width=asset.width,
        height=asset.height,
        duration_ms=asset.duration_ms,
        tags=_parse_tags_json(asset.tags_json),
        created_at=asset.created_at,
        updated_at=asset.updated_at,
    )


def _token_asset_url(asset_id: str) -> str:
    return f"/api/assets/{asset_id}/blob"


def _token_out(db: Session, token: SceneMapToken) -> TokenOut:
    asset = db.get(Asset, token.asset_id) if token.asset_id else None
    result = CaseItem if token.boxed_unit is not None else TokenOut
    return result(
        carving=character_figures.carving(db, token, include_alternate=True),
        surface=token.surface,
        miniature=token.miniature,
        id=token.id,
        campaign_id=token.campaign_id,
        scene_id=token.scene_id,
        scene_map_id=token.scene_map_id,
        entity_id=token.entity_id,
        asset_id=token.asset_id,
        asset_name=asset.name if asset else None,
        asset_visibility=asset.visibility if asset else None,
        asset_url=_token_asset_url(token.asset_id) if asset else None,
        name=token.name,
        cast_key=token.cast_key,
        nickname=_nickname(db, token),
        x=token.x,
        y=token.y,
        width=token.width,
        height=token.height,
        rotation=token.rotation,
        z_index=token.z_index,
        visibility=token.visibility,
        label_visibility=token.label_visibility,
        shape=token.shape,
        color=token.color,
        border_color=token.border_color,
        opacity=token.opacity,
        status=_parse_json_list(token.status_json),
        created_at=token.created_at,
        updated_at=token.updated_at,
    )


def _tokens_response(db: Session, scene_map_id: str) -> TokensOut:
    tokens = list(
        db.scalars(
            select(SceneMapToken)
            .where(SceneMapToken.scene_map_id == scene_map_id, SceneMapToken.boxed_unit.is_(None))
            .order_by(SceneMapToken.z_index, SceneMapToken.name, SceneMapToken.id)
        )
    )
    updated_at = max((token.updated_at for token in tokens), default=utc_now_z())
    return TokensOut(version=terrain.version(tokens), tokens=[_token_out(db, token) for token in tokens], updated_at=updated_at)


def _create_asset_record(
    db: Session,
    campaign_id: UUID | str,
    *,
    kind: str,
    visibility: str,
    name: str | None,
    tags: list[str] | str | None,
    stored,  # noqa: ANN001
) -> Asset:
    now = utc_now_z()
    asset = Asset(
        id=_new_id(),
        campaign_id=str(campaign_id),
        kind=_require_image_asset_kind(kind),
        visibility=_require_asset_visibility(visibility),
        name=_clean_asset_name(name, stored.original_filename),
        mime_type=stored.mime_type,
        byte_size=stored.byte_size,
        checksum=stored.checksum,
        relative_path=stored.relative_path,
        original_filename=stored.original_filename,
        width=stored.width,
        height=stored.height,
        duration_ms=None,
        tags_json=json.dumps(_normalize_tags(tags)),
        created_at=now,
        updated_at=now,
    )
    db.add(asset)
    return asset


def _map_asset_url(asset_id: str) -> str:
    return f"/api/assets/{asset_id}/blob"


def _map_out(db: Session, campaign_map: CampaignMap) -> MapOut:
    asset = db.get(Asset, campaign_map.asset_id)
    return MapOut(
        terrain=packs.board_kind(db, campaign_map, asset),
        id=campaign_map.id,
        campaign_id=campaign_map.campaign_id,
        asset_id=campaign_map.asset_id,
        asset_name=asset.name if asset else None,
        asset_visibility=asset.visibility if asset else None,
        asset_url=_map_asset_url(campaign_map.asset_id),
        name=campaign_map.name,
        width=campaign_map.width,
        height=campaign_map.height,
        grid_enabled=campaign_map.grid_enabled,
        grid_size_px=campaign_map.grid_size_px,
        grid_offset_x=campaign_map.grid_offset_x,
        grid_offset_y=campaign_map.grid_offset_y,
        grid_color=campaign_map.grid_color,
        grid_opacity=campaign_map.grid_opacity,
        created_at=campaign_map.created_at,
        updated_at=campaign_map.updated_at,
    )


def _bundled_grid_out(bundled_map: BundledMap) -> BundledGridOut:
    return BundledGridOut(
        cols=bundled_map.grid.cols,
        rows=bundled_map.grid.rows,
        feet_per_cell=bundled_map.grid.feet_per_cell,
        px_per_cell=bundled_map.grid.px_per_cell,
        offset_x=bundled_map.grid.offset_x,
        offset_y=bundled_map.grid.offset_y,
    )


def _bundled_map_out(pack_id: str, bundled_map: BundledMap) -> BundledMapOut:
    return BundledMapOut(
        terrain=terrain.terrain_id(bundled_map.checksum_sha256, bundled_map.width, bundled_map.height),
        id=bundled_map.id,
        pack_id=pack_id,
        title=bundled_map.title,
        collection=bundled_map.collection,
        group=bundled_map.group,
        category_key=bundled_map.category_key,
        category_label=bundled_map.category_label,
        width=bundled_map.width,
        height=bundled_map.height,
        tags=list(bundled_map.tags),
        grid=_bundled_grid_out(bundled_map),
    )


def _create_campaign_map_for_asset(
    db: Session,
    campaign_id: UUID | str,
    asset: Asset,
    *,
    name: str | None,
    map_id: str | None = None,
    grid_enabled: bool = False,
    grid_size_px: int = 70,
    grid_offset_x: float = 0,
    grid_offset_y: float = 0,
    grid_color: str = "#FFFFFF",
    grid_opacity: float = 0.35,
) -> tuple[CampaignMap, bool]:
    if asset.width is None or asset.height is None:
        raise api_error(400, "asset_missing_image_metadata", "Asset is missing image metadata")
    if map_id is not None:
        existing = db.get(CampaignMap, map_id)
        if existing is not None:
            return existing, False
    campaign_map = CampaignMap(
        id=map_id or _new_id(),
        campaign_id=str(campaign_id),
        asset_id=asset.id,
        name=_clean_asset_name(name, asset.name),
        width=asset.width,
        height=asset.height,
        grid_enabled=grid_enabled,
        grid_size_px=grid_size_px,
        grid_offset_x=grid_offset_x,
        grid_offset_y=grid_offset_y,
        grid_color=grid_color,
        grid_opacity=grid_opacity,
        created_at=utc_now_z(),
        updated_at=utc_now_z(),
    )
    db.add(campaign_map)
    return campaign_map, True


def _batch_error(filename: str, code: str, message: str) -> AssetBatchItemOut:
    return AssetBatchItemOut(filename=filename, error=AssetBatchErrorOut(code=code, message=message))


def _private_fog_mask_url(fog: SceneMapFogMask) -> str:
    return f"/api/scene-maps/{fog.scene_map_id}/fog/mask?revision={fog.revision}"


def _public_fog_mask_url(fog: SceneMapFogMask) -> str:
    return f"/api/player-display/fog/{fog.id}/mask?revision={fog.revision}"


def _fog_out(fog: SceneMapFogMask) -> FogMaskOut:
    return FogMaskOut(
        id=fog.id,
        campaign_id=fog.campaign_id,
        scene_id=fog.scene_id,
        scene_map_id=fog.scene_map_id,
        enabled=fog.enabled,
        revision=fog.revision,
        width=fog.width,
        height=fog.height,
        mask_url=_private_fog_mask_url(fog),
        updated_at=fog.updated_at,
    )


def _scene_map_out(db: Session, scene_map: SceneMap) -> SceneMapOut:
    campaign_map = _require_map(db, scene_map.map_id)
    return SceneMapOut(
        view_3d=scene_map.view_3d,
        view_relief=scene_map.view_relief,
        id=scene_map.id,
        campaign_id=scene_map.campaign_id,
        scene_id=scene_map.scene_id,
        map_id=scene_map.map_id,
        is_active=scene_map.is_active,
        player_fit_mode=scene_map.player_fit_mode,
        player_grid_visible=scene_map.player_grid_visible,
        map=_map_out(db, campaign_map),
        created_at=scene_map.created_at,
        updated_at=scene_map.updated_at,
    )


def _fog_for_scene_map(db: Session, scene_map_id: str) -> SceneMapFogMask | None:
    return db.scalars(select(SceneMapFogMask).where(SceneMapFogMask.scene_map_id == scene_map_id)).one_or_none()


def _tokens_for_scene_map(db: Session, scene_map_id: str) -> list[SceneMapToken]:
    return list(
        db.scalars(
            select(SceneMapToken)
            .where(SceneMapToken.scene_map_id == scene_map_id, SceneMapToken.boxed_unit.is_(None))
            .order_by(SceneMapToken.z_index, SceneMapToken.name, SceneMapToken.id)
        )
    )


def _validate_token_asset(db: Session, campaign_id: str, asset_id: UUID | str | None) -> Asset | None:
    if asset_id is None:
        return None
    asset = _require_asset(db, asset_id)
    if asset.campaign_id != campaign_id:
        raise api_error(400, "asset_campaign_mismatch", "Asset does not belong to campaign")
    if asset.kind not in IMAGE_ASSET_KINDS or not asset.mime_type.startswith("image/"):
        raise api_error(400, "asset_not_displayable_image", "Asset is not a displayable image")
    if asset.width is None or asset.height is None:
        raise api_error(400, "asset_missing_image_metadata", "Asset is missing image metadata")
    return asset


def _normalize_token_payload(data: dict[str, object], campaign_map: CampaignMap) -> dict[str, object]:
    normalized = dict(data)
    if "visibility" in normalized and normalized["visibility"] is not None:
        normalized["visibility"] = _require_token_visibility(str(normalized["visibility"]))
    if "label_visibility" in normalized and normalized["label_visibility"] is not None:
        normalized["label_visibility"] = _require_label_visibility(str(normalized["label_visibility"]))
    if "shape" in normalized and normalized["shape"] is not None:
        normalized["shape"] = _require_token_shape(str(normalized["shape"]))
    if "color" in normalized and normalized["color"] is not None:
        normalized["color"] = _normalize_token_color(str(normalized["color"]))
    if "border_color" in normalized and normalized["border_color"] is not None:
        normalized["border_color"] = _normalize_token_color(str(normalized["border_color"]))
    if "rotation" in normalized and normalized["rotation"] is not None:
        normalized["rotation"] = _normalize_rotation(float(normalized["rotation"]))
    if "x" in normalized and normalized["x"] is not None:
        x = _require_finite(float(normalized["x"]), "invalid_token_coordinates", "Token coordinates must be finite")
        normalized["x"] = _clamp(x, 0, campaign_map.width)
    if "y" in normalized and normalized["y"] is not None:
        y = _require_finite(float(normalized["y"]), "invalid_token_coordinates", "Token coordinates must be finite")
        normalized["y"] = _clamp(y, 0, campaign_map.height)
    if "width" in normalized and normalized["width"] is not None:
        normalized["width"] = _require_finite(float(normalized["width"]), "invalid_token_size", "Token size must be finite")
    if "height" in normalized and normalized["height"] is not None:
        normalized["height"] = _require_finite(float(normalized["height"]), "invalid_token_size", "Token size must be finite")
    return normalized


def _ensure_fog_mask(db: Session, settings, scene_map: SceneMap) -> SceneMapFogMask:  # noqa: ANN001
    campaign_map = _require_map(db, scene_map.map_id)
    fog = _fog_for_scene_map(db, scene_map.id)
    if fog is not None:
        if fog.width != campaign_map.width or fog.height != campaign_map.height:
            raise api_error(409, "fog_mask_dimension_mismatch", "Fog mask dimensions do not match map")
        fog.enabled = True
        fog.updated_at = utc_now_z()
        try:
            path = resolve_fog_path(settings, fog.relative_path)
            if not path.exists() or not path.is_file():
                create_hidden_mask(settings, fog.relative_path, fog.width, fog.height)
        except FogStoreError as error:
            raise api_error(error.status_code, error.code, error.message) from error
        return fog

    now = utc_now_z()
    fog = SceneMapFogMask(
        id=_new_id(),
        campaign_id=scene_map.campaign_id,
        scene_id=scene_map.scene_id,
        scene_map_id=scene_map.id,
        width=campaign_map.width,
        height=campaign_map.height,
        relative_path="",
        enabled=True,
        revision=1,
        created_at=now,
        updated_at=now,
    )
    fog.relative_path = fog_relative_path(fog.id)
    try:
        create_hidden_mask(settings, fog.relative_path, fog.width, fog.height)
    except FogStoreError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    db.add(fog)
    db.flush()
    return fog


def _public_fog_payload(db: Session, scene_map: SceneMap) -> dict[str, object] | None:
    fog = _fog_for_scene_map(db, scene_map.id)
    if fog is None or not fog.enabled:
        return None
    campaign_map = _require_map(db, scene_map.map_id)
    if fog.width != campaign_map.width or fog.height != campaign_map.height:
        raise api_error(409, "fog_mask_dimension_mismatch", "Fog mask dimensions do not match map")
    return {
        "enabled": True,
        "mask_id": fog.id,
        "mask_url": _public_fog_mask_url(fog),
        "revision": fog.revision,
        "width": fog.width,
        "height": fog.height,
    }


def _load_visible_fog_mask(settings, fog: SceneMapFogMask | None, width: int, height: int):  # noqa: ANN001
    if fog is None or not fog.enabled:
        return None
    if fog.width != width or fog.height != height:
        raise api_error(409, "fog_mask_dimension_mismatch", "Fog mask dimensions do not match map")
    try:
        return load_mask(settings, fog.relative_path, fog.width, fog.height)
    except FogStoreError:
        return None


def _is_fog_point_visible(mask, x: float, y: float, width: int, height: int) -> bool:  # noqa: ANN001
    if mask is None or width <= 0 or height <= 0:
        return False
    sample_x = int(_clamp(round(x), 0, width - 1))
    sample_y = int(_clamp(round(y), 0, height - 1))
    return int(mask.getpixel((sample_x, sample_y))) >= 128


def _public_token_payload(
    db: Session,
    token: SceneMapToken,
    *,
    fog_mask,  # noqa: ANN001
    fog_enabled: bool,
    map_width: int,
    map_height: int,
    sight: vision.FieldOfView | None = None,
) -> dict[str, object] | None:
    if token.boxed_unit is not None or token.visibility == "gm_only":
        return None
    # Cast miniatures are part of the encounter. Only explicit public markers
    # (e.g. a party pin) can stay on top of a covered region.
    needs_reveal = token.visibility == "hidden_until_revealed" or (fog_enabled and token.miniature)
    if sight is not None:
        if token.id not in sight.actors:
            return None
    elif needs_reveal and not _is_fog_point_visible(fog_mask, token.x, token.y, map_width, map_height):
        return None

    payload: dict[str, object] = {
        "id": token.id,
        # The shared display tracks pieces by token ID. Keep the link to
        # the character and the private sheet on the GM side.
        "entity_id": None,
        "name": (_nickname(db, token) or (_cast_display_name(token.name) if token.cast_key else token.name))
        if token.label_visibility == "player_visible" else None,
        "x": token.x,
        "y": token.y,
        "width": token.width,
        "height": token.height,
        "rotation": token.rotation,
        "style": {
            "shape": token.shape,
            "color": token.color,
            "border_color": token.border_color,
            "opacity": token.opacity,
        },
        "status": _parse_json_list(token.status_json),
    }
    carving = character_figures.carving(db, token)
    if carving:
        payload["carving"] = carving.model_dump()
    if sight is not None:
        payload["tone"] = sight.actors[token.id]
    asset = db.get(Asset, token.asset_id) if token.asset_id else None
    if (
        asset is not None
        and asset.visibility == "public_displayable"
        and asset.kind in IMAGE_ASSET_KINDS
        and asset.mime_type.startswith("image/")
        and asset.width is not None
        and asset.height is not None
    ):
        payload["asset_id"] = asset.id
        payload["asset_url"] = f"/api/player-display/assets/{asset.id}/blob"
        payload["mime_type"] = asset.mime_type
        payload["asset_width"] = asset.width
        payload["asset_height"] = asset.height
    else:
        payload["asset_id"] = None
        payload["asset_url"] = None
    return payload


def _public_tokens_payload(
    db: Session, settings, scene_map: SceneMap, campaign_map: CampaignMap, *, include_terrain: bool,
    sight: vision.FieldOfView | None = None,
) -> list[dict[str, object]]:  # noqa: ANN001
    fog = _fog_for_scene_map(db, scene_map.id)
    fog_mask = None if sight else _load_visible_fog_mask(settings, fog, campaign_map.width, campaign_map.height)
    public_tokens: list[dict[str, object]] = []
    for token in _tokens_for_scene_map(db, scene_map.id):
        payload = _public_token_payload(
            db,
            token,
            fog_mask=fog_mask,
            fog_enabled=bool(fog and fog.enabled),
            map_width=campaign_map.width,
            map_height=campaign_map.height,
            sight=sight,
        )
        if payload is not None:
            if include_terrain:
                payload.update(surface=token.surface, miniature=token.miniature)
            public_tokens.append(payload)
    return public_tokens


def _create_public_map_payload(
    db: Session, settings, scene_map: SceneMap, *, published: dict[str, object] | None = None,
) -> dict[str, object]:  # noqa: ANN001
    campaign_map = _require_map(db, scene_map.map_id)
    asset = _require_asset(db, campaign_map.asset_id)
    if asset.visibility != "public_displayable":
        raise api_error(400, "asset_not_public_displayable", "Asset is not public displayable")
    if asset.kind != "map_image" or not asset.mime_type.startswith("image/"):
        raise api_error(400, "asset_not_displayable_map", "Asset is not a displayable map")
    if asset.width is None or asset.height is None:
        raise api_error(400, "asset_missing_image_metadata", "Asset is missing image metadata")

    public_payload: dict[str, object] = {
        "type": "map",
        "scene_map_id": scene_map.id,
        "map_id": campaign_map.id,
        "asset_id": asset.id,
        "asset_url": f"/api/player-display/assets/{asset.id}/blob",
        "mime_type": asset.mime_type,
        "width": campaign_map.width,
        "height": campaign_map.height,
        "title": campaign_map.name,
        "fit_mode": scene_map.player_fit_mode,
        "grid": {
            "type": "square",
            "visible": scene_map.player_grid_visible and campaign_map.grid_enabled,
            "size_px": campaign_map.grid_size_px,
            "offset_x": campaign_map.grid_offset_x,
            "offset_y": campaign_map.grid_offset_y,
            "color": campaign_map.grid_color,
            "opacity": campaign_map.grid_opacity,
        },
    }
    fog_payload = _public_fog_payload(db, scene_map)
    if fog_payload is not None:
        public_payload["fog"] = fog_payload
    # Keep the published view when an edit changes only the mask or cast.
    kind = packs.board_kind(db, campaign_map, asset)
    if published and kind.startswith("pack-"):
        _, board = packs.package_board(db, kind)
        if board.legacy and published.get("terrain") == board.legacy:
            published = {**published, "terrain": kind}
    projected, flat = vision.display_layout(scene_map, kind, published)
    if not flat:
        public_payload["terrain"] = projected
        if projected.startswith("pack-"):
            book, board = packs.package_board(db, projected)
            if board.variants:
                state = packs.binding(_require_campaign(db, scene_map.campaign_id))
                public_payload["decor"] = (published["decor"] if published and "decor" in published
                                           else packs.decor(book, board, state))
    sight = None
    if vision.Settings.model_validate_json(scene_map.vision_json).mode != "manual":
        fog = _fog_for_scene_map(db, scene_map.id)
        pieces = _tokens_for_scene_map(db, scene_map.id)
        sight = vision.projection(scene_map, campaign_map, projected, flat,
            pieces, _vision_mask(settings, fog, campaign_map),
            _vision_context(db, settings, scene_map, campaign_map, asset, projected, pieces), commit=True)
        field = sight.wire()
        # A self-contained revision: the next mask and tokens travel together.
        digest = hashlib.sha256(_canonical_json(field).encode()).hexdigest()[:12]
        public_payload["fog"] = dict(enabled=True, mask_id="sight", mask_url="sight:" + digest,
            revision=int(digest, 16), width=campaign_map.width, height=campaign_map.height, sight=field)
    public_payload["tokens"] = _public_tokens_payload(
        db, settings, scene_map, campaign_map, include_terrain="terrain" in public_payload, sight=sight
    )
    return public_payload


def _canonical_json(value: dict[str, object]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _public_payload_before_token_mutation(db: Session, settings, scene_map: SceneMap) -> dict[str, object] | None:  # noqa: ANN001
    display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    payload = _parse_json_object(display.payload_json) if display else {}
    if display is None or display.mode != "map" or payload.get("scene_map_id") != scene_map.id:
        return None
    # Compare against what was actually published. Never explore the old
    # position by re-running projection before an edit.
    return payload


def _status_json(value: list[dict[str, object]] | None) -> str:
    return json.dumps(value or [])


def _apply_token_data(
    db: Session,
    token: SceneMapToken,
    campaign_map: CampaignMap,
    data: dict[str, object],
) -> None:
    normalized = _normalize_token_payload(data, campaign_map)
    if "miniature" in data:
        if data["miniature"] == "hero" and not db.get(CharacterFigure, token.id):
            raise api_error(422, "unknown_figure", "Избери фигурката на героя от кутийката.")
        packs.check_piece(db, _require_campaign(db, token.campaign_id), data["miniature"])
        token.miniature = data["miniature"]
    if any(normalized.get(axis) is not None and normalized[axis] != getattr(token, axis) for axis in ("x", "y")):
        token.surface = packs.support(db, campaign_map, normalized.get("x", token.x),
                                      normalized.get("y", token.y), token.surface)
    if "asset_id" in data:
        asset_id = data["asset_id"]
        _validate_token_asset(db, token.campaign_id, asset_id if asset_id is not None else None)
        token.asset_id = str(asset_id) if asset_id is not None else None
    if "status" in normalized and normalized["status"] is not None:
        token.status_json = _status_json(normalized["status"])  # type: ignore[arg-type]
    if "entity_id" in normalized:
        entity_id = normalized["entity_id"] if normalized["entity_id"] is None else str(normalized["entity_id"])
        if entity_id != token.entity_id and db.get(CharacterFigure, token.id):
            raise api_error(422, "personal_figure", "Личната фигурка е свързана с героя от листа.")
        _validate_entity_reference(db, token.campaign_id, entity_id)
        vision.rebind(db, _require_campaign(db, token.campaign_id), token, entity_id)
    for key in (
        "name",
        "x",
        "y",
        "width",
        "height",
        "rotation",
        "z_index",
        "visibility",
        "label_visibility",
        "shape",
        "color",
        "border_color",
        "opacity",
    ):
        if key in normalized and normalized[key] is not None:
            setattr(token, key, normalized[key])
    token.updated_at = utc_now_z()


def _activate_scene_map(db: Session, scene_map: SceneMap) -> None:
    now = utc_now_z()
    db.execute(
        update(SceneMap)
        .where(SceneMap.scene_id == scene_map.scene_id, SceneMap.is_active.is_(True))
        .values(is_active=False, updated_at=now)
    )
    db.flush()
    scene_map.is_active = True
    scene_map.updated_at = now


def _runtime_row(db: Session) -> AppRuntime:
    runtime = db.get(AppRuntime, RUNTIME_ID)
    if runtime is None:
        runtime = AppRuntime(
            id=RUNTIME_ID,
            active_campaign_id=None,
            active_session_id=None,
            active_scene_id=None,
            updated_at=utc_now_z(),
        )
        db.add(runtime)
        db.flush()
    return runtime


def _runtime_response(db: Session) -> RuntimeOut:
    runtime = db.get(AppRuntime, RUNTIME_ID)
    if runtime is None:
        return RuntimeOut(
            active_campaign_id=None,
            active_campaign_name=None,
            active_session_id=None,
            active_session_title=None,
            active_scene_id=None,
            active_scene_title=None,
            updated_at=utc_now_z(),
        )

    campaign = db.get(Campaign, runtime.active_campaign_id) if runtime.active_campaign_id else None
    session = db.get(CampaignSession, runtime.active_session_id) if runtime.active_session_id else None
    scene = db.get(Scene, runtime.active_scene_id) if runtime.active_scene_id else None
    return RuntimeOut(
        active_campaign_id=runtime.active_campaign_id,
        active_campaign_name=campaign.name if campaign else None,
        active_session_id=runtime.active_session_id,
        active_session_title=session.title if session else None,
        active_scene_id=runtime.active_scene_id,
        active_scene_title=scene.title if scene else None,
        updated_at=runtime.updated_at,
    )


def _parse_json_object(value: str) -> dict[str, object]:
    try:
        parsed = json.loads(value or "{}")
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _player_display_row(db: Session) -> PlayerDisplayRuntime:
    runtime = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    if runtime is None:
        runtime = PlayerDisplayRuntime(
            id=PLAYER_DISPLAY_ID,
            mode="blackout",
            active_campaign_id=None,
            active_session_id=None,
            active_scene_id=None,
            title=None,
            subtitle=None,
            payload_json="{}",
            revision=1,
            identify_revision=0,
            identify_until=None,
            updated_at=utc_now_z(),
        )
        db.add(runtime)
        db.flush()
    return runtime


def _player_display_response(db: Session) -> PlayerDisplayOut:
    display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    if display is None:
        return PlayerDisplayOut(
            mode="blackout",
            title=None,
            subtitle=None,
            active_campaign_id=None,
            active_campaign_name=None,
            active_session_id=None,
            active_session_title=None,
            active_scene_id=None,
            active_scene_title=None,
            payload={},
            revision=1,
            identify_revision=0,
            identify_until=None,
            updated_at=utc_now_z(),
        )

    campaign = db.get(Campaign, display.active_campaign_id) if display.active_campaign_id else None
    session = db.get(CampaignSession, display.active_session_id) if display.active_session_id else None
    scene = db.get(Scene, display.active_scene_id) if display.active_scene_id else None
    return PlayerDisplayOut(
        mode=display.mode,
        title=display.title,
        subtitle=display.subtitle,
        active_campaign_id=display.active_campaign_id,
        active_campaign_name=campaign.name if campaign else None,
        active_session_id=display.active_session_id,
        active_session_title=session.title if session else None,
        active_scene_id=display.active_scene_id,
        active_scene_title=scene.title if scene else None,
        payload=_parse_json_object(display.payload_json),
        revision=display.revision,
        identify_revision=display.identify_revision,
        identify_until=display.identify_until,
        updated_at=display.updated_at,
    )


def _display_subtitle(campaign: Campaign | None, session: CampaignSession | None) -> str | None:
    if session is not None:
        return session.title
    if campaign is not None:
        return campaign.name
    return None


def _apply_scene_title(display: PlayerDisplayRuntime, db: Session, scene: Scene) -> None:
    campaign = db.get(Campaign, scene.campaign_id)
    session = db.get(CampaignSession, scene.session_id) if scene.session_id else None
    display.mode = "scene_title"
    display.active_campaign_id = scene.campaign_id
    display.active_session_id = scene.session_id
    display.active_scene_id = scene.id
    display.title = scene.title
    display.subtitle = _display_subtitle(campaign, session)
    display.payload_json = "{}"
    display.revision += 1
    display.updated_at = utc_now_z()


def _apply_image_display(display: PlayerDisplayRuntime, db: Session, asset: Asset, payload: ShowImageIn) -> None:
    if asset.visibility != "public_displayable":
        raise api_error(400, "asset_not_public_displayable", "Asset is not public displayable")
    if asset.kind not in IMAGE_ASSET_KINDS or not asset.mime_type.startswith("image/"):
        raise api_error(400, "asset_not_displayable_image", "Asset is not a displayable image")
    if asset.width is None or asset.height is None:
        raise api_error(400, "asset_missing_image_metadata", "Asset is missing image metadata")
    if payload.fit_mode not in DISPLAY_FIT_MODES:
        raise api_error(400, "invalid_fit_mode", "Fit mode is invalid")

    campaign = db.get(Campaign, asset.campaign_id)
    title = payload.title or asset.name
    public_payload = {
        "type": "image",
        "asset_id": asset.id,
        "asset_url": f"/api/player-display/assets/{asset.id}/blob",
        "mime_type": asset.mime_type,
        "width": asset.width,
        "height": asset.height,
        "title": title,
        "caption": payload.caption,
        "fit_mode": payload.fit_mode,
    }
    display.mode = "image"
    display.active_campaign_id = asset.campaign_id
    display.active_session_id = None
    display.active_scene_id = None
    display.title = title
    display.subtitle = campaign.name if campaign else None
    display.payload_json = json.dumps(public_payload)
    display.revision += 1
    display.updated_at = utc_now_z()


def _ensure_blob_exists(settings, asset: Asset) -> None:  # noqa: ANN001
    try:
        path = resolve_asset_path(settings, asset.relative_path)
    except AssetImportError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    if not path.exists() or not path.is_file():
        raise api_error(404, "asset_blob_not_found", "Asset blob not found")


def _apply_map_display(display: PlayerDisplayRuntime, db: Session, settings, scene_map: SceneMap,
                       resume_terrain: str | None = None) -> None:  # noqa: ANN001
    campaign_map = _require_map(db, scene_map.map_id)
    # Resume only the projection choice. Recheck assets, cast and current fog
    # exactly as for a live update, never restore an old public snapshot.
    published = {"terrain": resume_terrain} if resume_terrain is not None else None
    public_payload = _create_public_map_payload(db, settings, scene_map, published=published)
    display.mode = "map"
    display.active_campaign_id = scene_map.campaign_id
    display.active_session_id = None
    display.active_scene_id = scene_map.scene_id
    display.title = campaign_map.name
    display.subtitle = None
    display.payload_json = json.dumps(public_payload)
    display.revision += 1
    display.updated_at = utc_now_z()


def _publish_staged_scene_display(db: Session, settings, scene: Scene, context: SceneContext) -> None:  # noqa: ANN001
    display = _player_display_row(db)
    mode = context.staged_display_mode
    if mode == "none":
        raise api_error(400, "no_staged_display", "No staged display is configured")
    if mode == "blackout":
        display.mode = "blackout"
        display.title = None
        display.subtitle = None
        display.payload_json = "{}"
        display.revision += 1
        display.updated_at = utc_now_z()
        return
    if mode == "intermission":
        campaign = db.get(Campaign, scene.campaign_id)
        session = db.get(CampaignSession, scene.session_id) if scene.session_id else None
        display.mode = "intermission"
        display.active_campaign_id = scene.campaign_id
        display.active_session_id = scene.session_id
        display.active_scene_id = scene.id
        display.title = "Intermission"
        display.subtitle = _display_subtitle(campaign, session)
        display.payload_json = "{}"
        display.revision += 1
        display.updated_at = utc_now_z()
        return
    if mode == "scene_title":
        _apply_scene_title(display, db, scene)
        return
    if mode == "active_map":
        scene_map = _active_scene_map(db, scene.id)
        if scene_map is None:
            raise api_error(400, "active_scene_map_required", "Active scene map is required")
        campaign_map = _require_map(db, scene_map.map_id)
        asset = _require_asset(db, campaign_map.asset_id)
        _ensure_blob_exists(settings, asset)
        _apply_map_display(display, db, settings, scene_map)
        return
    if mode == "initiative":
        if context.active_encounter_id is None:
            raise api_error(400, "active_encounter_required", "Active encounter is required")
        encounter = _require_combat_encounter(db, context.active_encounter_id)
        if encounter.scene_id != scene.id or encounter.campaign_id != scene.campaign_id:
            raise api_error(400, "combat_encounter_scene_mismatch", "Combat encounter is not linked to this scene")
        _apply_initiative_display(display, db, encounter)
        return
    if mode == "public_snippet":
        if context.staged_public_snippet_id is None:
            raise api_error(400, "staged_public_snippet_required", "A staged public snippet is required")
        snippet = _require_public_snippet(db, context.staged_public_snippet_id)
        if snippet.campaign_id != scene.campaign_id:
            raise api_error(400, "public_snippet_campaign_mismatch", "Public snippet does not belong to scene campaign")
        if _scene_public_snippet_link(db, scene.id, snippet.id) is None:
            raise api_error(400, "public_snippet_not_linked_to_scene", "Public snippet is not linked to this scene")
        _apply_text_display(display, db, snippet)
        return
    raise api_error(400, "invalid_staged_display_mode", "Staged display mode is invalid")


def _apply_fog_operation_to_mask(mask, operation: FogOperationIn) -> None:  # noqa: ANN001
    operation_type = operation.type
    try:
        if operation_type in {"reveal_rect", "hide_rect"}:
            if operation.rect is None:
                raise api_error(400, "invalid_fog_operation", "Rectangle operation requires rect")
            apply_rect(
                mask,
                FogRect(
                    x=operation.rect.x,
                    y=operation.rect.y,
                    width=operation.rect.width,
                    height=operation.rect.height,
                ),
                reveal=operation_type == "reveal_rect",
            )
            return
        if operation_type in {"reveal_brush", "hide_brush"}:
            if operation.points is None or operation.radius is None:
                raise api_error(400, "invalid_fog_operation", "Brush operation requires points and radius")
            apply_brush(
                mask,
                [FogPoint(x=point.x, y=point.y) for point in operation.points],
                operation.radius,
                reveal=operation_type == "reveal_brush",
            )
            return
        if operation_type in {"reveal_all", "hide_all"}:
            apply_all(mask, reveal=operation_type == "reveal_all")
            return
    except FogStoreError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    raise api_error(400, "invalid_fog_operation", "Fog operation type is invalid")


def _republish_scene_map_if_public_payload_changed(
    db: Session,
    settings,  # noqa: ANN001
    scene_map: SceneMap,
    before_payload: dict[str, object] | None = None,
) -> PlayerDisplayOut | None:
    display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    payload = _parse_json_object(display.payload_json) if display else {}
    if display is None or display.mode != "map" or payload.get("scene_map_id") != scene_map.id:
        return None
    next_payload = _create_public_map_payload(db, settings, scene_map, published=payload)
    if before_payload is not None and _canonical_json(before_payload) == _canonical_json(next_payload):
        return None
    display.payload_json = json.dumps(next_payload)
    display.revision += 1
    display.updated_at = utc_now_z()
    return _player_display_response(db)


def _widget_out(widget: WorkspaceWidget) -> WorkspaceWidgetOut:
    return WorkspaceWidgetOut(
        id=widget.id,
        scope_type=widget.scope_type,
        scope_id=widget.scope_id,
        kind=widget.kind,
        title=widget.title,
        x=widget.x,
        y=widget.y,
        width=widget.width,
        height=widget.height,
        z_index=widget.z_index,
        locked=widget.locked,
        minimized=widget.minimized,
        config=_parse_json_object(widget.config_json),
        created_at=widget.created_at,
        updated_at=widget.updated_at,
    )


def _workspace_widgets(db: Session) -> list[WorkspaceWidget]:
    return list(
        db.scalars(
            select(WorkspaceWidget)
            .where(WorkspaceWidget.scope_type == "global", WorkspaceWidget.scope_id.is_(None))
            .order_by(WorkspaceWidget.z_index, WorkspaceWidget.title, WorkspaceWidget.id)
        )
    )


def _workspace_response(db: Session) -> WorkspaceWidgetsOut:
    widgets = _workspace_widgets(db)
    updated_at = max((widget.updated_at for widget in widgets), default=utc_now_z())
    return WorkspaceWidgetsOut(widgets=[_widget_out(widget) for widget in widgets], updated_at=updated_at)


def _require_workspace_widget(db: Session, widget_id: UUID | str) -> WorkspaceWidget:
    widget = db.get(WorkspaceWidget, str(widget_id))
    if widget is None:
        raise api_error(404, "workspace_widget_not_found", "Workspace widget not found")
    return widget


@router.get("/health")
def health(request: Request, db: DbSession) -> dict[str, str | None]:
    settings = request.app.state.settings
    status_value = "ok"
    db_status = "ok"
    try:
        assert_database_ok(settings)
    except Exception:
        status_value = "error"
        db_status = "error"
    return {
        "status": status_value,
        "db": db_status,
        "schema_version": get_schema_version(db),
        "db_path": settings.short_db_path(),
        "time": utc_now_z(),
    }


@router.get("/api/meta")
def meta(request: Request, db: DbSession) -> dict[str, str | None]:
    settings = request.app.state.settings
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "db_path": settings.short_db_path(),
        "schema_version": get_schema_version(db),
        "seed_version": get_app_meta(db, SEED_META_KEY) or None,
        "expected_seed_version": DEMO_SEED_VERSION,
    }


def _artifact_out(path: Path | None, *, download: bool = False) -> StorageArtifactOut | None:
    if path is None:
        return None
    return StorageArtifactOut(
        archive_name=path.name,
        byte_size=path.stat().st_size,
        created_at=iso_from_timestamp(path),
        download_url=f"/api/storage/exports/{path.name}" if download else None,
    )


@router.get("/api/storage/status", response_model=StorageStatusOut)
def storage_status(request: Request, db: DbSession) -> StorageStatusOut:
    settings = request.app.state.settings
    settings.ensure_directories()
    latest_backup_path = latest_file(settings.backup_dir, "*.sqlite3")
    latest_export_path = latest_file(settings.export_dir, "*.export.tar.gz")
    private_demo_name_map_active = (get_app_meta(db, "demo_private_name_map_active") or "").lower() == "true"
    return StorageStatusOut(
        profile=profile_hint(settings),
        db_path=settings.short_db_path(),
        asset_dir=settings.short_path(settings.asset_dir),
        backup_dir=settings.short_path(settings.backup_dir),
        export_dir=settings.short_path(settings.export_dir),
        db_size_bytes=settings.db_path.stat().st_size if settings.db_path.exists() else 0,
        asset_size_bytes=directory_size(settings.asset_dir, exclude_tmp=True),
        latest_backup=_artifact_out(latest_backup_path),
        latest_export=_artifact_out(latest_export_path, download=True),
        schema_version=get_schema_version(db),
        seed_version=get_app_meta(db, SEED_META_KEY) or None,
        expected_seed_version=DEMO_SEED_VERSION,
        private_demo_name_map_active=private_demo_name_map_active,
    )


@router.post("/api/storage/backup", response_model=StorageArtifactOut)
def create_storage_backup(request: Request) -> StorageArtifactOut:
    settings = request.app.state.settings
    backup_path = backup_database(settings)
    if backup_path is None:
        raise api_error(404, "database_not_found", "Database file does not exist")
    return _artifact_out(backup_path)  # type: ignore[return-value]


@router.post("/api/storage/export", response_model=StorageArtifactOut)
def create_storage_export(request: Request, include_llm_history: bool = False) -> StorageArtifactOut:
    try:
        artifact = create_export_archive(request.app.state.settings, include_llm_history=include_llm_history)
    except StorageExportError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    return StorageArtifactOut(
        archive_name=artifact.archive_name,
        byte_size=artifact.byte_size,
        created_at=artifact.created_at,
        download_url=f"/api/storage/exports/{artifact.archive_name}",
    )


@router.get("/api/storage/exports/{archive_name}")
def download_storage_export(archive_name: str, request: Request) -> FileResponse:
    if "/" in archive_name or "\\" in archive_name or not archive_name.endswith(".export.tar.gz"):
        raise api_error(400, "invalid_export_name", "Invalid export archive name")
    settings = request.app.state.settings
    path = (settings.export_dir / archive_name).resolve()
    try:
        path.relative_to(settings.export_dir.resolve())
    except ValueError:
        raise api_error(400, "invalid_export_name", "Invalid export archive name") from None
    if not path.exists() or not path.is_file():
        raise api_error(404, "export_not_found", "Export archive not found")
    return FileResponse(path, media_type="application/gzip", filename=archive_name)


@router.get("/api/campaigns", response_model=list[CampaignOut])
def list_campaigns(db: DbSession) -> list[Campaign]:
    return list(db.scalars(select(Campaign).order_by(Campaign.name)))


@router.post("/api/campaigns", response_model=CampaignOut, status_code=status.HTTP_201_CREATED)
def create_campaign(payload: CampaignCreate, db: DbSession) -> Campaign:
    now = utc_now_z()
    campaign = Campaign(
        id=_new_id(),
        name=payload.name,
        description=payload.description,
        created_at=now,
        updated_at=now,
    )
    with db.begin():
        db.add(campaign)
    return campaign


@router.get("/api/campaigns/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: UUID, db: DbSession) -> Campaign:
    return _require_campaign(db, campaign_id)


@router.get("/api/campaigns/{campaign_id}/assets", response_model=list[AssetOut])
def list_assets(campaign_id: UUID, db: DbSession) -> list[AssetOut]:
    _require_campaign(db, campaign_id)
    assets = db.scalars(select(Asset).where(Asset.campaign_id == str(campaign_id)).order_by(Asset.name, Asset.id))
    return [_asset_out(asset) for asset in assets]


@router.get("/api/assets/{asset_id}/blob")
def get_asset_blob(asset_id: UUID, request: Request, db: DbSession) -> FileResponse:
    asset = _require_asset(db, asset_id)
    try:
        path = resolve_asset_path(request.app.state.settings, asset.relative_path)
    except AssetImportError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    if not path.exists() or not path.is_file():
        raise api_error(404, "asset_blob_not_found", "Asset blob not found")
    return FileResponse(path, media_type=asset.mime_type)


@router.patch("/api/assets/{asset_id}/visibility", response_model=AssetOut)
def patch_asset_visibility(asset_id: UUID, payload: AssetVisibilityPatch, db: DbSession) -> AssetOut:
    # Permission to use an image on the display is separate from publishing it.
    with db.begin():
        asset = _require_asset(db, asset_id)
        asset.visibility = payload.visibility
        asset.updated_at = utc_now_z()
        db.flush()
        result = _asset_out(asset)
    return result


@router.post(
    "/api/campaigns/{campaign_id}/assets/upload",
    response_model=AssetOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_asset(
    campaign_id: UUID,
    request: Request,
    db: DbSession,
    file: UploadFile = File(...),
    kind: str = Form("handout_image"),
    visibility: str = Form("private"),
    name: str | None = Form(None),
    tags: str | None = Form(None),
) -> AssetOut:
    kind = _require_image_asset_kind(kind.strip())
    visibility = _require_asset_visibility(visibility.strip())
    with db.begin():
        _require_campaign(db, campaign_id)
    try:
        stored = store_image_stream(request.app.state.settings, file.file, file.filename)
    except AssetImportError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    with db.begin():
        _require_campaign(db, campaign_id)
        asset = _create_asset_record(
            db,
            campaign_id,
            kind=kind,
            visibility=visibility,
            name=name,
            tags=tags,
            stored=stored,
        )
    return _asset_out(asset)


@router.post(
    "/api/campaigns/{campaign_id}/assets/upload-batch",
    response_model=AssetBatchUploadOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_asset_batch(
    campaign_id: UUID,
    request: Request,
    db: DbSession,
    files: list[UploadFile] = File(...),
    kind: str = Form("handout_image"),
    visibility: str = Form("private"),
    tags: str | None = Form(None),
    auto_create_maps: bool = Form(False),
) -> AssetBatchUploadOut:
    kind = _require_image_asset_kind(kind.strip())
    visibility = _require_asset_visibility(visibility.strip())
    should_create_maps = auto_create_maps and kind == "map_image"
    results: list[AssetBatchItemOut] = []
    with db.begin():
        _require_campaign(db, campaign_id)
    for upload in files:
        filename = upload.filename or "uploaded-image"
        try:
            stored = store_image_stream(request.app.state.settings, upload.file, upload.filename)
            with db.begin():
                _require_campaign(db, campaign_id)
                asset = _create_asset_record(
                    db,
                    campaign_id,
                    kind=kind,
                    visibility=visibility,
                    name=None,
                    tags=tags,
                    stored=stored,
                )
                campaign_map = None
                if should_create_maps:
                    campaign_map, _ = _create_campaign_map_for_asset(db, campaign_id, asset, name=asset.name)
            results.append(
                AssetBatchItemOut(
                    filename=filename,
                    asset=_asset_out(asset),
                    map=_map_out(db, campaign_map) if campaign_map is not None else None,
                )
            )
        except AssetImportError as error:
            results.append(_batch_error(filename, error.code, error.message))
    return AssetBatchUploadOut(results=results)


@router.get("/api/terrain/{kind}")
def terrain_layout(kind: str) -> dict:
    # Only public, immutable bundled layouts. No campaign or token data.
    if kind.startswith("pack-") or kind not in terrain.LAYOUTS:
        raise api_error(404, "terrain_not_found", "Непозната карта.")
    return {k:v for k,v in terrain.LAYOUTS[kind].items() if k != "sight"}


@router.get("/api/bundled-asset-packs", response_model=list[BundledPackOut])
def list_bundled_asset_packs(request: Request) -> list[BundledPackOut]:
    try:
        packs = load_bundled_packs(request.app.state.settings)
    except BundledAssetPackError as error:
        raise api_error(500, error.code, error.message) from error
    for pack in packs:
        map_search.schedule(pack)
    return [
        BundledPackOut(
            id=pack.id,
            title=pack.title,
            asset_count=pack.asset_count,
            category_count=pack.category_count,
            collections=list(pack.collections),
        )
        for pack in packs
    ]


@router.get("/api/bundled-asset-packs/{pack_id}/maps", response_model=list[BundledMapOut])
def list_bundled_asset_pack_maps(pack_id: str, request: Request) -> list[BundledMapOut]:
    try:
        for pack in load_bundled_packs(request.app.state.settings):
            if pack.id == pack_id:
                map_search.schedule(pack)
                return [_bundled_map_out(pack.id, bundled_map) for bundled_map in pack.maps]
    except BundledAssetPackError as error:
        raise api_error(500, error.code, error.message) from error
    raise api_error(404, "bundled_pack_not_found", "Bundled asset pack not found")


@router.post("/api/bundled-asset-packs/{pack_id}/search", response_model=BundledMapMatches)
def search_bundled_maps(pack_id: str, body: BundledMapSearch, request: Request) -> BundledMapMatches:
    if bool(body.query) == bool(body.similar_to):
        raise api_error(422, "invalid_map_search", "Избери карта или въведи описание.")
    try:
        for pack in load_bundled_packs(request.app.state.settings):
            if pack.id == pack_id:
                if body.similar_to and not any(m.id == body.similar_to for m in pack.maps):
                    raise api_error(404, "bundled_map_not_found", "Картата липсва в комплекта.")
                ids = map_search.search(pack, body.query, body.similar_to)
                return BundledMapMatches(
                    available=ids is not None, ids=ids or [], indexing=ids is None and map_search.indexing(pack)
                )
    except BundledAssetPackError as error:
        raise api_error(500, error.code, error.message) from error
    raise api_error(404, "bundled_pack_not_found", "Bundled asset pack not found")


@router.get("/api/bundled-asset-packs/{pack_id}/maps/{asset_id}/preview")
def bundled_map_preview(pack_id: str, asset_id: str, request: Request) -> FileResponse:
    try:
        pack, bundled_map = find_bundled_map(request.app.state.settings, pack_id, asset_id)
    except BundledAssetPackError as error:
        code = 404 if error.code in {"bundled_pack_not_found", "bundled_asset_not_found"} else 500
        raise api_error(code, error.code, error.message) from error
    # Resolve again because the manifest cache can outlive a local file/symlink change.
    image_path = bundled_map.path.resolve()
    if not image_path.is_relative_to(pack.root.resolve()) or not image_path.is_file():
        raise api_error(404, "bundled_asset_not_found", "Bundled asset not found")
    return FileResponse(image_path)


@router.post(
    "/api/campaigns/{campaign_id}/bundled-maps",
    response_model=BundledMapCreateOut,
    status_code=status.HTTP_201_CREATED,
)
def add_bundled_map_to_campaign(campaign_id: UUID, payload: BundledMapCreate, request: Request, db: DbSession) -> BundledMapCreateOut:
    try:
        pack, bundled_map = find_bundled_map(request.app.state.settings, payload.pack_id, payload.asset_id)
    except BundledAssetPackError as error:
        status_code = 404 if error.code in {"bundled_pack_not_found", "bundled_asset_not_found"} else 500
        raise api_error(status_code, error.code, error.message) from error
    asset_id = deterministic_uuid(f"bundled-map-asset:{campaign_id}:{pack.id}:{bundled_map.id}")
    map_id = deterministic_uuid(f"bundled-map:{campaign_id}:{pack.id}:{bundled_map.id}")
    created_asset = False
    with db.begin():
        _require_campaign(db, campaign_id)
        asset = db.get(Asset, asset_id)
        if asset is None:
            try:
                stored = store_image_path(request.app.state.settings, bundled_map.path)
            except AssetImportError as error:
                raise api_error(error.status_code, error.code, error.message) from error
            asset = Asset(
                id=asset_id,
                campaign_id=str(campaign_id),
                kind="map_image",
                visibility="public_displayable",
                name=_clean_asset_name(payload.name, bundled_map.title),
                mime_type=stored.mime_type,
                byte_size=stored.byte_size,
                checksum=stored.checksum,
                relative_path=stored.relative_path,
                original_filename=stored.original_filename,
                width=stored.width,
                height=stored.height,
                duration_ms=None,
                tags_json=json.dumps(_normalize_tags([*bundled_map.tags, "bundled", pack.id, bundled_map.category_key])),
                created_at=utc_now_z(),
                updated_at=utc_now_z(),
            )
            db.add(asset)
            created_asset = True
        campaign_map, created_map = _create_campaign_map_for_asset(
            db,
            campaign_id,
            asset,
            name=payload.name or bundled_map.title,
            map_id=map_id,
            grid_enabled=True,
            grid_size_px=bundled_map.grid.px_per_cell,
            grid_offset_x=bundled_map.grid.offset_x,
            grid_offset_y=bundled_map.grid.offset_y,
        )
    return BundledMapCreateOut(asset=_asset_out(asset), map=_map_out(db, campaign_map), created_asset=created_asset, created_map=created_map)


@router.get("/api/campaigns/{campaign_id}/entities", response_model=EntitiesOut)
def list_entities(campaign_id: UUID, db: DbSession) -> EntitiesOut:
    _require_campaign(db, campaign_id)
    return _entities_response(db, str(campaign_id))


def _refresh_character_vision(
    db: Session, request: Request, campaign_id: str, entity_ids: set[str] | None = None
):
    """Update an already visible PC on the shared display without changing scenes."""
    display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    if not display or display.mode != "map":
        return
    public = _parse_json_object(display.payload_json)
    link = (
        db.get(SceneMap, public.get("scene_map_id"))
        if public.get("scene_map_id")
        else None
    )
    if (
        not link
        or link.campaign_id != campaign_id
        or vision.Settings.model_validate_json(link.vision_json).mode == "manual"
    ):
        return
    pieces = select(SceneMapToken.id).where(
        SceneMapToken.scene_map_id == link.id,
        SceneMapToken.boxed_unit.is_(None),
        SceneMapToken.visibility != "gm_only",
    )
    if entity_ids is None:
        pieces = pieces.join(Entity, SceneMapToken.entity_id == Entity.id).where(
            Entity.kind == "pc"
        )
    else:
        pieces = pieces.where(SceneMapToken.entity_id.in_(entity_ids))
    if db.scalar(pieces.limit(1)):
        return _republish_scene_map_if_public_payload_changed(
            db, request.app.state.settings, link, public
        )


@router.post("/api/campaigns/{campaign_id}/character-sheets/preview")
def preview_character_sheet(
    campaign_id: UUID,
    request: Request,
    db: DbSession,
    provider: Annotated[str, Form()],
    provider_revision: Annotated[str | None, Form()] = None,
    session_id: Annotated[UUID | None, Form()] = None,
    text_input: Annotated[str, Form()] = "",
    files: Annotated[list[UploadFile] | None, File()] = None,
    portrait: Annotated[UploadFile | None, File()] = None,
    make_figure: Annotated[bool, Form()] = False,
    figure_only: Annotated[bool, Form()] = False,
):
    from backend.app import sheet_import

    _require_gm_request(request)
    _require_campaign(db, campaign_id)
    profile = sheet_import.select_profile(
        db, request, campaign_id, session_id, provider, provider_revision
    )
    # Rendering and model I/O do not need a database transaction.
    db.rollback()
    return sheet_import.extract(
        profile, text_input, files or [], make_figure=make_figure, figure_only=figure_only, portrait=portrait
    )


def _sheet_pc(db, campaign_id, entity_id):
    entity = _validate_entity_reference(db, str(campaign_id), str(entity_id))
    if not entity or entity.kind != "pc":
        raise api_error(422, "not_pc", "Избери герой на играч.")
    return entity


@router.get("/api/campaigns/{campaign_id}/character-sheets/{entity_id}")
def get_character_sheet(
    campaign_id: UUID, entity_id: UUID, request: Request, db: DbSession
):
    _require_gm_request(request)
    return character_sheets.view(_sheet_pc(db, campaign_id, entity_id), db)


@router.post("/api/campaigns/{campaign_id}/character-sheets", status_code=201)
def create_character_sheet(
    campaign_id: UUID,
    payload: character_sheets.Reviewed,
    request: Request,
    db: DbSession,
):
    _require_gm_request(request)
    if not payload.sheet.name:
        raise api_error(422, "missing_name", "Напиши името на героя.")
    with db.begin():
        _require_campaign(db, campaign_id)
        now = utc_now_z()
        entity = Entity(
            id=_new_id(),
            campaign_id=str(campaign_id),
            name=payload.sheet.name,
            kind="pc",
            visibility="private",
            created_at=now,
            updated_at=now,
        )
        character_sheets.store(entity, payload.sheet)
        db.add(entity)
        db.flush()
        character_figures.save(db, entity, payload.figure)
    return {"entity": _entity_out(db, entity), **character_sheets.view(entity, db)}


@router.put("/api/campaigns/{campaign_id}/character-sheets/{entity_id}")
def update_character_sheet(
    campaign_id: UUID,
    entity_id: UUID,
    payload: character_sheets.Reviewed,
    request: Request,
    db: DbSession,
):
    _require_gm_request(request)
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        entity = _sheet_pc(db, campaign_id, entity_id)
        if payload.version != character_sheets.view(entity, db)["version"]:
            raise api_error(
                409,
                "sheet_changed",
                "Листът е променен. Отвори го отново, за да видиш последния запис.",
            )
        character_sheets.store(entity, payload.sheet)
        entity.updated_at = utc_now_z()
        db.flush()
        piece = character_figures.save(db, entity, payload.figure)
        published = None
        if piece is not None and piece.boxed_unit is None:
            link = _require_scene_map(db, piece.scene_map_id)
            settings = request.app.state.settings
            published = _public_payload_before_token_mutation(db, settings, link)
            if published is not None:
                _republish_scene_map_if_public_payload_changed(db, settings, link, published)
        if published is None:
            _refresh_character_vision(db, request, entity.campaign_id, {entity.id})
    return {"entity": _entity_out(db, entity), **character_sheets.view(entity, db)}


@router.post("/api/campaigns/{campaign_id}/entities", response_model=EntityOut, status_code=status.HTTP_201_CREATED)
def create_entity(campaign_id: UUID, payload: EntityCreate, db: DbSession) -> EntityOut:
    now = utc_now_z()
    with db.begin():
        _require_campaign(db, campaign_id)
        _validate_portrait_asset(db, str(campaign_id), payload.portrait_asset_id)
        entity = Entity(
            id=_new_id(),
            campaign_id=str(campaign_id),
            kind=_require_entity_kind(payload.kind),
            name=payload.name,
            display_name=payload.display_name,
            visibility=_require_entity_visibility(payload.visibility),
            portrait_asset_id=str(payload.portrait_asset_id) if payload.portrait_asset_id else None,
            tags_json=json.dumps(_normalize_tags(payload.tags)),
            notes=payload.notes,
            created_at=now,
            updated_at=now,
        )
        db.add(entity)
    return _entity_out(db, entity)


@router.get("/api/entities/{entity_id}", response_model=EntityOut)
def get_entity(entity_id: UUID, db: DbSession) -> EntityOut:
    return _entity_out(db, _require_entity(db, entity_id))


@router.patch("/api/entities/{entity_id}", response_model=EntityOut)
def patch_entity(entity_id: UUID, payload: EntityPatch, request: Request, db: DbSession) -> EntityOut:
    with db.begin():
        entity = _require_entity(db, entity_id)
        data = payload.model_dump(exclude_unset=True)
        if "kind" in data and data["kind"] is not None:
            entity.kind = _require_entity_kind(str(data["kind"]))
        if "name" in data and data["name"] is not None:
            entity.name = str(data["name"])
        if "display_name" in data:
            entity.display_name = data["display_name"] if data["display_name"] is None else str(data["display_name"])
        if "visibility" in data and data["visibility"] is not None:
            entity.visibility = _require_entity_visibility(str(data["visibility"]))
        if "portrait_asset_id" in data:
            _validate_portrait_asset(db, entity.campaign_id, data["portrait_asset_id"])
            entity.portrait_asset_id = str(data["portrait_asset_id"]) if data["portrait_asset_id"] is not None else None
        if "tags" in data and data["tags"] is not None:
            entity.tags_json = json.dumps(_normalize_tags(data["tags"]))  # type: ignore[arg-type]
        if "notes" in data and data["notes"] is not None:
            entity.notes = str(data["notes"])
        entity.updated_at = utc_now_z()
        if "notes" in data or "kind" in data:
            db.flush()
            _refresh_character_vision(db, request, entity.campaign_id, {entity.id})
    return _entity_out(db, entity)


@router.get("/api/campaigns/{campaign_id}/custom-fields", response_model=CustomFieldsOut)
def list_custom_fields(campaign_id: UUID, db: DbSession) -> CustomFieldsOut:
    _require_campaign(db, campaign_id)
    return _custom_fields_response(db, str(campaign_id))


@router.post("/api/campaigns/{campaign_id}/custom-fields", response_model=CustomFieldDefinitionOut, status_code=status.HTTP_201_CREATED)
def create_custom_field(campaign_id: UUID, payload: CustomFieldCreate, request: Request, db: DbSession) -> CustomFieldDefinitionOut:
    now = utc_now_z()
    with db.begin():
        _require_campaign(db, campaign_id)
        key = _normalize_field_key(payload.key)
        if db.scalars(
            select(CustomFieldDefinition).where(
                CustomFieldDefinition.campaign_id == str(campaign_id),
                CustomFieldDefinition.key == key,
            )
        ).one_or_none() is not None:
            raise api_error(400, "custom_field_key_exists", "Custom field key already exists")
        field_type, applies_to, options, default_value = _validate_custom_field_definition_payload(
            db,
            str(campaign_id),
            field_type=payload.field_type,
            applies_to=payload.applies_to,
            options=payload.options,
            default_value=payload.default_value,
        )
        field = CustomFieldDefinition(
            id=_new_id(),
            campaign_id=str(campaign_id),
            key=key,
            label=payload.label,
            field_type=field_type,
            applies_to_json=json.dumps(applies_to),
            required=payload.required,
            default_value_json=json.dumps(default_value) if default_value is not None else None,
            options_json=json.dumps(options),
            public_by_default=payload.public_by_default,
            sort_order=payload.sort_order,
            created_at=now,
            updated_at=now,
        )
        db.add(field)
        if "pc" in applies_to and default_value is not None:
            db.flush()
            _refresh_character_vision(db, request, field.campaign_id)
    return _field_out(field)


@router.patch("/api/custom-fields/{field_id}", response_model=CustomFieldDefinitionOut)
def patch_custom_field(field_id: UUID, payload: CustomFieldPatch, request: Request, db: DbSession) -> CustomFieldDefinitionOut:
    with db.begin():
        field = _require_custom_field(db, field_id)
        data = payload.model_dump(exclude_unset=True)
        field_type = field.field_type
        applies_to = _field_applies_to(field)
        options = _field_options(field)
        default_value = _field_default_value(field)
        if "label" in data and data["label"] is not None:
            field.label = str(data["label"])
        if "applies_to" in data and data["applies_to"] is not None:
            applies_to = data["applies_to"]  # type: ignore[assignment]
        if "options" in data and data["options"] is not None:
            options = data["options"]  # type: ignore[assignment]
        if "default_value" in data:
            default_value = data["default_value"]
        field_type, applies_to, options, default_value = _validate_custom_field_definition_payload(
            db,
            field.campaign_id,
            field_type=field_type,
            applies_to=applies_to,
            options=options,
            default_value=default_value,
        )
        field.applies_to_json = json.dumps(applies_to)
        field.options_json = json.dumps(options)
        field.default_value_json = json.dumps(default_value) if default_value is not None else None
        if "required" in data and data["required"] is not None:
            field.required = bool(data["required"])
        if "public_by_default" in data and data["public_by_default"] is not None:
            field.public_by_default = bool(data["public_by_default"])
        if "sort_order" in data and data["sort_order"] is not None:
            field.sort_order = int(data["sort_order"])
        field.updated_at = utc_now_z()
        if data.keys() & {"applies_to", "default_value", "label"}:
            db.flush()
            _refresh_character_vision(db, request, field.campaign_id)
    return _field_out(field)


@router.patch("/api/entities/{entity_id}/field-values", response_model=EntityOut)
def patch_entity_field_values(entity_id: UUID, payload: FieldValuesPatch, request: Request, db: DbSession) -> EntityOut:
    with db.begin():
        entity = _require_entity(db, entity_id)
        fields_by_key = {
            field.key: field
            for field in db.scalars(select(CustomFieldDefinition).where(CustomFieldDefinition.campaign_id == entity.campaign_id))
        }
        now = utc_now_z()
        for key, raw_value in payload.values.items():
            normalized_key = _normalize_field_key(key)
            field = fields_by_key.get(normalized_key)
            if field is None:
                raise api_error(404, "custom_field_not_found", "Custom field not found")
            if entity.kind not in _field_applies_to(field):
                raise api_error(400, "custom_field_not_applicable", "Custom field does not apply to entity")
            existing = db.scalars(
                select(CustomFieldValue).where(
                    CustomFieldValue.entity_id == entity.id,
                    CustomFieldValue.field_definition_id == field.id,
                )
            ).one_or_none()
            if raw_value is None:
                if existing is not None:
                    db.delete(existing)
                continue
            value = _value_for_field(db, entity.campaign_id, field, raw_value)
            if existing is None:
                existing = CustomFieldValue(
                    id=_new_id(),
                    campaign_id=entity.campaign_id,
                    entity_id=entity.id,
                    field_definition_id=field.id,
                    value_json=json.dumps(value),
                    created_at=now,
                    updated_at=now,
                )
                db.add(existing)
            else:
                existing.value_json = json.dumps(value)
                existing.updated_at = now
        entity.updated_at = now
        if entity.kind == "pc":
            db.flush()
            _refresh_character_vision(db, request, entity.campaign_id, {entity.id})
    return _entity_out(db, entity)


@router.get("/api/campaigns/{campaign_id}/party-tracker", response_model=PartyTrackerOut)
def get_party_tracker(campaign_id: UUID, db: DbSession) -> PartyTrackerOut:
    _require_campaign(db, campaign_id)
    return _party_tracker_out(db, str(campaign_id))


@router.patch("/api/campaigns/{campaign_id}/party-tracker", response_model=PartyTrackerOut)
def patch_party_tracker(campaign_id: UUID, payload: PartyTrackerPatch, db: DbSession) -> PartyTrackerOut:
    with db.begin():
        _require_campaign(db, campaign_id)
        config = _ensure_party_config(db, str(campaign_id))
        now = utc_now_z()
        if payload.layout is not None:
            config.layout = _require_party_layout(payload.layout)
        if payload.member_ids is not None:
            db.execute(delete(PartyTrackerMember).where(PartyTrackerMember.config_id == config.id))
            seen_members: set[str] = set()
            for index, entity_id in enumerate(payload.member_ids):
                entity = _require_entity(db, entity_id)
                if entity.campaign_id != str(campaign_id):
                    raise api_error(400, "entity_campaign_mismatch", "Entity does not belong to campaign")
                if entity.kind != "pc":
                    raise api_error(400, "party_member_must_be_pc", "Party roster accepts PC entities only")
                if entity.id in seen_members:
                    continue
                seen_members.add(entity.id)
                db.add(
                    PartyTrackerMember(
                        id=_new_id(),
                        config_id=config.id,
                        campaign_id=str(campaign_id),
                        entity_id=entity.id,
                        sort_order=index,
                        created_at=now,
                        updated_at=now,
                    )
                )
        if payload.fields is not None:
            db.execute(delete(PartyTrackerField).where(PartyTrackerField.config_id == config.id))
            seen_fields: set[str] = set()
            for index, field_payload in enumerate(payload.fields):
                field = _require_custom_field(db, field_payload.field_definition_id)
                if field.campaign_id != str(campaign_id):
                    raise api_error(400, "custom_field_campaign_mismatch", "Custom field does not belong to campaign")
                if field.id in seen_fields:
                    continue
                seen_fields.add(field.id)
                db.add(
                    PartyTrackerField(
                        id=_new_id(),
                        config_id=config.id,
                        campaign_id=str(campaign_id),
                        field_definition_id=field.id,
                        sort_order=index,
                        public_visible=field_payload.public_visible,
                        created_at=now,
                        updated_at=now,
                    )
                )
        config.updated_at = now
    return _party_tracker_out(db, str(campaign_id))


@router.get("/api/campaigns/{campaign_id}/combat-encounters", response_model=CombatEncountersOut)
def list_combat_encounters(campaign_id: UUID, db: DbSession) -> CombatEncountersOut:
    _require_campaign(db, campaign_id)
    return _combat_encounters_response(db, str(campaign_id))


@router.post(
    "/api/campaigns/{campaign_id}/combat-encounters",
    response_model=CombatEncounterOut,
    status_code=status.HTTP_201_CREATED,
)
def create_combat_encounter(campaign_id: UUID, payload: CombatEncounterCreate, db: DbSession) -> CombatEncounterOut:
    with db.begin():
        _require_campaign(db, campaign_id)
        session_id, scene_id = _validate_combat_links(db, str(campaign_id), session_id=payload.session_id, scene_id=payload.scene_id)
        now = utc_now_z()
        encounter = CombatEncounter(
            id=_new_id(),
            campaign_id=str(campaign_id),
            session_id=session_id,
            scene_id=scene_id,
            title=payload.title,
            status=_require_combat_status(payload.status),
            round=1,
            active_combatant_id=None,
            created_at=now,
            updated_at=now,
        )
        db.add(encounter)
        db.flush()
    return _combat_encounter_out(db, encounter)


@router.get("/api/combat-encounters/{encounter_id}", response_model=CombatEncounterOut)
def get_combat_encounter(encounter_id: UUID, db: DbSession) -> CombatEncounterOut:
    encounter = _require_combat_encounter(db, encounter_id)
    return _combat_encounter_out(db, encounter)


@router.patch("/api/combat-encounters/{encounter_id}", response_model=CombatEncounterOut)
def patch_combat_encounter(encounter_id: UUID, payload: CombatEncounterPatch, db: DbSession) -> CombatEncounterOut:
    with db.begin():
        encounter = _require_combat_encounter(db, encounter_id)
        data = payload.model_dump(exclude_unset=True)
        if "session_id" in data or "scene_id" in data:
            session_id, scene_id = _validate_combat_links(
                db,
                encounter.campaign_id,
                session_id=data.get("session_id", encounter.session_id),
                scene_id=data.get("scene_id", encounter.scene_id),
            )
            encounter.session_id = session_id
            encounter.scene_id = scene_id
        if "status" in data and data["status"] is not None:
            encounter.status = _require_combat_status(str(data["status"]))
        if "active_combatant_id" in data:
            if data["active_combatant_id"] is None:
                encounter.active_combatant_id = None
            else:
                combatant = _require_combatant(db, data["active_combatant_id"])
                if combatant.encounter_id != encounter.id:
                    raise api_error(400, "combatant_encounter_mismatch", "Combatant does not belong to encounter")
                encounter.active_combatant_id = combatant.id
        for key in ("title", "round"):
            if key in data and data[key] is not None:
                setattr(encounter, key, data[key])
        encounter.updated_at = utc_now_z()
    return _combat_encounter_out(db, encounter)


@router.post(
    "/api/combat-encounters/{encounter_id}/combatants",
    response_model=CombatEncounterOut,
    status_code=status.HTTP_201_CREATED,
)
def create_combatant(encounter_id: UUID, payload: CombatantCreate, db: DbSession) -> CombatEncounterOut:
    with db.begin():
        encounter = _require_combat_encounter(db, encounter_id)
        entity, token = _validate_combatant_refs(db, encounter.campaign_id, entity_id=payload.entity_id, token_id=payload.token_id)
        combatants = _combatants_for_encounter(db, encounter.id)
        now = utc_now_z()
        combatant = Combatant(
            cast_key=_check_character(payload.cast_key, db, encounter.campaign_id),
            id=_new_id(),
            campaign_id=encounter.campaign_id,
            encounter_id=encounter.id,
            entity_id=entity.id if entity else None,
            token_id=token.id if token else None,
            name=_default_combatant_name(entity, token, payload.name),
            disposition=_default_combatant_disposition(entity, payload.disposition),
            initiative=payload.initiative,
            order_index=len(combatants),
            armor_class=payload.armor_class,
            hp_current=payload.hp_current,
            hp_max=payload.hp_max,
            hp_temp=payload.hp_temp,
            conditions_json=json.dumps(payload.conditions),
            public_status_json=json.dumps(_normalize_public_status(payload.public_status)),
            notes=payload.notes,
            public_visible=_default_public_visible(entity, token, payload.public_visible),
            is_defeated=payload.is_defeated,
            created_at=now,
            updated_at=now,
        )
        db.add(combatant)
        if encounter.active_combatant_id is None and not combatant.is_defeated:
            encounter.active_combatant_id = combatant.id
        encounter.updated_at = now
        db.flush()
    return _combat_encounter_out(db, encounter)


@router.patch("/api/combatants/{combatant_id}", response_model=CombatEncounterOut)
def patch_combatant(combatant_id: UUID, payload: CombatantPatch, db: DbSession) -> CombatEncounterOut:
    with db.begin():
        combatant = _require_combatant(db, combatant_id)
        encounter = _require_combat_encounter(db, combatant.encounter_id)
        _apply_combatant_patch_data(db, combatant, payload.model_dump(exclude_unset=True))
        if combatant.is_defeated and not any(not row.is_defeated for row in _combatants_for_encounter(db, encounter.id)):
            encounter.active_combatant_id = None
        encounter.updated_at = utc_now_z()
    return _combat_encounter_out(db, encounter)


@router.delete("/api/combatants/{combatant_id}", response_model=CombatantDeleteOut)
def delete_combatant(combatant_id: UUID, db: DbSession) -> CombatantDeleteOut:
    deleted_id = str(combatant_id)
    with db.begin():
        combatant = _require_combatant(db, combatant_id)
        deleted_id = combatant.id
        encounter = _require_combat_encounter(db, combatant.encounter_id)
        if encounter.active_combatant_id == combatant.id:
            # Deletion removes the cursor itself, so select and expose the next
            # turn immediately, before removing it from the ordering.
            combatant.is_defeated = True
            _advance_combat_turn(encounter, 1, _combatants_for_encounter(db, encounter.id))
        encounter.updated_at = utc_now_z()
        db.delete(combatant)
        db.flush()
        remaining = _combatants_for_encounter(db, encounter.id)
        for index, row in enumerate(remaining):
            row.order_index = index
    return CombatantDeleteOut(deleted_combatant_id=deleted_id, encounter=_combat_encounter_out(db, encounter))


@router.post("/api/combat-encounters/{encounter_id}/reorder", response_model=CombatEncounterOut)
def reorder_combatants(encounter_id: UUID, payload: CombatReorderIn, db: DbSession) -> CombatEncounterOut:
    with db.begin():
        encounter = _require_combat_encounter(db, encounter_id)
        combatants = _combatants_for_encounter(db, encounter.id)
        by_id = {combatant.id: combatant for combatant in combatants}
        ordered_ids = [str(combatant_id) for combatant_id in payload.combatant_ids]
        if len(set(ordered_ids)) != len(ordered_ids) or set(ordered_ids) != set(by_id):
            raise api_error(400, "invalid_combatant_order", "Combatant order must contain every combatant exactly once")
        now = utc_now_z()
        for index, combatant_id in enumerate(ordered_ids):
            by_id[combatant_id].order_index = index
            by_id[combatant_id].updated_at = now
        encounter.updated_at = now
    return _combat_encounter_out(db, encounter)


@router.post("/api/combat-encounters/{encounter_id}/next-turn", response_model=CombatEncounterOut)
def next_combat_turn(encounter_id: UUID, db: DbSession) -> CombatEncounterOut:
    with db.begin():
        encounter = _require_combat_encounter(db, encounter_id)
        _advance_combat_turn(encounter, 1, _combatants_for_encounter(db, encounter.id))
    return _combat_encounter_out(db, encounter)


@router.post("/api/combat-encounters/{encounter_id}/previous-turn", response_model=CombatEncounterOut)
def previous_combat_turn(encounter_id: UUID, db: DbSession) -> CombatEncounterOut:
    with db.begin():
        encounter = _require_combat_encounter(db, encounter_id)
        _advance_combat_turn(encounter, -1, _combatants_for_encounter(db, encounter.id))
    return _combat_encounter_out(db, encounter)


@router.get("/api/campaigns/{campaign_id}/notes", response_model=NotesOut)
def list_notes(campaign_id: UUID, db: DbSession) -> NotesOut:
    _require_campaign(db, campaign_id)
    return _notes_response(db, str(campaign_id))


@router.post("/api/campaigns/{campaign_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def create_note(campaign_id: UUID, payload: NoteCreate, db: DbSession) -> NoteOut:
    with db.begin():
        _require_campaign(db, campaign_id)
        note = _create_note_record(
            db,
            campaign_id=str(campaign_id),
            title=payload.title,
            private_body=payload.private_body,
            tags=payload.tags,
            session_id=payload.session_id,
            scene_id=payload.scene_id,
            asset_id=payload.asset_id,
            source_kind="internal",
            source_name="Internal Notes",
            source_label="Internal Notes",
            recall_status=payload.recall_status,
        )
    return _note_out(note)


@router.get("/api/notes/{note_id}", response_model=NoteOut)
def get_note(note_id: UUID, db: DbSession) -> NoteOut:
    return _note_out(_require_note(db, note_id))


@router.patch("/api/notes/{note_id}", response_model=NoteOut)
def patch_note(note_id: UUID, payload: NotePatch, db: DbSession) -> NoteOut:
    with db.begin():
        note = _require_note(db, note_id)
        data = payload.model_dump(exclude_unset=True)
        redact_merged_packets = any(key in data for key in ("title", "private_body", "session_id", "scene_id", "recall_status"))
        if "session_id" in data or "scene_id" in data or "asset_id" in data:
            session_id, scene_id, asset_id = _validate_note_links(
                db,
                note.campaign_id,
                session_id=data.get("session_id", note.session_id),
                scene_id=data.get("scene_id", note.scene_id),
                asset_id=data.get("asset_id", note.asset_id),
            )
            if "session_id" in data:
                note.session_id = session_id
            if "scene_id" in data:
                note.scene_id = scene_id
            if "asset_id" in data:
                note.asset_id = asset_id
        if "title" in data and data["title"] is not None:
            note.title = str(data["title"])
        if "private_body" in data and data["private_body"] is not None:
            note.private_body = str(data["private_body"])
        if "tags" in data and data["tags"] is not None:
            note.tags_json = json.dumps(_normalize_tags(data["tags"]))  # type: ignore[arg-type]
        if "recall_status" in data and data["recall_status"] is not None:
            note.recall_status = _require_note_recall_status(str(data["recall_status"]))
        note.updated_at = utc_now_z()
        if redact_merged_packets:
            _redact_prep_merged_context_note_items(db, note_id=note.id, reason="note_payload_changed")
    return _note_out(note)


@router.post(
    "/api/campaigns/{campaign_id}/notes/import-upload",
    response_model=NoteOut,
    status_code=status.HTTP_201_CREATED,
)
def import_note_upload(
    campaign_id: UUID,
    db: DbSession,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    tags: str | None = Form(None),
    session_id: UUID | None = Form(None),
    scene_id: UUID | None = Form(None),
    asset_id: UUID | None = Form(None),
) -> NoteOut:
    filename = file.filename or "imported-note.md"
    _validate_markdown_suffix(filename)
    content = file.file.read(MAX_MARKDOWN_IMPORT_BYTES + 1)
    body = _decode_markdown_bytes(content)
    source_label = Path(filename).name
    note_title = _clean_asset_name(_trim_optional(title), source_label)
    with db.begin():
        _require_campaign(db, campaign_id)
        note = _create_note_record(
            db,
            campaign_id=str(campaign_id),
            title=note_title,
            private_body=body,
            tags=tags,
            session_id=session_id,
            scene_id=scene_id,
            asset_id=asset_id,
            source_kind="imported_markdown",
            source_name=f"Imported: {source_label}",
            source_label=source_label,
        )
    return _note_out(note)


def _validate_adventure_lifecycle(value: str) -> str:
    if value not in ADVENTURE_SOURCE_LIFECYCLES:
        raise api_error(400, "invalid_adventure_source_lifecycle", "Adventure source lifecycle is invalid")
    return value


def _validate_adventure_section_review_status(value: str) -> str:
    if value not in ADVENTURE_SECTION_REVIEW_STATUSES:
        raise api_error(400, "invalid_adventure_section_review_status", "Adventure section review status is invalid")
    return value


def _validate_adventure_block_type(value: str) -> str:
    if value not in ADVENTURE_SECTION_BLOCK_TYPES:
        raise api_error(400, "invalid_adventure_section_block_type", "Adventure section block type is invalid")
    return value


@router.get("/api/campaigns/{campaign_id}/adventure-sources", response_model=AdventureSourcesOut)
def list_adventure_sources(campaign_id: UUID, request: Request, db: DbSession) -> AdventureSourcesOut:
    _require_gm_request(request)
    _require_campaign(db, campaign_id)
    sources = list(
        db.scalars(
            select(AdventureSource)
            .where(AdventureSource.campaign_id == str(campaign_id))
            .order_by(AdventureSource.created_at.desc(), AdventureSource.id)
        )
    )
    return AdventureSourcesOut(
        sources=[_adventure_source_out(source) for source in sources],
        updated_at=max((source.updated_at for source in sources), default=utc_now_z()),
    )


def _materialize_source(db, campaign_id, source_id, source_title, filename, parsed, now,
                        license_name=None, license_url=None, attribution_text=None):
    sections: list[AdventureSourceSection] = []
    source = AdventureSource(
        id=source_id,
        campaign_id=str(campaign_id),
        title=source_title,
        original_filename=safe_display_text(filename, fallback="adventure.md", limit=240),
        lifecycle_status="imported",
        import_revision=1,
        source_hash=parsed.source_hash,
        decoded_char_count=parsed.decoded_char_count,
        section_count=len(parsed.sections),
        extraction_flags_json=json.dumps(parsed.extraction_flags, ensure_ascii=False),
        license_name=safe_display_text(license_name, fallback="", limit=160) if license_name else None,
        license_url=safe_display_text(license_url, fallback="", limit=500) if license_url else None,
        attribution_text=safe_display_text(attribution_text, fallback="", limit=4000) if attribution_text else None,
        created_at=now,
        updated_at=now,
    )
    db.add(source)
    db.flush()
    id_by_order: dict[int, str] = {}
    for parsed_section in parsed.sections:
        section_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:adventure-section:{source_id}:{parsed_section.section_key}"))
        id_by_order[parsed_section.order_index] = section_id
        section = AdventureSourceSection(
            id=section_id,
            campaign_id=str(campaign_id),
            source_id=source.id,
            parent_section_id=id_by_order.get(parsed_section.parent_index) if parsed_section.parent_index is not None else None,
            import_revision=1,
            section_key=parsed_section.section_key,
            order_index=parsed_section.order_index,
            depth=parsed_section.depth,
            heading=parsed_section.heading,
            heading_path_json=json.dumps(parsed_section.heading_path, ensure_ascii=False),
            body=parsed_section.body,
            body_hash=parsed_section.body_hash,
            start_line=parsed_section.start_line,
            end_line=parsed_section.end_line,
            block_type=parsed_section.block_type,
            review_status="unreviewed",
            extraction_flags_json=json.dumps(parsed_section.extraction_flags, ensure_ascii=False),
            created_at=now,
            updated_at=now,
        )
        db.add(section)
        sections.append(section)
    db.flush()
    for section in sections:
        _upsert_adventure_section_fts(db, section)
    return source, sections


@router.post(
    "/api/campaigns/{campaign_id}/adventure-sources/import-upload",
    response_model=AdventureSourceDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def import_adventure_source_upload(
    campaign_id: UUID,
    request: Request,
    db: DbSession,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    license_name: str | None = Form(None),
    license_url: str | None = Form(None),
    attribution_text: str | None = Form(None),
) -> AdventureSourceDetailOut:
    actor = _require_gm_request(request)
    filename = file.filename or "adventure.md"
    try:
        validate_adventure_suffix(filename)
        content = file.file.read(MAX_ADVENTURE_UPLOAD_BYTES + 1)
        body = decode_adventure_bytes(content)
        source_id = _new_id()
        parsed = parse_adventure_markdown(body, source_id=source_id, import_revision=1)
    except AdventureImportError as exc:
        raise api_error(400 if exc.code != "adventure_upload_too_large" else 413, exc.code, exc.message) from exc

    now = utc_now_z()
    source_title = safe_display_text(title, fallback=Path(filename).stem, limit=160)
    with db.begin():
        _require_campaign(db, campaign_id)
        source, sections = _materialize_source(db, campaign_id, source_id, source_title, filename, parsed, now, license_name, license_url, attribution_text)
    return AdventureSourceDetailOut(
        source=_adventure_source_out(source),
        sections=[_adventure_section_summary_out(db, section) for section in sections],
        updated_at=source.updated_at,
    )


@router.get("/api/campaigns/{campaign_id}/adventure-sources/{source_id}", response_model=AdventureSourceDetailOut)
def get_adventure_source(campaign_id: UUID, source_id: UUID, request: Request, db: DbSession) -> AdventureSourceDetailOut:
    _require_gm_request(request)
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    sections = list(
        db.scalars(
            select(AdventureSourceSection)
            .where(AdventureSourceSection.source_id == source.id)
            .order_by(AdventureSourceSection.order_index, AdventureSourceSection.id)
        )
    )
    return AdventureSourceDetailOut(
        source=_adventure_source_out(source),
        sections=[_adventure_section_summary_out(db, section) for section in sections],
        updated_at=max([source.updated_at, *(section.updated_at for section in sections)], default=source.updated_at),
    )


@router.patch("/api/campaigns/{campaign_id}/adventure-sources/{source_id}", response_model=AdventureSourceOut)
def patch_adventure_source(campaign_id: UUID, source_id: UUID, payload: AdventureSourcePatch, request: Request, db: DbSession) -> AdventureSourceOut:
    actor = _require_gm_request(request)
    with db.begin():
        _require_campaign(db, campaign_id)
        source = _require_adventure_source(db, source_id, campaign_id)
        data = payload.model_dump(exclude_unset=True)
        now = utc_now_z()
        if "title" in data and data["title"] is not None:
            source.title = safe_display_text(str(data["title"]), fallback=source.title, limit=160)
        if "license_name" in data:
            source.license_name = safe_display_text(data.get("license_name"), fallback="", limit=160) if data.get("license_name") else None
        if "license_url" in data:
            source.license_url = safe_display_text(data.get("license_url"), fallback="", limit=500) if data.get("license_url") else None
        if "attribution_text" in data:
            source.attribution_text = safe_display_text(data.get("attribution_text"), fallback="", limit=4000) if data.get("attribution_text") else None
        lifecycle_changed = False
        if "lifecycle_status" in data and data["lifecycle_status"] is not None:
            lifecycle_status = _validate_adventure_lifecycle(str(data["lifecycle_status"]))
            if source.lifecycle_status == "failed" and lifecycle_status == "established":
                raise api_error(400, "invalid_adventure_lifecycle_transition", "Failed adventure sources cannot be established")
            if lifecycle_status == "established":
                reviewed_count = db.scalar(
                    select(func.count()).select_from(AdventureSourceSection).where(
                        AdventureSourceSection.source_id == source.id,
                        AdventureSourceSection.review_status == "reviewed",
                    )
                )
                if not reviewed_count:
                    raise api_error(400, "no_reviewed_adventure_sections", "Establishing an adventure source requires at least one reviewed section")
                source.established_at = now
                source.established_by = actor
            elif lifecycle_status == "quarantined":
                source.quarantined_at = now
                source.quarantined_by = actor
            source.lifecycle_status = lifecycle_status
            source.audit_reason = safe_audit_reason(data.get("audit_reason"))
            lifecycle_changed = True
        source.updated_at = now
        if lifecycle_changed:
            db.flush()
            _mark_adventure_spine_stale(db, source_id=source.id)
            _mark_prep_context_packets_stale(db, source_id=source.id)
            _mark_prep_merged_context_packets_stale_for_source(db, source_id=source.id)
            rebuild_campaign_corpus(db, source.campaign_id)
    return _adventure_source_out(source)


@router.delete("/api/campaigns/{campaign_id}/adventure-sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_adventure_source(campaign_id: UUID, source_id: UUID, request: Request, db: DbSession) -> Response:
    actor = _require_gm_request(request)
    with db.begin():
        campaign = _require_campaign(db, campaign_id)
        source = _require_adventure_source(db, source_id, campaign_id)
        if any(b["id"] == source.id for b in packs.binding(campaign).get("books", {}).values()):
            raise api_error(409, "book_in_use", "Изданието се използва от приключението на тази маса.")
        campaign_id = source.campaign_id
        now = utc_now_z()
        deletion_correlation_id = _new_id()
        _redact_adventure_foresight_runs_for_source(db, source_id=source.id, deletion_correlation_id=deletion_correlation_id)
        _redact_session_prep_draft_lineage(db, reason="adventure_source_deleted", source_id=source.id, deletion_correlation_id=deletion_correlation_id)
        _delete_adventure_source_fts(db, source.id)
        db.execute(delete(SavedSessionPrepBlock).where(SavedSessionPrepBlock.source_id == source.id))
        db.execute(delete(SessionPrepDraftBlock).where(SessionPrepDraftBlock.source_id == source.id))
        db.execute(delete(SessionPrepDraftPacket).where(SessionPrepDraftPacket.source_id == source.id))
        db.execute(delete(SessionPrepDraftGenerationRun).where(SessionPrepDraftGenerationRun.source_id == source.id))
        db.execute(delete(SessionPrepDraftProviderConfirmation).where(SessionPrepDraftProviderConfirmation.source_id == source.id))
        db.execute(delete(SavedPrepBlock).where(SavedPrepBlock.source_id == source.id))
        db.execute(delete(PrepDraftBlock).where(PrepDraftBlock.source_id == source.id))
        db.execute(delete(PrepDraftPacket).where(PrepDraftPacket.source_id == source.id))
        db.execute(delete(PrepDraftGenerationRun).where(PrepDraftGenerationRun.source_id == source.id))
        db.execute(delete(PrepDraftProviderConfirmation).where(PrepDraftProviderConfirmation.source_id == source.id))
        db.execute(delete(PrepMergedContextPacket).where(PrepMergedContextPacket.source_id == source.id))
        db.execute(delete(AdventureDependencyCard).where(AdventureDependencyCard.source_id == source.id))
        db.execute(delete(AdventureDependencyGenerationScope).where(AdventureDependencyGenerationScope.source_id == source.id))
        db.execute(delete(AdventureSpineArtifact).where(AdventureSpineArtifact.source_id == source.id))
        db.execute(delete(PrepContextPacket).where(PrepContextPacket.source_id == source.id))
        db.execute(delete(AdventureProgressEvent).where(AdventureProgressEvent.source_id == source.id))
        db.execute(delete(AdventureProgressPin).where(AdventureProgressPin.source_id == source.id))
        db.execute(delete(AdventureProgressOverlay).where(AdventureProgressOverlay.source_id == source.id))
        db.delete(source)
        db.flush()
        db.add(
            AdventureSourceDeletionTombstone(
                id=_new_id(),
                campaign_id=campaign_id,
                deletion_correlation_id=deletion_correlation_id,
                deleted_by=actor,
                deleted_at=now,
                created_at=now,
            )
        )
        rebuild_campaign_corpus(db, campaign_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _adventure_search_terms(query: str) -> list[str]:
    return re.findall(r"[\w'’.-]+", query, flags=re.UNICODE)[:12]


def _adventure_fts_query(terms: list[str]) -> str:
    return " OR ".join(f'"{term.replace(chr(34), chr(34) + chr(34))}"' for term in terms if term.strip())


def _adventure_excerpt(body: str, terms: list[str]) -> str:
    lowered = body.casefold()
    offsets = [lowered.find(term.casefold()) for term in terms if term and lowered.find(term.casefold()) >= 0]
    start = max(min(offsets) - 120, 0) if offsets else 0
    excerpt = body[start : start + MAX_ADVENTURE_EXCERPT_CHARS].strip()
    return sanitize_adventure_markdown_for_preview(excerpt)


@router.get("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/sections/search", response_model=AdventureSectionSearchOut)
def search_adventure_source_sections(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    q: str = "",
    limit: int = 20,
) -> AdventureSectionSearchOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    query = sanitize_adventure_query(q)
    terms = _adventure_search_terms(query)
    limit = max(1, min(int(limit or 20), 50))
    results: list[dict[str, object]] = []
    if terms:
        fts_query = _adventure_fts_query(terms)
        rows = db.execute(
            text(
                """
                SELECT s.*
                FROM adventure_source_sections_fts
                JOIN adventure_source_sections AS s ON s.id = adventure_source_sections_fts.section_id
                JOIN adventure_sources AS a ON a.id = s.source_id
                WHERE adventure_source_sections_fts MATCH :fts_query
                  AND s.campaign_id = :campaign_id
                  AND s.source_id = :source_id
                  AND a.lifecycle_status != 'failed'
                ORDER BY s.order_index
                LIMIT :limit
                """
            ),
            {"fts_query": fts_query, "campaign_id": source.campaign_id, "source_id": source.id, "limit": limit},
        ).mappings()
        for row in rows:
            section = db.get(AdventureSourceSection, str(row["id"]))
            if section is None:
                continue
            results.append(
                {
                    "section_id": section.id,
                    "source_id": section.source_id,
                    "heading": section.heading,
                    "heading_path": _json_load_list(section.heading_path_json),
                    "review_status": section.review_status,
                    "block_type": section.block_type,
                    "extraction_flags": _adventure_section_flags(section),
                    "excerpt": _adventure_excerpt(section.body, terms),
                }
            )
    return AdventureSectionSearchOut(source=_adventure_source_out(source), results=results, updated_at=utc_now_z())


@router.get("/api/campaigns/{campaign_id}/adventure-sections/{section_id}", response_model=AdventureSectionDetailOut)
def get_adventure_section(campaign_id: UUID, section_id: UUID, request: Request, response: Response, db: DbSession) -> AdventureSectionDetailOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    section = _require_adventure_section(db, section_id, campaign_id)
    return _adventure_section_detail_out(db, section)


@router.patch("/api/campaigns/{campaign_id}/adventure-sections/{section_id}", response_model=AdventureSectionSummaryOut)
def patch_adventure_section(campaign_id: UUID, section_id: UUID, payload: AdventureSectionPatch, request: Request, db: DbSession) -> AdventureSectionSummaryOut:
    actor = _require_gm_request(request)
    with db.begin():
        _require_campaign(db, campaign_id)
        section = _require_adventure_section(db, section_id, campaign_id)
        data = payload.model_dump(exclude_unset=True)
        now = utc_now_z()
        if "block_type" in data and data["block_type"] is not None:
            section.block_type = _validate_adventure_block_type(str(data["block_type"]))
        review_changed = False
        if "review_status" in data and data["review_status"] is not None:
            review_status = _validate_adventure_section_review_status(str(data["review_status"]))
            section.review_status = review_status
            section.audit_reason = safe_audit_reason(data.get("audit_reason"))
            if review_status == "reviewed":
                section.reviewed_at = now
                section.reviewed_by = actor
            elif review_status == "quarantined":
                section.quarantined_at = now
                section.quarantined_by = actor
            review_changed = True
        section.updated_at = now
        _upsert_adventure_section_fts(db, section)
        if review_changed:
            db.flush()
            _mark_adventure_spine_stale(db, section_id=section.id)
            _mark_prep_context_packets_stale(db, source_id=section.source_id)
            rebuild_campaign_corpus(db, section.campaign_id)
    return _adventure_section_summary_out(db, section)


@router.get("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/progress", response_model=AdventureProgressOut)
def get_adventure_progress(campaign_id: UUID, source_id: UUID, request: Request, response: Response, db: DbSession) -> AdventureProgressOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    return _adventure_progress_response(db, source=source)


@router.post(
    "/api/campaigns/{campaign_id}/adventure-sources/{source_id}/prep-context-packets/preview",
    response_model=PrepContextPacketDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def create_prep_context_packet_preview(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepContextPacketDetailOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        _require_campaign(db, campaign_id)
        source = _require_adventure_source(db, source_id, campaign_id)
        if source.lifecycle_status != "established":
            raise api_error(409, "adventure_source_not_established", "Prep context packet preview requires an established Adventure Source")
        built = _build_prep_context_packet_payload(db, source=source)
        now = utc_now_z()
        packet = PrepContextPacket(
            id=_new_id(),
            campaign_id=source.campaign_id,
            source_id=source.id,
            packet_kind=PREP_CONTEXT_PACKET_KIND,
            status="previewed",
            packet_hash=str(built["packet_hash"]),
            eligibility_window_hash=str(built["eligibility_window_hash"]),
            schema_version=PREP_CONTEXT_PACKET_SCHEMA_VERSION,
            eligibility_policy_version=PREP_CONTEXT_ELIGIBILITY_POLICY_VERSION,
            window_schema_version=PREP_CONTEXT_WINDOW_SCHEMA_VERSION,
            policy_version=PREP_CONTEXT_PACKET_POLICY_VERSION,
            caps_version=PREP_CONTEXT_PACKET_CAPS_VERSION,
            packet_json=_prep_canonical_json(built["packet"]),
            input_refs_json=_prep_canonical_json(built["input_refs"]),
            included_refs_json=_prep_canonical_json(built["included_refs"]),
            excluded_diagnostics_json=_prep_canonical_json(built["excluded_diagnostics"]),
            safe_diagnostic_counts_json=_prep_canonical_json(built["safe_diagnostic_counts"]),
            created_by=actor,
            updated_by=actor,
            created_at=now,
            updated_at=now,
        )
        db.add(packet)
        db.flush()
    return _prep_packet_detail_out(db, packet, recomputed=built)


@router.get(
    "/api/campaigns/{campaign_id}/adventure-sources/{source_id}/prep-context-packets/latest",
    response_model=PrepContextPacketSummaryOut,
)
def get_latest_prep_context_packet(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepContextPacketSummaryOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    packet = db.scalar(
        select(PrepContextPacket)
        .where(
            PrepContextPacket.campaign_id == source.campaign_id,
            PrepContextPacket.source_id == source.id,
            PrepContextPacket.status != "discarded",
        )
        .order_by(PrepContextPacket.created_at.desc(), PrepContextPacket.id.desc())
        .limit(1)
    )
    if packet is None:
        raise api_error(404, "prep_context_packet_not_found", "Prep context packet preview not found")
    return _prep_packet_summary_out(db, packet)


@router.get("/api/campaigns/{campaign_id}/prep-context-packets/{packet_id}", response_model=PrepContextPacketDetailOut)
def get_prep_context_packet(
    campaign_id: UUID,
    packet_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    include_discarded: bool = False,
) -> PrepContextPacketDetailOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    packet = db.get(PrepContextPacket, str(packet_id))
    if packet is None or packet.campaign_id != str(campaign_id):
        raise api_error(404, "prep_context_packet_not_found", "Prep context packet preview not found")
    if packet.status == "discarded" and not include_discarded:
        raise api_error(404, "prep_context_packet_discarded", "Discarded prep context packet requires explicit detail access")
    return _prep_packet_detail_out(db, packet)


@router.patch("/api/campaigns/{campaign_id}/prep-context-packets/{packet_id}", response_model=PrepContextPacketSummaryOut)
def patch_prep_context_packet(
    campaign_id: UUID,
    packet_id: UUID,
    payload: PrepContextPacketPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepContextPacketSummaryOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    if payload.status != "discarded":
        raise api_error(400, "invalid_prep_context_packet_status", "6B-0 only allows discarding prep context packet previews")
    with db.begin():
        _require_campaign(db, campaign_id)
        packet = db.get(PrepContextPacket, str(packet_id))
        if packet is None or packet.campaign_id != str(campaign_id):
            raise api_error(404, "prep_context_packet_not_found", "Prep context packet preview not found")
        packet.status = "discarded"
        packet.updated_by = actor
        packet.updated_at = utc_now_z()
    return _prep_packet_summary_out(db, packet)


@router.post(
    "/api/campaigns/{campaign_id}/prep-merged-context-packets/preview",
    response_model=PrepMergedContextPacketDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def create_prep_merged_context_packet_preview(
    campaign_id: UUID,
    payload: PrepMergedContextPacketCreate,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepMergedContextPacketDetailOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        _require_campaign(db, campaign_id)
        built = _build_prep_merged_context_packet_payload(db, campaign_id=str(campaign_id), payload=payload)
        source = built["source"]
        now = utc_now_z()
        packet = PrepMergedContextPacket(
            id=_new_id(),
            campaign_id=str(campaign_id),
            source_id=source.id,
            session_id=built["session_id"],
            scene_id=built["scene_id"],
            packet_kind=PREP_MERGED_CONTEXT_PACKET_KIND,
            scope_kind=payload.scope_kind,
            status="previewed",
            packet_hash=str(built["packet_hash"]),
            scope_hash=str(built["scope_hash"]),
            selection_hash=str(built["selection_hash"]),
            lane_hashes_json=_prep_canonical_json(built["lane_hashes"]),
            schema_version=PREP_MERGED_CONTEXT_PACKET_SCHEMA_VERSION,
            policy_version=PREP_MERGED_CONTEXT_PACKET_POLICY_VERSION,
            caps_version=PREP_MERGED_CONTEXT_PACKET_CAPS_VERSION,
            packet_json=_prep_canonical_json(built["packet"]),
            input_refs_json=_prep_canonical_json(built["input_refs"]),
            included_refs_json=_prep_canonical_json(built["included_refs"]),
            merge_diagnostics_json=_prep_canonical_json(built["merge_diagnostics"]),
            excluded_diagnostics_json=_prep_canonical_json(built["excluded_diagnostics"]),
            safe_diagnostic_counts_json=_prep_canonical_json(built["safe_diagnostic_counts"]),
            created_by=actor,
            updated_by=actor,
            created_at=now,
            updated_at=now,
        )
        db.add(packet)
        db.flush()
    return _prep_merged_packet_detail_out(db, packet)


@router.post(
    "/api/campaigns/{campaign_id}/prep-merged-context-packets/latest-match",
    response_model=PrepMergedContextPacketSummaryOut,
)
def get_latest_matching_prep_merged_context_packet(
    campaign_id: UUID,
    payload: PrepMergedContextPacketCreate,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepMergedContextPacketSummaryOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    built = _build_prep_merged_context_packet_payload(db, campaign_id=str(campaign_id), payload=payload)
    source = built["source"]
    packet = db.scalar(
        select(PrepMergedContextPacket)
        .where(
            PrepMergedContextPacket.campaign_id == str(campaign_id),
            PrepMergedContextPacket.source_id == source.id,
            PrepMergedContextPacket.scope_hash == str(built["scope_hash"]),
            PrepMergedContextPacket.selection_hash == str(built["selection_hash"]),
            PrepMergedContextPacket.status != "discarded",
        )
        .order_by(PrepMergedContextPacket.created_at.desc(), PrepMergedContextPacket.id.desc())
        .limit(1)
    )
    if packet is None:
        raise api_error(404, "prep_merged_context_packet_not_found", "Merged prep context packet preview not found")
    return _prep_merged_packet_summary_out(db, packet)


@router.get(
    "/api/campaigns/{campaign_id}/adventure-sources/{source_id}/prep-merged-context-packets/latest",
    response_model=PrepMergedContextPacketSummaryOut,
)
def get_latest_prep_merged_context_packet(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    scope_kind: str,
    session_id: UUID | None = None,
    scene_id: UUID | None = None,
) -> PrepMergedContextPacketSummaryOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    pseudo_payload = PrepMergedContextPacketCreate(
        source_id=source_id,
        scope_kind=scope_kind,
        session_id=session_id,
        scene_id=scene_id,
        saved_prep_block_ids=[UUID(int=0)],
    )
    _, resolved_session_id, resolved_scene_id, scope = _prep_merged_scope_payload(db, campaign_id=str(campaign_id), payload=pseudo_payload)
    scope_hash = _prep_semantic_hash(
        {
            "scope": scope,
            "versions": {
                "schema_version": PREP_MERGED_CONTEXT_PACKET_SCHEMA_VERSION,
                "policy_version": PREP_MERGED_CONTEXT_PACKET_POLICY_VERSION,
                "caps_version": PREP_MERGED_CONTEXT_PACKET_CAPS_VERSION,
            },
        }
    )
    packet = db.scalar(
        select(PrepMergedContextPacket)
        .where(
            PrepMergedContextPacket.campaign_id == source.campaign_id,
            PrepMergedContextPacket.source_id == source.id,
            PrepMergedContextPacket.scope_kind == scope_kind,
            PrepMergedContextPacket.session_id.is_(None) if resolved_session_id is None else PrepMergedContextPacket.session_id == resolved_session_id,
            PrepMergedContextPacket.scene_id.is_(None) if resolved_scene_id is None else PrepMergedContextPacket.scene_id == resolved_scene_id,
            PrepMergedContextPacket.scope_hash == scope_hash,
            PrepMergedContextPacket.status != "discarded",
        )
        .order_by(PrepMergedContextPacket.created_at.desc(), PrepMergedContextPacket.id.desc())
        .limit(1)
    )
    if packet is None:
        raise api_error(404, "prep_merged_context_packet_not_found", "Merged prep context packet preview not found")
    return _prep_merged_packet_summary_out(db, packet)


@router.get("/api/campaigns/{campaign_id}/prep-merged-context-packets/{packet_id}", response_model=PrepMergedContextPacketDetailOut)
def get_prep_merged_context_packet(
    campaign_id: UUID,
    packet_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    include_discarded: bool = False,
) -> PrepMergedContextPacketDetailOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    packet = db.get(PrepMergedContextPacket, str(packet_id))
    if packet is None or packet.campaign_id != str(campaign_id):
        raise api_error(404, "prep_merged_context_packet_not_found", "Merged prep context packet preview not found")
    if packet.status == "discarded" and not include_discarded:
        raise api_error(404, "prep_merged_context_packet_discarded", "Discarded merged prep context packet requires explicit detail access")
    return _prep_merged_packet_detail_out(db, packet)


@router.patch("/api/campaigns/{campaign_id}/prep-merged-context-packets/{packet_id}", response_model=PrepMergedContextPacketSummaryOut)
def patch_prep_merged_context_packet(
    campaign_id: UUID,
    packet_id: UUID,
    payload: PrepMergedContextPacketPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepMergedContextPacketSummaryOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    if payload.status != "discarded":
        raise api_error(400, "invalid_prep_merged_context_packet_status", "6B-3 only allows discarding merged prep context packet previews")
    with db.begin():
        _require_campaign(db, campaign_id)
        packet = db.get(PrepMergedContextPacket, str(packet_id))
        if packet is None or packet.campaign_id != str(campaign_id):
            raise api_error(404, "prep_merged_context_packet_not_found", "Merged prep context packet preview not found")
        packet.status = "discarded"
        packet.updated_by = actor
        packet.updated_at = utc_now_z()
    return _prep_merged_packet_summary_out(db, packet)


@router.patch("/api/campaigns/{campaign_id}/adventure-sections/{section_id}/progress", response_model=AdventureProgressOverlayOut)
def patch_adventure_progress(
    campaign_id: UUID,
    section_id: UUID,
    payload: AdventureProgressPatch,
    request: Request,
    db: DbSession,
) -> AdventureProgressOverlayOut:
    actor = _require_gm_request(request)
    with db.begin():
        _require_campaign(db, campaign_id)
        section = _require_adventure_section(db, section_id, campaign_id)
        source = _require_adventure_source(db, section.source_id, campaign_id)
        now = utc_now_z()
        overlay = _ensure_progress_overlay(db, section=section, actor=actor, now=now)
        if payload.expected_version is not None and overlay.version != payload.expected_version:
            raise api_error(409, "adventure_progress_version_conflict", "Adventure progress has changed; refresh before retrying")
        before = _progress_overlay_state(overlay, section)
        data = payload.model_dump(exclude_unset=True)
        if "stage" in data and data["stage"] is not None:
            overlay.stage = _validate_adventure_progress_stage(str(data["stage"]))
        if payload.clear_flags:
            overlay.modified = False
            overlay.blocked = False
            overlay.progress_needs_review = False
        for flag in ADVENTURE_PROGRESS_FLAGS:
            if flag in data and data[flag] is not None:
                setattr(overlay, flag, bool(data[flag]))
        overlay.import_revision = section.import_revision
        overlay.section_body_hash = section.body_hash
        overlay.stale = source.lifecycle_status != "established" or section.review_status == "quarantined"
        overlay.version += 1
        overlay.updated_by = actor
        overlay.audit_reason = safe_audit_reason(data.get("audit_reason"))
        overlay.updated_at = now
        db.flush()
        after = _progress_overlay_state(overlay, section)
        _record_progress_event(
            db,
            section=section,
            action="progress_patch",
            actor=actor,
            before=before,
            after=after,
            reason=overlay.audit_reason,
            now=now,
            overlay_id=overlay.id,
        )
        _mark_prep_context_packets_stale(db, source_id=section.source_id)
    return _progress_overlay_out(overlay, section)


@router.post("/api/campaigns/{campaign_id}/adventure-sections/{section_id}/pins", response_model=AdventureProgressPinOut)
def upsert_adventure_progress_pin(
    campaign_id: UUID,
    section_id: UUID,
    payload: AdventureProgressPinIn,
    request: Request,
    db: DbSession,
) -> AdventureProgressPinOut:
    actor = _require_gm_request(request)
    pin_type = _validate_adventure_progress_pin_type(str(payload.pin_type))
    reason = safe_audit_reason(payload.reason)
    with db.begin():
        _require_campaign(db, campaign_id)
        section = _require_adventure_section(db, section_id, campaign_id)
        now = utc_now_z()
        pin = db.scalar(
            select(AdventureProgressPin).where(
                AdventureProgressPin.campaign_id == section.campaign_id,
                AdventureProgressPin.source_id == section.source_id,
                AdventureProgressPin.section_id == section.id,
                AdventureProgressPin.pin_type == pin_type,
            )
        )
        before = _progress_pin_state(pin, section=section, pin_type=pin_type)
        if pin is None:
            pin = AdventureProgressPin(
                id=_new_id(),
                campaign_id=section.campaign_id,
                source_id=section.source_id,
                section_id=section.id,
                pin_type=pin_type,
                reason=reason,
                created_by=actor,
                updated_by=actor,
                created_at=now,
                updated_at=now,
            )
            db.add(pin)
            db.flush()
        else:
            pin.reason = reason
            pin.updated_by = actor
            pin.updated_at = now
        after = _progress_pin_state(pin, section=section, pin_type=pin_type)
        _record_progress_event(
            db,
            section=section,
            action="pin_upsert",
            actor=actor,
            before=before,
            after=after,
            reason=reason,
            now=now,
            pin_id=pin.id,
        )
        _mark_prep_context_packets_stale(db, source_id=section.source_id)
    return _progress_pin_out(pin)


@router.delete("/api/campaigns/{campaign_id}/adventure-sections/{section_id}/pins/{pin_type}", status_code=status.HTTP_204_NO_CONTENT)
def delete_adventure_progress_pin(
    campaign_id: UUID,
    section_id: UUID,
    pin_type: str,
    request: Request,
    db: DbSession,
) -> Response:
    actor = _require_gm_request(request)
    normalized_pin_type = _validate_adventure_progress_pin_type(str(pin_type))
    with db.begin():
        _require_campaign(db, campaign_id)
        section = _require_adventure_section(db, section_id, campaign_id)
        now = utc_now_z()
        pin = db.scalar(
            select(AdventureProgressPin).where(
                AdventureProgressPin.campaign_id == section.campaign_id,
                AdventureProgressPin.source_id == section.source_id,
                AdventureProgressPin.section_id == section.id,
                AdventureProgressPin.pin_type == normalized_pin_type,
            )
        )
        if pin is not None:
            before = _progress_pin_state(pin, section=section, pin_type=normalized_pin_type)
            after = _progress_pin_state(None, section=section, pin_type=normalized_pin_type)
            db.delete(pin)
            _record_progress_event(
                db,
                section=section,
                action="pin_delete",
                actor=actor,
                before=before,
                after=after,
                reason=None,
                now=now,
                pin_id=None,
            )
            _mark_prep_context_packets_stale(db, source_id=section.source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/campaigns/{campaign_id}/public-snippets", response_model=PublicSnippetsOut)
def list_public_snippets(campaign_id: UUID, db: DbSession) -> PublicSnippetsOut:
    _require_campaign(db, campaign_id)
    return _public_snippets_response(db, str(campaign_id))


@router.post(
    "/api/campaigns/{campaign_id}/public-snippets",
    response_model=PublicSnippetOut,
    status_code=status.HTTP_201_CREATED,
)
def create_public_snippet(campaign_id: UUID, payload: PublicSnippetCreate, db: DbSession) -> PublicSnippetOut:
    now = utc_now_z()
    with db.begin():
        _require_campaign(db, campaign_id)
        note_id = str(payload.note_id) if payload.note_id else None
        if note_id is not None:
            note = _require_note(db, note_id)
            if note.campaign_id != str(campaign_id):
                raise api_error(400, "note_campaign_mismatch", "Note does not belong to campaign")
        creation_source, source_run_id, source_draft_hash, safety_warnings = _validate_public_snippet_provenance(
            db,
            campaign_id=str(campaign_id),
            payload=payload,
        )
        snippet = PublicSnippet(
            id=_new_id(),
            campaign_id=str(campaign_id),
            note_id=note_id,
            title=payload.title,
            body=payload.body,
            format=_require_snippet_format(payload.format),
            creation_source=creation_source,
            source_llm_run_id=source_run_id,
            source_draft_hash=source_draft_hash,
            safety_warnings_json=json.dumps(safety_warnings, ensure_ascii=False, sort_keys=True),
            created_at=now,
            updated_at=now,
        )
        db.add(snippet)
    return _public_snippet_out(snippet)


@router.patch("/api/public-snippets/{snippet_id}", response_model=PublicSnippetOut)
def patch_public_snippet(snippet_id: UUID, payload: PublicSnippetPatch, db: DbSession) -> PublicSnippetOut:
    with db.begin():
        snippet = _require_public_snippet(db, snippet_id)
        data = payload.model_dump(exclude_unset=True)
        text_changed = "title" in data or ("body" in data and data["body"] is not None)
        next_title = data["title"] if "title" in data else snippet.title
        next_body = str(data["body"]) if "body" in data and data["body"] is not None else snippet.body
        if text_changed and snippet.creation_source == "llm_scribe":
            safety_warnings = _validate_public_snippet_text_safety(
                db,
                campaign_id=snippet.campaign_id,
                title=next_title,
                body=next_body,
                warning_content_hash=data.get("warning_content_hash"),
                warning_ack_content_hash=data.get("warning_ack_content_hash"),
            )
            snippet.safety_warnings_json = json.dumps(safety_warnings, ensure_ascii=False, sort_keys=True)
        if "title" in data:
            snippet.title = data["title"] if data["title"] is None else str(data["title"])
        if "body" in data and data["body"] is not None:
            snippet.body = str(data["body"])
        if "format" in data and data["format"] is not None:
            snippet.format = _require_snippet_format(str(data["format"]))
        snippet.updated_at = utc_now_z()
    return _public_snippet_out(snippet)


@router.get("/api/campaigns/{campaign_id}/maps", response_model=list[MapOut])
def list_maps(campaign_id: UUID, db: DbSession) -> list[MapOut]:
    _require_campaign(db, campaign_id)
    maps = db.scalars(select(CampaignMap).where(CampaignMap.campaign_id == str(campaign_id)).order_by(CampaignMap.name, CampaignMap.id))
    return [_map_out(db, campaign_map) for campaign_map in maps]


@router.post(
    "/api/campaigns/{campaign_id}/maps",
    response_model=MapOut,
    status_code=status.HTTP_201_CREATED,
)
def create_map(campaign_id: UUID, payload: MapCreate, db: DbSession) -> MapOut:
    with db.begin():
        _require_campaign(db, campaign_id)
        asset = _require_asset(db, payload.asset_id)
        if asset.campaign_id != str(campaign_id):
            raise api_error(400, "asset_campaign_mismatch", "Asset does not belong to campaign")
        if asset.kind != "map_image":
            raise api_error(400, "asset_not_map_image", "Asset must be a map image")
        campaign_map, _ = _create_campaign_map_for_asset(db, campaign_id, asset, name=payload.name)
    return _map_out(db, campaign_map)


@router.get("/api/campaigns/{campaign_id}/scenes/{scene_id}/maps", response_model=list[SceneMapOut])
def list_scene_maps(campaign_id: UUID, scene_id: UUID, db: DbSession) -> list[SceneMapOut]:
    _require_campaign(db, campaign_id)
    scene = _require_scene(db, scene_id)
    if scene.campaign_id != str(campaign_id):
        raise api_error(400, "scene_campaign_mismatch", "Scene does not belong to campaign")
    scene_maps = db.scalars(
        select(SceneMap)
        .where(SceneMap.campaign_id == str(campaign_id), SceneMap.scene_id == str(scene_id))
        .order_by(SceneMap.is_active.desc(), SceneMap.created_at, SceneMap.id)
    )
    return [_scene_map_out(db, scene_map) for scene_map in scene_maps]


@router.post(
    "/api/campaigns/{campaign_id}/scenes/{scene_id}/maps",
    response_model=SceneMapOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_scene_map(campaign_id: UUID, scene_id: UUID, payload: SceneMapCreate, db: DbSession) -> SceneMapOut:
    now = utc_now_z()
    fit_mode = _require_fit_mode(payload.player_fit_mode)
    with db.begin():
        _require_campaign(db, campaign_id)
        scene = _require_scene(db, scene_id)
        if scene.campaign_id != str(campaign_id):
            raise api_error(400, "scene_campaign_mismatch", "Scene does not belong to campaign")
        campaign_map = _require_map(db, payload.map_id)
        if campaign_map.campaign_id != str(campaign_id):
            raise api_error(400, "map_campaign_mismatch", "Map does not belong to campaign")
        scene_map = SceneMap(
            id=_new_id(),
            campaign_id=str(campaign_id),
            scene_id=str(scene_id),
            map_id=campaign_map.id,
            is_active=False,
            player_fit_mode=fit_mode,
            player_grid_visible=payload.player_grid_visible,
            created_at=now,
            updated_at=now,
        )
        db.add(scene_map)
        db.flush()
        kind = _map_out(db, campaign_map).terrain
        if kind in terrain.DOWNFALL or kind.startswith("pack-"):
            _place_downfall_cast(db, scene_map, now, kind)
            scene_map.view_3d = True
        if payload.is_active:
            _activate_scene_map(db, scene_map)
    return _scene_map_out(db, scene_map)


@router.patch("/api/maps/{map_id}/grid", response_model=MapOut)
def patch_map_grid(map_id: UUID, payload: MapGridPatch, request: Request, db: DbSession) -> MapOut:
    with db.begin():
        campaign_map = _require_map(db, map_id)
        data = payload.model_dump(exclude_unset=True)
        if "grid_offset_x" in data and data["grid_offset_x"] is not None:
            data["grid_offset_x"] = _require_finite(float(data["grid_offset_x"]), "invalid_grid_offset", "Grid offset must be finite")
        if "grid_offset_y" in data and data["grid_offset_y"] is not None:
            data["grid_offset_y"] = _require_finite(float(data["grid_offset_y"]), "invalid_grid_offset", "Grid offset must be finite")
        if "grid_color" in data and data["grid_color"] is not None:
            data["grid_color"] = _normalize_hex_color(str(data["grid_color"]))
        for key, value in data.items():
            setattr(campaign_map, key, value)
        campaign_map.updated_at = utc_now_z()
        for link in db.scalars(select(SceneMap).where(SceneMap.map_id == campaign_map.id)):
            if vision.Settings.model_validate_json(link.vision_json).mode != "manual":
                _republish_scene_map_if_public_payload_changed(db, request.app.state.settings, link)
    return _map_out(db, campaign_map)


@router.patch("/api/scene-maps/{scene_map_id}", response_model=SceneMapOut)
def patch_scene_map(scene_map_id: UUID, payload: SceneMapPatch, db: DbSession) -> SceneMapOut:
    with db.begin():
        scene_map = _require_scene_map(db, scene_map_id)
        data = payload.model_dump(exclude_unset=True)
        if data.get("view_relief"):
            kind = _map_out(db, _require_map(db, scene_map.map_id)).terrain
            if kind not in terrain.RELIEF_IDS:
                raise api_error(422, "missing_relief", "Тази карта няма подготвен релеф.")
        if "player_fit_mode" in data and data["player_fit_mode"] is not None:
            data["player_fit_mode"] = _require_fit_mode(str(data["player_fit_mode"]))
        for key, value in data.items():
            if value is not None:
                setattr(scene_map, key, value)
        scene_map.updated_at = utc_now_z()
    return _scene_map_out(db, scene_map)


@router.post("/api/scene-maps/{scene_map_id}/activate", response_model=SceneMapOut)
def activate_scene_map(scene_map_id: UUID, db: DbSession) -> SceneMapOut:
    with db.begin():
        scene_map = _require_scene_map(db, scene_map_id)
        _activate_scene_map(db, scene_map)
    return _scene_map_out(db, scene_map)


def _vision_context(db, settings, scene, board, asset, kind, pieces):
    campaign = _require_campaign(db, scene.campaign_id)
    extra = ()
    if kind == terrain.TABLE:
        path = resolve_asset_path(settings, asset.relative_path)
        if path.is_file():
            extra = imported_plan(board, path, asset.checksum)
    return vision.Context(campaign, json.loads(campaign.sight_profiles_json), extra,
                          character_sheets.vision_defaults(db, campaign.id, pieces))


def _vision_table(db: Session, scene: SceneMap, settings):
    board = _require_map(db, scene.map_id)
    asset = _require_asset(db, board.asset_id)
    kind = packs.board_kind(db, board, asset)
    display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    pinned = _parse_json_object(display.payload_json) if display and display.mode == "map" else {}
    projected, flat = vision.display_layout(scene, kind, pinned if pinned.get("scene_map_id") == scene.id else None)
    pieces = _tokens_for_scene_map(db, scene.id)
    return (board, projected, pieces, _fog_for_scene_map(db, scene.id), flat,
            _vision_context(db, settings, scene, board, asset, projected, pieces))


def _vision_mask(settings, fog, board):
    if not fog or not fog.enabled:
        return None
    mask = _load_visible_fog_mask(settings, fog, board.width, board.height)
    return mask if mask is not None else False


def _check_vision_edit(scene, table, change):
    board, _, tokens, _, _, context = table
    version = vision.revision(scene, *table)
    if version != change.version or set(change.actors) != {t.id for t in tokens}:
        raise api_error(409, "vision_changed", "Картата е променена. Зареди отново зрението.")
    context.check(tokens, change.actors, change.inherit)
    for z in [*change.config.zones, *change.config.walls]:
        if z.x > board.width or z.y > board.height or (
            isinstance(z, vision.Panel) and (z.end_x > board.width or z.end_y > board.height)
        ):
            raise api_error(422, "outside_vision", "Избери точка на картата.")


@router.get("/api/scene-maps/{scene_map_id}/vision")
def get_vision(scene_map_id: UUID, request: Request, db: DbSession):
    _require_gm_request(request)
    scene = _require_scene_map(db, scene_map_id)
    return vision.editor(scene, *_vision_table(db, scene, request.app.state.settings))


@router.post("/api/scene-maps/{scene_map_id}/vision/preview")
def preview_vision(scene_map_id: UUID, request: Request, db: DbSession,
                   draft: vision.Change | None = None, look: vision.Look | None = None):
    _require_gm_request(request)
    scene = _require_scene_map(db, scene_map_id)
    table = _vision_table(db, scene, request.app.state.settings)
    board, kind, tokens, fog, flat, context = table
    if draft:
        _check_vision_edit(scene, table, draft)
    elif vision.Settings.model_validate_json(scene.vision_json).mode == "manual":
        return None
    source = vision.selected_kind(_map_out(db, board).terrain, scene) if look else None
    result = vision.projection(scene, board, kind, flat,
        tokens, _vision_mask(request.app.state.settings, fog, board), context, draft=draft, look=look, source=source)
    target = None
    if look:
        space = result.space
        g = space.grid
        idx = vision.landing(space, look, source)
        if idx is not None:
            pt = space.points[idx]
            target = {"x": g.left + pt.x*g.size, "y": g.top + pt.y*g.size, "layer": idx//space.count}
    return {"field": result.wire(), "current": list(result.actors), "target": target}


@router.put("/api/scene-maps/{scene_map_id}/vision")
def set_vision(scene_map_id: UUID, change: vision.Change, request: Request, db: DbSession):
    _require_gm_request(request)
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        scene = _require_scene_map(db, scene_map_id)
        table = _vision_table(db, scene, request.app.state.settings)
        _check_vision_edit(scene, table, change)
        board, kind, tokens, _, flat, context = table
        if change.config.mode != "manual":
            vision.Space(board, kind, change.config, flat, context.extra)
        changed = context.commit(tokens, change.actors, change.inherit)
        if change.clear_memory:
            scene.explored_json = "{}"
        scene.vision_json = change.config.model_dump_json(exclude_defaults=True)
        scene.updated_at = utc_now_z()
        db.flush()
        display = _republish_scene_map_if_public_payload_changed(db, request.app.state.settings, scene)
        if display is None and changed:
            # A different published scene can contain the same PC. Only
            # refresh the projection that is already on the players' screen.
            display = _refresh_character_vision(db, request, scene.campaign_id, changed)
        return {"editor": vision.editor(scene, *table), "player_display": display}


@router.get("/api/scene-maps/{scene_map_id}/fog", response_model=FogMaskOut | None)
def get_scene_map_fog(scene_map_id: UUID, db: DbSession) -> FogMaskOut | None:
    _require_scene_map(db, scene_map_id)
    fog = _fog_for_scene_map(db, str(scene_map_id))
    return _fog_out(fog) if fog else None


@router.post("/api/scene-maps/{scene_map_id}/fog/enable", response_model=FogMaskOut)
def enable_scene_map_fog(scene_map_id: UUID, request: Request, db: DbSession) -> FogMaskOut:
    with db.begin():
        scene_map = _require_scene_map(db, scene_map_id)
        display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
        before_payload = _parse_json_object(display.payload_json) if display else {}
        fog = _ensure_fog_mask(db, request.app.state.settings, scene_map)
        _republish_scene_map_if_public_payload_changed(db, request.app.state.settings, scene_map, before_payload)
    return _fog_out(fog)


@router.post("/api/scene-maps/{scene_map_id}/fog/operations", response_model=FogOperationResultOut)
def apply_scene_map_fog_operations(
    scene_map_id: UUID,
    payload: FogOperationsIn,
    request: Request,
    db: DbSession,
) -> FogOperationResultOut:
    with db.begin():
        scene_map = _require_scene_map(db, scene_map_id)
        fog = _ensure_fog_mask(db, request.app.state.settings, scene_map)
        try:
            mask = load_mask(request.app.state.settings, fog.relative_path, fog.width, fog.height)
            for operation in payload.operations:
                _apply_fog_operation_to_mask(mask, operation)
            save_mask_atomic(request.app.state.settings, fog.relative_path, mask)
        except FogStoreError as error:
            raise api_error(error.status_code, error.code, error.message) from error
        fog.revision += 1
        fog.updated_at = utc_now_z()
        player_display = _republish_scene_map_if_public_payload_changed(db, request.app.state.settings, scene_map)
    return FogOperationResultOut(fog=_fog_out(fog), player_display=player_display)


@router.get("/api/scene-maps/{scene_map_id}/fog/mask")
def get_scene_map_fog_mask(scene_map_id: UUID, request: Request, db: DbSession) -> FileResponse:
    _require_scene_map(db, scene_map_id)
    fog = _fog_for_scene_map(db, str(scene_map_id))
    if fog is None:
        raise api_error(404, "fog_mask_not_found", "Fog mask not found")
    try:
        path = resolve_fog_path(request.app.state.settings, fog.relative_path)
    except FogStoreError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    if not path.exists() or not path.is_file():
        raise api_error(404, "fog_mask_blob_not_found", "Fog mask blob not found")
    return FileResponse(path, media_type="image/png")


@router.get("/api/scene-maps/{scene_map_id}/tokens", response_model=TokensOut)
def list_scene_map_tokens(scene_map_id: UUID, db: DbSession) -> TokensOut:
    _require_scene_map(db, scene_map_id)
    return _tokens_response(db, str(scene_map_id))


@router.post(
    "/api/scene-maps/{scene_map_id}/tokens",
    response_model=TokenMutationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_scene_map_token(
    scene_map_id: UUID,
    payload: TokenCreate,
    request: Request,
    db: DbSession,
) -> TokenMutationOut:
    with db.begin():
        scene_map = _require_scene_map(db, scene_map_id)
        campaign_map = _require_map(db, scene_map.map_id)
        before_payload = _public_payload_before_token_mutation(db, request.app.state.settings, scene_map)
        data = payload.model_dump()
        if data["x"] is None:
            data["x"] = campaign_map.width / 2
        if data["y"] is None:
            data["y"] = campaign_map.height / 2
        normalized = _normalize_token_payload(data, campaign_map)
        _validate_token_asset(db, scene_map.campaign_id, payload.asset_id)
        _validate_entity_reference(db, scene_map.campaign_id, payload.entity_id)
        packs.check_piece(db, _require_campaign(db, scene_map.campaign_id), payload.miniature)
        now = utc_now_z()
        token = SceneMapToken(
            id=_new_id(),
            campaign_id=scene_map.campaign_id,
            scene_id=scene_map.scene_id,
            scene_map_id=scene_map.id,
            entity_id=payload.entity_id,
            asset_id=str(payload.asset_id) if payload.asset_id else None,
            name=str(normalized["name"]),
            miniature=payload.miniature,
            surface=packs.support(db, campaign_map, normalized["x"], normalized["y"]),
            x=float(normalized["x"]),
            y=float(normalized["y"]),
            width=float(normalized["width"]),
            height=float(normalized["height"]),
            rotation=float(normalized["rotation"]),
            z_index=int(normalized["z_index"]),
            visibility=str(normalized["visibility"]),
            label_visibility=str(normalized["label_visibility"]),
            shape=str(normalized["shape"]),
            color=str(normalized["color"]),
            border_color=str(normalized["border_color"]),
            opacity=float(normalized["opacity"]),
            status_json=_status_json(payload.status),
            created_at=now,
            updated_at=now,
        )
        db.add(token)
        db.flush()
        player_display = _republish_scene_map_if_public_payload_changed(
            db,
            request.app.state.settings,
            scene_map,
            before_payload,
        )
    return TokenMutationOut(token=_token_out(db, token), player_display=player_display)


def _terrain_turn(db: Session, scene_map_id: UUID, turn: terrain.BoardRequest) -> tuple[SceneMap, CampaignMap, str, list[SceneMapToken]]:
    # Serialize readers intending to move on the same SQLite board before checking occupancy.
    db.execute(text("BEGIN IMMEDIATE"))
    scene_map = _require_scene_map(db, scene_map_id)
    board = _require_map(db, scene_map.map_id)
    asset = _require_asset(db, board.asset_id)
    tokens = _tokens_for_scene_map(db, scene_map.id)
    if not scene_map.view_3d or turn.relief != scene_map.view_relief or terrain.version(tokens) != turn.version:
        raise api_error(409, "board_changed", "Картата е променена. Зареди отново позициите.")
    kind = packs.board_kind(db, board, asset)
    return scene_map, board, terrain.RELIEF_IDS[kind] if turn.relief else kind, tokens


@router.post("/api/scene-maps/{scene_map_id}/terrain/move", response_model=TerrainResult)
def move_miniature(scene_map_id: UUID, payload: terrain.Move, request: Request, db: DbSession) -> TerrainResult:
    settings = request.app.state.settings
    with db.begin():
        scene_map, board, kind, tokens = _terrain_turn(db, scene_map_id, payload)
        token = next((t for t in tokens if t.id == str(payload.token_id)), None)
        if token is None:
            raise api_error(404, "token_not_found", "Фигурата липсва от картата.")
        before = _public_payload_before_token_mutation(db, settings, scene_map)
        terrain.move(token, payload, tokens, kind, board)
        token.updated_at = utc_now_z()
        db.flush()
        display = _republish_scene_map_if_public_payload_changed(db, settings, scene_map, before)
        return TerrainResult(board=_tokens_response(db, scene_map.id), route=[], player_display=display)


def _place_downfall_cast(db: Session, scene_map: SceneMap, now: str, kind: str) -> None:
    if kind.startswith("pack-"):
        packs.seed(db, scene_map, kind, now)
        return
    downfall = terrain.DOWNFALL[kind]
    for order, piece in enumerate(downfall.CAST):
        index = piece["cell"]
        x, y = terrain.pixels(index, downfall.KIND)
        size = round(downfall.GRID["pxPerCell"] * piece["size"])
        db.add(SceneMapToken(
            id=_new_id(), scene_map_id=scene_map.id, campaign_id=scene_map.campaign_id,
            scene_id=scene_map.scene_id, name=piece["name"], color=piece["color"],
            cast_key=witchlight.BY_FIGURE.get((piece["name"], piece["miniature"])),
            miniature=piece["miniature"], x=x, y=y, rotation=piece["rotation"], z_index=order,
            width=size, height=size, surface=downfall.BOARD["cells"][index]["on"],
            visibility="gm_only" if piece.get("hidden") else "player_visible",
            label_visibility="gm_only", created_at=now, updated_at=now,
        ))
    db.flush()


def _check_character(actor, db, campaign_id):
    bound = packs.binding(_require_campaign(db, campaign_id))
    if bound:
        if actor is not None and actor not in bound["actors"]:
            raise api_error(404, "unknown_actor", "Непознат персонаж.")
        return actor
    if (actor is not None and actor not in witchlight.CHARACTERS
            and actor not in npc_sheets.extras(_require_campaign(db, campaign_id))):
        raise api_error(404, "unknown_actor", "Непознат персонаж.")
    return actor


@router.get("/api/campaigns/{campaign_id}/npc-sheets/{actor}")
def npc_sheet(campaign_id: UUID, actor: str, request: Request, db: DbSession, lang: str = "bg"):
    _require_gm_request(request)
    campaign = _require_campaign(db, campaign_id)
    return npc_sheets.profile(db, campaign, _check_character(actor, db, campaign_id), lang)


@router.put("/api/campaigns/{campaign_id}/npc-sheets/{actor}")
def save_npc_sheet(campaign_id: UUID, actor: str, payload: npc_sheets.ProfilePatch,
                   request: Request, db: DbSession, lang: str = "bg"):
    _require_gm_request(request)
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        campaign = _require_campaign(db, campaign_id)
        _check_character(actor, db, campaign_id)
        sheets = json.loads(campaign.npc_profiles_json)
        if sheets.get(actor, {}).get("version", 0) != payload.version:
            raise api_error(409, "stats_changed", "Данните са променени в друг прозорец.")
        try:
            npc_sheets.update(sheets.setdefault(actor, {}), payload)
        except ValueError as exc:
            raise api_error(422, "invalid_variant", str(exc)) from exc
        campaign.npc_profiles_json = json.dumps(sheets, ensure_ascii=False)
        campaign.updated_at = utc_now_z()
        db.flush()
        return npc_sheets.profile(db, campaign, actor, lang)


class PartyName(BaseModel):
    name: str | None = Field(max_length=100)
    version: int = Field(ge=0)


class PartyNamesOut(BaseModel):
    actors: dict | None = None
    extra_cast: dict[str, str] = Field(default_factory=dict)
    version_titles: dict[str, list[str]] = Field(default_factory=dict)
    names: dict[str, list[str | None]]
    player_display: PlayerDisplayOut | None = None


def _party_names_response(campaign: Campaign, names: dict, display=None) -> PartyNamesOut:
    sheets = json.loads(campaign.npc_profiles_json)
    return PartyNamesOut(
        names=names,
        player_display=display,
        actors=packs.binding(campaign).get("actors"),
        extra_cast={} if campaign.adventure_json else sheets.get("_extras", {}),
        version_titles={
            key: [v["title"] for v in sheet["variants"].values()]
            for key, sheet in sheets.items() if key != "_extras" and sheet.get("variants")
        },
    )


def _party_names(db: Session, campaign: Campaign) -> dict[str, list[str | None]]:
    # Keep one decoded cast per request, including large tables and boxed figures.
    return db.info.setdefault("cast_cache", {}).setdefault(campaign.id, _parse_json_object(campaign.npc_names_json))


def _nickname(db: Session, piece: SceneMapToken) -> str | None:
    if not piece.cast_key:
        return None
    cache = db.info.setdefault("cast_cache", {})
    if piece.campaign_id not in cache:
        _party_names(db, _require_campaign(db, piece.campaign_id))
    return cache[piece.campaign_id].get(piece.cast_key, [None])[-1]


def _cast_display_name(name: str) -> str:
    return re.sub(r"^(?:[DB]\d+|\d+) · ", "", witchlight.BG.get(name, name))


def _initiative_name(db: Session, combatant: Combatant) -> str:
    if combatant.cast_key:
        k = combatant.cast_key
        alias = _party_names(db, _require_campaign(db, combatant.campaign_id)).get(k, [None])[-1]
        bound = packs.binding(_require_campaign(db, combatant.campaign_id))
        if bound:
            return alias or bound["actors"].get(k, {}).get("label", k)
        name = witchlight.CHARACTERS[k]["label"] if k in witchlight.CHARACTERS else k
        return alias or _cast_display_name(name)
    token = db.get(SceneMapToken, combatant.token_id) if combatant.token_id else None
    if token and token.cast_key and token.name == combatant.name:
        return _nickname(db, token) or _cast_display_name(token.name)
    return combatant.name


@router.get("/api/campaigns/{campaign_id}/party-names", response_model=PartyNamesOut)
def campaign_names(campaign_id: UUID, request: Request, db: DbSession) -> PartyNamesOut:
    _require_gm_request(request)
    campaign = _require_campaign(db, campaign_id)
    return _party_names_response(campaign, _party_names(db, campaign))


@router.put("/api/campaigns/{campaign_id}/party-names/{actor}", response_model=PartyNamesOut)
def name_character(campaign_id: UUID, actor: str, payload: PartyName, request: Request, db: DbSession) -> PartyNamesOut:
    _require_gm_request(request)
    new = " ".join(payload.name.split()) if payload.name is not None else None
    if new == "":
        raise api_error(422, "missing_name", "Напиши име.")
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        campaign = _require_campaign(db, campaign_id)
        _check_character(actor, db, campaign_id)
        names = _party_names(db, campaign)
        history = names.get(actor, [])
        if payload.version != len(history):
            raise api_error(409, "name_changed", "Името вече е сменено. Виж новото име.")
        if (history[-1] if history else None) == new:
            return _party_names_response(campaign, names)
        runtime = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
        public = _parse_json_object(runtime.payload_json) if runtime and runtime.mode == "map" else {}
        table = db.get(SceneMap, public["scene_map_id"]) if public.get("scene_map_id") else None
        if table and table.campaign_id != campaign.id:
            table = None
        settings = request.app.state.settings
        before = _public_payload_before_token_mutation(db, settings, table) if table else None
        names[actor] = [*history, new]
        campaign.npc_names_json = json.dumps(names, ensure_ascii=False)
        campaign.updated_at = utc_now_z()
        db.flush()
        display = _republish_scene_map_if_public_payload_changed(db, settings, table, before) if table else None
        if runtime and runtime.mode == "initiative" and runtime.active_campaign_id == campaign.id:
            # Touch only the already-published name. Preserve the GM's row and status snapshot.
            snapshot = _parse_json_object(runtime.payload_json)
            for row in snapshot.get("combatants", []):
                person = db.get(Combatant, row.get("id"))
                if not person or person.campaign_id != campaign.id:
                    continue
                linked = db.get(SceneMapToken, person.token_id) if person.token_id else None
                if person.cast_key == actor or (linked and not person.cast_key and linked.cast_key == actor):
                    row["name"] = _initiative_name(db, person)
            if snapshot != _parse_json_object(runtime.payload_json):
                runtime.payload_json = json.dumps(snapshot)
                runtime.revision += 1
                runtime.updated_at = utc_now_z()
                display = _player_display_response(db)
        return _party_names_response(campaign, names, display)


class CaseChange(terrain.Move):
    updated_at: str
    store: bool


class CaseResult(TerrainResult):
    stored: list[CaseItem]


def _in_case(db: Session, campaign_id: str) -> list[CaseItem]:
    pieces = db.scalars(select(SceneMapToken).where(
        SceneMapToken.campaign_id == campaign_id,
        SceneMapToken.boxed_unit.is_not(None),
    ).order_by(SceneMapToken.updated_at.desc(), SceneMapToken.id))
    return [_token_out(db, t) for t in (*character_figures.unplaced(db, campaign_id), *pieces)]


@router.get("/api/campaigns/{campaign_id}/figure-case", response_model=list[CaseItem])
def figure_case(campaign_id: UUID, request: Request, db: DbSession) -> list[CaseItem]:
    _require_gm_request(request)
    _require_campaign(db, campaign_id)
    return _in_case(db, str(campaign_id))


@router.post("/api/scene-maps/{scene_map_id}/figure-case", response_model=CaseResult)
def change_case(scene_map_id: UUID, payload: CaseChange, request: Request, db: DbSession) -> CaseResult:
    _require_gm_request(request)
    settings = request.app.state.settings
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        link = _require_scene_map(db, scene_map_id)
        board = _require_map(db, link.map_id)
        tokens = _tokens_for_scene_map(db, link.id)
        piece = db.get(SceneMapToken, str(payload.token_id))
        if piece is None and not payload.store:
            piece = next(character_figures.unplaced(db, link.campaign_id, str(payload.token_id)), None)
        if not piece or piece.campaign_id != link.campaign_id:
            raise api_error(404, "token_not_found", "Фигурката липсва.")
        if (terrain.version(tokens) != payload.version or piece.updated_at != payload.updated_at
                or link.view_relief != payload.relief):
            raise api_error(409, "board_changed", "Позициите са променени. Опитай пак.")
        kind = _map_out(db, board).terrain
        if link.view_relief:
            kind = terrain.RELIEF_IDS[kind]
        layout = terrain.LAYOUTS.get(kind)
        unit = layout["grid"]["pxPerCell"] if layout else board.grid_size_px
        before = _public_payload_before_token_mutation(db, settings, link)
        if payload.store:
            if piece.boxed_unit is not None or piece.scene_map_id != link.id:
                raise api_error(409, "not_on_table", "Фигурката не е на тази карта.")
            # Keep the existing primary key and all references, including portraits and combat.
            piece.boxed_unit = unit
        else:
            if piece.boxed_unit is None:
                raise api_error(409, "not_in_case", "Фигурката вече е на масата.")
            move = payload
            if not link.view_3d and layout:
                if move.cell is not None or move.x is None or move.y is None:
                    raise api_error(422, "invalid_landing", "Избери място на картата.")
                col, row = int(move.x // unit), int(move.y // unit)
                x = col + .5 - layout["grid"]["cols"] / 2
                y = layout["grid"]["rows"] / 2 - row - .5
                options = [i for i,c in enumerate(layout["cells"]) if c["x"] == x and c["y"] == y]
                if not options:
                    raise api_error(422, "invalid_landing", "Избери свободно поле.")
                move = terrain.Move(version=payload.version, token_id=payload.token_id,
                                    cell=max(options, key=lambda i: layout["cells"][i]["z"]))
            scale = unit / piece.boxed_unit
            if max(piece.width, piece.height) * scale > 1000:
                raise api_error(422, "oversize_token", "Фигурката е твърде голяма за тази карта.")
            terrain.move(piece, move, tokens, kind, board)
            if not layout:
                piece.surface = None
            piece.width *= scale
            piece.height *= scale
            piece.scene_map_id = link.id
            piece.scene_id = link.scene_id
            piece.boxed_unit = None
            db.add(piece)
        piece.updated_at = utc_now_z()
        db.flush()
        display = _republish_scene_map_if_public_payload_changed(db, settings, link, before)
        return CaseResult(board=_tokens_response(db, link.id), route=[], player_display=display,
                          stored=_in_case(db, link.campaign_id))



@router.post("/api/scene-maps/{scene_map_id}/terrain/cross", response_model=CrossingOut)
def cross_threshold(scene_map_id: UUID, payload: Crossing, request: Request, db: DbSession) -> CrossingOut:
    """A drop moves one existing piece. A visit changes only the GM's working map."""
    settings = request.app.state.settings
    with db.begin():
        source, _, kind, pieces = _terrain_turn(db, scene_map_id, payload)
        passage = None
        if kind.startswith("pack-"):
            _, source_board = packs.package_board(db, kind)
            passage = source_board.passages.get(payload.passage)
            other = packs.terrain_ref(kind.split("-", 2)[1], passage.target) if passage else None
        else:
            other = {downfall_lake.KIND: bavlorna.KIND, bavlorna.KIND: downfall_lake.KIND}.get(kind)
        board = _require_map(db, payload.map_id)
        if (not other or board.campaign_id != source.campaign_id or _map_out(db, board).terrain != other
                or (not passage and payload.passage not in bavlorna.PASSAGES)):
            raise api_error(422, "invalid_passage", "Няма такъв вход между тези карти.")
        links = db.scalars(select(SceneMap).where(
            SceneMap.scene_id == source.scene_id, SceneMap.campaign_id == source.campaign_id,
            SceneMap.map_id == board.id,
        )).all()
        if len(links) > 1:
            raise api_error(409, "ambiguous_passage", "В сцената има повече от една такава карта.")
        now = utc_now_z()
        if links:
            target = links[0]
        else:
            target = SceneMap(id=_new_id(), scene_id=source.scene_id, campaign_id=source.campaign_id,
                              map_id=board.id, view_3d=True, created_at=now, updated_at=now)
            db.add(target)
            db.flush()
            _place_downfall_cast(db, target, now, other)
        display = None
        entry = passage.cells[0] if passage else bavlorna.landing(other, payload.passage, set())
        if entry is None:
            raise api_error(422, "missing_threshold", "Входът няма опора.")
        if payload.token_id is None:
            target.view_3d = True
            target.view_relief = False
            _activate_scene_map(db, target)
        else:
            piece = next((p for p in pieces if p.id == str(payload.token_id)), None)
            if piece is None:
                raise api_error(404, "token_not_found", "Фигурата липсва от картата.")
            arrivals = _tokens_for_scene_map(db, target.id)
            taken = {terrain.cell_of(t, other) for t in arrivals}
            cell = (next((c for c in passage.cells if c not in taken), None) if passage
                    else bavlorna.landing(other, payload.passage, taken))
            if cell is None:
                raise api_error(409, "crowded_threshold", "Няма свободно поле край входа.")
            before = [(m, _public_payload_before_token_mutation(db, settings, m)) for m in (source, target)]
            terrain.move(piece, terrain.Move(version=payload.version, token_id=payload.token_id, cell=cell),
                         arrivals, other, board)
            scale = terrain.LAYOUTS[other]["grid"]["pxPerCell"] / terrain.LAYOUTS[kind]["grid"]["pxPerCell"]
            if max(piece.width, piece.height) * scale > 1000:
                raise api_error(422, "oversize_token", "Намали размера на фигурката преди преместване.")
            piece.width *= scale
            piece.height *= scale
            piece.scene_map_id = target.id
            piece.updated_at = now
            db.flush()
            for m, old in before:
                if old is not None:
                    display = _republish_scene_map_if_public_payload_changed(db, settings, m, old)
        return CrossingOut(
            source=_tokens_response(db, source.id), destination=_scene_map_out(db, target),
            arrivals=_tokens_response(db, target.id), player_display=display,
            section=("spot-" + passage.shot if passage else "D12" if other == downfall_lake.KIND else
                     "south" if payload.passage == "south" else bavlorna.BOARD["cells"][entry]["on"]),
        )


@router.post("/api/scene-maps/{scene_map_id}/terrain/company", response_model=TerrainResult)
def add_miniatures(scene_map_id: UUID, payload: terrain.BoardRequest, request: Request, db: DbSession) -> TerrainResult:
    settings = request.app.state.settings
    with db.begin():
        scene_map, _, kind, tokens = _terrain_turn(db, scene_map_id, payload)
        if kind not in terrain.LAYOUTS or tokens or db.scalar(
            select(SceneMapToken.id).where(SceneMapToken.scene_map_id == scene_map.id).limit(1)
        ):
            raise api_error(409, "empty_court_required", "За комплекта е нужна празна карта с нива.")
        before = _public_payload_before_token_mutation(db, settings, scene_map)
        now = utc_now_z()
        if kind in terrain.DOWNFALL or kind.startswith("pack-"):
            _place_downfall_cast(db, scene_map, now, kind)
            display = _republish_scene_map_if_public_payload_changed(db, settings, scene_map, before)
            return TerrainResult(board=_tokens_response(db, scene_map.id), route=[], player_display=display)
        layout = terrain.LAYOUTS[kind]
        size = round(layout["grid"]["pxPerCell"] * .78)
        for model, (name, color) in terrain.STARTERS.items():
            index = layout["positions"][model]
            x, y = terrain.pixels(index, kind)
            db.add(SceneMapToken(
                id=_new_id(), scene_map_id=scene_map.id, campaign_id=scene_map.campaign_id,
                scene_id=scene_map.scene_id, name=name, color=color, miniature=model,
                x=x, y=y, width=size, height=size, surface=layout["cells"][index]["on"],
                visibility="player_visible", label_visibility="player_visible", created_at=now, updated_at=now,
            ))
        db.flush()
        display = _republish_scene_map_if_public_payload_changed(db, settings, scene_map, before)
        return TerrainResult(board=_tokens_response(db, scene_map.id), route=[], player_display=display)


@router.patch("/api/tokens/{token_id}", response_model=TokenMutationOut)
def patch_token(token_id: UUID, payload: TokenPatch, request: Request, db: DbSession) -> TokenMutationOut:
    with db.begin():
        token = _require_token(db, token_id)
        scene_map = _require_scene_map(db, token.scene_map_id)
        campaign_map = _require_map(db, scene_map.map_id)
        before_payload = _public_payload_before_token_mutation(db, request.app.state.settings, scene_map)
        _apply_token_data(db, token, campaign_map, payload.model_dump(exclude_unset=True))
        db.flush()
        player_display = _republish_scene_map_if_public_payload_changed(
            db,
            request.app.state.settings,
            scene_map,
            before_payload,
        )
    return TokenMutationOut(token=_token_out(db, token), player_display=player_display)


@router.delete("/api/tokens/{token_id}", response_model=TokenDeleteOut)
def delete_token(token_id: UUID, request: Request, db: DbSession) -> TokenDeleteOut:
    deleted_token_id = str(token_id)
    with db.begin():
        token = _require_token(db, token_id)
        deleted_token_id = token.id
        scene_map = _require_scene_map(db, token.scene_map_id)
        before_payload = _public_payload_before_token_mutation(db, request.app.state.settings, scene_map)
        db.delete(token)
        db.flush()
        player_display = _republish_scene_map_if_public_payload_changed(
            db,
            request.app.state.settings,
            scene_map,
            before_payload,
        )
    return TokenDeleteOut(deleted_token_id=deleted_token_id, player_display=player_display)


@router.get("/api/campaigns/{campaign_id}/sessions", response_model=list[SessionOut])
def list_sessions(campaign_id: UUID, db: DbSession) -> list[CampaignSession]:
    _require_campaign(db, campaign_id)
    return list(
        db.scalars(
            select(CampaignSession)
            .where(CampaignSession.campaign_id == str(campaign_id))
            .order_by(CampaignSession.title)
        )
    )


@router.post(
    "/api/campaigns/{campaign_id}/sessions",
    response_model=SessionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_session(campaign_id: UUID, payload: SessionCreate, db: DbSession) -> CampaignSession:
    now = utc_now_z()
    session = CampaignSession(
        id=_new_id(),
        campaign_id=str(campaign_id),
        title=payload.title,
        starts_at=None,
        ended_at=None,
        created_at=now,
        updated_at=now,
    )
    with db.begin():
        _require_campaign(db, campaign_id)
        db.add(session)
    return session


@router.patch("/api/sessions/{session_id}", response_model=SessionOut)
def patch_session(session_id: UUID, payload: SessionPatch, db: DbSession) -> CampaignSession:
    with db.begin():
        session = _require_session(db, session_id)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(session, field, value)
        session.updated_at = utc_now_z()
    return session


@router.post("/api/sessions/{session_id}/ai-provider", response_model=SessionOut)
def choose_session_ai_provider(session_id: UUID, payload: SessionAiProviderIn, db: DbSession) -> CampaignSession:
    with db.begin():
        session = _require_session(db, session_id)
        profile = bind_session_provider(db, session, payload.provider_profile_id, expected_profile_updated_at=payload.expected_profile_updated_at)
        if profile.conformance_level not in {"level_1_json_best_effort", "level_2_json_validated", "level_3_tool_capable"}:
            raise api_error(412, "provider_conformance_too_low", "Test the AI provider successfully before choosing it for this session")
    return session


@router.post("/api/sessions/{session_id}/start", response_model=SessionOut)
def start_session(session_id: UUID, payload: SessionStartIn, db: DbSession) -> CampaignSession:
    with db.begin():
        session = _require_session(db, session_id)
        runtime = _runtime_row(db)
        scene_id = runtime.active_scene_id if runtime.active_session_id == session.id else session.last_scene_id
        if "scene_id" in payload.model_fields_set:
            scene_id = str(payload.scene_id) if payload.scene_id is not None else None
            if scene_id is not None:
                scene = _require_scene(db, scene_id)
                if scene.campaign_id != session.campaign_id or scene.session_id not in (None, session.id):
                    raise api_error(400, "scene_session_mismatch", "Scene does not belong to this session or campaign")
        elif scene_id is not None:
            scene = db.get(Scene, scene_id)
            if scene is None or scene.campaign_id != session.campaign_id or scene.session_id not in (None, session.id):
                scene_id = None
        now = utc_now_z()
        if runtime.active_session_id is not None and runtime.active_session_id != session.id and runtime.active_scene_id is not None:
            previous_session = db.get(CampaignSession, runtime.active_session_id)
            previous_scene = db.get(Scene, runtime.active_scene_id)
            if previous_session is not None and previous_scene is not None and previous_scene.campaign_id == previous_session.campaign_id and previous_scene.session_id in (None, previous_session.id):
                previous_session.last_scene_id = previous_scene.id
                previous_session.updated_at = now
        runtime.active_campaign_id = session.campaign_id
        runtime.active_session_id = session.id
        runtime.active_scene_id = scene_id
        session.last_scene_id = scene_id
        runtime.updated_at = now
        # Continue preserves the first start time; only this explicit action reopens a session.
        session.starts_at = session.starts_at or now
        session.ended_at = None
        session.updated_at = now
        # Working context is private. Starting must never publish or restore player material.
    return session


@router.post("/api/sessions/{session_id}/finish", response_model=SessionOut)
def finish_session(session_id: UUID, payload: SessionFinishIn, db: DbSession) -> CampaignSession:
    with db.begin():
        session = _require_session(db, session_id)
        if "scene_id" in payload.model_fields_set:
            scene = _require_scene(db, payload.scene_id) if payload.scene_id else None
            if scene is not None and (scene.campaign_id != session.campaign_id or scene.session_id not in (None, session.id)):
                raise api_error(400, "scene_session_mismatch", "Scene does not belong to this session or campaign")
            session.last_scene_id = scene.id if scene is not None else None
        for field, value in payload.model_dump(exclude_unset=True, exclude={"scene_id"}).items():
            setattr(session, field, value)
        now = utc_now_z()
        session.ended_at = session.ended_at or now
        session.updated_at = now
        runtime = _runtime_row(db)
        if runtime.active_session_id == session.id:
            scene = db.get(Scene, runtime.active_scene_id) if runtime.active_scene_id else None
            if "scene_id" not in payload.model_fields_set and scene is not None and scene.campaign_id == session.campaign_id and scene.session_id in (None, session.id):
                session.last_scene_id = scene.id
            runtime.active_session_id = None
            runtime.active_scene_id = None
            runtime.updated_at = now
        # The player display is an independent, explicitly published snapshot.
    return session


@router.get("/api/campaigns/{campaign_id}/scenes", response_model=list[SceneOut])
def list_scenes(campaign_id: UUID, db: DbSession) -> list[Scene]:
    _require_campaign(db, campaign_id)
    return list(db.scalars(select(Scene).where(Scene.campaign_id == str(campaign_id)).order_by(Scene.title)))


@router.post(
    "/api/campaigns/{campaign_id}/scenes",
    response_model=SceneOut,
    status_code=status.HTTP_201_CREATED,
)
def create_scene(campaign_id: UUID, payload: SceneCreate, db: DbSession) -> Scene:
    now = utc_now_z()
    session_id = str(payload.session_id) if payload.session_id else None
    scene = Scene(
        id=_new_id(),
        campaign_id=str(campaign_id),
        session_id=session_id,
        title=payload.title,
        summary=payload.summary,
        created_at=now,
        updated_at=now,
    )
    with db.begin():
        _require_campaign(db, campaign_id)
        if session_id is not None:
            session = _require_session(db, session_id)
            if session.campaign_id != str(campaign_id):
                raise api_error(400, "session_campaign_mismatch", "Session does not belong to campaign")
        db.add(scene)
    return scene


@router.get("/api/scenes/{scene_id}/context", response_model=SceneContextOut)
def get_scene_context(scene_id: UUID, db: DbSession) -> SceneContextOut:
    with db.begin():
        scene = _require_scene(db, scene_id)
        return _scene_context_response(db, scene)


@router.patch("/api/scenes/{scene_id}/context", response_model=SceneContextOut)
def patch_scene_context(scene_id: UUID, payload: SceneContextPatch, db: DbSession) -> SceneContextOut:
    with db.begin():
        scene = _require_scene(db, scene_id)
        context = _ensure_scene_context(db, scene)
        _validate_scene_context_patch(db, scene, context, payload.model_dump(exclude_unset=True))
        return _scene_context_response(db, scene)


@router.post("/api/scenes/{scene_id}/entity-links", response_model=SceneContextOut, status_code=status.HTTP_201_CREATED)
def link_scene_entity(scene_id: UUID, payload: SceneEntityLinkCreate, db: DbSession) -> SceneContextOut:
    with db.begin():
        scene = _require_scene(db, scene_id)
        entity = _require_entity(db, payload.entity_id)
        if entity.campaign_id != scene.campaign_id:
            raise api_error(400, "entity_campaign_mismatch", "Entity does not belong to scene campaign")
        role = _require_scene_entity_role(payload.role)
        now = utc_now_z()
        existing = db.scalars(
            select(SceneEntityLink).where(SceneEntityLink.scene_id == scene.id, SceneEntityLink.entity_id == entity.id)
        ).one_or_none()
        if existing is None:
            db.add(
                SceneEntityLink(
                    id=_new_id(),
                    campaign_id=scene.campaign_id,
                    scene_id=scene.id,
                    entity_id=entity.id,
                    role=role,
                    sort_order=payload.sort_order,
                    notes=payload.notes,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            existing.role = role
            existing.sort_order = payload.sort_order
            existing.notes = payload.notes
            existing.updated_at = now
        context = _ensure_scene_context(db, scene)
        context.updated_at = now
        db.flush()
        return _scene_context_response(db, scene)


@router.delete("/api/scene-entity-links/{link_id}", response_model=SceneContextOut)
def unlink_scene_entity(link_id: UUID, db: DbSession) -> SceneContextOut:
    with db.begin():
        link = _require_scene_entity_link(db, link_id)
        scene = _require_scene(db, link.scene_id)
        db.delete(link)
        context = _ensure_scene_context(db, scene)
        context.updated_at = utc_now_z()
        db.flush()
        return _scene_context_response(db, scene)


@router.post(
    "/api/scenes/{scene_id}/public-snippet-links",
    response_model=SceneContextOut,
    status_code=status.HTTP_201_CREATED,
)
def link_scene_public_snippet(scene_id: UUID, payload: ScenePublicSnippetLinkCreate, db: DbSession) -> SceneContextOut:
    with db.begin():
        scene = _require_scene(db, scene_id)
        snippet = _require_public_snippet(db, payload.public_snippet_id)
        if snippet.campaign_id != scene.campaign_id:
            raise api_error(400, "public_snippet_campaign_mismatch", "Public snippet does not belong to scene campaign")
        now = utc_now_z()
        existing = _scene_public_snippet_link(db, scene.id, snippet.id)
        if existing is None:
            db.add(
                ScenePublicSnippetLink(
                    id=_new_id(),
                    campaign_id=scene.campaign_id,
                    scene_id=scene.id,
                    public_snippet_id=snippet.id,
                    sort_order=payload.sort_order,
                    created_at=now,
                    updated_at=now,
                )
            )
        else:
            existing.sort_order = payload.sort_order
            existing.updated_at = now
        context = _ensure_scene_context(db, scene)
        context.updated_at = now
        db.flush()
        return _scene_context_response(db, scene)


@router.delete("/api/scene-public-snippet-links/{link_id}", response_model=SceneContextOut)
def unlink_scene_public_snippet(link_id: UUID, db: DbSession) -> SceneContextOut:
    with db.begin():
        link = _require_scene_public_snippet_link(db, link_id)
        scene = _require_scene(db, link.scene_id)
        context = _ensure_scene_context(db, scene)
        if context.staged_public_snippet_id == link.public_snippet_id:
            context.staged_public_snippet_id = None
        context.updated_at = utc_now_z()
        db.delete(link)
        db.flush()
        return _scene_context_response(db, scene)


@router.post("/api/scenes/{scene_id}/publish-staged-display", response_model=PlayerDisplayOut)
def publish_staged_scene_display(scene_id: UUID, request: Request, db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        scene = _require_scene(db, scene_id)
        context = _ensure_scene_context(db, scene)
        _publish_staged_scene_display(db, request.app.state.settings, scene, context)
    return _player_display_response(db)


@router.get("/api/runtime", response_model=RuntimeOut)
def get_runtime(db: DbSession) -> RuntimeOut:
    with db.begin():
        _runtime_row(db)
    return _runtime_response(db)


@router.post("/api/runtime/activate-campaign", response_model=RuntimeOut)
def activate_campaign(payload: ActivateCampaignIn, db: DbSession) -> RuntimeOut:
    with db.begin():
        campaign = _require_campaign(db, payload.campaign_id)
        runtime = _runtime_row(db)
        runtime.active_campaign_id = campaign.id

        if runtime.active_session_id is not None:
            active_session = db.get(CampaignSession, runtime.active_session_id)
            if active_session is None or active_session.campaign_id != campaign.id:
                runtime.active_session_id = None
                runtime.active_scene_id = None

        if runtime.active_scene_id is not None:
            active_scene = db.get(Scene, runtime.active_scene_id)
            if active_scene is None or active_scene.campaign_id != campaign.id:
                runtime.active_scene_id = None

        runtime.updated_at = utc_now_z()
    return _runtime_response(db)


@router.post("/api/runtime/activate-session", response_model=RuntimeOut)
def activate_session(payload: ActivateSessionIn, db: DbSession) -> RuntimeOut:
    with db.begin():
        session = _require_session(db, payload.session_id)
        runtime = _runtime_row(db)
        runtime.active_campaign_id = session.campaign_id
        runtime.active_session_id = session.id

        if runtime.active_scene_id is not None:
            active_scene = db.get(Scene, runtime.active_scene_id)
            if active_scene is None or active_scene.session_id != session.id:
                runtime.active_scene_id = None

        runtime.updated_at = utc_now_z()
    return _runtime_response(db)


@router.post("/api/runtime/activate-scene", response_model=RuntimeOut)
def activate_scene(payload: ActivateSceneIn, db: DbSession) -> RuntimeOut:
    with db.begin():
        scene = _require_scene(db, payload.scene_id)
        runtime = _runtime_row(db)
        runtime.active_campaign_id = scene.campaign_id
        runtime.active_session_id = scene.session_id
        runtime.active_scene_id = scene.id
        runtime.updated_at = utc_now_z()
    return _runtime_response(db)


@router.post("/api/runtime/clear", response_model=RuntimeOut)
def clear_runtime(db: DbSession) -> RuntimeOut:
    with db.begin():
        runtime = _runtime_row(db)
        runtime.active_campaign_id = None
        runtime.active_session_id = None
        runtime.active_scene_id = None
        runtime.updated_at = utc_now_z()
    return _runtime_response(db)


@router.get("/api/player-display", response_model=PlayerDisplayOut)
def get_player_display(db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        _player_display_row(db)
    return _player_display_response(db)


@router.post("/api/player-display/blackout", response_model=PlayerDisplayOut)
def blackout_player_display(db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        display = _player_display_row(db)
        display.mode = "blackout"
        display.title = None
        display.subtitle = None
        display.payload_json = "{}"
        display.revision += 1
        display.updated_at = utc_now_z()
    return _player_display_response(db)


@router.post("/api/player-display/intermission", response_model=PlayerDisplayOut)
def intermission_player_display(db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        display = _player_display_row(db)
        runtime = _runtime_response(db)
        display.mode = "intermission"
        display.active_campaign_id = runtime.active_campaign_id
        display.active_session_id = runtime.active_session_id
        display.active_scene_id = runtime.active_scene_id
        display.title = "Intermission"
        display.subtitle = runtime.active_session_title or runtime.active_campaign_name
        display.payload_json = "{}"
        display.revision += 1
        display.updated_at = utc_now_z()
    return _player_display_response(db)


@router.post("/api/player-display/show-scene-title", response_model=PlayerDisplayOut)
def show_scene_title_player_display(db: DbSession, payload: ShowSceneTitleIn | None = None) -> PlayerDisplayOut:
    with db.begin():
        scene_id = str(payload.scene_id) if payload and payload.scene_id else None
        if scene_id is None:
            runtime = db.get(AppRuntime, RUNTIME_ID)
            scene_id = runtime.active_scene_id if runtime else None
        if scene_id is None:
            raise api_error(400, "active_scene_required", "Active scene is required")
        scene = _require_scene(db, scene_id)
        display = _player_display_row(db)
        _apply_scene_title(display, db, scene)
    return _player_display_response(db)


@router.post("/api/player-display/show-image", response_model=PlayerDisplayOut)
def show_image_player_display(payload: ShowImageIn, db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        asset = _require_asset(db, payload.asset_id)
        display = _player_display_row(db)
        _apply_image_display(display, db, asset, payload)
    return _player_display_response(db)


@router.post("/api/player-display/show-map", response_model=PlayerDisplayOut)
def show_map_player_display(request: Request, db: DbSession, payload: ShowMapIn | None = None) -> PlayerDisplayOut:
    with db.begin():
        scene_map_id = str(payload.scene_map_id) if payload and payload.scene_map_id else None
        if scene_map_id is None:
            runtime = db.get(AppRuntime, RUNTIME_ID)
            scene_id = runtime.active_scene_id if runtime else None
            if scene_id is None:
                raise api_error(400, "active_scene_required", "Active scene is required")
            scene_map = db.scalars(
                select(SceneMap).where(SceneMap.scene_id == scene_id, SceneMap.is_active.is_(True))
            ).one_or_none()
            if scene_map is None:
                raise api_error(400, "active_scene_map_required", "Active scene map is required")
        else:
            scene_map = _require_scene_map(db, scene_map_id)
        campaign_map = _require_map(db, scene_map.map_id)
        asset = _require_asset(db, campaign_map.asset_id)
        _ensure_blob_exists(request.app.state.settings, asset)
        display = _player_display_row(db)
        _apply_map_display(display, db, request.app.state.settings, scene_map, payload.resume_terrain if payload else None)
    return _player_display_response(db)


@router.post("/api/player-display/show-snippet", response_model=PlayerDisplayOut)
def show_snippet_player_display(payload: ShowSnippetIn, db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        snippet = _require_public_snippet(db, payload.snippet_id)
        display = _player_display_row(db)
        _apply_text_display(display, db, snippet)
    return _player_display_response(db)


@router.post("/api/player-display/show-party", response_model=PlayerDisplayOut)
def show_party_player_display(payload: ShowPartyIn, db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        campaign_id = str(payload.campaign_id) if payload.campaign_id else None
        if campaign_id is None:
            runtime = _runtime_row(db)
            campaign_id = runtime.active_campaign_id
        if campaign_id is None:
            raise api_error(400, "active_campaign_required", "A campaign is required to show the party")
        display = _player_display_row(db)
        _apply_party_display(display, db, campaign_id)
    return _player_display_response(db)


@router.post("/api/player-display/show-initiative", response_model=PlayerDisplayOut)
def show_initiative_player_display(payload: ShowInitiativeIn, db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        encounter = _require_combat_encounter(db, payload.encounter_id)
        display = _player_display_row(db)
        _apply_initiative_display(display, db, encounter)
    return _player_display_response(db)


@router.get("/api/player-display/assets/{asset_id}/blob")
def get_player_display_asset_blob(asset_id: UUID, request: Request, db: DbSession) -> FileResponse:
    display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    payload = _parse_json_object(display.payload_json) if display else {}
    token_asset_ids: set[str] = set()
    party_asset_ids: set[str] = set()
    initiative_asset_ids: set[str] = set()
    if display is not None and display.mode == "map" and isinstance(payload.get("tokens"), list):
        for token_payload in payload["tokens"]:  # type: ignore[index]
            if isinstance(token_payload, dict) and isinstance(token_payload.get("asset_id"), str):
                token_asset_ids.add(str(token_payload["asset_id"]))
    if display is not None and display.mode == "party" and isinstance(payload.get("cards"), list):
        for card_payload in payload["cards"]:  # type: ignore[index]
            if isinstance(card_payload, dict) and isinstance(card_payload.get("portrait_asset_id"), str):
                party_asset_ids.add(str(card_payload["portrait_asset_id"]))
            if isinstance(card_payload, dict) and isinstance(card_payload.get("fields"), list):
                for field_payload in card_payload["fields"]:  # type: ignore[index]
                    if not isinstance(field_payload, dict):
                        continue
                    value_payload = field_payload.get("value")
                    if isinstance(value_payload, dict) and isinstance(value_payload.get("asset_id"), str):
                        party_asset_ids.add(str(value_payload["asset_id"]))
    if display is not None and display.mode == "initiative" and isinstance(payload.get("combatants"), list):
        for combatant_payload in payload["combatants"]:  # type: ignore[index]
            if isinstance(combatant_payload, dict) and isinstance(combatant_payload.get("portrait_asset_id"), str):
                initiative_asset_ids.add(str(combatant_payload["portrait_asset_id"]))
    is_active_map_or_image_asset = payload.get("asset_id") == str(asset_id)
    is_active_token_asset = str(asset_id) in token_asset_ids
    is_active_party_asset = str(asset_id) in party_asset_ids
    is_active_initiative_asset = str(asset_id) in initiative_asset_ids
    if display is None or display.mode not in {"image", "map", "party", "initiative"} or not (
        is_active_map_or_image_asset or is_active_token_asset or is_active_party_asset or is_active_initiative_asset
    ):
        raise api_error(404, "player_display_asset_not_active", "Player display asset not found")

    asset = db.get(Asset, str(asset_id))
    if (
        asset is None
        or asset.visibility != "public_displayable"
        or (display.mode == "image" and asset.kind not in IMAGE_ASSET_KINDS)
        or (display.mode == "map" and is_active_map_or_image_asset and asset.kind != "map_image")
        or (display.mode == "map" and is_active_token_asset and asset.kind not in IMAGE_ASSET_KINDS)
        or (display.mode == "party" and is_active_party_asset and asset.kind not in IMAGE_ASSET_KINDS)
        or (display.mode == "initiative" and is_active_initiative_asset and asset.kind not in IMAGE_ASSET_KINDS)
        or not asset.mime_type.startswith("image/")
    ):
        raise api_error(404, "player_display_asset_not_found", "Player display asset not found")

    try:
        path = resolve_asset_path(request.app.state.settings, asset.relative_path)
    except AssetImportError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    if not path.exists() or not path.is_file():
        raise api_error(404, "asset_blob_not_found", "Asset blob not found")
    return FileResponse(path, media_type=asset.mime_type)


@router.get("/api/player-display/fog/{fog_mask_id}/mask")
def get_player_display_fog_mask(fog_mask_id: UUID, request: Request, db: DbSession) -> FileResponse:
    display = db.get(PlayerDisplayRuntime, PLAYER_DISPLAY_ID)
    payload = _parse_json_object(display.payload_json) if display else {}
    fog_payload = payload.get("fog") if isinstance(payload.get("fog"), dict) else {}
    if (
        display is None
        or display.mode != "map"
        or not fog_payload.get("enabled")
        or fog_payload.get("mask_id") != str(fog_mask_id)
    ):
        raise api_error(404, "player_display_fog_not_active", "Player display fog mask not found")

    fog = _require_fog_mask(db, fog_mask_id)
    if not fog.enabled:
        raise api_error(404, "player_display_fog_not_found", "Player display fog mask not found")
    try:
        path = resolve_fog_path(request.app.state.settings, fog.relative_path)
    except FogStoreError as error:
        raise api_error(error.status_code, error.code, error.message) from error
    if not path.exists() or not path.is_file():
        raise api_error(404, "fog_mask_blob_not_found", "Fog mask blob not found")
    return FileResponse(path, media_type="image/png")


@router.post("/api/player-display/identify", response_model=PlayerDisplayOut)
def identify_player_display(db: DbSession) -> PlayerDisplayOut:
    with db.begin():
        display = _player_display_row(db)
        display.identify_revision += 1
        display.identify_until = to_utc_z(utc_now() + timedelta(seconds=3))
        display.updated_at = utc_now_z()
    return _player_display_response(db)


@router.get("/api/workspace/widgets", response_model=WorkspaceWidgetsOut)
def list_workspace_widgets(db: DbSession) -> WorkspaceWidgetsOut:
    return _workspace_response(db)


@router.patch("/api/workspace/widgets/{widget_id}", response_model=WorkspaceWidgetOut)
def patch_workspace_widget(
    widget_id: UUID,
    payload: WorkspaceWidgetPatch,
    db: DbSession,
) -> WorkspaceWidgetOut:
    with db.begin():
        widget = _require_workspace_widget(db, widget_id)
        data = payload.model_dump(exclude_unset=True)
        for key, value in data.items():
            setattr(widget, key, value)
        widget.updated_at = utc_now_z()
    return _widget_out(widget)


@router.post("/api/workspace/widgets/reset", response_model=WorkspaceWidgetsOut)
def reset_workspace_widgets(db: DbSession) -> WorkspaceWidgetsOut:
    now = utc_now_z()
    with db.begin():
        for default in DEFAULT_WORKSPACE_WIDGETS:
            widget = db.get(WorkspaceWidget, default.id)
            if widget is None:
                widget = WorkspaceWidget(
                    id=default.id,
                    scope_type="global",
                    scope_id=None,
                    kind=default.kind,
                    title=default.title,
                    x=default.x,
                    y=default.y,
                    width=default.width,
                    height=default.height,
                    z_index=default.z_index,
                    locked=False,
                    minimized=False,
                    config_json=json.dumps(default.config),
                    created_at=now,
                    updated_at=now,
                )
                db.add(widget)
                continue
            if widget.id in DEFAULT_WIDGET_IDS:
                widget.scope_type = "global"
                widget.scope_id = None
                widget.kind = default.kind
                widget.title = default.title
                widget.x = default.x
                widget.y = default.y
                widget.width = default.width
                widget.height = default.height
                widget.z_index = default.z_index
                widget.locked = False
                widget.minimized = False
                widget.config_json = json.dumps(default.config)
                widget.updated_at = now
    return _workspace_response(db)
