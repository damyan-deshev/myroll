"""Generation-only parameter schemas, provenance and lossless wire mapping.

Capability discovery uses explicit provider metadata or a dated exact-model docs
snapshot. A model-list entry alone is never treated as parameter support.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from typing import Any

from .llm_transport import CODEX_BASE_URL, OPENAI_BASE_URL, TransportError

SAFE_TYPES = {
    "reasoning_effort": "string", "temperature": "number", "top_p": "number", "top_k": "integer",
    "min_p": "number", "typical_p": "number", "frequency_penalty": "number", "presence_penalty": "number",
    "repetition_penalty": "number", "seed": "integer", "stop": "array", "max_output_tokens": "integer",
    "verbosity": "string", "service_tier": "string",
}
ALIASES = {"max_tokens": "max_output_tokens", "max_completion_tokens": "max_output_tokens", "reasoning.effort": "reasoning_effort", "text.verbosity": "verbosity"}
DOCS_URL = "https://developers.openai.com/api/docs/models/gpt-6.1-sol"
DOCS_GUIDE = "https://developers.openai.com/api/docs/guides/latest-model?model=gpt-6.1-sol"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _load(value: str | None) -> dict:
    try:
        data = json.loads(value or "{}")
        return data if isinstance(data, dict) else {}
    except (ValueError, TypeError):
        return {}


def clean_schemas(raw: dict, *, strict: bool = False) -> tuple[dict, list[str]]:
    """Copy safe generation schema fields; no tool/model/endpoint payload keys."""
    result, ignored = {}, []
    if not isinstance(raw, dict):
        raise TransportError(400, "invalid_parameter_capabilities", "Parameter capabilities must be a parameter schema object.")
    for original, item in raw.items():
        name = ALIASES.get(original, original)
        if name not in SAFE_TYPES:
            if strict:
                raise TransportError(400, "unsupported_generation_parameter", f"Generation parameter is not exposed: {original}")
            ignored.append(str(original))
            continue
        if not isinstance(item, dict):
            item = {"type": SAFE_TYPES[name]}
        wire_name = item.get("wire_name", original)
        if not isinstance(wire_name, str) or ALIASES.get(wire_name, wire_name) != name:
            raise TransportError(400, "invalid_parameter_capabilities", f"Unsafe wire mapping for parameter: {name}")
        schema = {"type": item.get("type", SAFE_TYPES[name]), "wire_name": wire_name}
        # Stop accepts a string or string list on both supported protocols.
        if name == "stop" and schema["type"] == "string":
            pass
        elif schema["type"] != SAFE_TYPES[name]:
            raise TransportError(400, "invalid_parameter_capabilities", f"Invalid type for generation parameter: {name}")
        if "enum" in item:
            if not isinstance(item["enum"], list) or not item["enum"]:
                raise TransportError(400, "invalid_parameter_capabilities", f"Invalid choices for generation parameter: {name}")
            schema["enum"] = deepcopy(item["enum"])
        for bound in ("minimum", "maximum"):
            if bound in item:
                value = item[bound]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise TransportError(400, "invalid_parameter_capabilities", f"Invalid bounds for generation parameter: {name}")
                schema[bound] = value
        if "minimum" in schema and "maximum" in schema and schema["minimum"] > schema["maximum"]:
            raise TransportError(400, "invalid_parameter_capabilities", f"Invalid bounds for generation parameter: {name}")
        if "requires" in item:
            requires = item["requires"]
            if not isinstance(requires, dict) or any(key not in SAFE_TYPES or not isinstance(options, list) or not options for key, options in requires.items()):
                raise TransportError(400, "invalid_parameter_capabilities", f"Invalid parameter compatibility rule: {name}")
            schema["requires"] = deepcopy(requires)
        result[name] = schema
    return result, ignored


def capability_result(model_id: str, transport: str, parameters: dict, *, kind: str, url: str | None, message: str, warnings: list[str] | None = None) -> dict:
    defaults = {}
    if kind in {"provider_live", "docs_snapshot"} and "medium" in parameters.get("reasoning_effort", {}).get("enum", []):
        defaults["reasoning_effort"] = "medium"
        parameters = deepcopy(parameters)
        parameters["reasoning_effort"]["default"] = "medium"
    return {"model_id": model_id, "transport": transport, "status": "unverified" if kind in {"manual_unverified", "unavailable"} else "verified", "source": {"kind": kind, "url": url, "checked_at": _now(), "message": message}, "parameters": parameters, "defaults": defaults, "warnings": warnings or []}


def docs_capabilities(model_id: str, transport: str) -> dict | None:
    # Exact ID, checked against the official model page and GPT-6 guide on
    # 2026-11-14. Never extend this contract to a prefix/snapshot or another route.
    if model_id != "gpt-6.1-sol" or transport not in {"openai_responses", "codex"}:
        return None
    schemas, _ = clean_schemas({"reasoning_effort": {"type": "string", "enum": ["low", "medium", "high", "xhigh", "max"]}, "verbosity": {"type": "string", "enum": ["low", "medium", "high"]}})
    result = capability_result(model_id, transport, schemas, kind="docs_snapshot", url=DOCS_URL, message="Exact-model official API documentation snapshot checked 2026-11-14; this is not a live capability response.", warnings=["Temperature and top_p are not supported for this model's reasoning modes. No sampling default is imposed."])
    result["source"]["checked_at"] = "2026-11-14"
    result["source"]["additional_urls"] = [DOCS_GUIDE]
    if transport == "openai_responses":
        result["parameters"]["max_output_tokens"] = {"type": "integer", "minimum": 1, "maximum": 128000, "wire_name": "max_output_tokens"}
        result["source"]["additional_urls"].append("https://developers.openai.com/api/reference/resources/responses/methods/create")
    if transport == "codex":
        result["status"] = "partial"
        result["warnings"].append("Codex account catalog unavailable: API documentation is a limited fallback; Codex-only options require live discovery.")
    return result


def from_provider_metadata(model_id: str, transport: str, entry: dict, url: str) -> dict | None:
    raw: dict = {}
    parameters = entry.get("parameters") or entry.get("parameter_schema")
    if isinstance(parameters, dict):
        raw.update(parameters.get("properties", parameters))
    advertised = entry.get("supported_parameters")
    if isinstance(advertised, list):
        raw.update({name: raw.get(name, {}) for name in advertised if isinstance(name, str)})
    elif isinstance(advertised, dict):
        raw.update(advertised)
    reasoning = entry.get("reasoning")
    if isinstance(reasoning, dict) and isinstance(reasoning.get("supported_efforts"), list) and reasoning["supported_efforts"]:
        raw.pop("reasoning", None)
        raw["reasoning_effort"] = {"type": "string", "enum": reasoning["supported_efforts"], "wire_name": "reasoning.effort"}
    # These Codex fields carry real model-specific choices, not generic priors.
    levels = entry.get("supported_reasoning_levels")
    if isinstance(levels, list):
        efforts = [item.get("effort") if isinstance(item, dict) else item for item in levels]
        efforts = [value for value in efforts if isinstance(value, str) and value]
        if efforts:
            raw["reasoning_effort"] = {"type": "string", "enum": efforts}
    if entry.get("support_verbosity") is True:
        raw["verbosity"] = {"type": "string", "enum": ["low", "medium", "high"]}
    tiers = entry.get("service_tiers")
    if isinstance(tiers, list):
        values = [item.get("id") if isinstance(item, dict) else item for item in tiers]
        values = [value for value in values if isinstance(value, str) and value]
        if values:
            raw["service_tier"] = {"type": "string", "enum": values}
    if not raw:
        return None
    schemas, ignored = clean_schemas(raw)
    return capability_result(model_id, transport, schemas, kind="provider_live", url=url, message="Parameter support explicitly advertised by this provider for this model.", warnings=[f"Advertised parameter is not exposed by Myroll: {name}" for name in ignored])


def manual_capabilities(model_id: str, transport: str, raw: dict) -> dict:
    schemas, _ = clean_schemas(raw, strict=True)
    return capability_result(model_id, transport, schemas, kind="manual_unverified", url=None, message="User-declared parameter support; not verified provider metadata. A successful explicit probe is required before session binding.")


def stored_capabilities(profile) -> dict:
    generation = _load(getattr(profile, "capabilities_json", None)).get("generation")
    if isinstance(generation, dict) and generation.get("model_id") == profile.model_id and generation.get("transport") == (getattr(profile, "transport", None) or "chat_completions"):
        return generation
    mode = getattr(profile, "transport", None) or "chat_completions"
    official = (mode == "codex" and profile.base_url.rstrip("/") == CODEX_BASE_URL) or (mode == "openai_responses" and profile.base_url.rstrip("/") == OPENAI_BASE_URL)
    fallback = docs_capabilities(profile.model_id, mode) if official else None
    return fallback or capability_result(profile.model_id, mode, {}, kind="unavailable", url=None, message="This endpoint has not supplied parameter support. A model listing alone does not establish it.")


def validate_params(values: dict, capabilities: dict) -> dict:
    if not isinstance(values, dict):
        raise TransportError(400, "invalid_generation_params", "Generation parameters must be an object.")
    parameters = capabilities.get("parameters", {})
    result = {}
    for original, value in values.items():
        name = ALIASES.get(original, original)
        if name not in SAFE_TYPES or name not in parameters:
            raise TransportError(400, "unsupported_generation_parameter", f"Parameter support is not established for this model: {original}")
        schema = parameters[name]
        type_name = schema.get("type", SAFE_TYPES[name])
        valid = (isinstance(value, str) if type_name == "string" else isinstance(value, list) and all(isinstance(item, str) for item in value) if type_name == "array" else isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and (type_name != "integer" or isinstance(value, int)))
        if not valid or ("enum" in schema and value not in schema["enum"]):
            raise TransportError(400, "invalid_generation_params", f"Invalid value for generation parameter: {name}")
        if isinstance(value, (int, float)) and (("minimum" in schema and value < schema["minimum"]) or ("maximum" in schema and value > schema["maximum"])):
            raise TransportError(400, "invalid_generation_params", f"Generation parameter is outside the advertised bounds: {name}")
        if name in result and result[name] != value:
            raise TransportError(400, "invalid_generation_params", f"Conflicting aliases for generation parameter: {name}")
        result[name] = value
    for name in result:
        for required, options in parameters[name].get("requires", {}).items():
            if required not in result or result[required] not in options:
                raise TransportError(400, "invalid_generation_params", f"Parameter {name} requires an advertised compatible value for {required}.")
    return result


def effective_generation_params(profile, overrides: dict | None = None) -> dict:
    configured = _load(getattr(profile, "generation_params_json", None))
    # Defaults are stored explicitly on NEW configurations, never injected into
    # old immutable snapshots with an empty or absent parameter selection.
    return validate_params(configured | (overrides or {}), stored_capabilities(profile))


def wire_generation_params(values: dict, transport: str, capabilities: dict | None = None) -> dict:
    result = {}
    seen = {}
    schemas = (capabilities or {}).get("parameters", {})
    for original, value in values.items():
        name = ALIASES.get(original, original)
        if name not in SAFE_TYPES:
            raise TransportError(400, "unsupported_generation_parameter", f"Generation parameter is not exposed: {original}")
        if name in seen and seen[name] != value:
            raise TransportError(400, "invalid_generation_params", f"Conflicting aliases for generation parameter: {name}")
        seen[name] = value
        if transport in {"codex", "openai_responses"}:
            if name == "reasoning_effort":
                result["reasoning"] = {"effort": value}
            elif name == "verbosity":
                result["text"] = {"verbosity": value}
            elif name in {"temperature", "top_p", "max_output_tokens", "service_tier"}:
                result[name] = value
            else:
                raise TransportError(400, "unsupported_generation_parameter", f"This Responses transport does not expose parameter: {name}")
        else:
            wire_name = schemas.get(name, {}).get("wire_name", name)
            if wire_name not in SAFE_TYPES and wire_name not in ALIASES:
                raise TransportError(400, "unsupported_generation_parameter", "Unsafe generation parameter mapping.")
            if name == "max_output_tokens" and wire_name == name and "wire_name" not in schemas.get(name, {}):
                wire_name = "max_tokens"
            if wire_name in {"reasoning.effort", "text.verbosity"}:
                parent, child = wire_name.split(".")
                result.setdefault(parent, {})[child] = value
            else:
                result[wire_name] = value
    return result


def generation_audit(profile, chat_payload: dict) -> dict:
    mode = getattr(profile, "transport", None) or "chat_completions"
    supplied = {key: value for key, value in chat_payload.items() if key not in {"model", "messages", "response_format"}}
    configured = _load(getattr(profile, "generation_params_json", None))
    capabilities = stored_capabilities(profile)
    # _chat_request has already validated the configured canonical values and
    # mapped compatible keys. Audit follows the identical Responses conversion.
    effective = wire_generation_params(supplied, mode, capabilities) if mode in {"codex", "openai_responses"} else supplied
    return {"configured": configured, "effective": effective, "transport": mode, "model_id": profile.model_id, "source": capabilities.get("source", {})}
