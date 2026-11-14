from __future__ import annotations

from .compat import compat_attr
from .schemas import *
from .shared import *
from .provider import *

router = APIRouter()

_DEFAULT_ROLLUP_DEFAULT_MODULE_INPUTS = ROLLUP_DEFAULT_MODULE_INPUTS


def _rollup_default_module_inputs() -> int:
    return int(compat_attr("ROLLUP_DEFAULT_MODULE_INPUTS", _DEFAULT_ROLLUP_DEFAULT_MODULE_INPUTS))

def _adventure_section_flags(section: AdventureSourceSection) -> list[str]:
    return [str(item) for item in _json_load(section.extraction_flags_json, [])]

def _adventure_blocking_flags(section: AdventureSourceSection) -> list[str]:
    return sorted({flag for flag in _adventure_section_flags(section) if section_has_blocking_flags([flag])})

def _adventure_heading_path(section: AdventureSourceSection) -> list[str]:
    return [str(item) for item in _json_load(section.heading_path_json, [])]

def _adventure_section_source_ref(source: AdventureSource, section: AdventureSourceSection) -> dict[str, object]:
    return {
        "kind": "adventure_source_section",
        "sourceId": source.id,
        "sectionId": section.id,
        "importRevision": section.import_revision,
        "sourceHash": source.source_hash,
        "bodyHash": section.body_hash,
        "headingPath": _adventure_heading_path(section),
        "adventureAsWritten": True,
        "notCampaignTruth": True,
    }

def _adventure_spine_input_hash(source: AdventureSource, section: AdventureSourceSection, profile_hash: str) -> str:
    payload = {
        "artifactKind": "section_summary",
        "sourceId": source.id,
        "sourceHash": source.source_hash,
        "sourceLifecycle": source.lifecycle_status,
        "sectionId": section.id,
        "sectionReviewStatus": section.review_status,
        "sectionBodyHash": section.body_hash,
        "importRevision": section.import_revision,
        "promptVersion": ADVENTURE_SPINE_PROMPT_VERSION,
        "schemaVersion": ADVENTURE_SPINE_SCHEMA_VERSION,
        "providerProfileHash": profile_hash,
    }
    return hashlib.sha256(_json_dump(payload).encode("utf-8")).hexdigest()

def _section_scope_key(section_id: str) -> str:
    return f"section:{section_id}"

def _artifact_base_usable(source: AdventureSource | None, artifact: AdventureSpineArtifact | None, *, stale: bool | None = None) -> bool:
    if source is not None and source.lifecycle_status != "established":
        return False
    if artifact is None:
        return False
    effective_stale = artifact.stale if stale is None else stale
    return bool(artifact.is_current and not effective_stale and artifact.review_status not in {"quarantined", "failed"})

def _artifact_out(
    artifact: AdventureSpineArtifact,
    *,
    stale: bool | None = None,
    usable: bool | None = None,
) -> AdventureSpineArtifactOut:
    effective_stale = artifact.stale if stale is None else stale
    return AdventureSpineArtifactOut(
        id=artifact.id,
        campaign_id=artifact.campaign_id,
        source_id=artifact.source_id,
        source_section_id=artifact.source_section_id,
        llm_run_id=artifact.llm_run_id,
        provider_profile_id=artifact.provider_profile_id,
        artifact_kind=artifact.artifact_kind,
        artifact_scope_key=artifact.artifact_scope_key,
        is_current=artifact.is_current,
        superseded_at=artifact.superseded_at,
        review_status=artifact.review_status,
        stale=effective_stale,
        usable=bool(_artifact_base_usable(None, artifact, stale=effective_stale) if usable is None else usable),
        input_hash=artifact.input_hash,
        provider_profile_hash=artifact.provider_profile_hash,
        prompt_version=artifact.prompt_version,
        schema_version=artifact.schema_version,
        source_refs=_json_load(artifact.source_refs_json, []),
        summary=_json_load(artifact.summary_json, {}),
        warnings=_json_load(artifact.warnings_json, []),
        last_error_code=artifact.last_error_code,
        last_error_message=artifact.last_error_message,
        last_failed_run_id=artifact.last_failed_run_id,
        created_at=artifact.created_at,
        updated_at=artifact.updated_at,
    )

def _section_summary_prompt(source: AdventureSource, section: AdventureSourceSection) -> str:
    heading_path = " > ".join(_adventure_heading_path(section) or [section.heading])
    return "\n".join(
        [
            "Return valid JSON only.",
            "",
            "Task: summarize exactly one adventure-as-written section for GM-private review.",
            "This is Adventure Foresight, not campaign canon, not played evidence, and not player-safe.",
            "Summarize only the provided section. Do not infer facts from other sections. Mark unknowns as unknown.",
            "",
            "Required JSON shape:",
            "{",
            '  "summary": "short section synopsis",',
            '  "confidence": "low|medium|high|unknown",',
            '  "items": [',
            '    {"kind": "npc|location|item|faction|assumption|question", "text": "item text", "source_refs": [{"section_id": "SECTION_ID"}]}',
            "  ],",
            '  "warnings": [{"code": "thin_input|fragmentary_input|layout_hazard|other", "severity": "low|medium|high", "message": "warning"}]',
            "}",
            "",
            f"SECTION_ID: {section.id}",
            f"SOURCE TITLE: {source.title}",
            f"HEADING PATH: {heading_path}",
            "",
            "ADVENTURE AS WRITTEN - NOT CAMPAIGN CANON",
            section.body,
        ]
    )

def _rollup_prompt_input_summary(summary: dict[str, object], *, input_scope_key: str) -> dict[str, object]:
    def normalize(value: object) -> object:
        if isinstance(value, dict):
            normalized: dict[str, object] = {}
            for key, child in value.items():
                if str(key) == "source_refs":
                    normalized[key] = [{"artifact_scope_key": input_scope_key}]
                else:
                    normalized[str(key)] = normalize(child)
            return normalized
        if isinstance(value, list):
            return [normalize(child) for child in value]
        return value

    return normalize(summary) if isinstance(summary, dict) else {}

def _rollup_prompt(source: AdventureSource, item: dict[str, object]) -> str:
    included = [
        {
            "artifact_scope_key": record["input_scope_key"],
            "artifact_kind": record["input_kind"],
            "review_status": record.get("input_review_status"),
            "summary": _rollup_prompt_input_summary(_json_load(db_artifact.summary_json, {}), input_scope_key=str(record["input_scope_key"])) if (db_artifact := record.get("_artifact")) else None,
        }
        for record in item["records"]  # type: ignore[index]
        if isinstance(record, dict) and record.get("included")
    ]
    allowed_ref_keys = [str(record["input_scope_key"]) for record in item["records"] if isinstance(record, dict) and record.get("included")]
    coverage = item.get("coverage", {})
    if item["artifact_kind"] == "module_spine":
        task = "produce a module-level Adventure Spine map from rollup summaries"
    elif item["artifact_kind"] == "part_summary":
        task = "produce an intermediate part rollup from rollup group summaries"
    else:
        task = "produce a rollup group summary from section summaries"
    return "\n".join(
        [
            "Return valid JSON only.",
            "",
            f"Task: {task}.",
            "This is Adventure Foresight, not campaign canon, not played evidence, and not player-safe.",
            "Use only the provided generated summaries. Do not infer from raw adventure text or campaign canon.",
            "Keep future-relevant elements as soft observations only. Do not create dependency claims.",
            "Do not use fields named depends_on, unlocks, required_for, preserve, adapt, abandon, breaks, or requires.",
            "",
            "Required JSON shape:",
            "{",
            '  "summary": "short synopsis",',
            '  "confidence": "low|medium|high|unknown",',
            '  "future_relevant_elements": [{"label": "soft label", "why_notable": "why it appears notable", "source_refs": [{"artifact_scope_key": "INPUT_SCOPE"}], "confidence": "low|medium|high|unknown"}],',
            '  "warnings": [{"code": "partial_coverage|thin_input|other", "severity": "low|medium|high", "message": "warning"}]',
            "}",
            "",
            f"SOURCE TITLE: {source.title}",
            f"ROLLUP SCOPE: {item['scope_key']}",
            f"VALID SOURCE_REF ARTIFACT_SCOPE_KEYS: {_json_dump(allowed_ref_keys)}",
            f"COVERAGE: {_json_dump(coverage)}",
            "",
            "INPUT SUMMARIES - ADVENTURE FORESIGHT, NOT CAMPAIGN CANON",
            _json_dump(included),
        ]
    )

def _validate_section_summary_output(parsed: dict[str, object], *, section_id: str) -> tuple[dict[str, object], list[dict[str, object]]]:
    summary_text = str(parsed.get("summary") or "").strip()
    if not summary_text:
        raise ValueError("section summary is missing summary")
    confidence = str(parsed.get("confidence") or "unknown").strip().lower()
    warnings: list[dict[str, object]] = []
    if confidence not in {"low", "medium", "high", "unknown"}:
        warnings.append({"code": "invalid_confidence_normalized", "severity": "low", "message": "Confidence was normalized to unknown."})
        confidence = "unknown"
    items_raw = parsed.get("items", [])
    if not isinstance(items_raw, list):
        raise ValueError("section summary items must be a list")
    items: list[dict[str, object]] = []
    for raw in items_raw:
        if not isinstance(raw, dict):
            raise ValueError("section summary item must be an object")
        text_value = str(raw.get("text") or "").strip()
        if not text_value:
            raise ValueError("section summary item is missing text")
        refs = raw.get("source_refs")
        if not isinstance(refs, list) or not refs:
            raise ValueError("section summary item is missing source_refs")
        normalized_refs: list[dict[str, object]] = []
        for ref in refs:
            if not isinstance(ref, dict) or str(ref.get("section_id") or "") != section_id:
                raise ValueError("section summary item references an invalid section")
            normalized_refs.append({"section_id": section_id})
        items.append(
            {
                "kind": str(raw.get("kind") or "unknown").strip().lower() or "unknown",
                "text": text_value,
                "source_refs": normalized_refs,
            }
        )
    for raw_warning in parsed.get("warnings", []) if isinstance(parsed.get("warnings", []), list) else []:
        if not isinstance(raw_warning, dict):
            continue
        warnings.append(
            {
                "code": str(raw_warning.get("code") or "other")[:80],
                "severity": str(raw_warning.get("severity") or "low")[:20],
                "message": str(raw_warning.get("message") or "")[:500],
            }
        )
    return {"summary": summary_text, "confidence": confidence, "items": items}, warnings

def _reject_dependency_shaped_keys(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).strip().casefold() in ROLLUP_FORBIDDEN_RELATION_FIELDS:
                raise ValueError("rollup output contains dependency-shaped fields")
            _reject_dependency_shaped_keys(child)
    elif isinstance(value, list):
        for child in value:
            _reject_dependency_shaped_keys(child)

def _validate_rollup_output(parsed: dict[str, object], *, allowed_source_ref_keys: set[str]) -> tuple[dict[str, object], list[dict[str, object]]]:
    _reject_dependency_shaped_keys(parsed)
    summary_text = str(parsed.get("summary") or "").strip()
    if not summary_text:
        raise ValueError("rollup summary is missing summary")
    confidence = str(parsed.get("confidence") or "unknown").strip().lower()
    if confidence not in {"low", "medium", "high", "unknown"}:
        confidence = "unknown"
    future_items: list[dict[str, object]] = []
    raw_future = parsed.get("future_relevant_elements", [])
    if raw_future is None:
        raw_future = []
    if not isinstance(raw_future, list):
        raise ValueError("future_relevant_elements must be a list")
    for raw in raw_future:
        if not isinstance(raw, dict):
            raise ValueError("future_relevant_elements entries must be objects")
        extra_keys = {str(key) for key in raw} - {"label", "why_notable", "source_refs", "confidence"}
        if extra_keys:
            raise ValueError("future_relevant_elements must remain soft observations")
        refs = raw.get("source_refs", [])
        if not isinstance(refs, list):
            raise ValueError("future_relevant_elements source_refs must be a list")
        normalized_refs: list[dict[str, object]] = []
        for ref in refs:
            if not isinstance(ref, dict):
                raise ValueError("future_relevant_elements source_refs must be objects")
            ref_key = str(ref.get("artifact_scope_key") or ref.get("artifactScopeKey") or "")
            if ref_key and ref_key not in allowed_source_ref_keys:
                raise ValueError("future_relevant_elements referenced an artifact outside the rollup input")
            normalized_refs.append({"artifact_scope_key": ref_key} if ref_key else {})
        future_items.append(
            {
                "label": str(raw.get("label") or "").strip()[:160],
                "why_notable": str(raw.get("why_notable") or "").strip()[:800],
                "source_refs": normalized_refs,
                "confidence": str(raw.get("confidence") or "unknown")[:40],
            }
        )
    warnings: list[dict[str, object]] = []
    for raw_warning in parsed.get("warnings", []) if isinstance(parsed.get("warnings", []), list) else []:
        if not isinstance(raw_warning, dict):
            continue
        warnings.append(
            {
                "code": str(raw_warning.get("code") or "other")[:80],
                "severity": str(raw_warning.get("severity") or "low")[:20],
                "message": str(raw_warning.get("message") or "")[:500],
            }
        )
    summary: dict[str, object] = {
        "summary": summary_text,
        "confidence": confidence,
        "future_relevant_elements": future_items,
    }
    for key in ("recurring_entities", "major_arcs", "likely_playable_structure", "module_assumptions", "local_assumptions", "open_questions"):
        if key in parsed:
            value = parsed[key]
            if isinstance(value, list):
                summary[key] = [str(item)[:500] for item in value[:40]]
            elif isinstance(value, str):
                summary[key] = value[:1000]
    return summary, warnings

def _safe_spine_error_message(code: str) -> str:
    return {
        "provider_timeout": "Provider request timed out.",
        "provider_unavailable": "Provider request failed.",
        "provider_invalid_response": "Provider returned an invalid response.",
        "provider_error": "Provider returned an error.",
        "adventure_spine_generation_failed": "Adventure Spine generation failed.",
    }.get(code, "Adventure Spine generation failed.")

def _current_spine_artifact(
    db: Session,
    *,
    campaign_id: str,
    source_id: str,
    artifact_kind: str,
    artifact_scope_key: str,
) -> AdventureSpineArtifact | None:
    return db.scalar(
        select(AdventureSpineArtifact).where(
            AdventureSpineArtifact.campaign_id == campaign_id,
            AdventureSpineArtifact.source_id == source_id,
            AdventureSpineArtifact.artifact_kind == artifact_kind,
            AdventureSpineArtifact.artifact_scope_key == artifact_scope_key,
            AdventureSpineArtifact.is_current.is_(True),
        )
    )

