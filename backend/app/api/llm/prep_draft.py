from __future__ import annotations

from .schemas import *
from .shared import *
from .provider import *

router = APIRouter()

class PrepDraftOutputError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code

def _prep_draft_safe_error_message(code: str) -> str:
    messages = {
        "prep_draft_invalid_json": "The provider did not return valid JSON.",
        "prep_draft_schema_invalid": "The provider returned draft blocks that did not match the required schema.",
        "prep_draft_output_exceeds_block_cap": "The provider returned too many draft blocks.",
        "prep_draft_invalid_citation": "The provider cited packet items that are not valid for the block.",
        "provider_error": "The provider request failed.",
        "provider_timeout": "The provider request timed out.",
    }
    return messages.get(code, "Prep draft generation failed safely.")

def _prep_draft_semantic_hash(value: object) -> str:
    return hashlib.sha256(_json_dump(value).encode("utf-8")).hexdigest()

def _prep_draft_block_content_hash(block: PrepDraftBlock) -> str:
    return _prep_draft_semantic_hash(
        {
            "currentTitle": block.current_title,
            "currentBodyMarkdown": block.current_body_markdown,
            "blockType": block.block_type,
            "stance": block.stance,
            "packetItemIds": [str(item) for item in _json_load(block.packet_item_ids_json, [])],
            "warnings": [item for item in _json_load(block.warnings_json, []) if isinstance(item, dict)],
            "editVersion": block.edit_version,
        }
    )

