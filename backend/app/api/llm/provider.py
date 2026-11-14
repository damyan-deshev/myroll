from __future__ import annotations

from .compat import compat_attr
from .schemas import *
from .shared import *
from . import codex_runtime
from .llm_transport import CODEX_BASE_URL, OPENAI_BASE_URL, DEFAULT_MODEL_ID, TransportError, send_responses, upstream_error
from datetime import datetime, timezone
from copy import deepcopy
from .provider_parameters import (
    capability_result, docs_capabilities, from_provider_metadata, manual_capabilities,
    stored_capabilities, effective_generation_params, validate_params,
    wire_generation_params, generation_audit,
)

router = APIRouter()
_parameter_discoveries: dict[str, dict] = {}


def _parameter_key(profile) -> str:
    return _json_dump([profile.vendor, getattr(profile, "transport", None) or "chat_completions", profile.base_url, profile.model_id, profile.key_source_type, profile.key_source_ref])


def _fallback_parameters(profile, warning: str = "") -> dict:
    mode = getattr(profile, "transport", None) or "chat_completions"
    result = docs_capabilities(profile.model_id, mode) if (mode == "codex" and profile.base_url.rstrip("/") == CODEX_BASE_URL) or (mode == "openai_responses" and profile.base_url.rstrip("/") == OPENAI_BASE_URL) else None
    if result is None:
        result = capability_result(profile.model_id, mode, {}, kind="unavailable", url=None, message="The provider has not advertised model parameter capabilities. Generic /models listings do not establish supported parameters.")
    if warning:
        result["warnings"].append(warning)
    return result


def _discover_parameters(profile, *, manual: dict | None = None) -> dict:
    mode = getattr(profile, "transport", None) or "chat_completions"
    if manual is not None:
        return manual_capabilities(profile.model_id, mode, manual)
    warning = ""
    try:
        if mode == "codex":
            data, url = codex_runtime.model_catalog()
        else:
            url = _models_url(profile)
            with httpx.Client(timeout=10.0, follow_redirects=False) as client:
                response = client.get(url, headers=_headers_for_profile(profile))
            if response.status_code >= 300:
                raise upstream_error(response.status_code)
            data = response.json()
        entries = data.get("models", data.get("data", [])) if isinstance(data, dict) else data if isinstance(data, list) else []
        if not isinstance(entries, list):
            entries = []
        entry = next((item for item in entries if isinstance(item, dict) and (item.get("slug") or item.get("id")) == profile.model_id), None)
        discovered = from_provider_metadata(profile.model_id, mode, entry, url) if entry is not None else None
        if discovered is not None:
            _parameter_discoveries[_parameter_key(profile)] = discovered
            return discovered
        warning = "The model listing contains no explicit parameter schema for this selected model."
    except Exception:
        # Credentials and raw upstream errors are never copied into capabilities.
        warning = "Live provider metadata could not be obtained. No inference request was made."
    result = _fallback_parameters(profile, warning)
    _parameter_discoveries[_parameter_key(profile)] = result
    return result


def _configure_parameters(profile, payload, *, creating: bool) -> None:
    explicit = payload.model_fields_set
    if getattr(payload, "parameter_capabilities", None) is not None:
        capabilities = manual_capabilities(profile.model_id, profile.transport, payload.parameter_capabilities)
    elif _parameter_key(profile) in _parameter_discoveries:
        capabilities = deepcopy(_parameter_discoveries[_parameter_key(profile)])
    else:
        capabilities = stored_capabilities(profile) if not creating else _fallback_parameters(profile)
    params = payload.generation_params if "generation_params" in explicit else capabilities.get("defaults", {}) if creating else _json_load(getattr(profile, "generation_params_json", "{}"), {})
    params = validate_params(params, capabilities)
    # Verify wire expressibility before saving: advertised provider knobs which
    # this protocol cannot represent must never be silently dropped.
    wire_generation_params(params, profile.transport, capabilities)
    previous = _json_load(profile.capabilities_json or "{}", {})
    profile.capabilities_json = _json_dump({**previous, "generation": capabilities})
    profile.generation_params_json = _json_dump(params)


def _provider_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _auth_call(request: Request, action):
    try:
        codex_runtime.auth_dir(request.app.state.settings)
        return action()
    except TransportError as error:
        raise api_error(error.status, error.code, error.message) from error
    except OSError as error:
        raise api_error(500, "codex_auth_storage_error", "Myroll authentication storage is unavailable.") from error