def _stale_artifact_and_parents(db: Session, artifact_id: str, *, now: str | None = None) -> None:
    timestamp = now or utc_now_z()
    _stale_dependency_scopes_for_spine_artifact(db, artifact_id=artifact_id, now=timestamp)
    pending = [artifact_id]
    seen: set[str] = set()
    while pending:
        current_id = pending.pop()
        if current_id in seen:
            continue
        seen.add(current_id)
        parent_ids = [
            row[0]
            for row in db.execute(
                select(AdventureSpineArtifactInput.parent_artifact_id).where(
                    AdventureSpineArtifactInput.input_artifact_id == current_id,
                    AdventureSpineArtifactInput.included.is_(True),
                )
            )
        ]
        for parent_id in parent_ids:
            parent = db.get(AdventureSpineArtifact, parent_id)
            if parent is None:
                continue
            if parent.is_current and not parent.stale:
                parent.stale = True
                parent.updated_at = timestamp
            pending.append(parent.id)

def _stale_parents_for_omitted_scope(db: Session, *, source_id: str, input_scope_key: str, now: str | None = None) -> None:
    timestamp = now or utc_now_z()
    _stale_dependency_scopes_for_omitted_input(db, source_id=source_id, input_scope_key=input_scope_key, now=timestamp)
    parent_ids = [
        row[0]
        for row in db.execute(
            select(AdventureSpineArtifactInput.parent_artifact_id).where(
                AdventureSpineArtifactInput.source_id == source_id,
                AdventureSpineArtifactInput.input_scope_key == input_scope_key,
                AdventureSpineArtifactInput.included.is_(False),
            )
        )
    ]
    for parent_id in parent_ids:
        parent = db.get(AdventureSpineArtifact, parent_id)
        if parent is None:
            continue
        if parent.is_current and not parent.stale:
            parent.stale = True
            parent.updated_at = timestamp
        _stale_artifact_and_parents(db, parent.id, now=timestamp)

def _replace_spine_artifact_inputs(
    db: Session,
    *,
    parent: AdventureSpineArtifact,
    input_records: list[dict[str, object]],
    now: str,
) -> None:
    db.execute(delete(AdventureSpineArtifactInput).where(AdventureSpineArtifactInput.parent_artifact_id == parent.id))
    for index, record in enumerate(input_records):
        db.add(
            AdventureSpineArtifactInput(
                id=_new_id(),
                campaign_id=parent.campaign_id,
                source_id=parent.source_id,
                parent_artifact_id=parent.id,
                input_artifact_id=str(record["input_artifact_id"]) if record.get("input_artifact_id") else None,
                input_scope_key=str(record["input_scope_key"]),
                input_hash=str(record["input_hash"]) if record.get("input_hash") else None,
                input_kind=str(record.get("input_kind") or "unknown"),
                input_review_status=str(record["input_review_status"]) if record.get("input_review_status") else None,
                input_usability_state=str(record.get("input_usability_state") or "unknown"),
                input_coverage_json=_json_dump(record.get("input_coverage") if isinstance(record.get("input_coverage"), dict) else {}),
                input_order=index,
                included=bool(record.get("included", True)),
                omission_reason=str(record["omission_reason"]) if record.get("omission_reason") else None,
                created_at=now,
            )
        )

def record_spine_artifact_success(
    db: Session,
    *,
    source: AdventureSource,
    artifact_kind: str,
    artifact_scope_key: str,
    input_hash: str,
    provider_profile_id: str,
    provider_profile_hash: str,
    prompt_version: str,
    schema_version: str,
    source_section_id: str | None,
    llm_run_id: str,
    source_refs: list[dict[str, object]],
    summary: dict[str, object],
    warnings: list[dict[str, object]],
    input_records: list[dict[str, object]],
) -> AdventureSpineArtifact:
    now = utc_now_z()
    current = _current_spine_artifact(
        db,
        campaign_id=source.campaign_id,
        source_id=source.id,
        artifact_kind=artifact_kind,
        artifact_scope_key=artifact_scope_key,
    )
    artifact = db.scalar(
        select(AdventureSpineArtifact).where(
            AdventureSpineArtifact.campaign_id == source.campaign_id,
            AdventureSpineArtifact.source_id == source.id,
            AdventureSpineArtifact.artifact_kind == artifact_kind,
            AdventureSpineArtifact.artifact_scope_key == artifact_scope_key,
            AdventureSpineArtifact.input_hash == input_hash,
        )
    )
    if artifact is None:
        artifact = AdventureSpineArtifact(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:adventure-spine:{source.campaign_id}:{source.id}:{artifact_kind}:{artifact_scope_key}:{input_hash}")),
            campaign_id=source.campaign_id,
            source_id=source.id,
            source_section_id=source_section_id,
            artifact_kind=artifact_kind,
            artifact_scope_key=artifact_scope_key,
            input_hash=input_hash,
            provider_profile_hash=provider_profile_hash,
            prompt_version=prompt_version,
            schema_version=schema_version,
            created_at=now,
            updated_at=now,
            is_current=False,
        )
        db.add(artifact)
        db.flush()
    if current is not None and current.id != artifact.id:
        current.is_current = False
        current.superseded_at = now
        current.updated_at = now
        _stale_artifact_and_parents(db, current.id, now=now)
    artifact.source_section_id = source_section_id
    artifact.llm_run_id = llm_run_id
    artifact.provider_profile_id = provider_profile_id
    artifact.review_status = "generated"
    artifact.stale = False
    artifact.is_current = True
    artifact.superseded_at = None
    artifact.provider_profile_hash = provider_profile_hash
    artifact.prompt_version = prompt_version
    artifact.schema_version = schema_version
    artifact.source_refs_json = _json_dump(source_refs)
    artifact.summary_json = _json_dump(summary)
    artifact.warnings_json = _json_dump(warnings)
    artifact.last_error_code = None
    artifact.last_error_message = None
    artifact.last_failed_run_id = None
    artifact.updated_at = now
    _replace_spine_artifact_inputs(db, parent=artifact, input_records=input_records, now=now)
    db.flush()
    _stale_parents_for_omitted_scope(db, source_id=source.id, input_scope_key=artifact_scope_key, now=now)
    _stale_dependency_scopes_for_omitted_input(db, source_id=source.id, input_scope_key=artifact_scope_key, now=now)
    return artifact

def record_spine_artifact_failure_with_existing_current(
    db: Session,
    *,
    current: AdventureSpineArtifact,
    run_id: str,
    code: str,
) -> AdventureSpineArtifact:
    current.last_error_code = code
    current.last_error_message = _safe_spine_error_message(code)
    current.last_failed_run_id = run_id
    current.updated_at = utc_now_z()
    db.flush()
    return current

def record_spine_artifact_failure_without_usable_current(
    db: Session,
    *,
    source: AdventureSource,
    artifact_kind: str,
    artifact_scope_key: str,
    input_hash: str,
    provider_profile_id: str,
    provider_profile_hash: str,
    prompt_version: str,
    schema_version: str,
    source_section_id: str | None,
    run_id: str,
    code: str,
    input_records: list[dict[str, object]],
) -> AdventureSpineArtifact:
    now = utc_now_z()
    current = _current_spine_artifact(
        db,
        campaign_id=source.campaign_id,
        source_id=source.id,
        artifact_kind=artifact_kind,
        artifact_scope_key=artifact_scope_key,
    )
    if current is None:
        current = AdventureSpineArtifact(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:adventure-spine-failed:{source.campaign_id}:{source.id}:{artifact_kind}:{artifact_scope_key}:{input_hash}")),
            campaign_id=source.campaign_id,
            source_id=source.id,
            source_section_id=source_section_id,
            artifact_kind=artifact_kind,
            artifact_scope_key=artifact_scope_key,
            input_hash=input_hash,
            provider_profile_hash=provider_profile_hash,
            prompt_version=prompt_version,
            schema_version=schema_version,
            is_current=True,
            created_at=now,
            updated_at=now,
        )
        db.add(current)
    current.source_section_id = source_section_id
    current.llm_run_id = run_id
    current.provider_profile_id = provider_profile_id
    current.review_status = "failed"
    current.stale = False
    current.last_error_code = code
    current.last_error_message = _safe_spine_error_message(code)
    current.last_failed_run_id = run_id
    current.source_refs_json = "[]"
    current.summary_json = "{}"
    current.warnings_json = "[]"
    current.input_hash = input_hash
    current.provider_profile_hash = provider_profile_hash
    current.prompt_version = prompt_version
    current.schema_version = schema_version
    current.updated_at = now
    db.flush()
    _replace_spine_artifact_inputs(db, parent=current, input_records=input_records, now=now)
    return current

def _record_spine_artifact_failure(
    db: Session,
    *,
    source: AdventureSource,
    artifact_kind: str,
    artifact_scope_key: str,
    input_hash: str,
    provider_profile_id: str,
    provider_profile_hash: str,
    prompt_version: str,
    schema_version: str,
    source_section_id: str | None,
    run_id: str,
    code: str,
    input_records: list[dict[str, object]],
) -> AdventureSpineArtifact:
    current = _current_spine_artifact(
        db,
        campaign_id=source.campaign_id,
        source_id=source.id,
        artifact_kind=artifact_kind,
        artifact_scope_key=artifact_scope_key,
    )
    if _artifact_base_usable(source, current):
        return record_spine_artifact_failure_with_existing_current(db, current=current, run_id=run_id, code=code)
    return record_spine_artifact_failure_without_usable_current(
        db,
        source=source,
        artifact_kind=artifact_kind,
        artifact_scope_key=artifact_scope_key,
        input_hash=input_hash,
        provider_profile_id=provider_profile_id,
        provider_profile_hash=provider_profile_hash,
        prompt_version=prompt_version,
        schema_version=schema_version,
        source_section_id=source_section_id,
        run_id=run_id,
        code=code,
        input_records=input_records,
    )

def _dependency_safe_error_message(code: str) -> str:
    return {
        "provider_timeout": "Provider request timed out.",
        "provider_unavailable": "Provider request failed.",
        "provider_invalid_response": "Provider returned an invalid response.",
        "provider_error": "Provider returned an error.",
        "dependency_output_exceeds_card_cap": "Provider returned too many dependency suggestions.",
        "dependency_input_exceeds_provider_cap": "Dependency input exceeded the provider context budget.",
        "adventure_dependency_generation_failed": "Adventure dependency generation failed.",
    }.get(code, "Adventure dependency generation failed.")

def _stale_dependency_scope_and_cards(db: Session, scope_id: str, *, now: str | None = None) -> None:
    timestamp = now or utc_now_z()
    scope = db.get(AdventureDependencyGenerationScope, scope_id)
    if scope is not None and not scope.stale:
        scope.stale = True
        scope.updated_at = timestamp
    for card in db.scalars(select(AdventureDependencyCard).where(AdventureDependencyCard.generation_scope_id == scope_id)):
        if not card.stale:
            card.stale = True
            card.updated_at = timestamp

def _stale_dependency_scopes_for_spine_artifact(db: Session, *, artifact_id: str, now: str | None = None) -> None:
    timestamp = now or utc_now_z()
    scope_ids = {
        row[0]
        for row in db.execute(
            select(AdventureDependencyGenerationInput.generation_scope_id).where(
                AdventureDependencyGenerationInput.input_artifact_id == artifact_id,
                AdventureDependencyGenerationInput.included.is_(True),
            )
        )
    }
    for scope_id in scope_ids:
        _stale_dependency_scope_and_cards(db, scope_id, now=timestamp)

def _stale_dependency_scopes_for_omitted_input(db: Session, *, source_id: str, input_scope_key: str, now: str | None = None) -> None:
    timestamp = now or utc_now_z()
    scope_ids = {
        row[0]
        for row in db.execute(
            select(AdventureDependencyGenerationInput.generation_scope_id).where(
                AdventureDependencyGenerationInput.source_id == source_id,
                AdventureDependencyGenerationInput.input_scope_key == input_scope_key,
                AdventureDependencyGenerationInput.included.is_(False),
            )
        )
    }
    for scope_id in scope_ids:
        _stale_dependency_scope_and_cards(db, scope_id, now=timestamp)

def _dependency_card_usability(source: AdventureSource | None, card: AdventureDependencyCard | None) -> str:
    if source is None or card is None or source.lifecycle_status != "established":
        return "not_usable"
    if card.review_status in {"dismissed", "quarantined"}:
        return "not_usable"
    if card.review_status == "reviewed" and card.stale:
        return "historical_only"
    if card.review_status == "suggested" and card.stale:
        return "cleanup_only"
    if card.review_status == "reviewed" and not card.stale:
        return "current_advisory"
    if card.review_status == "suggested" and not card.stale and card.is_current_suggestion:
        return "reviewable_suggestion"
    return "not_usable"

def _dependency_card_out(card: AdventureDependencyCard, *, source: AdventureSource | None = None) -> AdventureDependencyCardOut:
    return AdventureDependencyCardOut(
        id=card.id,
        campaign_id=card.campaign_id,
        source_id=card.source_id,
        generation_scope_id=card.generation_scope_id,
        generation_scope_key=card.generation_scope_key,
        llm_run_id=card.llm_run_id,
        fingerprint=card.fingerprint,
        version=card.version,
        is_current_suggestion=card.is_current_suggestion,
        superseded_at=card.superseded_at,
        superseded_by_card_id=card.superseded_by_card_id,
        prior_card_id=card.prior_card_id,
        related_reviewed_card_id=card.related_reviewed_card_id,
        review_status=card.review_status,
        intent=card.intent,
        direction=card.direction,
        suggested_impact=card.suggested_impact,
        confidence=card.confidence,
        stale=card.stale,
        usability=_dependency_card_usability(source, card),
        source_anchor=_json_load(card.source_anchor_json, {}),
        target_anchor=_json_load(card.target_anchor_json, {}),
        source_refs=_json_load(card.source_refs_json, []),
        explanation=card.explanation,
        gm_question=card.gm_question,
        warnings=_json_load(card.warnings_json, []),
        created_at=card.created_at,
        updated_at=card.updated_at,
    )

def _dependency_scope_out(
    scope: AdventureDependencyGenerationScope | None,
    *,
    source: AdventureSource,
    scope_key: str,
    scope_type: str,
    blocked: bool = False,
    card_count: int | None = None,
    coverage: dict[str, object] | None = None,
) -> AdventureDependencyGenerationScopeOut:
    if scope is None:
        return AdventureDependencyGenerationScopeOut(
            source_id=source.id,
            generation_scope_key=scope_key,
            scope_type=scope_type,
            status="blocked" if blocked else "not_run",
            coverage=coverage or {},
        )
    count = int(card_count or 0)
    status = "stale" if scope.stale or source.lifecycle_status != "established" else scope.run_status
    latest_failed = None
    if scope.last_error_code:
        latest_failed = {"code": scope.last_error_code, "message": scope.last_error_message, "run_id": scope.last_failed_run_id}
    return AdventureDependencyGenerationScopeOut(
        id=scope.id,
        source_id=scope.source_id,
        generation_scope_key=scope.generation_scope_key,
        scope_type=scope.scope_type,
        status=status,
        stale=scope.stale,
        zero_card_success=scope.zero_card_success,
        card_count=int(count or 0),
        input_hash=scope.input_hash,
        provider_profile_hash=scope.provider_profile_hash,
        safe_error_code=scope.safe_error_code,
        safe_error_message=scope.safe_error_message,
        latest_failed=latest_failed,
        coverage=_json_load(scope.coverage_json, {}),
        updated_at=scope.updated_at,
    )

