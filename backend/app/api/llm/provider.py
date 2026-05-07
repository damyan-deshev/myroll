from __future__ import annotations

from .compat import compat_attr
from .schemas import *
from .shared import *

router = APIRouter()

def _provider_out(profile: LlmProviderProfile) -> LlmProviderProfileOut:
    return LlmProviderProfileOut(
        id=profile.id,
        label=profile.label,
        vendor=profile.vendor,
        base_url=profile.base_url,
        model_id=profile.model_id,
        key_source={"type": profile.key_source_type, "ref": profile.key_source_ref},
        conformance_level=profile.conformance_level,
        capabilities=_json_load(profile.capabilities_json, {}),
        last_probe_result=_json_load(profile.last_probe_result_json, None) if profile.last_probe_result_json else None,
        probed_at=profile.probed_at,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )

def _provider_locality(profile: LlmProviderProfile) -> str:
    parsed = urlparse(profile.base_url)
    host = (parsed.hostname or "").casefold()
    if host in {"localhost", "127.0.0.1", "::1"}:
        return "local"
    try:
        if ipaddress.ip_address(host).is_loopback:
            return "local"
    except ValueError:
        pass
    return "remote"

def _provider_profile_hash(profile: LlmProviderProfile) -> str:
    payload = {
        "providerId": profile.id,
        "vendor": profile.vendor,
        "baseUrl": profile.base_url,
        "modelId": profile.model_id,
        "conformanceLevel": profile.conformance_level,
        "promptVersions": {
            "section": ADVENTURE_SPINE_PROMPT_VERSION,
            "rollupGroup": ADVENTURE_SPINE_ROLLUP_GROUP_PROMPT_VERSION,
            "rollupPart": ADVENTURE_SPINE_ROLLUP_PART_PROMPT_VERSION,
            "module": ADVENTURE_SPINE_MODULE_PROMPT_VERSION,
            "prepDraft": PREP_DRAFT_PROMPT_VERSION,
            "sessionPrepDraft": SESSION_PREP_DRAFT_PROMPT_VERSION,
        },
        "schemaVersions": {
            "section": ADVENTURE_SPINE_SCHEMA_VERSION,
            "rollupGroup": ADVENTURE_SPINE_ROLLUP_GROUP_SCHEMA_VERSION,
            "rollupPart": ADVENTURE_SPINE_ROLLUP_PART_SCHEMA_VERSION,
            "module": ADVENTURE_SPINE_MODULE_SCHEMA_VERSION,
            "prepDraft": PREP_DRAFT_SCHEMA_VERSION,
            "sessionPrepDraft": SESSION_PREP_DRAFT_SCHEMA_VERSION,
        },
        "sectionBudget": "section_body_v1",
    }
    return hashlib.sha256(_json_dump(payload).encode("utf-8")).hexdigest()

def _validate_profile_payload(payload: LlmProviderProfileIn | LlmProviderProfilePatch) -> None:
    vendor = getattr(payload, "vendor", None)
    if vendor is not None and vendor not in PROVIDER_VENDORS:
        raise api_error(400, "invalid_llm_vendor", "Unsupported provider vendor")
    key_source = getattr(payload, "key_source", None)
    if key_source is not None:
        if key_source.type not in KEY_SOURCE_TYPES:
            raise api_error(400, "invalid_key_source", "Unsupported provider key source")
        if key_source.type == "env" and not (key_source.ref or "").strip():
            raise api_error(400, "invalid_key_source", "Env key source requires an env var name")

def _headers_for_profile(profile: LlmProviderProfile) -> dict[str, str]:
    if profile.key_source_type == "none":
        return {}
    env_name = profile.key_source_ref or "MYROLL_LLM_API_KEY"
    api_key = os.environ.get(env_name)
    if not api_key:
        raise api_error(400, "llm_api_key_missing", f"LLM API key env var is not set: {env_name}")
    return {"Authorization": f"Bearer {api_key}"}

def _chat_completions_url(profile: LlmProviderProfile) -> str:
    return f"{profile.base_url.rstrip('/')}/chat/completions"

def _models_url(profile: LlmProviderProfile) -> str:
    base = profile.base_url.rstrip("/")
    if base.endswith("/v1"):
        return f"{base}/models"
    return f"{base}/models"

def _chat_request(
    profile: LlmProviderProfile,
    messages: list[dict[str, str]],
    *,
    response_format: bool = False,
    generation_params: dict[str, object] | None = None,
) -> dict[str, object]:
    params = dict(generation_params or {})
    payload: dict[str, object] = {
        "model": profile.model_id,
        "messages": messages,
        "temperature": float(params.get("temperature", 0.2)),
    }
    for key in ("top_p", "max_tokens", "max_completion_tokens"):
        if key in params:
            payload[key] = params[key]
    if response_format:
        payload["response_format"] = {"type": "json_object"}
    return payload