@router.get("/api/llm/options")
def llm_options(request: Request) -> dict[str, object]:
    try:
        codex_status = _auth_call(request, codex_runtime.auth_status)
    except Exception:
        codex_status = {"available": False, "status": "auth_storage_unavailable", "message": "Myroll's private Codex authentication storage is unavailable. Check its configuration."}
    api_ready = bool(os.environ.get("OPENAI_API_KEY"))
    common = {"default_model_id": DEFAULT_MODEL_ID, "models": [DEFAULT_MODEL_ID]}
    return {"default_model_id": DEFAULT_MODEL_ID, "choices": [
        {**common, "id": "openai_api", "label": "OpenAI API", "transport": "openai_responses", "vendor": "openai", "base_url": OPENAI_BASE_URL, "key_source": {"type": "env", "ref": "OPENAI_API_KEY"}, "available": api_ready, "status": "ready" if api_ready else "missing_api_key", "message": "Uses OPENAI_API_KEY and API billing." if api_ready else "Set OPENAI_API_KEY on the Myroll server to use API billing."},
        {**common, "id": "codex", "label": "Codex · ChatGPT quota", "transport": "codex", "vendor": "openai", "base_url": CODEX_BASE_URL, "key_source": {"type": "none", "ref": None}, **codex_status},
        {**common, "id": "openai_compatible", "label": "OpenAI-compatible", "transport": "chat_completions", "vendor": "custom", "base_url": "", "key_source": {"type": "env", "ref": "MYROLL_LLM_API_KEY"}, "available": True, "status": "configure_endpoint", "message": "Enter your provider endpoint, model and API-key environment variable. Local providers may use no key."},
    ]}


@router.post("/api/llm/codex/device-auth")
def begin_codex_auth(request: Request) -> dict[str, object]:
    return _auth_call(request, codex_runtime.begin_device_auth)


@router.post("/api/llm/codex/device-auth/{attempt_id}/poll")
def poll_codex_auth(attempt_id: str, request: Request) -> dict[str, object]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,100}", attempt_id):
        raise api_error(404, "codex_auth_attempt_not_found", "This sign-in attempt is no longer current. Start a new sign-in.")
    return _auth_call(request, lambda: codex_runtime.poll_device_auth(attempt_id))


@router.post("/api/llm/parameters")
def discover_draft_parameters(body: dict[str, object], request: Request) -> dict[str, object]:
    try:
        payload = LlmProviderProfileIn.model_validate({"label": "Parameter discovery", **body})
    except ValueError as error:
        raise api_error(400, "invalid_provider_parameters_request", "Supply a valid provider, endpoint, model and key-source reference.") from error
    _validate_profile_payload(payload)
    draft = LlmProviderProfile(vendor=payload.vendor, transport=payload.transport, base_url=payload.base_url, model_id=payload.model_id, key_source_type=payload.key_source.type, key_source_ref=payload.key_source.ref, capabilities_json="{}", generation_params_json="{}")
    return _auth_call(request, lambda: _discover_parameters(draft, manual=payload.parameter_capabilities)) if payload.transport == "codex" else _safe_parameter_call(lambda: _discover_parameters(draft, manual=payload.parameter_capabilities))


def _safe_parameter_call(action):
    try:
        return action()
    except TransportError as error:
        raise api_error(error.status, error.code, error.message) from error


@router.get("/api/llm/provider-profiles/{profile_id}/parameters")
def discover_profile_parameters(profile_id: UUID, request: Request, db: DbSession) -> dict[str, object]:
    profile = _require_provider(db, profile_id)
    return _auth_call(request, lambda: _discover_parameters(profile)) if profile.transport == "codex" else _safe_parameter_call(lambda: _discover_parameters(profile))