def _replace_dependency_scope_inputs(
    db: Session,
    *,
    scope: AdventureDependencyGenerationScope,
    input_records: list[dict[str, object]],
    now: str,
) -> None:
    db.execute(delete(AdventureDependencyGenerationInput).where(AdventureDependencyGenerationInput.generation_scope_id == scope.id))
    for index, record in enumerate(input_records):
        db.add(
            AdventureDependencyGenerationInput(
                id=_new_id(),
                campaign_id=scope.campaign_id,
                source_id=scope.source_id,
                generation_scope_id=scope.id,
                input_artifact_id=str(record["input_artifact_id"]) if record.get("input_artifact_id") else None,
                input_scope_key=str(record["input_scope_key"]),
                input_hash=str(record["input_hash"]) if record.get("input_hash") else None,
                input_kind=str(record.get("input_kind") or "unknown"),
                input_review_status=str(record["input_review_status"]) if record.get("input_review_status") else None,
                input_usability_state=str(record.get("input_usability_state") or "unknown"),
                input_coverage_json=_json_dump(record.get("input_coverage") if isinstance(record.get("input_coverage"), dict) else {}),
                input_order=index,
                included=bool(record.get("included", True)),
                omission_reason=str(record["omission_reason"]) if record.get("omission_reason") else None,
                created_at=now,
            )
        )

def _current_dependency_scope(db: Session, *, source_id: str, scope_key: str) -> AdventureDependencyGenerationScope | None:
    return db.scalar(
        select(AdventureDependencyGenerationScope).where(
            AdventureDependencyGenerationScope.source_id == source_id,
            AdventureDependencyGenerationScope.generation_scope_key == scope_key,
            AdventureDependencyGenerationScope.is_current.is_(True),
        )
    )

def _record_dependency_scope_success(
    db: Session,
    *,
    source: AdventureSource,
    scope_key: str,
    scope_type: str,
    input_hash: str,
    provider_profile_id: str,
    provider_profile_hash: str,
    prompt_version: str,
    schema_version: str,
    run_id: str,
    card_count: int,
    coverage: dict[str, object],
    input_records: list[dict[str, object]],
) -> AdventureDependencyGenerationScope:
    now = utc_now_z()
    current = _current_dependency_scope(db, source_id=source.id, scope_key=scope_key)
    if current is not None and current.input_hash != input_hash:
        current.is_current = False
        current.superseded_at = now
        current.updated_at = now
    elif current is not None:
        scope = current
        scope.llm_run_id = run_id
        scope.provider_profile_id = provider_profile_id
        scope.provider_profile_hash = provider_profile_hash
        scope.prompt_version = prompt_version
        scope.schema_version = schema_version
        scope.run_status = "succeeded_with_cards" if card_count else "succeeded_zero_cards"
        scope.zero_card_success = card_count == 0
        scope.stale = False
        scope.safe_error_code = None
        scope.safe_error_message = None
        scope.last_error_code = None
        scope.last_error_message = None
        scope.last_failed_run_id = None
        scope.coverage_json = _json_dump(coverage)
        scope.updated_at = now
        _replace_dependency_scope_inputs(db, scope=scope, input_records=input_records, now=now)
        return scope
    scope = AdventureDependencyGenerationScope(
        id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:adventure-dependency-scope:{source.campaign_id}:{source.id}:{scope_key}:{input_hash}")),
        campaign_id=source.campaign_id,
        source_id=source.id,
        llm_run_id=run_id,
        provider_profile_id=provider_profile_id,
        generation_scope_key=scope_key,
        scope_type=scope_type,
        input_hash=input_hash,
        provider_profile_hash=provider_profile_hash,
        prompt_version=prompt_version,
        schema_version=schema_version,
        run_status="succeeded_with_cards" if card_count else "succeeded_zero_cards",
        zero_card_success=card_count == 0,
        stale=False,
        is_current=True,
        coverage_json=_json_dump(coverage),
        created_at=now,
        updated_at=now,
    )
    db.add(scope)
    db.flush()
    _replace_dependency_scope_inputs(db, scope=scope, input_records=input_records, now=now)
    return scope

def _record_dependency_scope_failure(
    db: Session,
    *,
    source: AdventureSource,
    scope_key: str,
    scope_type: str,
    input_hash: str,
    provider_profile_id: str,
    provider_profile_hash: str,
    prompt_version: str,
    schema_version: str,
    run_id: str,
    code: str,
    coverage: dict[str, object],
    input_records: list[dict[str, object]],
) -> AdventureDependencyGenerationScope:
    now = utc_now_z()
    current = _current_dependency_scope(db, source_id=source.id, scope_key=scope_key)
    if current is not None and current.run_status != "failed" and not current.stale:
        current.last_error_code = code
        current.last_error_message = _dependency_safe_error_message(code)
        current.last_failed_run_id = run_id
        current.updated_at = now
        db.flush()
        return current
    if current is not None:
        current.is_current = False
        current.superseded_at = now
        current.updated_at = now
    scope = AdventureDependencyGenerationScope(
        id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:adventure-dependency-scope-failed:{source.campaign_id}:{source.id}:{scope_key}:{input_hash}")),
        campaign_id=source.campaign_id,
        source_id=source.id,
        llm_run_id=run_id,
        provider_profile_id=provider_profile_id,
        generation_scope_key=scope_key,
        scope_type=scope_type,
        input_hash=input_hash,
        provider_profile_hash=provider_profile_hash,
        prompt_version=prompt_version,
        schema_version=schema_version,
        run_status="failed",
        zero_card_success=False,
        stale=False,
        is_current=True,
        safe_error_code=code,
        safe_error_message=_dependency_safe_error_message(code),
        coverage_json=_json_dump(coverage),
        created_at=now,
        updated_at=now,
    )
    db.add(scope)
    db.flush()
    _replace_dependency_scope_inputs(db, scope=scope, input_records=input_records, now=now)
    return scope

def _spine_artifacts_for_source(db: Session, source_id: str) -> list[AdventureSpineArtifact]:
    return list(
        db.scalars(
            select(AdventureSpineArtifact)
            .where(AdventureSpineArtifact.source_id == source_id, AdventureSpineArtifact.is_current.is_(True))
            .order_by(AdventureSpineArtifact.artifact_kind, AdventureSpineArtifact.artifact_scope_key)
        )
    )

def _spine_sections_for_source(db: Session, source_id: str) -> list[AdventureSourceSection]:
    return list(
        db.scalars(
            select(AdventureSourceSection)
            .where(AdventureSourceSection.source_id == source_id)
            .order_by(AdventureSourceSection.order_index, AdventureSourceSection.id)
        )
    )

def _rollup_slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).casefold()
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")
    if slug:
        return slug[:48]
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]

def _spine_effective_caps(profile: LlmProviderProfile) -> dict[str, int]:
    capabilities = _json_load(profile.capabilities_json, {})
    prompt_chars = ROLLUP_DEFAULT_PROMPT_CHARS
    if isinstance(capabilities, dict):
        for key in ("max_prompt_chars", "context_chars"):
            try:
                if capabilities.get(key):
                    prompt_chars = min(prompt_chars, int(capabilities[key]))
            except (TypeError, ValueError):
                continue
        for key in ("max_context_tokens", "context_window"):
            try:
                if capabilities.get(key):
                    prompt_chars = min(prompt_chars, max(4000, int(capabilities[key]) * 3))
            except (TypeError, ValueError):
                continue
    return {
        "prompt_chars": prompt_chars,
        "group_inputs": ROLLUP_DEFAULT_GROUP_INPUTS,
        "module_inputs": _rollup_default_module_inputs(),
    }

def _eligible_spine_section(source: AdventureSource, section: AdventureSourceSection) -> tuple[bool, str]:
    if source.lifecycle_status != "established":
        return False, "source_not_established"
    if section.review_status != "reviewed":
        return False, "section_not_reviewed"
    if _adventure_blocking_flags(section):
        return False, "section_blocking_flags"
    return True, "eligible"

def _current_artifacts_by_scope(db: Session, source_id: str, artifact_kind: str) -> dict[str, AdventureSpineArtifact]:
    return {
        artifact.artifact_scope_key: artifact
        for artifact in db.scalars(
            select(AdventureSpineArtifact).where(
                AdventureSpineArtifact.source_id == source_id,
                AdventureSpineArtifact.artifact_kind == artifact_kind,
                AdventureSpineArtifact.is_current.is_(True),
            )
        )
    }

def _artifact_summary_chars(artifact: AdventureSpineArtifact) -> int:
    return len(artifact.summary_json or "") + len(artifact.warnings_json or "") + len(artifact.source_refs_json or "")

def _input_record_for_artifact(
    artifact: AdventureSpineArtifact,
    *,
    included: bool,
    usability_state: str,
    order: int,
    omission_reason: str | None = None,
) -> dict[str, object]:
    return {
        "_artifact": artifact,
        "input_artifact_id": artifact.id,
        "input_scope_key": artifact.artifact_scope_key,
        "input_hash": artifact.input_hash,
        "input_kind": artifact.artifact_kind,
        "input_review_status": artifact.review_status,
        "input_usability_state": usability_state,
        "input_coverage": (_json_load(artifact.summary_json, {}).get("coverage") if isinstance(_json_load(artifact.summary_json, {}), dict) else {}) or {},
        "included": included,
        "omission_reason": omission_reason,
        "input_order": order,
    }

def _omitted_input_record(
    *,
    scope_key: str,
    input_kind: str,
    reason: str,
    order: int,
    review_status: str | None = None,
) -> dict[str, object]:
    return {
        "input_artifact_id": None,
        "input_scope_key": scope_key,
        "input_hash": None,
        "input_kind": input_kind,
        "input_review_status": review_status,
        "input_usability_state": reason,
        "input_coverage": {},
        "included": False,
        "omission_reason": reason,
        "input_order": order,
    }

def _coverage_from_records(records: list[dict[str, object]]) -> dict[str, object]:
    counts = {
        "included": 0,
        "generated": 0,
        "reviewed": 0,
        "stale_omitted": 0,
        "quarantined_omitted": 0,
        "failed_omitted": 0,
        "missing_omitted": 0,
        "blocking_omitted": 0,
        "other_omitted": 0,
    }
    for record in records:
        if record.get("included"):
            counts["included"] += 1
            if record.get("input_review_status") == "reviewed":
                counts["reviewed"] += 1
            else:
                counts["generated"] += 1
            continue
        reason = str(record.get("omission_reason") or record.get("input_usability_state") or "other")
        if "stale" in reason:
            counts["stale_omitted"] += 1
        elif "quarantined" in reason:
            counts["quarantined_omitted"] += 1
        elif "failed" in reason:
            counts["failed_omitted"] += 1
        elif "missing" in reason:
            counts["missing_omitted"] += 1
        elif "blocking" in reason or "not_reviewed" in reason or "not_established" in reason:
            counts["blocking_omitted"] += 1
        else:
            counts["other_omitted"] += 1
    omitted = sum(value for key, value in counts.items() if key.endswith("_omitted"))
    return {"state": "partial" if omitted else "complete", "counts": counts}

def _input_hash_for_rollup(
    *,
    source: AdventureSource,
    artifact_kind: str,
    scope_key: str,
    provider_profile_hash: str,
    prompt_version: str,
    schema_version: str,
    caps: dict[str, int],
    records: list[dict[str, object]],
    plan_hash: str | None = None,
) -> str:
    payload = {
        "artifactKind": artifact_kind,
        "scopeKey": scope_key,
        "sourceId": source.id,
        "sourceHash": source.source_hash,
        "sourceLifecycle": source.lifecycle_status,
        "importRevision": source.import_revision,
        "providerProfileHash": provider_profile_hash,
        "promptVersion": prompt_version,
        "schemaVersion": schema_version,
        "groupingPolicyVersion": ROLLUP_GROUPING_POLICY_VERSION,
        "effectiveCaps": caps,
        "planHash": plan_hash,
        "inputs": [
            {
                "scope": record.get("input_scope_key"),
                "artifactId": record.get("input_artifact_id"),
                "inputHash": record.get("input_hash"),
                "kind": record.get("input_kind"),
                "reviewStatus": record.get("input_review_status"),
                "usability": record.get("input_usability_state"),
                "included": bool(record.get("included")),
                "omissionReason": record.get("omission_reason"),
                "coverage": record.get("input_coverage"),
            }
            for record in records
        ],
    }
    return hashlib.sha256(_json_dump(payload).encode("utf-8")).hexdigest()

def _rollup_source_refs(records: list[dict[str, object]]) -> list[dict[str, object]]:
    refs: list[dict[str, object]] = []
    for record in records:
        if not record.get("included") or not record.get("input_artifact_id"):
            continue
        refs.append(
            {
                "kind": "adventure_spine_artifact",
                "artifactId": record["input_artifact_id"],
                "artifactScopeKey": record["input_scope_key"],
                "artifactKind": record["input_kind"],
                "inputHash": record["input_hash"],
                "adventureForesight": True,
                "notCampaignTruth": True,
            }
        )
    return refs

