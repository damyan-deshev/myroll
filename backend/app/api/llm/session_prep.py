from __future__ import annotations

from .schemas import *
from .shared import *
from .provider import *
from .prep_draft import *

router = APIRouter()

class SessionPrepDraftOutputError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

def _session_prep_safe_error_message(code: str) -> str:
    messages = {
        "session_prep_invalid_json": "The provider did not return valid JSON.",
        "session_prep_schema_invalid": "The provider returned session prep blocks that did not match the required schema.",
        "session_prep_output_exceeds_block_cap": "The provider returned too many session prep blocks.",
        "session_prep_invalid_citation": "The provider cited merged packet items that are not valid for the block.",
        "provider_error": "The provider request failed.",
        "provider_timeout": "The provider request timed out.",
    }
    return messages.get(code, "Session prep draft generation failed safely.")

def _session_prep_block_content_hash(block: SessionPrepDraftBlock) -> str:
    return _prep_draft_semantic_hash(
        {
            "currentTitle": block.current_title,
            "currentBodyMarkdown": block.current_body_markdown,
            "blockType": block.block_type,
            "stance": block.stance,
            "mergedPacketItemIds": [str(item) for item in _json_load(block.merged_packet_item_ids_json, [])],
            "usedAuthorityLabels": [str(item) for item in _json_load(block.used_authority_labels_json, [])],
            "authorityNotes": [item for item in _json_load(block.authority_notes_json, []) if isinstance(item, dict)],
            "warnings": [item for item in _json_load(block.warnings_json, []) if isinstance(item, dict)],
            "editVersion": block.edit_version,
        }
    )

def _session_prep_generation_run_out(run: SessionPrepDraftGenerationRun | None, *, packet: PrepMergedContextPacket | None = None) -> SessionPrepDraftGenerationRunOut | None:
    if run is None:
        return None
    return SessionPrepDraftGenerationRunOut(
        id=run.id,
        merged_packet_id=run.merged_packet_id if run.merged_packet_id else (packet.id if packet else ""),
        llm_run_id=run.llm_run_id,
        provider_profile_id=run.provider_profile_id,
        merged_packet_hash=run.merged_packet_hash,
        provider_view_schema_version=run.provider_view_schema_version,
        provider_view_policy_version=run.provider_view_policy_version,
        provider_payload_hash=run.provider_payload_hash,
        rendered_prompt_hash=run.rendered_prompt_hash,
        prompt_version=run.prompt_version,
        schema_version=run.schema_version,
        provider_profile_hash=run.provider_profile_hash,
        provider_locality=run.provider_locality,
        generation_params=_json_load(run.generation_params_json, {}),
        status=run.status,
        safe_error_code=run.safe_error_code,
        safe_error_message=run.safe_error_message,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )

def _session_prep_packet_state(db: Session, packet_id: str) -> dict[str, object]:
    packet = db.get(PrepMergedContextPacket, packet_id)
    if packet is None:
        return {
            "packet_current_state": "deleted",
            "draft_based_on_stale_packet": True,
            "draft_based_on_discarded_packet": False,
            "draft_based_on_redacted_packet": False,
            "usable_for_future_save": False,
            "packet_stale_reasons": ["prep_merged_context_packet_deleted"],
        }
    derived = _prep_merged_packet_derived_state(db, packet)
    stale = bool(derived.get("stale"))
    discarded = packet.status == "discarded"
    redacted = bool(packet.redacted)
    return {
        "packet_current_state": packet.status,
        "draft_based_on_stale_packet": stale,
        "draft_based_on_discarded_packet": discarded,
        "draft_based_on_redacted_packet": redacted,
        "usable_for_future_save": bool(derived.get("usable_for_6b4")) and not discarded and not redacted,
        "packet_stale_reasons": [str(item) for item in derived.get("stale_reasons", [])],
    }

def _session_prep_block_out(block: SessionPrepDraftBlock) -> SessionPrepDraftBlockOut:
    return SessionPrepDraftBlockOut(
        id=block.id,
        draft_id=block.draft_id,
        block_order=block.block_order,
        block_type=block.block_type,
        stance=block.stance,
        generated_title=block.generated_title,
        generated_body_markdown=block.generated_body_markdown,
        current_title=block.current_title,
        current_body_markdown=block.current_body_markdown,
        merged_packet_item_ids=[str(item) for item in _json_load(block.merged_packet_item_ids_json, [])],
        used_authority_labels=[str(item) for item in _json_load(block.used_authority_labels_json, [])],
        authority_notes=[item for item in _json_load(block.authority_notes_json, []) if isinstance(item, dict)],
        source_refs=[item for item in _json_load(block.source_refs_json, []) if isinstance(item, dict)],
        warnings=[item for item in _json_load(block.warnings_json, []) if isinstance(item, dict)],
        raw_provider_fields=_json_load(block.raw_provider_fields_json, {}),
        status=block.status,
        edit_version=block.edit_version,
        current_content_hash=_session_prep_block_content_hash(block),
        redacted=block.redacted,
        redaction_reasons=[str(item) for item in _json_load(block.redaction_reasons_json, [])],
        edited_by=block.edited_by,
        edited_at=block.edited_at,
        dismissed_by=block.dismissed_by,
        dismissed_at=block.dismissed_at,
        audit_reason=block.audit_reason,
        created_at=block.created_at,
        updated_at=block.updated_at,
    )

def _session_prep_draft_usable_block_count(db: Session, draft_id: str) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(SessionPrepDraftBlock)
            .where(SessionPrepDraftBlock.draft_id == draft_id, SessionPrepDraftBlock.status != "dismissed", SessionPrepDraftBlock.redacted == False)  # noqa: E712
        )
        or 0
    )

def _session_prep_packet_out(db: Session, draft: SessionPrepDraftPacket, *, include_blocks: bool = True) -> SessionPrepDraftPacketOut:
    blocks: list[SessionPrepDraftBlock] = []
    if include_blocks:
        blocks = list(
            db.scalars(
                select(SessionPrepDraftBlock)
                .where(SessionPrepDraftBlock.draft_id == draft.id)
                .order_by(SessionPrepDraftBlock.block_order, SessionPrepDraftBlock.id)
            )
        )
    state = _session_prep_packet_state(db, draft.merged_packet_id)
    usable_block_count = _session_prep_draft_usable_block_count(db, draft.id)
    return SessionPrepDraftPacketOut(
        id=draft.id,
        campaign_id=draft.campaign_id,
        source_id=draft.source_id,
        session_id=draft.session_id,
        scene_id=draft.scene_id,
        merged_packet_id=draft.merged_packet_id,
        generation_run_id=draft.generation_run_id,
        llm_run_id=draft.llm_run_id,
        provider_profile_id=draft.provider_profile_id,
        merged_packet_hash=draft.merged_packet_hash,
        provider_profile_hash=draft.provider_profile_hash,
        provider_payload_hash=draft.provider_payload_hash,
        rendered_prompt_hash=draft.rendered_prompt_hash,
        prompt_version=draft.prompt_version,
        schema_version=draft.schema_version,
        status=draft.status,
        normalization_warnings=[item for item in _json_load(draft.normalization_warnings_json, []) if isinstance(item, dict)],
        redacted=draft.redacted,
        redaction_reasons=[str(item) for item in _json_load(draft.redaction_reasons_json, [])],
        packet_current_state=str(state["packet_current_state"]),
        draft_based_on_stale_packet=bool(state["draft_based_on_stale_packet"]),
        draft_based_on_discarded_packet=bool(state["draft_based_on_discarded_packet"]),
        draft_based_on_redacted_packet=bool(state["draft_based_on_redacted_packet"]),
        usable_for_future_save=bool(state["usable_for_future_save"]) and draft.status == "draft" and not draft.redacted and usable_block_count > 0,
        packet_stale_reasons=[str(item) for item in state["packet_stale_reasons"]],
        usable_block_count=usable_block_count,
        blocks=[_session_prep_block_out(block) for block in blocks],
        created_by=draft.created_by,
        updated_by=draft.updated_by,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )

def _merged_packet_item_ids(packet: PrepMergedContextPacket) -> set[str]:
    payload = _prep_json_load_object(packet.packet_json)
    buckets = payload.get("buckets") if isinstance(payload.get("buckets"), dict) else {}
    ids: set[str] = set()
    for raw_items in buckets.values():
        if not isinstance(raw_items, list):
            continue
        for item in raw_items:
            if isinstance(item, dict) and item.get("merged_packet_item_id"):
                ids.add(str(item["merged_packet_item_id"]))
    return ids

