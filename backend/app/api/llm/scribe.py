from __future__ import annotations

from .schemas import *
from .shared import *
from .provider import *

router = APIRouter()

@router.get("/api/campaigns/{campaign_id}/scribe/transcript-events", response_model=TranscriptEventsOut)
def list_transcript_events(campaign_id: UUID, db: DbSession, session_id: UUID | None = None) -> TranscriptEventsOut:
    _require_campaign(db, campaign_id)
    if session_id is not None:
        session = _require_session(db, session_id)
        _validate_session_campaign(session, str(campaign_id))
    return _transcript_events_response(db, str(campaign_id), str(session_id) if session_id else None)

@router.post("/api/campaigns/{campaign_id}/scribe/transcript-events", response_model=TranscriptEventOut, status_code=status.HTTP_201_CREATED)
def create_transcript_event(campaign_id: UUID, payload: TranscriptEventCreate, db: DbSession) -> TranscriptEventOut:
    with db.begin():
        _require_campaign(db, campaign_id)
        session = _require_session(db, payload.session_id)
        _validate_session_campaign(session, str(campaign_id))
        scene_id = _validate_scene_campaign(db, payload.scene_id, str(campaign_id), session.id)
        event = _create_transcript_event(
            db,
            campaign_id=str(campaign_id),
            session_id=session.id,
            scene_id=scene_id,
            body=payload.body,
            event_type="live_dm_note",
            source=payload.source or "typed",
        )
        _mark_prep_merged_context_packets_stale_for_session(db, campaign_id=str(campaign_id), session_id=session.id)
    return _event_out(event)

@router.post("/api/scribe/transcript-events/{event_id}/correct", response_model=TranscriptEventOut, status_code=status.HTTP_201_CREATED)
def correct_transcript_event(event_id: UUID, payload: TranscriptCorrectionCreate, db: DbSession) -> TranscriptEventOut:
    with db.begin():
        original = db.get(SessionTranscriptEvent, str(event_id))
        if original is None:
            raise api_error(404, "transcript_event_not_found", "Transcript event not found")
        if original.corrects_event_id is not None:
            raise api_error(400, "cannot_correct_correction", "Create a correction for the original event")
        event = _create_transcript_event(
            db,
            campaign_id=original.campaign_id,
            session_id=original.session_id,
            scene_id=original.scene_id,
            body=payload.body,
            event_type="correction",
            source="gm_correction",
            corrects_event_id=original.id,
        )
        _mark_prep_merged_context_packets_stale_for_ref(db, ref_id=original.id)
        _mark_prep_merged_context_packets_stale_for_session(db, campaign_id=original.campaign_id, session_id=original.session_id)
    return _event_out(event)