def _prep_draft_generation_run_out(run: PrepDraftGenerationRun | None, *, packet: PrepContextPacket | None = None) -> PrepDraftGenerationRunOut | None:
    if run is None:
        return None
    return PrepDraftGenerationRunOut(
        id=run.id,
        packet_id=run.packet_id if run.packet_id else (packet.id if packet else ""),
        llm_run_id=run.llm_run_id,
        provider_profile_id=run.provider_profile_id,
        packet_hash=run.packet_hash,
        provider_view_schema_version=run.provider_view_schema_version,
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

def _prep_draft_packet_state(db: Session, packet_id: str) -> dict[str, object]:
    packet = db.get(PrepContextPacket, packet_id)
    if packet is None:
        return {
            "packet_current_state": "deleted",
            "draft_based_on_stale_packet": True,
            "draft_based_on_discarded_packet": False,
            "usable_for_future_save": False,
            "packet_stale_reasons": ["prep_context_packet_deleted"],
        }
    derived = _prep_packet_derived_state(db, packet)
    stale = bool(derived.get("stale"))
    discarded = packet.status == "discarded"
    return {
        "packet_current_state": packet.status,
        "draft_based_on_stale_packet": stale,
        "draft_based_on_discarded_packet": discarded,
        "usable_for_future_save": bool(derived.get("usable_for_6b1")),
        "packet_stale_reasons": [str(item) for item in derived.get("stale_reasons", [])],
    }

def _prep_draft_block_out(block: PrepDraftBlock) -> PrepDraftBlockOut:
    return PrepDraftBlockOut(
        id=block.id,
        draft_id=block.draft_id,
        block_order=block.block_order,
        block_type=block.block_type,
        stance=block.stance,
        generated_title=block.generated_title,
        generated_body_markdown=block.generated_body_markdown,
        current_title=block.current_title,
        current_body_markdown=block.current_body_markdown,
        packet_item_ids=[str(item) for item in _json_load(block.packet_item_ids_json, [])],
        source_refs=[item for item in _json_load(block.source_refs_json, []) if isinstance(item, dict)],
        warnings=[item for item in _json_load(block.warnings_json, []) if isinstance(item, dict)],
        status=block.status,
        edit_version=block.edit_version,
        current_content_hash=_prep_draft_block_content_hash(block),
        edited_by=block.edited_by,
        edited_at=block.edited_at,
        dismissed_by=block.dismissed_by,
        dismissed_at=block.dismissed_at,
        audit_reason=block.audit_reason,
        created_at=block.created_at,
        updated_at=block.updated_at,
    )

def _prep_draft_packet_out(db: Session, draft: PrepDraftPacket, *, include_blocks: bool = True) -> PrepDraftPacketOut:
    blocks: list[PrepDraftBlock] = []
    if include_blocks:
        blocks = list(
            db.scalars(
                select(PrepDraftBlock)
                .where(PrepDraftBlock.draft_id == draft.id)
                .order_by(PrepDraftBlock.block_order, PrepDraftBlock.id)
            )
        )
    state = _prep_draft_packet_state(db, draft.packet_id)
    return PrepDraftPacketOut(
        id=draft.id,
        campaign_id=draft.campaign_id,
        source_id=draft.source_id,
        packet_id=draft.packet_id,
        generation_run_id=draft.generation_run_id,
        llm_run_id=draft.llm_run_id,
        provider_profile_id=draft.provider_profile_id,
        packet_hash=draft.packet_hash,
        provider_profile_hash=draft.provider_profile_hash,
        provider_payload_hash=draft.provider_payload_hash,
        rendered_prompt_hash=draft.rendered_prompt_hash,
        prompt_version=draft.prompt_version,
        schema_version=draft.schema_version,
        status=draft.status,
        normalization_warnings=[item for item in _json_load(draft.normalization_warnings_json, []) if isinstance(item, dict)],
        packet_current_state=str(state["packet_current_state"]),
        draft_based_on_stale_packet=bool(state["draft_based_on_stale_packet"]),
        draft_based_on_discarded_packet=bool(state["draft_based_on_discarded_packet"]),
        usable_for_future_save=bool(state["usable_for_future_save"]),
        packet_stale_reasons=[str(item) for item in state["packet_stale_reasons"]],
        blocks=[_prep_draft_block_out(block) for block in blocks],
        created_by=draft.created_by,
        updated_by=draft.updated_by,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )

def _saved_prep_lineage(db: Session, saved: SavedPrepBlock) -> SavedPrepBlockLineageOut:
    warnings: list[str] = []
    source = db.get(AdventureSource, saved.source_id)
    source_state = source.lifecycle_status if source is not None else "deleted"
    source_established = bool(source and source.lifecycle_status == "established")
    if not source_established:
        warnings.append("source_not_established")

    packet = db.get(PrepContextPacket, saved.packet_id)
    if packet is None:
        packet_state = "deleted"
        warnings.append("prep_context_packet_deleted")
    else:
        packet_derived = _prep_packet_derived_state(db, packet)
        if packet.status == "discarded":
            packet_state = "discarded"
            warnings.append("prep_context_packet_discarded")
        elif bool(packet_derived.get("stale")):
            packet_state = "stale"
            warnings.extend(str(item) for item in packet_derived.get("stale_reasons", []))
        else:
            packet_state = packet.status

    draft = db.get(PrepDraftPacket, saved.draft_id)
    draft_status = draft.status if draft is not None else "deleted"
    if draft is None:
        warnings.append("prep_draft_deleted")
    elif draft.status == "discarded":
        warnings.append("prep_draft_discarded")

    block = db.get(PrepDraftBlock, saved.draft_block_id)
    block_status = block.status if block is not None else "deleted"
    current_edit_version: int | None = None
    current_hash: str | None = None
    if block is None:
        warnings.append("prep_draft_block_deleted")
    else:
        current_edit_version = block.edit_version
        current_hash = _prep_draft_block_content_hash(block)
        if block.status == "dismissed":
            warnings.append("prep_draft_block_dismissed")
        if block.edit_version != saved.draft_block_edit_version or current_hash != saved.draft_block_content_hash:
            warnings.append("prep_draft_block_changed_after_save")

    deduped = list(dict.fromkeys(warnings))
    return SavedPrepBlockLineageOut(
        source_state=source_state,
        packet_state=packet_state,
        draft_status=draft_status,
        draft_block_status=block_status,
        draft_block_current_edit_version=current_edit_version,
        draft_block_current_content_hash=current_hash,
        source_established=source_established,
        lineage_stale=bool(deduped),
        warnings=deduped,
    )

def _saved_prep_block_out(db: Session, saved: SavedPrepBlock) -> SavedPrepBlockOut:
    return SavedPrepBlockOut(
        id=saved.id,
        campaign_id=saved.campaign_id,
        source_id=saved.source_id,
        packet_id=saved.packet_id,
        packet_hash=saved.packet_hash,
        draft_id=saved.draft_id,
        draft_block_id=saved.draft_block_id,
        draft_block_edit_version=saved.draft_block_edit_version,
        draft_block_content_hash=saved.draft_block_content_hash,
        saved_title=saved.saved_title,
        saved_body_markdown=saved.saved_body_markdown,
        saved_prep_type=saved.saved_prep_type,
        original_block_type=saved.original_block_type,
        original_stance=saved.original_stance,
        packet_item_ids=[str(item) for item in _json_load(saved.packet_item_ids_json, [])],
        source_refs=[item for item in _json_load(saved.source_refs_json, []) if isinstance(item, dict)],
        warnings=[item for item in _json_load(saved.warnings_json, []) if isinstance(item, dict)],
        derived_flags=_json_load(saved.derived_flags_json, {}),
        status=saved.status,
        lineage=_saved_prep_lineage(db, saved),
        saved_by=saved.saved_by,
        saved_at=saved.saved_at,
        archived_by=saved.archived_by,
        archived_at=saved.archived_at,
        created_at=saved.created_at,
        updated_at=saved.updated_at,
    )

def _saved_prep_warning_items(block: PrepDraftBlock, saved_prep_type: str) -> list[dict[str, object]]:
    warnings = [item for item in _json_load(block.warnings_json, []) if isinstance(item, dict)]
    if block.block_type == "blocked_review_note":
        warnings.append({"code": "review_required_not_clean_prep"})
    if saved_prep_type in SAVED_PREP_WARNING_TYPES:
        warnings.append({"code": "saved_prep_not_clean_adventure_prep"})
    return [item for item in _dedupe_warning_items(warnings) if isinstance(item, dict)]

def _ensure_saved_prep_source_refs(block: PrepDraftBlock) -> tuple[list[str], list[dict[str, object]]]:
    packet_item_ids = [str(item) for item in _json_load(block.packet_item_ids_json, []) if str(item)]
    source_refs = [item for item in _json_load(block.source_refs_json, []) if isinstance(item, dict)]
    if not packet_item_ids or not source_refs:
        raise api_error(409, "saved_prep_invalid_provenance", "Saved prep requires intact draft block provenance")
    return packet_item_ids, source_refs

def _create_saved_prep_blocks(
    db: Session,
    *,
    draft: PrepDraftPacket,
    selections: list[SavedPrepBlockSelectionIn],
    actor: str,
) -> list[SavedPrepBlock]:
    if draft.status == "discarded":
        raise api_error(409, "prep_draft_discarded", "Discarded prep drafts cannot be saved")
    source = _require_adventure_source(db, draft.source_id, draft.campaign_id)
    if source.lifecycle_status != "established":
        raise api_error(409, "adventure_source_not_established", "Saved prep requires an established adventure source")
    packet = db.get(PrepContextPacket, draft.packet_id)
    if packet is None:
        raise api_error(409, "prep_context_packet_missing", "Saved prep requires the originating prep context packet")
    packet_state = _prep_packet_derived_state(db, packet)
    if packet.status == "discarded":
        raise api_error(409, "prep_context_packet_discarded", "Discarded prep context packets cannot be saved as prep")
    if not bool(packet_state.get("usable_for_6b1")):
        raise api_error(409, "prep_context_packet_not_usable", "Saved prep requires current usable packet lineage", details={"stale_reasons": packet_state.get("stale_reasons", [])})

    selection_by_block_id: dict[str, SavedPrepBlockSelectionIn] = {}
    for selection in selections:
        block_id = str(selection.block_id)
        if block_id in selection_by_block_id:
            raise api_error(400, "duplicate_saved_prep_block_selection", "Each draft block can be selected only once")
        selection_by_block_id[block_id] = selection

    selected_blocks = list(
        db.scalars(
            select(PrepDraftBlock)
            .where(PrepDraftBlock.id.in_(list(selection_by_block_id)), PrepDraftBlock.draft_id == draft.id)
            .order_by(PrepDraftBlock.block_order, PrepDraftBlock.id)
        )
    )
    if len(selected_blocks) != len(selection_by_block_id):
        raise api_error(404, "prep_draft_block_not_found", "One or more selected draft blocks were not found")

    existing_rows = list(
        db.scalars(
            select(SavedPrepBlock).where(
                SavedPrepBlock.draft_block_id.in_(list(selection_by_block_id)),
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

    saved_rows: list[SavedPrepBlock] = []
    now = utc_now_z()
    for block in selected_blocks:
        selection = selection_by_block_id[block.id]
        current_hash = _prep_draft_block_content_hash(block)
        if block.status == "dismissed":
            raise api_error(409, "prep_draft_block_dismissed", "Dismissed prep draft blocks cannot be saved")
        if block.edit_version != selection.edit_version or current_hash != selection.content_hash:
            raise api_error(409, "prep_draft_block_version_conflict", "Prep draft block changed before save")
        packet_item_ids, source_refs = _ensure_saved_prep_source_refs(block)

        active_existing = active_by_block.get(block.id)
        if active_existing is not None and active_existing.draft_block_edit_version != block.edit_version:
            raise api_error(409, "prep_block_already_saved_different_version", "A different active saved prep version already exists for this draft block")
        existing_same = existing_by_version.get((block.id, block.edit_version))
        if existing_same is not None:
            saved_rows.append(existing_same)
            continue

        saved_prep_type = SAVED_PREP_TYPE_BY_DRAFT_TYPE[block.block_type]
        warnings = _saved_prep_warning_items(block, saved_prep_type)
        derived_flags = {
            "gmOwnedSnapshot": True,
            "notCampaignTruth": True,
            "notEvidence": True,
            "notPlayerSafe": True,
            "cleanAdventurePrep": saved_prep_type == "adventure_note",
        }
        saved = SavedPrepBlock(
            id=_new_id(),
            campaign_id=draft.campaign_id,
            source_id=draft.source_id,
            packet_id=draft.packet_id,
            packet_hash=draft.packet_hash,
            draft_id=draft.id,
            draft_block_id=block.id,
            draft_block_edit_version=block.edit_version,
            draft_block_content_hash=current_hash,
            saved_title=block.current_title,
            saved_body_markdown=block.current_body_markdown,
            saved_prep_type=saved_prep_type,
            original_block_type=block.block_type,
            original_stance=block.stance,
            packet_item_ids_json=_json_dump(packet_item_ids),
            source_refs_json=_json_dump(source_refs),
            warnings_json=_json_dump(warnings),
            derived_flags_json=_json_dump(derived_flags),
            status="active",
            saved_by=actor,
            saved_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(saved)
        saved_rows.append(saved)
    db.flush()
    return saved_rows

def _latest_prep_draft_out(db: Session, packet: PrepContextPacket) -> PrepDraftLatestOut:
    latest_run = db.scalar(
        select(PrepDraftGenerationRun)
        .where(PrepDraftGenerationRun.packet_id == packet.id)
        .order_by(
            PrepDraftGenerationRun.updated_at.desc(),
            PrepDraftGenerationRun.created_at.desc(),
            text("prep_draft_generation_runs.rowid DESC"),
            PrepDraftGenerationRun.id.desc(),
        )
        .limit(1)
    )
    latest_draft = db.scalar(
        select(PrepDraftPacket)
        .where(PrepDraftPacket.packet_id == packet.id, PrepDraftPacket.status != "discarded")
        .order_by(PrepDraftPacket.created_at.desc(), text("prep_draft_packets.rowid DESC"), PrepDraftPacket.id.desc())
        .limit(1)
    )
    state = _prep_draft_packet_state(db, packet.id)
    latest_status = latest_run.status if latest_run is not None else "not_run"
    latest_safe_error_code = latest_run.safe_error_code if latest_run and latest_run.status == "failed" else None
    latest_safe_error_message = latest_run.safe_error_message if latest_run and latest_run.status == "failed" else None
    preserved = bool(latest_run and latest_run.status == "failed" and latest_draft is not None)
    return PrepDraftLatestOut(
        packet_id=packet.id,
        draft_exists=latest_draft is not None,
        latest_generation_status=latest_status,
        latest_generation=_prep_draft_generation_run_out(latest_run, packet=packet),
        latest_safe_error_code=latest_safe_error_code,
        latest_safe_error_message=latest_safe_error_message,
        latest_usable_draft_id=latest_draft.id if latest_draft else None,
        latest_usable_draft=_prep_draft_packet_out(db, latest_draft, include_blocks=False) if latest_draft else None,
        latest_rerun_failed_preserved_draft=preserved,
        packet_current_state=str(state["packet_current_state"]),
        draft_based_on_stale_packet=bool(state["draft_based_on_stale_packet"]),
        draft_based_on_discarded_packet=bool(state["draft_based_on_discarded_packet"]),
        usable_for_future_save=bool(state["usable_for_future_save"]),
        packet_stale_reasons=[str(item) for item in state["packet_stale_reasons"]],
        updated_at=utc_now_z(),
    )

def _provider_view_from_packet(packet: PrepContextPacket) -> tuple[dict[str, object], dict[str, dict[str, object]], str]:
    packet_payload = _prep_json_load_object(packet.packet_json)
    safe_counts = _prep_json_load_object(packet.safe_diagnostic_counts_json)
    buckets = packet_payload.get("buckets") if isinstance(packet_payload.get("buckets"), dict) else {}
    provider_buckets: dict[str, list[dict[str, object]]] = {}
    packet_items: dict[str, dict[str, object]] = {}
    for bucket_name in [
        "current_sections",
        "pinned_next_sections",
        "manually_relevant_sections",
        "review_required_sections",
        "progress_metadata",
        "jit_adventure_foresight",
    ]:
        raw_items = buckets.get(bucket_name) if isinstance(buckets, dict) else []
        items: list[dict[str, object]] = []
        if isinstance(raw_items, list):
            for raw_item in raw_items:
                if not isinstance(raw_item, dict):
                    continue
                item = {
                    "packet_item_id": raw_item.get("packet_item_id"),
                    "bucket": raw_item.get("bucket"),
                    "content_class": raw_item.get("content_class"),
                    "title": raw_item.get("title"),
                    "source_refs": raw_item.get("source_refs") if isinstance(raw_item.get("source_refs"), list) else [],
                    "inclusion_reason": raw_item.get("inclusion_reason"),
                    "eligibility_category": raw_item.get("eligibility_category"),
                    "contains_raw_text": bool(raw_item.get("contains_raw_text")),
                    "truncation": raw_item.get("truncation") if isinstance(raw_item.get("truncation"), dict) else {},
                    "warnings": raw_item.get("warnings") if isinstance(raw_item.get("warnings"), list) else [],
                    "payload": raw_item.get("payload") if isinstance(raw_item.get("payload"), dict) else {},
                }
                item_id = str(item.get("packet_item_id") or "")
                if item_id:
                    packet_items[item_id] = item
                    items.append(item)
        provider_buckets[bucket_name] = items
    provider_view = {
        "schema_version": PREP_DRAFT_PROVIDER_VIEW_SCHEMA_VERSION,
        "packet": {
            "id": packet.id,
            "packet_hash": packet.packet_hash,
            "eligibility_window_hash": packet.eligibility_window_hash,
            "schema_version": packet.schema_version,
            "policy_version": packet.policy_version,
            "caps_version": packet.caps_version,
        },
        "source": packet_payload.get("source") if isinstance(packet_payload.get("source"), dict) else {},
        "buckets": provider_buckets,
        "budget_summary": packet_payload.get("budget_summary") if isinstance(packet_payload.get("budget_summary"), dict) else {},
        "provenance_summary": packet_payload.get("provenance_summary") if isinstance(packet_payload.get("provenance_summary"), dict) else {},
        "safe_excluded_diagnostic_counts": safe_counts,
        "excluded_diagnostics_sent": False,
        "labels": {
            "scope": "GM-PRIVATE PREP DRAFTING",
            "adventureAsWritten": "Adventure-as-written expectation, not campaign truth.",
            "dependencyForesight": "JIT Adventure Foresight is advisory, not instruction.",
        },
    }
    return provider_view, packet_items, _prep_draft_semantic_hash(provider_view)

def _prep_draft_prompt(provider_view: dict[str, object]) -> str:
    item_ids: list[str] = []
    citation_ids_by_block_type: dict[str, list[str]] = {block_type: [] for block_type in PREP_DRAFT_BLOCK_STANCES}
    buckets = provider_view.get("buckets") if isinstance(provider_view.get("buckets"), dict) else {}
    for bucket_name, raw_items in buckets.items():
        if not isinstance(raw_items, list):
            continue
        for item in raw_items:
            if isinstance(item, dict) and item.get("packet_item_id"):
                item_id = str(item["packet_item_id"])
                item_ids.append(item_id)
                content_class = str(item.get("content_class") or "")
                bucket = str(item.get("bucket") or bucket_name or "")
                if content_class == "raw_adventure_text" and bucket in {"current_sections", "pinned_next_sections", "manually_relevant_sections"}:
                    citation_ids_by_block_type["adventure_as_written"].append(item_id)
                    citation_ids_by_block_type["speculative_prep"].append(item_id)
                if content_class == "blocked_review_required" and bucket == "review_required_sections":
                    citation_ids_by_block_type["blocked_review_note"].append(item_id)
                if content_class == "dependency_foresight" and bucket == "jit_adventure_foresight":
                    citation_ids_by_block_type["dependency_warning"].append(item_id)
                    citation_ids_by_block_type["foreshadowing_opportunity"].append(item_id)
                    citation_ids_by_block_type["speculative_prep"].append(item_id)
                if content_class == "progress_metadata":
                    citation_ids_by_block_type["speculative_prep"].append(item_id)
                citation_ids_by_block_type["gm_question"].append(item_id)
    citation_ids_by_block_type = {
        key: sorted(dict.fromkeys(value))
        for key, value in citation_ids_by_block_type.items()
    }
    return "\n".join(
        [
            "GM-PRIVATE PREP DRAFTING.",
            "Use only the exact provider view below. Do not retrieve, infer, or cite anything outside it.",
            "PACKET CONTENT IS NOT CAMPAIGN CANON UNLESS EXPLICITLY LABELED AS SUCH.",
            "ADVENTURE-AS-WRITTEN IS GUIDANCE, NOT CAMPAIGN TRUTH.",
            "PROGRESS METADATA IS GM OPERATIONAL POSITIONING, NOT PLAYED EVIDENCE.",
            "DEPENDENCY CARDS ARE ADVISORY FORESIGHT, NOT INSTRUCTIONS.",
            "Do not claim the party did, knows, cleared, found, killed, revealed, or learned anything.",
            "Every block must cite one or more valid packetItemIds.",
            "Return JSON only with this exact shape: {\"draftBlocks\":[{\"blockType\":\"...\",\"stance\":\"...\",\"title\":\"short GM-facing title\",\"bodyMarkdown\":\"markdown body\",\"packetItemIds\":[\"pci_...\"]}]}",
            "Do not use a content field. Use title and bodyMarkdown for every block.",
            "Allowed blockType/stance pairs:",
            _json_dump(PREP_DRAFT_BLOCK_STANCES),
            "Allowed packetItemIds by blockType. Do not emit a block type if its allowed list is empty:",
            _json_dump(citation_ids_by_block_type),
            "Citation rules are strict: adventure_as_written cites only raw adventure text; blocked_review_note cites only review-required items; dependency_warning and foreshadowing_opportunity cite only JIT Adventure Foresight dependency items; speculative_prep cites only raw adventure text, progress metadata, or dependency foresight; gm_question may cite any listed item.",
            "Do not turn raw adventure text into dependency_warning or foreshadowing_opportunity. If there are no JIT Adventure Foresight items, omit dependency_warning and foreshadowing_opportunity blocks.",
            "Caps: max 10 total, 3 dependency_warning, 2 foreshadowing_opportunity, 3 gm_question, 2 speculative_prep.",
            "Do not include fields named canon_change, progress_change, prep_action, memory_evidence, public_safe, must_preserve, intent, save_to_prep, publish, canon, or played_event_claim.",
            f"VALID_PACKET_ITEM_IDS: {_json_dump(sorted(item_ids))}",
            "PROVIDER_VIEW:",
            _json_dump(provider_view),
        ]
    )

def _rendered_prep_draft_prompt_hash(*, provider_payload_hash: str, generation_params: dict[str, object], prompt_text: str) -> str:
    return _prep_draft_semantic_hash(
        {
            "providerPayloadHash": provider_payload_hash,
            "promptTextHash": hashlib.sha256(prompt_text.encode("utf-8")).hexdigest(),
            "promptVersion": PREP_DRAFT_PROMPT_VERSION,
            "schemaVersion": PREP_DRAFT_SCHEMA_VERSION,
            "generationParams": generation_params,
        }
    )

def _has_forbidden_prep_draft_field(value: object) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) in PREP_DRAFT_FORBIDDEN_FIELDS:
                return True
            if _has_forbidden_prep_draft_field(item):
                return True
    elif isinstance(value, list):
        return any(_has_forbidden_prep_draft_field(item) for item in value)
    return False

def _item_warning_dict(code: str, item_id: str) -> dict[str, object]:
    return {"code": code, "packet_item_id": item_id}

def _validate_prep_draft_output(parsed: dict[str, object], *, packet_items: dict[str, dict[str, object]]) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    if _has_forbidden_prep_draft_field(parsed):
        raise PrepDraftOutputError("prep_draft_schema_invalid")
    raw_blocks = parsed.get("draftBlocks") or parsed.get("blocks")
    if not isinstance(raw_blocks, list):
        raise PrepDraftOutputError("prep_draft_schema_invalid")
    if not raw_blocks:
        raise PrepDraftOutputError("prep_draft_schema_invalid")
    if len(raw_blocks) > PREP_DRAFT_BLOCK_CAPS["total"]:
        raise PrepDraftOutputError("prep_draft_output_exceeds_block_cap")
    counts: dict[str, int] = {}
    normalized: list[dict[str, object]] = []
    output_warnings: list[dict[str, object]] = []
    for index, raw_block in enumerate(raw_blocks):
        if not isinstance(raw_block, dict):
            raise PrepDraftOutputError("prep_draft_schema_invalid")
        if _has_forbidden_prep_draft_field(raw_block):
            raise PrepDraftOutputError("prep_draft_schema_invalid")
        block_type = str(raw_block.get("blockType") or raw_block.get("block_type") or "").strip()
        stance = str(raw_block.get("stance") or "").strip()
        if block_type not in PREP_DRAFT_BLOCK_STANCES or stance != PREP_DRAFT_BLOCK_STANCES[block_type]:
            raise PrepDraftOutputError("prep_draft_schema_invalid")
        counts[block_type] = counts.get(block_type, 0) + 1
        if block_type in PREP_DRAFT_BLOCK_CAPS and counts[block_type] > PREP_DRAFT_BLOCK_CAPS[block_type]:
            raise PrepDraftOutputError("prep_draft_output_exceeds_block_cap")
        title = str(raw_block.get("title") or "").strip()
        body = str(raw_block.get("bodyMarkdown") or raw_block.get("body_markdown") or "").strip()
        if not title or not body:
            raise PrepDraftOutputError("prep_draft_schema_invalid")
        packet_item_ids = [str(item).strip() for item in (raw_block.get("packetItemIds") or raw_block.get("packet_item_ids") or []) if str(item).strip()]
        if not packet_item_ids:
            raise PrepDraftOutputError("prep_draft_invalid_citation")
        block_warnings: list[dict[str, object]] = []
        source_refs: list[dict[str, object]] = []
        has_progress_metadata = False
        for item_id in packet_item_ids:
            item = packet_items.get(item_id)
            if item is None:
                raise PrepDraftOutputError("prep_draft_invalid_citation")
            content_class = str(item.get("content_class") or "")
            bucket = str(item.get("bucket") or "")
            if content_class == "diagnostic_only" and block_type != "gm_question":
                raise PrepDraftOutputError("prep_draft_invalid_citation")
            allowed = False
            if block_type == "adventure_as_written":
                allowed = content_class == "raw_adventure_text" and bucket in {"current_sections", "pinned_next_sections", "manually_relevant_sections"}
            elif block_type == "blocked_review_note":
                allowed = content_class == "blocked_review_required" and bucket == "review_required_sections"
            elif block_type in {"dependency_warning", "foreshadowing_opportunity"}:
                allowed = content_class == "dependency_foresight" and bucket == "jit_adventure_foresight"
            elif block_type == "gm_question":
                allowed = True
            elif block_type == "speculative_prep":
                allowed = content_class in {"raw_adventure_text", "progress_metadata", "dependency_foresight"}
                has_progress_metadata = has_progress_metadata or content_class == "progress_metadata"
            if not allowed:
                raise PrepDraftOutputError("prep_draft_invalid_citation")
            truncation = item.get("truncation") if isinstance(item.get("truncation"), dict) else {}
            if truncation.get("truncated"):
                block_warnings.append(_item_warning_dict("cited_packet_item_truncated", item_id))
            for raw_warning in item.get("warnings") if isinstance(item.get("warnings"), list) else []:
                code = str(raw_warning.get("code") if isinstance(raw_warning, dict) else raw_warning).strip()
                if code:
                    block_warnings.append(_item_warning_dict(f"cited_packet_item_warning:{code}", item_id))
            for ref in item.get("source_refs") if isinstance(item.get("source_refs"), list) else []:
                if isinstance(ref, dict):
                    source_refs.append(ref)
        if block_type == "speculative_prep":
            block_warnings.append({"code": "speculative_prep_not_instruction"})
            if has_progress_metadata:
                block_warnings.append({"code": "based_on_gm_operational_progress_not_played_evidence", "message": "based on GM operational progress, not played evidence"})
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
                "body_markdown": body[:20000],
                "packet_item_ids": packet_item_ids,
                "source_refs": source_refs,
                "warnings": [item for item in _dedupe_warning_items(block_warnings) if isinstance(item, dict)],
            }
        )
    return normalized, output_warnings

def _record_prep_draft_success(
    db: Session,
    *,
    packet: PrepContextPacket,
    generation_run: PrepDraftGenerationRun,
    run: LlmRun,
    provider_profile_id: str,
    provider_profile_hash: str,
    provider_payload_hash: str,
    rendered_prompt_hash: str,
    actor: str,
    blocks: list[dict[str, object]],
    warnings: list[dict[str, object]],
) -> PrepDraftPacket:
    now = utc_now_z()
    draft = PrepDraftPacket(
        id=_new_id(),
        campaign_id=packet.campaign_id,
        source_id=packet.source_id,
        packet_id=packet.id,
        generation_run_id=generation_run.id,
        llm_run_id=run.id,
        provider_profile_id=provider_profile_id,
        packet_hash=packet.packet_hash,
        provider_profile_hash=provider_profile_hash,
        provider_payload_hash=provider_payload_hash,
        rendered_prompt_hash=rendered_prompt_hash,
        prompt_version=PREP_DRAFT_PROMPT_VERSION,
        schema_version=PREP_DRAFT_SCHEMA_VERSION,
        status="draft",
        normalization_warnings_json=_json_dump(warnings),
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
            PrepDraftBlock(
                id=_new_id(),
                draft_id=draft.id,
                campaign_id=packet.campaign_id,
                source_id=packet.source_id,
                block_order=int(block["block_order"]),
                block_type=str(block["block_type"]),
                stance=str(block["stance"]),
                generated_title=title,
                generated_body_markdown=body,
                current_title=title,
                current_body_markdown=body,
                packet_item_ids_json=_json_dump(block["packet_item_ids"]),
                source_refs_json=_json_dump(block["source_refs"]),
                warnings_json=_json_dump(block["warnings"]),
                status="draft",
                edit_version=1,
                created_at=now,
                updated_at=now,
            )
        )
    return draft

def _ensure_prep_draft_confirmation(
    db: Session,
    *,
    campaign_id: str,
    source_id: str,
    packet_hash: str,
    profile: LlmProviderProfile,
    provider_profile_hash: str,
    provider_locality: str,
    actor: str,
    confirmed: bool,
) -> None:
    existing = db.scalar(
        select(PrepDraftProviderConfirmation).where(
            PrepDraftProviderConfirmation.campaign_id == campaign_id,
            PrepDraftProviderConfirmation.source_id == source_id,
            PrepDraftProviderConfirmation.packet_hash == packet_hash,
            PrepDraftProviderConfirmation.provider_profile_hash == provider_profile_hash,
            PrepDraftProviderConfirmation.provider_locality == provider_locality,
            PrepDraftProviderConfirmation.task_family == PREP_DRAFT_TASK_FAMILY,
        )
    )
    if existing is not None:
        return
    if not confirmed:
        raise api_error(
            409,
            "prep_draft_provider_confirmation_required",
            "Confirm sending GM-private prep packet content to this provider",
            details={
                "providerProfileId": profile.id,
                "providerLabel": profile.label,
                "modelId": profile.model_id,
                "providerLocality": provider_locality,
                "packetHash": packet_hash,
                "taskFamily": PREP_DRAFT_TASK_FAMILY,
            },
        )
    now = utc_now_z()
    db.add(
        PrepDraftProviderConfirmation(
            id=_new_id(),
            campaign_id=campaign_id,
            source_id=source_id,
            provider_profile_id=profile.id,
            packet_hash=packet_hash,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            task_family=PREP_DRAFT_TASK_FAMILY,
            confirmed_by=actor,
            confirmed_at=now,
            created_at=now,
        )
    )

def _require_prep_context_packet_for_draft(db: Session, campaign_id: UUID | str, packet_id: UUID | str) -> PrepContextPacket:
    _require_campaign(db, campaign_id)
    packet = db.get(PrepContextPacket, str(packet_id))
    if packet is None or packet.campaign_id != str(campaign_id):
        raise api_error(404, "prep_context_packet_not_found", "Prep context packet not found")
    source = _require_adventure_source(db, packet.source_id, campaign_id)
    if packet.packet_kind != "prep_context_preview":
        raise api_error(400, "invalid_prep_context_packet_kind", "Prep draft generation requires a prep context preview packet")
    derived = _prep_packet_derived_state(db, packet)
    if packet.status == "discarded":
        raise api_error(409, "prep_context_packet_discarded", "Discarded prep context packets cannot generate prep drafts")
    if not bool(derived.get("usable_for_6b1")) or source.lifecycle_status != "established":
        raise api_error(409, "prep_context_packet_not_usable", "Prep draft generation requires a current usable prep context packet", details={"stale_reasons": derived.get("stale_reasons", [])})
    return packet

@router.post(
    "/api/campaigns/{campaign_id}/prep-context-packets/{packet_id}/prep-drafts/generate",
    response_model=PrepDraftGenerateOut,
)
def generate_prep_draft_blocks(
    campaign_id: UUID,
    packet_id: UUID,
    payload: PrepDraftGenerateIn,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepDraftGenerateOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        packet = _require_prep_context_packet_for_draft(db, campaign_id, packet_id)
        profile = _require_provider(db, payload.provider_profile_id)
        if profile.conformance_level not in STRUCTURED_CONFORMANCE:
            raise api_error(412, "provider_conformance_too_low", "Provider must pass structured JSON testing before Prep Draft generation")
        provider_profile_hash = _provider_profile_hash(profile)
        provider_locality = _provider_locality(profile)
        _ensure_prep_draft_confirmation(
            db,
            campaign_id=packet.campaign_id,
            source_id=packet.source_id,
            packet_hash=packet.packet_hash,
            profile=profile,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            actor=actor,
            confirmed=payload.confirm_provider_send,
        )
        if db.scalar(
            select(PrepDraftGenerationRun.id).where(
                PrepDraftGenerationRun.packet_id == packet.id,
                PrepDraftGenerationRun.provider_profile_hash == provider_profile_hash,
                PrepDraftGenerationRun.schema_version == PREP_DRAFT_SCHEMA_VERSION,
                PrepDraftGenerationRun.status == "running",
            )
        ):
            raise api_error(409, "prep_draft_generation_already_running", "Prep draft generation is already running for this packet and provider")
        provider_view, packet_items, provider_payload_hash = _provider_view_from_packet(packet)
        prompt = _prep_draft_prompt(provider_view)
        request_payload = _chat_request(
            profile,
            [
                {"role": "system", "content": "Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            response_format=profile.conformance_level == "level_2_json_validated",
        )
        generation_params = generation_audit(profile, request_payload)["effective"]
        rendered_prompt_hash = _rendered_prep_draft_prompt_hash(provider_payload_hash=provider_payload_hash, generation_params=generation_params, prompt_text=prompt)
        started = time.perf_counter()
        llm_run = _create_run(
            db,
            campaign_id=packet.campaign_id,
            session_id=None,
            task_kind=ADVENTURE_PREP_DRAFT_TASK,
            provider_profile_id=profile.id,
            provider_profile=profile,
            context_package_id=None,
            request_metadata={
                "providerLabel": profile.label,
                "modelId": profile.model_id,
                "adventureSensitive": True,
                "payloadClass": "gm_private_adventure_prep_packet",
                "providerLocality": provider_locality,
                "adventureSourceId": packet.source_id,
                "prepContextPacketId": packet.id,
                "packetHash": packet.packet_hash,
                "providerViewSchemaVersion": PREP_DRAFT_PROVIDER_VIEW_SCHEMA_VERSION,
                "providerPayloadHash": provider_payload_hash,
                "renderedPromptHash": rendered_prompt_hash,
                "outputPolicy": dict(PREP_DRAFT_OUTPUT_POLICY),
            },
            request_payload=request_payload,
            prompt_tokens_estimate=_rough_token_estimate(prompt),
        )
        generation_run = PrepDraftGenerationRun(
            id=_new_id(),
            campaign_id=packet.campaign_id,
            source_id=packet.source_id,
            packet_id=packet.id,
            llm_run_id=llm_run.id,
            provider_profile_id=profile.id,
            packet_hash=packet.packet_hash,
            provider_view_schema_version=PREP_DRAFT_PROVIDER_VIEW_SCHEMA_VERSION,
            provider_payload_hash=provider_payload_hash,
            rendered_prompt_hash=rendered_prompt_hash,
            prompt_version=PREP_DRAFT_PROMPT_VERSION,
            schema_version=PREP_DRAFT_SCHEMA_VERSION,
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
            raise api_error(409, "prep_draft_generation_already_running", "Prep draft generation is already running for this packet and provider") from error
    response_text: str | None = None
    try:
        response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=120.0)
        try:
            parsed = _parse_json_object(response_text)
        except Exception as error:  # noqa: BLE001
            raise PrepDraftOutputError("prep_draft_invalid_json") from error
        blocks, warnings = _validate_prep_draft_output(parsed, packet_items=packet_items)
        with db.begin():
            packet = db.get(PrepContextPacket, str(packet_id))
            if packet is None:
                raise PrepDraftOutputError("prep_draft_schema_invalid")
            generation_run = db.get(PrepDraftGenerationRun, generation_run.id)
            llm_run = _require_run(db, llm_run.id)
            _finalize_run_success(
                db,
                llm_run,
                response_text=response_text,
                normalized_output={"draftBlocks": blocks, "warnings": warnings, "packetItemIds": sorted(packet_items)},
                duration_ms=int((time.perf_counter() - started) * 1000),
                metadata=provider_metadata
                | {
                    "adventureSensitive": True,
                    "providerLocality": provider_locality,
                    "providerPayloadHash": provider_payload_hash,
                    "renderedPromptHash": rendered_prompt_hash,
                },
            )
            if generation_run is None:
                raise PrepDraftOutputError("prep_draft_schema_invalid")
            generation_run.status = "succeeded"
            generation_run.safe_error_code = None
            generation_run.safe_error_message = None
            generation_run.updated_by = actor
            generation_run.updated_at = utc_now_z()
            draft = _record_prep_draft_success(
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
        latest = _latest_prep_draft_out(db, packet)
        return PrepDraftGenerateOut(
            **latest.model_dump(),
            provider_profile_id=profile.id,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            confirmation_required=False,
        )
    except Exception as error:  # noqa: BLE001
        code = error.code if isinstance(error, PrepDraftOutputError) else (_exception_code(error) if getattr(error, "status_code", None) else "provider_error")
        safe_message = _prep_draft_safe_error_message(str(code))
        if db.in_transaction():
            db.rollback()
        with db.begin():
            generation_run = db.get(PrepDraftGenerationRun, generation_run.id)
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
        packet = db.get(PrepContextPacket, str(packet_id))
        if packet is None:
            raise
        latest = _latest_prep_draft_out(db, packet)
        return PrepDraftGenerateOut(
            **latest.model_dump(),
            provider_profile_id=profile.id,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            confirmation_required=False,
        )

@router.get(
    "/api/campaigns/{campaign_id}/prep-context-packets/{packet_id}/prep-drafts/latest",
    response_model=PrepDraftLatestOut,
)
def get_latest_prep_draft(
    campaign_id: UUID,
    packet_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepDraftLatestOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    packet = db.get(PrepContextPacket, str(packet_id))
    if packet is None or packet.campaign_id != str(campaign_id):
        raise api_error(404, "prep_context_packet_not_found", "Prep context packet not found")
    return _latest_prep_draft_out(db, packet)

@router.get("/api/campaigns/{campaign_id}/prep-drafts/{draft_id}", response_model=PrepDraftPacketOut)
def get_prep_draft(
    campaign_id: UUID,
    draft_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    include_discarded: bool = False,
) -> PrepDraftPacketOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    draft = db.get(PrepDraftPacket, str(draft_id))
    if draft is None or draft.campaign_id != str(campaign_id):
        raise api_error(404, "prep_draft_not_found", "Prep draft not found")
    if draft.status == "discarded" and not include_discarded:
        raise api_error(404, "prep_draft_discarded", "Discarded prep draft requires explicit detail access")
    return _prep_draft_packet_out(db, draft, include_blocks=True)

@router.patch("/api/campaigns/{campaign_id}/prep-drafts/{draft_id}", response_model=PrepDraftPacketOut)
def patch_prep_draft(
    campaign_id: UUID,
    draft_id: UUID,
    payload: PrepDraftPacketPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepDraftPacketOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    if payload.status != "discarded":
        raise api_error(400, "invalid_prep_draft_status", "6B-1 only allows discarding whole draft packets")
    with db.begin():
        _require_campaign(db, campaign_id)
        draft = db.get(PrepDraftPacket, str(draft_id))
        if draft is None or draft.campaign_id != str(campaign_id):
            raise api_error(404, "prep_draft_not_found", "Prep draft not found")
        draft.status = "discarded"
        draft.updated_by = actor
        draft.updated_at = utc_now_z()
    return _prep_draft_packet_out(db, draft, include_blocks=True)

@router.patch("/api/campaigns/{campaign_id}/prep-draft-blocks/{block_id}", response_model=PrepDraftBlockOut)
def patch_prep_draft_block(
    campaign_id: UUID,
    block_id: UUID,
    payload: PrepDraftBlockPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> PrepDraftBlockOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        _require_campaign(db, campaign_id)
        block = db.get(PrepDraftBlock, str(block_id))
        if block is None or block.campaign_id != str(campaign_id):
            raise api_error(404, "prep_draft_block_not_found", "Prep draft block not found")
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
                raise api_error(400, "invalid_prep_draft_block_status", "6B-1 only allows dismissing draft blocks")
            block.status = "dismissed"
            block.dismissed_by = actor
            block.dismissed_at = now
        if "audit_reason" in data and data["audit_reason"] is not None:
            block.audit_reason = safe_audit_reason(data["audit_reason"])
        block.updated_at = now
    return _prep_draft_block_out(block)

@router.post(
    "/api/campaigns/{campaign_id}/prep-drafts/{draft_id}/saved-prep-blocks",
    response_model=SavedPrepBlocksOut,
)
def save_prep_draft_blocks(
    campaign_id: UUID,
    draft_id: UUID,
    payload: SavedPrepBlocksCreateIn,
    request: Request,
    response: Response,
    db: DbSession,
) -> SavedPrepBlocksOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        with db.begin():
            _require_campaign(db, campaign_id)
            draft = db.get(PrepDraftPacket, str(draft_id))
            if draft is None or draft.campaign_id != str(campaign_id):
                raise api_error(404, "prep_draft_not_found", "Prep draft not found")
            saved_rows = _create_saved_prep_blocks(db, draft=draft, selections=payload.blocks, actor=actor)
    except IntegrityError:
        if db.in_transaction():
            db.rollback()
        with db.begin():
            _require_campaign(db, campaign_id)
            draft = db.get(PrepDraftPacket, str(draft_id))
            if draft is None or draft.campaign_id != str(campaign_id):
                raise api_error(404, "prep_draft_not_found", "Prep draft not found")
            saved_rows = _create_saved_prep_blocks(db, draft=draft, selections=payload.blocks, actor=actor)
    return SavedPrepBlocksOut(
        saved_prep_blocks=[_saved_prep_block_out(db, row) for row in saved_rows],
        updated_at=utc_now_z(),
    )

@router.get(
    "/api/campaigns/{campaign_id}/adventure-sources/{source_id}/saved-prep-blocks",
    response_model=SavedPrepBlocksOut,
)
def list_saved_prep_blocks(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
    include_archived: bool = False,
) -> SavedPrepBlocksOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    source = _require_adventure_source(db, source_id, campaign_id)
    query = select(SavedPrepBlock).where(
        SavedPrepBlock.campaign_id == source.campaign_id,
        SavedPrepBlock.source_id == source.id,
    )
    if not include_archived:
        query = query.where(SavedPrepBlock.status == "active")
    rows = list(db.scalars(query.order_by(SavedPrepBlock.created_at.desc(), SavedPrepBlock.id.desc())))
    return SavedPrepBlocksOut(
        saved_prep_blocks=[_saved_prep_block_out(db, row) for row in rows],
        updated_at=max((row.updated_at for row in rows), default=utc_now_z()),
    )

@router.get("/api/campaigns/{campaign_id}/saved-prep-blocks/{saved_block_id}", response_model=SavedPrepBlockOut)
def get_saved_prep_block(
    campaign_id: UUID,
    saved_block_id: UUID,
    request: Request,
    response: Response,
    db: DbSession,
) -> SavedPrepBlockOut:
    _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    _require_campaign(db, campaign_id)
    saved = db.get(SavedPrepBlock, str(saved_block_id))
    if saved is None or saved.campaign_id != str(campaign_id):
        raise api_error(404, "saved_prep_block_not_found", "Saved prep block not found")
    return _saved_prep_block_out(db, saved)

@router.patch("/api/campaigns/{campaign_id}/saved-prep-blocks/{saved_block_id}", response_model=SavedPrepBlockOut)
def patch_saved_prep_block(
    campaign_id: UUID,
    saved_block_id: UUID,
    payload: SavedPrepBlockPatch,
    request: Request,
    response: Response,
    db: DbSession,
) -> SavedPrepBlockOut:
    actor = _require_gm_request(request)
    response.headers["Cache-Control"] = "no-store"
    if payload.status != "archived":
        raise api_error(400, "invalid_saved_prep_block_status", "6B-2 only allows archiving saved prep blocks")
    with db.begin():
        _require_campaign(db, campaign_id)
        saved = db.get(SavedPrepBlock, str(saved_block_id))
        if saved is None or saved.campaign_id != str(campaign_id):
            raise api_error(404, "saved_prep_block_not_found", "Saved prep block not found")
        if saved.status != "archived":
            now = utc_now_z()
            saved.status = "archived"
            saved.archived_by = actor
            saved.archived_at = now
            saved.updated_at = now
    return _saved_prep_block_out(db, saved)

__all__ = [name for name in globals() if not name.startswith("__") and name != "router"]
