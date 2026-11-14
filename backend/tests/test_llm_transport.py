from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import json
import stat
import time
from dataclasses import replace

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app.api.llm import codex_runtime as codex
from backend.app.api.llm import llm_transport as transport
from backend.app.api.llm import provider
from backend.app.db.models import LlmProviderProfile
from backend.app.factory import create_app


@pytest.fixture(autouse=True)
def private_auth(tmp_path, monkeypatch):
    path = tmp_path / "private-auth"
    monkeypatch.setenv("MYROLL_AUTH_DIR", str(path))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return path


def token(expiry: float, account: str = "synthetic-account") -> str:
    claims = {"exp": expiry, "https://api.openai.com/auth": {"chatgpt_account_id": account}}
    return "synthetic." + base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + ".synthetic"


def grant(*, expired: bool = False) -> dict:
    return {"access_token": token(time.time() - 5 if expired else time.time() + 3600), "refresh_token": "synthetic-refresh", "expires_at": time.time() - 5 if expired else time.time() + 3600}


def completed(text: str = '{"ok":true}') -> dict:
    return {"id": "synthetic-response", "status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}], "usage": {"input_tokens": 12, "output_tokens": 4}}


def profile(transport_name: str, **overrides) -> LlmProviderProfile:
    values = dict(id="synthetic-profile", label="Test", vendor="openai", transport=transport_name, base_url=transport.CODEX_BASE_URL if transport_name == "codex" else transport.OPENAI_BASE_URL, model_id=transport.DEFAULT_MODEL_ID, key_source_type="none" if transport_name == "codex" else "env", key_source_ref=None if transport_name == "codex" else "TEST_LLM_KEY")
    return LlmProviderProfile(**(values | overrides))


def mock_http(monkeypatch, handler):
    original = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))


def test_codex_wire_is_pure_text_no_storage_or_tools_and_requires_completed_event(monkeypatch, private_auth):
    with codex._locked() as root:
        codex._write(root, "codex.json", grant())
    seen = []
    def handler(request):
        seen.append(request)
        body = json.loads(request.content)
        assert request.url == f"{transport.CODEX_BASE_URL}/responses"
        assert body["store"] is False and body["stream"] is True
        assert body["tools"] == [] and body["tool_choice"] == "none"
        assert body["text"] == {"format": {"type": "json_object"}}
        assert body["model"] == "gpt-6.1-sol"
        assert "max_output_tokens" not in body
        assert request.headers["ChatGPT-Account-ID"] == "synthetic-account"
        return httpx.Response(200, text='data: {"type":"response.output_text.delta","delta":"ignored"}\n\ndata: ' + json.dumps({"type": "response.completed", "response": completed()}) + '\n\n')
    mock_http(monkeypatch, handler)
    text, metadata = provider._send_chat(profile("codex"), {"model": "gpt-6.1-sol", "messages": [{"role": "system", "content": "JSON only"}, {"role": "user", "content": "Synthetic request"}], "response_format": {"type": "json_object"}}, timeout=17)
    assert text == '{"ok":true}' and metadata["usage"]["output_tokens"] == 4
    assert len(seen) == 1


@pytest.mark.parametrize("body", ['data: {"type":"response.output_text.delta","delta":"partial"}\n\ndata: [DONE]\n\n', 'data: {"type":"response.incomplete"}\n\n', 'data: ' + json.dumps({"type": "response.completed", "response": completed("")}) + '\n\n'])
def test_partial_or_empty_streams_are_failures(monkeypatch, body):
    mock_http(monkeypatch, lambda request: httpx.Response(200, text=body))
    with pytest.raises(transport.TransportError) as error:
        transport.send_responses({"model": "fixture", "messages": []}, base_url=transport.CODEX_BASE_URL, headers={}, timeout=5, codex=True)
    assert error.value.code in {"provider_invalid_response", "provider_incomplete_response"}


def test_tool_output_never_runs_and_is_rejected():
    data = completed()
    data["output"] = [{"type": "function_call", "name": "terminal", "arguments": "secret command"}]
    with pytest.raises(transport.TransportError, match="No tools were run"):
        transport.completed_text(data)


@pytest.mark.parametrize("code", [302, 400, 401, 429, 500])
def test_upstream_errors_are_sanitized_and_never_redirect_or_fallback(monkeypatch, code):
    calls = []
    def handler(request):
        calls.append(str(request.url))
        return httpx.Response(code, headers={"Location": "https://evil.example/token"}, json={"error": {"message": "Bearer synthetic-secret-credential"}})
    mock_http(monkeypatch, handler)
    with pytest.raises(transport.TransportError) as error:
        transport.send_responses({"model": "fixture", "messages": []}, base_url=transport.CODEX_BASE_URL, headers={"Authorization": "Bearer synthetic"}, timeout=5, codex=True)
    assert "synthetic-secret" not in str(error.value)
    assert calls == [f"{transport.CODEX_BASE_URL}/responses"]