def _run_recap_verification(
    db: Session,
    *,
    profile: LlmProviderProfile,
    package: LlmContextPackage,
    parent_run_id: str,
    bundle: dict[str, object],
    rejected_drafts: list[dict[str, object]],
    source_refs: list[dict[str, object]],
) -> tuple[dict[str, object], LlmRunOut | None]:
    prompt = _render_recap_verification_prompt(source_refs, bundle, rejected_drafts)
    request_payload = _chat_request(
        profile,
        [
            {"role": "system", "content": "Return valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        response_format=profile.conformance_level == "level_2_json_validated",
    )
    if db.in_transaction():
        db.rollback()
    with db.begin():
        child = _create_run(
            db,
            campaign_id=package.campaign_id,
            session_id=package.session_id,
            task_kind="session.build_recap.verify",
            provider_profile_id=profile.id,
            provider_profile=profile,
            context_package_id=package.id,
            parent_run_id=parent_run_id,
            request_metadata={"providerLabel": profile.label, "modelId": profile.model_id, "verifyFor": parent_run_id},
            request_payload=request_payload,
            prompt_tokens_estimate=_rough_token_estimate(prompt),
        )
        child_id = child.id
    started = time.perf_counter()
    try:
        response_text, metadata = _compat_send_chat(profile, request_payload, timeout=90.0)
        parsed = _parse_json_object(response_text)
        verification = _validate_recap_verification(parsed)
    except Exception as error:  # noqa: BLE001
        code = _exception_code(error, "verification_failed")
        message = _exception_message(error)
        if db.in_transaction():
            db.rollback()
        with db.begin():
            child = _require_run(db, child_id)
            if child.status == "running":
                _finalize_run_failed(
                    db,
                    child,
                    code=code,
                    message=message,
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    parse_failure_reason=message,
                )
            child_out = _run_out(child)
        return _verification_unavailable(code, message), child_out
    if db.in_transaction():
        db.rollback()
    with db.begin():
        child = _require_run(db, child_id)
        _finalize_run_success(
            db,
            child,
            response_text=response_text,
            normalized_output=verification,
            duration_ms=int((time.perf_counter() - started) * 1000),
            metadata=metadata,
        )
        child_out = _run_out(child)
    return verification, child_out

def _complete_recap_build(
    db: Session,
    *,
    run_id: str,
    profile: LlmProviderProfile,
    package: LlmContextPackage,
    campaign_id: str,
    session_id: str,
    response_text: str,
    normalized_bundle: dict[str, object],
    candidate_drafts: list[dict[str, object]],
    rejected_drafts: list[dict[str, object]],
    provider_metadata: dict[str, object],
    duration_ms: int,
    verify: bool,
    source_refs: list[dict[str, object]],
) -> BuildRecapOut:
    if db.in_transaction():
        db.rollback()
    with db.begin():
        run = _require_run(db, run_id)
        _finalize_run_success(
            db,
            run,
            response_text=response_text,
            normalized_output=normalized_bundle,
            duration_ms=duration_ms,
            metadata=provider_metadata,
        )
        candidates = _persist_memory_candidates(db, campaign_id=campaign_id, session_id=session_id, run_id=run.id, drafts=candidate_drafts)
        run_out = _run_out(run)
        candidate_outs = [_candidate_out(candidate) for candidate in candidates]
    verification = None
    verification_run = None
    if verify:
        verification, verification_run = _run_recap_verification(
            db,
            profile=profile,
            package=package,
            parent_run_id=run_id,
            bundle=normalized_bundle,
            rejected_drafts=rejected_drafts,
            source_refs=source_refs,
        )
    return BuildRecapOut(
        run=run_out,
        bundle=normalized_bundle,
        candidates=candidate_outs,
        rejected_drafts=rejected_drafts,
        verification=verification,
        verification_run=verification_run,
    )

@router.post("/api/campaigns/{campaign_id}/llm/context-preview", response_model=ContextPackageOut, status_code=status.HTTP_201_CREATED)
def create_context_preview(campaign_id: UUID, payload: ContextPreviewCreate, db: DbSession) -> ContextPackageOut:
    with db.begin():
        _require_campaign(db, campaign_id)
        package = _create_context_package(db, campaign_id=str(campaign_id), payload=payload)
    return _context_out(package)

@router.post("/api/llm/context-packages/{package_id}/review", response_model=ContextPackageOut)
def review_context_package(package_id: UUID, db: DbSession) -> ContextPackageOut:
    with db.begin():
        package = _require_context_package(db, package_id)
        package.review_status = "reviewed"
        package.reviewed_at = utc_now_z()
        package.reviewed_by = "local_gm"
        package.updated_at = package.reviewed_at
    return _context_out(package)

@router.post("/api/campaigns/{campaign_id}/llm/session-recap/build", response_model=BuildRecapOut)
def build_session_recap(campaign_id: UUID, payload: BuildRecapIn, db: DbSession) -> BuildRecapOut:
    started = time.perf_counter()
    active_child_run_id: str | None = None
    with db.begin():
        _require_campaign(db, campaign_id)
        session = _require_session(db, payload.session_id)
        _validate_session_campaign(session, str(campaign_id))
        profile = _session_provider(db, payload.provider_profile_id, campaign_id=campaign_id, session_id=session.id)
        if profile.conformance_level not in STRUCTURED_CONFORMANCE:
            raise api_error(412, "provider_conformance_too_low", "Provider must pass structured JSON testing before session recap")
        package = _require_context_package(db, payload.context_package_id)
        if package.campaign_id != str(campaign_id) or package.session_id != session.id:
            raise api_error(400, "context_campaign_mismatch", "Context package does not match campaign/session")
        _assert_context_fresh(db, package)
        request_payload = _chat_request(
            profile,
            [
                {"role": "system", "content": "Return valid JSON only."},
                {"role": "user", "content": package.rendered_prompt},
            ],
            response_format=profile.conformance_level == "level_2_json_validated",
        )
        run = _create_run(
            db,
            campaign_id=str(campaign_id),
            session_id=session.id,
            task_kind="session.build_recap",
            provider_profile_id=profile.id,
            provider_profile=profile,
            context_package_id=package.id,
            request_metadata={"providerLabel": profile.label, "modelId": profile.model_id},
            request_payload=request_payload,
            prompt_tokens_estimate=_rough_token_estimate(package.rendered_prompt),
        )

    try:
        response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=90.0)
        try:
            parsed = _parse_json_object(response_text)
            source_refs = _json_load(package.source_refs_json, [])
            bundle, candidate_drafts, rejected_drafts = _validate_recap_bundle(db, parsed, source_refs, campaign_id=str(campaign_id), session_id=session.id)
            return _complete_recap_build(
                db,
                run_id=run.id,
                profile=profile,
                package=package,
                campaign_id=str(campaign_id),
                session_id=session.id,
                response_text=response_text,
                normalized_bundle=bundle,
                candidate_drafts=candidate_drafts,
                rejected_drafts=rejected_drafts,
                provider_metadata=provider_metadata,
                duration_ms=int((time.perf_counter() - started) * 1000),
                verify=payload.verify,
                source_refs=source_refs,
            )
        except Exception as parse_error:  # noqa: BLE001
            if db.in_transaction():
                db.rollback()
            with db.begin():
                parent = _require_run(db, run.id)
                parent.repair_attempted = True
                _finalize_run_failed(
                    db,
                    parent,
                    code="parse_failed",
                    message="Initial structured response could not be parsed",
                    response_text=response_text,
                    parse_failure_reason=str(parse_error),
                )
                repair_payload = _chat_request(
                    profile,
                    [
                        {"role": "system", "content": "Repair malformed JSON into the requested object."},
                        {"role": "user", "content": _repair_prompt(package.rendered_prompt, response_text, str(parse_error))},
                    ],
                    response_format=profile.conformance_level == "level_2_json_validated",
                )
                child = _create_run(
                    db,
                    campaign_id=str(campaign_id),
                    session_id=session.id,
                    task_kind="session.build_recap.repair",
                    provider_profile_id=profile.id,
                    provider_profile=profile,
                    context_package_id=package.id,
                    parent_run_id=parent.id,
                    request_metadata={"providerLabel": profile.label, "modelId": profile.model_id, "repairFor": parent.id},
                    request_payload=repair_payload,
                    prompt_tokens_estimate=_rough_token_estimate(_repair_prompt(package.rendered_prompt, response_text, str(parse_error))),
                )
                active_child_run_id = child.id
            repair_started = time.perf_counter()
            try:
                repair_text, repair_metadata = _compat_send_chat(profile, repair_payload, timeout=90.0)
            except Exception as repair_send_error:
                with db.begin():
                    child = _require_run(db, child.id)
                    if child.status == "running":
                        _finalize_run_failed(
                            db,
                            child,
                            code=_exception_code(repair_send_error),
                            message=_exception_message(repair_send_error),
                            duration_ms=int((time.perf_counter() - repair_started) * 1000),
                        )
                raise
            try:
                repaired = _parse_json_object(repair_text)
                source_refs = _json_load(package.source_refs_json, [])
                bundle, candidate_drafts, rejected_drafts = _validate_recap_bundle(db, repaired, source_refs, campaign_id=str(campaign_id), session_id=session.id)
                if db.in_transaction():
                    db.rollback()
            except Exception as repair_error:  # noqa: BLE001
                if db.in_transaction():
                    db.rollback()
                with db.begin():
                    child = _require_run(db, child.id)
                    _finalize_run_failed(
                        db,
                        child,
                        code="parse_failed",
                        message="Schema repair response could not be parsed",
                        duration_ms=int((time.perf_counter() - repair_started) * 1000),
                        response_text=repair_text,
                        parse_failure_reason=str(repair_error),
                    )
                raise api_error(502, "parse_failed", "Provider response could not be normalized after one repair attempt") from repair_error
            return _complete_recap_build(
                db,
                run_id=child.id,
                profile=profile,
                package=package,
                campaign_id=str(campaign_id),
                session_id=session.id,
                response_text=repair_text,
                normalized_bundle=bundle,
                candidate_drafts=candidate_drafts,
                rejected_drafts=rejected_drafts,
                provider_metadata=repair_metadata,
                duration_ms=int((time.perf_counter() - repair_started) * 1000),
                verify=payload.verify,
                source_refs=source_refs,
            )
    except Exception as error:
        code = _exception_code(error) if getattr(error, "status_code", None) else "provider_error"
        message = _exception_message(error) if getattr(error, "status_code", None) else str(error)
        duration_ms = int((time.perf_counter() - started) * 1000)
        if getattr(error, "status_code", None):
            with db.begin():
                _finalize_running_failed_if_needed(db, run.id, code=code, message=message, duration_ms=duration_ms)
                _finalize_running_failed_if_needed(db, active_child_run_id, code=code, message=message, duration_ms=duration_ms)
            raise
        with db.begin():
            _finalize_running_failed_if_needed(db, run.id, code=code, message=message, duration_ms=duration_ms)
            _finalize_running_failed_if_needed(db, active_child_run_id, code=code, message=message, duration_ms=duration_ms)
        raise

@router.post("/api/campaigns/{campaign_id}/scribe/session-recaps", response_model=SessionRecapOut, status_code=status.HTTP_201_CREATED)
def save_session_recap(campaign_id: UUID, payload: SaveRecapIn, db: DbSession) -> SessionRecapOut:
    now = utc_now_z()
    with db.begin():
        _require_campaign(db, campaign_id)
        session = _require_session(db, payload.session_id)
        _validate_session_campaign(session, str(campaign_id))
        run_id = str(payload.source_llm_run_id) if payload.source_llm_run_id else None
        if run_id is not None:
            run = _require_run(db, run_id)
            if run.campaign_id != str(campaign_id) or run.session_id != session.id:
                raise api_error(400, "run_campaign_mismatch", "Run does not belong to campaign/session")
        recap = SessionRecap(
            id=_new_id(),
            campaign_id=str(campaign_id),
            session_id=session.id,
            source_llm_run_id=run_id,
            title=payload.title,
            body_markdown=payload.body_markdown,
            evidence_refs_json=_json_dump(payload.evidence_refs),
            created_at=now,
            updated_at=now,
        )
        db.add(recap)
        db.flush()
        _mark_prep_merged_context_packets_stale_for_session(db, campaign_id=str(campaign_id), session_id=session.id)
        _upsert_search_index(
            db,
            campaign_id=str(campaign_id),
            source_kind="session_recap",
            source_id=recap.id,
            source_revision=recap.updated_at,
            title=recap.title,
            body=recap.body_markdown,
            lane="canon",
            visibility="gm_private",
            now=now,
        )
        if run_id is not None:
            db.execute(
                update(MemoryCandidate)
                .where(MemoryCandidate.source_llm_run_id == run_id, MemoryCandidate.source_recap_id.is_(None))
                .values(source_recap_id=recap.id, updated_at=now)
            )
    return _recap_out(recap)

@router.get("/api/campaigns/{campaign_id}/scribe/session-recaps", response_model=SessionRecapsOut)
def list_session_recaps(campaign_id: UUID, db: DbSession, session_id: UUID | None = None) -> SessionRecapsOut:
    _require_campaign(db, campaign_id)
    statement = select(SessionRecap).where(SessionRecap.campaign_id == str(campaign_id))
    if session_id is not None:
        session = _require_session(db, session_id)
        _validate_session_campaign(session, str(campaign_id))
        statement = statement.where(SessionRecap.session_id == session.id)
    recaps = list(db.scalars(statement.order_by(SessionRecap.updated_at.desc(), SessionRecap.id)))
    return SessionRecapsOut(recaps=[_recap_out(recap) for recap in recaps], updated_at=max((recap.updated_at for recap in recaps), default=utc_now_z()))

@router.get("/api/campaigns/{campaign_id}/scribe/memory-entries", response_model=CampaignMemoryEntriesOut)
def list_memory_entries(campaign_id: UUID, db: DbSession, session_id: UUID | None = None) -> CampaignMemoryEntriesOut:
    _require_campaign(db, campaign_id)
    statement = select(CampaignMemoryEntry).where(CampaignMemoryEntry.campaign_id == str(campaign_id))
    if session_id is not None:
        session = _require_session(db, session_id)
        _validate_session_campaign(session, str(campaign_id))
        statement = statement.where((CampaignMemoryEntry.session_id == session.id) | (CampaignMemoryEntry.session_id.is_(None)))
    entries = list(db.scalars(statement.order_by(CampaignMemoryEntry.updated_at.desc(), CampaignMemoryEntry.id)))
    return CampaignMemoryEntriesOut(entries=[_memory_entry_out(entry) for entry in entries], updated_at=max((entry.updated_at for entry in entries), default=utc_now_z()))

@router.get("/api/campaigns/{campaign_id}/scribe/memory-candidates", response_model=MemoryCandidatesOut)
def list_memory_candidates(campaign_id: UUID, db: DbSession) -> MemoryCandidatesOut:
    _require_campaign(db, campaign_id)
    candidates = list(
        db.scalars(
            select(MemoryCandidate)
            .where(MemoryCandidate.campaign_id == str(campaign_id))
            .order_by(MemoryCandidate.updated_at.desc(), MemoryCandidate.title, MemoryCandidate.id)
        )
    )
    return MemoryCandidatesOut(candidates=[_candidate_out(candidate) for candidate in candidates], updated_at=max((candidate.updated_at for candidate in candidates), default=utc_now_z()))

@router.patch("/api/scribe/memory-candidates/{candidate_id}", response_model=MemoryCandidateOut)
def edit_memory_candidate(candidate_id: UUID, payload: MemoryCandidateEditIn, db: DbSession) -> MemoryCandidateOut:
    with db.begin():
        candidate = _require_candidate(db, candidate_id)
        data = payload.model_dump(exclude_unset=True)
        if "title" in data and data["title"] is not None:
            candidate.title = str(data["title"])
        if "body" in data and data["body"] is not None:
            candidate.body = str(data["body"])
        candidate.status = "edited" if candidate.status == "draft" else candidate.status
        candidate.updated_at = utc_now_z()
    return _candidate_out(candidate)

@router.post("/api/scribe/memory-candidates/{candidate_id}/reject", response_model=MemoryCandidateOut)
def reject_memory_candidate(candidate_id: UUID, db: DbSession) -> MemoryCandidateOut:
    with db.begin():
        candidate = _require_candidate(db, candidate_id)
        if candidate.status != "accepted":
            candidate.status = "rejected"
            candidate.updated_at = utc_now_z()
    return _candidate_out(candidate)

def _accept_memory_candidate_locked(db: Session, candidate: MemoryCandidate, *, confirm_linked_marker_canonization: bool, now: str) -> CampaignMemoryEntry:
    if candidate.applied_memory_entry_id:
        entry = db.get(CampaignMemoryEntry, candidate.applied_memory_entry_id)
        if entry is None:
            raise api_error(409, "memory_entry_missing", "Accepted memory entry is missing")
        return _reconcile_linked_memory_accept(db, candidate, entry, now)
    errors = _json_load(candidate.validation_errors_json, [])
    if errors:
        raise api_error(409, "memory_candidate_invalid", "Candidate has validation errors")
    if candidate.claim_strength not in MEMORY_ACCEPT_STRENGTHS:
        raise api_error(409, "claim_strength_too_weak", "Candidate claim strength requires GM rewrite before accepting")
    marker = _linked_marker_for_accept(db, candidate)
    if marker is not None:
        if candidate.status == "edited" and not confirm_linked_marker_canonization:
            raise api_error(409, "linked_marker_confirmation_required", "Edited linked candidate requires confirmation before canonizing its planning marker")
        if candidate.source_proposal_option_id is None and marker.source_proposal_option_id:
            candidate.source_proposal_option_id = marker.source_proposal_option_id
    entry = CampaignMemoryEntry(
        id=_new_id(),
        campaign_id=candidate.campaign_id,
        session_id=candidate.session_id,
        source_candidate_id=candidate.id,
        source_planning_marker_id=candidate.source_planning_marker_id,
        source_proposal_option_id=candidate.source_proposal_option_id,
        title=candidate.title,
        body=candidate.body,
        evidence_refs_json=candidate.evidence_refs_json,
        tags_json="[]",
        created_at=now,
        updated_at=now,
    )
    db.add(entry)
    db.flush()
    return _reconcile_linked_memory_accept(db, candidate, entry, now)

@router.post("/api/scribe/memory-candidates/{candidate_id}/accept", response_model=CampaignMemoryEntryOut)
def accept_memory_candidate(candidate_id: UUID, db: DbSession, payload: MemoryCandidateAcceptIn | None = None) -> CampaignMemoryEntryOut:
    now = utc_now_z()
    confirm = bool(payload and payload.confirm_linked_marker_canonization)
    try:
        with db.begin():
            candidate = _require_candidate(db, candidate_id)
            entry = _accept_memory_candidate_locked(db, candidate, confirm_linked_marker_canonization=confirm, now=now)
    except IntegrityError as error:
        db.rollback()
        with db.begin():
            candidate = _require_candidate(db, candidate_id)
            if not candidate.source_planning_marker_id:
                raise
            entry = _accepted_entry_for_marker(db, candidate.source_planning_marker_id)
            if entry is not None and entry.source_candidate_id == candidate.id:
                entry = _reconcile_linked_memory_accept(db, candidate, entry, now)
            elif entry is not None:
                raise api_error(409, "related_marker_already_canonized", "Linked planning marker is already canonized") from error
            else:
                raise
    return _memory_entry_out(entry)

@router.get("/api/campaigns/{campaign_id}/scribe/aliases", response_model=list[EntityAliasOut])
def list_aliases(campaign_id: UUID, db: DbSession) -> list[EntityAliasOut]:
    _require_campaign(db, campaign_id)
    aliases = list(db.scalars(select(EntityAlias).where(EntityAlias.campaign_id == str(campaign_id)).order_by(EntityAlias.alias_text)))
    return [_alias_out(alias) for alias in aliases]

@router.post("/api/campaigns/{campaign_id}/scribe/aliases", response_model=EntityAliasOut, status_code=status.HTTP_201_CREATED)
def create_alias(campaign_id: UUID, payload: EntityAliasIn, db: DbSession) -> EntityAliasOut:
    now = utc_now_z()
    with db.begin():
        _require_campaign(db, campaign_id)
        entity_id = str(payload.entity_id) if payload.entity_id else None
        if entity_id is not None:
            entity = db.get(Entity, entity_id)
            if entity is None or entity.campaign_id != str(campaign_id):
                raise api_error(400, "entity_campaign_mismatch", "Entity does not belong to campaign")
        existing = db.scalars(
            select(EntityAlias).where(EntityAlias.campaign_id == str(campaign_id), EntityAlias.alias_text == payload.alias_text)
        ).one_or_none()
        if existing is not None:
            existing.entity_id = entity_id
            existing.language = payload.language
            existing.source = "manual"
            existing.confidence = "gm_confirmed"
            existing.updated_at = now
            alias = existing
        else:
            alias = EntityAlias(
                id=_new_id(),
                campaign_id=str(campaign_id),
                entity_id=entity_id,
                alias_text=payload.alias_text,
                normalized_alias=_normalize_text(payload.alias_text),
                language=payload.language,
                source="manual",
                confidence="gm_confirmed",
                created_at=now,
                updated_at=now,
            )
            db.add(alias)
            db.flush()
    return _alias_out(alias)

@router.post("/api/campaigns/{campaign_id}/scribe/recall", response_model=RecallOut)
def recall(campaign_id: UUID, payload: RecallIn, db: DbSession) -> RecallOut:
    campaign_id_str = str(campaign_id)
    if payload.mode == "adventure":
        raise api_error(400, "adventure_recall_workspace_only", "Adventure-as-written search is available only through the GM Adventure workspace")
    if db.in_transaction():
        db.rollback()
    try:
        with db.begin():
            _require_campaign(db, campaign_id)
            ensure_campaign_corpus_cards_current(db, campaign_id_str)
        result = recall_campaign_corpus(
            db,
            campaign_id=campaign_id_str,
            query=payload.query,
            mode=payload.mode,
            limit=payload.limit,
            trace_visibility=payload.trace_visibility,
        )
    except RecallPolicyError as exc:
        raise api_error(400, exc.code, exc.message) from exc
    except CorpusUnavailableError as exc:
        raise api_error(503, "scribe_corpus_fts_unavailable", str(exc)) from exc
    return RecallOut(**result)

__all__ = [name for name in globals() if not name.startswith("__") and name != "router"]
