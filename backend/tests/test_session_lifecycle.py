from __future__ import annotations

import sqlite3

import pytest
from alembic import command
from fastapi.testclient import TestClient

from backend.app.db.migrate import alembic_config, upgrade_head
from backend.app.factory import create_app
from backend.app.storage_export import create_export_archive, restore_export_archive


def _client(settings):
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8000")


def _campaign_session(client, name="Journal"):
    campaign = client.post("/api/campaigns", json={"name": name}).json()
    response = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "First session"})
    assert response.status_code == 201
    return campaign, response.json()


def _scene(client, campaign, session=None):
    payload = {"title": "Private scene"}
    if session:
        payload["session_id"] = session["id"]
    result = client.post(f"/api/campaigns/{campaign['id']}/scenes", json=payload)
    assert result.status_code == 201
    return result.json()


def test_session_without_scene_or_provider_can_prepare_start_finish_and_reload(migrated_settings):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    endpoint = f"/api/sessions/{session['id']}"
    before_display = client.get("/api/player-display").json()
    prep = "Личен план\n  тайна без промяна на текста  "
    assert client.patch(endpoint, json={"prep_notes": prep}).json()["prep_notes"] == prep
    started = client.post(f"{endpoint}/start", json={}).json()
    assert started["starts_at"] and started["ended_at"] is None
    runtime = client.get("/api/runtime").json()
    assert runtime["active_campaign_id"] == campaign["id"]
    assert runtime["active_session_id"] == session["id"]
    assert runtime["active_scene_id"] is None
    journal = {"recap": "Намерихме ключ.", "open_questions": "Кой го е скрил?", "resume_from": "Пред северната порта."}
    finished = client.post(f"{endpoint}/finish", json=journal).json()
    assert finished["ended_at"] and finished["prep_notes"] == prep
    assert client.get("/api/runtime").json()["active_session_id"] is None
    assert client.get("/api/player-display").json() == before_display
    persisted = _client(migrated_settings).get(f"/api/campaigns/{campaign['id']}/sessions").json()[0]
    assert all(persisted[field] == value for field, value in journal.items())
    assert persisted["prep_notes"] == prep
    # Editing an ended journal does not silently reopen it or erase omitted fields.
    edited = client.patch(endpoint, json={"title": "Second title", "recap": "Поправка"}).json()
    assert edited["ended_at"] == finished["ended_at"]
    assert edited["open_questions"] == journal["open_questions"]
    assert edited["prep_notes"] == prep
    resumed = client.post(f"{endpoint}/start", json={}).json()
    assert resumed["ended_at"] is None
    assert resumed["starts_at"] == started["starts_at"]
    assert resumed["resume_from"] == journal["resume_from"]


@pytest.mark.parametrize("other_campaign", [False, True])
def test_start_rejects_cross_scope_scene_atomically(migrated_settings, other_campaign):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    other, other_session = _campaign_session(client, "Other")
    if not other_campaign:
        other = campaign
        other_session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Other session"}).json()
    scene = _scene(client, other, other_session)
    client.post(f"/api/sessions/{other_session['id']}/start", json={"scene_id": scene["id"]})
    runtime = client.get("/api/runtime").json()
    result = client.post(f"/api/sessions/{session['id']}/start", json={"scene_id": scene["id"]})
    assert result.status_code == 400
    assert result.json()["error"]["code"] == "scene_session_mismatch"
    assert client.get("/api/runtime").json() == runtime
    saved = client.get(f"/api/campaigns/{campaign['id']}/sessions").json()
    assert next(item for item in saved if item["id"] == session["id"])["starts_at"] is None


def test_start_resume_and_finish_keep_player_snapshot_and_restore_exact_scene(migrated_settings):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    # A campaign-wide scene is compatible without losing the chosen session.
    scene = _scene(client, campaign)
    endpoint = f"/api/sessions/{session['id']}"
    result = client.post(f"{endpoint}/start", json={"scene_id": scene["id"]})
    assert result.status_code == 200
    assert result.json()["last_scene_id"] == scene["id"]
    assert client.get("/api/runtime").json()["active_session_id"] == session["id"]
    shown = client.post("/api/player-display/show-scene-title").json()
    assert shown["mode"] == "scene_title"
    client.post(f"{endpoint}/finish", json={})
    assert client.get("/api/player-display").json() == shown
    client.post("/api/runtime/clear")
    resumed = _client(migrated_settings).post(f"{endpoint}/start", json={})
    assert resumed.status_code == 200
    assert client.get("/api/runtime").json()["active_scene_id"] == scene["id"]
    assert client.get("/api/player-display").json() == shown
    # An explicit no-scene start clears remembered context as well.
    assert client.post(f"{endpoint}/start", json={"scene_id": None}).json()["last_scene_id"] is None
    assert client.get("/api/runtime").json()["active_scene_id"] is None