def test_fixed_responses_endpoints_reject_overrides_before_network(monkeypatch):
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: pytest.fail("must not connect"))
    with pytest.raises(HTTPException) as error:
        provider._send_chat(profile("codex", base_url="https://evil.example/v1"), {}, timeout=5)
    assert error.value.detail["code"] == "invalid_provider_endpoint"


def test_openai_responses_uses_explicit_env_key_and_saved_json_contract(monkeypatch):
    monkeypatch.setenv("TEST_LLM_KEY", "synthetic-env-key")
    def handler(request):
        assert request.url == f"{transport.OPENAI_BASE_URL}/responses"
        assert request.headers["Authorization"] == "Bearer synthetic-env-key"
        body = json.loads(request.content)
        assert body["stream"] is False and body["store"] is False
        assert body["max_output_tokens"] == 1000
        assert "temperature" not in body
        return httpx.Response(200, json=completed())
    mock_http(monkeypatch, handler)
    result, _ = provider._send_chat(profile("openai_responses"), {"model": "gpt-6.1-sol", "messages": [{"role": "user", "content": "fixture"}], "max_tokens": 1000}, timeout=12)
    assert json.loads(result) == {"ok": True}


def test_compatible_chat_contract_and_sanitized_error(monkeypatch):
    configured = profile("chat_completions", base_url="http://local.test/v1", vendor="custom", key_source_type="none", key_source_ref=None)
    mock_http(monkeypatch, lambda request: httpx.Response(400, json={"error": {"message": "synthetic-sensitive-upstream"}}))
    with pytest.raises(HTTPException) as error:
        provider._send_chat(configured, {"messages": []}, timeout=7)
    assert "sensitive" not in str(error.value.detail)


def test_status_is_read_only_and_missing_login_never_uses_other_apps(monkeypatch, private_auth):
    monkeypatch.setattr(codex, "_post", lambda *args, **kwargs: pytest.fail("status must not call network"))
    assert codex.auth_status()["status"] == "sign_in_required"
    assert not private_auth.exists()
    with pytest.raises(transport.TransportError) as error:
        codex.call_codex({"model": "fixture", "messages": []}, timeout=3)
    assert error.value.code == "codex_auth_required"


def test_device_login_enforces_interval_stale_attempt_and_private_atomic_store(monkeypatch, private_auth):
    clock = [1000.0]
    monkeypatch.setattr(codex.time, "time", lambda: clock[0])
    calls = []
    def post(url, *, payload, form=False):
        calls.append((url, payload))
        if url.endswith("usercode"):
            return httpx.Response(200, json={"device_auth_id": "synthetic-device-secret", "user_code": "ABCD-EFGH", "interval": 5})
        if url.endswith("deviceauth/token"):
            return httpx.Response(200, json={"authorization_code": "synthetic-code", "code_verifier": "synthetic-verifier"})
        return httpx.Response(200, json=grant())
    monkeypatch.setattr(codex, "_post", post)
    first = codex.begin_device_auth()
    assert "device_auth_id" not in first and "access_token" not in first
    assert codex.poll_device_auth(first["attempt_id"])["status"] == "pending"
    assert len(calls) == 1
    second = codex.begin_device_auth()
    with pytest.raises(transport.TransportError) as error:
        codex.poll_device_auth(first["attempt_id"])
    assert error.value.code == "codex_auth_attempt_not_found"
    clock[0] += 5
    assert codex.poll_device_auth(second["attempt_id"])["status"] == "connected"
    assert calls[-1][1]["grant_type"] == "authorization_code"
    assert codex.auth_status()["available"] is True
    assert stat.S_IMODE(private_auth.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in private_auth.iterdir())
    reply = codex.poll_device_auth(second["attempt_id"])
    assert "token" not in json.dumps(reply)


def test_failed_new_login_preserves_existing_grant_and_expiry_is_server_side(monkeypatch):
    with codex._locked() as root:
        original = grant()
        codex._write(root, "codex.json", original)
    monkeypatch.setattr(codex, "_post", lambda *args, **kwargs: httpx.Response(200, json={"user_code": "ABCD", "device_auth_id": "synthetic", "interval": 3}))
    attempt = codex.begin_device_auth()
    with codex._locked() as root:
        pending = codex._read(root, "codex-pending.json")
        pending["expires_at"] = 0
        codex._write(root, "codex-pending.json", pending)
    assert codex.poll_device_auth(attempt["attempt_id"])["status"] == "expired"
    with codex._locked() as root:
        assert codex._read(root, "codex.json") == original


