from __future__ import annotations

from .schemas import *
from .shared import *
from .provider import *

router = APIRouter()

@router.post("/api/campaigns/{campaign_id}/scribe/public-safety-warnings", response_model=PublicSafetyWarningScanOut)
def scan_public_safety_warnings(campaign_id: UUID, payload: PublicSafetyWarningScanIn, db: DbSession) -> PublicSafetyWarningScanOut:
    _require_campaign(db, campaign_id)
    warnings, content_hash = scan_public_safety_text(
        title=payload.title,
        body_markdown=payload.body_markdown,
        private_terms=private_reference_terms(db, str(campaign_id)),
    )
    return PublicSafetyWarningScanOut(warnings=warnings, content_hash=content_hash, ack_required=warning_ack_required(warnings))

@router.post("/api/campaigns/{campaign_id}/llm/player-safe-recap/build", response_model=BuildPlayerSafeRecapOut)
def build_player_safe_recap(campaign_id: UUID, payload: BuildPlayerSafeRecapIn, db: DbSession) -> BuildPlayerSafeRecapOut:
    started = time.perf_counter()
    with db.begin():
        _require_campaign(db, campaign_id)
        session = _require_session(db, payload.session_id)
        _validate_session_campaign(session, str(campaign_id))
        profile = _session_provider(db, payload.provider_profile_id, campaign_id=campaign_id, session_id=session.id)
        if profile.conformance_level not in STRUCTURED_CONFORMANCE:
            raise api_error(412, "provider_conformance_too_low", "Provider must pass structured JSON testing before player-safe recap")
        package = _require_context_package(db, payload.context_package_id)
        if package.campaign_id != str(campaign_id) or package.session_id != session.id:
            raise api_error(400, "context_campaign_mismatch", "Context package does not match campaign/session")
        if package.task_kind != "session.player_safe_recap" or package.visibility_mode != "public_safe":
            raise api_error(400, "context_task_mismatch", "Context package is not for player-safe recap")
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
            task_kind="session.player_safe_recap",
            provider_profile_id=profile.id,
            provider_profile=profile,
            context_package_id=package.id,
            request_metadata={"providerLabel": profile.label, "modelId": profile.model_id, "visibilityMode": "public_safe"},
            request_payload=request_payload,
            prompt_tokens_estimate=_rough_token_estimate(package.rendered_prompt),
        )

    try:
        response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=90.0)
        try:
            parsed = _parse_json_object(response_text)
            draft = _validate_player_safe_bundle(parsed)
            normalized = {"publicSnippetDraft": draft}
            with db.begin():
                run = _require_run(db, run.id)
                _finalize_run_success(
                    db,
                    run,
                    response_text=response_text,
                    normalized_output=normalized,
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    metadata=provider_metadata,
                )
                return BuildPlayerSafeRecapOut(
                    run=_run_out(run),
                    public_snippet_draft=draft,
                    source_draft_hash=public_content_hash(draft["title"], draft["bodyMarkdown"]),
                    warnings=_json_load(package.warnings_json, []),
                )
        except Exception as parse_error:  # noqa: BLE001
            with db.begin():
                parent = _require_run(db, run.id)
                parent.repair_attempted = True
                _finalize_run_failed(
                    db,
                    parent,
                    code="parse_failed",
                    message="Initial player-safe response could not be parsed",
                    response_text=response_text,
                    parse_failure_reason=str(parse_error),
                )
                repair_payload = _chat_request(
                    profile,
                    [
                        {"role": "system", "content": "Repair malformed JSON into the requested player-safe recap object."},
                        {"role": "user", "content": _repair_prompt(package.rendered_prompt, response_text, str(parse_error))},
                    ],
                    response_format=profile.conformance_level == "level_2_json_validated",
                )
                child = _create_run(
                    db,
                    campaign_id=str(campaign_id),
                    session_id=session.id,
                    task_kind="session.player_safe_recap.repair",
                    provider_profile_id=profile.id,
                    provider_profile=profile,
                    context_package_id=package.id,
                    parent_run_id=parent.id,
                    request_metadata={"providerLabel": profile.label, "modelId": profile.model_id, "repairFor": parent.id},
                    request_payload=repair_payload,
                    prompt_tokens_estimate=_rough_token_estimate(_repair_prompt(package.rendered_prompt, response_text, str(parse_error))),
                )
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
                draft = _validate_player_safe_bundle(repaired)
                normalized = {"publicSnippetDraft": draft}
            except Exception as repair_error:  # noqa: BLE001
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
            with db.begin():
                child = _require_run(db, child.id)
                _finalize_run_success(
                    db,
                    child,
                    response_text=repair_text,
                    normalized_output=normalized,
                    duration_ms=int((time.perf_counter() - repair_started) * 1000),
                    metadata=repair_metadata,
                )
                return BuildPlayerSafeRecapOut(
                    run=_run_out(child),
                    public_snippet_draft=draft,
                    source_draft_hash=public_content_hash(draft["title"], draft["bodyMarkdown"]),
                    warnings=_json_load(package.warnings_json, []),
                )
    except Exception as error:
        if getattr(error, "status_code", None):
            with db.begin():
                current = _require_run(db, run.id)
                if current.status == "running":
                    _finalize_run_failed(
                        db,
                        current,
                        code=_exception_code(error),
                        message=_exception_message(error),
                        duration_ms=int((time.perf_counter() - started) * 1000),
                    )
            raise
        with db.begin():
            current = _require_run(db, run.id)
            if current.status == "running":
                _finalize_run_failed(db, current, code="provider_error", message=str(error), duration_ms=int((time.perf_counter() - started) * 1000))
        raise

@router.patch("/api/scribe/session-recaps/{recap_id}/public-safety", response_model=SessionRecapOut)
def patch_session_recap_public_safety(recap_id: UUID, payload: PublicSafetyPatchIn, db: DbSession) -> SessionRecapOut:
    with db.begin():
        recap = db.get(SessionRecap, str(recap_id))
        if recap is None:
            raise api_error(404, "session_recap_not_found", "Session recap not found")
        if recap.campaign_id != str(payload.campaign_id):
            raise api_error(404, "session_recap_not_found", "Session recap not found")
        _apply_public_safety_patch(db, recap, payload)
        _mark_prep_merged_context_packets_stale_for_ref(db, ref_id=recap.id)
    return _recap_out(recap)

@router.patch("/api/scribe/memory-entries/{entry_id}/public-safety", response_model=CampaignMemoryEntryOut)
def patch_memory_entry_public_safety(entry_id: UUID, payload: PublicSafetyPatchIn, db: DbSession) -> CampaignMemoryEntryOut:
    with db.begin():
        entry = db.get(CampaignMemoryEntry, str(entry_id))
        if entry is None:
            raise api_error(404, "memory_entry_not_found", "Memory entry not found")
        if entry.campaign_id != str(payload.campaign_id):
            raise api_error(404, "memory_entry_not_found", "Memory entry not found")
        _apply_public_safety_patch(db, entry, payload)
        _mark_prep_merged_context_packets_stale_for_ref(db, ref_id=entry.id)
    return _memory_entry_out(entry)

__all__ = [name for name in globals() if not name.startswith("__") and name != "router"]
