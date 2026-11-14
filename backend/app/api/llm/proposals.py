from __future__ import annotations

from .compat import compat_attr
from .schemas import *
from .shared import *
from .provider import *

router = APIRouter()

@router.post("/api/campaigns/{campaign_id}/llm/branch-directions/build", response_model=BuildBranchOut)
def build_branch_directions(campaign_id: UUID, payload: BuildBranchIn, db: DbSession) -> BuildBranchOut:
    started = time.perf_counter()
    active_child_run_id: str | None = None
    with db.begin():
        _require_campaign(db, campaign_id)
        package = _require_context_package(db, payload.context_package_id)
        profile = _session_provider(db, payload.provider_profile_id, campaign_id=campaign_id, session_id=package.session_id, scene_id=package.scene_id)
        if profile.conformance_level not in STRUCTURED_CONFORMANCE:
            raise api_error(412, "provider_conformance_too_low", "Provider must pass structured JSON testing before branch directions")
        if package.campaign_id != str(campaign_id):
            raise api_error(400, "context_campaign_mismatch", "Context package does not match campaign")
        if package.task_kind != "scene.branch_directions":
            raise api_error(400, "context_task_mismatch", "Context package is not for branch directions")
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
            session_id=package.session_id,
            task_kind="scene.branch_directions",
            provider_profile_id=profile.id,
            provider_profile=profile,
            context_package_id=package.id,
            request_metadata={"providerLabel": profile.label, "modelId": profile.model_id, "scopeKind": package.scope_kind},
            request_payload=request_payload,
            prompt_tokens_estimate=_rough_token_estimate(package.rendered_prompt),
        )

    try:
        response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=90.0)
        try:
            parsed = _parse_json_object(response_text)
            normalized, options, rejected_options, warnings = _normalize_proposal_output(parsed, gm_instruction=package.gm_instruction)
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
                package = _require_context_package(db, package.id)
                proposal_set = _compat_persist_proposal_set(
                    db,
                    campaign_id=str(campaign_id),
                    package=package,
                    run=run,
                    normalized=normalized,
                    options=options,
                    warnings=warnings,
                )
                detail = _proposal_detail_out(db, proposal_set) if proposal_set else None
                return BuildBranchOut(run=_run_out(run), proposal_set=detail, rejected_options=rejected_options, warnings=warnings)
        except Exception as parse_error:  # noqa: BLE001
            with db.begin():
                parent = _require_run(db, run.id)
                parent.repair_attempted = True
                _finalize_run_failed(
                    db,
                    parent,
                    code="parse_failed",
                    message="Initial branch response could not be parsed",
                    response_text=response_text,
                    parse_failure_reason=str(parse_error),
                )
                repair_payload = _chat_request(
                    profile,
                    [
                        {"role": "system", "content": "Repair malformed JSON into the requested branch proposal object."},
                        {"role": "user", "content": _repair_prompt(package.rendered_prompt, response_text, str(parse_error))},
                    ],
                    response_format=profile.conformance_level == "level_2_json_validated",
                )
                child = _create_run(
                    db,
                    campaign_id=str(campaign_id),
                    session_id=package.session_id,
                    task_kind="scene.branch_directions.repair",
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
                normalized, options, rejected_options, warnings = _normalize_proposal_output(repaired, gm_instruction=package.gm_instruction)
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
                package = _require_context_package(db, package.id)
                proposal_set = _compat_persist_proposal_set(
                    db,
                    campaign_id=str(campaign_id),
                    package=package,
                    run=child,
                    normalized=normalized,
                    options=options,
                    warnings=warnings,
                )
                detail = _proposal_detail_out(db, proposal_set) if proposal_set else None
                return BuildBranchOut(run=_run_out(child), proposal_set=detail, rejected_options=rejected_options, warnings=warnings)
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

@router.get("/api/campaigns/{campaign_id}/proposal-sets", response_model=ProposalSetsOut)
def list_proposal_sets(campaign_id: UUID, db: DbSession) -> ProposalSetsOut:
    _require_campaign(db, campaign_id)
    sets = list(db.scalars(select(ProposalSet).where(ProposalSet.campaign_id == str(campaign_id)).order_by(ProposalSet.updated_at.desc(), ProposalSet.id)))
    summaries: list[ProposalSetSummaryOut] = []
    for proposal_set in sets:
        options = list(db.scalars(select(ProposalOption).where(ProposalOption.proposal_set_id == proposal_set.id).order_by(ProposalOption.option_index, ProposalOption.id)))
        markers = list(
            db.scalars(
                select(PlanningMarker).where(PlanningMarker.source_proposal_option_id.in_([option.id for option in options]))
            )
        ) if options else []
        run = db.get(LlmRun, proposal_set.llm_run_id) if proposal_set.llm_run_id else None
        summaries.append(_proposal_summary_out(proposal_set, options=options, markers=markers, run=run))
    return ProposalSetsOut(proposal_sets=summaries, updated_at=max((item.updated_at for item in sets), default=utc_now_z()))

@router.get("/api/proposal-sets/{proposal_set_id}", response_model=ProposalSetDetailOut)
def get_proposal_set(proposal_set_id: UUID, db: DbSession) -> ProposalSetDetailOut:
    return _proposal_detail_out(db, _require_proposal_set(db, proposal_set_id))

@router.post("/api/proposal-options/{option_id}/select", response_model=ProposalOptionOut)
def select_proposal_option(option_id: UUID, db: DbSession) -> ProposalOptionOut:
    now = utc_now_z()
    with db.begin():
        option = _require_proposal_option(db, option_id)
        _select_option(db, option, now)
    marker = _active_marker_for_option(db, option.id)
    return _option_out(option, {option.id: marker} if marker else None)

@router.post("/api/proposal-options/{option_id}/reject", response_model=ProposalOptionOut)
def reject_proposal_option(option_id: UUID, db: DbSession) -> ProposalOptionOut:
    now = utc_now_z()
    with db.begin():
        option = _require_proposal_option(db, option_id)
        if option.status == "canonized":
            raise api_error(409, "proposal_option_canonized", "Canonized proposal options are terminal")
        if _active_marker_for_option(db, option.id):
            raise api_error(409, "active_marker_exists", "Expire or discard the active planning marker before rejecting this option")
        option.status = "rejected"
        option.updated_at = now
    return _option_out(option)

@router.post("/api/proposal-options/{option_id}/save-for-later", response_model=ProposalOptionOut)
def save_proposal_option_for_later(option_id: UUID, db: DbSession) -> ProposalOptionOut:
    now = utc_now_z()
    with db.begin():
        option = _require_proposal_option(db, option_id)
        if option.status == "canonized":
            raise api_error(409, "proposal_option_canonized", "Canonized proposal options are terminal")
        if _active_marker_for_option(db, option.id):
            raise api_error(409, "active_marker_exists", "Expire or discard the active planning marker before saving this option for later")
        option.status = "saved_for_later"
        option.updated_at = now
    return _option_out(option)

@router.post("/api/proposal-options/{option_id}/create-planning-marker", response_model=PlanningMarkerOut)
def create_planning_marker_from_option(option_id: UUID, payload: PlanningMarkerCreateIn, db: DbSession) -> PlanningMarkerOut:
    now = utc_now_z()
    lint_warnings = _lint_marker_text(payload.marker_text)
    if lint_warnings and not payload.confirm_warnings:
        raise api_error(409, "marker_lint_confirmation_required", "Planning marker wording needs explicit confirmation", [{"code": warning} for warning in lint_warnings])
    with db.begin():
        option = _require_proposal_option(db, option_id)
        if option.status == "canonized":
            raise api_error(409, "proposal_option_canonized", "Canonized proposal options are terminal")
        existing = db.scalars(select(PlanningMarker).where(PlanningMarker.source_proposal_option_id == option.id)).one_or_none()
        if existing is not None:
            return _marker_out(existing)
        proposal_set = _proposal_set_for_option(db, option)
        scope_kind, session_id, scene_id = _validate_marker_scope(db, proposal_set, payload)
        was_selected = option.status == "selected"
        try:
            _select_option(db, option, now)
            marker = PlanningMarker(
                id=_new_id(),
                campaign_id=proposal_set.campaign_id,
                session_id=session_id,
                scene_id=scene_id,
                source_proposal_option_id=option.id,
                scope_kind=scope_kind,
                status="active",
                title=payload.title,
                marker_text=payload.marker_text,
                original_marker_text=option.planning_marker_text if payload.marker_text != option.planning_marker_text else None,
                lint_warnings_json=_json_dump(lint_warnings),
                provenance_json=_json_dump(
                    {
                        "proposalSetId": proposal_set.id,
                        "proposalOptionId": option.id,
                        "llmRunId": proposal_set.llm_run_id,
                        "contextPackageId": proposal_set.context_package_id,
                    }
                ),
                edited_at=now if payload.marker_text != option.planning_marker_text else None,
                edited_from_source=payload.marker_text != option.planning_marker_text,
                expires_at=payload.expires_at,
                created_at=now,
                updated_at=now,
            )
            db.add(marker)
            db.flush()
        except Exception:
            if not was_selected:
                option.status = "proposed"
                option.selected_at = None
                option.updated_at = now
            raise
    return _marker_out(marker)

@router.get("/api/campaigns/{campaign_id}/planning-markers", response_model=PlanningMarkersOut)
def list_planning_markers(campaign_id: UUID, db: DbSession) -> PlanningMarkersOut:
    _require_campaign(db, campaign_id)
    markers = list(db.scalars(select(PlanningMarker).where(PlanningMarker.campaign_id == str(campaign_id)).order_by(PlanningMarker.updated_at.desc(), PlanningMarker.id)))
    return PlanningMarkersOut(planning_markers=[_marker_out(marker) for marker in markers], updated_at=max((marker.updated_at for marker in markers), default=utc_now_z()))

@router.patch("/api/planning-markers/{marker_id}", response_model=PlanningMarkerOut)
def patch_planning_marker(marker_id: UUID, payload: PlanningMarkerPatchIn, db: DbSession) -> PlanningMarkerOut:
    now = utc_now_z()
    data = payload.model_dump(exclude_unset=True)
    marker_text = data.get("marker_text")
    lint_warnings = _lint_marker_text(str(marker_text)) if marker_text is not None else []
    if lint_warnings and not payload.confirm_warnings:
        raise api_error(409, "marker_lint_confirmation_required", "Planning marker wording needs explicit confirmation", [{"code": warning} for warning in lint_warnings])
    with db.begin():
        marker = _require_planning_marker(db, marker_id)
        if "title" in data and data["title"] is not None:
            marker.title = str(data["title"])
        if marker_text is not None:
            if marker.original_marker_text is None:
                marker.original_marker_text = marker.marker_text
            marker.marker_text = str(marker_text)
            marker.lint_warnings_json = _json_dump(lint_warnings)
            marker.edited_at = now
            marker.edited_from_source = True
        if "expires_at" in data:
            marker.expires_at = str(data["expires_at"]) if data["expires_at"] else None
        marker.updated_at = now
        _mark_prep_merged_context_packets_stale_for_ref(db, ref_id=marker.id)
    return _marker_out(marker)

@router.post("/api/planning-markers/{marker_id}/expire", response_model=PlanningMarkerOut)
def expire_planning_marker(marker_id: UUID, db: DbSession) -> PlanningMarkerOut:
    with db.begin():
        marker = _require_planning_marker(db, marker_id)
        marker.status = "expired"
        marker.updated_at = utc_now_z()
        _mark_prep_merged_context_packets_stale_for_ref(db, ref_id=marker.id)
    return _marker_out(marker)

@router.post("/api/planning-markers/{marker_id}/discard", response_model=PlanningMarkerOut)
def discard_planning_marker(marker_id: UUID, db: DbSession) -> PlanningMarkerOut:
    with db.begin():
        marker = _require_planning_marker(db, marker_id)
        marker.status = "discarded"
        marker.updated_at = utc_now_z()
        _mark_prep_merged_context_packets_stale_for_ref(db, ref_id=marker.id)
    return _marker_out(marker)



def _compat_persist_proposal_set(*args: object, **kwargs: object) -> ProposalSet | None:
    return compat_attr("_persist_proposal_set", _persist_proposal_set)(*args, **kwargs)


__all__ = [name for name in globals() if not name.startswith("__") and name != "router"]