def test_concurrent_refresh_rotates_once_and_all_waiters_use_latest(monkeypatch):
    with codex._locked() as root:
        codex._write(root, "codex.json", grant(expired=True))
    calls = []
    def refresh(url, *, payload, form=False):
        calls.append(payload)
        time.sleep(.03)
        return httpx.Response(200, json={**grant(), "refresh_token": "synthetic-rotated"})
    monkeypatch.setattr(codex, "_post", refresh)
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda _: codex._credentials(), range(6)))
    assert len(calls) == 1
    assert all(result["refresh_token"] == "synthetic-rotated" for result in results)
    with codex._locked() as root:
        assert codex._read(root, "codex.json")["refresh_token"] == "synthetic-rotated"


@pytest.mark.parametrize("field", ["data_dir", "asset_dir", "backup_dir", "export_dir"])
def test_auth_path_cannot_enter_exported_or_managed_directories(test_settings, monkeypatch, field):
    monkeypatch.setenv("MYROLL_AUTH_DIR", str(getattr(test_settings, field) / "oauth"))
    with pytest.raises(transport.TransportError) as error:
        codex.auth_dir(test_settings)
    assert error.value.code == "codex_auth_storage_unsafe"


def test_options_and_profile_transport_contract(migrated_settings, monkeypatch):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    options = client.get("/api/llm/options").json()
    assert [choice["id"] for choice in options["choices"]] == ["openai_api", "codex", "openai_compatible"]
    assert options["choices"][1]["status"] == "sign_in_required"
    body = {"label": "Subscription", "vendor": "openai", "transport": "codex", "base_url": transport.CODEX_BASE_URL, "model_id": "gpt-6.1-sol", "key_source": {"type": "none"}}
    response = client.post("/api/llm/provider-profiles", json=body)
    assert response.status_code == 201 and response.json()["transport"] == "codex"
    profile_id = response.json()["id"]
    assert client.patch(f"/api/llm/provider-profiles/{profile_id}", json={"base_url": "https://evil.example"}).status_code == 400
    assert client.patch(f"/api/llm/provider-profiles/{profile_id}", json={"key_source": {"type": "env", "ref": "OPENAI_API_KEY"}}).status_code == 400
    assert client.post("/api/llm/provider-profiles", json={**body, "transport": "unknown"}).status_code == 400
    assert client.post("/api/llm/codex/device-auth/not-current/poll").status_code == 404


def test_real_app_settings_protect_background_auth_paths(test_settings, tmp_path, monkeypatch):
    actual = replace(test_settings, asset_dir=tmp_path / "actual-assets")
    create_app(actual)
    monkeypatch.setenv("MYROLL_AUTH_DIR", str(actual.asset_dir / "private-auth"))
    with pytest.raises(transport.TransportError) as error:
        codex._credentials()
    assert error.value.code == "codex_auth_storage_unsafe"
    assert not actual.asset_dir.exists()


def test_refresh_cannot_silently_switch_accounts(monkeypatch):
    original = grant(expired=True)
    with codex._locked() as root:
        codex._write(root, "codex.json", original)
    other = {**grant(), "access_token": token(time.time() + 3600, "another-synthetic-account")}
    monkeypatch.setattr(codex, "_post", lambda *args, **kwargs: httpx.Response(200, json=other))
    with pytest.raises(transport.TransportError) as error:
        codex._credentials()
    assert error.value.code == "codex_auth_account_changed"
    with codex._locked() as root:
        assert codex._read(root, "codex.json") == original


def test_probe_cannot_mark_conformance_on_concurrently_changed_profile(migrated_settings, monkeypatch):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    created = client.post("/api/llm/provider-profiles", json={"label": "Before", "vendor": "custom", "base_url": "http://local.test/v1", "model_id": "model-a", "key_source": {"type": "none"}}).json()
    def probe(value):
        changed = client.patch(f"/api/llm/provider-profiles/{created['id']}", json={"model_id": "model-b"})
        assert changed.status_code == 200
        assert changed.json()["updated_at"] != created["updated_at"]
        return "level_2_json_validated", {}, "Synthetic probe"
    monkeypatch.setattr(provider, "_compat_probe_provider", probe)
    result = client.post(f"/api/llm/provider-profiles/{created['id']}/test")
    assert result.status_code == 409
    saved = client.get("/api/llm/provider-profiles").json()["profiles"][0]
    assert saved["model_id"] == "model-b" and saved["conformance_level"] == "unverified"