def _send_chat(profile: LlmProviderProfile, payload: dict[str, object], *, timeout: float = 60.0) -> tuple[str, dict[str, object]]:
    headers = {"Content-Type": "application/json", **_headers_for_profile(profile)}
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(_chat_completions_url(profile), headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        raise api_error(504, "provider_timeout", "Provider request timed out") from exc
    except httpx.HTTPError as exc:
        raise api_error(502, "provider_unavailable", "Provider request failed") from exc
    try:
        data = response.json()
    except ValueError as exc:
        raise api_error(502, "provider_invalid_response", "Provider returned non-JSON response") from exc
    if response.status_code >= 400:
        message = data.get("error", {}).get("message") if isinstance(data.get("error"), dict) else None
        raise api_error(response.status_code, "provider_error", str(message or "Provider returned an error"))
    if isinstance(data, dict) and "error" in data and not data.get("choices"):
        raise api_error(502, "provider_error", str(data["error"]))
    try:
        text = str(data["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise api_error(502, "provider_invalid_response", "Provider response did not include message content") from exc
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return text, {"usage": usage or {}, "response_id": data.get("id") if isinstance(data, dict) else None}

def _record_probe_debug_payload(
    metadata: dict[str, object],
    probe_name: str,
    *,
    request_payload: dict[str, object] | None = None,
    response_text: str | None = None,
    response_metadata: dict[str, object] | None = None,
    error: Exception | None = None,
) -> None:
    if not _retain_llm_payloads():
        return
    probe_payloads = metadata.setdefault("probePayloads", {})
    if not isinstance(probe_payloads, dict):
        return
    probe = probe_payloads.setdefault(probe_name, {})
    if not isinstance(probe, dict):
        return
    if request_payload is not None:
        probe["request"] = request_payload
    if response_text is not None:
        probe["responseText"] = response_text
    if response_metadata is not None:
        probe["responseMetadata"] = response_metadata
    if error is not None:
        probe["error"] = getattr(error, "detail", None) or str(error)

def _probe_provider(profile: LlmProviderProfile) -> tuple[str, dict[str, object], str]:
    metadata: dict[str, object] = {"models_endpoint": "not_checked", "json_probe": "not_checked"}
    headers = _headers_for_profile(profile)
    try:
        with httpx.Client(timeout=10.0) as client:
            models_response = client.get(_models_url(profile), headers=headers)
        metadata["models_endpoint"] = "ok" if models_response.status_code < 400 else f"http_{models_response.status_code}"
    except httpx.HTTPError:
        metadata["models_endpoint"] = "unavailable"

    messages = [
        {"role": "system", "content": "Return JSON only."},
        {"role": "user", "content": 'Return exactly {"ok": true, "mode": "json_probe"} as JSON.'},
    ]
    json_probe_payload = _chat_request(profile, messages, response_format=True)
    _record_probe_debug_payload(metadata, "json_probe", request_payload=json_probe_payload)
    try:
        text, response_metadata = _compat_send_chat(profile, json_probe_payload, timeout=20.0)
        _record_probe_debug_payload(metadata, "json_probe", response_text=text, response_metadata=response_metadata)
        parsed = _parse_json_object(text)
        if parsed.get("ok") is True:
            metadata["json_probe"] = "ok"
            metadata["usage"] = response_metadata.get("usage", {})
            return "level_2_json_validated", metadata, "Provider returned valid JSON."
        metadata["json_probe"] = "invalid_shape"
    except Exception as error:  # noqa: BLE001
        metadata["json_probe"] = getattr(error, "detail", None) or str(error)
        _record_probe_debug_payload(metadata, "json_probe", error=error)

    text_probe_payload = _chat_request(profile, messages, response_format=False)
    _record_probe_debug_payload(metadata, "text_json_probe", request_payload=text_probe_payload)
    try:
        text, response_metadata = _compat_send_chat(profile, text_probe_payload, timeout=20.0)
        _record_probe_debug_payload(metadata, "text_json_probe", response_text=text, response_metadata=response_metadata)
        parsed = _parse_json_object(text)
        if parsed.get("ok") is True:
            metadata["text_json_probe"] = "ok"
            metadata["usage"] = response_metadata.get("usage", {})
            return "level_1_json_best_effort", metadata, "Provider returned parseable JSON without JSON mode."
    except Exception as error:  # noqa: BLE001
        metadata["text_json_probe"] = getattr(error, "detail", None) or str(error)
        _record_probe_debug_payload(metadata, "text_json_probe", error=error)
    return "level_0_text_only", metadata, "Provider answered, but structured JSON was not validated."

@router.get("/api/llm/provider-profiles", response_model=LlmProviderProfilesOut)
def list_provider_profiles(db: DbSession) -> LlmProviderProfilesOut:
    profiles = list(db.scalars(select(LlmProviderProfile).order_by(LlmProviderProfile.updated_at.desc(), LlmProviderProfile.label)))
    return LlmProviderProfilesOut(
        profiles=[_provider_out(profile) for profile in profiles],
        updated_at=max((profile.updated_at for profile in profiles), default=utc_now_z()),
    )

@router.post("/api/llm/provider-profiles", response_model=LlmProviderProfileOut, status_code=status.HTTP_201_CREATED)
def create_provider_profile(payload: LlmProviderProfileIn, db: DbSession) -> LlmProviderProfileOut:
    _validate_profile_payload(payload)
    now = utc_now_z()
    profile = LlmProviderProfile(
        id=_new_id(),
        label=payload.label,
        vendor=payload.vendor,
        base_url=payload.base_url.rstrip("/"),
        model_id=payload.model_id,
        key_source_type=payload.key_source.type,
        key_source_ref=payload.key_source.ref,
        conformance_level="unverified",
        capabilities_json="{}",
        created_at=now,
        updated_at=now,
    )
    with db.begin():
        db.add(profile)
    return _provider_out(profile)

@router.patch("/api/llm/provider-profiles/{profile_id}", response_model=LlmProviderProfileOut)
def patch_provider_profile(profile_id: UUID, payload: LlmProviderProfilePatch, db: DbSession) -> LlmProviderProfileOut:
    _validate_profile_payload(payload)
    with db.begin():
        profile = _require_provider(db, profile_id)
        data = payload.model_dump(exclude_unset=True)
        invalidates = False
        if "label" in data and data["label"] is not None:
            profile.label = str(data["label"])
        for field in ("vendor", "base_url", "model_id"):
            if field in data and data[field] is not None:
                value = str(data[field]).rstrip("/") if field == "base_url" else str(data[field])
                if getattr(profile, field) != value:
                    setattr(profile, field, value)
                    invalidates = True
        if "key_source" in data and data["key_source"] is not None:
            key_source = payload.key_source
            if key_source and (profile.key_source_type != key_source.type or profile.key_source_ref != key_source.ref):
                profile.key_source_type = key_source.type
                profile.key_source_ref = key_source.ref
                invalidates = True
        if invalidates:
            profile.conformance_level = "unverified"
            profile.capabilities_json = "{}"
            profile.last_probe_result_json = None
            profile.probed_at = None
        profile.updated_at = utc_now_z()
    return _provider_out(profile)

@router.post("/api/llm/provider-profiles/{profile_id}/test", response_model=ProviderTestOut)
def test_provider_profile(profile_id: UUID, db: DbSession) -> ProviderTestOut:
    profile = _require_provider(db, profile_id)
    level, metadata, message = _compat_probe_provider(profile)
    db.rollback()
    now = utc_now_z()
    with db.begin():
        profile = _require_provider(db, profile_id)
        profile.conformance_level = level
        profile.capabilities_json = _json_dump({"jsonMode": level == "level_2_json_validated", "nonStreamingChat": True})
        profile.last_probe_result_json = _json_dump({"ok": level in STRUCTURED_CONFORMANCE, "message": message, "metadata": metadata})
        profile.probed_at = now
        profile.updated_at = now
    return ProviderTestOut(profile=_provider_out(profile), ok=level in STRUCTURED_CONFORMANCE, conformance_level=level, message=message, metadata=metadata)

@router.get("/api/llm/runs/{run_id}", response_model=LlmRunOut)
def get_llm_run(run_id: UUID, db: DbSession) -> LlmRunOut:
    run = _require_run(db, run_id)
    if (
        run.task_kind.startswith("adventure.spine.")
        or run.task_kind.startswith("adventure.dependency.")
        or run.task_kind.startswith("adventure.prep.")
        or run.task_kind.startswith("session.prep.")
    ):
        raise api_error(404, "llm_run_not_found", "LLM run not found")
    return _run_out(run)

@router.post("/api/llm/runs/{run_id}/cancel", response_model=LlmRunOut)
def cancel_llm_run(run_id: UUID, db: DbSession) -> LlmRunOut:
    with db.begin():
        run = _require_run(db, run_id)
        run.cancel_requested_at = utc_now_z()
        if run.status == "running":
            run.status = "canceled"
        run.updated_at = run.cancel_requested_at
    return _run_out(run)



def _compat_send_chat(profile: LlmProviderProfile, payload: dict[str, object], *, timeout: float = 60.0) -> tuple[str, dict[str, object]]:
    return compat_attr("_send_chat", _send_chat)(profile, payload, timeout=timeout)


def _compat_probe_provider(profile: LlmProviderProfile) -> tuple[str, dict[str, object], str]:
    return compat_attr("_probe_provider", _probe_provider)(profile)


__all__ = [name for name in globals() if not name.startswith("__") and name != "router"]
