from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
import tarfile
import uuid
from pathlib import Path

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from backend.app.db.engine import get_engine
from backend.app.db.models import AdventureDependencyCard, AdventureDependencyGenerationScope, AdventureSpineArtifact, CampaignMemoryEntry, Entity, LlmProviderProfile, Note, PlanningMarker, SessionRecap
from backend.app.factory import create_app
from backend.app.api.routes_llm import _assert_no_adventure_refs
from backend.app.storage_export import DB_ARCHIVE_PATH, EXPORT_MANIFEST
from backend.app.time import utc_now_z


def _client(settings) -> TestClient:  # noqa: ANN001
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8000")


def _campaign_session(client: TestClient) -> tuple[str, str]:
    campaign = client.post("/api/campaigns", json={"name": "Scribe Campaign"}).json()
    session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Opening"}).json()
    return campaign["id"], session["id"]


def _id() -> str:
    return str(uuid.uuid4())


def test_provider_context_guard_rejects_adventure_progress_refs():
    forbidden_kinds = [
        "adventure_progress_overlay",
        "adventure_progress_event",
        "adventure_progress_pin",
        "adventure_progress_eligibility",
        "adventure_dependency_jit_selection",
        "prep_context_packet",
        "prep_context_packet_item",
        "prep_context_packet_diagnostic",
        "prep_draft_packet",
        "prep_draft_block",
        "saved_prep_block",
        "prep_merged_context_packet",
        "prep_merged_context_packet_item",
        "prep_merged_context_diagnostic",
        "session_prep_draft_packet",
        "session_prep_draft_block",
        "saved_session_prep_block",
    ]
    for kind in forbidden_kinds:
        try:
            _assert_no_adventure_refs([{"kind": kind, "id": "private-ref"}])
        except HTTPException as exc:
            assert exc.status_code == 400
            assert exc.detail["code"] == "adventure_source_not_allowed_in_provider_context"
        else:
            raise AssertionError(f"{kind} was accepted into provider context")


def test_json_parser_repairs_unescaped_inner_quotes():
    from backend.app.api.routes_llm import _parse_json_object

    parsed = _parse_json_object(
        '{'
        '"privateRecap": {'
        '"title": "Черния фар",'
        '"bodyMarkdown": "Лаврена закотвя „Сребърната чайка" до фара и вижда «Нарвал»."'
        '},'
        '"memoryCandidateDrafts": [],'
        '"continuityWarnings": [],'
        '"unresolvedThreads": []'
        '}'
    )

    assert parsed["privateRecap"]["bodyMarkdown"] == 'Лаврена закотвя "Сребърната чайка" до фара и вижда "Нарвал".'


def test_json_parser_repairs_inner_quote_before_prose_comma():
    from backend.app.api.routes_llm import _parse_json_object

    parsed = _parse_json_object(
        '{'
        '"privateRecap": {'
        '"title": "Огледален лазарет",'
        '"bodyMarkdown": "Масата следва вариант 2, "Зеркалната паразитация", докато Раиса пази пакта."'
        '},'
        '"memoryCandidateDrafts": [],'
        '"continuityWarnings": [],'
        '"unresolvedThreads": []'
        '}'
    )

    assert (
        parsed["privateRecap"]["bodyMarkdown"]
        == 'Масата следва вариант 2, "Зеркалната паразитация", докато Раиса пази пакта.'
    )


def test_json_parser_preserves_structural_quote_before_object_comma():
    from backend.app.api.routes_llm import _parse_json_object

    parsed = _parse_json_object(
        '{'
        '"privateRecap": {"title": "Огледален лазарет", "bodyMarkdown": "Борил диша."},'
        '"memoryCandidateDrafts": [{"title": "Пакт", "body": "Раиса пази пакта."}],'
        '"continuityWarnings": [],'
        '"unresolvedThreads": []'
        '}'
    )

    assert parsed["privateRecap"]["title"] == "Огледален лазарет"
    assert parsed["memoryCandidateDrafts"][0]["title"] == "Пакт"


def test_json_parser_preserves_escaped_inner_quotes():
    from backend.app.api.routes_llm import _parse_json_object

    parsed = _parse_json_object(
        '{'
        '"privateRecap": {'
        '"title": "Quoted speech",'
        '"bodyMarkdown": "Mira said \\"hold the gate\\" before dawn."'
        '},'
        '"memoryCandidateDrafts": [],'
        '"continuityWarnings": [],'
        '"unresolvedThreads": []'
        '}'
    )

    assert parsed["privateRecap"]["bodyMarkdown"] == 'Mira said "hold the gate" before dawn.'


def test_json_parser_repairs_nested_array_string_quotes_without_collapsing_array_delimiters():
    from backend.app.api.routes_llm import _parse_json_object

    parsed = _parse_json_object(
        '{'
        '"privateRecap": {"title": "Relics", "bodyMarkdown": "The list survived."},'
        '"memoryCandidateDrafts": [],'
        '"continuityWarnings": ["The party named the relic "Ash-Key", but did not claim it.", "Second warning"],'
        '"unresolvedThreads": []'
        '}'
    )

    assert parsed["continuityWarnings"] == ['The party named the relic "Ash-Key", but did not claim it.', "Second warning"]


def test_json_parser_repairs_inner_quote_before_prose_colon_but_not_key_colon():
    from backend.app.api.routes_llm import _parse_json_object

    parsed = _parse_json_object(
        '{'
        '"privateRecap": {'
        '"title": "Cipher",'
        '"bodyMarkdown": "The inscription reads "Open": only the left seal responds."'
        '},'
        '"memoryCandidateDrafts": [{"title": "Seal", "body": "Only the left seal responds."}],'
        '"continuityWarnings": [],'
        '"unresolvedThreads": []'
        '}'
    )

    assert parsed["privateRecap"]["bodyMarkdown"] == 'The inscription reads "Open": only the left seal responds.'
    assert parsed["memoryCandidateDrafts"][0]["title"] == "Seal"


def test_json_parser_rejects_unrecoverable_malformed_pairs():
    import pytest

    from backend.app.api.routes_llm import _parse_json_object

    with pytest.raises(json.JSONDecodeError):
        _parse_json_object(
            '{'
            '"privateRecap": {"title": "Broken", "bodyMarkdown": "Still broken"},'
            '"memoryCandidateDrafts": [{"title": "Missing body",}],'
            '"continuityWarnings": [],'
            '"unresolvedThreads": []'
            '}'
        )


def test_provider_probe_retains_raw_payloads_in_debug(monkeypatch):
    from backend.app.api import routes_llm

    class FakeModelsResponse:
        status_code = 200

    class FakeHttpClient:
        def __init__(self, *, timeout: float) -> None:
            self.timeout = timeout

        def __enter__(self):  # noqa: ANN204
            return self

        def __exit__(self, exc_type, exc, traceback) -> None:  # noqa: ANN001
            return None

        def get(self, url: str, *, headers: dict[str, str]) -> FakeModelsResponse:
            assert url == "http://provider.test/v1/models"
            assert headers == {}
            return FakeModelsResponse()

    def fake_send_chat(profile: LlmProviderProfile, payload: dict[str, object], *, timeout: float):  # noqa: ANN001
        assert profile.model_id == "fixture-model"
        if "response_format" in payload:
            return '{"ok": false, "mode": "wrong"}', {"usage": {"prompt_tokens": 1}}
        raise routes_llm.api_error(504, "provider_timeout", "Provider request timed out")

    now = utc_now_z()
    profile = LlmProviderProfile(
        id=_id(),
        label="Probe",
        vendor="custom",
        base_url="http://provider.test/v1",
        model_id="fixture-model",
        key_source_type="none",
        created_at=now,
        updated_at=now,
    )
    monkeypatch.setenv("MYROLL_LLM_PAYLOAD_RETENTION", "debug")
    monkeypatch.setattr(routes_llm.httpx, "Client", FakeHttpClient)
    monkeypatch.setattr(routes_llm, "_send_chat", fake_send_chat)

    level, metadata, _message = routes_llm._probe_provider(profile)

    assert level == "level_0_text_only"
    probe_payloads = metadata["probePayloads"]
    assert probe_payloads["json_probe"]["request"]["response_format"] == {"type": "json_object"}
    assert probe_payloads["json_probe"]["responseText"] == '{"ok": false, "mode": "wrong"}'
    assert probe_payloads["text_json_probe"]["request"]["model"] == "fixture-model"
    assert probe_payloads["text_json_probe"]["error"]["code"] == "provider_timeout"


def test_live_capture_orders_and_correction_projection(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)

    first = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Aureon offered the party a sealed coin."},
    )
    second = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Mira refused the gift."},
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["order_index"] == 0
    assert second.json()["order_index"] == 1
    assert first.json()["public_safe"] is False

    correction = client.post(
        f"/api/scribe/transcript-events/{second.json()['id']}/correct",
        json={"body": "Mira accepted the gift, but marked the ribbon."},
    )
    assert correction.status_code == 201
    assert correction.json()["corrects_event_id"] == second.json()["id"]

    response = client.get(f"/api/campaigns/{campaign_id}/scribe/transcript-events?session_id={session_id}")
    assert response.status_code == 200
    body = response.json()
    assert len(body["events"]) == 3
    assert [event["body"] for event in body["projection"]] == [
        "Aureon offered the party a sealed coin.",
        "Mira accepted the gift, but marked the ribbon.",
    ]


def test_recap_memory_recall_and_export_redaction(migrated_settings, monkeypatch):
    from backend.app.api import routes_llm

    monkeypatch.setenv("MYROLL_LLM_API_KEY", "sk-secret-test-value")
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Aureon the goldsmith revealed a sealed coin from Chult."},
    )
    evidence_source: dict[str, str] = {}

    def fake_probe(profile):  # noqa: ANN001
        return "level_2_json_validated", {"json_probe": "ok"}, "Provider returned valid JSON."

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001
        content = "\n".join(message["content"] for message in payload["messages"])
        if "Repair malformed JSON" in content:
            raise AssertionError("repair should not be needed for valid fixture JSON")
        return (
            json.dumps(
                {
                    "privateRecap": {
                        "title": "Aureon's Coin",
                        "bodyMarkdown": "Aureon the goldsmith revealed a sealed coin from Chult.",
                    },
                    "memoryCandidateDrafts": [
                        {
                            "title": "Aureon revealed a coin",
                            "body": "Aureon the goldsmith revealed a sealed coin from Chult.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": evidence_source["id"],
                                    "quote": "Aureon the goldsmith revealed a sealed coin from Chult.",
                                }
                            ],
                        },
                        {
                            "title": "Weak guess",
                            "body": "The coin may be cursed.",
                            "claimStrength": "weak_inference",
                            "evidenceRefs": [],
                        },
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": ["What is the sealed coin?"],
                }
            ),
            {"usage": {"prompt_tokens": 100, "completion_tokens": 80}},
        )

    monkeypatch.setattr(routes_llm, "_probe_provider", fake_probe)
    monkeypatch.setattr(routes_llm, "_send_chat", fake_send_chat)

    provider = client.post(
        "/api/llm/provider-profiles",
        json={
            "label": "Fixture provider",
            "vendor": "custom",
            "base_url": "http://127.0.0.1:9999/v1",
            "model_id": "fixture-model",
            "key_source": {"type": "env", "ref": "MYROLL_LLM_API_KEY"},
        },
    )
    assert provider.status_code == 201
    provider_id = provider.json()["id"]
    assert "sk-secret-test-value" not in json.dumps(provider.json())

    probe = client.post(f"/api/llm/provider-profiles/{provider_id}/test")
    assert probe.status_code == 200
    assert probe.json()["conformance_level"] == "level_2_json_validated"

    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Focus on objects."},
    )
    assert preview.status_code == 201
    preview_body = preview.json()
    assert preview_body["review_status"] == "unreviewed"
    assert preview_body["source_refs"]
    assert "Aureon" in preview_body["rendered_prompt"]
    evidence_source["id"] = preview_body["source_refs"][0]["id"]

    reviewed = client.post(f"/api/llm/context-packages/{preview_body['id']}/review")
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "reviewed"

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview_body["id"]},
    )
    assert recap.status_code == 200
    recap_body = recap.json()
    assert recap_body["run"]["status"] == "succeeded"
    assert len(recap_body["candidates"]) == 1
    assert len(recap_body["rejected_drafts"]) == 1

    saved = client.post(
        f"/api/campaigns/{campaign_id}/scribe/session-recaps",
        json={
            "session_id": session_id,
            "title": recap_body["bundle"]["privateRecap"]["title"],
            "body_markdown": recap_body["bundle"]["privateRecap"]["bodyMarkdown"],
            "source_llm_run_id": recap_body["run"]["id"],
            "evidence_refs": preview_body["source_refs"],
        },
    )
    assert saved.status_code == 201

    candidate_id = recap_body["candidates"][0]["id"]
    accepted = client.post(f"/api/scribe/memory-candidates/{candidate_id}/accept")
    accepted_again = client.post(f"/api/scribe/memory-candidates/{candidate_id}/accept")
    assert accepted.status_code == 200
    assert accepted_again.status_code == 200
    assert accepted.json()["id"] == accepted_again.json()["id"]

    recall = client.post(f"/api/campaigns/{campaign_id}/scribe/recall", json={"query": "goldsmith"})
    assert recall.status_code == 200
    assert recall.json()["hits"][0]["source_kind"] == "campaign_memory_entry"

    export = client.post("/api/storage/export")
    assert export.status_code == 200
    archive_path = migrated_settings.export_dir / export.json()["archive_name"]
    with tarfile.open(archive_path, "r:gz") as archive:
        manifest = json.loads(archive.extractfile(EXPORT_MANIFEST).read().decode("utf-8"))  # type: ignore[union-attr]
        db_bytes = archive.extractfile(DB_ARCHIVE_PATH).read()  # type: ignore[union-attr]
    assert manifest["llm_payloads_included"] is False

    snapshot = migrated_settings.export_dir / "snapshot.sqlite3"
    snapshot.write_bytes(db_bytes)
    connection = sqlite3.connect(snapshot)
    try:
        assert connection.execute("SELECT request_json, response_text, normalized_output_json FROM llm_runs").fetchone() == (
            None,
            None,
            None,
        )
        assert connection.execute("SELECT rendered_prompt, source_refs_json FROM llm_context_packages").fetchone() == (
            "[redacted for export]",
            "[]",
        )
        assert connection.execute("SELECT last_probe_result_json FROM llm_provider_profiles").fetchone() == (None,)
    finally:
        connection.close()


def test_scribe_corpus_recall_modes_and_policy_boundaries(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    now = utc_now_z()
    factory = sessionmaker(bind=get_engine(migrated_settings), autoflush=False, expire_on_commit=False)
    with factory() as db, db.begin():
        db.add(
            CampaignMemoryEntry(
                id=_id(),
                campaign_id=campaign_id,
                session_id=session_id,
                title="Aureon canon memory",
                body="Aureon keeps the amber ledger as accepted canon.",
                evidence_refs_json="[]",
                tags_json="[]",
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            SessionRecap(
                id=_id(),
                campaign_id=campaign_id,
                session_id=session_id,
                title="Reviewed pearl recap",
                body_markdown="ReviewedPearlOnly belongs to the reviewed recap, not atomic canon.",
                evidence_refs_json="[]",
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            Note(
                id=_id(),
                campaign_id=campaign_id,
                source_id=None,
                session_id=session_id,
                scene_id=None,
                asset_id=None,
                title="Private prep",
                private_body="PrivatePrepHydra should stay out of normal recall.",
                tags_json="[]",
                source_label=None,
                recall_status="private_prep",
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            Note(
                id=_id(),
                campaign_id=campaign_id,
                source_id=None,
                session_id=session_id,
                scene_id=None,
                asset_id=None,
                title="Scoped evidence",
                private_body="ScopedCompassNote is deliberately eligible as played evidence.",
                tags_json="[]",
                source_label=None,
                recall_status="scoped_recall_eligible",
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            PlanningMarker(
                id=_id(),
                campaign_id=campaign_id,
                session_id=session_id,
                scene_id=None,
                source_proposal_option_id=None,
                scope_kind="session",
                status="active",
                title="Future serpent direction",
                marker_text="PlanningSerpentOnly is GM intent and not evidence.",
                lint_warnings_json="[]",
                provenance_json="{}",
                edited_from_source=False,
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            Entity(
                id=_id(),
                campaign_id=campaign_id,
                kind="npc",
                name="Aureon Spoiler Internal",
                display_name="Aureon",
                visibility="public_known",
                tags_json="[]",
                notes="Do not compile entity notes.",
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            Entity(
                id=_id(),
                campaign_id=campaign_id,
                kind="npc",
                name="SecretPrepEntity",
                visibility="private",
                tags_json="[]",
                notes="Private entity notes stay out.",
                created_at=now,
                updated_at=now,
            )
        )

    canon_recap_phrase = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "ReviewedPearlOnly", "mode": "canon"},
    )
    assert canon_recap_phrase.status_code == 200
    assert canon_recap_phrase.json()["hits"] == []
    assert canon_recap_phrase.json()["evidenceCoverage"] == "none"

    reviewed = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "ReviewedPearlOnly", "mode": "canon_plus_reviewed"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["hits"][0]["source_kind"] == "session_recap"
    assert reviewed.json()["hits"][0]["claim_role"] == "reviewed_summary"

    prep = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "PrivatePrepHydra", "mode": "played_evidence"},
    )
    assert prep.status_code == 200
    assert prep.json()["hits"] == []

    scoped = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "ScopedCompassNote", "mode": "played_evidence"},
    )
    assert scoped.status_code == 200
    assert scoped.json()["hits"][0]["source_kind"] == "note"
    assert scoped.json()["hits"][0]["source_status"] == "scoped_recall_eligible"

    planning_in_canon = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "PlanningSerpentOnly", "mode": "canon"},
    )
    assert planning_in_canon.status_code == 200
    assert planning_in_canon.json()["hits"] == []

    planning = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "PlanningSerpentOnly", "mode": "planning"},
    )
    assert planning.status_code == 200
    assert planning.json()["hits"][0]["source_kind"] == "planning_marker"
    assert planning.json()["hits"][0]["claim_role"] == "planning_intent"

    public_shell = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "Aureon", "mode": "canon"},
    )
    assert public_shell.status_code == 200
    assert any(hit["claim_role"] == "entity_shell" for hit in public_shell.json()["hits"])

    private_shell = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "SecretPrepEntity", "mode": "canon"},
    )
    assert private_shell.status_code == 200
    assert private_shell.json()["hits"] == []

    debug_without_private_trace = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "SecretPrepEntity", "mode": "debug_history"},
    )
    assert debug_without_private_trace.status_code == 400
    assert debug_without_private_trace.json()["error"]["code"] == "debug_history_requires_gm_private_trace"

    debug = client.post(
        f"/api/campaigns/{campaign_id}/scribe/recall",
        json={"query": "SecretPrepEntity", "mode": "debug_history", "trace_visibility": "gm_private"},
    )
    assert debug.status_code == 200
    assert debug.json()["hits"][0]["source_kind"] == "entity"


def test_recap_rejects_memory_candidate_with_unknown_evidence_ref(migrated_settings, monkeypatch):
    from backend.app.api import routes_llm

    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Aureon recorded the party's debt."},
    )

    def fake_probe(profile):  # noqa: ANN001
        return "level_2_json_validated", {"json_probe": "ok"}, "Provider returned valid JSON."

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Debt", "bodyMarkdown": "Aureon recorded the party's debt."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Aureon recorded a debt",
                            "body": "Aureon recorded the party's debt.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": "not-a-real-source",
                                    "quote": "Aureon recorded the party's debt.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 100, "completion_tokens": 80}},
        )

    monkeypatch.setattr(routes_llm, "_probe_provider", fake_probe)
    monkeypatch.setattr(routes_llm, "_send_chat", fake_send_chat)

    provider = client.post(
        "/api/llm/provider-profiles",
        json={
            "label": "Fixture provider",
            "vendor": "custom",
            "base_url": "http://127.0.0.1:9999/v1",
            "model_id": "fixture-model",
            "key_source": {"type": "none"},
        },
    )
    provider_id = provider.json()["id"]
    assert client.post(f"/api/llm/provider-profiles/{provider_id}/test").status_code == 200
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": ""},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )

    assert recap.status_code == 200
    body = recap.json()
    assert body["candidates"] == []
    assert body["rejected_drafts"][0]["errors"] == [
        "evidence_source_missing",
        "evidence_requires_known_source",
        "direct_evidence_requires_valid_quote",
    ]