def test_finishing_other_session_does_not_clear_runtime_or_blackout_display(migrated_settings):
    client = _client(migrated_settings)
    _, old_session = _campaign_session(client, "Old")
    active_campaign, active_session = _campaign_session(client, "Current")
    scene = _scene(client, active_campaign, active_session)
    client.post(f"/api/sessions/{active_session['id']}/start", json={"scene_id": scene["id"]})
    runtime = client.get("/api/runtime").json()
    display = client.post("/api/player-display/show-scene-title").json()
    finished = client.post(f"/api/sessions/{old_session['id']}/finish", json={"recap": "Archived notes"})
    assert finished.status_code == 200 and finished.json()["ended_at"]
    assert client.get("/api/runtime").json() == runtime
    assert client.get("/api/player-display").json() == display


def test_starting_another_session_remembers_prior_play_scene(migrated_settings):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    first_scene = _scene(client, campaign, session)
    later_scene = _scene(client, campaign, session)
    other_campaign, other_session = _campaign_session(client, "Other game")
    client.post(f"/api/sessions/{session['id']}/start", json={"scene_id": first_scene["id"]})
    client.post("/api/runtime/activate-scene", json={"scene_id": later_scene["id"]})
    client.post(f"/api/sessions/{other_session['id']}/start", json={})
    resumed = client.post(f"/api/sessions/{session['id']}/start", json={})
    assert resumed.status_code == 200
    assert resumed.json()["last_scene_id"] == later_scene["id"]
    assert client.get("/api/runtime").json()["active_scene_id"] == later_scene["id"]


def test_finish_remembers_explicit_private_working_scene_without_publishing_it(migrated_settings):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    first = _scene(client, campaign, session)
    selected_later = _scene(client, campaign, session)
    endpoint = f"/api/sessions/{session['id']}"
    client.post(f"{endpoint}/start", json={"scene_id": first["id"]})
    shown = client.post("/api/player-display/show-scene-title").json()
    finished = client.post(f"{endpoint}/finish", json={"scene_id": selected_later["id"], "recap": "Stopped here"})
    assert finished.status_code == 200
    assert finished.json()["last_scene_id"] == selected_later["id"]
    assert client.get("/api/player-display").json() == shown
    resumed = client.post(f"{endpoint}/start", json={})
    assert resumed.json()["last_scene_id"] == selected_later["id"]
    assert client.get("/api/runtime").json()["active_scene_id"] == selected_later["id"]
    assert client.get("/api/player-display").json() == shown
    # Explicit null is a deliberate no-scene resume point.
    assert client.post(f"{endpoint}/finish", json={"scene_id": None}).json()["last_scene_id"] is None


@pytest.mark.parametrize("other_campaign", [False, True])
def test_finish_rejects_foreign_working_scene_atomically(migrated_settings, other_campaign):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    if other_campaign:
        other, other_session = _campaign_session(client, "Other")
    else:
        other = campaign
        other_session = client.post(f"/api/campaigns/{campaign['id']}/sessions", json={"title": "Other"}).json()
    wrong_scene = _scene(client, other, other_session)
    endpoint = f"/api/sessions/{session['id']}"
    started = client.post(f"{endpoint}/start", json={}).json()
    runtime = client.get("/api/runtime").json()
    rejected = client.post(f"{endpoint}/finish", json={"scene_id": wrong_scene["id"], "recap": "Must not save"})
    assert rejected.status_code == 400
    assert client.get("/api/runtime").json() == runtime
    persisted = next(row for row in client.get(f"/api/campaigns/{campaign['id']}/sessions").json() if row["id"] == session["id"])
    assert persisted == started


def test_session_journal_roundtrips_through_export_restore(migrated_settings, tmp_path):
    client = _client(migrated_settings)
    campaign, session = _campaign_session(client)
    scene = _scene(client, campaign, session)
    endpoint = f"/api/sessions/{session['id']}"
    client.post(f"{endpoint}/start", json={"scene_id": scene["id"]})
    client.patch(endpoint, json={"prep_notes": "Prep preserved"})
    expected = client.post(f"{endpoint}/finish", json={"recap": "Actual events", "open_questions": "A?", "resume_from": "Gate"}).json()
    artifact = create_export_archive(migrated_settings)
    restored = restore_export_archive(artifact.path, tmp_path / "restored")
    with sqlite3.connect(restored / "myroll.dev.sqlite3") as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute("SELECT * FROM sessions WHERE id = ?", (session["id"],)).fetchone()
        assert all(row[field] == expected[field] for field in ("prep_notes", "recap", "open_questions", "resume_from", "last_scene_id", "starts_at", "ended_at"))
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_additive_journal_migration_preserves_existing_sessions(test_settings):
    command.upgrade(alembic_config(test_settings), "20260506_0031")
    with sqlite3.connect(test_settings.db_path) as connection:
        connection.execute("INSERT INTO campaigns VALUES (?, ?, ?, ?, ?)", ("c", "Old campaign", None, "before", "before"))
        connection.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?)", ("s", "c", "Existing session", "start", "end", "created", "updated"))
    upgrade_head(test_settings)
    with sqlite3.connect(test_settings.db_path) as connection:
        assert connection.execute("SELECT title, starts_at, ended_at, prep_notes, recap, open_questions, resume_from, last_scene_id FROM sessions WHERE id='s'").fetchone() == ("Existing session", "start", "end", "", "", "", "", None)