def _session_prep_source_refs_redacted(source_refs: list[dict[str, object]]) -> bool:
    for ref in source_refs:
        if bool(ref.get("redacted")) or str(ref.get("status") or "").lower() in {"redacted", "deleted", "missing"}:
            return True
        if any(str(value).lower() in {"redacted", "deleted", "missing"} for value in ref.values() if isinstance(value, str)):
            return True
    return False

def _ensure_saved_session_prep_refs(block: SessionPrepDraftBlock, packet: PrepMergedContextPacket) -> tuple[list[str], list[str], list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    merged_item_ids = [str(item) for item in _json_load(block.merged_packet_item_ids_json, []) if str(item)]
    authority_labels = [str(item) for item in _json_load(block.used_authority_labels_json, []) if str(item)]
    authority_notes = [item for item in _json_load(block.authority_notes_json, []) if isinstance(item, dict)]
    source_refs = [item for item in _json_load(block.source_refs_json, []) if isinstance(item, dict)]
    warnings = [item for item in _json_load(block.warnings_json, []) if isinstance(item, dict)]
    if not merged_item_ids or not source_refs:
        raise api_error(409, "saved_session_prep_invalid_provenance", "Saved session prep requires intact draft block provenance")
    available_ids = _merged_packet_item_ids(packet)
    if any(item_id not in available_ids for item_id in merged_item_ids):
        raise api_error(409, "saved_session_prep_invalid_citation", "Saved session prep requires current merged packet item citations")
    if _session_prep_source_refs_redacted(source_refs):
        raise api_error(409, "saved_session_prep_redacted_provenance", "Saved session prep cannot use redacted or missing provenance")
    return merged_item_ids, authority_labels, authority_notes, source_refs, warnings

def _saved_session_prep_lineage(db: Session, saved: SavedSessionPrepBlock) -> SavedSessionPrepBlockLineageOut:
    warnings: list[str] = []
    invalid = False
    changed = False

    source = db.get(AdventureSource, saved.source_id)
    source_state = source.lifecycle_status if source is not None else "deleted"
    source_established = bool(source and source.lifecycle_status == "established")
    if not source_established:
        invalid = True
        warnings.append("source_not_established")

    packet = db.get(PrepMergedContextPacket, saved.merged_packet_id)
    if packet is None:
        merged_packet_state = "deleted"
        invalid = True
        warnings.append("prep_merged_context_packet_deleted")
    else:
        derived = _prep_merged_packet_derived_state(db, packet)
        if packet.status == "discarded":
            merged_packet_state = "discarded"
            invalid = True
            warnings.append("prep_merged_context_packet_discarded")
        elif bool(packet.redacted):
            merged_packet_state = "redacted"
            invalid = True
            warnings.append("prep_merged_context_packet_redacted")
        elif bool(derived.get("stale")):
            merged_packet_state = "stale"
            invalid = True
            warnings.extend(str(item) for item in derived.get("stale_reasons", []))
        else:
            merged_packet_state = packet.status

    draft = db.get(SessionPrepDraftPacket, saved.draft_id)
    draft_status = draft.status if draft is not None else "deleted"
    if draft is None:
        invalid = True
        warnings.append("session_prep_draft_deleted")
    elif draft.status == "discarded":
        changed = True
        warnings.append("session_prep_draft_discarded_after_save")
    elif bool(draft.redacted):
        invalid = True
        warnings.append("session_prep_draft_redacted")

    block = db.get(SessionPrepDraftBlock, saved.draft_block_id)
    block_status = block.status if block is not None else "deleted"
    current_edit_version: int | None = None
    current_hash: str | None = None
    if block is None:
        invalid = True
        warnings.append("session_prep_draft_block_deleted")
    else:
        current_edit_version = block.edit_version
        current_hash = _session_prep_block_content_hash(block)
        if block.status == "dismissed":
            changed = True
            warnings.append("session_prep_draft_block_dismissed_after_save")
        if bool(block.redacted):
            invalid = True
            warnings.append("session_prep_draft_block_redacted")
        if block.edit_version != saved.draft_block_edit_version or current_hash != saved.draft_block_content_hash:
            changed = True
            warnings.append("session_prep_draft_block_changed_after_save")

    source_refs = [item for item in _json_load(saved.source_refs_json, []) if isinstance(item, dict)]
    if not source_refs or _session_prep_source_refs_redacted(source_refs):
        invalid = True
        warnings.append("saved_session_prep_redacted_or_missing_provenance")
    if bool(saved.redacted):
        invalid = True
        warnings.append("saved_session_prep_redacted")
    if saved.status == "archived":
        warnings.append("saved_session_prep_archived")

    deduped = list(dict.fromkeys(warnings))
    return SavedSessionPrepBlockLineageOut(
        source_state=source_state,
        merged_packet_state=merged_packet_state,
        draft_status=draft_status,
        draft_block_status=block_status,
        draft_block_current_edit_version=current_edit_version,
        draft_block_current_content_hash=current_hash,
        source_established=source_established,
        lineage_changed_after_save=changed,
        lineage_redacted_or_invalid=invalid,
        usable_as_saved_prep=saved.status == "active" and not invalid and not saved.redacted,
        warnings=deduped,
    )

def _saved_session_prep_block_out(db: Session, saved: SavedSessionPrepBlock) -> SavedSessionPrepBlockOut:
    return SavedSessionPrepBlockOut(
        id=saved.id,
        campaign_id=saved.campaign_id,
        source_id=saved.source_id,
        session_id=saved.session_id,
        scene_id=saved.scene_id,
        merged_packet_id=saved.merged_packet_id,
        merged_packet_hash=saved.merged_packet_hash,
        draft_id=saved.draft_id,
        generation_run_id=saved.generation_run_id,
        draft_block_id=saved.draft_block_id,
        draft_block_edit_version=saved.draft_block_edit_version,
        draft_block_content_hash=saved.draft_block_content_hash,
        saved_title=saved.saved_title,
        saved_body_markdown=saved.saved_body_markdown,
        saved_session_prep_type=saved.saved_session_prep_type,
        original_block_type=saved.original_block_type,
        original_stance=saved.original_stance,
        merged_packet_item_ids=[str(item) for item in _json_load(saved.merged_packet_item_ids_json, [])],
        used_authority_labels=[str(item) for item in _json_load(saved.used_authority_labels_json, [])],
        authority_notes=[item for item in _json_load(saved.authority_notes_json, []) if isinstance(item, dict)],
        source_refs=[item for item in _json_load(saved.source_refs_json, []) if isinstance(item, dict)],
        warnings=[item for item in _json_load(saved.warnings_json, []) if isinstance(item, dict)],
        derived_flags=_json_load(saved.derived_flags_json, {}),
        status=saved.status,
        redacted=saved.redacted,
        redaction_reasons=[str(item) for item in _json_load(saved.redaction_reasons_json, [])],
        lineage=_saved_session_prep_lineage(db, saved),
        saved_by=saved.saved_by,
        saved_at=saved.saved_at,
        archived_by=saved.archived_by,
        archived_at=saved.archived_at,
        created_at=saved.created_at,
        updated_at=saved.updated_at,
    )

def _create_saved_session_prep_blocks(
    db: Session,
    *,
    draft: SessionPrepDraftPacket,
    selections: list[SavedSessionPrepBlockSelectionIn],
    actor: str,
) -> list[SavedSessionPrepBlock]:
    if draft.status == "discarded" or draft.redacted:
        raise api_error(409, "session_prep_draft_not_usable", "Discarded or redacted session prep drafts cannot be saved")
    source = _require_adventure_source(db, draft.source_id, draft.campaign_id)
    if source.lifecycle_status != "established":
        raise api_error(409, "adventure_source_not_established", "Saved session prep requires an established adventure source")
    packet = db.get(PrepMergedContextPacket, draft.merged_packet_id)
    if packet is None:
        raise api_error(409, "prep_merged_context_packet_missing", "Saved session prep requires the originating merged packet")
    packet_state = _prep_merged_packet_derived_state(db, packet)
    if packet.status == "discarded":
        raise api_error(409, "prep_merged_context_packet_discarded", "Discarded merged packets cannot be saved as session prep")
    if packet.redacted:
        raise api_error(409, "prep_merged_context_packet_redacted", "Redacted merged packets cannot be saved as session prep")
    if not bool(packet_state.get("usable_for_6b4")):
        raise api_error(409, "prep_merged_context_packet_not_usable", "Saved session prep requires current usable merged packet lineage", details={"stale_reasons": packet_state.get("stale_reasons", [])})

    selection_by_block_id: dict[str, SavedSessionPrepBlockSelectionIn] = {}
    for selection in selections:
        block_id = str(selection.block_id)
        if block_id in selection_by_block_id:
            raise api_error(400, "duplicate_saved_session_prep_block_selection", "Each session prep draft block can be selected only once")
        selection_by_block_id[block_id] = selection

    selected_blocks = list(
        db.scalars(
            select(SessionPrepDraftBlock)
            .where(SessionPrepDraftBlock.id.in_(list(selection_by_block_id)), SessionPrepDraftBlock.draft_id == draft.id)
            .order_by(SessionPrepDraftBlock.block_order, SessionPrepDraftBlock.id)
        )
    )
    if len(selected_blocks) != len(selection_by_block_id):
        raise api_error(404, "session_prep_draft_block_not_found", "One or more selected session prep draft blocks were not found")

    existing_rows = list(
        db.scalars(
            select(SavedSessionPrepBlock).where(
                SavedSessionPrepBlock.draft_block_id.in_(list(selection_by_block_id)),
            )
        )
    )
    existing_by_version = {
        (row.draft_block_id, row.draft_block_edit_version): row
        for row in existing_rows
    }
    active_by_block = {
        row.draft_block_id: row
        for row in existing_rows
        if row.status == "active"
    }

    saved_rows: list[SavedSessionPrepBlock] = []
    now = utc_now_z()
    for block in selected_blocks:
        selection = selection_by_block_id[block.id]
        existing_same = existing_by_version.get((block.id, selection.edit_version))
        if existing_same is not None:
            if existing_same.status == "active":
                saved_rows.append(existing_same)
                continue
            raise api_error(
                409,
                "saved_session_prep_version_archived_no_restore",
                "This exact saved version was archived and cannot be restored in v1. Edit the draft and save a newer version, or use the archived view.",
            )
        current_hash = _session_prep_block_content_hash(block)
        if block.status == "dismissed" or block.redacted:
            raise api_error(409, "session_prep_draft_block_not_usable", "Dismissed or redacted session prep draft blocks cannot be saved")
        if block.edit_version != selection.edit_version or current_hash != selection.content_hash:
            raise api_error(409, "session_prep_draft_block_version_conflict", "Session prep draft block changed before save")
        merged_item_ids, authority_labels, authority_notes, source_refs, warnings = _ensure_saved_session_prep_refs(block, packet)

        active_existing = active_by_block.get(block.id)
        if active_existing is not None and active_existing.draft_block_edit_version != block.edit_version:
            raise api_error(409, "session_prep_block_already_saved_different_version", "A different active saved session prep version already exists for this draft block")

        saved_session_prep_type = SAVED_SESSION_PREP_TYPE_BY_DRAFT_TYPE[block.block_type]
        derived_flags = {
            "gmOwnedSnapshot": True,
            "notCampaignTruth": True,
            "notMemory": True,
            "notEvidence": True,
            "notPlayerSafe": True,
            "notNote": True,
            "notProviderContext": True,
            "authorityLabels": authority_labels,
        }
        saved = SavedSessionPrepBlock(
            id=_new_id(),
            campaign_id=draft.campaign_id,
            source_id=draft.source_id,
            session_id=draft.session_id,
            scene_id=draft.scene_id,
            merged_packet_id=draft.merged_packet_id,
            merged_packet_hash=draft.merged_packet_hash,
            draft_id=draft.id,
            generation_run_id=draft.generation_run_id,
            draft_block_id=block.id,
            draft_block_edit_version=block.edit_version,
            draft_block_content_hash=current_hash,
            saved_title=block.current_title,
            saved_body_markdown=block.current_body_markdown,
            saved_session_prep_type=saved_session_prep_type,
            original_block_type=block.block_type,
            original_stance=block.stance,
            merged_packet_item_ids_json=_json_dump(merged_item_ids),
            used_authority_labels_json=_json_dump(authority_labels),
            authority_notes_json=_json_dump(authority_notes),
            source_refs_json=_json_dump(source_refs),
            warnings_json=_json_dump(warnings),
            derived_flags_json=_json_dump(derived_flags),
            status="active",
            redacted=False,
            redaction_reasons_json="[]",
            saved_by=actor,
            saved_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(saved)
        saved_rows.append(saved)
    db.flush()
    return saved_rows

def _latest_session_prep_draft_out(db: Session, packet: PrepMergedContextPacket) -> SessionPrepDraftLatestOut:
    latest_run = db.scalar(
        select(SessionPrepDraftGenerationRun)
        .where(SessionPrepDraftGenerationRun.merged_packet_id == packet.id)
        .order_by(
            SessionPrepDraftGenerationRun.updated_at.desc(),
            SessionPrepDraftGenerationRun.created_at.desc(),
            text("session_prep_draft_generation_runs.rowid DESC"),
            SessionPrepDraftGenerationRun.id.desc(),
        )
        .limit(1)
    )
    latest_any_draft = db.scalar(
        select(SessionPrepDraftPacket)
        .where(SessionPrepDraftPacket.merged_packet_id == packet.id, SessionPrepDraftPacket.status != "discarded")
        .order_by(SessionPrepDraftPacket.created_at.desc(), text("session_prep_draft_packets.rowid DESC"), SessionPrepDraftPacket.id.desc())
        .limit(1)
    )
    usable_draft: SessionPrepDraftPacket | None = None
    for draft in db.scalars(
        select(SessionPrepDraftPacket)
        .where(SessionPrepDraftPacket.merged_packet_id == packet.id, SessionPrepDraftPacket.status != "discarded", SessionPrepDraftPacket.redacted == False)  # noqa: E712
        .order_by(SessionPrepDraftPacket.created_at.desc(), text("session_prep_draft_packets.rowid DESC"), SessionPrepDraftPacket.id.desc())
    ):
        if _session_prep_draft_usable_block_count(db, draft.id) > 0:
            usable_draft = draft
            break
    state = _session_prep_packet_state(db, packet.id)
    latest_status = latest_run.status if latest_run is not None else "not_run"
    failed = latest_run if latest_run is not None and latest_run.status == "failed" else None
    preserved = bool(failed and usable_draft is not None)
    return SessionPrepDraftLatestOut(
        merged_packet_id=packet.id,
        draft_exists=latest_any_draft is not None,
        latest_generation_status=latest_status,
        latest_generation=_session_prep_generation_run_out(latest_run, packet=packet),
        latest_failed_run_id=failed.id if failed else None,
        latest_safe_error_code=failed.safe_error_code if failed else None,
        latest_safe_error_message=failed.safe_error_message if failed else None,
        latest_usable_draft_id=usable_draft.id if usable_draft else None,
        latest_usable_draft=_session_prep_packet_out(db, usable_draft, include_blocks=False) if usable_draft else None,
        previous_draft_preserved=preserved,
        usable_block_count=_session_prep_draft_usable_block_count(db, usable_draft.id) if usable_draft else 0,
        packet_current_state=str(state["packet_current_state"]),
        draft_based_on_stale_packet=bool(state["draft_based_on_stale_packet"]),
        draft_based_on_discarded_packet=bool(state["draft_based_on_discarded_packet"]),
        draft_based_on_redacted_packet=bool(state["draft_based_on_redacted_packet"]),
        usable_for_future_save=bool(state["usable_for_future_save"]),
        packet_stale_reasons=[str(item) for item in state["packet_stale_reasons"]],
        updated_at=utc_now_z(),
    )

def _truncate_session_provider_text(value: str) -> tuple[str, dict[str, object]]:
    text = str(value)
    cap = int(SESSION_PREP_PROVIDER_VIEW_CAPS["max_item_chars"])
    if len(text) <= cap:
        return text, {"truncated": False, "original_char_count": len(text), "included_char_count": len(text), "reason": None, "boundary_type": "none"}
    candidate = text[:cap]
    boundary_type = "char"
    for delimiter, label in (("\n\n", "paragraph"), ("\n", "line"), (". ", "sentence")):
        cut = candidate.rfind(delimiter)
        if cut >= max(100, int(cap * 0.55)):
            candidate = candidate[: cut + len(delimiter)].rstrip()
            boundary_type = label
            break
    return candidate.rstrip(), {
        "truncated": True,
        "original_char_count": len(text),
        "included_char_count": len(candidate.rstrip()),
        "reason": "provider_view_item_cap",
        "boundary_type": boundary_type,
    }

def _session_provider_view_from_merged_packet(packet: PrepMergedContextPacket) -> tuple[dict[str, object], dict[str, dict[str, object]], str]:
    packet_payload = _prep_json_load_object(packet.packet_json)
    safe_counts = _prep_json_load_object(packet.safe_diagnostic_counts_json)
    buckets = packet_payload.get("buckets") if isinstance(packet_payload.get("buckets"), dict) else {}
    provider_buckets: dict[str, list[dict[str, object]]] = {}
    packet_items: dict[str, dict[str, object]] = {}
    overflow_counts: dict[str, int] = {}
    allowed_lanes = [
        "scope_metadata",
        "saved_adventure_prep",
        "campaign_truth_memory",
        "reviewed_recaps",
        "played_evidence",
        "gm_private_notes",
        "planning_markers",
        "merge_diagnostics",
    ]
    for lane in allowed_lanes:
        raw_items = buckets.get(lane) if isinstance(buckets, dict) else []
        if not isinstance(raw_items, list):
            raw_items = []
        cap = int(SESSION_PREP_PROVIDER_VIEW_CAPS.get(lane, len(raw_items)))
        overflow_counts[lane] = max(0, len(raw_items) - cap)
        items: list[dict[str, object]] = []
        for raw_item in raw_items[:cap]:
            if not isinstance(raw_item, dict):
                continue
            payload = raw_item.get("payload") if isinstance(raw_item.get("payload"), dict) else {}
            payload_copy = dict(payload)
            for key, value in list(payload_copy.items()):
                if isinstance(value, str) and len(value) > int(SESSION_PREP_PROVIDER_VIEW_CAPS["max_item_chars"]):
                    payload_copy[key], truncation = _truncate_session_provider_text(value)
                    existing_truncation = raw_item.get("truncation") if isinstance(raw_item.get("truncation"), dict) else {}
                    raw_item_truncation = {**existing_truncation, "provider_view_truncation": truncation}
                    break
            else:
                raw_item_truncation = raw_item.get("truncation") if isinstance(raw_item.get("truncation"), dict) else {}
            item = {
                "merged_packet_item_id": raw_item.get("merged_packet_item_id"),
                "lane": raw_item.get("lane") or lane,
                "authority_label": raw_item.get("authority_label"),
                "content_class": raw_item.get("content_class"),
                "title": raw_item.get("title"),
                "source_refs": raw_item.get("source_refs") if isinstance(raw_item.get("source_refs"), list) else [],
                "inclusion_reason": raw_item.get("inclusion_reason"),
                "contains_raw_text": bool(raw_item.get("contains_raw_text")),
                "truncation": raw_item_truncation,
                "warnings": raw_item.get("warnings") if isinstance(raw_item.get("warnings"), list) else [],
                "payload": payload_copy,
            }
            item_id = str(item.get("merged_packet_item_id") or "")
            if item_id:
                packet_items[item_id] = item
                items.append(item)
        provider_buckets[lane] = items
    provider_view = {
        "schema_version": SESSION_PREP_PROVIDER_VIEW_SCHEMA_VERSION,
        "policy_version": SESSION_PREP_PROVIDER_VIEW_POLICY_VERSION,
        "merged_packet": {
            "id": packet.id,
            "packet_hash": packet.packet_hash,
            "scope_hash": packet.scope_hash,
            "selection_hash": packet.selection_hash,
            "schema_version": packet.schema_version,
            "policy_version": packet.policy_version,
            "caps_version": packet.caps_version,
            "scope_kind": packet.scope_kind,
            "session_id": packet.session_id,
            "scene_id": packet.scene_id,
        },
        "buckets": provider_buckets,
        "budget_summary": packet_payload.get("budget_summary") if isinstance(packet_payload.get("budget_summary"), dict) else {},
        "provenance_summary": packet_payload.get("provenance_summary") if isinstance(packet_payload.get("provenance_summary"), dict) else {},
        "provider_view_overflow_counts": overflow_counts,
        "safe_excluded_diagnostic_counts": safe_counts,
        "excluded_diagnostics_sent": False,
        "authority_rules": {
            "campaign_truth_memory": "established campaign truth",
            "played_evidence": "played evidence",
            "reviewed_recaps": "reviewed summary, not accepted memory",
            "saved_adventure_prep": "GM-private operational prep, not campaign truth",
            "planning_markers": "planning intent, not happened evidence",
            "gm_private_notes": "GM-private notes, not player-known",
            "merge_diagnostics": "unresolved review warnings, not resolutions",
            "scope_metadata": "operational scope, not evidence",
        },
    }
    return provider_view, packet_items, _prep_draft_semantic_hash(provider_view)

def _session_prep_prompt(provider_view: dict[str, object]) -> str:
    citation_ids_by_block_type: dict[str, list[str]] = {block_type: [] for block_type in SESSION_PREP_DRAFT_BLOCK_STANCES}
    item_ids: list[str] = []
    buckets = provider_view.get("buckets") if isinstance(provider_view.get("buckets"), dict) else {}
    for lane, raw_items in buckets.items():
        if not isinstance(raw_items, list):
            continue
        for item in raw_items:
            if not isinstance(item, dict) or not item.get("merged_packet_item_id"):
                continue
            item_id = str(item["merged_packet_item_id"])
            item_ids.append(item_id)
            lane_name = str(item.get("lane") or lane)
            content_class = str(item.get("content_class") or "")
            warnings = item.get("warnings") if isinstance(item.get("warnings"), list) else []
            warning_text = _json_dump(warnings)
            for block_type in ("scene_prep", "strong_start", "session_overview", "npc_or_faction_focus"):
                if lane_name != "scope_metadata":
                    citation_ids_by_block_type[block_type].append(item_id)
            for block_type in ("gm_question",):
                citation_ids_by_block_type[block_type].append(item_id)
            if lane_name in {"campaign_truth_memory", "played_evidence"}:
                citation_ids_by_block_type["canon_reminder"].append(item_id)
            if lane_name == "reviewed_recaps":
                citation_ids_by_block_type["recap_reminder"].append(item_id)
            if lane_name == "saved_adventure_prep":
                citation_ids_by_block_type["adventure_expectation"].append(item_id)
                if content_class in {"dependency_note", "foreshadowing_note"} or "dependency" in warning_text or "foreshadow" in warning_text:
                    citation_ids_by_block_type["dependency_warning"].append(item_id)
                if content_class == "review_warning" or "review_required" in warning_text:
                    citation_ids_by_block_type["conflict_or_review_warning"].append(item_id)
            if lane_name in {"planning_markers", "gm_private_notes"}:
                citation_ids_by_block_type["planning_option"].append(item_id)
            if lane_name == "merge_diagnostics":
                citation_ids_by_block_type["conflict_or_review_warning"].append(item_id)
    citation_ids_by_block_type = {key: sorted(dict.fromkeys(value)) for key, value in citation_ids_by_block_type.items()}
    return "\n".join(
        [
            "GM-PRIVATE SESSION PREP DRAFTING.",
            "Use only the exact merged packet provider view below. Do not retrieve or infer outside it.",
            "Preserve lane authority. The model drafts from labeled lanes; it must not flatten lanes.",
            "Only campaign_truth_memory and played_evidence may be written as established truth.",
            "Reviewed recaps are reviewed summaries, not accepted memory. Planning markers are intent, not happened evidence.",
            "Saved adventure prep is operational prep, not campaign truth. Scope metadata is operational scope, not evidence.",
            "Scope metadata may guide scope wording but must not be the only citation for any block except gm_question.",
            "Merge diagnostics are unresolved warnings. Do not propose resolutions, fixes, rewrites, or actions.",
            "Every block must cite one or more mergedPacketItemIds.",
            "Use the per-block-type allowed mergedPacketItemIds list below as the only citation permission list.",
            "VALID_MERGED_PACKET_ITEM_IDS is only a validation inventory, not permission to cite an id for every block type.",
            "If an id is not listed for that blockType, do not cite it; that block will be rejected.",
            "Do not cite scope_metadata item ids except in gm_question blocks.",
            "Return JSON only: {\"draftBlocks\":[...]}",
            "Normal blocks require blockType, stance, title, non-empty bodyMarkdown, mergedPacketItemIds.",
            "Do not emit a normal prose block with empty title or empty bodyMarkdown.",
            "conflict_or_review_warning requires blockType, stance, title, tensionSummary, whyReviewNeeded, gmQuestion, mergedPacketItemIds and must not include bodyMarkdown.",
            "Allowed blockType/stance pairs:",
            _json_dump(SESSION_PREP_DRAFT_BLOCK_STANCES),
            "Allowed mergedPacketItemIds by blockType. Do not emit a block type if its allowed list is empty:",
            _json_dump(citation_ids_by_block_type),
            "Caps: max 12 total; 4 scene_prep; 3 gm_question; 3 total warning blocks; 2 planning_option; 2 dependency_warning; 3 canon_reminder; 3 recap_reminder; 3 adventure_expectation.",
            "Do not include fields named canon_change, memory_evidence, progress_change, planning_marker_creation, prep_action, save_to_prep, publish, player_safe, public_safe, played_event_claim, proposed_resolution, resolution, suggestedAction, must_preserve, intent, or canon.",
            f"VALID_MERGED_PACKET_ITEM_IDS: {_json_dump(sorted(item_ids))}",
            "PROVIDER_VIEW:",
            _json_dump(provider_view),
        ]
    )

def _rendered_session_prep_prompt_hash(*, provider_payload_hash: str, generation_params: dict[str, object], prompt_text: str) -> str:
    return _prep_draft_semantic_hash(
        {
            "providerPayloadHash": provider_payload_hash,
            "promptTextHash": hashlib.sha256(prompt_text.encode("utf-8")).hexdigest(),
            "promptVersion": SESSION_PREP_DRAFT_PROMPT_VERSION,
            "schemaVersion": SESSION_PREP_DRAFT_SCHEMA_VERSION,
            "providerViewSchemaVersion": SESSION_PREP_PROVIDER_VIEW_SCHEMA_VERSION,
            "providerViewPolicyVersion": SESSION_PREP_PROVIDER_VIEW_POLICY_VERSION,
            "generationParams": generation_params,
        }
    )

def _has_forbidden_session_prep_field(value: object) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) in SESSION_PREP_DRAFT_FORBIDDEN_FIELDS:
                return True
            if _has_forbidden_session_prep_field(item):
                return True
    elif isinstance(value, list):
        return any(_has_forbidden_session_prep_field(item) for item in value)
    return False

def _authority_notes_for_labels(labels: list[str]) -> list[dict[str, object]]:
    notes_by_label = {
        "operational_scope": "Operational scope guides drafting but is not evidence.",
        "adventure_operational_prep": "Saved adventure prep is GM-owned operational prep, not campaign truth.",
        "campaign_truth": "Accepted memory may be treated as established campaign truth.",
        "reviewed_summary": "Reviewed recaps are summary context, not accepted memory.",
        "played_evidence": "Played evidence may be treated as table evidence.",
        "gm_private_note": "GM-private notes are private context, not player-known.",
        "planning_intent": "Planning markers are GM intent, not happened evidence.",
        "diagnostic_only": "Diagnostics are unresolved review warnings, not resolutions.",
    }
    return [{"authority_label": label, "note": notes_by_label.get(label, "Authority label must be preserved.")} for label in labels]

def _session_prep_block_warning_dict(code: str, item_id: str | None = None) -> dict[str, object]:
    out: dict[str, object] = {"code": code}
    if item_id:
        out["merged_packet_item_id"] = item_id
    return out

def _canonical_conflict_warning_body(raw_block: dict[str, object]) -> str:
    tension = str(raw_block.get("tensionSummary") or "").strip()
    why = str(raw_block.get("whyReviewNeeded") or "").strip()
    question = str(raw_block.get("gmQuestion") or "").strip()
    return f"**Tension:** {tension}\n\n**Why review is needed:** {why}\n\n**GM question:** {question}"

def _validate_session_prep_output(parsed: dict[str, object], *, packet_items: dict[str, dict[str, object]]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    if _has_forbidden_session_prep_field(parsed):
        raise SessionPrepDraftOutputError("session_prep_schema_invalid")
    raw_blocks = parsed.get("draftBlocks") or parsed.get("blocks")
    if not isinstance(raw_blocks, list) or not raw_blocks:
        raise SessionPrepDraftOutputError("session_prep_schema_invalid")
    if len(raw_blocks) > SESSION_PREP_DRAFT_BLOCK_CAPS["total"]:
        raise SessionPrepDraftOutputError("session_prep_output_exceeds_block_cap")
    counts: dict[str, int] = {}
    warning_block_count = 0
    normalized: list[dict[str, object]] = []
    output_warnings: list[dict[str, object]] = []
    for index, raw_block in enumerate(raw_blocks):
        if not isinstance(raw_block, dict) or _has_forbidden_session_prep_field(raw_block):
            raise SessionPrepDraftOutputError("session_prep_schema_invalid")
        block_type = str(raw_block.get("blockType") or raw_block.get("block_type") or "").strip()
        stance = str(raw_block.get("stance") or "").strip()
        if block_type not in SESSION_PREP_DRAFT_BLOCK_STANCES or stance != SESSION_PREP_DRAFT_BLOCK_STANCES[block_type]:
            raise SessionPrepDraftOutputError("session_prep_schema_invalid")
        counts[block_type] = counts.get(block_type, 0) + 1
        if block_type in SESSION_PREP_DRAFT_BLOCK_CAPS and counts[block_type] > SESSION_PREP_DRAFT_BLOCK_CAPS[block_type]:
            raise SessionPrepDraftOutputError("session_prep_output_exceeds_block_cap")
        if block_type in {"dependency_warning", "conflict_or_review_warning"}:
            warning_block_count += 1
            if warning_block_count > SESSION_PREP_DRAFT_BLOCK_CAPS["warning_blocks"]:
                raise SessionPrepDraftOutputError("session_prep_output_exceeds_block_cap")
        title = str(raw_block.get("title") or "").strip()
        if not title:
            raise SessionPrepDraftOutputError("session_prep_schema_invalid")
        if block_type == "conflict_or_review_warning":
            if str(raw_block.get("bodyMarkdown") or raw_block.get("body_markdown") or "").strip():
                raise SessionPrepDraftOutputError("session_prep_schema_invalid")
            if not str(raw_block.get("tensionSummary") or "").strip() or not str(raw_block.get("whyReviewNeeded") or "").strip() or not str(raw_block.get("gmQuestion") or "").strip():
                raise SessionPrepDraftOutputError("session_prep_schema_invalid")
            body = _canonical_conflict_warning_body(raw_block)
            raw_provider_fields = {
                "tensionSummary": str(raw_block.get("tensionSummary") or "").strip(),
                "whyReviewNeeded": str(raw_block.get("whyReviewNeeded") or "").strip(),
                "gmQuestion": str(raw_block.get("gmQuestion") or "").strip(),
            }
        else:
            body = str(raw_block.get("bodyMarkdown") or raw_block.get("body_markdown") or "").strip()
            if not body:
                raise SessionPrepDraftOutputError("session_prep_schema_invalid")
            raw_provider_fields = {}
        merged_item_ids = [str(item).strip() for item in (raw_block.get("mergedPacketItemIds") or raw_block.get("merged_packet_item_ids") or []) if str(item).strip()]
        if not merged_item_ids:
            raise SessionPrepDraftOutputError("session_prep_invalid_citation")
        lanes: list[str] = []
        labels: list[str] = []
        source_refs: list[dict[str, object]] = []
        block_warnings: list[dict[str, object]] = []
        for item_id in merged_item_ids:
            item = packet_items.get(item_id)
            if item is None:
                raise SessionPrepDraftOutputError("session_prep_invalid_citation")
            lane = str(item.get("lane") or "")
            label = str(item.get("authority_label") or "")
            content_class = str(item.get("content_class") or "")
            lanes.append(lane)
            labels.append(label)
            allowed = False
            warnings = item.get("warnings") if isinstance(item.get("warnings"), list) else []
            warning_text = _json_dump(warnings)
            if block_type == "canon_reminder":
                allowed = lane in {"campaign_truth_memory", "played_evidence"}
            elif block_type == "recap_reminder":
                allowed = lane == "reviewed_recaps"
            elif block_type == "adventure_expectation":
                allowed = lane == "saved_adventure_prep"
            elif block_type == "planning_option":
                allowed = lane in {"planning_markers", "gm_private_notes"}
            elif block_type == "dependency_warning":
                allowed = lane == "saved_adventure_prep" and (content_class in {"dependency_note", "foreshadowing_note"} or "dependency" in warning_text or "foreshadow" in warning_text)
            elif block_type == "conflict_or_review_warning":
                allowed = lane == "merge_diagnostics" or (lane == "saved_adventure_prep" and (content_class == "review_warning" or "review_required" in warning_text))
            elif block_type == "gm_question":
                allowed = True
            elif block_type in {"scene_prep", "strong_start", "session_overview", "npc_or_faction_focus"}:
                allowed = lane in {"scope_metadata", "saved_adventure_prep", "campaign_truth_memory", "reviewed_recaps", "played_evidence", "gm_private_notes", "planning_markers", "merge_diagnostics"}
            if not allowed:
                raise SessionPrepDraftOutputError("session_prep_invalid_citation")
            truncation = item.get("truncation") if isinstance(item.get("truncation"), dict) else {}
            if truncation.get("truncated") or isinstance(truncation.get("provider_view_truncation"), dict):
                block_warnings.append(_session_prep_block_warning_dict("cited_merged_packet_item_truncated", item_id))
            for raw_warning in warnings:
                code = str(raw_warning.get("code") if isinstance(raw_warning, dict) else raw_warning).strip()
                if code:
                    block_warnings.append(_session_prep_block_warning_dict(f"cited_merged_packet_item_warning:{code}", item_id))
            for ref in item.get("source_refs") if isinstance(item.get("source_refs"), list) else []:
                if isinstance(ref, dict):
                    source_refs.append(ref)
        if set(lanes) == {"scope_metadata"} and block_type != "gm_question":
            raise SessionPrepDraftOutputError("session_prep_invalid_citation")
        used_authority_labels = sorted(dict.fromkeys(labels))
        authority_notes = _authority_notes_for_labels(used_authority_labels)
        if len(set(used_authority_labels)) > 1:
            block_warnings.append({"code": "mixed_authority_lanes_preserve_labels"})
        if any(label not in {"campaign_truth", "played_evidence"} for label in used_authority_labels):
            block_warnings.append({"code": "contains_non_truth_authority_lane"})
        for raw_warning in raw_block.get("warnings") if isinstance(raw_block.get("warnings"), list) else []:
            if isinstance(raw_warning, dict):
                code = str(raw_warning.get("code") or "").strip()
                if code:
                    block_warnings.append({"code": code})
            elif str(raw_warning).strip():
                block_warnings.append({"code": str(raw_warning).strip()[:120]})
        normalized.append(
            {
                "block_order": index,
                "block_type": block_type,
                "stance": stance,
                "title": title[:240],
                "body_markdown": body[:24000],
                "merged_packet_item_ids": merged_item_ids,
                "used_authority_labels": used_authority_labels,
                "authority_notes": authority_notes,
                "source_refs": source_refs,
                "warnings": [item for item in _dedupe_warning_items(block_warnings) if isinstance(item, dict)],
                "raw_provider_fields": raw_provider_fields,
            }
        )
    return normalized, output_warnings

def _record_session_prep_draft_success(
    db: Session,
    *,
    packet: PrepMergedContextPacket,
    generation_run: SessionPrepDraftGenerationRun,
    run: LlmRun,
    provider_profile_id: str,
    provider_profile_hash: str,
    provider_payload_hash: str,
    rendered_prompt_hash: str,
    actor: str,
    blocks: list[dict[str, object]],
    warnings: list[dict[str, object]],
) -> SessionPrepDraftPacket:
    now = utc_now_z()
    draft = SessionPrepDraftPacket(
        id=_new_id(),
        campaign_id=packet.campaign_id,
        source_id=packet.source_id,
        session_id=packet.session_id,
        scene_id=packet.scene_id,
        merged_packet_id=packet.id,
        generation_run_id=generation_run.id,
        llm_run_id=run.id,
        provider_profile_id=provider_profile_id,
        merged_packet_hash=packet.packet_hash,
        provider_profile_hash=provider_profile_hash,
        provider_payload_hash=provider_payload_hash,
        rendered_prompt_hash=rendered_prompt_hash,
        prompt_version=SESSION_PREP_DRAFT_PROMPT_VERSION,
        schema_version=SESSION_PREP_DRAFT_SCHEMA_VERSION,
        status="draft",
        normalization_warnings_json=_json_dump(warnings),
        redacted=False,
        redaction_reasons_json="[]",
        created_by=actor,
        updated_by=actor,
        created_at=now,
        updated_at=now,
    )
    db.add(draft)
    db.flush()
    for block in blocks:
        title = sanitize_gm_private_markdown(str(block["title"]))
        body = sanitize_gm_private_markdown(str(block["body_markdown"]))
        db.add(
            SessionPrepDraftBlock(
                id=_new_id(),
                draft_id=draft.id,
                campaign_id=packet.campaign_id,
                source_id=packet.source_id,
                session_id=packet.session_id,
                scene_id=packet.scene_id,
                block_order=int(block["block_order"]),
                block_type=str(block["block_type"]),
                stance=str(block["stance"]),
                generated_title=title,
                generated_body_markdown=body,
                current_title=title,
                current_body_markdown=body,
                merged_packet_item_ids_json=_json_dump(block["merged_packet_item_ids"]),
                used_authority_labels_json=_json_dump(block["used_authority_labels"]),
                authority_notes_json=_json_dump(block["authority_notes"]),
                source_refs_json=_json_dump(block["source_refs"]),
                warnings_json=_json_dump(block["warnings"]),
                raw_provider_fields_json=_json_dump(block["raw_provider_fields"]),
                status="draft",
                edit_version=1,
                redacted=False,
                redaction_reasons_json="[]",
                created_at=now,
                updated_at=now,
            )
        )
    return draft

def _ensure_session_prep_confirmation(
    db: Session,
    *,
    campaign_id: str,
    source_id: str,
    provider_payload_hash: str,
    profile: LlmProviderProfile,
    provider_profile_hash: str,
    provider_locality: str,
    actor: str,
    confirmed: bool,
) -> None:
    existing = db.scalar(
        select(SessionPrepDraftProviderConfirmation).where(
            SessionPrepDraftProviderConfirmation.campaign_id == campaign_id,
            SessionPrepDraftProviderConfirmation.source_id == source_id,
            SessionPrepDraftProviderConfirmation.provider_payload_hash == provider_payload_hash,
            SessionPrepDraftProviderConfirmation.provider_profile_hash == provider_profile_hash,
            SessionPrepDraftProviderConfirmation.provider_locality == provider_locality,
            SessionPrepDraftProviderConfirmation.task_family == SESSION_PREP_DRAFT_TASK_FAMILY,
        )
    )
    if existing is not None:
        return
    if not confirmed:
        raise api_error(
            409,
            "session_prep_provider_confirmation_required",
            "Confirm sending GM-private merged prep context to this provider",
            details={
                "providerProfileId": profile.id,
                "providerLabel": profile.label,
                "modelId": profile.model_id,
                "providerLocality": provider_locality,
                "providerPayloadHash": provider_payload_hash,
                "taskFamily": SESSION_PREP_DRAFT_TASK_FAMILY,
                "disclosure": "This may include campaign truth, reviewed recaps, transcript projections, GM notes, planning intent, and saved adventure prep.",
            },
        )
    now = utc_now_z()
    db.add(
        SessionPrepDraftProviderConfirmation(
            id=_new_id(),
            campaign_id=campaign_id,
            source_id=source_id,
            provider_profile_id=profile.id,
            provider_payload_hash=provider_payload_hash,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            task_family=SESSION_PREP_DRAFT_TASK_FAMILY,
            confirmed_by=actor,
            confirmed_at=now,
            created_at=now,
        )
    )

def _require_merged_packet_for_session_prep(db: Session, campaign_id: UUID | str, packet_id: UUID | str) -> PrepMergedContextPacket:
    _require_campaign(db, campaign_id)
    packet = db.get(PrepMergedContextPacket, str(packet_id))
    if packet is None or packet.campaign_id != str(campaign_id):
        raise api_error(404, "prep_merged_context_packet_not_found", "Merged prep context packet not found")
    _require_adventure_source(db, packet.source_id, campaign_id)
    if packet.packet_kind != "prep_merged_context_preview":
        raise api_error(400, "invalid_prep_merged_context_packet_kind", "Session prep draft generation requires a merged prep context preview packet")
    derived = _prep_merged_packet_derived_state(db, packet)
    if packet.status == "discarded":
        raise api_error(409, "prep_merged_context_packet_discarded", "Discarded merged prep context packets cannot generate session prep drafts")
    if packet.redacted:
        raise api_error(409, "prep_merged_context_packet_redacted", "Redacted merged prep context packets cannot generate session prep drafts")
    if not bool(derived.get("usable_for_6b4")):
        raise api_error(409, "prep_merged_context_packet_not_usable", "Session prep draft generation requires a current usable merged prep context packet", details={"stale_reasons": derived.get("stale_reasons", [])})
    return packet

def _assert_session_prep_provider_conformant(profile: LlmProviderProfile, *, prompt: str) -> None:
    if profile.conformance_level not in {"level_2_json_validated", "level_3_tool_capable"}:
        raise api_error(412, "session_prep_provider_not_conformant", "Provider must pass structured JSON validation before Session Prep generation")
    capabilities = _json_load(profile.capabilities_json, {})
    if isinstance(capabilities, dict) and capabilities.get("streamingOnly"):
        raise api_error(412, "session_prep_provider_not_conformant", "Provider must support full-response validation for Session Prep generation")
    context_window = None
    if isinstance(capabilities, dict):
        for key in ("context_window_tokens", "max_context_tokens", "context_window"):
            raw = capabilities.get(key)
            if isinstance(raw, int) and raw > 0:
                context_window = raw
                break
    if context_window is not None and _rough_token_estimate(prompt) > int(context_window):
        raise api_error(412, "session_prep_provider_context_too_small", "Provider context window is too small for the session prep provider view")

@router.post(
    "/api/campaigns/{campaign_id}/prep-merged-context-packets/{packet_id}/session-prep-drafts/generate",
    response_model=SessionPrepDraftGenerateOut,
)
def generate_session_prep_draft_blocks(
    campaign_id: UUID,
    packet_id: UUID,
    payload: SessionPrepDraftGenerateIn,
    request: Request,
    response: Response,
    db: DbSession,
) -> SessionPrepDraftGenerateOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        packet = _require_merged_packet_for_session_prep(db, campaign_id, packet_id)
        profile = _session_provider(db, payload.provider_profile_id, campaign_id=campaign_id, session_id=packet.session_id, scene_id=packet.scene_id)
        provider_profile_hash = _provider_profile_hash(profile)
        provider_locality = _provider_locality(profile)
        if db.scalar(
            select(SessionPrepDraftGenerationRun.id).where(
                SessionPrepDraftGenerationRun.merged_packet_id == packet.id,
                SessionPrepDraftGenerationRun.provider_profile_hash == provider_profile_hash,
                SessionPrepDraftGenerationRun.schema_version == SESSION_PREP_DRAFT_SCHEMA_VERSION,
                SessionPrepDraftGenerationRun.status == "running",
            )
        ):
            raise api_error(409, "session_prep_generation_already_running", "Session prep draft generation is already running for this packet and provider")
        provider_view, packet_items, provider_payload_hash = _session_provider_view_from_merged_packet(packet)
        prompt = _session_prep_prompt(provider_view)
        _assert_session_prep_provider_conformant(profile, prompt=prompt)
        _ensure_session_prep_confirmation(
            db,
            campaign_id=packet.campaign_id,
            source_id=packet.source_id,
            provider_payload_hash=provider_payload_hash,
            profile=profile,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            actor=actor,
            confirmed=payload.confirm_provider_send,
        )
        request_payload = _chat_request(
            profile,
            [
                {"role": "system", "content": "Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            response_format=profile.conformance_level == "level_2_json_validated",
        )
        generation_params = generation_audit(profile, request_payload)["effective"]
        rendered_prompt_hash = _rendered_session_prep_prompt_hash(provider_payload_hash=provider_payload_hash, generation_params=generation_params, prompt_text=prompt)
        started = time.perf_counter()
        llm_run = _create_run(
            db,
            campaign_id=packet.campaign_id,
            session_id=packet.session_id,
            task_kind=SESSION_PREP_DRAFT_TASK,
            provider_profile_id=profile.id,
            provider_profile=profile,
            context_package_id=None,
            request_metadata={
                "providerLabel": profile.label,
                "modelId": profile.model_id,
                "campaignSensitive": True,
                "payloadClass": "gm_private_merged_session_prep_packet",
                "providerLocality": provider_locality,
                "adventureSourceId": packet.source_id,
                "prepMergedContextPacketId": packet.id,
                "mergedPacketHash": packet.packet_hash,
                "providerViewSchemaVersion": SESSION_PREP_PROVIDER_VIEW_SCHEMA_VERSION,
                "providerViewPolicyVersion": SESSION_PREP_PROVIDER_VIEW_POLICY_VERSION,
                "providerPayloadHash": provider_payload_hash,
                "renderedPromptHash": rendered_prompt_hash,
                "outputPolicy": dict(SESSION_PREP_DRAFT_OUTPUT_POLICY),
            },
            request_payload=request_payload,
            prompt_tokens_estimate=_rough_token_estimate(prompt),
        )
        generation_run = SessionPrepDraftGenerationRun(
            id=_new_id(),
            campaign_id=packet.campaign_id,
            source_id=packet.source_id,
            session_id=packet.session_id,
            scene_id=packet.scene_id,
            merged_packet_id=packet.id,
            llm_run_id=llm_run.id,
            provider_profile_id=profile.id,
            merged_packet_hash=packet.packet_hash,
            provider_view_schema_version=SESSION_PREP_PROVIDER_VIEW_SCHEMA_VERSION,
            provider_view_policy_version=SESSION_PREP_PROVIDER_VIEW_POLICY_VERSION,
            provider_payload_hash=provider_payload_hash,
            rendered_prompt_hash=rendered_prompt_hash,
            prompt_version=SESSION_PREP_DRAFT_PROMPT_VERSION,
            schema_version=SESSION_PREP_DRAFT_SCHEMA_VERSION,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            generation_params_json=_json_dump(generation_params),
            status="running",
            created_by=actor,
            updated_by=actor,
            created_at=utc_now_z(),
            updated_at=utc_now_z(),
        )
        db.add(generation_run)
        try:
            db.flush()
        except IntegrityError as error:
            raise api_error(409, "session_prep_generation_already_running", "Session prep draft generation is already running for this packet and provider") from error
    response_text: str | None = None
    try:
        response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=120.0)
        try:
            parsed = _parse_json_object(response_text)
        except Exception as error:  # noqa: BLE001
            raise SessionPrepDraftOutputError("session_prep_invalid_json") from error
        blocks, warnings = _validate_session_prep_output(parsed, packet_items=packet_items)
        with db.begin():
            packet = db.get(PrepMergedContextPacket, str(packet_id))
            if packet is None:
                raise SessionPrepDraftOutputError("session_prep_schema_invalid")
            generation_run = db.get(SessionPrepDraftGenerationRun, generation_run.id)
            llm_run = _require_run(db, llm_run.id)
            _finalize_run_success(
                db,
                llm_run,
                response_text=response_text,
                normalized_output={"draftBlocks": blocks, "warnings": warnings, "mergedPacketItemIds": sorted(packet_items)},
                duration_ms=int((time.perf_counter() - started) * 1000),
                metadata=provider_metadata
                | {
                    "campaignSensitive": True,
                    "providerLocality": provider_locality,
                    "providerPayloadHash": provider_payload_hash,
                    "renderedPromptHash": rendered_prompt_hash,
                },
            )
            if generation_run is None:
                raise SessionPrepDraftOutputError("session_prep_schema_invalid")
            generation_run.status = "succeeded"
            generation_run.safe_error_code = None
            generation_run.safe_error_message = None
            generation_run.updated_by = actor
            generation_run.updated_at = utc_now_z()
            _record_session_prep_draft_success(
                db,
                packet=packet,
                generation_run=generation_run,
                run=llm_run,
                provider_profile_id=profile.id,
                provider_profile_hash=provider_profile_hash,
                provider_payload_hash=provider_payload_hash,
                rendered_prompt_hash=rendered_prompt_hash,
                actor=actor,
                blocks=blocks,
                warnings=warnings,
            )
            db.flush()
        latest = _latest_session_prep_draft_out(db, packet)
        return SessionPrepDraftGenerateOut(
            **latest.model_dump(),
            provider_profile_id=profile.id,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            confirmation_required=False,
        )
    except Exception as error:  # noqa: BLE001
        code = error.code if isinstance(error, SessionPrepDraftOutputError) else (_exception_code(error) if getattr(error, "status_code", None) else "provider_error")
        safe_message = _session_prep_safe_error_message(str(code))
        if db.in_transaction():
            db.rollback()
        with db.begin():
            generation_run = db.get(SessionPrepDraftGenerationRun, generation_run.id)
            llm_run = db.get(LlmRun, llm_run.id)
            if llm_run is not None:
                _finalize_run_failed(
                    db,
                    llm_run,
                    code=str(code),
                    message=safe_message,
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    response_text=response_text,
                    parse_failure_reason=str(code),
                )
            if generation_run is not None:
                generation_run.status = "failed"
                generation_run.safe_error_code = str(code)
                generation_run.safe_error_message = safe_message
                generation_run.updated_by = actor
                generation_run.updated_at = utc_now_z()
        packet = db.get(PrepMergedContextPacket, str(packet_id))
        if packet is None:
            raise
        latest = _latest_session_prep_draft_out(db, packet)
        return SessionPrepDraftGenerateOut(
            **latest.model_dump(),
            provider_profile_id=profile.id,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            confirmation_required=False,
        )

@router.get(
    "/api/campaigns/{campaign_id}/prep-merged-context-packets/{packet_id}/session-prep-drafts/latest",
    response_model=SessionPrepDraftLatestOut,
)
def get_latest_session_prep_draft(
    campaign_id: UUID,
    packet_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
) -> SessionPrepDraftLatestOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    packet = db.get(PrepMergedContextPacket, str(packet_id))
    if packet is None or packet.campaign_id != str(campaign_id):
        raise api_error(404, "prep_merged_context_packet_not_found", "Merged prep context packet not found")
    return _latest_session_prep_draft_out(db, packet)

@router.get("/api/campaigns/{campaign_id}/session-prep-drafts/{draft_id}", response_model=SessionPrepDraftPacketOut)
def get_session_prep_draft(
    campaign_id: UUID,
    draft_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    include_discarded: bool = False,
) -> SessionPrepDraftPacketOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    draft = db.get(SessionPrepDraftPacket, str(draft_id))
    if draft is None or draft.campaign_id != str(campaign_id):
        raise api_error(404, "session_prep_draft_not_found", "Session prep draft not found")
    if draft.status == "discarded" and not include_discarded:
        raise api_error(404, "session_prep_draft_discarded", "Discarded session prep draft requires explicit detail access")
    return _session_prep_packet_out(db, draft, include_blocks=True)

@router.patch("/api/campaigns/{campaign_id}/session-prep-drafts/{draft_id}", response_model=SessionPrepDraftPacketOut)
def patch_session_prep_draft(
    campaign_id: UUID,
    draft_id: UUID,
    payload: SessionPrepDraftPacketPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> SessionPrepDraftPacketOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    if payload.status != "discarded":
        raise api_error(400, "invalid_session_prep_draft_status", "6B-4 only allows discarding whole session prep draft packets")
    with db.begin():
        _require_campaign(db, campaign_id)
        draft = db.get(SessionPrepDraftPacket, str(draft_id))
        if draft is None or draft.campaign_id != str(campaign_id):
            raise api_error(404, "session_prep_draft_not_found", "Session prep draft not found")
        draft.status = "discarded"
        draft.updated_by = actor
        draft.updated_at = utc_now_z()
    return _session_prep_packet_out(db, draft, include_blocks=True)

@router.patch("/api/campaigns/{campaign_id}/session-prep-draft-blocks/{block_id}", response_model=SessionPrepDraftBlockOut)
def patch_session_prep_draft_block(
    campaign_id: UUID,
    block_id: UUID,
    payload: SessionPrepDraftBlockPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> SessionPrepDraftBlockOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        _require_campaign(db, campaign_id)
        block = db.get(SessionPrepDraftBlock, str(block_id))
        if block is None or block.campaign_id != str(campaign_id):
            raise api_error(404, "session_prep_draft_block_not_found", "Session prep draft block not found")
        data = payload.model_dump(exclude_unset=True)
        now = utc_now_z()
        changed = False
        if "title" in data and data["title"] is not None:
            block.current_title = sanitize_gm_private_markdown(str(data["title"]))
            changed = True
        if "body_markdown" in data and data["body_markdown"] is not None:
            block.current_body_markdown = sanitize_gm_private_markdown(str(data["body_markdown"]))
            changed = True
        if changed:
            block.edit_version += 1
            block.edited_by = actor
            block.edited_at = now
        if "status" in data and data["status"] is not None:
            if data["status"] != "dismissed":
                raise api_error(400, "invalid_session_prep_draft_block_status", "6B-4 only allows dismissing session prep draft blocks")
            block.status = "dismissed"
            block.dismissed_by = actor
            block.dismissed_at = now
        if "audit_reason" in data and data["audit_reason"] is not None:
            block.audit_reason = safe_audit_reason(data["audit_reason"])
        block.updated_at = now
    return _session_prep_block_out(block)

@router.post(
    "/api/campaigns/{campaign_id}/session-prep-drafts/{draft_id}/saved-session-prep-blocks",
    response_model=SavedSessionPrepBlocksOut,
)
def save_session_prep_draft_blocks(
    campaign_id: UUID,
    draft_id: UUID,
    payload: SavedSessionPrepBlocksCreateIn,
    request: Request,
    response: Response,
    db: DbSession,
) -> SavedSessionPrepBlocksOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        with db.begin():
            _require_campaign(db, campaign_id)
            draft = db.get(SessionPrepDraftPacket, str(draft_id))
            if draft is None or draft.campaign_id != str(campaign_id):
                raise api_error(404, "session_prep_draft_not_found", "Session prep draft not found")
            saved_rows = _create_saved_session_prep_blocks(db, draft=draft, selections=payload.blocks, actor=actor)
    except IntegrityError as error:
        if db.in_transaction():
            db.rollback()
        try:
            with db.begin():
                _require_campaign(db, campaign_id)
                draft = db.get(SessionPrepDraftPacket, str(draft_id))
                if draft is None or draft.campaign_id != str(campaign_id):
                    raise api_error(404, "session_prep_draft_not_found", "Session prep draft not found")
                saved_rows = _create_saved_session_prep_blocks(db, draft=draft, selections=payload.blocks, actor=actor)
        except IntegrityError as retry_error:
            if db.in_transaction():
                db.rollback()
            raise api_error(409, "saved_session_prep_concurrent_save_conflict", "Saved session prep changed during save; refresh and try again") from retry_error
    return SavedSessionPrepBlocksOut(
        saved_session_prep_blocks=[_saved_session_prep_block_out(db, row) for row in saved_rows],
        updated_at=utc_now_z(),
    )

@router.get(
    "/api/campaigns/{campaign_id}/adventure-sources/{source_id}/saved-session-prep-blocks",
    response_model=SavedSessionPrepBlocksOut,
)
def list_saved_session_prep_blocks(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    include_archived: bool = False,
) -> SavedSessionPrepBlocksOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    source = _require_adventure_source(db, source_id, campaign_id)
    query = select(SavedSessionPrepBlock).where(
        SavedSessionPrepBlock.campaign_id == source.campaign_id,
        SavedSessionPrepBlock.source_id == source.id,
    )
    if not include_archived:
        query = query.where(SavedSessionPrepBlock.status == "active")
    rows = list(db.scalars(query.order_by(SavedSessionPrepBlock.created_at.desc(), SavedSessionPrepBlock.id.desc())))
    return SavedSessionPrepBlocksOut(
        saved_session_prep_blocks=[_saved_session_prep_block_out(db, row) for row in rows],
        updated_at=max((row.updated_at for row in rows), default=utc_now_z()),
    )

@router.get("/api/campaigns/{campaign_id}/saved-session-prep-blocks/{saved_block_id}", response_model=SavedSessionPrepBlockOut)
def get_saved_session_prep_block(
    campaign_id: UUID,
    saved_block_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
) -> SavedSessionPrepBlockOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    saved = db.get(SavedSessionPrepBlock, str(saved_block_id))
    if saved is None or saved.campaign_id != str(campaign_id):
        raise api_error(404, "saved_session_prep_block_not_found", "Saved session prep block not found")
    return _saved_session_prep_block_out(db, saved)

@router.patch("/api/campaigns/{campaign_id}/saved-session-prep-blocks/{saved_block_id}", response_model=SavedSessionPrepBlockOut)
def patch_saved_session_prep_block(
    campaign_id: UUID,
    saved_block_id: UUID,
    payload: SavedSessionPrepBlockPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> SavedSessionPrepBlockOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    if payload.status != "archived":
        raise api_error(400, "invalid_saved_session_prep_block_status", "6B-5 only allows archiving saved session prep blocks")
    with db.begin():
        _require_campaign(db, campaign_id)
        saved = db.get(SavedSessionPrepBlock, str(saved_block_id))
        if saved is None or saved.campaign_id != str(campaign_id):
            raise api_error(404, "saved_session_prep_block_not_found", "Saved session prep block not found")
        if saved.status != "archived":
            now = utc_now_z()
            saved.status = "archived"
            saved.archived_by = actor
            saved.archived_at = now
            saved.updated_at = now
    return _saved_session_prep_block_out(db, saved)

__all__ = [name for name in globals() if not name.startswith("__") and name != "router"]