def test_repair_provider_error_finalizes_child_run(migrated_settings, monkeypatch):
    from backend.app.api import routes_llm

    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "The party entered the archive."},
    )

    def fake_probe(profile):  # noqa: ANN001
        return "level_2_json_validated", {"json_probe": "ok"}, "Provider returned valid JSON."

    calls = {"count": 0}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        calls["count"] += 1
        if calls["count"] == 1:
            return ("not json", {"usage": {"prompt_tokens": 100, "completion_tokens": 20}})
        raise routes_llm.api_error(504, "provider_timeout", "Provider request timed out")

    monkeypatch.setattr(routes_llm, "_probe_provider", fake_probe)
    monkeypatch.setattr(routes_llm, "_send_chat", fake_send_chat)

    provider = client.post(
        "/api/llm/provider-profiles",
        json={
            "label": "Fixture provider",
            "vendor": "custom",
            "base_url": "http://127.0.0.1:9999/v1",
            "model_id": "fixture-model",
            "key_source": {"type": "none"},
        },
    )
    provider_id = provider.json()["id"]
    assert client.post(f"/api/llm/provider-profiles/{provider_id}/test").status_code == 200
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": ""},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert recap.status_code == 504

    connection = sqlite3.connect(migrated_settings.db_path)
    try:
        rows = connection.execute(
            "SELECT id, task_kind, status, error_code, parent_run_id FROM llm_runs ORDER BY created_at, task_kind"
        ).fetchall()
    finally:
        connection.close()
    parent_id = rows[0][0]
    assert rows[0][1:] == ("session.build_recap", "failed", "parse_failed", None)
    assert rows[1][1:] == ("session.build_recap.repair", "failed", "provider_timeout", parent_id)


def _fixture_provider(client: TestClient, monkeypatch, fake_send_chat, *, level: str = "level_2_json_validated") -> str:  # noqa: ANN001
    from backend.app.api import routes_llm

    def fake_probe(profile):  # noqa: ANN001
        return level, {"json_probe": "ok"}, "Provider returned valid JSON."

    monkeypatch.setattr(routes_llm, "_probe_provider", fake_probe)
    monkeypatch.setattr(routes_llm, "_send_chat", fake_send_chat)

    provider = client.post(
        "/api/llm/provider-profiles",
        json={
            "label": "Fixture provider",
            "vendor": "custom",
            "base_url": "http://127.0.0.1:9999/v1",
            "model_id": "fixture-model",
            "key_source": {"type": "none"},
        },
    )
    assert provider.status_code == 201
    provider_id = provider.json()["id"]
    assert client.post(f"/api/llm/provider-profiles/{provider_id}/test").status_code == 200
    return provider_id


def _reviewed_adventure_source(client: TestClient, campaign_id: str, *, title: str = "Harness Source") -> tuple[dict, dict]:
    markdown = (
        "# The Golden Gate\n"
        "The gate contains the Secret Gorgon Seal and points to Neepton.\n\n"
        "## Hidden Clock\n"
        "This section remains unreviewed and must not be summarized yet.\n"
    )
    imported = client.post(
        f"/api/campaigns/{campaign_id}/adventure-sources/import-upload",
        data={"title": title},
        files={"file": ("harness.md", markdown.encode("utf-8"), "text/markdown")},
    )
    assert imported.status_code == 201
    source = imported.json()["source"]
    first_section = next(section for section in imported.json()["sections"] if section["heading"] == "The Golden Gate")
    reviewed = client.patch(f"/api/campaigns/{campaign_id}/adventure-sections/{first_section['id']}", json={"review_status": "reviewed"})
    assert reviewed.status_code == 200
    established = client.patch(
        f"/api/campaigns/{campaign_id}/adventure-sources/{source['id']}",
        json={"lifecycle_status": "established"},
    )
    assert established.status_code == 200
    return established.json(), reviewed.json()


def _established_adventure_source_with_reviewed_sections(client: TestClient, campaign_id: str, markdown: str, *, title: str = "Rollup Source") -> tuple[dict, list[dict]]:
    imported = client.post(
        f"/api/campaigns/{campaign_id}/adventure-sources/import-upload",
        data={"title": title},
        files={"file": ("rollup.md", markdown.encode("utf-8"), "text/markdown")},
    )
    assert imported.status_code == 201
    source = imported.json()["source"]
    reviewed_sections: list[dict] = []
    for section in imported.json()["sections"]:
        reviewed = client.patch(
            f"/api/campaigns/{campaign_id}/adventure-sections/{section['id']}",
            json={"review_status": "reviewed"},
        )
        assert reviewed.status_code == 200
        reviewed_sections.append(reviewed.json())
    established = client.patch(
        f"/api/campaigns/{campaign_id}/adventure-sources/{source['id']}",
        json={"lifecycle_status": "established"},
    )
    assert established.status_code == 200
    return established.json(), reviewed_sections


def _prep_packet_for_current_adventure_section(client: TestClient, campaign_id: str) -> tuple[dict, dict, dict, str]:
    source, section = _reviewed_adventure_source(client, campaign_id, title="Prep Draft Module")
    progress = client.patch(
        f"/api/campaigns/{campaign_id}/adventure-sections/{section['id']}/progress",
        json={"stage": "current"},
    )
    assert progress.status_code == 200
    preview = client.post(
        f"/api/campaigns/{campaign_id}/adventure-sources/{source['id']}/prep-context-packets/preview"
    )
    assert preview.status_code == 201
    packet = preview.json()
    raw_items = packet["packet"]["buckets"]["current_sections"]
    assert raw_items
    return source, section, packet, raw_items[0]["packet_item_id"]


def test_adventure_spine_section_summary_generation_is_confirmed_and_advisory(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Spine Harness Campaign"}).json()
    source, section = _reviewed_adventure_source(client, campaign["id"])
    section_id = section["id"]

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        assert "ADVENTURE AS WRITTEN - NOT CAMPAIGN CANON" in json.dumps(payload)
        return (
            json.dumps(
                {
                    "summary": "The Golden Gate establishes the gorgon seal.",
                    "confidence": "high",
                    "items": [
                        {
                            "kind": "location",
                            "text": "The gate contains the Secret Gorgon Seal.",
                            "source_refs": [{"section_id": section_id}],
                        }
                    ],
                    "warnings": [],
                }
            ),
            {"provider": "fixture"},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    spine = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine",
        params={"provider_profile_id": provider_id},
    )
    assert spine.status_code == 200
    assert spine.json()["confirmation_required"] is True
    assert {item["status"] for item in spine.json()["sections"]} >= {"missing", "section_not_reviewed"}

    unconfirmed = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section_id], "confirm_provider_send": False},
    )
    assert unconfirmed.status_code == 409
    assert unconfirmed.json()["error"]["code"] == "adventure_spine_provider_confirmation_required"

    preseed = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [str(uuid.uuid4())], "confirm_provider_send": True},
    )
    assert preseed.status_code == 400
    assert preseed.json()["error"]["code"] == "no_adventure_spine_sections_selected"
    still_unconfirmed = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine",
        params={"provider_profile_id": provider_id},
    )
    assert still_unconfirmed.status_code == 200
    assert still_unconfirmed.json()["confirmation_required"] is True

    generated = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section_id], "confirm_provider_send": True},
    )
    assert generated.status_code == 200
    assert len(generated.json()["generated"]) == 1
    artifact = generated.json()["generated"][0]
    assert artifact["artifact_kind"] == "section_summary"
    assert artifact["summary"]["summary"] == "The Golden Gate establishes the gorgon seal."
    assert artifact["summary"]["items"][0]["source_refs"] == [{"section_id": section_id}]
    with sqlite3.connect(migrated_settings.db_path) as connection:
        confirmation = connection.execute(
            "SELECT selected_section_ids_json, input_hashes_json FROM adventure_spine_generation_confirmations"
        ).fetchone()
    assert json.loads(confirmation[0]) == [section_id]
    assert len(json.loads(confirmation[1])) == 1

    generic_run = client.get(f"/api/llm/runs/{artifact['llm_run_id']}")
    assert generic_run.status_code == 404

    repeated = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section_id], "confirm_provider_send": False},
    )
    assert repeated.status_code == 200
    with get_engine(migrated_settings).connect() as connection:
        count = connection.execute(select(AdventureSpineArtifact).where(AdventureSpineArtifact.source_id == source["id"])).all()
    assert len(count) == 1

    renamed = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}",
        json={"title": "Renamed Harness Source"},
    )
    assert renamed.status_code == 200
    after_rename = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine",
        params={"provider_profile_id": provider_id},
    )
    assert after_rename.status_code == 200
    assert after_rename.json()["confirmation_required"] is False

    assert client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-spine-artifacts/{artifact['id']}",
        json={"review_status": "reviewed"},
    ).status_code == 200
    assert client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{section_id}",
        json={"review_status": "unreviewed"},
    ).status_code == 200
    stale = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine",
        params={"provider_profile_id": provider_id},
    )
    assert stale.status_code == 200
    assert stale.json()["sections"][0]["status"] == "stale"
    stale_review = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-spine-artifacts/{artifact['id']}",
        json={"review_status": "reviewed"},
    )
    assert stale_review.status_code == 409
    assert stale_review.json()["error"]["code"] == "stale_adventure_spine_artifact"


def test_adventure_spine_invalid_output_and_delete_redacts_runs(migrated_settings, monkeypatch):
    monkeypatch.setenv("MYROLL_LLM_PAYLOAD_RETENTION", "debug")
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Spine Redaction Campaign"}).json()
    source, section = _reviewed_adventure_source(client, campaign["id"], title="Redaction Harness")

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        assert "Secret Gorgon Seal" in json.dumps(payload)
        return (
            json.dumps(
                {
                    "summary": "The model summarized the Secret Gorgon Seal.",
                    "confidence": "high",
                    "items": [{"kind": "location", "text": "Missing refs should fail validation."}],
                    "warnings": [],
                }
            ),
            {"provider": "fixture"},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    generated = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section["id"]], "confirm_provider_send": True},
    )
    assert generated.status_code == 200
    assert generated.json()["generated"] == []
    assert generated.json()["failed"][0]["code"] == "adventure_spine_generation_failed"

    connection = sqlite3.connect(migrated_settings.db_path)
    try:
        before = connection.execute(
            "SELECT request_metadata_json, request_json, response_text, normalized_output_json FROM llm_runs WHERE task_kind = ?",
            ("adventure.spine.section_summary",),
        ).fetchone()
    finally:
        connection.close()
    assert before is not None
    assert "Secret Gorgon Seal" in before[1]
    assert "Secret Gorgon Seal" in before[2]

    deleted = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}")
    assert deleted.status_code == 204

    connection = sqlite3.connect(migrated_settings.db_path)
    try:
        after = connection.execute(
            "SELECT request_metadata_json, request_json, response_text, normalized_output_json, error_message, parse_failure_reason FROM llm_runs WHERE task_kind = ?",
            ("adventure.spine.section_summary",),
        ).fetchone()
        artifact_count = connection.execute("SELECT COUNT(*) FROM adventure_spine_artifacts").fetchone()[0]
    finally:
        connection.close()
    assert artifact_count == 0
    metadata = json.loads(after[0])
    assert metadata["payloadRedacted"] is True
    assert metadata["redactionReason"] == "adventure_source_deleted"
    assert after[1:] == (None, None, None, None, None)
    assert source["id"] not in json.dumps(metadata)
    assert "Secret Gorgon Seal" not in json.dumps(after, ensure_ascii=False)


def test_adventure_spine_rollups_are_bottom_up_current_and_advisory(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Spine Rollup Campaign"}).json()
    session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Opening"}).json()
    source, sections = _established_adventure_source_with_reviewed_sections(
        client,
        campaign["id"],
        (
            "# Gatehouse\n"
            "RAW_ONLY_GATE_DETAIL lives only in the adventure body.\n\n"
            "## Hidden Clock\n"
            "The clock can turn the gorgon seal toward the vault.\n"
        ),
    )
    gate = next(section for section in sections if section["heading"] == "Gatehouse")
    hidden = next(section for section in sections if section["heading"] == "Hidden Clock")

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        prompt_text = str(payload["messages"][1]["content"])
        if "produce a rollup group summary" in prompt_text:
            assert "RAW_ONLY_GATE_DETAIL" not in prompt_text
            return (
                json.dumps(
                    {
                        "summary": "The Gatehouse rollup maps the generated section summaries.",
                        "confidence": "medium",
                        "future_relevant_elements": [
                            {
                                "label": "Gorgon seal",
                                "why_notable": "It is mentioned in the section summary.",
                                "source_refs": [{"artifact_scope_key": f"section:{gate['id']}"}],
                                "confidence": "low",
                            }
                        ],
                        "warnings": [],
                    }
                ),
                {"provider": "fixture"},
            )
        if "module-level Adventure Spine" in prompt_text:
            assert f"section:{gate['id']}" not in prompt_text
            assert f"section:{hidden['id']}" not in prompt_text
            return (
                json.dumps(
                    {
                        "summary": "The module spine is a GM-private map of the rollups.",
                        "confidence": "medium",
                        "future_relevant_elements": [],
                        "warnings": [{"code": "partial_coverage", "severity": "low", "message": "Coverage may be partial."}],
                    }
                ),
                {"provider": "fixture"},
            )
        match = re.search(r"SECTION_ID: ([^\n]+)", prompt_text)
        section_id = match.group(1) if match else gate["id"]
        return (
            json.dumps(
                {
                    "summary": f"Section {section_id} summary mentions the gorgon seal.",
                    "confidence": "high",
                    "items": [
                        {
                            "kind": "location",
                            "text": "The section summary is bounded to one section.",
                            "source_refs": [{"section_id": section_id}],
                        }
                    ],
                    "warnings": [],
                }
            ),
            {"provider": "fixture"},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    generated_section = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [gate["id"]], "confirm_provider_send": True},
    )
    assert generated_section.status_code == 200
    assert generated_section.json()["generated"][0]["artifact_scope_key"] == f"section:{gate['id']}"

    unconfirmed_rollup = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert unconfirmed_rollup.status_code == 409
    assert unconfirmed_rollup.json()["error"]["code"] == "adventure_spine_provider_confirmation_required"

    group = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert group.status_code == 200
    assert len(group.json()["generated"]) == 1
    group_artifact = group.json()["generated"][0]
    assert group_artifact["artifact_kind"] == "chapter_summary"
    assert group_artifact["summary"]["coverage"]["state"] == "partial"
    assert group_artifact["summary"]["coverage"]["counts"]["missing_omitted"] == 1

    module = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/module-spine",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert module.status_code == 200
    assert module.json()["generated"][0]["artifact_kind"] == "module_spine"

    with sqlite3.connect(migrated_settings.db_path) as connection:
        group_edges = connection.execute(
            "SELECT included FROM adventure_spine_artifact_inputs WHERE parent_artifact_id = ? ORDER BY input_order",
            (group_artifact["id"],),
        ).fetchall()
    assert len(group_edges) == 2
    assert sum(1 for row in group_edges if row[0]) == 1
    assert sum(1 for row in group_edges if not row[0]) == 1

    client.post(
        f"/api/campaigns/{campaign['id']}/scribe/transcript-events",
        json={"session_id": session["id"], "body": "The party watches a public gate."},
    )
    preview = client.post(
        f"/api/campaigns/{campaign['id']}/llm/context-preview",
        json={"session_id": session["id"], "task_kind": "session.build_recap", "gm_instruction": "No adventure foresight."},
    )
    assert preview.status_code == 201
    public_payload = client.get("/api/player-display").json()
    forbidden_text = json.dumps([preview.json(), public_payload], ensure_ascii=False)
    assert "The Gatehouse rollup maps" not in forbidden_text
    assert "The module spine is a GM-private map" not in forbidden_text
    assert "adventure_spine_artifact" not in forbidden_text

    hidden_generated = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [hidden["id"]], "confirm_provider_send": False},
    )
    assert hidden_generated.status_code == 200
    with sqlite3.connect(migrated_settings.db_path) as connection:
        stale_group = connection.execute(
            "SELECT stale FROM adventure_spine_artifacts WHERE id = ?",
            (group_artifact["id"],),
        ).fetchone()
    assert stale_group == (1,)


def test_adventure_spine_rollup_failed_rerun_preserves_current_and_clears_on_success(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Rollup Failure Campaign"}).json()
    source, section = _reviewed_adventure_source(client, campaign["id"])
    mode = {"rollup": "ok"}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        prompt_text = str(payload["messages"][1]["content"])
        if "produce a rollup group summary" in prompt_text:
            if mode["rollup"] == "bad":
                return (
                    json.dumps(
                        {
                            "summary": "Invalid dependency-shaped rollup.",
                            "confidence": "medium",
                            "future_relevant_elements": [
                                {
                                    "label": "Bad",
                                    "why_notable": "Bad",
                                    "depends_on": "Some other section",
                                    "source_refs": [{"artifact_scope_key": f"section:{section['id']}"}],
                                    "confidence": "low",
                                }
                            ],
                            "warnings": [],
                        }
                    ),
                    {"provider": "fixture"},
                )
            return (
                json.dumps(
                    {
                        "summary": "Healthy group rollup.",
                        "confidence": "medium",
                        "future_relevant_elements": [],
                        "warnings": [],
                    }
                ),
                {"provider": "fixture"},
            )
        return (
            json.dumps(
                {
                    "summary": "Section summary for rerun tests.",
                    "confidence": "high",
                    "items": [{"kind": "location", "text": "A bounded section.", "source_refs": [{"section_id": section["id"]}]}],
                    "warnings": [],
                }
            ),
            {"provider": "fixture"},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section["id"]], "confirm_provider_send": True},
    ).status_code == 200
    first = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert first.status_code == 200
    current_id = first.json()["generated"][0]["id"]

    mode["rollup"] = "bad"
    failed = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert failed.status_code == 200
    assert failed.json()["generated"] == []
    assert failed.json()["failed"][0]["code"] == "adventure_spine_generation_failed"
    spine_after_failure = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine",
        params={"provider_profile_id": provider_id},
    ).json()
    status = spine_after_failure["rollup_groups"][0]
    assert status["artifact"]["id"] == current_id
    assert status["status"] == "generated"
    assert status["latest_failed"]["code"] == "adventure_spine_generation_failed"

    mode["rollup"] = "ok"
    repaired = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert repaired.status_code == 200
    spine_after_repair = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine",
        params={"provider_profile_id": provider_id},
    ).json()
    repaired_status = spine_after_repair["rollup_groups"][0]
    assert repaired_status["status"] == "generated"
    assert repaired_status["latest_failed"] is None