def _build_group_rollup_plan(
    db: Session,
    *,
    source: AdventureSource,
    provider_profile_hash: str,
    caps: dict[str, int],
) -> list[dict[str, object]]:
    sections = _spine_sections_for_source(db, source.id)
    section_artifacts = _current_artifacts_by_scope(db, source.id, "section_summary")
    grouped: dict[str, dict[str, object]] = {}
    for section in sections:
        heading_path = _adventure_heading_path(section) or [section.heading]
        label = heading_path[0] if heading_path else section.heading
        if section.block_type == "appendix_reference":
            label = f"Appendix: {label}"
        order_index = section.order_index
        group = grouped.setdefault(
            label,
            {"label": label, "source_order": order_index, "sections": []},
        )
        group["source_order"] = min(int(group["source_order"]), order_index)
        group["sections"].append(section)
    planned: list[dict[str, object]] = []
    for group in sorted(grouped.values(), key=lambda item: (int(item["source_order"]), str(item["label"]))):
        records: list[dict[str, object]] = []
        for order, section in enumerate(group["sections"]):
            scope_key = _section_scope_key(section.id)
            artifact = section_artifacts.get(scope_key)
            if artifact is not None and _artifact_base_usable(source, artifact):
                records.append(_input_record_for_artifact(artifact, included=True, usability_state="usable", order=order))
                continue
            eligible, reason = _eligible_spine_section(source, section)
            omission_reason = reason if not eligible else "section_summary_missing"
            if artifact is not None:
                if artifact.stale:
                    omission_reason = "section_summary_stale"
                elif artifact.review_status == "quarantined":
                    omission_reason = "section_summary_quarantined"
                elif artifact.review_status == "failed":
                    omission_reason = "section_summary_failed"
                else:
                    omission_reason = "section_summary_not_usable"
                records.append(
                    _input_record_for_artifact(
                        artifact,
                        included=False,
                        usability_state=omission_reason,
                        order=order,
                        omission_reason=omission_reason,
                    )
                )
            else:
                records.append(_omitted_input_record(scope_key=scope_key, input_kind="section_summary", reason=omission_reason, order=order, review_status=section.review_status))
        included: list[dict[str, object]] = []
        chunk_index = 1
        chunk_chars = 0
        chunk_records: list[dict[str, object]] = []

        def flush_chunk() -> None:
            nonlocal chunk_index, chunk_chars, chunk_records
            if not chunk_records:
                return
            source_order = int(group["source_order"])
            label = str(group["label"])
            suffix = f":part{chunk_index:02d}" if chunk_index > 1 or len(included) < sum(1 for record in records if record.get("included")) else ""
            scope_key = f"group:{source_order:04d}:{_rollup_slug(label)}{suffix}"
            coverage = _coverage_from_records(chunk_records)
            input_hash = _input_hash_for_rollup(
                source=source,
                artifact_kind="chapter_summary",
                scope_key=scope_key,
                provider_profile_hash=provider_profile_hash,
                prompt_version=ADVENTURE_SPINE_ROLLUP_GROUP_PROMPT_VERSION,
                schema_version=ADVENTURE_SPINE_ROLLUP_GROUP_SCHEMA_VERSION,
                caps=caps,
                records=chunk_records,
            )
            planned.append(
                {
                    "artifact_kind": "chapter_summary",
                    "task_kind": ADVENTURE_SPINE_ROLLUP_GROUP_TASK,
                    "prompt_version": ADVENTURE_SPINE_ROLLUP_GROUP_PROMPT_VERSION,
                    "schema_version": ADVENTURE_SPINE_ROLLUP_GROUP_SCHEMA_VERSION,
                    "scope_key": scope_key,
                    "label": label if not suffix else f"{label} {suffix.rsplit(':', 1)[-1]}",
                    "input_hash": input_hash,
                    "records": chunk_records,
                    "coverage": coverage,
                    "source_refs": _rollup_source_refs(chunk_records),
                    "blocked": not any(record.get("included") for record in chunk_records),
                }
            )
            chunk_index += 1
            chunk_chars = 0
            chunk_records = []

        for record in records:
            artifact = section_artifacts.get(str(record["input_scope_key"]))
            record_chars = _artifact_summary_chars(artifact) if record.get("included") and artifact else 200
            if record.get("included"):
                included.append(record)
            if record_chars > caps["prompt_chars"]:
                planned.append(
                    {
                        "artifact_kind": "chapter_summary",
                        "task_kind": ADVENTURE_SPINE_ROLLUP_GROUP_TASK,
                        "prompt_version": ADVENTURE_SPINE_ROLLUP_GROUP_PROMPT_VERSION,
                        "schema_version": ADVENTURE_SPINE_ROLLUP_GROUP_SCHEMA_VERSION,
                        "scope_key": f"group:{int(group['source_order']):04d}:{_rollup_slug(str(group['label']))}:blocked{len(planned)+1:02d}",
                        "label": str(group["label"]),
                        "input_hash": hashlib.sha256(f"{source.id}:{record['input_scope_key']}:blocked".encode("utf-8")).hexdigest(),
                        "records": [record],
                        "coverage": _coverage_from_records([record]),
                        "source_refs": [],
                        "blocked": True,
                        "block_reason": "rollup_input_exceeds_provider_cap_even_after_split",
                    }
                )
                continue
            if (
                chunk_records
                and (len([item for item in chunk_records if item.get("included")]) >= caps["group_inputs"] or chunk_chars + record_chars > caps["prompt_chars"])
            ):
                flush_chunk()
            chunk_records.append(record)
            chunk_chars += record_chars
        flush_chunk()
    return planned

def _plan_hash(items: list[dict[str, object]], *, caps: dict[str, int], mode: str) -> str:
    payload = {
        "mode": mode,
        "caps": caps,
        "policy": ROLLUP_GROUPING_POLICY_VERSION,
        "items": [
            {
                "scope": item.get("scope_key"),
                "inputHash": item.get("input_hash"),
                "coverage": item.get("coverage"),
            }
            for item in items
        ],
    }
    return hashlib.sha256(_json_dump(payload).encode("utf-8")).hexdigest()

def _build_part_rollup_plan(
    db: Session,
    *,
    source: AdventureSource,
    provider_profile_hash: str,
    caps: dict[str, int],
    group_plan: list[dict[str, object]] | None = None,
) -> list[dict[str, object]]:
    group_plan = group_plan if group_plan is not None else _build_group_rollup_plan(db, source=source, provider_profile_hash=provider_profile_hash, caps=caps)
    group_artifacts = _current_artifacts_by_scope(db, source.id, "chapter_summary")
    usable_groups: list[AdventureSpineArtifact] = []
    for item in group_plan:
        artifact = group_artifacts.get(str(item["scope_key"]))
        if artifact is not None and _artifact_base_usable(source, artifact):
            usable_groups.append(artifact)
    if len(usable_groups) <= caps["module_inputs"]:
        return []
    plan_hash = _plan_hash(
        [{"scope_key": artifact.artifact_scope_key, "input_hash": artifact.input_hash, "coverage": _json_load(artifact.summary_json, {}).get("coverage", {})} for artifact in usable_groups],
        caps=caps,
        mode="part",
    )
    planned: list[dict[str, object]] = []
    for index in range(0, len(usable_groups), caps["module_inputs"]):
        chunk = usable_groups[index : index + caps["module_inputs"]]
        records = [
            _input_record_for_artifact(artifact, included=True, usability_state="usable", order=order)
            for order, artifact in enumerate(chunk)
        ]
        scope_key = f"part:{plan_hash[:12]}:{(index // caps['module_inputs']) + 1:02d}"
        coverage = _coverage_from_records(records)
        input_hash = _input_hash_for_rollup(
            source=source,
            artifact_kind="part_summary",
            scope_key=scope_key,
            provider_profile_hash=provider_profile_hash,
            prompt_version=ADVENTURE_SPINE_ROLLUP_PART_PROMPT_VERSION,
            schema_version=ADVENTURE_SPINE_ROLLUP_PART_SCHEMA_VERSION,
            caps=caps,
            records=records,
            plan_hash=plan_hash,
        )
        planned.append(
            {
                "artifact_kind": "part_summary",
                "task_kind": ADVENTURE_SPINE_ROLLUP_PART_TASK,
                "prompt_version": ADVENTURE_SPINE_ROLLUP_PART_PROMPT_VERSION,
                "schema_version": ADVENTURE_SPINE_ROLLUP_PART_SCHEMA_VERSION,
                "scope_key": scope_key,
                "label": f"Module rollup part {(index // caps['module_inputs']) + 1}",
                "input_hash": input_hash,
                "records": records,
                "coverage": coverage,
                "source_refs": _rollup_source_refs(records),
                "blocked": False,
                "plan_hash": plan_hash,
            }
        )
    return planned

def _build_module_rollup_plan(
    db: Session,
    *,
    source: AdventureSource,
    provider_profile_hash: str,
    caps: dict[str, int],
    group_plan: list[dict[str, object]] | None = None,
    part_plan: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    group_plan = group_plan if group_plan is not None else _build_group_rollup_plan(db, source=source, provider_profile_hash=provider_profile_hash, caps=caps)
    group_artifacts = _current_artifacts_by_scope(db, source.id, "chapter_summary")
    usable_groups = [artifact for item in group_plan if (artifact := group_artifacts.get(str(item["scope_key"]))) is not None and _artifact_base_usable(source, artifact)]
    if len(usable_groups) > caps["module_inputs"]:
        part_plan = part_plan if part_plan is not None else _build_part_rollup_plan(db, source=source, provider_profile_hash=provider_profile_hash, caps=caps, group_plan=group_plan)
        part_artifacts = _current_artifacts_by_scope(db, source.id, "part_summary")
        records: list[dict[str, object]] = []
        for order, item in enumerate(part_plan):
            artifact = part_artifacts.get(str(item["scope_key"]))
            if artifact is not None and _artifact_base_usable(source, artifact):
                records.append(_input_record_for_artifact(artifact, included=True, usability_state="usable", order=order))
            else:
                reason = "part_summary_missing"
                if artifact is not None:
                    reason = "part_summary_stale" if artifact.stale else f"part_summary_{artifact.review_status}"
                    records.append(_input_record_for_artifact(artifact, included=False, usability_state=reason, order=order, omission_reason=reason))
                else:
                    records.append(_omitted_input_record(scope_key=str(item["scope_key"]), input_kind="part_summary", reason=reason, order=order))
        if len(part_plan) > caps["module_inputs"]:
            blocked = True
            block_reason = "module_rollup_overflow_requires_followup_split"
        else:
            blocked = not records or any(not record.get("included") for record in records)
            block_reason = "module_rollup_parts_not_current" if blocked else None
    else:
        records = []
        for order, item in enumerate(group_plan):
            artifact = group_artifacts.get(str(item["scope_key"]))
            if artifact is not None and _artifact_base_usable(source, artifact):
                records.append(_input_record_for_artifact(artifact, included=True, usability_state="usable", order=order))
            else:
                reason = "group_summary_missing"
                if artifact is not None:
                    reason = "group_summary_stale" if artifact.stale else f"group_summary_{artifact.review_status}"
                    records.append(_input_record_for_artifact(artifact, included=False, usability_state=reason, order=order, omission_reason=reason))
                else:
                    records.append(_omitted_input_record(scope_key=str(item["scope_key"]), input_kind="chapter_summary", reason=reason, order=order))
        blocked = not any(record.get("included") for record in records)
        block_reason = "module_spine_no_usable_inputs" if blocked else None
    plan_hash = _plan_hash([{"scope_key": record["input_scope_key"], "input_hash": record.get("input_hash"), "coverage": record.get("input_coverage")} for record in records], caps=caps, mode="module")
    coverage = _coverage_from_records(records)
    input_hash = _input_hash_for_rollup(
        source=source,
        artifact_kind="module_spine",
        scope_key="module",
        provider_profile_hash=provider_profile_hash,
        prompt_version=ADVENTURE_SPINE_MODULE_PROMPT_VERSION,
        schema_version=ADVENTURE_SPINE_MODULE_SCHEMA_VERSION,
        caps=caps,
        records=records,
        plan_hash=plan_hash,
    )
    return {
        "artifact_kind": "module_spine",
        "task_kind": ADVENTURE_SPINE_MODULE_TASK,
        "prompt_version": ADVENTURE_SPINE_MODULE_PROMPT_VERSION,
        "schema_version": ADVENTURE_SPINE_MODULE_SCHEMA_VERSION,
        "scope_key": "module",
        "label": "Module Spine",
        "input_hash": input_hash,
        "records": records,
        "coverage": coverage,
        "source_refs": _rollup_source_refs(records),
        "blocked": blocked,
        "block_reason": block_reason,
        "plan_hash": plan_hash,
    }

def _spine_underlying_sections(db: Session, artifact: AdventureSpineArtifact, *, seen: set[str] | None = None) -> list[AdventureSourceSection]:
    seen = seen or set()
    if artifact.id in seen:
        return []
    seen.add(artifact.id)
    if artifact.source_section_id:
        section = db.get(AdventureSourceSection, artifact.source_section_id)
        return [section] if section is not None else []
    sections: list[AdventureSourceSection] = []
    for input_row in db.scalars(
        select(AdventureSpineArtifactInput).where(
            AdventureSpineArtifactInput.parent_artifact_id == artifact.id,
            AdventureSpineArtifactInput.included.is_(True),
            AdventureSpineArtifactInput.input_artifact_id.is_not(None),
        ).order_by(AdventureSpineArtifactInput.input_order)
    ):
        child = db.get(AdventureSpineArtifact, input_row.input_artifact_id)
        if child is not None:
            sections.extend(_spine_underlying_sections(db, child, seen=seen))
    by_id: dict[str, AdventureSourceSection] = {}
    for section in sections:
        by_id.setdefault(section.id, section)
    return list(by_id.values())

def _dependency_anchor_option(db: Session, artifact: AdventureSpineArtifact) -> dict[str, object]:
    sections = _spine_underlying_sections(db, artifact)
    return {
        "artifact_scope_key": artifact.artifact_scope_key,
        "artifact_id": artifact.id,
        "artifact_kind": artifact.artifact_kind,
        "label": artifact.artifact_scope_key,
        "section_ids": [section.id for section in sections],
        "heading_paths": [_adventure_heading_path(section) for section in sections],
    }

def _dependency_prompt_summary(summary: dict[str, object]) -> dict[str, object]:
    return {
        key: value
        for key, value in summary.items()
        if key in {"summary", "confidence", "items", "future_relevant_elements", "recurring_entities", "major_arcs", "module_assumptions", "local_assumptions", "open_questions", "coverage", "rollup_label"}
    }

def _input_hash_for_dependency_scope(
    *,
    source: AdventureSource,
    scope_key: str,
    scope_type: str,
    provider_profile_hash: str,
    caps: dict[str, int],
    records: list[dict[str, object]],
) -> str:
    payload = {
        "kind": "adventure_dependency_generation_scope",
        "sourceId": source.id,
        "sourceHash": source.source_hash,
        "sourceLifecycle": source.lifecycle_status,
        "importRevision": source.import_revision,
        "scopeKey": scope_key,
        "scopeType": scope_type,
        "providerProfileHash": provider_profile_hash,
        "promptVersion": ADVENTURE_DEPENDENCY_PROMPT_VERSION,
        "schemaVersion": ADVENTURE_DEPENDENCY_SCHEMA_VERSION,
        "caps": caps,
        "inputs": [
            {
                "scope": record.get("input_scope_key"),
                "artifactId": record.get("input_artifact_id"),
                "inputHash": record.get("input_hash"),
                "kind": record.get("input_kind"),
                "reviewStatus": record.get("input_review_status"),
                "usability": record.get("input_usability_state"),
                "included": bool(record.get("included")),
                "omissionReason": record.get("omission_reason"),
                "coverage": record.get("input_coverage"),
            }
            for record in records
        ],
    }
    return hashlib.sha256(_json_dump(payload).encode("utf-8")).hexdigest()

def _build_dependency_generation_plan(
    db: Session,
    *,
    source: AdventureSource,
    provider_profile_hash: str,
    caps: dict[str, int],
) -> list[dict[str, object]]:
    module_artifact = _current_spine_artifact(
        db,
        campaign_id=source.campaign_id,
        source_id=source.id,
        artifact_kind="module_spine",
        artifact_scope_key="module",
    )
    group_plan = _build_group_rollup_plan(db, source=source, provider_profile_hash=provider_profile_hash, caps=caps)
    group_artifacts = _current_artifacts_by_scope(db, source.id, "chapter_summary")
    section_artifacts = _current_artifacts_by_scope(db, source.id, "section_summary")
    planned: list[dict[str, object]] = []
    module_record = (
        _input_record_for_artifact(module_artifact, included=True, usability_state="usable", order=0)
        if module_artifact is not None and _artifact_base_usable(source, module_artifact)
        else _omitted_input_record(scope_key="module", input_kind="module_spine", reason="module_spine_missing_or_not_usable", order=0)
    )

    all_group_records: list[dict[str, object]] = []
    for order, item in enumerate(group_plan):
        group_artifact = group_artifacts.get(str(item["scope_key"]))
        if group_artifact is not None and _artifact_base_usable(source, group_artifact):
            all_group_records.append(_input_record_for_artifact(group_artifact, included=True, usability_state="usable", order=order + 1))
        else:
            reason = "group_summary_missing"
            if group_artifact is not None:
                reason = "group_summary_stale" if group_artifact.stale else f"group_summary_{group_artifact.review_status}"
            all_group_records.append(_omitted_input_record(scope_key=str(item["scope_key"]), input_kind="chapter_summary", reason=reason, order=order + 1))

        records = [module_record]
        if group_artifact is not None and _artifact_base_usable(source, group_artifact):
            records.append(_input_record_for_artifact(group_artifact, included=True, usability_state="usable", order=1))
        else:
            records.append(_omitted_input_record(scope_key=str(item["scope_key"]), input_kind="chapter_summary", reason="group_summary_missing_or_not_usable", order=1))
        for record in item["records"]:  # type: ignore[index]
            if record.get("included") and (artifact := section_artifacts.get(str(record["input_scope_key"]))) is not None and _artifact_base_usable(source, artifact):
                records.append(_input_record_for_artifact(artifact, included=True, usability_state="usable", order=len(records)))
            else:
                reason = str(record.get("omission_reason") or record.get("input_usability_state") or "section_summary_missing")
                records.append(_omitted_input_record(scope_key=str(record["input_scope_key"]), input_kind="section_summary", reason=reason, order=len(records)))
        coverage = _coverage_from_records(records)
        blocked = not (_artifact_base_usable(source, module_artifact) and group_artifact is not None and _artifact_base_usable(source, group_artifact))
        input_hash = _input_hash_for_dependency_scope(
            source=source,
            scope_key=str(item["scope_key"]),
            scope_type="group",
            provider_profile_hash=provider_profile_hash,
            caps=caps,
            records=records,
        )
        planned.append(
            {
                "scope_key": str(item["scope_key"]),
                "scope_type": "group",
                "label": str(item["label"]),
                "input_hash": input_hash,
                "records": records,
                "coverage": coverage,
                "blocked": blocked,
                "block_reason": "dependency_group_requires_module_and_group_spine" if blocked else None,
                "max_cards": DEPENDENCY_GROUP_CARD_CAP,
                "max_foreshadows": DEPENDENCY_GROUP_FORESHADOW_CAP,
            }
        )

    module_records = [module_record, *all_group_records]
    module_coverage = _coverage_from_records(module_records)
    module_blocked = not (_artifact_base_usable(source, module_artifact) and any(record.get("included") and record.get("input_kind") == "chapter_summary" for record in module_records))
    module_input_hash = _input_hash_for_dependency_scope(
        source=source,
        scope_key="module",
        scope_type="module",
        provider_profile_hash=provider_profile_hash,
        caps=caps,
        records=module_records,
    )
    planned.append(
        {
            "scope_key": "module",
            "scope_type": "module",
            "label": "Module dependency scan",
            "input_hash": module_input_hash,
            "records": module_records,
            "coverage": module_coverage,
            "blocked": module_blocked,
            "block_reason": "dependency_module_requires_module_and_group_spine" if module_blocked else None,
            "max_cards": DEPENDENCY_MODULE_CARD_CAP,
            "max_foreshadows": DEPENDENCY_MODULE_FORESHADOW_CAP,
        }
    )
    return planned

def _dependency_scope_prompt(source: AdventureSource, item: dict[str, object]) -> str:
    included = []
    anchors = []
    for record in item["records"]:  # type: ignore[index]
        if not isinstance(record, dict) or not record.get("included"):
            continue
        artifact = record.get("_artifact")
        if not isinstance(artifact, AdventureSpineArtifact):
            continue
        included.append(
            {
                "artifact_scope_key": artifact.artifact_scope_key,
                "artifact_kind": artifact.artifact_kind,
                "review_status": artifact.review_status,
                "summary": _dependency_prompt_summary(_json_load(artifact.summary_json, {})),
            }
        )
        anchors.append(record["input_scope_key"])
    return "\n".join(
        [
            "Return valid JSON only.",
            "",
            "Task: suggest sparse Adventure Dependency Cards for the provided scope.",
            "This is ADVENTURE FORESIGHT - NOT CAMPAIGN CANON.",
            "Use only the provided generated Spine summaries. Do not infer from raw adventure text or campaign canon.",
            "Every card must have a source anchor and target anchor. Target-less observations are not Dependency Cards.",
            "Keep wording conditional and advisory.",
            f"Maximum cards: {item['max_cards']}. Maximum foreshadows cards: {item['max_foreshadows']}.",
            "",
            "Required JSON shape:",
            "{",
            '  "cards": [{',
            '    "direction": "seeds|enables|unlocks|foreshadows|constrains",',
            '    "suggested_impact": "critical|important|optional|unknown",',
            '    "confidence": "low|medium|high|unknown",',
            '    "source_anchor": {"label": "short label", "artifact_scope_keys": ["INPUT_SCOPE"], "section_ids": ["SECTION_ID"]},',
            '    "target_anchor": {"label": "short label", "artifact_scope_keys": ["INPUT_SCOPE"], "section_ids": ["SECTION_ID"]},',
            '    "explanation": "why this source may affect the target",',
            '    "gm_question": "optional GM-facing review question"',
            "  }],",
            '  "warnings": [{"code": "partial_coverage|thin_input|other", "severity": "low|medium|high", "message": "warning"}]',
            "}",
            "",
            "Forbidden fields anywhere: canon_change, progress_change, prep_action, memory_evidence, must_preserve, intent, preserve, adapt, abandon, replace, canon, player_safe.",
            f"SOURCE TITLE: {source.title}",
            f"GENERATION SCOPE: {item['scope_key']}",
            f"VALID ARTIFACT_SCOPE_KEYS: {_json_dump(anchors)}",
            f"COVERAGE: {_json_dump(item.get('coverage', {}))}",
            "",
            "INPUT SUMMARIES - ADVENTURE FORESIGHT, NOT CAMPAIGN CANON",
            _json_dump(included),
        ]
    )

def _reject_dependency_authority_fields(value: object) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).strip().casefold() in DEPENDENCY_FORBIDDEN_FIELDS:
                raise ValueError("dependency output contains authority-shaped fields")
            _reject_dependency_authority_fields(child)
    elif isinstance(value, list):
        for child in value:
            _reject_dependency_authority_fields(child)

