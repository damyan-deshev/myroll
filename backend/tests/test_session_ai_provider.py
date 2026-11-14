from __future__ import annotations

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session as DbSession

from backend.app.api import routes_llm
from backend.app.api.errors import api_error
from backend.app.api.llm import session_prep
from backend.app.api.llm.llm_transport import OPENAI_BASE_URL, responses_payload
from backend.app.api.llm.provider_parameters import docs_capabilities
from backend.app.db.migrate import alembic_config, upgrade_head
from backend.app.db.engine import get_engine
from backend.app.factory import create_app
from backend.app.session_ai import session_provider
from backend.app.storage_export import create_export_archive, restore_export_archive


def _client(settings):
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8000")


def _campaign_session(client):
    campaign = client.post("/api/campaigns", json={"name": "Session AI"}).json()
    session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Chosen model"}).json()
    return campaign["id"], session["id"]


def _provider(client, monkeypatch, *, model="original-model", tested=True):
    result = client.post("/api/llm/provider-profiles", json={
        "label": "Original provider", "vendor": "custom", "model_id": model,
        "base_url": "http://127.0.0.1:9999/v1", "key_source": {"type": "env", "ref": "SESSION_AI_TEST_KEY"},
    })
    assert result.status_code == 201
    profile = result.json()
    if tested:
        monkeypatch.setattr(routes_llm, "_probe_provider", lambda _profile: ("level_2_json_validated", {}, "Mock validated JSON"))
        assert client.post(f"/api/llm/provider-profiles/{profile['id']}/test").status_code == 200
    return profile["id"]


def _session(client, campaign_id, session_id):
    return next(item for item in client.get(f"/api/campaigns/{campaign_id}/sessions").json() if item["id"] == session_id)


def _context(client, campaign, session, task="session.build_recap"):
    payload = {"session_id": session, "task_kind": task, "gm_instruction": "Use only the saved session record and the GM's reviewed instructions."}
    if task == "session.player_safe_recap":
        payload["visibility_mode"] = "public_safe"
    result = client.post(f"/api/campaigns/{campaign}/llm/context-preview", json=payload)
    assert result.status_code == 201, result.text
    package = result.json()
    reviewed = client.post(f"/api/llm/context-packages/{package['id']}/review")
    assert reviewed.status_code == 200
    return package["id"]