def test_adventure_spine_module_overflow_uses_exact_current_part_rollups(migrated_settings, monkeypatch):
    from backend.app.api import routes_llm

    monkeypatch.setattr(routes_llm, "ROLLUP_DEFAULT_MODULE_INPUTS", 2)
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Rollup Overflow Campaign"}).json()
    source, sections = _established_adventure_source_with_reviewed_sections(
        client,
        campaign["id"],
            "# First District\nFirst district material.\n\n# Second District\nSecond district material.\n\n# Third District\nThird district material.\n",
    )

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        prompt_text = str(payload["messages"][1]["content"])
        if "module-level Adventure Spine" in prompt_text:
            return json.dumps({"summary": "Module from exact part rollups.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        if "intermediate part rollup" in prompt_text:
            return json.dumps({"summary": "Part rollup summary.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        if "produce a rollup group summary" in prompt_text:
            return json.dumps({"summary": "Group rollup summary.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        match = re.search(r"SECTION_ID: ([^\n]+)", prompt_text)
        section_id = match.group(1)
        return (
            json.dumps(
                {
                    "summary": f"Section summary {section_id}.",
                    "confidence": "high",
                    "items": [{"kind": "location", "text": "A bounded section.", "source_refs": [{"section_id": section_id}]}],
                    "warnings": [],
                }
            ),
            {},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    generated_sections = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section["id"] for section in sections], "confirm_provider_send": True},
    )
    assert generated_sections.status_code == 200
    assert len(generated_sections.json()["generated"]) == 3
    groups = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert groups.status_code == 200
    assert len(groups.json()["generated"]) == 3
    module_before_parts = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/module-spine",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert module_before_parts.status_code == 400
    assert module_before_parts.json()["error"]["code"] == "module_rollup_parts_not_current"

    spine = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine",
        params={"provider_profile_id": provider_id},
    )
    assert len(spine.json()["part_rollups"]) == 2
    assert all(item["scope_key"].startswith("part:") for item in spine.json()["part_rollups"])

    parts = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-parts",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert parts.status_code == 200
    assert {item["artifact_kind"] for item in parts.json()["generated"]} == {"part_summary"}
    module = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/module-spine",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert module.status_code == 200
    assert module.json()["generated"][0]["artifact_kind"] == "module_spine"


def test_adventure_dependency_cards_are_scoped_versioned_and_advisory(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Dependency Campaign"}).json()
    session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Opening"}).json()
    source, sections = _established_adventure_source_with_reviewed_sections(
        client,
        campaign["id"],
        "# Chapter One\nRAW_GATE_BODY should stay out of dependency prompts.\n\n## Tribunal\nThe later tribunal may care about the writ.\n",
    )
    source_section = next(section for section in sections if section["heading"] == "Chapter One")
    target_section = next(section for section in sections if section["heading"] == "Tribunal")
    send_log: list[str] = []

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        prompt_text = str(payload["messages"][1]["content"])
        send_log.append(prompt_text)
        if "suggest sparse Adventure Dependency Cards" in prompt_text:
            assert "RAW_GATE_BODY" not in prompt_text
            return (
                json.dumps(
                    {
                        "cards": [
                            {
                                "direction": "seeds",
                                "suggested_impact": "important",
                                "confidence": "medium",
                                "source_anchor": {"label": "The writ appears", "artifact_scope_keys": [f"section:{source_section['id']}"]},
                                "target_anchor": {"label": "Tribunal use", "artifact_scope_keys": [f"section:{target_section['id']}"]},
                                "explanation": "The early writ may make the later tribunal easier to run.",
                                "gm_question": "Do you want to preserve this possible payoff?",
                            }
                        ],
                        "warnings": [],
                    }
                ),
                {"provider": "fixture"},
            )
        if "module-level Adventure Spine" in prompt_text:
            return json.dumps({"summary": "Module map.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        if "produce a rollup group summary" in prompt_text:
            return json.dumps({"summary": "Group map.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        match = re.search(r"SECTION_ID: ([^\n]+)", prompt_text)
        section_id = match.group(1)
        return (
            json.dumps(
                {
                    "summary": f"Section summary {section_id}.",
                    "confidence": "high",
                    "items": [{"kind": "location", "text": "Bounded summary.", "source_refs": [{"section_id": section_id}]}],
                    "warnings": [],
                }
            ),
            {},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section["id"] for section in sections], "confirm_provider_send": True},
    ).status_code == 200
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    ).status_code == 200
    initial_module = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/module-spine",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert initial_module.status_code == 200, initial_module.json()

    deps = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies",
        params={"provider_profile_id": provider_id},
    )
    assert deps.status_code == 200
    group_scope = next(scope["generation_scope_key"] for scope in deps.json()["scope_statuses"] if scope["scope_type"] == "group" and scope["status"] != "blocked")
    assert deps.json()["confirmation_required"] is True

    unconfirmed = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies/suggestions",
        json={"provider_profile_id": provider_id, "scope_keys": [group_scope], "confirm_provider_send": False},
    )
    assert unconfirmed.status_code == 409
    assert unconfirmed.json()["error"]["code"] == "adventure_spine_provider_confirmation_required"

    generated = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies/suggestions",
        json={"provider_profile_id": provider_id, "scope_keys": [group_scope], "confirm_provider_send": True},
    )
    assert generated.status_code == 200
    assert len(generated.json()["generated"]) == 1
    card = generated.json()["generated"][0]
    assert card["direction"] == "seeds"
    assert card["suggested_impact"] == "important"
    assert card["source_anchor"]["section_ids"] == [source_section["id"]]
    assert card["target_anchor"]["section_ids"] == [target_section["id"]]
    assert card["usability"] == "reviewable_suggestion"
    assert "RAW_GATE_BODY" not in "\n".join(prompt for prompt in send_log if "suggest sparse Adventure Dependency Cards" in prompt)

    generic_run = client.get(f"/api/llm/runs/{card['llm_run_id']}")
    assert generic_run.status_code == 404

    reviewed = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-dependency-cards/{card['id']}",
        json={"review_status": "reviewed", "intent": "preserve"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["usability"] == "current_advisory"
    assert reviewed.json()["intent"] == "preserve"

    rerun = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies/suggestions",
        json={"provider_profile_id": provider_id, "scope_keys": [group_scope], "confirm_provider_send": False},
    )
    assert rerun.status_code == 200
    assert len(rerun.json()["linked_prior"]) == 1
    assert rerun.json()["linked_prior"][0]["related_reviewed_card_id"] == card["id"]
    assert rerun.json()["linked_prior"][0]["intent"] == "preserve"

    client.post(
        f"/api/campaigns/{campaign['id']}/scribe/transcript-events",
        json={"session_id": session["id"], "body": "The party sees a public writ."},
    )
    preview = client.post(
        f"/api/campaigns/{campaign['id']}/llm/context-preview",
        json={"session_id": session["id"], "task_kind": "session.build_recap", "gm_instruction": "No dependency foresight."},
    )
    public_payload = client.get("/api/player-display").json()
    forbidden = json.dumps({"preview": preview.json(), "public": public_payload}, ensure_ascii=False)
    assert "The early writ may make" not in forbidden
    assert "adventure_dependency" not in forbidden

    with sqlite3.connect(migrated_settings.db_path) as connection:
        scope_count = connection.execute("SELECT COUNT(*) FROM adventure_dependency_generation_scopes").fetchone()[0]
        card_count = connection.execute("SELECT COUNT(*) FROM adventure_dependency_cards").fetchone()[0]
    assert scope_count == 1
    assert card_count == 2

    deleted = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}")
    assert deleted.status_code == 204
    with sqlite3.connect(migrated_settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM adventure_dependency_generation_scopes").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM adventure_dependency_cards").fetchone()[0] == 0
        dependency_run = connection.execute(
            "SELECT request_metadata_json, request_json, response_text, normalized_output_json FROM llm_runs WHERE task_kind = ?",
            ("adventure.dependency.suggestions",),
        ).fetchone()
    assert dependency_run is not None
    dependency_metadata = json.loads(dependency_run[0])
    assert dependency_metadata["payloadRedacted"] is True
    assert dependency_metadata["redactionReason"] == "adventure_source_deleted"
    assert dependency_run[1:] == (None, None, None)
    assert "The early writ may make" not in json.dumps(dependency_run, ensure_ascii=False)


def test_adventure_dependency_zero_card_failure_and_stale_edges(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Dependency Stale Campaign"}).json()
    source, sections = _established_adventure_source_with_reviewed_sections(
        client,
        campaign["id"],
        "# First\nFirst dependency source.\n\n## Second\nSecond dependency target.\n",
    )
    mode = {"dependency": "zero"}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        prompt_text = str(payload["messages"][1]["content"])
        if "suggest sparse Adventure Dependency Cards" in prompt_text:
            if mode["dependency"] == "bad":
                return json.dumps({"cards": [{"direction": "unknown", "source_anchor": {}, "target_anchor": {}, "explanation": "bad"}]}), {}
            return json.dumps({"cards": [], "warnings": []}), {}
        if "module-level Adventure Spine" in prompt_text:
            return json.dumps({"summary": "Module map.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        if "produce a rollup group summary" in prompt_text:
            return json.dumps({"summary": "Group map.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        match = re.search(r"SECTION_ID: ([^\n]+)", prompt_text)
        section_id = match.group(1)
        return json.dumps({"summary": f"Summary {section_id}.", "confidence": "high", "items": [{"kind": "location", "text": "text", "source_refs": [{"section_id": section_id}]}], "warnings": []}), {}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    first_section = sections[0]
    second_section = sections[1]
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [first_section["id"]], "confirm_provider_send": True},
    ).status_code == 200
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    ).status_code == 200
    module_after_new_section = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/module-spine",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    )
    assert module_after_new_section.status_code == 200, module_after_new_section.json()
    deps = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies", params={"provider_profile_id": provider_id}).json()
    group_scope = next(scope["generation_scope_key"] for scope in deps["scope_statuses"] if scope["scope_type"] == "group" and scope["status"] != "blocked")
    zero = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies/suggestions",
        json={"provider_profile_id": provider_id, "scope_keys": [group_scope], "confirm_provider_send": True},
    )
    assert zero.status_code == 200
    assert zero.json()["generated"] == []
    after_zero = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies", params={"provider_profile_id": provider_id}).json()
    assert next(scope for scope in after_zero["scope_statuses"] if scope["generation_scope_key"] == group_scope)["status"] == "succeeded_zero_cards"

    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [second_section["id"]], "confirm_provider_send": False},
    ).status_code == 200
    stale_after_input = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies", params={"provider_profile_id": provider_id}).json()
    assert next(scope for scope in stale_after_input["scope_statuses"] if scope["generation_scope_key"] == group_scope)["status"] == "stale"


def test_adventure_dependency_invalid_direction_records_failed_scope(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Dependency Failure Campaign"}).json()
    source, sections = _established_adventure_source_with_reviewed_sections(
        client,
        campaign["id"],
        "# First\nFirst dependency source.\n",
    )

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        prompt_text = str(payload["messages"][1]["content"])
        if "suggest sparse Adventure Dependency Cards" in prompt_text:
            return json.dumps({"cards": [{"direction": "unknown", "source_anchor": {}, "target_anchor": {}, "explanation": "bad"}]}), {}
        if "module-level Adventure Spine" in prompt_text:
            return json.dumps({"summary": "Module map.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        if "produce a rollup group summary" in prompt_text:
            return json.dumps({"summary": "Group map.", "confidence": "medium", "future_relevant_elements": [], "warnings": []}), {}
        match = re.search(r"SECTION_ID: ([^\n]+)", prompt_text)
        section_id = match.group(1)
        return json.dumps({"summary": f"Summary {section_id}.", "confidence": "high", "items": [{"kind": "location", "text": "text", "source_refs": [{"section_id": section_id}]}], "warnings": []}), {}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
        json={"provider_profile_id": provider_id, "section_ids": [section["id"] for section in sections], "confirm_provider_send": True},
    ).status_code == 200
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    ).status_code == 200
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/module-spine",
        json={"provider_profile_id": provider_id, "confirm_provider_send": False},
    ).status_code == 200
    deps = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies", params={"provider_profile_id": provider_id}).json()
    group_scope = next(scope["generation_scope_key"] for scope in deps["scope_statuses"] if scope["scope_type"] == "group" and scope["status"] != "blocked")
    failed = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies/suggestions",
        json={"provider_profile_id": provider_id, "scope_keys": [group_scope], "confirm_provider_send": True},
    )
    assert failed.status_code == 200, failed.json()
    assert failed.json()["failed"][0]["code"] == "adventure_dependency_generation_failed"


def test_prep_draft_blocks_use_exact_packet_and_preserve_failure_state(migrated_settings, monkeypatch):
    monkeypatch.setenv("MYROLL_LLM_PAYLOAD_RETENTION", "debug")
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Prep Draft Campaign"}).json()
    source, _section, packet, packet_item_id = _prep_packet_for_current_adventure_section(client, campaign["id"])
    mode = {"kind": "valid"}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        assert "temperature" not in payload
        assert "maxBlocks" not in payload
        content = "\n".join(str(message["content"]) for message in payload["messages"])
        assert packet_item_id in content
        assert "Hidden Clock" not in content
        assert "excluded_diagnostics_sent" in content
        if mode["kind"] == "bad":
            return json.dumps(
                {
                    "draftBlocks": [
                        {
                            "blockType": "adventure_as_written",
                            "stance": "possible_prep_idea",
                            "title": "Wrong stance",
                            "bodyMarkdown": "This should fail.",
                            "packetItemIds": [packet_item_id],
                        }
                    ]
                }
            ), {"usage": {"prompt_tokens": 100, "completion_tokens": 20}}
        return json.dumps(
            {
                "draftBlocks": [
                    {
                        "blockType": "adventure_as_written",
                        "stance": "adventure_expectation",
                        "title": "Prepare the gate",
                        "bodyMarkdown": "Prepare for the gate as written, without claiming the party has cleared it.",
                        "packetItemIds": [packet_item_id],
                    }
                ]
            }
        ), {"usage": {"prompt_tokens": 120, "completion_tokens": 40}}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    needs_confirmation = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id},
    )
    assert needs_confirmation.status_code == 409
    assert needs_confirmation.json()["error"]["code"] == "prep_draft_provider_confirmation_required"

    generated = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert generated.status_code == 200, generated.json()
    body = generated.json()
    assert body["latest_generation"]["generation_params"] == {}
    with sqlite3.connect(migrated_settings.db_path) as connection:
        metadata = json.loads(connection.execute("SELECT request_metadata_json FROM llm_runs WHERE id=?", (body["latest_generation"]["llm_run_id"],)).fetchone()[0])
    assert metadata["generation"]["configured"] == metadata["generation"]["effective"] == {}
    assert metadata["outputPolicy"] == {"maxBlocks": 10}
    assert body["latest_generation_status"] == "succeeded", body.get("latest_safe_error_code")
    assert body["draft_exists"] is True
    draft_id = body["latest_usable_draft_id"]
    assert body["latest_generation"]["packet_hash"] == packet["packet_hash"]
    assert body["latest_generation"]["provider_payload_hash"]
    assert body["latest_generation"]["rendered_prompt_hash"]

    draft = client.get(f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}")
    assert draft.status_code == 200
    draft_body = draft.json()
    assert draft_body["blocks"][0]["packet_item_ids"] == [packet_item_id]
    assert draft_body["blocks"][0]["block_type"] == "adventure_as_written"
    run_id = draft_body["llm_run_id"]
    assert client.get(f"/api/llm/runs/{run_id}").status_code == 404

    block_id = draft_body["blocks"][0]["id"]
    edited = client.patch(
        f"/api/campaigns/{campaign['id']}/prep-draft-blocks/{block_id}",
        json={"title": "Edited gate", "body_markdown": "Edited [unsafe](javascript:alert(1)) <b>body</b>"},
    )
    assert edited.status_code == 200
    assert edited.json()["edit_version"] == 2
    assert "javascript:" not in edited.json()["current_body_markdown"]

    mode["kind"] = "bad"
    failed = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert failed.status_code == 200
    failed_body = failed.json()
    assert failed_body["latest_generation_status"] == "failed"
    assert failed_body["draft_exists"] is True
    assert failed_body["latest_rerun_failed_preserved_draft"] is True
    assert failed_body["latest_usable_draft_id"] == draft_id
    assert failed_body["latest_safe_error_message"] == "The provider returned draft blocks that did not match the required schema."

    player = client.get(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}",
        headers={"x-myroll-role": "player"},
    )
    assert player.status_code == 403

    deleted = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}")
    assert deleted.status_code == 204
    with sqlite3.connect(migrated_settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM prep_draft_packets").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM prep_draft_blocks").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM prep_draft_generation_runs").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM prep_draft_provider_confirmations").fetchone()[0] == 0
        redacted = connection.execute(
            "SELECT request_metadata_json, request_json, response_text, normalized_output_json FROM llm_runs WHERE task_kind = ?",
            ("adventure.prep.draft_blocks",),
        ).fetchone()
    assert redacted is not None
    assert json.loads(redacted[0])["payloadRedacted"] is True
    assert redacted[1:] == (None, None, None)
    assert "Prepare the gate" not in json.dumps(redacted, ensure_ascii=False)