def _normalize_dependency_anchor(
    db: Session,
    raw: object,
    *,
    artifacts_by_scope: dict[str, AdventureSpineArtifact],
) -> dict[str, object]:
    if not isinstance(raw, dict):
        raise ValueError("dependency anchor must be an object")
    scopes_raw = raw.get("artifact_scope_keys", raw.get("artifactScopeKeys", raw.get("artifact_scope_key", raw.get("artifactScopeKey"))))
    if isinstance(scopes_raw, str):
        scope_keys = [scopes_raw]
    elif isinstance(scopes_raw, list):
        scope_keys = [str(item).strip() for item in scopes_raw if str(item).strip()]
    else:
        scope_keys = []
    if not scope_keys:
        raise ValueError("dependency anchor is missing artifact scope keys")
    unknown = [scope for scope in scope_keys if scope not in artifacts_by_scope]
    if unknown:
        raise ValueError("dependency anchor references an artifact outside the generation scope")
    provided_sections = raw.get("section_ids", raw.get("sectionIds", []))
    if isinstance(provided_sections, str):
        section_ids = {provided_sections}
    elif isinstance(provided_sections, list):
        section_ids = {str(item).strip() for item in provided_sections if str(item).strip()}
    else:
        section_ids = set()
    artifact_refs: list[dict[str, object]] = []
    available_sections: dict[str, AdventureSourceSection] = {}
    for scope_key in scope_keys:
        artifact = artifacts_by_scope[scope_key]
        sections = _spine_underlying_sections(db, artifact)
        for section in sections:
            available_sections[section.id] = section
        artifact_refs.append(
            {
                "artifact_id": artifact.id,
                "artifact_scope_key": artifact.artifact_scope_key,
                "artifact_kind": artifact.artifact_kind,
            }
        )
    if not section_ids and available_sections:
        section_ids = set(available_sections)
    invalid_sections = section_ids - set(available_sections)
    if invalid_sections and available_sections:
        raise ValueError("dependency anchor references sections outside its artifact refs")
    if not section_ids:
        raise ValueError("dependency anchor is too vague")
    ordered_sections = [available_sections[section_id] for section_id in sorted(section_ids) if section_id in available_sections]
    return {
        "label": str(raw.get("label") or raw.get("text") or "").strip()[:160],
        "artifact_refs": artifact_refs,
        "section_ids": [section.id for section in ordered_sections],
        "heading_paths": [_adventure_heading_path(section) for section in ordered_sections],
    }

def _dependency_fingerprint(source: AdventureSource, *, direction: str, source_anchor: dict[str, object], target_anchor: dict[str, object], scope_type: str) -> str:
    def canonical(anchor: dict[str, object]) -> dict[str, object]:
        refs = anchor.get("artifact_refs") if isinstance(anchor.get("artifact_refs"), list) else []
        return {
            "artifactIds": sorted(str(ref.get("artifact_id")) for ref in refs if isinstance(ref, dict) and ref.get("artifact_id")),
            "sectionIds": sorted(str(item) for item in anchor.get("section_ids", []) if str(item)),
        }

    payload = {
        "sourceId": source.id,
        "direction": direction,
        "scopeType": scope_type,
        "source": canonical(source_anchor),
        "target": canonical(target_anchor),
    }
    return hashlib.sha256(_json_dump(payload).encode("utf-8")).hexdigest()

def _validate_dependency_output(
    db: Session,
    parsed: dict[str, object],
    *,
    source: AdventureSource,
    item: dict[str, object],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    _reject_dependency_authority_fields(parsed)
    cards_raw = parsed.get("cards", [])
    if not isinstance(cards_raw, list):
        raise ValueError("dependency cards must be a list")
    if len(cards_raw) > int(item["max_cards"]):
        raise ValueError("dependency_output_exceeds_card_cap")
    artifacts_by_scope = {
        str(record["input_scope_key"]): record["_artifact"]
        for record in item["records"]  # type: ignore[index]
        if isinstance(record, dict) and record.get("included") and isinstance(record.get("_artifact"), AdventureSpineArtifact)
    }
    normalized: list[dict[str, object]] = []
    foreshadows = 0
    warnings: list[dict[str, object]] = []
    for raw in cards_raw:
        if not isinstance(raw, dict):
            raise ValueError("dependency card must be an object")
        _reject_dependency_authority_fields(raw)
        direction = str(raw.get("direction") or "").strip().lower()
        if direction not in DEPENDENCY_DIRECTIONS:
            raise ValueError("dependency card has invalid direction")
        impact = str(raw.get("suggested_impact") or raw.get("impact") or "unknown").strip().lower()
        if impact not in DEPENDENCY_IMPACTS:
            impact = "unknown"
        confidence = str(raw.get("confidence") or "unknown").strip().lower()
        if confidence not in DEPENDENCY_CONFIDENCES:
            confidence = "unknown"
        if direction == "foreshadows":
            if confidence == "low":
                warnings.append({"code": "low_confidence_foreshadow_omitted", "severity": "low", "message": "Low-confidence foreshadowing suggestion was omitted."})
                continue
            foreshadows += 1
            if foreshadows > int(item["max_foreshadows"]):
                raise ValueError("dependency_output_exceeds_card_cap")
        source_anchor = _normalize_dependency_anchor(db, raw.get("source_anchor"), artifacts_by_scope=artifacts_by_scope)
        target_anchor = _normalize_dependency_anchor(db, raw.get("target_anchor"), artifacts_by_scope=artifacts_by_scope)
        explanation = str(raw.get("explanation") or "").strip()
        if not explanation:
            raise ValueError("dependency card is missing explanation")
        fingerprint = _dependency_fingerprint(source, direction=direction, source_anchor=source_anchor, target_anchor=target_anchor, scope_type=str(item["scope_type"]))
        normalized.append(
            {
                "fingerprint": fingerprint,
                "direction": direction,
                "suggested_impact": impact,
                "confidence": confidence,
                "source_anchor": source_anchor,
                "target_anchor": target_anchor,
                "source_refs": [
                    {"kind": "adventure_dependency_anchor", "side": "source", **source_anchor},
                    {"kind": "adventure_dependency_anchor", "side": "target", **target_anchor},
                ],
                "explanation": explanation[:2000],
                "gm_question": str(raw.get("gm_question") or raw.get("gmQuestion") or "").strip()[:800] or None,
                "warnings": [],
            }
        )
    for raw_warning in parsed.get("warnings", []) if isinstance(parsed.get("warnings", []), list) else []:
        if isinstance(raw_warning, dict):
            warnings.append(
                {
                    "code": str(raw_warning.get("code") or "other")[:80],
                    "severity": str(raw_warning.get("severity") or "low")[:20],
                    "message": str(raw_warning.get("message") or "")[:500],
                }
            )
    return normalized, warnings

def _record_dependency_cards(
    db: Session,
    *,
    source: AdventureSource,
    scope: AdventureDependencyGenerationScope,
    run_id: str,
    cards: list[dict[str, object]],
) -> tuple[list[AdventureDependencyCard], list[AdventureDependencyCard], list[AdventureDependencyCard]]:
    now = utc_now_z()
    generated: list[AdventureDependencyCard] = []
    updated: list[AdventureDependencyCard] = []
    linked: list[AdventureDependencyCard] = []
    for card_data in cards:
        fingerprint = str(card_data["fingerprint"])
        current_suggestion = db.scalar(
            select(AdventureDependencyCard).where(
                AdventureDependencyCard.campaign_id == source.campaign_id,
                AdventureDependencyCard.source_id == source.id,
                AdventureDependencyCard.fingerprint == fingerprint,
                AdventureDependencyCard.is_current_suggestion.is_(True),
            )
        )
        historical = list(
            db.scalars(
                select(AdventureDependencyCard)
                .where(
                    AdventureDependencyCard.campaign_id == source.campaign_id,
                    AdventureDependencyCard.source_id == source.id,
                    AdventureDependencyCard.fingerprint == fingerprint,
                    AdventureDependencyCard.review_status.in_(("reviewed", "dismissed", "quarantined")),
                )
                .order_by(AdventureDependencyCard.version.desc(), AdventureDependencyCard.updated_at.desc())
            )
        )
        latest_version = db.scalar(
            select(func.max(AdventureDependencyCard.version)).where(
                AdventureDependencyCard.campaign_id == source.campaign_id,
                AdventureDependencyCard.source_id == source.id,
                AdventureDependencyCard.fingerprint == fingerprint,
            )
        ) or 0
        related = historical[0] if historical else None
        prior_id = current_suggestion.id if current_suggestion is not None else None
        if current_suggestion is not None and current_suggestion.review_status == "suggested":
            current_suggestion.is_current_suggestion = False
            current_suggestion.superseded_at = now
            current_suggestion.updated_at = now
        intent = "unknown"
        if related is not None and related.review_status == "reviewed" and not related.stale:
            intent = related.intent
        new_card = AdventureDependencyCard(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"myroll:adventure-dependency-card:{source.campaign_id}:{source.id}:{fingerprint}:{int(latest_version) + 1}")),
            campaign_id=source.campaign_id,
            source_id=source.id,
            generation_scope_id=scope.id,
            llm_run_id=run_id,
            fingerprint=fingerprint,
            version=int(latest_version) + 1,
            is_current_suggestion=True,
            prior_card_id=prior_id,
            related_reviewed_card_id=related.id if related is not None else None,
            review_status="suggested",
            intent=intent,
            direction=str(card_data["direction"]),
            suggested_impact=str(card_data["suggested_impact"]),
            confidence=str(card_data["confidence"]),
            stale=False,
            generation_scope_key=scope.generation_scope_key,
            source_anchor_json=_json_dump(card_data["source_anchor"]),
            target_anchor_json=_json_dump(card_data["target_anchor"]),
            source_refs_json=_json_dump(card_data["source_refs"]),
            explanation=str(card_data["explanation"]),
            gm_question=str(card_data["gm_question"]) if card_data.get("gm_question") else None,
            warnings_json=_json_dump(card_data.get("warnings") if isinstance(card_data.get("warnings"), list) else []),
            created_at=now,
            updated_at=now,
        )
        db.add(new_card)
        db.flush()
        if current_suggestion is not None:
            current_suggestion.superseded_by_card_id = new_card.id
            updated.append(new_card)
        elif related is not None:
            linked.append(new_card)
        else:
            generated.append(new_card)
    return generated, updated, linked

