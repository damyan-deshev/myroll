from __future__ import annotations

import json

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.api.llm import provider
from backend.app.api.llm import provider_parameters as parameters
from backend.app.api.llm import llm_transport
from backend.app.api.llm import codex_runtime
from backend.app.db.models import LlmProviderProfile
from backend.app.factory import create_app
from backend.app.session_ai import bind_session_provider
from backend.app.db.models import Session as CampaignSession


def profile(*, mode="chat_completions", model="fixture", capabilities=None, params=None):
    return LlmProviderProfile(id="fixture", label="Fixture", vendor="custom" if mode == "chat_completions" else "openai", transport=mode, base_url="http://provider.test/v1" if mode == "chat_completions" else llm_transport.CODEX_BASE_URL if mode == "codex" else llm_transport.OPENAI_BASE_URL, model_id=model, key_source_type="none", capabilities_json=json.dumps({"generation": capabilities} if capabilities else {}), generation_params_json=json.dumps(params or {}))


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    provider._parameter_discoveries.clear()
    monkeypatch.setenv("MYROLL_AUTH_DIR", str(tmp_path / "auth"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)


def test_no_implicit_temperature_and_no_changes_to_old_empty_snapshots():
    assert provider._chat_request(profile(), []) == {"model": "fixture", "messages": []}
    old = profile(mode="openai_responses", model="gpt-6.1-sol")
    assert "temperature" not in provider._chat_request(old, [])
    assert "reasoning_effort" not in provider._chat_request(old, [])


def test_live_codex_metadata_exact_enum_medium_default_and_tier_ids():
    caps = parameters.from_provider_metadata("gpt-6.1-sol", "codex", {"supported_reasoning_levels": [{"effort": "low"}, {"effort": "medium"}, {"effort": "ultra"}], "support_verbosity": True, "service_tiers": [{"id": "priority", "name": "Fast"}]}, "https://chatgpt.com/backend-api/codex/models")
    assert caps["source"]["kind"] == "provider_live"
    assert caps["parameters"]["reasoning_effort"]["enum"] == ["low", "medium", "ultra"]
    assert caps["defaults"] == {"reasoning_effort": "medium"}
    assert caps["parameters"]["service_tier"]["enum"] == ["priority"]
    assert "temperature" not in caps["parameters"]


def test_bare_model_listing_does_not_invent_capabilities():
    assert parameters.from_provider_metadata("fixture", "chat_completions", {"id": "fixture", "object": "model", "owned_by": "local"}, "http://local/models") is None
    assert parameters.docs_capabilities("gpt-6.1-sol-pretend", "openai_responses") is None
    assert parameters.docs_capabilities("unrecognized-model", "openai_responses") is None


def test_api_docs_fallback_is_dated_exact_and_different_from_codex():
    api = parameters.docs_capabilities("gpt-6.1-sol", "openai_responses")
    codex = parameters.docs_capabilities("gpt-6.1-sol", "codex")
    assert api["source"]["kind"] == "docs_snapshot" and api["source"]["checked_at"] == "2026-11-14"
    assert api["source"]["url"] == parameters.DOCS_URL
    assert api["defaults"] == {"reasoning_effort": "medium"}
    assert api["parameters"]["max_output_tokens"]["maximum"] == 128000
    assert "ultra" not in api["parameters"]["reasoning_effort"]["enum"]
    assert codex["status"] == "partial" and codex["defaults"] == {"reasoning_effort": "medium"}
    assert "max_output_tokens" not in codex["parameters"]


def test_advertised_schema_bounds_and_extra_sampling_survive_chat_mapping():
    caps = parameters.from_provider_metadata("fixture", "chat_completions", {"parameters": {"temperature": {"type": "number", "minimum": 0, "maximum": 1}, "top_k": {"type": "integer", "minimum": 1, "maximum": 80}, "min_p": {"type": "number"}, "typical_p": {"type": "number"}, "repetition_penalty": {"type": "number"}, "frequency_penalty": {"type": "number"}, "presence_penalty": {"type": "number"}, "seed": {"type": "integer"}, "stop": {"type": "array"}, "max_completion_tokens": {"type": "integer", "maximum": 5000}}}, "http://provider.test/v1/models")
    selected = {"temperature": .8, "top_k": 40, "min_p": .1, "typical_p": .9, "repetition_penalty": 1.1, "frequency_penalty": .2, "presence_penalty": -.2, "seed": 7, "stop": ["END"], "max_output_tokens": 2000}
    configured = profile(capabilities=caps, params=selected)
    wire = provider._chat_request(configured, [])
    assert wire["temperature"] == .8 and wire["top_k"] == 40 and wire["seed"] == 7
    assert wire["max_completion_tokens"] == 2000 and "max_output_tokens" not in wire
    expected = {key: value for key, value in selected.items() if key != "max_output_tokens"} | {"max_completion_tokens": 2000}
    assert parameters.generation_audit(configured, wire)["effective"] == expected
    with pytest.raises(llm_transport.TransportError):
        parameters.validate_params({"temperature": 1.1}, caps)
    with pytest.raises(llm_transport.TransportError):
        parameters.validate_params({"top_k": True}, caps)


def test_explicit_max_output_tokens_key_survives_snapshot_posted_wire_and_audit(monkeypatch):
    caps = parameters.from_provider_metadata("fixture", "chat_completions", {"parameters": {"max_output_tokens": {"type": "integer", "minimum": 1}}}, "http://provider.test/v1/models")
    assert caps["parameters"]["max_output_tokens"]["wire_name"] == "max_output_tokens"
    snapshot = {"provider_profile_id": "fixture", "label": "Frozen", "vendor": "custom", "transport": "chat_completions", "base_url": "http://provider.test/v1", "model_id": "fixture", "key_source": {"type": "none", "ref": None}, "conformance_level": "level_2_json_validated", "capabilities": {"generation": caps}, "generation_params": {"max_output_tokens": 1234}, "bound_at": "2026-11-14T00:00:00Z"}
    frozen = bind_session_provider(None, CampaignSession(ai_provider_json=json.dumps(snapshot)), "fixture")
    payload = provider._chat_request(frozen, [{"role": "user", "content": "Synthetic request"}])
    expected_wire = {"model": "fixture", "messages": [{"role": "user", "content": "Synthetic request"}], "max_output_tokens": 1234}
    assert payload == expected_wire
    original = httpx.Client
    posted = []
    def handler(request):
        posted.append(json.loads(request.content))
        assert request.method == "POST"
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok":true}'}}]})
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    assert provider._send_chat(frozen, payload, timeout=5)[0] == '{"ok":true}'
    assert posted == [expected_wire]
    audit = parameters.generation_audit(frozen, payload)
    assert audit["configured"] == {"max_output_tokens": 1234}
    assert audit["effective"] == {"max_output_tokens": 1234}
    assert "max_tokens" not in audit["effective"]


def test_openrouter_explicit_reasoning_options_map_to_nested_effort_and_requirements():
    caps = parameters.from_provider_metadata("fixture", "chat_completions", {"supported_parameters": ["reasoning", "temperature"], "reasoning": {"supported_efforts": ["none", "medium", "high"]}, "parameters": {"temperature": {"type": "number", "requires": {"reasoning_effort": ["none"]}}}}, "https://provider.test/v1/models")
    assert caps["parameters"]["reasoning_effort"]["enum"] == ["none", "medium", "high"]
    with pytest.raises(llm_transport.TransportError, match="requires"):
        parameters.validate_params({"reasoning_effort": "medium", "temperature": .5}, caps)
    selected = parameters.validate_params({"reasoning_effort": "none", "temperature": .5}, caps)
    assert parameters.wire_generation_params(selected, "chat_completions", caps) == {"reasoning": {"effort": "none"}, "temperature": .5}


def test_responses_exact_wire_and_audit_never_drop_supplied_parameters():
    caps = parameters.docs_capabilities("gpt-6.1-sol", "openai_responses")
    configured = profile(mode="openai_responses", model="gpt-6.1-sol", capabilities=caps, params={"reasoning_effort": "high", "verbosity": "low", "max_output_tokens": 1000})
    chat = provider._chat_request(configured, [], response_format=True)
    wire = llm_transport.responses_payload(chat, codex=False)
    assert wire["reasoning"] == {"effort": "high"}
    assert wire["text"] == {"format": {"type": "json_object"}, "verbosity": "low"}
    assert wire["max_output_tokens"] == 1000
    assert parameters.generation_audit(configured, chat)["effective"] == {"reasoning": {"effort": "high"}, "text": {"verbosity": "low"}, "max_output_tokens": 1000}
    with pytest.raises(llm_transport.TransportError, match="does not expose"):
        llm_transport.responses_payload({**chat, "top_k": 20}, codex=False)
    with pytest.raises(HTTPException):
        provider._chat_request(configured, [], generation_params={"temperature": .2})
    direct = llm_transport.responses_payload({"model": "any-name-no-prefix-inference", "messages": [], "temperature": 1.3, "top_p": .9}, codex=False)
    assert direct["temperature"] == 1.3 and direct["top_p"] == .9
    with pytest.raises(llm_transport.TransportError, match="Conflicting aliases"):
        llm_transport.responses_payload({"model": "fixture", "messages": [], "max_tokens": 10, "max_completion_tokens": 20}, codex=False)


@pytest.mark.parametrize("name", ["tools", "model", "base_url", "headers", "api_key", "store", "stream", "maxBlocks"])
def test_manual_capabilities_are_generation_only(name):
    with pytest.raises(llm_transport.TransportError):
        parameters.manual_capabilities("fixture", "chat_completions", {name: {"type": "string"}})


def test_reasoning_without_enum_gets_no_invented_levels_or_default():
    caps = parameters.from_provider_metadata("fixture", "chat_completions", {"supported_parameters": ["reasoning_effort"]}, "http://local/models")
    assert "enum" not in caps["parameters"]["reasoning_effort"]
    assert caps["defaults"] == {}
    manual = parameters.manual_capabilities("fixture", "chat_completions", {"reasoning_effort": {"type": "string", "enum": ["medium", "high"]}})
    assert manual["status"] == "unverified" and manual["defaults"] == {}


def test_draft_discovery_no_inference_and_new_api_default_is_explicitly_persisted(migrated_settings, monkeypatch):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    monkeypatch.setattr(provider, "_headers_for_profile", lambda _: (_ for _ in ()).throw(RuntimeError("synthetic unavailable")))
    monkeypatch.setattr(provider, "_send_chat", lambda *args, **kwargs: pytest.fail("discovery must not generate"))
    draft = {"label": "API", "vendor": "openai", "transport": "openai_responses", "base_url": llm_transport.OPENAI_BASE_URL, "model_id": "gpt-6.1-sol", "key_source": {"type": "env", "ref": "OPENAI_API_KEY"}}
    result = client.post("/api/llm/parameters", json=draft)
    assert result.status_code == 200 and result.json()["source"]["kind"] == "docs_snapshot"
    created = client.post("/api/llm/provider-profiles", json=draft)
    assert created.status_code == 201 and created.json()["generation_params"] == {"reasoning_effort": "medium"}
    explicit_empty = client.post("/api/llm/provider-profiles", json={**draft, "generation_params": {}})
    assert explicit_empty.status_code == 201 and explicit_empty.json()["generation_params"] == {}
    assert "temperature" not in json.dumps(created.json()["generation_params"])


def test_unknown_manual_config_must_probe_and_parameter_change_invalidates_conformance(migrated_settings, monkeypatch):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    body = {"label": "Compatible", "vendor": "custom", "transport": "chat_completions", "base_url": "http://provider.test/v1", "model_id": "fixture", "key_source": {"type": "none"}, "parameter_capabilities": {"temperature": {"type": "number", "minimum": 0, "maximum": 2}}, "generation_params": {"temperature": .8}}
    created = client.post("/api/llm/provider-profiles", json=body)
    assert created.status_code == 201
    identity = created.json()["id"]
    assert created.json()["conformance_level"] == "unverified"
    assert created.json()["capabilities"]["generation"]["source"]["kind"] == "manual_unverified"
    monkeypatch.setattr(provider, "_compat_probe_provider", lambda _: ("level_2_json_validated", {}, "Synthetic successful probe"))
    tested = client.post(f"/api/llm/provider-profiles/{identity}/test")
    assert tested.status_code == 200
    assert "generation" in tested.json()["profile"]["capabilities"]
    changed = client.patch(f"/api/llm/provider-profiles/{identity}", json={"generation_params": {"temperature": .9}})
    assert changed.status_code == 200 and changed.json()["conformance_level"] == "unverified"
    invalid = client.patch(f"/api/llm/provider-profiles/{identity}", json={"generation_params": {"temperature": 3}})
    assert invalid.status_code == 400


def test_codex_live_catalog_is_read_only_metadata_with_own_auth_and_exact_route(monkeypatch):
    seen = []
    monkeypatch.setattr(codex_runtime, "_credentials", lambda: {"access_token": "synthetic-token"})
    original = httpx.Client
    def handler(request):
        seen.append(request)
        assert request.method == "GET"
        assert str(request.url) == llm_transport.CODEX_BASE_URL + "/models?client_version=99.0.0"
        assert request.headers["Authorization"] == "Bearer synthetic-token"
        return httpx.Response(200, json={"models": [{"slug": "gpt-6.1-sol", "supported_reasoning_levels": [{"effort": "medium"}, {"effort": "ultra"}]}]})
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    result = provider._discover_parameters(profile(mode="codex", model="gpt-6.1-sol"))
    assert result["source"]["kind"] == "provider_live"
    assert result["parameters"]["reasoning_effort"]["enum"] == ["medium", "ultra"]
    assert result["defaults"] == {"reasoning_effort": "medium"}
    assert len(seen) == 1


def test_generic_models_http_response_stays_unknown_and_cannot_imply_sampling(migrated_settings, monkeypatch):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    original = httpx.Client
    def handler(request):
        assert request.method == "GET" and str(request.url) == "http://provider.test/v1/models"
        return httpx.Response(200, json={"data": [{"id": "fixture"}]})
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    draft = {"vendor": "custom", "transport": "chat_completions", "base_url": "http://provider.test/v1", "model_id": "fixture", "key_source": {"type": "none"}}
    result = client.post("/api/llm/parameters", json=draft)
    assert result.status_code == 200 and result.json()["status"] == "unverified"
    assert result.json()["parameters"] == {} and result.json()["defaults"] == {}
    created = client.post("/api/llm/provider-profiles", json={**draft, "label": "Unknown", "generation_params": {"temperature": 1.2}})
    assert created.status_code == 400


def test_provider_endpoint_cannot_embed_credentials_in_capability_provenance(migrated_settings):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    result = client.post("/api/llm/parameters", json={"vendor": "custom", "base_url": "https://synthetic-user:synthetic-secret@provider.test/v1", "model_id": "fixture"})
    assert result.status_code == 400 and "synthetic-secret" not in result.text