def test_saved_prep_blocks_are_exact_version_snapshots_and_purged(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Saved Prep Campaign"}).json()
    other_campaign = client.post("/api/campaigns", json={"name": "Other Saved Prep Campaign"}).json()
    source, _section, packet, packet_item_id = _prep_packet_for_current_adventure_section(client, campaign["id"])

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return json.dumps(
            {
                "draftBlocks": [
                    {
                        "blockType": "adventure_as_written",
                        "stance": "adventure_expectation",
                        "title": "Prepare the gate",
                        "bodyMarkdown": "Prepare the gate as written.",
                        "packetItemIds": [packet_item_id],
                    },
                    {
                        "blockType": "speculative_prep",
                        "stance": "possible_prep_idea",
                        "title": "Speculative prep hook",
                        "bodyMarkdown": "A speculative note anchored to the packet.",
                        "packetItemIds": [packet_item_id],
                    },
                ]
            }
        ), {"usage": {"prompt_tokens": 100, "completion_tokens": 40}}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    generated = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert generated.status_code == 200, generated.json()
    draft_id = generated.json()["latest_usable_draft_id"]
    draft_response = client.get(f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}")
    assert draft_response.status_code == 200, draft_response.json()
    draft = draft_response.json()
    first_block = draft["blocks"][0]
    second_block = draft["blocks"][1]

    player_save = client.post(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}/saved-prep-blocks",
        headers={"x-myroll-role": "player"},
        json={"blocks": [{"block_id": first_block["id"], "edit_version": first_block["edit_version"], "content_hash": first_block["current_content_hash"]}]},
    )
    cross_save = client.post(
        f"/api/campaigns/{other_campaign['id']}/prep-drafts/{draft_id}/saved-prep-blocks",
        json={"blocks": [{"block_id": first_block["id"], "edit_version": first_block["edit_version"], "content_hash": first_block["current_content_hash"]}]},
    )
    assert player_save.status_code == 403
    assert cross_save.status_code == 404

    stale_hash = client.post(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}/saved-prep-blocks",
        json={"blocks": [{"block_id": first_block["id"], "edit_version": first_block["edit_version"], "content_hash": "0" * 64}]},
    )
    assert stale_hash.status_code == 409
    assert stale_hash.json()["error"]["code"] == "prep_draft_block_version_conflict"

    saved = client.post(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}/saved-prep-blocks",
        json={
            "blocks": [
                {"block_id": first_block["id"], "edit_version": first_block["edit_version"], "content_hash": first_block["current_content_hash"]},
                {"block_id": second_block["id"], "edit_version": second_block["edit_version"], "content_hash": second_block["current_content_hash"]},
            ]
        },
    )
    assert saved.status_code == 200, saved.json()
    saved_rows = saved.json()["saved_prep_blocks"]
    assert [row["saved_prep_type"] for row in saved_rows] == ["adventure_note", "speculative_note"]
    assert saved_rows[0]["saved_title"] == "Prepare the gate"
    assert saved_rows[0]["lineage"]["lineage_stale"] is False
    assert "saved_prep_not_clean_adventure_prep" in json.dumps(saved_rows[1]["warnings"])

    idempotent = client.post(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}/saved-prep-blocks",
        json={"blocks": [{"block_id": first_block["id"], "edit_version": first_block["edit_version"], "content_hash": first_block["current_content_hash"]}]},
    )
    assert idempotent.status_code == 200
    assert idempotent.json()["saved_prep_blocks"][0]["id"] == saved_rows[0]["id"]

    listed = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/saved-prep-blocks")
    notes = client.get(f"/api/campaigns/{campaign['id']}/notes")
    assert listed.status_code == 200
    assert len(listed.json()["saved_prep_blocks"]) == 2
    assert "Prepare the gate" not in json.dumps(notes.json(), ensure_ascii=False)

    edited = client.patch(
        f"/api/campaigns/{campaign['id']}/prep-draft-blocks/{first_block['id']}",
        json={"title": "Changed after save", "body_markdown": "Changed draft body."},
    )
    assert edited.status_code == 200
    detail = client.get(f"/api/campaigns/{campaign['id']}/saved-prep-blocks/{saved_rows[0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["saved_title"] == "Prepare the gate"
    assert detail.json()["lineage"]["lineage_stale"] is True
    assert "prep_draft_block_changed_after_save" in detail.json()["lineage"]["warnings"]

    different_version = client.post(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}/saved-prep-blocks",
        json={"blocks": [{"block_id": first_block["id"], "edit_version": edited.json()["edit_version"], "content_hash": edited.json()["current_content_hash"]}]},
    )
    assert different_version.status_code == 409
    assert different_version.json()["error"]["code"] == "prep_block_already_saved_different_version"

    archived = client.patch(f"/api/campaigns/{campaign['id']}/saved-prep-blocks/{saved_rows[0]['id']}", json={"status": "archived"})
    assert archived.status_code == 200
    active = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/saved-prep-blocks")
    all_rows = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/saved-prep-blocks",
        params={"include_archived": "true"},
    )
    assert len(active.json()["saved_prep_blocks"]) == 1
    assert len(all_rows.json()["saved_prep_blocks"]) == 2

    player_display_before = client.get("/api/player-display").json()
    assert "Prepare the gate" not in json.dumps(player_display_before, ensure_ascii=False)
    deleted = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}")
    assert deleted.status_code == 204
    with sqlite3.connect(migrated_settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM saved_prep_blocks").fetchone()[0] == 0
    assert "Prepare the gate" not in json.dumps(client.get("/api/player-display").json(), ensure_ascii=False)


def test_prep_merged_context_packet_preserves_lanes_selection_and_redaction(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Merged Prep Campaign"}).json()
    session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Session 12"}).json()
    scene = client.post(
        f"/api/campaigns/{campaign['id']}/scenes",
        json={"title": "Harbor Office", "summary": "", "session_id": session["id"]},
    ).json()
    source, _section, packet, packet_item_id = _prep_packet_for_current_adventure_section(client, campaign["id"])

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return json.dumps(
            {
                "draftBlocks": [
                    {
                        "blockType": "adventure_as_written",
                        "stance": "adventure_expectation",
                        "title": "Prepare the gate",
                        "bodyMarkdown": "Prepare the gate as written.",
                        "packetItemIds": [packet_item_id],
                    }
                ]
            }
        ), {"usage": {"prompt_tokens": 100, "completion_tokens": 30}}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    generated = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert generated.status_code == 200, generated.json()
    draft_id = generated.json()["latest_usable_draft_id"]
    draft = client.get(f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}").json()
    block = draft["blocks"][0]
    saved = client.post(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_id}/saved-prep-blocks",
        json={"blocks": [{"block_id": block["id"], "edit_version": block["edit_version"], "content_hash": block["current_content_hash"]}]},
    )
    assert saved.status_code == 200, saved.json()
    saved_block = saved.json()["saved_prep_blocks"][0]

    now = utc_now_z()
    memory_id = str(uuid.uuid4())
    recap_id = str(uuid.uuid4())
    planning_id = str(uuid.uuid4())
    with sessionmaker(bind=get_engine(migrated_settings))() as db:
        db.add(
            CampaignMemoryEntry(
                id=memory_id,
                campaign_id=campaign["id"],
                session_id=session["id"],
                source_candidate_id=None,
                source_planning_marker_id=None,
                source_proposal_option_id=None,
                title="Varos is arrested",
                body="Accepted table truth: Varos is under arrest.",
                evidence_refs_json=json.dumps([{"kind": "session_recap", "id": recap_id}]),
                tags_json="[]",
                public_safe=False,
                sensitivity_reason=None,
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            SessionRecap(
                id=recap_id,
                campaign_id=campaign["id"],
                session_id=session["id"],
                source_llm_run_id=None,
                title="Harbor recap",
                body_markdown="The party entered the harbor office.",
                evidence_refs_json="[]",
                public_safe=False,
                sensitivity_reason=None,
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            PlanningMarker(
                id=planning_id,
                campaign_id=campaign["id"],
                session_id=session["id"],
                scene_id=scene["id"],
                source_proposal_option_id=None,
                scope_kind="scene",
                status="active",
                title="Ask about Varos",
                marker_text="Consider asking how Varos's arrest changes the gate scene.",
                original_marker_text=None,
                lint_warnings_json="[]",
                provenance_json=json.dumps({"kind": "manual"}),
                edited_at=None,
                edited_from_source=False,
                expires_at=None,
                canonized_at=None,
                canon_memory_entry_id=memory_id,
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()
    transcript = client.post(
        f"/api/campaigns/{campaign['id']}/scribe/transcript-events",
        json={"session_id": session["id"], "scene_id": scene["id"], "body": "The harbor office scene was opened.", "source": "typed"},
    )
    assert transcript.status_code == 201, transcript.json()
    note = client.post(
        f"/api/campaigns/{campaign['id']}/notes",
        json={
            "title": "Harbor private note",
            "private_body": "Private note: keep the writ hidden.",
            "session_id": session["id"],
            "scene_id": scene["id"],
            "recall_status": "private_prep",
        },
    )
    assert note.status_code == 201, note.json()

    no_memory_payload = {
        "source_id": source["id"],
        "scope_kind": "scene",
        "scene_id": scene["id"],
        "saved_prep_block_ids": [saved_block["id"]],
        "include_scoped_defaults": {"recaps": True, "transcript": True, "notes": True, "planning": True},
    }
    no_memory = client.post(f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/preview", json=no_memory_payload)
    assert no_memory.status_code == 201, no_memory.json()
    assert no_memory.json()["packet"]["buckets"]["campaign_truth_memory"] == []

    payload = {**no_memory_payload, "memory_ids": [memory_id], "recap_ids": [recap_id], "note_ids": [note.json()["id"]], "planning_marker_ids": [planning_id]}
    merged = client.post(f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/preview", json=payload)
    assert merged.status_code == 201, merged.json()
    merged_body = merged.json()
    buckets = merged_body["packet"]["buckets"]
    assert buckets["scope_metadata"][0]["authority_label"] == "operational_scope"
    assert buckets["saved_adventure_prep"][0]["authority_label"] == "adventure_operational_prep"
    assert buckets["campaign_truth_memory"][0]["authority_label"] == "campaign_truth"
    assert buckets["reviewed_recaps"][0]["authority_label"] == "reviewed_summary"
    assert buckets["played_evidence"][0]["authority_label"] == "played_evidence"
    assert buckets["gm_private_notes"][0]["authority_label"] == "gm_private_note"
    assert buckets["planning_markers"][0]["authority_label"] == "planning_intent"
    assert "unresolved_threads" not in buckets
    assert buckets["reviewed_recaps"][0]["payload"]["also_matched_default"] is True
    assert buckets["gm_private_notes"][0]["payload"]["also_matched_default"] is True
    assert buckets["planning_markers"][0]["payload"]["also_matched_default"] is True
    diagnostics = merged_body["merge_diagnostics"]
    assert any(item["diagnostic_type"] == "conflict" and item["conflict_type"] == "planning_marker_linked_to_memory" for item in diagnostics)
    assert not any("proposed_resolution" in item for item in diagnostics)
    assert merged.headers["cache-control"] == "no-store"

    latest_match = client.post(f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/latest-match", json=payload)
    latest_scope = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/prep-merged-context-packets/latest",
        params={"scope_kind": "scene", "scene_id": scene["id"]},
    )
    assert latest_match.status_code == 200
    assert latest_match.json()["id"] == merged_body["id"]
    assert latest_scope.status_code == 200
    assert latest_scope.json()["scope_hash"] == merged_body["scope_hash"]

    edited_block = client.patch(
        f"/api/campaigns/{campaign['id']}/prep-draft-blocks/{block['id']}",
        json={"title": "Changed after merge", "body_markdown": "Changed draft body."},
    )
    assert edited_block.status_code == 200
    stale_reject = client.post(f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/preview", json=payload)
    assert stale_reject.status_code == 409
    assert stale_reject.json()["error"]["code"] == "stale_saved_prep_selected"
    stale_allowed = client.post(
        f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/preview",
        json={**payload, "include_stale_saved_prep": True},
    )
    assert stale_allowed.status_code == 201, stale_allowed.json()
    assert "prep_draft_block_changed_after_save" in json.dumps(stale_allowed.json()["packet"]["buckets"]["saved_adventure_prep"], ensure_ascii=False)

    note_patch = client.patch(
        f"/api/notes/{note.json()['id']}",
        json={"private_body": "Changed note body should redact old packet item."},
    )
    assert note_patch.status_code == 200, note_patch.json()
    redacted = client.get(f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/{merged_body['id']}")
    assert redacted.status_code == 200
    redacted_body = redacted.json()
    assert redacted_body["redacted"] is True
    assert redacted_body["usable_for_6b4"] is False
    assert redacted_body["original_packet_hash"] == merged_body["packet_hash"]
    assert redacted_body["current_redacted_packet_hash"]
    assert "Private note: keep the writ hidden." not in json.dumps(redacted_body, ensure_ascii=False)

    player = client.get(
        f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/{merged_body['id']}",
        headers={"x-myroll-role": "player"},
    )
    assert player.status_code == 403
    client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}")
    with sqlite3.connect(migrated_settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM prep_merged_context_packets").fetchone()[0] == 0


def test_session_prep_draft_uses_exact_merged_packet_and_preserves_authority(migrated_settings, monkeypatch):
    monkeypatch.setenv("MYROLL_LLM_PAYLOAD_RETENTION", "debug")
    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Session Prep Campaign"}).json()
    session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Session 13"}).json()
    source, _section, packet, packet_item_id = _prep_packet_for_current_adventure_section(client, campaign["id"])
    mode = {"kind": "adventure"}
    merged_item_ids: dict[str, str] = {}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        content = "\n".join(str(message["content"]) for message in payload["messages"])
        if mode["kind"] == "adventure":
            return json.dumps(
                {
                    "draftBlocks": [
                        {
                            "blockType": "adventure_as_written",
                            "stance": "adventure_expectation",
                            "title": "Prepare the gate",
                            "bodyMarkdown": "Prepare the gate as written.",
                            "packetItemIds": [packet_item_id],
                        }
                    ]
                }
            ), {"usage": {"prompt_tokens": 100, "completion_tokens": 30}}
        assert "session_prep_provider_view_schema_v1" in content
        assert "excluded_diagnostics_sent" in content
        assert "Hidden Clock" not in content
        if mode["kind"] == "bad":
            return json.dumps(
                {
                    "draftBlocks": [
                        {
                            "blockType": "canon_reminder",
                            "stance": "campaign_truth_reminder",
                            "title": "Wrong recap citation",
                            "bodyMarkdown": "This promotes a recap as canon.",
                            "mergedPacketItemIds": [merged_item_ids["recap"]],
                        }
                    ]
                }
            ), {"usage": {"prompt_tokens": 20, "completion_tokens": 10}}
        return json.dumps(
            {
                "draftBlocks": [
                    {
                        "blockType": "session_overview",
                        "stance": "prep_overview",
                        "title": "Mixed authority overview",
                        "bodyMarkdown": "## Overview\nUse [Varos](https://5e.tools/varos) accepted truth as truth, but keep planning as intent.",
                        "mergedPacketItemIds": [merged_item_ids["memory"], merged_item_ids["planning"]],
                        "usedAuthorityLabels": ["campaign_truth"],
                    },
                    {
                        "blockType": "canon_reminder",
                        "stance": "campaign_truth_reminder",
                        "title": "Varos truth",
                        "bodyMarkdown": "Varos is under arrest.",
                        "mergedPacketItemIds": [merged_item_ids["memory"]],
                    },
                    {
                        "blockType": "recap_reminder",
                        "stance": "reviewed_summary_reminder",
                        "title": "Harbor recap",
                        "bodyMarkdown": "Reviewed recap context only.",
                        "mergedPacketItemIds": [merged_item_ids["recap"]],
                    },
                    {
                        "blockType": "conflict_or_review_warning",
                        "stance": "review_warning",
                        "title": "Planning link review",
                        "tensionSummary": "Planning marker is linked to accepted memory.",
                        "whyReviewNeeded": "The GM should decide how to handle the link before drafting.",
                        "gmQuestion": "Does this change the opening gate prep?",
                        "mergedPacketItemIds": [merged_item_ids["diagnostic"]],
                    },
                ]
            }
        ), {"usage": {"prompt_tokens": 200, "completion_tokens": 80}}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    generated = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert generated.status_code == 200, generated.json()
    draft = client.get(f"/api/campaigns/{campaign['id']}/prep-drafts/{generated.json()['latest_usable_draft_id']}").json()
    block = draft["blocks"][0]
    saved = client.post(
        f"/api/campaigns/{campaign['id']}/prep-drafts/{draft['id']}/saved-prep-blocks",
        json={"blocks": [{"block_id": block["id"], "edit_version": block["edit_version"], "content_hash": block["current_content_hash"]}]},
    )
    assert saved.status_code == 200, saved.json()
    saved_block = saved.json()["saved_prep_blocks"][0]

    now = utc_now_z()
    memory_id = str(uuid.uuid4())
    recap_id = str(uuid.uuid4())
    planning_id = str(uuid.uuid4())
    with sessionmaker(bind=get_engine(migrated_settings))() as db:
        db.add(
            CampaignMemoryEntry(
                id=memory_id,
                campaign_id=campaign["id"],
                session_id=session["id"],
                source_candidate_id=None,
                source_planning_marker_id=None,
                source_proposal_option_id=None,
                title="Varos is arrested",
                body="Accepted table truth: Varos is under arrest.",
                evidence_refs_json=json.dumps([{"kind": "session_recap", "id": recap_id}]),
                tags_json="[]",
                public_safe=False,
                sensitivity_reason=None,
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            SessionRecap(
                id=recap_id,
                campaign_id=campaign["id"],
                session_id=session["id"],
                source_llm_run_id=None,
                title="Harbor recap",
                body_markdown="The party opened the harbor office scene.",
                evidence_refs_json="[]",
                public_safe=False,
                sensitivity_reason=None,
                created_at=now,
                updated_at=now,
            )
        )
        db.add(
            PlanningMarker(
                id=planning_id,
                campaign_id=campaign["id"],
                session_id=session["id"],
                scene_id=None,
                source_proposal_option_id=None,
                scope_kind="session",
                status="active",
                title="Ask about Varos",
                marker_text="Consider how Varos's arrest changes the gate scene.",
                original_marker_text=None,
                lint_warnings_json="[]",
                provenance_json=json.dumps({"kind": "manual"}),
                edited_at=None,
                edited_from_source=False,
                expires_at=None,
                canonized_at=None,
                canon_memory_entry_id=memory_id,
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()
    merged_payload = {
        "source_id": source["id"],
        "scope_kind": "session",
        "session_id": session["id"],
        "saved_prep_block_ids": [saved_block["id"]],
        "memory_ids": [memory_id],
        "recap_ids": [recap_id],
        "planning_marker_ids": [planning_id],
        "include_scoped_defaults": {"recaps": True, "planning": True},
    }
    merged = client.post(f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/preview", json=merged_payload)
    assert merged.status_code == 201, merged.json()
    merged_body = merged.json()
    buckets = merged_body["packet"]["buckets"]
    merged_item_ids["memory"] = buckets["campaign_truth_memory"][0]["merged_packet_item_id"]
    merged_item_ids["recap"] = buckets["reviewed_recaps"][0]["merged_packet_item_id"]
    merged_item_ids["planning"] = buckets["planning_markers"][0]["merged_packet_item_id"]
    merged_item_ids["diagnostic"] = buckets["merge_diagnostics"][0]["merged_packet_item_id"]

    mode["kind"] = "session"
    needs_confirmation = client.post(
        f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/{merged_body['id']}/session-prep-drafts/generate",
        json={"provider_profile_id": provider_id},
    )
    assert needs_confirmation.status_code == 409
    assert needs_confirmation.json()["error"]["code"] == "session_prep_provider_confirmation_required"
    assert needs_confirmation.json()["error"]["details"]["providerPayloadHash"]

    generated_session = client.post(
        f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/{merged_body['id']}/session-prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert generated_session.status_code == 200, generated_session.json()
    session_body = generated_session.json()
    assert session_body["latest_generation_status"] == "succeeded"
    assert session_body["latest_generation"]["generation_params"] == {}
    with sqlite3.connect(migrated_settings.db_path) as connection:
        metadata = json.loads(connection.execute("SELECT request_metadata_json FROM llm_runs WHERE id=?", (session_body["latest_generation"]["llm_run_id"],)).fetchone()[0])
    assert metadata["generation"]["configured"] == metadata["generation"]["effective"] == {}
    assert metadata["outputPolicy"] == {"maxBlocks": 12}
    assert session_body["latest_generation"]["merged_packet_hash"] == merged_body["packet_hash"]
    assert session_body["latest_generation"]["provider_view_policy_version"] == "session_prep_provider_view_policy_v1"
    assert session_body["latest_generation"]["provider_payload_hash"]
    assert session_body["latest_generation"]["rendered_prompt_hash"]
    session_draft_id = session_body["latest_usable_draft_id"]
    session_draft = client.get(f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_draft_id}")
    assert session_draft.status_code == 200, session_draft.json()
    blocks = session_draft.json()["blocks"]
    assert blocks[0]["block_type"] == "session_overview"
    assert "## Overview" in blocks[0]["current_body_markdown"]
    assert "[Varos](https://5e.tools/varos)" in blocks[0]["current_body_markdown"]
    assert blocks[0]["used_authority_labels"] == ["campaign_truth", "planning_intent"]
    assert "mixed_authority_lanes_preserve_labels" in json.dumps(blocks[0]["warnings"])
    assert any(note["authority_label"] == "planning_intent" for note in blocks[0]["authority_notes"])
    assert blocks[3]["block_type"] == "conflict_or_review_warning"
    assert "**Tension:**" in blocks[3]["generated_body_markdown"]
    assert "suggestedAction" not in json.dumps(blocks[3], ensure_ascii=False)
    run_id = session_draft.json()["llm_run_id"]
    assert client.get(f"/api/llm/runs/{run_id}").status_code == 404

    block_id = blocks[0]["id"]
    saved_session = client.post(
        f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_draft_id}/saved-session-prep-blocks",
        json={"blocks": [{"block_id": block_id, "edit_version": blocks[0]["edit_version"], "content_hash": blocks[0]["current_content_hash"]}]},
    )
    assert saved_session.status_code == 200, saved_session.json()
    saved_session_block = saved_session.json()["saved_session_prep_blocks"][0]
    assert saved_session_block["saved_session_prep_type"] == "session_overview_note"
    assert saved_session_block["status"] == "active"
    assert saved_session_block["used_authority_labels"] == ["campaign_truth", "planning_intent"]
    assert saved_session_block["lineage"]["lineage_changed_after_save"] is False
    assert saved_session_block["lineage"]["lineage_redacted_or_invalid"] is False
    assert saved_session_block["lineage"]["usable_as_saved_prep"] is True

    idempotent_session_save = client.post(
        f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_draft_id}/saved-session-prep-blocks",
        json={"blocks": [{"block_id": block_id, "edit_version": blocks[0]["edit_version"], "content_hash": blocks[0]["current_content_hash"]}]},
    )
    assert idempotent_session_save.status_code == 200, idempotent_session_save.json()
    assert idempotent_session_save.json()["saved_session_prep_blocks"][0]["id"] == saved_session_block["id"]

    edited = client.patch(
        f"/api/campaigns/{campaign['id']}/session-prep-draft-blocks/{block_id}",
        json={"title": "Edited overview", "body_markdown": "## Edited\n[stat block](https://5e.tools/stat)\nEdited [bad](javascript:alert(1)) <img src=x> body."},
    )
    assert edited.status_code == 200
    assert edited.json()["edit_version"] == 2
    assert "## Edited" in edited.json()["current_body_markdown"]
    assert "[stat block](https://5e.tools/stat)" in edited.json()["current_body_markdown"]
    assert "javascript:" not in edited.json()["current_body_markdown"]
    assert "<img" not in edited.json()["current_body_markdown"]

    changed_saved = client.get(f"/api/campaigns/{campaign['id']}/saved-session-prep-blocks/{saved_session_block['id']}")
    assert changed_saved.status_code == 200, changed_saved.json()
    assert changed_saved.json()["lineage"]["lineage_changed_after_save"] is True
    assert changed_saved.json()["lineage"]["lineage_redacted_or_invalid"] is False
    assert changed_saved.json()["lineage"]["usable_as_saved_prep"] is True
    assert changed_saved.json()["saved_title"] == "Mixed authority overview"

    archived_session_saved = client.patch(
        f"/api/campaigns/{campaign['id']}/saved-session-prep-blocks/{saved_session_block['id']}",
        json={"status": "archived"},
    )
    assert archived_session_saved.status_code == 200, archived_session_saved.json()
    assert archived_session_saved.json()["status"] == "archived"

    archived_same_version = client.post(
        f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_draft_id}/saved-session-prep-blocks",
        json={"blocks": [{"block_id": block_id, "edit_version": blocks[0]["edit_version"], "content_hash": blocks[0]["current_content_hash"]}]},
    )
    assert archived_same_version.status_code == 409
    assert archived_same_version.json()["error"]["code"] == "saved_session_prep_version_archived_no_restore"
    assert "This exact saved version was archived" in archived_same_version.json()["error"]["message"]

    saved_newer_version = client.post(
        f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_draft_id}/saved-session-prep-blocks",
        json={"blocks": [{"block_id": block_id, "edit_version": edited.json()["edit_version"], "content_hash": edited.json()["current_content_hash"]}]},
    )
    assert saved_newer_version.status_code == 200, saved_newer_version.json()
    saved_newer_block = saved_newer_version.json()["saved_session_prep_blocks"][0]
    assert saved_newer_block["id"] != saved_session_block["id"]
    assert saved_newer_block["draft_block_edit_version"] == 2
    assert saved_newer_block["saved_title"] == "Edited overview"
    assert saved_newer_block["lineage"]["usable_as_saved_prep"] is True

    active_saved_session = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/saved-session-prep-blocks")
    assert active_saved_session.status_code == 200, active_saved_session.json()
    assert [item["id"] for item in active_saved_session.json()["saved_session_prep_blocks"]] == [saved_newer_block["id"]]
    all_saved_session = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/saved-session-prep-blocks?include_archived=true")
    assert all_saved_session.status_code == 200, all_saved_session.json()
    assert {item["id"] for item in all_saved_session.json()["saved_session_prep_blocks"]} == {saved_session_block["id"], saved_newer_block["id"]}

    player_saved = client.get(
        f"/api/campaigns/{campaign['id']}/saved-session-prep-blocks/{saved_newer_block['id']}",
        headers={"x-myroll-role": "player"},
    )
    assert player_saved.status_code == 403

    mode["kind"] = "bad"
    failed = client.post(
        f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/{merged_body['id']}/session-prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert failed.status_code == 200, failed.json()
    assert failed.json()["latest_generation_status"] == "failed"
    assert failed.json()["previous_draft_preserved"] is True
    assert failed.json()["latest_usable_draft_id"] == session_draft_id
    assert failed.json()["latest_safe_error_message"] == "The provider cited merged packet items that are not valid for the block."

    dismissed = client.patch(
        f"/api/campaigns/{campaign['id']}/session-prep-draft-blocks/{blocks[1]['id']}",
        json={"status": "dismissed"},
    )
    assert dismissed.status_code == 200
    discarded = client.patch(f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_draft_id}", json={"status": "discarded"})
    assert discarded.status_code == 200
    latest_after_discard = client.get(f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/{merged_body['id']}/session-prep-drafts/latest")
    assert latest_after_discard.status_code == 200
    assert latest_after_discard.json()["latest_usable_draft_id"] is None

    player = client.get(
        f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_draft_id}",
        headers={"x-myroll-role": "player"},
    )
    assert player.status_code == 403
    deleted = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}")
    assert deleted.status_code == 204
    with sqlite3.connect(migrated_settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM saved_session_prep_blocks").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM session_prep_draft_packets").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM session_prep_draft_blocks").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM session_prep_draft_generation_runs").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM session_prep_draft_provider_confirmations").fetchone()[0] == 0
        redacted = connection.execute(
            "SELECT request_metadata_json, request_json, response_text, normalized_output_json FROM llm_runs WHERE task_kind = ?",
            ("session.prep.draft_blocks",),
        ).fetchone()
    assert redacted is not None
    assert json.loads(redacted[0])["payloadRedacted"] is True
    assert redacted[1:] == (None, None, None)
    assert "Mixed authority overview" not in json.dumps(redacted, ensure_ascii=False)


def test_prep_draft_generation_rejects_invalid_packet_and_running_duplicate(migrated_settings, monkeypatch):
    from backend.app.api import routes_llm

    client = _client(migrated_settings)
    campaign = client.post("/api/campaigns", json={"name": "Prep Draft Conflict Campaign"}).json()
    _source, _section, packet, _packet_item_id = _prep_packet_for_current_adventure_section(client, campaign["id"])

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return json.dumps({"draftBlocks": []}), {"usage": {"prompt_tokens": 1, "completion_tokens": 1}}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    with sessionmaker(bind=get_engine(migrated_settings))() as db:
        profile = db.get(LlmProviderProfile, provider_id)
        assert profile is not None
        profile_hash = routes_llm._provider_profile_hash(profile)
        db.add(
            routes_llm.PrepDraftGenerationRun(
                id=str(uuid.uuid4()),
                campaign_id=campaign["id"],
                source_id=packet["source_id"],
                packet_id=packet["id"],
                packet_hash=packet["packet_hash"],
                provider_view_schema_version=routes_llm.PREP_DRAFT_PROVIDER_VIEW_SCHEMA_VERSION,
                provider_payload_hash="payload",
                rendered_prompt_hash="prompt",
                prompt_version=routes_llm.PREP_DRAFT_PROMPT_VERSION,
                schema_version=routes_llm.PREP_DRAFT_SCHEMA_VERSION,
                provider_profile_hash=profile_hash,
                provider_locality="local",
                generation_params_json="{}",
                status="running",
                created_at=utc_now_z(),
                updated_at=utc_now_z(),
            )
        )
        db.commit()

    duplicate = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "prep_draft_generation_already_running"

    discarded_packet = client.patch(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}",
        json={"status": "discarded"},
    )
    assert discarded_packet.status_code == 200
    rejected = client.post(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}/prep-drafts/generate",
        json={"provider_profile_id": provider_id, "confirm_provider_send": True},
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] in {"prep_context_packet_discarded", "prep_context_packet_not_usable"}


def test_provider_locality_uses_url_host_not_vendor():
    from backend.app.api import routes_llm

    now = utc_now_z()
    remote_ollama = LlmProviderProfile(
        id="remote-ollama",
        label="Remote Ollama",
        vendor="ollama",
        base_url="https://llm.example.test/v1",
        model_id="fixture",
        key_source_type="none",
        key_source_ref=None,
        conformance_level="level_2_json_validated",
        capabilities_json="{}",
        created_at=now,
        updated_at=now,
    )
    loopback_custom = LlmProviderProfile(
        id="loopback-custom",
        label="Loopback Custom",
        vendor="custom",
        base_url="http://127.0.0.1:9999/v1",
        model_id="fixture",
        key_source_type="none",
        key_source_ref=None,
        conformance_level="level_2_json_validated",
        capabilities_json="{}",
        created_at=now,
        updated_at=now,
    )

    assert routes_llm._provider_locality(remote_ollama) == "remote"
    assert routes_llm._provider_locality(loopback_custom) == "local"


def test_adventure_sources_do_not_drift_into_scribe_context_or_public_safety(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    source, section = _reviewed_adventure_source(client, campaign_id, title="Vampire Baron Module")
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "The party interviewed the dock clerk about public festival permits."},
    )
    snippet = client.post(
        f"/api/campaigns/{campaign_id}/public-snippets",
        json={"title": "Festival", "body": "The public festival is visible from the dock.", "format": "markdown"},
    )
    assert snippet.status_code == 201
    assert client.post("/api/player-display/show-snippet", json={"snippet_id": snippet.json()["id"]}).status_code == 200

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Build only from table evidence."},
    )
    assert recap.status_code == 201
    branch = _build_reviewed_branch_preview(client, campaign_id=campaign_id, session_id=session_id)
    player_safe = _build_reviewed_player_safe_preview(client, campaign_id=campaign_id, session_id=session_id)

    forbidden = [
        source["id"],
        section["id"],
        source["title"],
        section["heading"],
        "Secret Gorgon Seal",
        "adventure_source",
        "adventure_source_section",
        "adventure_spine_artifact",
    ]
    for payload in (recap.json(), branch, player_safe):
        text = json.dumps(payload, ensure_ascii=False)
        for value in forbidden:
            assert value not in text

    scan = client.post(
        f"/api/campaigns/{campaign_id}/scribe/public-safety-warnings",
        json={"title": "Draft", "body_markdown": f"The players learned about {source['title']}."},
    )
    assert scan.status_code == 200
    assert any(warning["code"] == "private_reference" for warning in scan.json()["warnings"])


def test_unreviewed_context_package_cannot_run(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Aureon returned the moon-silver coin at dawn."},
    )
    called = False

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        nonlocal called
        called = True
        return "{}", {}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Build from reviewed context only."},
    )
    assert preview.status_code == 201
    assert preview.json()["review_status"] == "unreviewed"

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview.json()["id"]},
    )

    assert recap.status_code == 409
    assert recap.json()["error"]["code"] == "context_preview_unreviewed"
    assert called is False


def test_recap_verification_child_run_is_advisory(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    event = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Mira returned the moon-silver coin after dawn."},
    ).json()
    calls: list[str] = []

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        content = "\n".join(message["content"] for message in payload["messages"])
        calls.append(content)
        if "NORMALIZED RECAP BUNDLE TO REVIEW" in content:
            return (
                json.dumps({"verdict": "pass", "findings": [], "notes": ["No obvious evidence mismatch."]}),
                {"usage": {"prompt_tokens": 40, "completion_tokens": 20}},
            )
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Returned coin", "bodyMarkdown": "Mira returned the coin after dawn."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Mira returned the coin",
                            "body": "Mira returned the moon-silver coin after dawn.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": event["id"],
                                    "quote": "Mira returned the moon-silver coin after dawn.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 80, "completion_tokens": 40}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Use verifier."},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"], "verify": True},
    )
    assert recap.status_code == 200
    body = recap.json()
    assert body["verification"]["verdict"] == "pass"
    assert body["verification_run"]["task_kind"] == "session.build_recap.verify"
    assert body["verification_run"]["parent_run_id"] == body["run"]["id"]
    assert len(body["candidates"]) == 1
    assert len(calls) == 2

    with sqlite3.connect(migrated_settings.db_path) as connection:
        rows = connection.execute("select task_kind, status, parent_run_id from llm_runs order by created_at").fetchall()
    assert rows == [
        ("session.build_recap", "succeeded", None),
        ("session.build_recap.verify", "succeeded", body["run"]["id"]),
    ]