def _spine_out(db: Session, source: AdventureSource, *, profile: LlmProviderProfile | None = None) -> AdventureSpineOut:
    sections = _spine_sections_for_source(db, source.id)
    artifacts = _spine_artifacts_for_source(db, source.id)
    artifacts_by_section: dict[str, AdventureSpineArtifact] = {}
    for artifact in artifacts:
        if artifact.artifact_kind == "section_summary" and artifact.source_section_id and artifact.is_current:
            artifacts_by_section.setdefault(artifact.source_section_id, artifact)
    profile_hash = _provider_profile_hash(profile) if profile else None
    current_hashes = {
        section.id: _adventure_spine_input_hash(source, section, profile_hash)
        for section in sections
        if profile_hash and _eligible_spine_section(source, section)[0]
    }
    section_statuses: list[AdventureSpineSectionStatusOut] = []
    for section in sections:
        artifact = artifacts_by_section.get(section.id)
        effective_stale = bool(artifact and (artifact.stale or (current_hashes.get(section.id) and artifact.input_hash != current_hashes[section.id])))
        eligible, reason = _eligible_spine_section(source, section)
        if artifact and effective_stale:
            status_value = "stale"
        elif artifact:
            status_value = artifact.review_status
        elif eligible:
            status_value = "missing"
        else:
            status_value = reason
        section_statuses.append(
            AdventureSpineSectionStatusOut(
                section_id=section.id,
                heading=section.heading,
                heading_path=_adventure_heading_path(section),
                review_status=section.review_status,
                blocking_flags=_adventure_blocking_flags(section),
                status=status_value,
                artifact=_artifact_out(artifact, stale=effective_stale, usable=_artifact_base_usable(source, artifact, stale=effective_stale)) if artifact else None,
            )
        )
    locality = _provider_locality(profile) if profile else None
    confirmation_required = False
    if profile and source.lifecycle_status == "established":
        confirmation_required = db.scalar(
            select(func.count()).select_from(AdventureSpineGenerationConfirmation).where(
                AdventureSpineGenerationConfirmation.campaign_id == source.campaign_id,
                AdventureSpineGenerationConfirmation.source_id == source.id,
                AdventureSpineGenerationConfirmation.provider_profile_hash == profile_hash,
                AdventureSpineGenerationConfirmation.provider_locality == locality,
                AdventureSpineGenerationConfirmation.task_family == "section_source_text",
            )
        ) == 0
    rollup_confirmation_required = False
    if profile and source.lifecycle_status == "established":
        rollup_confirmation_required = db.scalar(
            select(func.count()).select_from(AdventureSpineGenerationConfirmation).where(
                AdventureSpineGenerationConfirmation.campaign_id == source.campaign_id,
                AdventureSpineGenerationConfirmation.source_id == source.id,
                AdventureSpineGenerationConfirmation.provider_profile_hash == profile_hash,
                AdventureSpineGenerationConfirmation.provider_locality == locality,
                AdventureSpineGenerationConfirmation.task_family == "derived_rollup",
            )
        ) == 0
    rollup_groups: list[AdventureSpineRollupStatusOut] = []
    part_rollups: list[AdventureSpineRollupStatusOut] = []
    module_spine: AdventureSpineRollupStatusOut | None = None
    rollup_coverage: dict[str, object] = {}
    if profile:
        caps = _spine_effective_caps(profile)
        group_plan = _build_group_rollup_plan(db, source=source, provider_profile_hash=profile_hash or "", caps=caps)
        part_plan = _build_part_rollup_plan(db, source=source, provider_profile_hash=profile_hash or "", caps=caps, group_plan=group_plan)
        module_plan = _build_module_rollup_plan(db, source=source, provider_profile_hash=profile_hash or "", caps=caps, group_plan=group_plan, part_plan=part_plan)
        artifacts_by_scope = {artifact.artifact_scope_key: artifact for artifact in artifacts if artifact.is_current}

        def status_out(item: dict[str, object]) -> AdventureSpineRollupStatusOut:
            artifact = artifacts_by_scope.get(str(item["scope_key"]))
            coverage = item.get("coverage", {})
            coverage_state = str(coverage.get("state") if isinstance(coverage, dict) else "partial")
            coverage_counts = coverage.get("counts", {}) if isinstance(coverage, dict) and isinstance(coverage.get("counts"), dict) else {}
            usable = _artifact_base_usable(source, artifact) if artifact else False
            if item.get("blocked"):
                status = "blocked"
            elif artifact and artifact.stale:
                status = "stale"
            elif artifact:
                status = artifact.review_status
            elif any(record.get("included") for record in item["records"]):  # type: ignore[index]
                status = "missing"
            else:
                status = "blocked"
            latest_failed = None
            if artifact and artifact.last_error_code and artifact.review_status != "failed":
                latest_failed = {"code": artifact.last_error_code, "message": artifact.last_error_message, "run_id": artifact.last_failed_run_id}
            return AdventureSpineRollupStatusOut(
                scope_key=str(item["scope_key"]),
                label=str(item["label"]),
                artifact_kind=str(item["artifact_kind"]),
                status=status,
                coverage=coverage_state,
                usable=usable,
                coverage_counts={str(key): int(value) for key, value in coverage_counts.items()},
                artifact=_artifact_out(artifact, usable=usable) if artifact else None,
                latest_failed=latest_failed,
            )

        rollup_groups = [status_out(item) for item in group_plan]
        part_rollups = [status_out(item) for item in part_plan]
        module_spine = status_out(module_plan)
        rollup_coverage = {
            "caps": caps,
            "groups": len(rollup_groups),
            "parts": len(part_rollups),
            "module": module_spine.coverage if module_spine else "missing",
        }
    return AdventureSpineOut(
        source_id=source.id,
        source_lifecycle_status=source.lifecycle_status,
        provider_profile_id=profile.id if profile else None,
        provider_profile_hash=profile_hash,
        provider_locality=locality,
        confirmation_required=confirmation_required,
        rollup_confirmation_required=rollup_confirmation_required,
        sections=section_statuses,
        rollup_groups=rollup_groups,
        part_rollups=part_rollups,
        module_spine=module_spine,
        coverage=rollup_coverage,
        artifacts=[_artifact_out(artifact, usable=_artifact_base_usable(source, artifact)) for artifact in artifacts],
        updated_at=max([source.updated_at, *(section.updated_at for section in sections), *(artifact.updated_at for artifact in artifacts)], default=utc_now_z()),
    )

def _ensure_spine_confirmation(
    db: Session,
    *,
    campaign_id: str,
    source_id: str,
    profile: LlmProviderProfile,
    actor: str,
    confirmed: bool,
    provider_profile_hash: str,
    provider_locality: str,
    task_family: str,
    selected_section_ids: list[str],
    input_hashes: list[str],
) -> tuple[str, str]:
    if task_family not in ADVENTURE_SPINE_CONFIRMATION_TASK_FAMILIES:
        raise api_error(400, "invalid_adventure_spine_task_family", "Adventure Spine confirmation task family is invalid")
    existing = db.scalar(
        select(AdventureSpineGenerationConfirmation).where(
            AdventureSpineGenerationConfirmation.campaign_id == campaign_id,
            AdventureSpineGenerationConfirmation.source_id == source_id,
            AdventureSpineGenerationConfirmation.provider_profile_hash == provider_profile_hash,
            AdventureSpineGenerationConfirmation.provider_locality == provider_locality,
            AdventureSpineGenerationConfirmation.task_family == task_family,
        )
    )
    if existing is not None:
        return provider_profile_hash, provider_locality
    if not confirmed:
        if task_family == "dependency_suggestions":
            message = f"This will send generated adventure-derived foresight to provider {profile.label} before Dependency Card generation starts."
        elif task_family == "derived_rollup":
            message = f"This will send generated adventure-derived summaries to provider {profile.label} before rollup generation starts."
        else:
            message = f"This will send selected adventure section text to provider {profile.label}."
        raise api_error(
            409,
            "adventure_spine_provider_confirmation_required",
            message,
            details=[
                {
                    "campaign_id": campaign_id,
                    "adventure_source_id": source_id,
                    "provider_profile_hash": provider_profile_hash,
                    "provider_locality": provider_locality,
                    "task_family": task_family,
                    "provider_label": profile.label,
                    "model_id": profile.model_id,
                }
            ],
        )
    now = utc_now_z()
    db.add(
        AdventureSpineGenerationConfirmation(
            id=_new_id(),
            campaign_id=campaign_id,
            source_id=source_id,
            provider_profile_id=profile.id,
            provider_profile_hash=provider_profile_hash,
            provider_locality=provider_locality,
            task_family=task_family,
            selected_section_ids_json=_json_dump(selected_section_ids),
            input_hashes_json=_json_dump(input_hashes),
            confirmed_by=actor,
            confirmed_at=now,
            created_at=now,
        )
    )
    db.flush()
    return provider_profile_hash, provider_locality

@router.get("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/spine", response_model=AdventureSpineOut)
def get_adventure_spine(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    db: DbSession,
    provider_profile_id: UUID | None = None,
) -> AdventureSpineOut:
    _require_gm_request(request)
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    profile = _require_provider(db, provider_profile_id) if provider_profile_id else None
    return _spine_out(db, source, profile=profile)

@router.patch("/api/campaigns/{campaign_id}/adventure-spine-artifacts/{artifact_id}", response_model=AdventureSpineArtifactOut)
def patch_adventure_spine_artifact(
    campaign_id: UUID,
    artifact_id: UUID,
    payload: AdventureSpineArtifactPatch,
    request: Request,
    db: DbSession,
) -> AdventureSpineArtifactOut:
    actor = _require_gm_request(request)
    with db.begin():
        _require_campaign(db, campaign_id)
        artifact = _require_adventure_spine_artifact(db, artifact_id, campaign_id)
        data = payload.model_dump(exclude_unset=True)
        now = utc_now_z()
        if "review_status" in data and data["review_status"] is not None:
            status_value = str(data["review_status"])
            if status_value not in ADVENTURE_SPINE_REVIEW_STATUSES:
                raise api_error(400, "invalid_adventure_spine_review_status", "Adventure Spine review status is invalid")
            if artifact.stale and status_value == "reviewed":
                raise api_error(409, "stale_adventure_spine_artifact", "Stale Adventure Spine artifacts must be regenerated before review")
            artifact.review_status = status_value
            artifact.audit_reason = safe_audit_reason(data.get("audit_reason"))
            if status_value == "reviewed":
                artifact.reviewed_at = now
                artifact.reviewed_by = actor
            elif status_value == "quarantined":
                artifact.quarantined_at = now
                artifact.quarantined_by = actor
            _stale_artifact_and_parents(db, artifact.id, now=now)
        artifact.updated_at = now
    return _artifact_out(artifact)