def test_session_provider_requires_successful_probe_and_does_not_lock_failed_choice(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    provider = _provider(client, monkeypatch, tested=False)
    endpoint = f"/api/sessions/{session}/ai-provider"
    rejected = client.post(endpoint, json={"provider_profile_id": provider})
    assert rejected.status_code == 412
    assert _session(client, campaign, session)["ai_provider"] is None
    monkeypatch.setattr(routes_llm, "_probe_provider", lambda _profile: ("level_2_json_validated", {}, "Mock JSON valid"))
    assert client.post(f"/api/llm/provider-profiles/{provider}/test").status_code == 200
    chosen = client.post(endpoint, json={"provider_profile_id": provider})
    assert chosen.status_code == 200
    assert chosen.json()["ai_provider"]["conformance_level"] == "level_2_json_validated"


def test_session_provider_is_idempotent_secret_free_and_immutable_after_profile_edits(migrated_settings, monkeypatch):
    monkeypatch.setenv("SESSION_AI_TEST_KEY", "secret-value-never-stored")
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    first = _provider(client, monkeypatch)
    other = _provider(client, monkeypatch, model="other-model")
    endpoint = f"/api/sessions/{session}/ai-provider"
    before = _session(client, campaign, session)
    selected = client.post(endpoint, json={"provider_profile_id": first})
    assert selected.status_code == 200
    snapshot = selected.json()["ai_provider"]
    assert snapshot["model_id"] == "original-model"
    assert snapshot["transport"] == "chat_completions"
    assert snapshot["key_source"] == {"type": "env", "ref": "SESSION_AI_TEST_KEY"}
    assert "secret-value-never-stored" not in selected.text
    assert selected.json()["updated_at"] == before["updated_at"]  # Selection does not stale a narrative context.
    edited = client.patch(f"/api/llm/provider-profiles/{first}", json={
        "model_id": "edited-model", "base_url": "http://127.0.0.1:9998/v1", "key_source": {"type": "none"}
    })
    assert edited.status_code == 200
    again = client.post(endpoint, json={"provider_profile_id": first})
    assert again.status_code == 200 and again.json()["ai_provider"] == snapshot
    rejected = client.post(endpoint, json={"provider_profile_id": other})
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "session_ai_provider_locked"
    assert _session(_client(migrated_settings), campaign, session)["ai_provider"] == snapshot
    # Journal edits cannot provide a back door for changing the selected identity.
    assert client.patch(f"/api/sessions/{session}", json={"ai_provider": {"provider_profile_id": other}}).status_code == 422


def test_concurrent_session_choices_cannot_overwrite_each_other(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    first = _provider(client, monkeypatch)
    second = _provider(client, monkeypatch, model="second-model")
    gate = Barrier(2)

    def choose(profile):
        gate.wait(timeout=5)
        return profile, _client(migrated_settings).post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": profile})

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(choose, [first, second]))
    assert sorted(result.status_code for _, result in responses) == [200, 409]
    winner = next(profile for profile, result in responses if result.status_code == 200)
    assert _session(client, campaign, session)["ai_provider"]["provider_profile_id"] == winner


def test_binding_rejects_profile_edited_after_ui_review(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    provider = _provider(client, monkeypatch)
    reviewed = next(row for row in client.get("/api/llm/provider-profiles").json()["profiles"] if row["id"] == provider)
    changed = client.patch(f"/api/llm/provider-profiles/{provider}", json={"label": "Renamed after review"})
    assert changed.status_code == 200
    rejected = client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": provider, "expected_profile_updated_at": reviewed["updated_at"]})
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "llm_provider_changed"
    assert _session(client, campaign, session)["ai_provider"] is None
    accepted = client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": provider, "expected_profile_updated_at": changed.json()["updated_at"]})
    assert accepted.status_code == 200
    # Once bound, later edits do not alter the idempotent answer.
    assert client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": provider, "expected_profile_updated_at": reviewed["updated_at"]}).json()["ai_provider"] == accepted.json()["ai_provider"]


@pytest.mark.parametrize("task,endpoint", [
    ("session.build_recap", "session-recap"),
    ("session.player_safe_recap", "player-safe-recap"),
    ("scene.branch_directions", "branch-directions"),
])
def test_every_session_generation_uses_pinned_model_and_rejects_another_profile(migrated_settings, monkeypatch, task, endpoint):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    provider = _provider(client, monkeypatch)
    other = _provider(client, monkeypatch, model="other")
    assert client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": provider}).status_code == 200
    assert client.patch(f"/api/llm/provider-profiles/{provider}", json={"model_id": "must-not-send", "base_url": "http://127.0.0.1:9998/v1"}).status_code == 200
    context = _context(client, campaign, session, task)
    sent = []

    def fake_send(profile, payload, **_kwargs):
        sent.append((profile, payload))
        raise api_error(503, "mock_transport_stopped", "No real provider call")

    monkeypatch.setattr(routes_llm, "_send_chat", fake_send)
    request = {"provider_profile_id": provider, "context_package_id": context}
    if endpoint != "branch-directions":
        request["session_id"] = session
    response = client.post(f"/api/campaigns/{campaign}/llm/{endpoint}/build", json=request)
    assert response.status_code == 503, response.text
    assert len(sent) == 1
    profile, payload = sent[0]
    assert profile.model_id == payload["model"] == "original-model"
    assert profile.base_url == "http://127.0.0.1:9999/v1"
    assert profile.key_source_ref == "SESSION_AI_TEST_KEY"
    assert profile.conformance_level == "level_2_json_validated"
    request["provider_profile_id"] = other
    denied = client.post(f"/api/campaigns/{campaign}/llm/{endpoint}/build", json=request)
    assert denied.status_code == 409
    assert denied.json()["error"]["code"] == "session_ai_provider_locked"
    assert len(sent) == 1


def test_legacy_first_generation_binds_once_and_failed_preflight_rolls_back_choice(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    provider = _provider(client, monkeypatch)
    request = {"provider_profile_id": provider, "context_package_id": str(uuid4()), "session_id": session}
    rejected = client.post(f"/api/campaigns/{campaign}/llm/session-recap/build", json=request)
    assert rejected.status_code == 404
    assert _session(client, campaign, session)["ai_provider"] is None
    context = _context(client, campaign, session)
    request["context_package_id"] = context
    monkeypatch.setattr(routes_llm, "_send_chat", lambda *_args, **_kwargs: (
        json.dumps({"privateRecap": {"title": "Saved events", "bodyMarkdown": "The group returned to the gate."}, "memoryCandidateDrafts": [], "continuityWarnings": [], "unresolvedThreads": []}), {}
    ))
    generated = client.post(f"/api/campaigns/{campaign}/llm/session-recap/build", json=request)
    assert generated.status_code == 200, generated.text
    assert _session(client, campaign, session)["ai_provider"]["provider_profile_id"] == provider


def test_session_generation_cannot_bind_a_foreign_campaign_session(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    other_campaign, _other_session = _campaign_session(client)
    provider = _provider(client, monkeypatch)
    context = _context(client, campaign, session)
    rejected = client.post(f"/api/campaigns/{other_campaign}/llm/session-recap/build", json={"session_id": session, "context_package_id": context, "provider_profile_id": provider})
    assert rejected.status_code == 400
    assert _session(client, campaign, session)["ai_provider"] is None


def test_session_prep_generation_enforces_session_binding_before_dispatch(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    first = _provider(client, monkeypatch)
    other = _provider(client, monkeypatch, model="other")
    assert client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": first}).status_code == 200
    monkeypatch.setattr(session_prep, "_require_merged_packet_for_session_prep", lambda *_args: SimpleNamespace(campaign_id=campaign, session_id=session, scene_id=None))
    sent = []
    monkeypatch.setattr(routes_llm, "_send_chat", lambda *_args, **_kwargs: sent.append(True))
    rejected = client.post(f"/api/campaigns/{campaign}/prep-merged-context-packets/{uuid4()}/session-prep-drafts/generate", json={"provider_profile_id": other, "confirm_provider_send": True})
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "session_ai_provider_locked"
    assert sent == []


def test_binding_survives_export_restore_without_storing_credentials(migrated_settings, monkeypatch, tmp_path):
    monkeypatch.setenv("SESSION_AI_TEST_KEY", "credential-never-in-the-snapshot")
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    provider = _provider(client, monkeypatch)
    selected = client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": provider}).json()["ai_provider"]
    artifact = create_export_archive(migrated_settings)
    target = restore_export_archive(artifact.path, tmp_path / "restored")
    with sqlite3.connect(target / "myroll.dev.sqlite3") as db:
        raw = db.execute("SELECT ai_provider_json FROM sessions WHERE id=?", (session,)).fetchone()[0]
        assert json.loads(raw) == selected
        assert "credential-never-in-the-snapshot" not in raw
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_session_parameters_and_capabilities_remain_pinned_and_roundtrip_export(migrated_settings, monkeypatch, tmp_path):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    provider = _provider(client, monkeypatch)
    original_params = {"reasoning_effort": "medium"}
    original_caps = {"jsonMode": True, "generation": {"source": "synthetic_verified", "parameters": {"reasoning_effort": {"enum": ["low", "medium", "high"]}}}}
    # Configure a trusted synthetic row directly to isolate snapshot persistence
    # from provider discovery and wire-validation tests owned by the transport.
    with sqlite3.connect(migrated_settings.db_path) as db:
        db.execute("UPDATE llm_provider_profiles SET generation_params_json=?, capabilities_json=? WHERE id=?", (json.dumps(original_params), json.dumps(original_caps), provider))
    bound_response = client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": provider})
    assert bound_response.status_code == 200
    bound = bound_response.json()["ai_provider"]
    assert bound["generation_params"] == original_params
    assert bound["capabilities"] == original_caps
    with sqlite3.connect(migrated_settings.db_path) as db:
        db.execute("UPDATE llm_provider_profiles SET generation_params_json=?, capabilities_json=? WHERE id=?", ('{"reasoning_effort":"high"}', '{"generation":{"source":"later"}}', provider))
    with DbSession(get_engine(migrated_settings)) as db:
        pinned = session_provider(db, provider, campaign_id=campaign, session_id=session)
        assert json.loads(pinned.generation_params_json) == original_params
        assert json.loads(pinned.capabilities_json) == original_caps
    assert _session(client, campaign, session)["ai_provider"] == bound
    artifact = create_export_archive(migrated_settings)
    target = restore_export_archive(artifact.path, tmp_path / "restored-parameters")
    with sqlite3.connect(target / "myroll.dev.sqlite3") as db:
        restored = json.loads(db.execute("SELECT ai_provider_json FROM sessions WHERE id=?", (session,)).fetchone()[0])
        assert restored == bound


def test_parameter_migration_keeps_old_profiles_and_snapshot_bytes_unset(test_settings):
    command.upgrade(alembic_config(test_settings), "20261114_0033")
    snapshot = json.dumps({
        "provider_profile_id": "p", "label": "Pinned", "vendor": "custom", "base_url": "http://local.test/v1", "model_id": "legacy-model",
        "transport": "chat_completions", "key_source": {"type": "none", "ref": None}, "conformance_level": "level_2_json_validated",
        "capabilities": {"jsonMode": True}, "bound_at": "2026-11-14T12:00:00Z",
    })
    with sqlite3.connect(test_settings.db_path) as db:
        db.execute("INSERT INTO campaigns (id,name,created_at,updated_at) VALUES ('c','Campaign','before','before')")
        db.execute("INSERT INTO sessions (id,campaign_id,title,ai_provider_json,created_at,updated_at) VALUES ('s','c','Session',?,'before','before')", (snapshot,))
        db.execute("INSERT INTO llm_provider_profiles (id,label,vendor,base_url,model_id,key_source_type,conformance_level,capabilities_json,created_at,updated_at) VALUES ('p','Profile','custom','http://localhost/v1','legacy-model','none','level_2_json_validated','{}','before','before')")
    upgrade_head(test_settings)
    with sqlite3.connect(test_settings.db_path) as db:
        assert db.execute("SELECT generation_params_json FROM llm_provider_profiles WHERE id='p'").fetchone() == ("{}",)
        assert db.execute("SELECT ai_provider_json FROM sessions WHERE id='s'").fetchone() == (snapshot,)
    with DbSession(get_engine(test_settings)) as db:
        pinned = session_provider(db, "p", campaign_id="c", session_id="s")
        assert json.loads(pinned.generation_params_json) == {}
        payload = routes_llm._chat_request(pinned, [{"role": "user", "content": "Synthetic legacy request"}])
        assert "temperature" not in payload
        assert "reasoning_effort" not in payload and "reasoning" not in payload


def test_session_recap_audits_actual_wire_parameters_from_the_pinned_snapshot(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    provider = _provider(client, monkeypatch)
    capabilities = {"jsonMode": True, "generation": docs_capabilities("gpt-6.1-sol", "openai_responses")}
    with sqlite3.connect(migrated_settings.db_path) as db:
        db.execute("UPDATE llm_provider_profiles SET vendor='openai', transport='openai_responses', base_url=?, model_id='gpt-6.1-sol', generation_params_json=?, capabilities_json=? WHERE id=?", (OPENAI_BASE_URL, '{"reasoning_effort":"medium"}', json.dumps(capabilities), provider))
    assert client.post(f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": provider}).status_code == 200
    with sqlite3.connect(migrated_settings.db_path) as db:
        db.execute("UPDATE llm_provider_profiles SET generation_params_json=? WHERE id=?", ('{"reasoning_effort":"high"}', provider))
    context = _context(client, campaign, session)
    wire_payloads = []

    def fake_send(profile, payload, **_kwargs):
        wire = responses_payload(payload, codex=False)
        wire_payloads.append(wire)
        assert wire["reasoning"] == {"effort": "medium"}
        assert "temperature" not in wire
        assert "top_p" not in wire
        return json.dumps({"privateRecap": {"title": "Recap", "bodyMarkdown": "The party returned."}, "memoryCandidateDrafts": [], "continuityWarnings": [], "unresolvedThreads": []}), {}

    monkeypatch.setattr(routes_llm, "_send_chat", fake_send)
    generated = client.post(f"/api/campaigns/{campaign}/llm/session-recap/build", json={"provider_profile_id": provider, "session_id": session, "context_package_id": context})
    assert generated.status_code == 200, generated.text
    assert len(wire_payloads) == 1
    audit = generated.json()["run"]["request_metadata"]["generation"]
    assert audit["configured"] == {"reasoning_effort": "medium"}
    assert audit["effective"] == {"reasoning": {"effort": "medium"}}
    assert audit["transport"] == "openai_responses"
    assert audit["model_id"] == "gpt-6.1-sol"


def test_additive_ai_migration_preserves_provider_run_lineage(test_settings):
    command.upgrade(alembic_config(test_settings), "20261114_0032")
    with sqlite3.connect(test_settings.db_path) as db:
        db.execute("INSERT INTO campaigns (id,name,created_at,updated_at) VALUES ('c','Campaign','before','before')")
        db.execute("INSERT INTO sessions (id,campaign_id,title,created_at,updated_at) VALUES ('s','c','Session','before','before')")
        db.execute("INSERT INTO llm_provider_profiles (id,label,vendor,base_url,model_id,key_source_type,conformance_level,capabilities_json,created_at,updated_at) VALUES ('p','Profile','custom','http://localhost/v1','old-model','none','level_2_json_validated','{}','before','before')")
        db.execute("INSERT INTO llm_runs (id,campaign_id,session_id,provider_profile_id,task_kind,status,repair_attempted,request_metadata_json,created_at,updated_at) VALUES ('r','c','s','p','session.build_recap','succeeded',0,'{}','before','before')")
    upgrade_head(test_settings)
    with sqlite3.connect(test_settings.db_path) as db:
        assert db.execute("SELECT provider_profile_id, session_id FROM llm_runs WHERE id='r'").fetchone() == ("p", "s")
        assert db.execute("SELECT model_id,transport FROM llm_provider_profiles WHERE id='p'").fetchone() == ("old-model", "chat_completions")
        assert db.execute("SELECT ai_provider_json FROM sessions WHERE id='s'").fetchone() == (None,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