def test_recap_accepts_canonical_evidence_ref_alias_keys(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    event = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Aureon returned the moon-silver coin at dawn."},
    ).json()

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Returned coin", "bodyMarkdown": "Aureon returned the moon-silver coin."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Aureon returned the coin",
                            "body": "Aureon returned the moon-silver coin at dawn.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [
                                {
                                    "evidenceRefKind": "session_transcript_event",
                                    "evidenceRefId": event["id"],
                                    "quote": "Aureon returned the moon-silver coin at dawn.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 80, "completion_tokens": 40}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Use canonical evidence refs."},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200
    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert recap.status_code == 200
    assert len(recap.json()["candidates"]) == 1
    assert recap.json()["rejected_drafts"] == []


def test_recap_warns_on_bulgarian_uncertainty_language_in_direct_evidence(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    event = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Възможно е монетата да е прокълната."},
    ).json()

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Монетата", "bodyMarkdown": "Групата обсъди монетата."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Монетата е прокълната",
                            "body": "Монетата е прокълната.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": event["id"],
                                    "quote": "Възможно е монетата да е прокълната.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 80, "completion_tokens": 40}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Review uncertain claims."},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200
    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert recap.status_code == 200
    body = recap.json()
    assert body["rejected_drafts"] == []
    assert len(body["candidates"]) == 1
    assert "direct_evidence_quote_has_uncertainty_language" in body["candidates"][0]["normalization_warnings"]
    assert body["candidates"][0]["normalization_warning_details"][0]["matchedPhrase"] == "възможно е"


def test_evidence_hard_contract_is_independent_from_rule_pack(monkeypatch):
    from backend.app.api import routes_llm

    source_refs = [
        {
            "kind": "planning_marker",
            "id": "marker-1",
            "lane": "planning",
            "body": "GM is considering a future betrayal.",
        },
        {
            "kind": "session_transcript_event",
            "id": "event-1",
            "lane": "draft",
            "body": "Aureon returned the moon-silver coin at dawn.",
        },
    ]

    for rule_pack in (
        (),
        ({"code": "direct_evidence_quote_has_uncertainty_language", "severity": "medium", "phrase": "Aureon returned"},),
    ):
        monkeypatch.setattr(routes_llm, "DIRECT_EVIDENCE_REVIEW_WARNING_PHRASES", rule_pack)
        planning_analysis = routes_llm._evidence_ref_analysis(
            [{"kind": "planning_marker", "id": "marker-1", "quote": "GM is considering a future betrayal."}],
            source_refs,
            requires_direct_quote=True,
        )
        missing_source_analysis = routes_llm._evidence_ref_analysis(
            [{"kind": "session_transcript_event", "id": "missing-event", "quote": "Aureon returned the moon-silver coin at dawn."}],
            source_refs,
            requires_direct_quote=True,
        )
        missing_quote_analysis = routes_llm._evidence_ref_analysis(
            [{"kind": "session_transcript_event", "id": "event-1", "quote": "Aureon betrayed Mira at dawn."}],
            source_refs,
            requires_direct_quote=True,
        )

        assert "speculative_evidence_for_direct_claim" in planning_analysis["errors"]
        assert "planning_evidence_cannot_create_memory" in planning_analysis["errors"]
        assert "evidence_source_missing" in missing_source_analysis["errors"]
        assert "evidence_quote_not_found" in missing_quote_analysis["errors"]


def test_rule_pack_language_phrases_are_advisory_warnings(monkeypatch):
    from backend.app.api import routes_llm

    monkeypatch.setattr(
        routes_llm,
        "DIRECT_EVIDENCE_REVIEW_WARNING_PHRASES",
        (
            {"code": "direct_evidence_quote_has_uncertainty_language", "severity": "medium", "phrase": "may"},
            {"code": "direct_evidence_quote_has_uncertainty_language", "severity": "medium", "phrase": "възможно е"},
        ),
    )
    source_refs = [
        {
            "kind": "session_transcript_event",
            "id": "event-1",
            "lane": "draft",
            "body": "Възможно е монетата да е прокълната. The goldsmith may know more.",
        }
    ]

    bg_analysis = routes_llm._evidence_ref_analysis(
        [{"kind": "session_transcript_event", "id": "event-1", "quote": "Възможно е монетата да е прокълната."}],
        source_refs,
        requires_direct_quote=True,
    )
    en_analysis = routes_llm._evidence_ref_analysis(
        [{"kind": "session_transcript_event", "id": "event-1", "quote": "The goldsmith may know more."}],
        source_refs,
        requires_direct_quote=True,
    )
    clean_analysis = routes_llm._evidence_ref_analysis(
        [{"kind": "session_transcript_event", "id": "event-1", "quote": "монетата да е прокълната"}],
        source_refs,
        requires_direct_quote=True,
    )

    assert bg_analysis["errors"] == []
    assert en_analysis["errors"] == []
    assert clean_analysis["warnings"] == []
    assert bg_analysis["warnings"][0]["matchedPhrase"] == "възможно е"
    assert en_analysis["warnings"][0]["matchedPhrase"] == "may"


def test_public_safety_rule_pack_language_phrases_are_advisory_warnings():
    from backend.app.public_safety import scan_public_safety_text

    warnings, content_hash = scan_public_safety_text(
        title="Public warning",
        body_markdown=(
            "Mira secretly plans to leave. "
            "Unknown to the party, the true motive is hidden. "
            "Тайно Орен не подозират истинските му намерения."
        ),
        private_terms=[],
    )

    codes = {warning["code"] for warning in warnings}
    assert content_hash
    assert {"secret_language", "unknown_to_party", "true_motive", "hidden_or_unrevealed"}.issubset(codes)
    assert all(warning.get("rule_pack") == "public_safety.json" for warning in warnings if warning["code"] != "private_reference")
    assert any(warning.get("matched_phrase") == "secretly" for warning in warnings)

    bg_warnings, _ = scan_public_safety_text(title=None, body_markdown="Тайно Орен не подозират истинските му намерения.", private_terms=[])
    assert any(warning.get("matched_phrase") == "тайно" for warning in bg_warnings)


def test_public_markdown_sanitizer_strips_all_links_and_unsafe_schemes():
    from backend.app.public_safety import sanitize_public_markdown

    cleaned = sanitize_public_markdown(
        "[safe](https://example.test/path?q=1) "
        "[mail](mailto:gm@example.test) "
        "[js](javascript:alert(1)) "
        "[vb](vbscript:msgbox(1)) "
        "[file](file:///tmp/secret) "
        "[encoded](java%73cript:alert(1)) "
        "[entity](java&#x73;cript:alert(1)) "
        "[zero](\u200bjavascript:alert(1)) "
        "[nested [inner](javascript:alert(1))](https://example.test/outer) "
        "![map](https://example.test/map.png)"
    )

    assert "safe" in cleaned
    assert "mail" in cleaned
    assert "js" in cleaned
    assert "vb" in cleaned
    assert "file" in cleaned
    assert "encoded" in cleaned
    assert "entity" in cleaned
    assert "zero" in cleaned
    assert "nested inner" in cleaned
    assert "map" in cleaned
    lowered = cleaned.casefold()
    assert "javascript:" not in lowered
    assert "https://example.test" not in lowered
    assert "mailto:" not in lowered
    assert "vbscript:" not in lowered
    assert "file:" not in lowered
    assert "java%73cript" not in lowered
    assert "java&#x73;cript" not in lowered
    assert "map.png" not in lowered


def test_gm_private_markdown_sanitizer_preserves_structure_and_safe_links():
    from backend.app.markdown_safety import sanitize_gm_private_markdown

    cleaned = sanitize_gm_private_markdown(
        "## Combat\n"
        "[5e.tools stat block](https://5e.tools/bestiary.html#goblin)\n"
        "[mail](mailto:gm@example.test)\n"
        "[bad](javascript:alert(1))\n"
        "[encoded](java%73cript:alert(1))\n"
        "![map](https://example.test/map.png)\n"
        "<script>alert(1)</script><img src=x>\n"
        "## Loot"
    )

    assert "## Combat" in cleaned
    assert "## Loot" in cleaned
    assert "[5e.tools stat block](https://5e.tools/bestiary.html#goblin)" in cleaned
    assert "[mail](mailto:gm@example.test)" in cleaned
    assert "bad" in cleaned
    assert "encoded" in cleaned
    assert "map" in cleaned
    lowered = cleaned.casefold()
    assert "javascript:" not in lowered
    assert "java%73cript" not in lowered
    assert "script" not in lowered
    assert "<img" not in lowered
    assert "map.png" not in lowered