@router.post("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/spine/section-summaries", response_model=AdventureSpineGenerateOut)
def generate_adventure_spine_section_summaries(
    campaign_id: UUID,
    source_id: UUID,
    payload: AdventureSpineGenerateIn,
    request: Request,
    db: DbSession,
) -> AdventureSpineGenerateOut:
    actor = _require_gm_request(request)
    with db.begin():
        _require_campaign(db, campaign_id)
        source = _require_adventure_source(db, source_id, campaign_id)
        if source.lifecycle_status != "established":
            raise api_error(400, "adventure_source_not_established", "Adventure source must be established before Spine generation")
        profile = _require_provider(db, payload.provider_profile_id)
        if profile.conformance_level not in STRUCTURED_CONFORMANCE:
            raise api_error(412, "provider_conformance_too_low", "Provider must pass structured JSON testing before Adventure Spine generation")
        profile_hash = _provider_profile_hash(profile)
        locality = _provider_locality(profile)
        selected_ids = {str(item) for item in payload.section_ids}
        section_data: list[dict[str, object]] = []
        skipped: list[dict[str, object]] = []
        seen_ids: set[str] = set()
        for section in _spine_sections_for_source(db, source.id):
            seen_ids.add(section.id)
            if selected_ids and section.id not in selected_ids:
                continue
            eligible, reason = _eligible_spine_section(source, section)
            if not eligible:
                skipped.append({"section_id": section.id, "reason": reason})
                continue
            input_hash = _adventure_spine_input_hash(source, section, profile_hash)
            section_data.append(
                {
                    "id": section.id,
                    "input_hash": input_hash,
                    "artifact_scope_key": _section_scope_key(section.id),
                    "source_ref": _adventure_section_source_ref(source, section),
                }
            )
        for missing_id in sorted(selected_ids - seen_ids):
            skipped.append({"section_id": missing_id, "reason": "section_not_found"})
        if not section_data:
            raise api_error(
                400,
                "no_adventure_spine_sections_selected",
                "No eligible adventure sections were selected for Spine generation",
                details=skipped,
            )
        profile_hash, locality = _ensure_spine_confirmation(
            db,
            campaign_id=source.campaign_id,
            source_id=source.id,
            profile=profile,
            actor=actor,
            confirmed=payload.confirm_provider_send,
            provider_profile_hash=profile_hash,
            provider_locality=locality,
            task_family="section_source_text",
            selected_section_ids=[str(item["id"]) for item in section_data],
            input_hashes=[str(item["input_hash"]) for item in section_data],
        )
    generated: list[AdventureSpineArtifactOut] = []
    failed: list[dict[str, object]] = []
    for item in section_data:
        with db.begin():
            section = db.get(AdventureSourceSection, str(item["id"]))
            source = db.get(AdventureSource, str(source_id))
            if source is None or section is None:
                failed.append({"section_id": str(item["id"]), "code": "section_unavailable"})
                continue
            prompt = _section_summary_prompt(source, section)
            request_payload = _chat_request(
                profile,
                [
                    {"role": "system", "content": "Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                response_format=profile.conformance_level == "level_2_json_validated",
            )
            started = time.perf_counter()
            run = _create_run(
                db,
                campaign_id=source.campaign_id,
                session_id=None,
                task_kind=ADVENTURE_SPINE_SECTION_TASK,
                provider_profile_id=profile.id,
                provider_profile=profile,
                context_package_id=None,
                request_metadata={
                    "providerLabel": profile.label,
                    "modelId": profile.model_id,
                    "adventureSensitive": True,
                    "payloadClass": "gm_private_adventure_source",
                    "providerLocality": locality,
                    "adventureSourceId": source.id,
                    "adventureSectionId": section.id,
                },
                request_payload=request_payload,
                prompt_tokens_estimate=_rough_token_estimate(prompt),
            )
        response_text: str | None = None
        try:
            response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=90.0)
            parsed = _parse_json_object(response_text)
            summary, warnings = _validate_section_summary_output(parsed, section_id=section.id)
            source_refs = [item["source_ref"]]
            artifact_out: AdventureSpineArtifactOut
            with db.begin():
                run = _require_run(db, run.id)
                _finalize_run_success(
                    db,
                    run,
                    response_text=response_text,
                    normalized_output={"summary": summary, "warnings": warnings, "source_refs": source_refs},
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    metadata=provider_metadata | {"adventureSensitive": True, "providerLocality": locality},
                )
                artifact = record_spine_artifact_success(
                    db,
                    source=source,
                    artifact_kind="section_summary",
                    artifact_scope_key=str(item["artifact_scope_key"]),
                    input_hash=str(item["input_hash"]),
                    provider_profile_id=profile.id,
                    provider_profile_hash=profile_hash,
                    prompt_version=ADVENTURE_SPINE_PROMPT_VERSION,
                    schema_version=ADVENTURE_SPINE_SCHEMA_VERSION,
                    source_section_id=section.id,
                    llm_run_id=run.id,
                    source_refs=source_refs,
                    summary=summary,
                    warnings=warnings,
                    input_records=[],
                )
                artifact_out = _artifact_out(artifact, usable=_artifact_base_usable(source, artifact))
            generated.append(artifact_out)
        except Exception as error:  # noqa: BLE001
            code = _exception_code(error) if getattr(error, "status_code", None) else "adventure_spine_generation_failed"
            with db.begin():
                run = _require_run(db, run.id)
                _finalize_run_failed(
                    db,
                    run,
                    code=code,
                    message=str(error),
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    response_text=response_text,
                    parse_failure_reason=code,
                )
                _record_spine_artifact_failure(
                    db,
                    source=source,
                    artifact_kind="section_summary",
                    artifact_scope_key=str(item["artifact_scope_key"]),
                    input_hash=str(item["input_hash"]),
                    provider_profile_id=profile.id,
                    provider_profile_hash=profile_hash,
                    prompt_version=ADVENTURE_SPINE_PROMPT_VERSION,
                    schema_version=ADVENTURE_SPINE_SCHEMA_VERSION,
                    source_section_id=section.id,
                    run_id=run.id,
                    code=code,
                    input_records=[],
                )
            failed.append({"section_id": section.id, "code": code})
    return AdventureSpineGenerateOut(
        source_id=str(source_id),
        provider_profile_id=profile.id,
        provider_profile_hash=profile_hash,
        provider_locality=locality,
        generated=generated,
        skipped=skipped,
        failed=failed,
        updated_at=utc_now_z(),
    )

def _prepare_rollup_generation(
    db: Session,
    *,
    campaign_id: UUID,
    source_id: UUID,
    payload: AdventureSpineRollupGenerateIn,
    actor: str,
    mode: str,
) -> tuple[AdventureSource, LlmProviderProfile, str, str, list[dict[str, object]], list[dict[str, object]]]:
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    if source.lifecycle_status != "established":
        raise api_error(400, "adventure_source_not_established", "Adventure source must be established before Spine rollups")
    profile = _require_provider(db, payload.provider_profile_id)
    if profile.conformance_level not in STRUCTURED_CONFORMANCE:
        raise api_error(412, "provider_conformance_too_low", "Provider must pass structured JSON testing before Adventure Spine rollups")
    profile_hash = _provider_profile_hash(profile)
    locality = _provider_locality(profile)
    caps = _spine_effective_caps(profile)
    group_plan = _build_group_rollup_plan(db, source=source, provider_profile_hash=profile_hash, caps=caps)
    if mode == "groups":
        plan = group_plan
    elif mode == "parts":
        plan = _build_part_rollup_plan(db, source=source, provider_profile_hash=profile_hash, caps=caps, group_plan=group_plan)
        if not plan:
            raise api_error(400, "rollup_parts_not_required", "Module Spine does not require intermediate part rollups for the current plan")
    elif mode == "module":
        part_plan = _build_part_rollup_plan(db, source=source, provider_profile_hash=profile_hash, caps=caps, group_plan=group_plan)
        module_plan = _build_module_rollup_plan(db, source=source, provider_profile_hash=profile_hash, caps=caps, group_plan=group_plan, part_plan=part_plan)
        if module_plan.get("blocked"):
            raise api_error(400, str(module_plan.get("block_reason") or "module_spine_no_usable_inputs"), "Module Spine rollup inputs are not ready")
        plan = [module_plan]
    else:
        raise api_error(400, "invalid_spine_rollup_mode", "Adventure Spine rollup mode is invalid")
    requested = {str(item) for item in payload.scope_keys}
    skipped = []
    selected = []
    for item in plan:
        if requested and str(item["scope_key"]) not in requested:
            continue
        if item.get("blocked"):
            skipped.append({"scope_key": item["scope_key"], "reason": item.get("block_reason") or "rollup_blocked"})
            continue
        if not any(record.get("included") for record in item["records"]):  # type: ignore[index]
            skipped.append({"scope_key": item["scope_key"], "reason": "rollup_no_usable_inputs"})
            continue
        selected.append(item)
    for missing in sorted(requested - {str(item["scope_key"]) for item in plan}):
        skipped.append({"scope_key": missing, "reason": "rollup_scope_not_found"})
    if not selected:
        raise api_error(400, "no_adventure_spine_rollups_selected", "No eligible Adventure Spine rollups were selected", details=skipped)
    _ensure_spine_confirmation(
        db,
        campaign_id=source.campaign_id,
        source_id=source.id,
        profile=profile,
        actor=actor,
        confirmed=payload.confirm_provider_send,
        provider_profile_hash=profile_hash,
        provider_locality=locality,
        task_family="derived_rollup",
        selected_section_ids=[str(item["scope_key"]) for item in selected],
        input_hashes=[str(item["input_hash"]) for item in selected],
    )
    return source, profile, profile_hash, locality, selected, skipped

def _generate_rollup_items(
    db: Session,
    *,
    source: AdventureSource,
    profile: LlmProviderProfile,
    profile_hash: str,
    locality: str,
    items: list[dict[str, object]],
) -> tuple[list[AdventureSpineArtifactOut], list[dict[str, object]]]:
    generated: list[AdventureSpineArtifactOut] = []
    failed: list[dict[str, object]] = []
    for item in items:
        with db.begin():
            source_obj = db.get(AdventureSource, source.id)
            if source_obj is None:
                failed.append({"scope_key": str(item["scope_key"]), "code": "source_unavailable"})
                continue
            prompt = _rollup_prompt(source_obj, item)
            request_payload = _chat_request(
                profile,
                [
                    {"role": "system", "content": "Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                response_format=profile.conformance_level == "level_2_json_validated",
            )
            started = time.perf_counter()
            run = _create_run(
                db,
                campaign_id=source.campaign_id,
                session_id=None,
                task_kind=str(item["task_kind"]),
                provider_profile_id=profile.id,
                provider_profile=profile,
                context_package_id=None,
                request_metadata={
                    "providerLabel": profile.label,
                    "modelId": profile.model_id,
                    "adventureSensitive": True,
                    "payloadClass": "gm_private_adventure_foresight",
                    "providerLocality": locality,
                    "adventureSourceId": source_obj.id,
                    "artifactKind": item["artifact_kind"],
                    "artifactScopeKey": item["scope_key"],
                    "rollupPlanHash": item.get("plan_hash"),
                },
                request_payload=request_payload,
                prompt_tokens_estimate=_rough_token_estimate(prompt),
            )
        response_text: str | None = None
        try:
            response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=90.0)
            parsed = _parse_json_object(response_text)
            allowed_refs = {str(record["input_scope_key"]) for record in item["records"] if isinstance(record, dict) and record.get("included")}  # type: ignore[index]
            summary, warnings = _validate_rollup_output(parsed, allowed_source_ref_keys=allowed_refs)
            summary["coverage"] = item["coverage"]
            summary["rollup_label"] = item["label"]
            summary["artifact_scope_key"] = item["scope_key"]
            with db.begin():
                run = _require_run(db, run.id)
                _finalize_run_success(
                    db,
                    run,
                    response_text=response_text,
                    normalized_output={"summary": summary, "warnings": warnings, "source_refs": item["source_refs"]},
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    metadata=provider_metadata | {"adventureSensitive": True, "providerLocality": locality},
                )
                artifact = record_spine_artifact_success(
                    db,
                    source=source_obj,
                    artifact_kind=str(item["artifact_kind"]),
                    artifact_scope_key=str(item["scope_key"]),
                    input_hash=str(item["input_hash"]),
                    provider_profile_id=profile.id,
                    provider_profile_hash=profile_hash,
                    prompt_version=str(item["prompt_version"]),
                    schema_version=str(item["schema_version"]),
                    source_section_id=None,
                    llm_run_id=run.id,
                    source_refs=list(item["source_refs"]),  # type: ignore[arg-type]
                    summary=summary,
                    warnings=warnings,
                    input_records=list(item["records"]),  # type: ignore[arg-type]
                )
                generated.append(_artifact_out(artifact, usable=_artifact_base_usable(source_obj, artifact)))
        except Exception as error:  # noqa: BLE001
            code = _exception_code(error) if getattr(error, "status_code", None) else "adventure_spine_generation_failed"
            with db.begin():
                run = _require_run(db, run.id)
                _finalize_run_failed(
                    db,
                    run,
                    code=code,
                    message=_safe_spine_error_message(code),
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    response_text=response_text,
                    parse_failure_reason=code,
                )
                _record_spine_artifact_failure(
                    db,
                    source=source_obj,
                    artifact_kind=str(item["artifact_kind"]),
                    artifact_scope_key=str(item["scope_key"]),
                    input_hash=str(item["input_hash"]),
                    provider_profile_id=profile.id,
                    provider_profile_hash=profile_hash,
                    prompt_version=str(item["prompt_version"]),
                    schema_version=str(item["schema_version"]),
                    source_section_id=None,
                    run_id=run.id,
                    code=code,
                    input_records=list(item["records"]),  # type: ignore[arg-type]
                )
            failed.append({"scope_key": str(item["scope_key"]), "code": code})
    return generated, failed

@router.post("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/spine/rollup-groups", response_model=AdventureSpineGenerateOut)
def generate_adventure_spine_rollup_groups(
    campaign_id: UUID,
    source_id: UUID,
    payload: AdventureSpineRollupGenerateIn,
    request: Request,
    db: DbSession,
) -> AdventureSpineGenerateOut:
    actor = _require_gm_request(request)
    with db.begin():
        source, profile, profile_hash, locality, selected, skipped = _prepare_rollup_generation(
            db,
            campaign_id=campaign_id,
            source_id=source_id,
            payload=payload,
            actor=actor,
            mode="groups",
        )
    generated, failed = _generate_rollup_items(db, source=source, profile=profile, profile_hash=profile_hash, locality=locality, items=selected)
    return AdventureSpineGenerateOut(source_id=str(source_id), provider_profile_id=profile.id, provider_profile_hash=profile_hash, provider_locality=locality, generated=generated, skipped=skipped, failed=failed, updated_at=utc_now_z())

@router.post("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/spine/rollup-parts", response_model=AdventureSpineGenerateOut)
def generate_adventure_spine_rollup_parts(
    campaign_id: UUID,
    source_id: UUID,
    payload: AdventureSpineRollupGenerateIn,
    request: Request,
    db: DbSession,
) -> AdventureSpineGenerateOut:
    actor = _require_gm_request(request)
    with db.begin():
        source, profile, profile_hash, locality, selected, skipped = _prepare_rollup_generation(
            db,
            campaign_id=campaign_id,
            source_id=source_id,
            payload=payload,
            actor=actor,
            mode="parts",
        )
    generated, failed = _generate_rollup_items(db, source=source, profile=profile, profile_hash=profile_hash, locality=locality, items=selected)
    return AdventureSpineGenerateOut(source_id=str(source_id), provider_profile_id=profile.id, provider_profile_hash=profile_hash, provider_locality=locality, generated=generated, skipped=skipped, failed=failed, updated_at=utc_now_z())

@router.post("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/spine/module-spine", response_model=AdventureSpineGenerateOut)
def generate_adventure_spine_module_spine(
    campaign_id: UUID,
    source_id: UUID,
    payload: AdventureSpineRollupGenerateIn,
    request: Request,
    db: DbSession,
) -> AdventureSpineGenerateOut:
    actor = _require_gm_request(request)
    with db.begin():
        source, profile, profile_hash, locality, selected, skipped = _prepare_rollup_generation(
            db,
            campaign_id=campaign_id,
            source_id=source_id,
            payload=payload,
            actor=actor,
            mode="module",
        )
    generated, failed = _generate_rollup_items(db, source=source, profile=profile, profile_hash=profile_hash, locality=locality, items=selected)
    return AdventureSpineGenerateOut(source_id=str(source_id), provider_profile_id=profile.id, provider_profile_hash=profile_hash, provider_locality=locality, generated=generated, skipped=skipped, failed=failed, updated_at=utc_now_z())

def _dependency_scope_statuses(
    db: Session,
    *,
    source: AdventureSource,
    profile: LlmProviderProfile | None = None,
) -> tuple[list[AdventureDependencyGenerationScopeOut], list[dict[str, object]], bool, str | None, str | None]:
    profile_hash = _provider_profile_hash(profile) if profile else None
    locality = _provider_locality(profile) if profile else None
    caps = _spine_effective_caps(profile) if profile else {"prompt_chars": ROLLUP_DEFAULT_PROMPT_CHARS, "group_inputs": ROLLUP_DEFAULT_GROUP_INPUTS, "module_inputs": _rollup_default_module_inputs()}
    plan = _build_dependency_generation_plan(db, source=source, provider_profile_hash=profile_hash or "unconfigured", caps=caps)
    scopes_by_key = {
        scope.generation_scope_key: scope
        for scope in db.scalars(
            select(AdventureDependencyGenerationScope).where(
                AdventureDependencyGenerationScope.source_id == source.id,
                AdventureDependencyGenerationScope.is_current.is_(True),
            )
        )
    }
    count_rows = db.execute(
        select(AdventureDependencyCard.generation_scope_id, func.count())
        .where(AdventureDependencyCard.source_id == source.id)
        .group_by(AdventureDependencyCard.generation_scope_id)
    )
    counts = {str(scope_id): int(count) for scope_id, count in count_rows if scope_id is not None}
    statuses: list[AdventureDependencyGenerationScopeOut] = []
    zero_warnings: list[dict[str, object]] = []
    ready = False
    for item in plan:
        scope = scopes_by_key.get(str(item["scope_key"]))
        status = _dependency_scope_out(
            scope,
            source=source,
            scope_key=str(item["scope_key"]),
            scope_type=str(item["scope_type"]),
            blocked=bool(item.get("blocked")),
            card_count=counts.get(scope.id, 0) if scope is not None else 0,
            coverage=item.get("coverage") if isinstance(item.get("coverage"), dict) else {},
        )
        statuses.append(status)
        if not item.get("blocked"):
            ready = True
        if status.status == "succeeded_zero_cards":
            zero_warnings.append({"scope_key": status.generation_scope_key, "code": "dependency_scope_zero_cards"})
    return statuses, zero_warnings, ready, profile_hash, locality

@router.get("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/dependencies", response_model=AdventureDependenciesOut)
def get_adventure_dependencies(
    campaign_id: UUID,
    source_id: UUID,
    request: Request,
    db: DbSession,
    provider_profile_id: UUID | None = None,
) -> AdventureDependenciesOut:
    _require_gm_request(request)
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    profile = _require_provider(db, provider_profile_id) if provider_profile_id else None
    statuses, zero_warnings, ready, profile_hash, locality = _dependency_scope_statuses(db, source=source, profile=profile)
    confirmation_required = False
    if profile is not None and profile_hash is not None and locality is not None:
        confirmation_required = (
            db.scalar(
                select(func.count()).select_from(AdventureSpineGenerationConfirmation).where(
                    AdventureSpineGenerationConfirmation.campaign_id == source.campaign_id,
                    AdventureSpineGenerationConfirmation.source_id == source.id,
                    AdventureSpineGenerationConfirmation.provider_profile_hash == profile_hash,
                    AdventureSpineGenerationConfirmation.provider_locality == locality,
                    AdventureSpineGenerationConfirmation.task_family == "dependency_suggestions",
                )
            )
            == 0
        )
    cards = list(
        db.scalars(
            select(AdventureDependencyCard)
            .where(
                AdventureDependencyCard.source_id == source.id,
                (
                    AdventureDependencyCard.is_current_suggestion.is_(True)
                    | (AdventureDependencyCard.review_status != "suggested")
                ),
            )
            .order_by(AdventureDependencyCard.generation_scope_key, AdventureDependencyCard.review_status, AdventureDependencyCard.created_at)
        )
    )
    return AdventureDependenciesOut(
        source_id=source.id,
        source_lifecycle_status=source.lifecycle_status,
        provider_profile_id=profile.id if profile else None,
        provider_profile_hash=profile_hash,
        provider_locality=locality,
        confirmation_required=confirmation_required,
        ready=ready and source.lifecycle_status == "established",
        scope_statuses=statuses,
        cards=[_dependency_card_out(card, source=source) for card in cards],
        stale_count=sum(1 for card in cards if card.stale),
        zero_card_warnings=zero_warnings,
        coverage={"scopes": len(statuses), "ready_scopes": sum(1 for status in statuses if status.status != "blocked")},
        updated_at=utc_now_z(),
    )

def _prepare_dependency_generation(
    db: Session,
    *,
    campaign_id: UUID,
    source_id: UUID,
    payload: AdventureDependencyGenerateIn,
    actor: str,
) -> tuple[AdventureSource, LlmProviderProfile, str, str, list[dict[str, object]], list[dict[str, object]]]:
    _require_campaign(db, campaign_id)
    source = _require_adventure_source(db, source_id, campaign_id)
    if source.lifecycle_status != "established":
        raise api_error(400, "adventure_source_not_established", "Adventure source must be established before Dependency Card generation")
    profile = _require_provider(db, payload.provider_profile_id)
    if profile.conformance_level not in STRUCTURED_CONFORMANCE:
        raise api_error(412, "provider_conformance_too_low", "Provider must pass structured JSON testing before Dependency Card generation")
    profile_hash = _provider_profile_hash(profile)
    locality = _provider_locality(profile)
    caps = _spine_effective_caps(profile)
    plan = _build_dependency_generation_plan(db, source=source, provider_profile_hash=profile_hash, caps=caps)
    requested = {str(item) for item in payload.scope_keys}
    skipped: list[dict[str, object]] = []
    selected: list[dict[str, object]] = []
    request_card_budget = 0
    for item in plan:
        if requested and str(item["scope_key"]) not in requested:
            continue
        if item.get("blocked"):
            skipped.append({"scope_key": item["scope_key"], "reason": item.get("block_reason") or "dependency_scope_blocked"})
            continue
        request_card_budget += int(item["max_cards"])
        if request_card_budget > DEPENDENCY_REQUEST_CARD_CAP:
            skipped.append({"scope_key": item["scope_key"], "reason": "dependency_request_card_cap_reached"})
            continue
        if len(_dependency_scope_prompt(source, item)) > caps["prompt_chars"]:
            skipped.append({"scope_key": item["scope_key"], "reason": "dependency_input_exceeds_provider_cap"})
            continue
        selected.append(item)
    for missing in sorted(requested - {str(item["scope_key"]) for item in plan}):
        skipped.append({"scope_key": missing, "reason": "dependency_scope_not_found"})
    if not selected:
        raise api_error(400, "no_adventure_dependency_scopes_selected", "No eligible dependency scopes were selected", details=skipped)
    _ensure_spine_confirmation(
        db,
        campaign_id=source.campaign_id,
        source_id=source.id,
        profile=profile,
        actor=actor,
        confirmed=payload.confirm_provider_send,
        provider_profile_hash=profile_hash,
        provider_locality=locality,
        task_family="dependency_suggestions",
        selected_section_ids=[str(item["scope_key"]) for item in selected],
        input_hashes=[str(item["input_hash"]) for item in selected],
    )
    return source, profile, profile_hash, locality, selected, skipped

@router.post("/api/campaigns/{campaign_id}/adventure-sources/{source_id}/dependencies/suggestions", response_model=AdventureDependencyGenerateOut)
def generate_adventure_dependency_suggestions(
    campaign_id: UUID,
    source_id: UUID,
    payload: AdventureDependencyGenerateIn,
    request: Request,
    db: DbSession,
) -> AdventureDependencyGenerateOut:
    actor = _require_gm_request(request)
    with db.begin():
        source, profile, profile_hash, locality, selected, skipped = _prepare_dependency_generation(
            db,
            campaign_id=campaign_id,
            source_id=source_id,
            payload=payload,
            actor=actor,
        )
    generated_out: list[AdventureDependencyCardOut] = []
    updated_out: list[AdventureDependencyCardOut] = []
    linked_out: list[AdventureDependencyCardOut] = []
    failed: list[dict[str, object]] = []
    for item in selected:
        with db.begin():
            source_obj = db.get(AdventureSource, source.id)
            if source_obj is None:
                failed.append({"scope_key": str(item["scope_key"]), "code": "source_unavailable"})
                continue
            prompt = _dependency_scope_prompt(source_obj, item)
            request_payload = _chat_request(
                profile,
                [
                    {"role": "system", "content": "Return valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                response_format=profile.conformance_level == "level_2_json_validated",
            )
            started = time.perf_counter()
            run = _create_run(
                db,
                campaign_id=source_obj.campaign_id,
                session_id=None,
                task_kind=ADVENTURE_DEPENDENCY_TASK,
                provider_profile_id=profile.id,
                provider_profile=profile,
                context_package_id=None,
                request_metadata={
                    "providerLabel": profile.label,
                    "modelId": profile.model_id,
                    "adventureSensitive": True,
                    "payloadClass": "gm_private_adventure_foresight",
                    "providerLocality": locality,
                    "adventureSourceId": source_obj.id,
                    "generationScopeKey": item["scope_key"],
                    "generationScopeType": item["scope_type"],
                },
                request_payload=request_payload,
                prompt_tokens_estimate=_rough_token_estimate(prompt),
            )
        response_text: str | None = None
        try:
            response_text, provider_metadata = _compat_send_chat(profile, request_payload, timeout=90.0)
            parsed = _parse_json_object(response_text)
            cards, warnings = _validate_dependency_output(db, parsed, source=source, item=item)
            if db.in_transaction():
                db.rollback()
            with db.begin():
                source_obj = db.get(AdventureSource, source.id)
                if source_obj is None:
                    raise ValueError("source_unavailable")
                run = _require_run(db, run.id)
                _finalize_run_success(
                    db,
                    run,
                    response_text=response_text,
                    normalized_output={"cards": cards, "warnings": warnings, "scope_key": item["scope_key"]},
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    metadata=provider_metadata | {"adventureSensitive": True, "providerLocality": locality},
                )
                scope = _record_dependency_scope_success(
                    db,
                    source=source_obj,
                    scope_key=str(item["scope_key"]),
                    scope_type=str(item["scope_type"]),
                    input_hash=str(item["input_hash"]),
                    provider_profile_id=profile.id,
                    provider_profile_hash=profile_hash,
                    prompt_version=ADVENTURE_DEPENDENCY_PROMPT_VERSION,
                    schema_version=ADVENTURE_DEPENDENCY_SCHEMA_VERSION,
                    run_id=run.id,
                    card_count=len(cards),
                    coverage=item.get("coverage") if isinstance(item.get("coverage"), dict) else {},
                    input_records=list(item["records"]),  # type: ignore[arg-type]
                )
                new_cards, updated_cards, linked_cards = _record_dependency_cards(db, source=source_obj, scope=scope, run_id=run.id, cards=cards)
                if new_cards or updated_cards or linked_cards:
                    _mark_prep_context_packets_stale_for_source(db, source_id=source_obj.id)
                generated_out.extend(_dependency_card_out(card, source=source_obj) for card in new_cards)
                updated_out.extend(_dependency_card_out(card, source=source_obj) for card in updated_cards)
                linked_out.extend(_dependency_card_out(card, source=source_obj) for card in linked_cards)
        except Exception as error:  # noqa: BLE001
            raw_code = _exception_code(error) if getattr(error, "status_code", None) else str(error)
            code = raw_code if raw_code in {"dependency_output_exceeds_card_cap"} else "adventure_dependency_generation_failed"
            if db.in_transaction():
                db.rollback()
            with db.begin():
                source_obj = db.get(AdventureSource, source.id)
                run = _require_run(db, run.id)
                _finalize_run_failed(
                    db,
                    run,
                    code=code,
                    message=_dependency_safe_error_message(code),
                    duration_ms=int((time.perf_counter() - started) * 1000),
                    response_text=response_text,
                    parse_failure_reason=code,
                )
                if source_obj is not None:
                    _record_dependency_scope_failure(
                        db,
                        source=source_obj,
                        scope_key=str(item["scope_key"]),
                        scope_type=str(item["scope_type"]),
                        input_hash=str(item["input_hash"]),
                        provider_profile_id=profile.id,
                        provider_profile_hash=profile_hash,
                        prompt_version=ADVENTURE_DEPENDENCY_PROMPT_VERSION,
                        schema_version=ADVENTURE_DEPENDENCY_SCHEMA_VERSION,
                        run_id=run.id,
                        code=code,
                        coverage=item.get("coverage") if isinstance(item.get("coverage"), dict) else {},
                        input_records=list(item["records"]),  # type: ignore[arg-type]
                    )
            failed.append({"scope_key": str(item["scope_key"]), "code": code})
    with db.begin():
        source_obj = _require_adventure_source(db, source_id, campaign_id)
        statuses, _, _, _, _ = _dependency_scope_statuses(db, source=source_obj, profile=profile)
    return AdventureDependencyGenerateOut(
        source_id=str(source_id),
        provider_profile_id=profile.id,
        provider_profile_hash=profile_hash,
        provider_locality=locality,
        generated=generated_out,
        updated=updated_out,
        linked_prior=linked_out,
        skipped=skipped,
        failed=failed,
        scope_statuses=statuses,
        updated_at=utc_now_z(),
    )

@router.patch("/api/campaigns/{campaign_id}/adventure-dependency-cards/{card_id}", response_model=AdventureDependencyCardOut)
def patch_adventure_dependency_card(
    campaign_id: UUID,
    card_id: UUID,
    payload: AdventureDependencyCardPatch,
    request: Request,
    db: DbSession,
) -> AdventureDependencyCardOut:
    actor = _require_gm_request(request)
    with db.begin():
        _require_campaign(db, campaign_id)
        card = db.get(AdventureDependencyCard, str(card_id))
        if card is None or card.campaign_id != str(campaign_id):
            raise api_error(404, "adventure_dependency_card_not_found", "Adventure Dependency Card not found")
        source = _require_adventure_source(db, card.source_id, campaign_id)
        data = payload.model_dump(exclude_unset=True)
        now = utc_now_z()
        if "review_status" in data and data["review_status"] is not None:
            status_value = str(data["review_status"])
            if status_value not in DEPENDENCY_REVIEW_STATUSES:
                raise api_error(400, "invalid_adventure_dependency_review_status", "Adventure Dependency Card review status is invalid")
            card.review_status = status_value
            card.audit_reason = safe_audit_reason(data.get("audit_reason"))
            if status_value == "reviewed":
                card.reviewed_at = now
                card.reviewed_by = actor
                card.is_current_suggestion = False
            elif status_value == "quarantined":
                card.quarantined_at = now
                card.quarantined_by = actor
                card.is_current_suggestion = False
            elif status_value == "dismissed":
                card.dismissed_at = now
                card.dismissed_by = actor
                card.is_current_suggestion = False
        if "intent" in data and data["intent"] is not None:
            intent_value = str(data["intent"])
            if intent_value not in DEPENDENCY_INTENTS:
                raise api_error(400, "invalid_adventure_dependency_intent", "Adventure Dependency Card intent is invalid")
            if card.stale and intent_value != "unknown":
                raise api_error(409, "stale_adventure_dependency_card", "Stale Dependency Cards must be regenerated before setting intent")
            card.intent = intent_value
        card.updated_at = now
        _mark_prep_context_packets_stale_for_source(db, source_id=card.source_id)
    return _dependency_card_out(card, source=source)

__all__ = [name for name in globals() if not name.startswith("__") and name != "router"]