def _provider_out(profile: LlmProviderProfile) -> LlmProviderProfileOut:
    return LlmProviderProfileOut(
        id=profile.id,
        label=profile.label,
        vendor=profile.vendor,
        transport=getattr(profile, "transport", None) or "chat_completions",
        base_url=profile.base_url,
        model_id=profile.model_id,
        key_source={"type": profile.key_source_type, "ref": profile.key_source_ref},
        conformance_level=profile.conformance_level,
        capabilities=_json_load(profile.capabilities_json, {}),
        generation_params=_json_load(getattr(profile, "generation_params_json", "{}"), {}),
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
        "transport": getattr(profile, "transport", None) or "chat_completions",
        "baseUrl": profile.base_url,
        "modelId": profile.model_id,
        "conformanceLevel": profile.conformance_level,
        "generationParams": _json_load(getattr(profile, "generation_params_json", "{}"), {}),
        "parameterCapabilities": _json_load(profile.capabilities_json, {}).get("generation", {}),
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

def _validate_profile_payload(payload: LlmProviderProfileIn | LlmProviderProfilePatch, profile: LlmProviderProfile | None = None) -> None:
    vendor = getattr(payload, "vendor", None)
    if vendor is not None and vendor not in PROVIDER_VENDORS:
        raise api_error(400, "invalid_llm_vendor", "Unsupported provider vendor")
    key_source = getattr(payload, "key_source", None)
    if key_source is not None:
        if key_source.type not in KEY_SOURCE_TYPES:
            raise api_error(400, "invalid_key_source", "Unsupported provider key source")
        if key_source.type == "env" and not (key_source.ref or "").strip():
            raise api_error(400, "invalid_key_source", "Env key source requires an env var name")
    transport = getattr(payload, "transport", None) or getattr(profile, "transport", None) or "chat_completions"
    if transport not in {"chat_completions", "openai_responses", "codex"}:
        raise api_error(400, "invalid_llm_transport", "Unsupported provider transport")
    base = getattr(payload, "base_url", None) or getattr(profile, "base_url", "")
    parsed_base = urlparse(base)
    if parsed_base.scheme not in {"http", "https"} or not parsed_base.hostname or parsed_base.username or parsed_base.password or parsed_base.query or parsed_base.fragment:
        raise api_error(400, "invalid_provider_endpoint", "Use an HTTP(S) provider endpoint without embedded credentials, query tokens or fragments. Configure credentials through the key-source reference.")
    effective_vendor = vendor or getattr(profile, "vendor", None)
    source_type = key_source.type if key_source else getattr(profile, "key_source_type", "none")
    source_ref = key_source.ref if key_source else getattr(profile, "key_source_ref", None)
    if transport in {"codex", "openai_responses"}:
        required_base = CODEX_BASE_URL if transport == "codex" else OPENAI_BASE_URL
        if base.rstrip("/") != required_base or effective_vendor != "openai":
            raise api_error(400, "invalid_provider_endpoint", "This transport requires its official OpenAI endpoint and vendor.")
        if transport == "codex" and (source_type != "none" or source_ref):
            raise api_error(400, "invalid_key_source", "Codex uses Myroll's own ChatGPT sign-in, never an API key.")
        if transport == "openai_responses" and (source_type != "env" or not source_ref):
            raise api_error(400, "invalid_key_source", "OpenAI API requires an explicit API-key environment variable.")

def _headers_for_profile(profile: LlmProviderProfile) -> dict[str, str]:
    if getattr(profile, "transport", None) == "codex":
        return {}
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
    try:
        params = effective_generation_params(profile, generation_params)
        mode = getattr(profile, "transport", None) or "chat_completions"
        params = wire_generation_params(params, mode, stored_capabilities(profile)) if mode == "chat_completions" else params
    except TransportError as error:
        raise api_error(error.status, error.code, error.message) from error
    payload: dict[str, object] = {"model": profile.model_id, "messages": messages, **params}
    if response_format:
        payload["response_format"] = {"type": "json_object"}
    return payload

def _send_chat(profile: LlmProviderProfile, payload: dict[str, object], *, timeout: float = 60.0) -> tuple[str, dict[str, object]]:
    transport = getattr(profile, "transport", None) or "chat_completions"
    if transport not in {"chat_completions", "codex", "openai_responses"}:
        raise api_error(400, "invalid_llm_transport", "Unsupported provider transport")
    if transport in {"codex", "openai_responses"}:
        expected = CODEX_BASE_URL if transport == "codex" else OPENAI_BASE_URL
        if profile.base_url.rstrip("/") != expected:
            raise api_error(400, "invalid_provider_endpoint", "This provider requires its official endpoint.")
        try:
            if transport == "codex":
                return codex_runtime.call_codex(payload, timeout=timeout)
            return send_responses(payload, base_url=expected, headers={"Content-Type": "application/json", **_headers_for_profile(profile)}, timeout=timeout, codex=False)
        except TransportError as error:
            raise api_error(error.status, error.code, error.message) from error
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
    if response.status_code >= 300:
        error = upstream_error(response.status_code)
        raise api_error(error.status, error.code, error.message)
    if isinstance(data, dict) and "error" in data and not data.get("choices"):
        raise api_error(502, "provider_error", "Provider returned an error.")
    try:
        text = str(data["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise api_error(502, "provider_invalid_response", "Provider response did not include message content") from exc
    usage = data.get("usage") if isinstance(data, dict) and isinstance(data.get("usage"), dict) else {}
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
    if getattr(profile, "transport", None) == "codex":
        metadata["models_endpoint"] = "configured_model"
    else:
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
    now = _provider_timestamp()
    profile = LlmProviderProfile(
        id=_new_id(),
        label=payload.label,
        vendor=payload.vendor,
        transport=payload.transport,
        base_url=payload.base_url.rstrip("/"),
        model_id=payload.model_id,
        key_source_type=payload.key_source.type,
        key_source_ref=payload.key_source.ref,
        conformance_level="unverified",
        capabilities_json="{}",
        created_at=now,
        updated_at=now,
    )
    _safe_parameter_call(lambda: _configure_parameters(profile, payload, creating=True))
    with db.begin():
        db.add(profile)
    return _provider_out(profile)

@router.patch("/api/llm/provider-profiles/{profile_id}", response_model=LlmProviderProfileOut)
def patch_provider_profile(profile_id: UUID, payload: LlmProviderProfilePatch, db: DbSession) -> LlmProviderProfileOut:
    with db.begin():
        profile = _require_provider(db, profile_id)
        _validate_profile_payload(payload, profile)
        old_params = getattr(profile, "generation_params_json", "{}") or "{}"
        data = payload.model_dump(exclude_unset=True)
        invalidates = False
        if "label" in data and data["label"] is not None:
            profile.label = str(data["label"])
        for field in ("vendor", "base_url", "model_id", "transport"):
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
        if invalidates or "generation_params" in payload.model_fields_set or "parameter_capabilities" in payload.model_fields_set:
            old_generation = _json_load(profile.capabilities_json, {}).get("generation")
            if invalidates:
                profile.capabilities_json = "{}"
            _safe_parameter_call(lambda: _configure_parameters(profile, payload, creating=False))
            invalidates = invalidates or old_params != profile.generation_params_json or old_generation != _json_load(profile.capabilities_json, {}).get("generation")
        if invalidates:
            profile.conformance_level = "unverified"
            profile.capabilities_json = _json_dump({"generation": _json_load(profile.capabilities_json, {}).get("generation", {})})
            profile.last_probe_result_json = None
            profile.probed_at = None
        profile.updated_at = _provider_timestamp()
    return _provider_out(profile)

@router.post("/api/llm/provider-profiles/{profile_id}/test", response_model=ProviderTestOut)
def test_provider_profile(profile_id: UUID, db: DbSession) -> ProviderTestOut:
    profile = _require_provider(db, profile_id)
    tested_identity = (profile.updated_at, profile.label, profile.vendor, profile.transport, profile.base_url, profile.model_id, profile.key_source_type, profile.key_source_ref, profile.generation_params_json, profile.capabilities_json)
    level, metadata, message = _compat_probe_provider(profile)
    db.rollback()
    now = _provider_timestamp()
    with db.begin():
        profile = _require_provider(db, profile_id)
        current_identity = (profile.updated_at, profile.label, profile.vendor, profile.transport, profile.base_url, profile.model_id, profile.key_source_type, profile.key_source_ref, profile.generation_params_json, profile.capabilities_json)
        if current_identity != tested_identity:
            raise api_error(409, "llm_provider_changed", "Provider settings changed during the test. Test the current settings again.")
        updated = db.execute(update(LlmProviderProfile).where(
            LlmProviderProfile.id == profile.id,
            LlmProviderProfile.updated_at == tested_identity[0],
        ).values(
            conformance_level=level,
            capabilities_json=_json_dump({**_json_load(profile.capabilities_json, {}), "jsonMode": level == "level_2_json_validated", "nonStreamingChat": True}),
            last_probe_result_json=_json_dump({"ok": level in STRUCTURED_CONFORMANCE, "message": message, "metadata": metadata}),
            probed_at=now, updated_at=now,
        ).execution_options(synchronize_session=False))
        if updated.rowcount != 1:
            raise api_error(409, "llm_provider_changed", "Provider settings changed during the test. Test the current settings again.")
        db.refresh(profile)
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