def test_chat_request_uses_generation_params_temperature():
    from backend.app.api.routes_llm import _chat_request

    profile = LlmProviderProfile(
        model_id="fixture-model", transport="chat_completions", base_url="http://local.test/v1",
        generation_params_json="{}", capabilities_json=json.dumps({"generation": {
            "model_id": "fixture-model", "transport": "chat_completions",
            "parameters": {"temperature": {"type": "number", "minimum": 0, "maximum": 2}},
        }}),
    )
    payload = _chat_request(
        profile,
        [{"role": "user", "content": "Return JSON."}],
        response_format=True,
        generation_params={"temperature": 0.7},
    )

    assert payload["temperature"] == 0.7
    assert payload["model"] == "fixture-model"
    assert payload["response_format"] == {"type": "json_object"}
    assert "maxBlocks" not in payload


def test_adventure_preview_sanitizer_allowlists_safe_link_schemes():
    from backend.app.adventure_import import sanitize_adventure_markdown_for_preview

    cleaned = sanitize_adventure_markdown_for_preview(
        "[safe](http://example.test/adventure) "
        "[js](javascript:alert(1)) "
        "[data](data:text/html,evil) "
        "[encoded](java%73cript:alert(1)) "
        "[entity](java&#x73;cript:alert(1)) "
        "[zero](\u200bjavascript:alert(1)) "
        "[nested [inner](javascript:alert(1))](https://example.test/outer) "
        "[file](file:///tmp/secret) "
        "![map](javascript:alert(1)) "
        '<img src="javascript:alert(1)">'
    )

    assert "[safe](http://example.test/adventure)" in cleaned
    for label in ("js", "data", "encoded", "entity", "zero", "file"):
        assert label in cleaned
    assert "nested inner" in cleaned
    lowered = cleaned.casefold()
    assert "javascript:" not in lowered
    assert "data:text" not in lowered
    assert "java%73cript" not in lowered
    assert "java&#x73;cript" not in lowered
    assert "file:" not in lowered
    assert "[image disabled]" in cleaned


def test_private_reference_terms_use_word_boundaries_and_minimum_length():
    from backend.app.public_safety import scan_public_safety_text

    noisy_warnings, _ = scan_public_safety_text(
        title="Public inn notice",
        body_markdown="Working at the inn with a king is ordinary public chatter.",
        private_terms=["King", "The Inn"],
    )
    assert not any(warning["code"] == "private_reference" for warning in noisy_warnings)

    exact_warnings, _ = scan_public_safety_text(
        title="Dock report",
        body_markdown="Captain Varos arrived at the east pier.",
        private_terms=["Captain Varos", "Varos"],
    )
    assert any(warning["code"] == "private_reference" for warning in exact_warnings)

    boundary_warnings, _ = scan_public_safety_text(
        title="Trade report",
        body_markdown="The Varosian market opened early.",
        private_terms=["Varos"],
    )
    assert not any(warning["code"] == "private_reference" for warning in boundary_warnings)


def _proposal_fixture(option_count: int = 3) -> dict[str, object]:
    options = []
    for index in range(option_count):
        number = index + 1
        options.append(
            {
                "title": f"Direction {number}",
                "summary": f"Short branch direction {number}.",
                "body": f"RAW PROPOSAL BODY {number}: Captain Varos betrayed the party in a draft-only future.",
                "consequences": f"Possible consequences if played {number}.",
                "whatThisReveals": f"Speculative reveal {number}.",
                "whatStaysHidden": f"Hidden thread {number}.",
                "planningMarkerText": f"GM is considering developing Captain Varos branch {number} as a political debt.",
                "proposedDelta": {"possible": f"direction-{number}"},
            }
        )
    return {"title": "Varos branch directions", "proposalOptions": options}


def _build_reviewed_branch_preview(
    client: TestClient,
    *,
    campaign_id: str,
    session_id: str | None,
    scene_id: str | None = None,
    scope_kind: str = "session",
    instruction: str = "Make Captain Varos politically costly.",
) -> dict[str, object]:
    payload: dict[str, object] = {
        "task_kind": "scene.branch_directions",
        "scope_kind": scope_kind,
        "gm_instruction": instruction,
    }
    if session_id is not None:
        payload["session_id"] = session_id
    if scene_id is not None:
        payload["scene_id"] = scene_id
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json=payload,
    )
    assert preview.status_code == 201
    body = preview.json()
    assert client.post(f"/api/llm/context-packages/{body['id']}/review").status_code == 200
    return body


def _build_reviewed_player_safe_preview(
    client: TestClient,
    *,
    campaign_id: str,
    session_id: str,
    instruction: str = "Draft a player-safe recap from curated sources.",
    include_unshown_public_snippets: bool = False,
    excluded_source_refs: list[str] | None = None,
) -> dict[str, object]:
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={
            "session_id": session_id,
            "task_kind": "session.player_safe_recap",
            "visibility_mode": "public_safe",
            "gm_instruction": instruction,
            "include_unshown_public_snippets": include_unshown_public_snippets,
            "excluded_source_refs": excluded_source_refs or [],
        },
    )
    assert preview.status_code == 201
    body = preview.json()
    assert client.post(f"/api/llm/context-packages/{body['id']}/review").status_code == 200
    return body


def test_branch_proposals_marker_context_policy_and_player_boundary(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "The party negotiated with Captain Varos at the bridge."},
    )
    player_before = client.get("/api/player-display").json()

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return json.dumps(_proposal_fixture(3)), {"usage": {"prompt_tokens": 120, "completion_tokens": 90}}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview_body = _build_reviewed_branch_preview(client, campaign_id=campaign_id, session_id=session_id)

    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": preview_body["id"]},
    )
    assert branch.status_code == 200
    branch_body = branch.json()
    detail = branch_body["proposal_set"]
    assert detail["proposal_set"]["option_count"] == 3
    assert detail["proposal_set"]["degraded"] is False
    first, second, third = detail["options"]
    assert [option["option_index"] for option in detail["options"]] == [0, 1, 2]
    assert [option["title"] for option in detail["options"]] == ["Direction 1", "Direction 2", "Direction 3"]

    selected = client.post(f"/api/proposal-options/{first['id']}/select")
    assert selected.status_code == 200
    proposal_detail = client.get(f"/api/proposal-sets/{detail['proposal_set']['id']}").json()
    statuses = {option["id"]: option["status"] for option in proposal_detail["options"]}
    assert statuses[first["id"]] == "selected"
    assert statuses[second["id"]] == "superseded"
    assert statuses[third["id"]] == "superseded"

    selected_second = client.post(f"/api/proposal-options/{second['id']}/select")
    assert selected_second.status_code == 200
    proposal_detail = client.get(f"/api/proposal-sets/{detail['proposal_set']['id']}").json()
    statuses = {option["id"]: option["status"] for option in proposal_detail["options"]}
    assert statuses[first["id"]] == "selected"
    assert statuses[second["id"]] == "selected"
    assert statuses[third["id"]] == "superseded"

    preview_without_marker = _build_reviewed_branch_preview(
        client,
        campaign_id=campaign_id,
        session_id=session_id,
        instruction="Follow up on the selected draft without adopting it.",
    )
    assert "RAW PROPOSAL BODY 1" not in preview_without_marker["rendered_prompt"]
    assert first["planning_marker_text"] not in preview_without_marker["rendered_prompt"]

    marker = client.post(
        f"/api/proposal-options/{first['id']}/create-planning-marker",
        json={"title": "Varos political debt", "marker_text": first["planning_marker_text"]},
    )
    assert marker.status_code == 200
    marker_body = marker.json()
    marker_again = client.post(
        f"/api/proposal-options/{first['id']}/create-planning-marker",
        json={"title": "Varos political debt", "marker_text": first["planning_marker_text"]},
    )
    assert marker_again.status_code == 200
    assert marker_again.json()["id"] == marker_body["id"]

    preview_with_marker = _build_reviewed_branch_preview(
        client,
        campaign_id=campaign_id,
        session_id=session_id,
        instruction="Use active planning, but do not treat drafts as canon.",
    )
    assert "GM PLANNING CONTEXT, NOT PLAYED EVENTS" in preview_with_marker["rendered_prompt"]
    assert first["planning_marker_text"] in preview_with_marker["rendered_prompt"]
    assert "RAW PROPOSAL BODY 1" not in preview_with_marker["rendered_prompt"]
    marker_refs = [ref for ref in preview_with_marker["source_refs"] if ref["kind"] == "planning_marker"]
    assert marker_refs
    assert marker_refs[0]["lane"] == "planning"

    rejected = client.post(f"/api/proposal-options/{first['id']}/reject")
    saved = client.post(f"/api/proposal-options/{first['id']}/save-for-later")
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "active_marker_exists"
    assert saved.status_code == 409
    assert saved.json()["error"]["code"] == "active_marker_exists"

    expired = client.post(f"/api/planning-markers/{marker_body['id']}/expire")
    assert expired.status_code == 200
    time_expired_marker = client.post(
        f"/api/proposal-options/{second['id']}/create-planning-marker",
        json={
            "title": "Already expired branch",
            "marker_text": second["planning_marker_text"],
            "expires_at": "2000-01-01T00:00:00Z",
        },
    )
    assert time_expired_marker.status_code == 200
    preview_after_expire = _build_reviewed_branch_preview(
        client,
        campaign_id=campaign_id,
        session_id=session_id,
        instruction="The old marker should no longer shape context.",
    )
    assert first["planning_marker_text"] not in preview_after_expire["rendered_prompt"]
    assert second["planning_marker_text"] not in preview_after_expire["rendered_prompt"]

    player_after = client.get("/api/player-display").json()
    assert player_after == player_before
    connection = sqlite3.connect(migrated_settings.db_path)
    try:
        assert connection.execute("SELECT count(*) FROM campaign_memory_entries").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM session_recaps").fetchone()[0] == 0
    finally:
        connection.close()


def test_proposal_detail_uses_stable_option_index_order(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    proposal_set_id = "11111111-1111-4111-8111-111111111111"
    now = "2026-05-04T00:00:00Z"
    with sqlite3.connect(migrated_settings.db_path) as connection:
        connection.execute(
            """
            INSERT INTO proposal_sets
                (id, campaign_id, session_id, scene_id, llm_run_id, context_package_id, task_kind, scope_kind, title, status, normalization_warnings_json, created_at, updated_at)
            VALUES (?, ?, ?, NULL, NULL, NULL, 'scene.branch_directions', 'session', 'Manual order fixture', 'proposed', '[]', ?, ?)
            """,
            (proposal_set_id, campaign_id, session_id, now, now),
        )
        for option_id, option_index, title in [
            ("99999999-9999-4999-8999-999999999999", 0, "First model option"),
            ("11111111-2222-4222-8222-222222222222", 1, "Second model option"),
            ("55555555-5555-4555-8555-555555555555", 2, "Third model option"),
        ]:
            connection.execute(
                """
                INSERT INTO proposal_options
                    (id, proposal_set_id, option_index, stable_option_key, title, summary, body, consequences, reveals, stays_hidden, proposed_delta_json, planning_marker_text, status, selected_at, canonized_at, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, '', '', '', '{}', ?, 'proposed', NULL, NULL, ?, ?)
                """,
                (
                    option_id,
                    proposal_set_id,
                    option_index,
                    f"key-{option_index}",
                    title,
                    f"Summary {option_index}",
                    f"Body {option_index}",
                    f"GM is considering option {option_index}.",
                    now,
                    now,
                ),
            )
        connection.commit()

    detail = client.get(f"/api/proposal-sets/{proposal_set_id}")
    assert detail.status_code == 200
    options = detail.json()["options"]
    assert [option["id"] for option in options] == [
        "99999999-9999-4999-8999-999999999999",
        "11111111-2222-4222-8222-222222222222",
        "55555555-5555-4555-8555-555555555555",
    ]
    assert [option["option_index"] for option in options] == [0, 1, 2]


def test_branch_repair_degraded_warnings_and_single_child_proposal_set(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "The party asked Varos for alternate routes."},
    )
    calls = {"count": 0}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        calls["count"] += 1
        if calls["count"] == 1:
            return "not json", {"usage": {"prompt_tokens": 50, "completion_tokens": 5}}
        return (
            json.dumps(
                {
                    "title": "Repaired branch directions",
                    "proposalOptions": [
                        _proposal_fixture(1)["proposalOptions"][0],  # type: ignore[index]
                        {
                            "title": "Second direction",
                            "summary": "A second valid branch.",
                            "body": "RAW PROPOSAL BODY 2: a repaired valid option.",
                            "planningMarkerText": "GM is considering developing a second repaired branch.",
                        },
                        {"title": "Malformed only"},
                    ],
                }
            ),
            {"usage": {"prompt_tokens": 100, "completion_tokens": 60}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview_body = _build_reviewed_branch_preview(client, campaign_id=campaign_id, session_id=session_id)

    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": preview_body["id"]},
    )
    assert branch.status_code == 200
    body = branch.json()
    assert body["run"]["task_kind"] == "scene.branch_directions.repair"
    assert body["proposal_set"]["proposal_set"]["option_count"] == 2
    assert body["proposal_set"]["proposal_set"]["degraded"] is True
    warning_codes = {warning["code"] for warning in body["warnings"]}
    assert {"degraded_option_count", "malformed_option_discarded"} <= warning_codes

    list_body = client.get(f"/api/campaigns/{campaign_id}/proposal-sets").json()
    assert len(list_body["proposal_sets"]) == 1
    summary = list_body["proposal_sets"][0]
    assert summary["degraded"] is True
    assert summary["has_warnings"] is True
    assert summary["repair_attempted"] is True

    connection = sqlite3.connect(migrated_settings.db_path)
    try:
        assert connection.execute("SELECT count(*) FROM proposal_sets").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM proposal_options").fetchone()[0] == 2
        rows = connection.execute(
            "SELECT task_kind, status, error_code, parent_run_id FROM llm_runs ORDER BY created_at, task_kind"
        ).fetchall()
    finally:
        connection.close()
    assert rows[0] == ("scene.branch_directions", "failed", "parse_failed", None)
    assert rows[1][0:3] == ("scene.branch_directions.repair", "succeeded", None)
    assert rows[1][3] is not None


def test_branch_requested_slot_mismatch_is_visible_warning(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Captain Varos is negotiating at the Moon Gate."},
    )

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        bundle = _proposal_fixture(3)
        bundle["proposalOptions"][1] = {
            "title": "Moon anomaly",
            "summary": "The gate becomes unstable and shows an alternate courtyard.",
            "body": "A magical echo appears in the Moon Gate and tempts the party to step through.",
            "consequences": "The ritual becomes stranger if played.",
            "whatThisReveals": "The gate has older magic.",
            "whatStaysHidden": "The origin of the echo remains unknown.",
            "planningMarkerText": "GM is considering a magical anomaly at the gate.",
        }
        return json.dumps(bundle), {"usage": {"prompt_tokens": 120, "completion_tokens": 90}}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview_body = _build_reviewed_branch_preview(
        client,
        campaign_id=campaign_id,
        session_id=session_id,
        instruction="Option 2 should be a political negotiation complication around Captain Varos and the dawn ritual.",
    )

    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": preview_body["id"]},
    )
    assert branch.status_code == 200
    body = branch.json()
    assert body["proposal_set"]["proposal_set"]["option_count"] == 3
    warning = next(item for item in body["warnings"] if item["code"] == "requested_slot_may_not_match")
    assert warning["slot"] == 2
    assert warning["reason"] == "low_requirement_overlap"
    assert "Captain Varos" in warning["requirement"]


def test_branch_repair_persistence_error_finalizes_child_run(migrated_settings, monkeypatch):
    from backend.app.api import routes_llm

    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "The party asked Varos for alternate routes."},
    )
    calls = {"count": 0}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        calls["count"] += 1
        if calls["count"] == 1:
            return "not json", {"usage": {"prompt_tokens": 50, "completion_tokens": 5}}
        return json.dumps(_proposal_fixture(1)), {"usage": {"prompt_tokens": 100, "completion_tokens": 60}}

    def fake_persist(*args, **kwargs):  # noqa: ANN002, ANN003
        raise routes_llm.api_error(500, "persist_failed", "Proposal persistence failed")

    monkeypatch.setattr(routes_llm, "_persist_proposal_set", fake_persist)
    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview_body = _build_reviewed_branch_preview(client, campaign_id=campaign_id, session_id=session_id)

    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": preview_body["id"]},
    )
    assert branch.status_code == 500
    assert branch.json()["error"]["code"] == "persist_failed"

    connection = sqlite3.connect(migrated_settings.db_path)
    try:
        assert connection.execute("SELECT count(*) FROM proposal_sets").fetchone()[0] == 0
        rows = connection.execute(
            "SELECT id, task_kind, status, error_code, parent_run_id FROM llm_runs ORDER BY created_at, task_kind"
        ).fetchall()
    finally:
        connection.close()
    parent_id = rows[0][0]
    assert rows[0][1:] == ("scene.branch_directions", "failed", "parse_failed", None)
    assert rows[1][1:] == ("scene.branch_directions.repair", "failed", "persist_failed", parent_id)


def test_planning_only_recap_candidate_is_rejected(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    scene = client.post(
        f"/api/campaigns/{campaign_id}/scenes",
        json={"title": "Bridge", "session_id": session_id},
    ).json()

    mode = {"task": "branch"}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        if mode["task"] == "branch":
            return json.dumps(_proposal_fixture(3)), {"usage": {"prompt_tokens": 120, "completion_tokens": 90}}
        content = "\n".join(message["content"] for message in payload["messages"])
        assert "GM PLANNING CONTEXT, NOT PLAYED EVENTS" in content
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Planning only", "bodyMarkdown": "A planning direction was considered."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Varos became a creditor",
                            "body": "Captain Varos became a political creditor.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [
                                {
                                    "kind": "planning_marker",
                                    "id": mode["marker_id"],
                                    "quote": mode["marker_quote"],
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 80, "completion_tokens": 40}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview_body = _build_reviewed_branch_preview(
        client,
        campaign_id=campaign_id,
        session_id=session_id,
        scene_id=scene["id"],
        scope_kind="scene",
    )
    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": preview_body["id"]},
    ).json()
    option = branch["proposal_set"]["options"][0]
    marker = client.post(
        f"/api/proposal-options/{option['id']}/create-planning-marker",
        json={"title": "Varos political debt", "marker_text": option["planning_marker_text"]},
    ).json()
    mode["marker_id"] = marker["id"]
    mode["marker_quote"] = marker["marker_text"]
    mode["task"] = "recap"

    recap_preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Do not canonize planning."},
    )
    assert recap_preview.status_code == 201
    recap_preview_body = recap_preview.json()
    assert marker["marker_text"] in recap_preview_body["rendered_prompt"]
    assert client.post(f"/api/llm/context-packages/{recap_preview_body['id']}/review").status_code == 200

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": recap_preview_body["id"]},
    )
    assert recap.status_code == 200
    body = recap.json()
    assert body["candidates"] == []
    assert "planning_evidence_cannot_create_memory" in body["rejected_drafts"][0]["errors"]


def test_linked_recap_candidate_accept_canonizes_marker_option_and_context(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    scene = client.post(
        f"/api/campaigns/{campaign_id}/scenes",
        json={"title": "Bridge", "session_id": session_id},
    ).json()

    mode: dict[str, object] = {"task": "branch"}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        if mode["task"] == "branch":
            return json.dumps(_proposal_fixture(3)), {"usage": {"prompt_tokens": 120, "completion_tokens": 90}}
        content = "\n".join(message["content"] for message in payload["messages"])
        assert f"relatedPlanningMarkerId: {mode['marker_id']}" in content
        assert "Planning marker/proposal text is provenance and context, never proof" in content
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Varos debt", "bodyMarkdown": "Captain Varos became the party's public creditor."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Varos became a public creditor",
                            "body": "Captain Varos became the party's public creditor after the bridge negotiation.",
                            "claimStrength": "directly_evidenced",
                            "relatedPlanningMarkerId": mode["marker_id"],
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": mode["event_id"],
                                    "quote": "Captain Varos became the party's public creditor after the bridge negotiation.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 100, "completion_tokens": 60}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    branch_preview = _build_reviewed_branch_preview(
        client,
        campaign_id=campaign_id,
        session_id=session_id,
        scene_id=scene["id"],
        scope_kind="scene",
    )
    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": branch_preview["id"]},
    ).json()
    option = branch["proposal_set"]["options"][1]
    marker = client.post(
        f"/api/proposal-options/{option['id']}/create-planning-marker",
        json={"title": "Varos public creditor", "marker_text": option["planning_marker_text"]},
    ).json()
    played = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={
            "session_id": session_id,
            "scene_id": scene["id"],
            "body": "Captain Varos became the party's public creditor after the bridge negotiation.",
        },
    ).json()
    mode.update({"task": "recap", "marker_id": marker["id"], "event_id": played["id"]})

    recap_preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Extract confirmed played outcomes."},
    )
    assert recap_preview.status_code == 201
    recap_preview_body = recap_preview.json()
    assert marker["marker_text"] in recap_preview_body["rendered_prompt"]
    assert client.post(f"/api/llm/context-packages/{recap_preview_body['id']}/review").status_code == 200

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": recap_preview_body["id"]},
    )
    assert recap.status_code == 200
    candidate = recap.json()["candidates"][0]
    assert candidate["source_planning_marker_id"] == marker["id"]
    assert candidate["source_proposal_option_id"] == option["id"]
    assert candidate["normalization_warnings"] == []

    accepted = client.post(f"/api/scribe/memory-candidates/{candidate['id']}/accept")
    accepted_again = client.post(f"/api/scribe/memory-candidates/{candidate['id']}/accept")
    assert accepted.status_code == 200
    assert accepted_again.status_code == 200
    entry = accepted.json()
    assert entry["id"] == accepted_again.json()["id"]
    assert entry["source_planning_marker_id"] == marker["id"]
    assert entry["source_proposal_option_id"] == option["id"]

    with sqlite3.connect(migrated_settings.db_path) as connection:
        marker_row = connection.execute(
            "SELECT status, canon_memory_entry_id FROM planning_markers WHERE id = ?",
            (marker["id"],),
        ).fetchone()
        option_row = connection.execute("SELECT status FROM proposal_options WHERE id = ?", (option["id"],)).fetchone()
        search_count = connection.execute(
            "SELECT count(*) FROM scribe_search_index WHERE source_kind = 'campaign_memory_entry' AND source_id = ?",
            (entry["id"],),
        ).fetchone()[0]
    assert marker_row == ("canonized", entry["id"])
    assert option_row == ("canonized",)
    assert search_count == 1

    future_preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Use canon, not old planning."},
    )
    assert future_preview.status_code == 201
    rendered = future_preview.json()["rendered_prompt"]
    assert marker["marker_text"] not in rendered
    assert "Captain Varos became the party's public creditor" in rendered

    recall = client.post(f"/api/campaigns/{campaign_id}/scribe/recall", json={"query": "public creditor"})
    assert recall.status_code == 200
    assert recall.json()["hits"][0]["source_kind"] == "campaign_memory_entry"


def test_recap_adds_deterministic_link_candidate_when_played_source_names_active_marker(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    scene = client.post(
        f"/api/campaigns/{campaign_id}/scenes",
        json={"title": "Auction", "session_id": session_id},
    ).json()
    mode: dict[str, object] = {"task": "branch"}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        if mode["task"] == "branch":
            return json.dumps(_proposal_fixture(3)), {"usage": {"prompt_tokens": 120, "completion_tokens": 90}}
        return (
            json.dumps(
                {
                    "privateRecap": {
                        "title": "Auction recap",
                        "bodyMarkdown": "The structured branch outcome was recorded, but the model omitted the marker-linked candidate.",
                    },
                    "memoryCandidateDrafts": [
                        {
                            "title": "The blue seal darkened",
                            "body": "The blue seal darkened at the third bell.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": mode["side_event_id"],
                                    "quote": "The blue seal darkened at the third bell.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 100, "completion_tokens": 60}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    branch_preview = _build_reviewed_branch_preview(
        client,
        campaign_id=campaign_id,
        session_id=session_id,
        scene_id=scene["id"],
        scope_kind="scene",
    )
    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": branch_preview["id"]},
    ).json()
    option = branch["proposal_set"]["options"][1]
    marker = client.post(
        f"/api/proposal-options/{option['id']}/create-planning-marker",
        json={"title": option["title"], "marker_text": option["planning_marker_text"]},
    ).json()
    played = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={
            "session_id": session_id,
            "scene_id": scene["id"],
            "body": f'Structured branch outcome: "{marker["title"]}". Mira negotiated the bridge toll in public.',
            "source": "played_branch_outcome",
        },
    ).json()
    side_event = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "scene_id": scene["id"], "body": "The blue seal darkened at the third bell."},
    ).json()
    mode.update({"task": "recap", "played_event_id": played["id"], "side_event_id": side_event["id"]})

    recap_preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Extract confirmed played outcomes."},
    ).json()
    assert marker["title"] in recap_preview["rendered_prompt"]
    assert client.post(f"/api/llm/context-packages/{recap_preview['id']}/review").status_code == 200

    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": recap_preview["id"]},
    )

    assert recap.status_code == 200
    linked = [candidate for candidate in recap.json()["candidates"] if candidate["source_planning_marker_id"] == marker["id"]]
    assert len(linked) == 1
    assert linked[0]["source_proposal_option_id"] == option["id"]
    assert "deterministic_planning_marker_candidate" in linked[0]["normalization_warnings"]
    assert linked[0]["evidence_refs"][0]["id"] == played["id"]


def test_deterministic_link_candidate_requires_structured_branch_outcome_source(migrated_settings):
    from backend.app.api import routes_llm

    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    now = utc_now_z()
    marker_id = _id()
    marker_title = "Option 2: Social blackmail with Orso"
    factory = sessionmaker(bind=get_engine(migrated_settings), autoflush=False, expire_on_commit=False)
    with factory() as db, db.begin():
        db.add(
            PlanningMarker(
                id=marker_id,
                campaign_id=campaign_id,
                session_id=session_id,
                scene_id=None,
                source_proposal_option_id=None,
                scope_kind="session",
                status="active",
                title=marker_title,
                marker_text="GM is considering Orso as a social leverage path.",
                lint_warnings_json="[]",
                provenance_json="{}",
                edited_from_source=False,
                created_at=now,
                updated_at=now,
            )
        )

    source_refs = [
        {
            "kind": "planning_marker",
            "id": marker_id,
            "relatedPlanningMarkerId": marker_id,
            "lane": "planning",
            "claimRole": "planning_intent",
            "title": marker_title,
            "body": "GM is considering Orso as a social leverage path.",
        },
        {
            "kind": "session_transcript_event",
            "id": "played-discussion-1",
            "lane": "played_evidence",
            "claimRole": "played_evidence",
            "title": "Table discussion",
            "body": f'The table discussed "{marker_title}" as a possible future route.',
            "source": "typed",
            "evidenceRefKind": "session_transcript_event",
            "evidenceRefId": "played-discussion-1",
        },
    ]

    with factory() as db:
        supplemental = routes_llm._supplemental_marker_link_candidates(
            db,
            [],
            source_refs,
            campaign_id=campaign_id,
            session_id=session_id,
        )

    assert supplemental == []


def test_corpus_context_bundle_metadata_and_prompt_sections(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    played_phrase = "PLAYED_EVIDENCE_CORPUS_5B_ALLOWED"
    scoped_note_phrase = "SCOPED_NOTE_CORPUS_5B_ALLOWED"
    private_note_phrase = "PRIVATE_PREP_NOTE_CORPUS_5B_FORBIDDEN"
    memory_phrase = "ACCEPTED_MEMORY_CORPUS_5B_ALLOWED"
    recap_phrase = "REVIEWED_RECAP_CORPUS_5B_ALLOWED"
    marker_phrase = "PLANNING_MARKER_CORPUS_5B_PLANNING_ONLY"
    proposal_phrase = "PROPOSAL_BODY_CORPUS_5B_FORBIDDEN"
    now = "2026-05-04T12:00:00Z"

    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": played_phrase},
    )
    scoped_note = client.post(
        f"/api/campaigns/{campaign_id}/notes",
        json={"session_id": session_id, "title": "Scoped note", "private_body": scoped_note_phrase},
    ).json()
    assert client.patch(f"/api/notes/{scoped_note['id']}", json={"recall_status": "scoped_recall_eligible"}).status_code == 200
    assert client.post(
        f"/api/campaigns/{campaign_id}/notes",
        json={"session_id": session_id, "title": "Private prep", "private_body": private_note_phrase},
    ).status_code == 201
    previous_session = client.post(f"/api/campaigns/{campaign_id}/sessions", json={"title": "Earlier"}).json()
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/session-recaps",
        json={"session_id": previous_session["id"], "title": "Earlier recap", "body_markdown": recap_phrase},
    )

    with sqlite3.connect(migrated_settings.db_path) as connection:
        connection.execute(
            """
            INSERT INTO campaign_memory_entries
                (id, campaign_id, session_id, source_candidate_id, title, body, evidence_refs_json, tags_json, public_safe, sensitivity_reason, created_at, updated_at)
            VALUES ('corpus-5b-memory', ?, NULL, NULL, 'Corpus memory', ?, '[]', '[]', 0, NULL, ?, ?)
            """,
            (campaign_id, memory_phrase, now, now),
        )
        connection.execute(
            """
            INSERT INTO proposal_sets
                (id, campaign_id, session_id, scene_id, llm_run_id, context_package_id, task_kind, scope_kind, title, status, normalization_warnings_json, created_at, updated_at)
            VALUES ('corpus-5b-proposal-set', ?, ?, NULL, NULL, NULL, 'scene.branch_directions', 'session', 'Proposal', 'proposed', '[]', ?, ?)
            """,
            (campaign_id, session_id, now, now),
        )
        connection.execute(
            """
            INSERT INTO proposal_options
                (id, proposal_set_id, stable_option_key, title, summary, body, consequences, reveals, stays_hidden, proposed_delta_json, planning_marker_text, status, selected_at, canonized_at, created_at, updated_at)
            VALUES ('corpus-5b-option', 'corpus-5b-proposal-set', 'opt', 'Option', 'Summary', ?, '', '', '', '{}', ?, 'selected', ?, NULL, ?, ?)
            """,
            (proposal_phrase, marker_phrase, now, now, now),
        )
        connection.execute(
            """
            INSERT INTO planning_markers
                (id, campaign_id, session_id, scene_id, source_proposal_option_id, scope_kind, status, title, marker_text, original_marker_text, lint_warnings_json, provenance_json, edited_at, edited_from_source, expires_at, created_at, updated_at)
            VALUES ('corpus-5b-marker', ?, ?, NULL, 'corpus-5b-option', 'session', 'active', 'Planning', ?, NULL, '[]', '{}', NULL, 0, NULL, ?, ?)
            """,
            (campaign_id, session_id, marker_phrase, now, now),
        )

    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Build from admissible corpus evidence."},
    )
    assert preview.status_code == 201
    body = preview.json()
    rendered = body["rendered_prompt"]
    assert body["context_options"]["corpusBundle"]["version"] == "llm5b_corpus_context_v1"
    assert body["context_options"]["corpusBundle"]["assembly"]
    dynamic_refs = [ref for ref in body["source_refs"] if not ref.get("isSyntheticScopeRef")]
    assert dynamic_refs
    assert all(ref.get("cardId") and ref.get("sourceHash") and ref.get("claimRole") for ref in dynamic_refs)
    assert any(ref.get("isSyntheticScopeRef") and ref.get("claimRole") == "scope_context" for ref in body["source_refs"])
    assert played_phrase in rendered
    assert scoped_note_phrase in rendered
    assert memory_phrase in rendered
    assert recap_phrase in rendered
    assert marker_phrase in rendered
    assert private_note_phrase not in json.dumps(body, ensure_ascii=False)
    assert proposal_phrase not in json.dumps(body, ensure_ascii=False)
    assert rendered.index("PLAYED EVIDENCE") < rendered.index(played_phrase)
    assert rendered.index("SCOPED GM NOTES ELIGIBLE FOR RECALL") < rendered.index(scoped_note_phrase)
    assert rendered.index("ACCEPTED CANON MEMORY") < rendered.index(memory_phrase)
    assert rendered.index("REVIEWED SESSION SUMMARIES") < rendered.index(recap_phrase)
    assert rendered.index("GM PLANNING INTENT, NOT PLAYED EVIDENCE") < rendered.index(marker_phrase)


def test_synthetic_scope_refs_cannot_create_memory_candidates(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "The council adjourned peacefully."},
    )

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        content = "\n".join(message["content"] for message in payload["messages"])
        campaign_match = re.search(r"### campaign:([0-9a-f-]+)", content)
        assert campaign_match
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Scope misuse", "bodyMarkdown": "The model tried to cite scope framing."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Invalid scope memory",
                            "body": "The campaign scope was misused as evidence.",
                            "claimStrength": "directly_evidenced",
                            "evidenceRefs": [{"kind": "campaign", "id": campaign_match.group(1), "quote": "Scribe Campaign"}],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 80, "completion_tokens": 40}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Reject synthetic evidence."},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200
    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert recap.status_code == 200
    assert recap.json()["candidates"] == []
    assert "synthetic_scope_ref_cannot_create_memory" in recap.json()["rejected_drafts"][0]["errors"]


def test_invalid_related_marker_link_drops_to_unlinked_candidate_with_warning(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    event = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Mira burned the false writ in front of the council."},
    ).json()

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "False writ", "bodyMarkdown": "Mira burned the false writ."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Mira burned the false writ",
                            "body": "Mira burned the false writ in front of the council.",
                            "claimStrength": "directly_evidenced",
                            "relatedPlanningMarkerId": "not-in-reviewed-context",
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": event["id"],
                                    "quote": "Mira burned the false writ in front of the council.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 80, "completion_tokens": 40}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Keep useful played facts."},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200
    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert recap.status_code == 200
    candidate = recap.json()["candidates"][0]
    assert candidate["source_planning_marker_id"] is None
    assert "planning_marker_link_ignored" in candidate["normalization_warnings"]

    accepted = client.post(f"/api/scribe/memory-candidates/{candidate['id']}/accept")
    assert accepted.status_code == 200
    assert accepted.json()["source_planning_marker_id"] is None


def test_edited_linked_candidate_requires_confirmation_and_expired_marker_blocks_accept(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    mode: dict[str, object] = {"task": "branch"}

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        if mode["task"] == "branch":
            return json.dumps(_proposal_fixture(1)), {"usage": {"prompt_tokens": 120, "completion_tokens": 90}}
        return (
            json.dumps(
                {
                    "privateRecap": {"title": "Varos debt", "bodyMarkdown": "Varos claimed a debt."},
                    "memoryCandidateDrafts": [
                        {
                            "title": "Varos claimed a debt",
                            "body": "Varos claimed a debt after the council vote.",
                            "claimStrength": "directly_evidenced",
                            "relatedPlanningMarkerId": mode["marker_id"],
                            "evidenceRefs": [
                                {
                                    "kind": "session_transcript_event",
                                    "id": mode["event_id"],
                                    "quote": "Varos claimed a debt after the council vote.",
                                }
                            ],
                        }
                    ],
                    "continuityWarnings": [],
                    "unresolvedThreads": [],
                }
            ),
            {"usage": {"prompt_tokens": 100, "completion_tokens": 60}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    branch_preview = _build_reviewed_branch_preview(client, campaign_id=campaign_id, session_id=session_id)
    branch = client.post(
        f"/api/campaigns/{campaign_id}/llm/branch-directions/build",
        json={"provider_profile_id": provider_id, "context_package_id": branch_preview["id"]},
    ).json()
    option = branch["proposal_set"]["options"][0]
    marker = client.post(
        f"/api/proposal-options/{option['id']}/create-planning-marker",
        json={"title": "Varos debt", "marker_text": option["planning_marker_text"]},
    ).json()
    event = client.post(
        f"/api/campaigns/{campaign_id}/scribe/transcript-events",
        json={"session_id": session_id, "body": "Varos claimed a debt after the council vote."},
    ).json()
    mode.update({"task": "recap", "marker_id": marker["id"], "event_id": event["id"]})

    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.build_recap", "gm_instruction": "Extract confirmed outcomes."},
    ).json()
    assert client.post(f"/api/llm/context-packages/{preview['id']}/review").status_code == 200
    recap = client.post(
        f"/api/campaigns/{campaign_id}/llm/session-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    ).json()
    candidate = recap["candidates"][0]

    edited = client.patch(
        f"/api/scribe/memory-candidates/{candidate['id']}",
        json={"body": "Varos claimed a debt, and the GM reviewed the wording."},
    )
    assert edited.status_code == 200
    missing_confirm = client.post(f"/api/scribe/memory-candidates/{candidate['id']}/accept")
    assert missing_confirm.status_code == 409
    assert missing_confirm.json()["error"]["code"] == "linked_marker_confirmation_required"

    expired = client.post(f"/api/planning-markers/{marker['id']}/expire")
    assert expired.status_code == 200
    with_confirm_after_expire = client.post(
        f"/api/scribe/memory-candidates/{candidate['id']}/accept",
        json={"confirm_linked_marker_canonization": True},
    )
    assert with_confirm_after_expire.status_code == 409
    assert with_confirm_after_expire.json()["error"]["code"] == "related_marker_not_active"
    with sqlite3.connect(migrated_settings.db_path) as connection:
        option_status = connection.execute("SELECT status FROM proposal_options WHERE id = ?", (option["id"],)).fetchone()[0]
    assert option_status != "canonized"


def test_player_safe_context_excludes_private_sources_and_stales_on_curation_change(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    private_recap_phrase = "PRIVATE_RECAP_PHRASE_DO_NOT_PROMPT"
    safe_recap_phrase = "The party publicly repaired the moon gate."
    private_memory_phrase = "PRIVATE_MEMORY_PHRASE_DO_NOT_PROMPT"
    planning_phrase = "PRIVATE_PLANNING_MARKER_DO_NOT_PROMPT"
    proposal_phrase = "PRIVATE_PROPOSAL_BODY_DO_NOT_PROMPT"
    live_phrase = "PRIVATE_LIVE_CAPTURE_DO_NOT_PROMPT"
    unshown_snippet_phrase = "UNSHOWN_MANUAL_SNIPPET_DO_NOT_PROMPT"
    shown_snippet_phrase = "Shown public clue about the moon gate."

    client.post(f"/api/campaigns/{campaign_id}/scribe/transcript-events", json={"session_id": session_id, "body": live_phrase})
    private_recap = client.post(
        f"/api/campaigns/{campaign_id}/scribe/session-recaps",
        json={"session_id": session_id, "title": "Private recap", "body_markdown": private_recap_phrase},
    ).json()
    safe_recap = client.post(
        f"/api/campaigns/{campaign_id}/scribe/session-recaps",
        json={"session_id": session_id, "title": "Safe recap", "body_markdown": safe_recap_phrase},
    ).json()
    public_toggle = client.patch(
        f"/api/scribe/session-recaps/{safe_recap['id']}/public-safety",
        json={"campaign_id": campaign_id, "public_safe": True, "sensitivity_reason": None},
    )
    assert public_toggle.status_code == 200

    now = "2026-05-04T12:00:00Z"
    with sqlite3.connect(migrated_settings.db_path) as connection:
        connection.execute(
            """
            INSERT INTO campaign_memory_entries
                (id, campaign_id, session_id, source_candidate_id, title, body, evidence_refs_json, tags_json, public_safe, sensitivity_reason, created_at, updated_at)
            VALUES (?, ?, ?, NULL, ?, ?, '[]', '[]', 0, 'private_note', ?, ?)
            """,
            ("private-memory-1", campaign_id, session_id, "Private memory", private_memory_phrase, now, now),
        )
        connection.execute(
            """
            INSERT INTO proposal_sets
                (id, campaign_id, session_id, scene_id, llm_run_id, context_package_id, task_kind, scope_kind, title, status, normalization_warnings_json, created_at, updated_at)
            VALUES ('proposal-set-private', ?, ?, NULL, NULL, NULL, 'scene.branch_directions', 'session', 'Private proposal set', 'proposed', '[]', ?, ?)
            """,
            (campaign_id, session_id, now, now),
        )
        connection.execute(
            """
            INSERT INTO proposal_options
                (id, proposal_set_id, stable_option_key, title, summary, body, consequences, reveals, stays_hidden, proposed_delta_json, planning_marker_text, status, selected_at, canonized_at, created_at, updated_at)
            VALUES ('proposal-option-private', 'proposal-set-private', 'private', 'Private option', 'Private', ?, '', '', '', '{}', 'GM is considering a private option.', 'selected', ?, NULL, ?, ?)
            """,
            (proposal_phrase, now, now, now),
        )
        connection.execute(
            """
            INSERT INTO planning_markers
                (id, campaign_id, session_id, scene_id, source_proposal_option_id, scope_kind, status, title, marker_text, original_marker_text, lint_warnings_json, provenance_json, edited_at, edited_from_source, expires_at, created_at, updated_at)
            VALUES ('planning-marker-private', ?, ?, NULL, 'proposal-option-private', 'session', 'active', 'Private plan', ?, NULL, '[]', '{}', NULL, 0, NULL, ?, ?)
            """,
            (campaign_id, session_id, planning_phrase, now, now),
        )

    unshown = client.post(
        f"/api/campaigns/{campaign_id}/public-snippets",
        json={"title": "Unshown artifact", "body": unshown_snippet_phrase, "format": "markdown"},
    )
    shown = client.post(
        f"/api/campaigns/{campaign_id}/public-snippets",
        json={"title": "Shown artifact", "body": shown_snippet_phrase, "format": "markdown"},
    )
    assert unshown.status_code == 201
    assert shown.status_code == 201
    assert client.post("/api/player-display/show-snippet", json={"snippet_id": shown.json()["id"]}).status_code == 200
    player_before = client.get("/api/player-display").json()

    preview = _build_reviewed_player_safe_preview(client, campaign_id=campaign_id, session_id=session_id)
    rendered = preview["rendered_prompt"]
    assert safe_recap_phrase in rendered
    assert shown_snippet_phrase in rendered
    assert private_recap_phrase not in rendered
    assert private_memory_phrase not in rendered
    assert planning_phrase not in rendered
    assert proposal_phrase not in rendered
    assert live_phrase not in rendered
    assert unshown_snippet_phrase not in rendered
    assert "public_snippet" in preview["source_classes"]
    preview_payload = json.dumps(preview, ensure_ascii=False)
    assert private_recap_phrase not in preview_payload
    assert private_memory_phrase not in preview_payload
    assert planning_phrase not in preview_payload
    assert proposal_phrase not in preview_payload
    assert live_phrase not in preview_payload
    assert "private-memory-1" not in preview_payload
    assert "planning-marker-private" not in preview_payload
    assert "proposal-option-private" not in preview_payload
    assert preview["context_options"]["corpusBundle"]["version"] == "llm5b_corpus_context_v1"
    assert preview["context_options"]["corpusBundle"]["trace"]["traceVisibility"] == "safe"

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return json.dumps({"publicSnippetDraft": {"title": "Safe", "bodyMarkdown": "Safe public draft."}}), {}

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    unrelated_private_note = client.post(
        f"/api/campaigns/{campaign_id}/notes",
        json={"session_id": session_id, "title": "Unrelated private note", "private_body": "PRIVATE_NOTE_AFTER_PREVIEW_DOES_NOT_STALE_PUBLIC_SAFE"},
    )
    assert unrelated_private_note.status_code == 201
    still_fresh = client.post(
        f"/api/campaigns/{campaign_id}/llm/player-safe-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert still_fresh.status_code == 200
    changed = client.patch(
        f"/api/scribe/session-recaps/{safe_recap['id']}/public-safety",
        json={"campaign_id": campaign_id, "public_safe": False, "sensitivity_reason": "private_note"},
    )
    assert changed.status_code == 200
    stale = client.post(
        f"/api/campaigns/{campaign_id}/llm/player-safe-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "context_preview_stale"
    assert stale.json()["error"]["details"][0]["reasonCode"] == "public_safe_sources_changed"
    assert client.get("/api/player-display").json() == player_before
    assert private_recap["public_safe"] is False


def test_player_safe_context_exclusion_is_independent_from_phrase_rule_pack(migrated_settings, monkeypatch):
    from backend.app import public_safety
    from backend.app.review_rule_packs import PhraseRule

    for rule_pack in (
        (),
        (
            PhraseRule(
                code="counterfactual_private_phrase",
                severity="high",
                phrase="PRIVATE_RECAP_PHRASE_DO_NOT_PROMPT",
                message="Counterfactual phrase pack must not control source eligibility.",
                languages=("test",),
                rule_pack="test_counterfactual.json",
                section="publicSafetyWarnings",
            ),
        ),
    ):
        monkeypatch.setattr(public_safety, "PUBLIC_SAFETY_WARNING_RULES", rule_pack)
        client = _client(migrated_settings)
        campaign_id, session_id = _campaign_session(client)
        private_phrase = "PRIVATE_RECAP_PHRASE_DO_NOT_PROMPT"
        safe_phrase = "The party publicly repaired the moon gate."
        client.post(f"/api/campaigns/{campaign_id}/scribe/transcript-events", json={"session_id": session_id, "body": "PRIVATE_LIVE_NOTE_DO_NOT_PROMPT"})
        private_recap = client.post(
            f"/api/campaigns/{campaign_id}/scribe/session-recaps",
            json={"session_id": session_id, "title": "Private recap", "body_markdown": private_phrase},
        )
        safe_recap = client.post(
            f"/api/campaigns/{campaign_id}/scribe/session-recaps",
            json={"session_id": session_id, "title": "Safe recap", "body_markdown": safe_phrase},
        ).json()
        assert private_recap.status_code == 201
        assert client.patch(
            f"/api/scribe/session-recaps/{safe_recap['id']}/public-safety",
            json={"campaign_id": campaign_id, "public_safe": True, "sensitivity_reason": None},
        ).status_code == 200

        preview = _build_reviewed_player_safe_preview(client, campaign_id=campaign_id, session_id=session_id)
        rendered = preview["rendered_prompt"]
        assert safe_phrase in rendered
        assert private_phrase not in rendered
        assert "PRIVATE_LIVE_NOTE_DO_NOT_PROMPT" not in rendered


def test_player_safe_run_warning_gate_snippet_creation_and_player_serializer(migrated_settings, monkeypatch):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    recap = client.post(
        f"/api/campaigns/{campaign_id}/scribe/session-recaps",
        json={"session_id": session_id, "title": "Public moon gate", "body_markdown": "The party repaired the moon gate in public."},
    ).json()
    assert client.patch(
        f"/api/scribe/session-recaps/{recap['id']}/public-safety",
        json={"campaign_id": campaign_id, "public_safe": True, "sensitivity_reason": None},
    ).status_code == 200
    player_before = client.get("/api/player-display").json()

    def fake_send_chat(profile, payload, *, timeout=60.0):  # noqa: ANN001, ARG001
        return (
            json.dumps({"publicSnippetDraft": {"title": "Moon Gate", "bodyMarkdown": "The party repaired the moon gate."}}),
            {"usage": {"prompt_tokens": 80, "completion_tokens": 20}},
        )

    provider_id = _fixture_provider(client, monkeypatch, fake_send_chat)
    preview = _build_reviewed_player_safe_preview(client, campaign_id=campaign_id, session_id=session_id)
    run = client.post(
        f"/api/campaigns/{campaign_id}/llm/player-safe-recap/build",
        json={"session_id": session_id, "provider_profile_id": provider_id, "context_package_id": preview["id"]},
    )
    assert run.status_code == 200
    run_body = run.json()
    assert run_body["public_snippet_draft"]["title"] == "Moon Gate"
    assert client.get("/api/player-display").json() == player_before
    with sqlite3.connect(migrated_settings.db_path) as connection:
        assert connection.execute("SELECT count(*) FROM public_snippets").fetchone()[0] == 0

    edited_body = "The party repaired the moon gate. Unknown to the party, this is still risky phrasing."
    scan = client.post(
        f"/api/campaigns/{campaign_id}/scribe/public-safety-warnings",
        json={"title": "Moon Gate", "body_markdown": edited_body},
    )
    assert scan.status_code == 200
    scan_body = scan.json()
    assert scan_body["ack_required"] is True
    assert any(warning["code"] == "unknown_to_party" for warning in scan_body["warnings"])

    invalid_manual = client.post(
        f"/api/campaigns/{campaign_id}/public-snippets",
        json={
            "title": "Bad provenance",
            "body": edited_body,
            "format": "markdown",
            "creation_source": "manual",
            "source_llm_run_id": run_body["run"]["id"],
        },
    )
    assert invalid_manual.status_code == 400
    assert invalid_manual.json()["error"]["code"] == "invalid_snippet_creation_source"

    without_ack = client.post(
        f"/api/campaigns/{campaign_id}/public-snippets",
        json={
            "title": "Moon Gate",
            "body": edited_body,
            "format": "markdown",
            "creation_source": "llm_scribe",
            "source_llm_run_id": run_body["run"]["id"],
            "source_draft_hash": run_body["source_draft_hash"],
            "warning_content_hash": scan_body["content_hash"],
        },
    )
    assert without_ack.status_code == 409
    assert without_ack.json()["error"]["code"] == "public_safety_ack_required"

    edited_with_markup = "# Big\n<script>alert(1)</script>\n![secret](http://image)\n[link](https://example.com)\n" + edited_body
    stale_scan_create = client.post(
        f"/api/campaigns/{campaign_id}/public-snippets",
        json={
            "title": "Moon Gate",
            "body": edited_with_markup,
            "format": "markdown",
            "creation_source": "llm_scribe",
            "source_llm_run_id": run_body["run"]["id"],
            "source_draft_hash": run_body["source_draft_hash"],
            "warning_content_hash": scan_body["content_hash"],
            "warning_ack_content_hash": scan_body["content_hash"],
        },
    )
    assert stale_scan_create.status_code == 409
    assert stale_scan_create.json()["error"]["code"] == "public_safety_scan_stale"

    rescanned = client.post(
        f"/api/campaigns/{campaign_id}/scribe/public-safety-warnings",
        json={"title": "Moon Gate", "body_markdown": edited_with_markup},
    ).json()
    created = client.post(
        f"/api/campaigns/{campaign_id}/public-snippets",
        json={
            "title": "Moon Gate",
            "body": edited_with_markup,
            "format": "markdown",
            "creation_source": "llm_scribe",
            "source_llm_run_id": run_body["run"]["id"],
            "source_draft_hash": run_body["source_draft_hash"],
            "warning_content_hash": rescanned["content_hash"],
            "warning_ack_content_hash": rescanned["content_hash"],
        },
    )
    assert created.status_code == 201
    created_body = created.json()
    assert created_body["creation_source"] == "llm_scribe"
    assert created_body["source_llm_run_id"] == run_body["run"]["id"]
    assert created_body["safety_warnings"]
    assert "matched_text" not in created_body["safety_warnings"][0]
    assert client.get("/api/player-display").json() == player_before

    patched_risky = "The party repaired the moon gate. Unknown to the party, the hidden door is still sealed."
    patch_without_scan = client.patch(
        f"/api/public-snippets/{created_body['id']}",
        json={"body": patched_risky},
    )
    assert patch_without_scan.status_code == 409
    assert patch_without_scan.json()["error"]["code"] == "public_safety_scan_stale"
    patch_scan = client.post(
        f"/api/campaigns/{campaign_id}/scribe/public-safety-warnings",
        json={"title": created_body["title"], "body_markdown": patched_risky},
    ).json()
    patch_without_ack = client.patch(
        f"/api/public-snippets/{created_body['id']}",
        json={"body": patched_risky, "warning_content_hash": patch_scan["content_hash"]},
    )
    assert patch_without_ack.status_code == 409
    assert patch_without_ack.json()["error"]["code"] == "public_safety_ack_required"

    export = client.post("/api/storage/export")
    assert export.status_code == 200
    archive_path = migrated_settings.export_dir / export.json()["archive_name"]
    with tarfile.open(archive_path, "r:gz") as archive:
        db_bytes = archive.extractfile(DB_ARCHIVE_PATH).read()  # type: ignore[union-attr]
    snapshot = migrated_settings.export_dir / "player-safe-snippet-export.sqlite3"
    snapshot.write_bytes(db_bytes)
    with sqlite3.connect(snapshot) as connection:
        exported = connection.execute(
            "SELECT creation_source, source_llm_run_id, source_draft_hash, safety_warnings_json FROM public_snippets WHERE id = ?",
            (created_body["id"],),
        ).fetchone()
    assert exported == ("manual", None, None, "[]")

    shown = client.post("/api/player-display/show-snippet", json={"snippet_id": created_body["id"]})
    assert shown.status_code == 200
    payload = shown.json()["payload"]
    assert payload["type"] == "public_snippet"
    assert "creation_source" not in payload
    assert "source_llm_run_id" not in payload
    assert "safety_warnings" not in payload
    assert "<script>" not in payload["body"]
    assert "http://image" not in payload["body"]
    assert "https://example.com" not in payload["body"]
    snippet_after_publish = client.get(f"/api/campaigns/{campaign_id}/public-snippets").json()["snippets"][0]
    assert snippet_after_publish["last_published_at"] is not None
    assert snippet_after_publish["publication_count"] == 1


def test_player_safe_empty_context_instruction_only_gate(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    weak = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"session_id": session_id, "task_kind": "session.player_safe_recap", "visibility_mode": "public_safe", "gm_instruction": "recap pls"},
    )
    strong = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={
            "session_id": session_id,
            "task_kind": "session.player_safe_recap",
            "visibility_mode": "public_safe",
            "gm_instruction": "Write a short player-facing reminder that the party rested at camp and saw dawn break.",
        },
    )
    assert weak.status_code == 400
    assert weak.json()["error"]["code"] == "public_safe_context_empty"
    assert strong.status_code == 201
    assert strong.json()["warnings"][0]["code"] == "instruction_only_public_safe_draft"


def test_public_safety_patch_requires_matching_campaign(migrated_settings):
    client = _client(migrated_settings)
    campaign_a, session_a = _campaign_session(client)
    campaign_b, _session_b = _campaign_session(client)
    recap = client.post(
        f"/api/campaigns/{campaign_a}/scribe/session-recaps",
        json={"session_id": session_a, "title": "Private recap", "body_markdown": "Private body"},
    ).json()
    rejected = client.patch(
        f"/api/scribe/session-recaps/{recap['id']}/public-safety",
        json={"campaign_id": campaign_b, "public_safe": True, "sensitivity_reason": None},
    )
    assert rejected.status_code == 404
    recaps = client.get(f"/api/campaigns/{campaign_a}/scribe/session-recaps?session_id={session_a}").json()["recaps"]
    assert recaps[0]["public_safe"] is False


def test_public_safety_patch_requires_ack_for_risky_source_text(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    recap = client.post(
        f"/api/campaigns/{campaign_id}/scribe/session-recaps",
        json={"session_id": session_id, "title": "Mira's private turn", "body_markdown": "Mira secretly plans to betray the party."},
    ).json()

    rejected = client.patch(
        f"/api/scribe/session-recaps/{recap['id']}/public-safety",
        json={"campaign_id": campaign_id, "public_safe": True, "sensitivity_reason": None},
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "public_safety_ack_required"
    detail = rejected.json()["error"]["details"][0]
    assert detail["ack_required"] is True
    assert any(warning["code"] == "secret_language" for warning in detail["warnings"])
    recaps = client.get(f"/api/campaigns/{campaign_id}/scribe/session-recaps?session_id={session_id}").json()["recaps"]
    assert recaps[0]["public_safe"] is False

    accepted = client.patch(
        f"/api/scribe/session-recaps/{recap['id']}/public-safety",
        json={
            "campaign_id": campaign_id,
            "public_safe": True,
            "sensitivity_reason": None,
            "warning_content_hash": detail["content_hash"],
            "warning_ack_content_hash": detail["content_hash"],
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["public_safe"] is True


def test_player_safe_preview_reports_source_limit_overflow(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    now = "2026-05-04T12:00:00Z"
    with sqlite3.connect(migrated_settings.db_path) as connection:
        for index in range(12):
            connection.execute(
                """
                INSERT INTO campaign_memory_entries
                    (id, campaign_id, session_id, source_candidate_id, title, body, evidence_refs_json, tags_json, public_safe, sensitivity_reason, created_at, updated_at)
                VALUES (?, ?, ?, NULL, ?, ?, '[]', '[]', 1, NULL, ?, ?)
                """,
                (
                    f"public-memory-{index}",
                    campaign_id,
                    session_id,
                    f"Public memory {index}",
                    f"Public-safe memory body {index}.",
                    now,
                    now,
                ),
            )

    preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={
            "session_id": session_id,
            "task_kind": "session.player_safe_recap",
            "visibility_mode": "public_safe",
            "gm_instruction": "Draft a concise player-safe recap from curated public-safe memory.",
        },
    )
    assert preview.status_code == 201
    body = preview.json()
    assert len([ref for ref in body["source_refs"] if ref["kind"] == "campaign_memory_entry"]) == 10
    overflow = [warning for warning in body["warnings"] if warning["code"] == "public_safe_source_limit"]
    assert overflow
    assert overflow[0]["sourceClass"] == "memory_entry"
    assert overflow[0]["included"] == 10
    assert overflow[0]["totalEligible"] == 12


def test_branch_scope_validation_and_campaign_focus_warning(migrated_settings):
    client = _client(migrated_settings)
    campaign_id, session_id = _campaign_session(client)
    scene = client.post(
        f"/api/campaigns/{campaign_id}/scenes",
        json={"title": "Bridge", "session_id": session_id},
    )
    assert scene.status_code == 201
    missing_session = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"task_kind": "scene.branch_directions", "scope_kind": "session", "gm_instruction": "Need session."},
    )
    missing_scene = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"task_kind": "scene.branch_directions", "scope_kind": "scene", "gm_instruction": "Need scene."},
    )
    campaign_preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={"task_kind": "scene.branch_directions", "scope_kind": "campaign", "gm_instruction": "ideas pls"},
    )
    scene_preview = client.post(
        f"/api/campaigns/{campaign_id}/llm/context-preview",
        json={
            "task_kind": "scene.branch_directions",
            "scope_kind": "scene",
            "scene_id": scene.json()["id"],
            "gm_instruction": "Make the bridge negotiation tense.",
        },
    )

    assert missing_session.status_code == 400
    assert missing_session.json()["error"]["code"] == "missing_session_scope"
    assert missing_scene.status_code == 400
    assert missing_scene.json()["error"]["code"] == "missing_scene_scope"
    assert campaign_preview.status_code == 201
    assert campaign_preview.json()["warnings"][0]["code"] == "campaign_scope_needs_focus"
    assert scene_preview.status_code == 201
    assert scene_preview.json()["scope_kind"] == "scene"
    assert "scene" in scene_preview.json()["source_classes"]
