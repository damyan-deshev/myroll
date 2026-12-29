from __future__ import annotations

import asyncio
import hashlib
import io
import json
import subprocess
import sys
import uuid
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from backend.app.bundled_assets import BundledAssetPackError, clear_bundled_pack_cache, load_bundled_packs
from backend.app.db.engine import get_engine
from backend.app.db.models import (
    AdventureDependencyCard,
    AdventureDependencyGenerationScope,
    AdventureProgressEvent,
    AdventureProgressOverlay,
    AdventureProgressPin,
    AdventureSource,
    AdventureSourceSection,
    AdventureSpineArtifact,
    AdventureSpineArtifactInput,
    Asset,
    CampaignMap,
    CustomFieldDefinition,
    CustomFieldValue,
    Entity,
    Note,
    PartyTrackerConfig,
    PartyTrackerField,
    PartyTrackerMember,
    PlayerDisplayRuntime,
    PrepContextPacket,
    PublicSnippet,
    SceneMap,
    SceneMapFogMask,
    SceneMapToken,
    ScribeCorpusCard,
    WorkspaceWidget,
)
from backend.app.db.seed import DEMO_CAMPAIGN_ID, DEMO_SCENE_ID, DEMO_SEED_VERSION
from backend.app.factory import ADVENTURE_MULTIPART_UPLOAD_BYTES, create_app
from backend.app.time import utc_now_z
from backend.app.workspace_defaults import DEFAULT_WORKSPACE_WIDGETS


def _client(settings) -> TestClient:  # noqa: ANN001
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8000")


def _create_campaign(client: TestClient, name: str = "Night Roads") -> dict:
    response = client.post("/api/campaigns", json={"name": name, "description": "A test campaign"})
    assert response.status_code == 201
    return response.json()


def _create_session(client: TestClient, campaign_id: str, title: str = "Session Alpha") -> dict:
    response = client.post(f"/api/campaigns/{campaign_id}/sessions", json={"title": title})
    assert response.status_code == 201
    return response.json()


def _create_scene(
    client: TestClient,
    campaign_id: str,
    title: str = "Dockside Ambush",
    session_id: str | None = None,
) -> dict:
    payload = {"title": title, "summary": "A test scene"}
    if session_id is not None:
        payload["session_id"] = session_id
    response = client.post(f"/api/campaigns/{campaign_id}/scenes", json=payload)
    assert response.status_code == 201
    return response.json()


def _image_bytes(fmt: str = "PNG", size: tuple[int, int] = (64, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, color=(80, 130, 170)).save(buffer, format=fmt)
    return buffer.getvalue()


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _write_fixture_bundled_pack(scan_root: Path, *, pack_id: str = "fixture_battle_maps", asset_id: str = "fixture_ruins_entry") -> dict:
    pack_dir = scan_root / pack_id
    category_dir = pack_dir / "ruins" / "entry"
    category_dir.mkdir(parents=True)
    image_path = category_dir / "entry.webp"
    image_content = _image_bytes("WEBP", (32, 32))
    image_path.write_bytes(image_content)
    checksum = hashlib.sha256(image_content).hexdigest()
    grid = {
        "type": "square",
        "cols": 2,
        "rows": 2,
        "feetPerCell": 5,
        "pxPerCell": 16,
        "offsetX": 1,
        "offsetY": 2,
    }
    category_key = "ruins_entry"
    manifest = {
        "schemaVersion": 1,
        "packId": pack_id,
        "title": "Fixture Battle Maps",
        "assetCount": 1,
        "categories": [
            {
                "categoryKey": category_key,
                "categoryPath": "ruins/entry",
                "acceptedCount": 1,
            }
        ],
        "assets": [
            {
                "id": asset_id,
                "title": "Fixture Ruins Entry",
                "file": "ruins/entry/entry.webp",
                "collection": "Fixture Collection",
                "categoryKey": category_key,
                "categoryLabel": "Entry",
                "categoryPath": "ruins/entry",
                "image": {"width": 32, "height": 32, "gridless": True},
                "grid": grid,
                "checksum": {"sha256": checksum},
                "tags": ["fixture", "ruins"],
                "curation": {},
                "provenance": {},
            }
        ],
    }
    taxonomy = {
        "schemaVersion": 1,
        "collections": {
            "fixture": {
                "groups": {
                    "ruins": {
                        "categories": [
                            {
                                "categoryKey": category_key,
                                "label": "Entry",
                                "path": "ruins/entry",
                            }
                        ]
                    }
                }
            }
        },
    }
    category = {
        "schemaVersion": 1,
        "categoryKey": category_key,
        "grid": grid,
        "assets": [{"id": asset_id, "file": "entry.webp"}],
    }
    _write_json(pack_dir / "manifest.json", manifest)
    _write_json(pack_dir / "taxonomy.json", taxonomy)
    _write_json(category_dir / "category.json", category)
    return {
        "pack_dir": pack_dir,
        "manifest_path": pack_dir / "manifest.json",
        "taxonomy_path": pack_dir / "taxonomy.json",
        "category_path": category_dir / "category.json",
        "image_path": image_path,
        "pack_id": pack_id,
        "asset_id": asset_id,
    }


def _upload_image(
    client: TestClient,
    campaign_id: str,
    *,
    filename: str = "handout.png",
    content: bytes | None = None,
    content_type: str = "image/png",
    kind: str = "handout_image",
    visibility: str = "public_displayable",
    name: str = "Storm Gate",
) -> dict:
    response = client.post(
        f"/api/campaigns/{campaign_id}/assets/upload",
        data={
            "kind": kind,
            "visibility": visibility,
            "name": name,
            "tags": "clue, gate",
        },
        files={"file": (filename, content or _image_bytes(), content_type)},
    )
    assert response.status_code == 201
    return response.json()


def _create_map(client: TestClient, campaign_id: str, asset_id: str, name: str = "Ship Deck") -> dict:
    response = client.post(f"/api/campaigns/{campaign_id}/maps", json={"asset_id": asset_id, "name": name})
    assert response.status_code == 201
    return response.json()


def _assign_scene_map(
    client: TestClient,
    campaign_id: str,
    scene_id: str,
    map_id: str,
    *,
    is_active: bool = False,
) -> dict:
    response = client.post(
        f"/api/campaigns/{campaign_id}/scenes/{scene_id}/maps",
        json={"map_id": map_id, "is_active": is_active, "player_fit_mode": "fit", "player_grid_visible": True},
    )
    assert response.status_code == 201
    return response.json()


def test_health_reports_db_ok_and_z_timestamp(seeded_settings):
    response = _client(seeded_settings).get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["schema_version"] == "20261230_0035"
    assert body["db_path"].endswith("myroll.test.sqlite3")
    assert not body["db_path"].startswith("/")
    assert body["time"].endswith("Z")


def test_local_request_boundary_rejects_bad_host_and_cross_site_unsafe_requests(seeded_settings):
    client = _client(seeded_settings)

    assert client.get("/health").status_code == 200

    bad_host = client.get("/health", headers={"host": "evil.test"})
    assert bad_host.status_code == 400

    cross_site = client.post(
        "/api/player-display/blackout",
        headers={"origin": "https://evil.test", "sec-fetch-site": "cross-site"},
    )
    assert cross_site.status_code == 403
    assert cross_site.json()["error"]["code"] == "cross_site_request_rejected"

    no_browser_headers = client.post("/api/player-display/blackout")
    assert no_browser_headers.status_code == 200

    vite_origin = client.post(
        "/api/player-display/blackout",
        headers={"origin": "http://127.0.0.1:5173", "sec-fetch-site": "same-site"},
    )
    assert vite_origin.status_code == 200


def test_meta_reports_seed_and_schema(seeded_settings):
    response = _client(seeded_settings).get("/api/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["app"] == "myroll"
    assert body["version"] == "dev"
    assert body["schema_version"] == "20261230_0035"
    assert body["seed_version"] == DEMO_SEED_VERSION
    assert body["db_path"].endswith("myroll.test.sqlite3")
    assert not body["db_path"].startswith("/")


def test_storage_status_reports_shortened_paths_and_artifacts(seeded_settings):
    client = _client(seeded_settings)
    backup = client.post("/api/storage/backup")
    assert backup.status_code == 200
    export = client.post("/api/storage/export")
    assert export.status_code == 200

    response = client.get("/api/storage/status")

    assert response.status_code == 200
    body = response.json()
    assert body["profile"] in {"dev", "demo"}
    assert body["db_path"].endswith("myroll.test.sqlite3")
    assert body["asset_dir"].endswith("assets")
    assert body["backup_dir"].endswith("backups")
    assert body["export_dir"].endswith("exports")
    assert not body["db_path"].startswith("/")
    assert body["db_size_bytes"] > 0
    assert body["latest_backup"]["archive_name"].endswith(".sqlite3")
    assert body["latest_backup"]["created_at"].endswith("Z")
    assert body["latest_export"]["archive_name"].endswith(".export.tar.gz")
    assert body["latest_export"]["download_url"].startswith("/api/storage/exports/")
    assert body["schema_version"] == "20261230_0035"
    assert body["seed_version"] == DEMO_SEED_VERSION
    assert body["private_demo_name_map_active"] is False


def test_storage_export_download_uses_safe_archive_names(seeded_settings):
    client = _client(seeded_settings)
    artifact = client.post("/api/storage/export").json()

    response = client.get(artifact["download_url"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/gzip")

    invalid = client.get("/api/storage/exports/../myroll.bad.export.tar.gz")
    assert invalid.status_code == 404


def test_campaigns_and_scenes_read_seeded_data(seeded_settings):
    client = _client(seeded_settings)
    campaigns = client.get("/api/campaigns")
    assert campaigns.status_code == 200
    assert len(campaigns.json()) == 1
    assert campaigns.json()[0]["id"] == DEMO_CAMPAIGN_ID
    assert campaigns.json()[0]["created_at"].endswith("Z")

    campaign = client.get(f"/api/campaigns/{DEMO_CAMPAIGN_ID}")
    assert campaign.status_code == 200
    assert campaign.json()["name"] == "Demo Campaign: Ship Ambush"

    scenes = client.get(f"/api/campaigns/{DEMO_CAMPAIGN_ID}/scenes")
    assert scenes.status_code == 200
    assert len(scenes.json()) == 1
    assert scenes.json()[0]["title"] == "Ship Ambush"
    assert scenes.json()[0]["created_at"].endswith("Z")


def test_create_campaign_session_and_scene_returns_created_resources(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "  Witchlight Gothic Trauma Edition  ")
    assert campaign["name"] == "Witchlight Gothic Trauma Edition"
    assert campaign["created_at"].endswith("Z")

    session = _create_session(client, campaign["id"], "  Opening Night  ")
    assert session["campaign_id"] == campaign["id"]
    assert session["title"] == "Opening Night"
    assert session["created_at"].endswith("Z")

    scene = _create_scene(client, campaign["id"], "  Lantern Bridge  ", session["id"])
    assert scene["campaign_id"] == campaign["id"]
    assert scene["session_id"] == session["id"]
    assert scene["title"] == "Lantern Bridge"
    assert scene["created_at"].endswith("Z")

    sessions = client.get(f"/api/campaigns/{campaign['id']}/sessions")
    assert sessions.status_code == 200
    assert sessions.json()[0]["id"] == session["id"]


def test_scene_creation_rejects_session_from_another_campaign(seeded_settings):
    client = _client(seeded_settings)
    campaign_a = _create_campaign(client, "Campaign A")
    campaign_b = _create_campaign(client, "Campaign B")
    session = _create_session(client, campaign_a["id"])

    response = client.post(
        f"/api/campaigns/{campaign_b['id']}/scenes",
        json={"title": "Wrong Home", "session_id": session["id"]},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "session_campaign_mismatch"


def test_runtime_activation_endpoints_return_current_runtime(seeded_settings):
    client = _client(seeded_settings)

    initial = client.get("/api/runtime")
    assert initial.status_code == 200
    assert initial.json()["active_campaign_id"] is None

    campaign = client.post(
        "/api/runtime/activate-campaign",
        json={"campaign_id": DEMO_CAMPAIGN_ID},
    )
    assert campaign.status_code == 200
    assert campaign.json()["active_campaign_id"] == DEMO_CAMPAIGN_ID
    assert campaign.json()["active_campaign_name"] == "Demo Campaign: Ship Ambush"
    assert campaign.json()["updated_at"].endswith("Z")

    scene = client.post("/api/runtime/activate-scene", json={"scene_id": DEMO_SCENE_ID})
    assert scene.status_code == 200
    assert scene.json()["active_campaign_id"] == DEMO_CAMPAIGN_ID
    assert scene.json()["active_scene_id"] == DEMO_SCENE_ID
    assert scene.json()["active_scene_title"] == "Ship Ambush"
    assert scene.json()["active_session_title"] == "Session 001: Cold Open"


def test_activate_session_preserves_scene_only_for_same_session(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client)
    session_a = _create_session(client, campaign["id"], "Session A")
    session_b = _create_session(client, campaign["id"], "Session B")
    scene = _create_scene(client, campaign["id"], "Scene A", session_a["id"])

    activated_scene = client.post("/api/runtime/activate-scene", json={"scene_id": scene["id"]})
    assert activated_scene.status_code == 200
    assert activated_scene.json()["active_scene_id"] == scene["id"]

    same_session = client.post("/api/runtime/activate-session", json={"session_id": session_a["id"]})
    assert same_session.status_code == 200
    assert same_session.json()["active_scene_id"] == scene["id"]

    other_session = client.post("/api/runtime/activate-session", json={"session_id": session_b["id"]})
    assert other_session.status_code == 200
    assert other_session.json()["active_session_id"] == session_b["id"]
    assert other_session.json()["active_scene_id"] is None


def test_invalid_activate_scene_does_not_partially_mutate_runtime(seeded_settings):
    client = _client(seeded_settings)
    before = client.post("/api/runtime/activate-campaign", json={"campaign_id": DEMO_CAMPAIGN_ID}).json()

    response = client.post("/api/runtime/activate-scene", json={"scene_id": str(uuid.uuid4())})
    after = client.get("/api/runtime").json()

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "scene_not_found"
    assert after == before


def test_clear_runtime_nulls_ids_and_returns_runtime(seeded_settings):
    client = _client(seeded_settings)
    client.post("/api/runtime/activate-scene", json={"scene_id": DEMO_SCENE_ID})

    response = client.post("/api/runtime/clear")

    assert response.status_code == 200
    body = response.json()
    assert body["active_campaign_id"] is None
    assert body["active_session_id"] is None
    assert body["active_scene_id"] is None
    assert body["updated_at"].endswith("Z")


def test_player_display_default_state_and_blackout(seeded_settings):
    client = _client(seeded_settings)

    initial = client.get("/api/player-display")
    assert initial.status_code == 200
    body = initial.json()
    assert body["mode"] == "blackout"
    assert body["title"] is None
    assert body["payload"] == {}
    assert body["revision"] == 1
    assert body["identify_revision"] == 0
    assert body["updated_at"].endswith("Z")

    blackout = client.post("/api/player-display/blackout")
    assert blackout.status_code == 200
    assert blackout.json()["mode"] == "blackout"
    assert blackout.json()["title"] is None
    assert blackout.json()["revision"] == 2


def test_player_display_intermission_uses_runtime_context(seeded_settings):
    client = _client(seeded_settings)
    client.post("/api/runtime/activate-scene", json={"scene_id": DEMO_SCENE_ID})

    response = client.post("/api/player-display/intermission")

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "intermission"
    assert body["title"] == "Intermission"
    assert body["subtitle"] == "Session 001: Cold Open"
    assert body["active_campaign_id"] == DEMO_CAMPAIGN_ID
    assert body["active_scene_id"] == DEMO_SCENE_ID
    assert body["revision"] == 2


def test_player_display_show_scene_title_uses_active_runtime_without_mutating_it(seeded_settings):
    client = _client(seeded_settings)
    before = client.post("/api/runtime/activate-scene", json={"scene_id": DEMO_SCENE_ID}).json()

    response = client.post("/api/player-display/show-scene-title")
    after = client.get("/api/runtime").json()

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "scene_title"
    assert body["title"] == "Ship Ambush"
    assert body["subtitle"] == "Session 001: Cold Open"
    assert body["active_scene_id"] == DEMO_SCENE_ID
    assert body["revision"] == 2
    assert after == before


def test_player_display_show_scene_title_explicit_scene_does_not_mutate_app_runtime(seeded_settings):
    client = _client(seeded_settings)
    campaign_a = _create_campaign(client, "Campaign A")
    campaign_b = _create_campaign(client, "Campaign B")
    session_a = _create_session(client, campaign_a["id"], "Session A")
    session_b = _create_session(client, campaign_b["id"], "Session B")
    scene_a = _create_scene(client, campaign_a["id"], "Scene A", session_a["id"])
    scene_b = _create_scene(client, campaign_b["id"], "Scene B", session_b["id"])
    before = client.post("/api/runtime/activate-scene", json={"scene_id": scene_a["id"]}).json()

    response = client.post("/api/player-display/show-scene-title", json={"scene_id": scene_b["id"]})
    after = client.get("/api/runtime").json()

    assert response.status_code == 200
    assert response.json()["title"] == "Scene B"
    assert response.json()["active_campaign_id"] == campaign_b["id"]
    assert after == before


def test_player_display_show_scene_title_errors_use_envelope(seeded_settings):
    client = _client(seeded_settings)

    missing_active = client.post("/api/player-display/show-scene-title")
    missing_scene = client.post("/api/player-display/show-scene-title", json={"scene_id": str(uuid.uuid4())})
    invalid_body = client.post("/api/player-display/show-scene-title", json={"scene_id": "not-a-uuid"})

    assert missing_active.status_code == 400
    assert missing_active.json()["error"]["code"] == "active_scene_required"
    assert missing_scene.status_code == 404
    assert missing_scene.json()["error"]["code"] == "scene_not_found"
    assert invalid_body.status_code == 422
    assert invalid_body.json()["error"]["code"] == "validation_error"


def test_player_display_identify_only_changes_identify_fields(seeded_settings):
    client = _client(seeded_settings)
    client.post("/api/runtime/activate-scene", json={"scene_id": DEMO_SCENE_ID})
    scene_title = client.post("/api/player-display/show-scene-title").json()

    identified = client.post("/api/player-display/identify")

    assert identified.status_code == 200
    body = identified.json()
    assert body["mode"] == "scene_title"
    assert body["title"] == scene_title["title"]
    assert body["subtitle"] == scene_title["subtitle"]
    assert body["revision"] == scene_title["revision"]
    assert body["identify_revision"] == scene_title["identify_revision"] + 1
    assert body["identify_until"].endswith("Z")
    assert body["updated_at"].endswith("Z")


def test_asset_upload_derives_metadata_from_validated_image(seeded_settings):
    client = _client(seeded_settings)
    asset = _upload_image(
        client,
        DEMO_CAMPAIGN_ID,
        filename="murder.exe",
        content=_image_bytes("PNG", (64, 40)),
        content_type="application/x-msdownload",
    )

    assert asset["mime_type"] == "image/png"
    assert asset["width"] == 64
    assert asset["height"] == 40
    assert asset["original_filename"] == "murder.exe"
    assert asset["visibility"] == "public_displayable"
    assert asset["tags"] == ["clue", "gate"]
    assert not asset["relative_path"].startswith("/")
    assert (seeded_settings.asset_dir / asset["relative_path"]).exists()
    assert asset["created_at"].endswith("Z")

    listed = client.get(f"/api/campaigns/{DEMO_CAMPAIGN_ID}/assets")
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == asset["id"]

    webp = _upload_image(
        client,
        DEMO_CAMPAIGN_ID,
        filename="display.webp",
        content=_image_bytes("WEBP", (18, 12)),
        content_type="image/webp",
        name="WebP Display",
    )
    assert webp["mime_type"] == "image/webp"
    assert webp["width"] == 18


def test_asset_upload_duplicate_uses_content_addressed_blob(seeded_settings):
    client = _client(seeded_settings)
    content = _image_bytes("PNG", (19, 23))

    first = _upload_image(client, DEMO_CAMPAIGN_ID, filename="first.png", content=content, name="First")
    second = _upload_image(client, DEMO_CAMPAIGN_ID, filename="second.png", content=content, name="Second")

    assert first["checksum"] == second["checksum"]
    assert first["relative_path"] == second["relative_path"]
    assert second["original_filename"] == "second.png"
    assert (seeded_settings.asset_dir / second["relative_path"]).read_bytes() == content


def test_asset_upload_rejects_symlink_shard_directory(seeded_settings, tmp_path):
    client = _client(seeded_settings)
    content = b""
    shard = seeded_settings.asset_dir / "missing"
    for width in range(21, 40):
        candidate = _image_bytes("PNG", (width, 17))
        checksum = hashlib.sha256(candidate).hexdigest()
        candidate_shard = seeded_settings.asset_dir / checksum[:2]
        if not candidate_shard.exists():
            content = candidate
            shard = candidate_shard
            break
    assert content

    escape_dir = tmp_path / "escape"
    escape_dir.mkdir()
    shard.symlink_to(escape_dir, target_is_directory=True)

    response = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/assets/upload",
        data={"kind": "handout_image", "visibility": "private"},
        files={"file": ("portrait.png", content, "image/png")},
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "asset_directory_invalid"
    assert not any(escape_dir.iterdir())


def test_asset_import_path_endpoint_is_not_public(seeded_settings, tmp_path):
    source = tmp_path / "source.jpeg"
    source.write_bytes(_image_bytes("JPEG", (32, 24)))
    client = _client(seeded_settings)

    response = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/assets/import-path",
        json={
            "source_path": str(source),
            "kind": "scene_image",
            "visibility": "private",
            "name": "Copied Scene",
            "tags": ["scene", "copy"],
        },
    )

    assert response.status_code == 404


def test_asset_import_rejects_unsupported_large_and_decompression_bomb_inputs(seeded_settings, monkeypatch):
    client = _client(seeded_settings)

    unsupported = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/assets/upload",
        data={"kind": "handout_image", "visibility": "public_displayable"},
        files={"file": ("note.txt", b"not an image", "image/png")},
    )
    assert unsupported.status_code == 400
    assert unsupported.json()["error"]["code"] == "invalid_image"

    too_large = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/assets/upload",
        data={"kind": "handout_image", "visibility": "public_displayable"},
        files={"file": ("large.png", b"x" * (25 * 1024 * 1024 + 1), "image/png")},
    )
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "asset_too_large"

    from backend.app import asset_store

    monkeypatch.setattr(asset_store, "MAX_IMAGE_PIXELS", 100)
    monkeypatch.setattr(asset_store.Image, "MAX_IMAGE_PIXELS", 100)
    too_many_pixels = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/assets/upload",
        data={"kind": "handout_image", "visibility": "public_displayable"},
        files={"file": ("bomb.png", _image_bytes("PNG", (11, 10)), "image/png")},
    )
    assert too_many_pixels.status_code == 413
    assert too_many_pixels.json()["error"]["code"] == "image_too_large"


def test_committed_production_bundled_pack_validates(seeded_settings):
    clear_bundled_pack_cache()
    packs = load_bundled_packs(seeded_settings)
    pack = next((item for item in packs if item.id == "myroll_battle_maps_production_v1"), None)

    assert pack is not None
    assert pack.asset_count == 608
    assert pack.category_count == 25
    assert pack.maps[0].path.is_file()
    assert pack.maps[0].grid.px_per_cell > 0


@pytest.mark.parametrize(
    ("case", "expected_code"),
    [
        ("traversal", "bundled_pack_invalid"),
        ("checksum", "bundled_asset_checksum_mismatch"),
        ("dimensions", "bundled_asset_invalid_image"),
        ("category", "bundled_category_invalid"),
    ],
)
def test_bundled_pack_fixture_validation_rejects_invalid_packs(seeded_settings, tmp_path, case, expected_code):
    scan_root = tmp_path / case
    paths = _write_fixture_bundled_pack(scan_root)
    if case == "traversal":
        manifest = json.loads(paths["manifest_path"].read_text(encoding="utf-8"))
        manifest["assets"][0]["file"] = "../escape.webp"
        _write_json(paths["manifest_path"], manifest)
    elif case == "checksum":
        manifest = json.loads(paths["manifest_path"].read_text(encoding="utf-8"))
        manifest["assets"][0]["checksum"]["sha256"] = "0" * 64
        _write_json(paths["manifest_path"], manifest)
    elif case == "dimensions":
        image_content = _image_bytes("WEBP", (64, 32))
        paths["image_path"].write_bytes(image_content)
        manifest = json.loads(paths["manifest_path"].read_text(encoding="utf-8"))
        manifest["assets"][0]["checksum"]["sha256"] = hashlib.sha256(image_content).hexdigest()
        _write_json(paths["manifest_path"], manifest)
    elif case == "category":
        category = json.loads(paths["category_path"].read_text(encoding="utf-8"))
        category["categoryKey"] = "wrong_category"
        _write_json(paths["category_path"], category)

    clear_bundled_pack_cache()
    settings = replace(seeded_settings, bundled_asset_pack_dirs=(scan_root,))
    with pytest.raises(BundledAssetPackError) as error:
        load_bundled_packs(settings)
    assert error.value.code == expected_code


def test_bundled_catalog_endpoints_list_fixture_pack(seeded_settings, tmp_path):
    scan_root = tmp_path / "packs"
    fixture = _write_fixture_bundled_pack(scan_root)
    settings = replace(seeded_settings, bundled_asset_pack_dirs=(scan_root,))
    clear_bundled_pack_cache()
    client = _client(settings)

    packs = client.get("/api/bundled-asset-packs")
    maps = client.get(f"/api/bundled-asset-packs/{fixture['pack_id']}/maps")
    missing = client.get("/api/bundled-asset-packs/missing/maps")

    assert packs.status_code == 200
    assert packs.json() == [
        {
            "id": fixture["pack_id"],
            "title": "Fixture Battle Maps",
            "asset_count": 1,
            "category_count": 1,
            "collections": ["Fixture Collection"],
        }
    ]
    assert maps.status_code == 200
    assert maps.json()[0]["id"] == fixture["asset_id"]
    assert maps.json()[0]["grid"]["px_per_cell"] == 16
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "bundled_pack_not_found"

    # Gallery preview reads a validated manifest item without importing it or publishing.
    display_before = client.get("/api/player-display").json()
    preview_url = f"/api/bundled-asset-packs/{fixture['pack_id']}/maps/{fixture['asset_id']}/preview"
    preview = client.get(preview_url)
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "image/webp"
    assert preview.content == fixture["image_path"].read_bytes()
    assert client.get(f"/api/bundled-asset-packs/{fixture['pack_id']}/maps/missing/preview").status_code == 404
    assert client.get("/api/player-display").json() == display_before

    # Cached manifest paths must still be contained if the local file was replaced.
    outside = tmp_path / "private.webp"
    outside.write_bytes(b"private data")
    fixture["image_path"].unlink()
    fixture["image_path"].symlink_to(outside)
    assert client.get(preview_url).status_code == 404


def test_add_bundled_map_to_campaign_is_idempotent_and_player_blob_gated(seeded_settings, tmp_path):
    scan_root = tmp_path / "packs"
    fixture = _write_fixture_bundled_pack(scan_root)
    settings = replace(seeded_settings, bundled_asset_pack_dirs=(scan_root,))
    clear_bundled_pack_cache()
    client = _client(settings)

    first = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/bundled-maps",
        json={"pack_id": fixture["pack_id"], "asset_id": fixture["asset_id"]},
    )
    assert first.status_code == 201
    body = first.json()
    assert body["created_asset"] is True
    assert body["created_map"] is True
    assert body["asset"]["kind"] == "map_image"
    assert body["asset"]["visibility"] == "public_displayable"
    assert body["map"]["grid_enabled"] is True
    assert body["map"]["grid_size_px"] == 16
    assert body["map"]["grid_offset_x"] == 1
    assert body["map"]["grid_offset_y"] == 2

    gated = client.get(f"/api/player-display/assets/{body['asset']['id']}/blob")
    assert gated.status_code == 404
    assert gated.json()["error"]["code"] == "player_display_asset_not_active"

    repeat = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/bundled-maps",
        json={"pack_id": fixture["pack_id"], "asset_id": fixture["asset_id"]},
    )
    assert repeat.status_code == 201
    assert repeat.json()["asset"]["id"] == body["asset"]["id"]
    assert repeat.json()["map"]["id"] == body["map"]["id"]
    assert repeat.json()["created_asset"] is False
    assert repeat.json()["created_map"] is False

    scene_map = _assign_scene_map(client, DEMO_CAMPAIGN_ID, DEMO_SCENE_ID, body["map"]["id"], is_active=True)
    shown = client.post("/api/player-display/show-map", json={"scene_map_id": scene_map["id"]})
    assert shown.status_code == 200
    assert shown.json()["payload"]["asset_id"] == body["asset"]["id"]

    blob = client.get(f"/api/player-display/assets/{body['asset']['id']}/blob")
    assert blob.status_code == 200
    assert blob.content == (settings.asset_dir / body["asset"]["relative_path"]).read_bytes()


def test_batch_asset_upload_reports_partial_success_and_creates_maps(seeded_settings):
    client = _client(seeded_settings)
    response = client.post(
        f"/api/campaigns/{DEMO_CAMPAIGN_ID}/assets/upload-batch",
        data={"kind": "map_image", "visibility": "public_displayable", "tags": "batch", "auto_create_maps": "true"},
        files=[
            ("files", ("good.png", _image_bytes("PNG", (48, 32)), "image/png")),
            ("files", ("bad.png", b"not an image", "image/png")),
        ],
    )

    assert response.status_code == 201
    results = response.json()["results"]
    assert [item["filename"] for item in results] == ["good.png", "bad.png"]
    assert results[0]["asset"]["kind"] == "map_image"
    assert results[0]["map"]["asset_id"] == results[0]["asset"]["id"]
    assert results[0]["error"] is None
    assert results[1]["asset"] is None
    assert results[1]["map"] is None
    assert results[1]["error"]["code"] == "invalid_image"


def test_token_image_assets_are_accepted_and_usable_for_map_tokens(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Token Image Campaign")
    scene = _create_scene(client, campaign["id"], "Token Image Scene")
    token_asset = _upload_image(client, campaign["id"], kind="token_image", visibility="public_displayable", name="Ghoul Token")
    map_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Ghoul Room")
    campaign_map = _create_map(client, campaign["id"], map_asset["id"], "Ghoul Room")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)

    response = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={
            "name": "Ghoul",
            "visibility": "player_visible",
            "label_visibility": "player_visible",
            "shape": "portrait",
            "asset_id": token_asset["id"],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["token"]["asset_id"] == token_asset["id"]
    assert body["token"]["asset_name"] == "Ghoul Token"


def test_duplicate_asset_imports_create_distinct_rows_with_shared_blob(seeded_settings):
    client = _client(seeded_settings)
    content = _image_bytes("PNG", (20, 20))

    first = _upload_image(client, DEMO_CAMPAIGN_ID, content=content, name="First")
    second = _upload_image(client, DEMO_CAMPAIGN_ID, content=content, name="Second")

    assert first["id"] != second["id"]
    assert first["checksum"] == second["checksum"]
    assert first["relative_path"] == second["relative_path"]


def test_show_image_updates_public_display_without_mutating_app_runtime(seeded_settings):
    client = _client(seeded_settings)
    before = client.post("/api/runtime/activate-scene", json={"scene_id": DEMO_SCENE_ID}).json()
    asset = _upload_image(client, DEMO_CAMPAIGN_ID)

    response = client.post(
        "/api/player-display/show-image",
        json={"asset_id": asset["id"], "caption": "Visible clue", "fit_mode": "fill"},
    )
    after = client.get("/api/runtime").json()

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "image"
    assert body["title"] == asset["name"]
    assert body["payload"]["type"] == "image"
    assert body["payload"]["asset_id"] == asset["id"]
    assert body["payload"]["asset_url"] == f"/api/player-display/assets/{asset['id']}/blob"
    assert body["payload"]["mime_type"] == "image/png"
    assert body["payload"]["caption"] == "Visible clue"
    assert body["payload"]["fit_mode"] == "fill"
    assert body["revision"] == 2
    assert after == before

    blob = client.get(f"/api/player-display/assets/{asset['id']}/blob")
    assert blob.status_code == 200
    assert blob.headers["content-type"].startswith("image/png")
    assert blob.content == (seeded_settings.asset_dir / asset["relative_path"]).read_bytes()


def test_private_and_inactive_assets_are_not_publicly_served(seeded_settings):
    client = _client(seeded_settings)
    private_asset = _upload_image(client, DEMO_CAMPAIGN_ID, visibility="private", name="Private")
    public_asset = _upload_image(client, DEMO_CAMPAIGN_ID, visibility="public_displayable", name="Public")
    inactive_asset = _upload_image(client, DEMO_CAMPAIGN_ID, visibility="public_displayable", name="Inactive")

    show_private = client.post("/api/player-display/show-image", json={"asset_id": private_asset["id"]})
    assert show_private.status_code == 400
    assert show_private.json()["error"]["code"] == "asset_not_public_displayable"

    client.post("/api/player-display/show-image", json={"asset_id": public_asset["id"]})
    inactive_blob = client.get(f"/api/player-display/assets/{inactive_asset['id']}/blob")
    assert inactive_blob.status_code == 404
    assert inactive_blob.json()["error"]["code"] == "player_display_asset_not_active"


def test_public_blob_endpoint_rejects_missing_blob_and_path_escape(seeded_settings):
    client = _client(seeded_settings)
    asset = _upload_image(client, DEMO_CAMPAIGN_ID)
    client.post("/api/player-display/show-image", json={"asset_id": asset["id"]})
    (seeded_settings.asset_dir / asset["relative_path"]).unlink()

    missing = client.get(f"/api/player-display/assets/{asset['id']}/blob")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "asset_blob_not_found"

    engine = get_engine(seeded_settings)
    now = utc_now_z()
    escape_asset_id = str(uuid.uuid4())
    with engine.begin() as connection:
        connection.execute(
            insert(Asset).values(
                id=escape_asset_id,
                campaign_id=DEMO_CAMPAIGN_ID,
                kind="handout_image",
                visibility="public_displayable",
                name="Escape",
                mime_type="image/png",
                byte_size=10,
                checksum="abc",
                relative_path="../escape.png",
                original_filename="escape.png",
                width=10,
                height=10,
                duration_ms=None,
                tags_json="[]",
                created_at=now,
                updated_at=now,
            )
        )
        connection.execute(
            PlayerDisplayRuntime.__table__.update().values(
                mode="image",
                payload_json=json.dumps({"type": "image", "asset_id": escape_asset_id}),
                revision=99,
                updated_at=now,
            )
        )

    escaped = client.get(f"/api/player-display/assets/{escape_asset_id}/blob")
    assert escaped.status_code == 500
    assert escaped.json()["error"]["code"] == "asset_path_invalid"
    assert str(seeded_settings.asset_dir) not in escaped.text


def test_map_creation_requires_map_image_asset_and_campaign_match(seeded_settings):
    client = _client(seeded_settings)
    campaign_a = _create_campaign(client, "Map Campaign A")
    campaign_b = _create_campaign(client, "Map Campaign B")
    handout = _upload_image(client, campaign_a["id"], kind="handout_image", name="Handout")
    map_asset = _upload_image(client, campaign_a["id"], kind="map_image", name="Harbor Map")

    wrong_kind = client.post(f"/api/campaigns/{campaign_a['id']}/maps", json={"asset_id": handout["id"]})
    cross_campaign = client.post(f"/api/campaigns/{campaign_b['id']}/maps", json={"asset_id": map_asset["id"]})
    created = client.post(f"/api/campaigns/{campaign_a['id']}/maps", json={"asset_id": map_asset["id"]})

    assert wrong_kind.status_code == 400
    assert wrong_kind.json()["error"]["code"] == "asset_not_map_image"
    assert cross_campaign.status_code == 400
    assert cross_campaign.json()["error"]["code"] == "asset_campaign_mismatch"
    assert created.status_code == 201
    body = created.json()
    assert body["asset_id"] == map_asset["id"]
    assert body["asset_url"] == f"/api/assets/{map_asset['id']}/blob"
    assert body["width"] == map_asset["width"]
    assert body["height"] == map_asset["height"]
    assert body["grid_color"] == "#FFFFFF"
    assert body["created_at"].endswith("Z")


def test_scene_map_assignment_validates_campaign_and_active_invariant(seeded_settings):
    client = _client(seeded_settings)
    campaign_a = _create_campaign(client, "Scene Map A")
    campaign_b = _create_campaign(client, "Scene Map B")
    scene_a = _create_scene(client, campaign_a["id"], "Scene A")
    scene_b = _create_scene(client, campaign_b["id"], "Scene B")
    asset_a = _upload_image(client, campaign_a["id"], kind="map_image", name="Map A")
    asset_b = _upload_image(client, campaign_b["id"], kind="map_image", name="Map B")
    map_a = _create_map(client, campaign_a["id"], asset_a["id"], "Map A")
    map_b = _create_map(client, campaign_b["id"], asset_b["id"], "Map B")

    wrong_scene = client.post(
        f"/api/campaigns/{campaign_a['id']}/scenes/{scene_b['id']}/maps",
        json={"map_id": map_a["id"]},
    )
    wrong_map = client.post(
        f"/api/campaigns/{campaign_a['id']}/scenes/{scene_a['id']}/maps",
        json={"map_id": map_b["id"]},
    )

    assert wrong_scene.status_code == 400
    assert wrong_scene.json()["error"]["code"] == "scene_campaign_mismatch"
    assert wrong_map.status_code == 400
    assert wrong_map.json()["error"]["code"] == "map_campaign_mismatch"

    scene_map_a = _assign_scene_map(client, campaign_a["id"], scene_a["id"], map_a["id"], is_active=True)
    second_asset = _upload_image(client, campaign_a["id"], kind="map_image", name="Map A2")
    second_map = _create_map(client, campaign_a["id"], second_asset["id"], "Map A2")
    scene_map_b = _assign_scene_map(client, campaign_a["id"], scene_a["id"], second_map["id"], is_active=True)
    listed = client.get(f"/api/campaigns/{campaign_a['id']}/scenes/{scene_a['id']}/maps").json()

    assert scene_map_a["is_active"] is True
    assert scene_map_b["is_active"] is True
    assert [item["id"] for item in listed if item["is_active"]] == [scene_map_b["id"]]
    assert any(item["id"] == scene_map_a["id"] and item["is_active"] is False for item in listed)


def test_scene_map_activation_switches_active_map_transactionally(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Activation Campaign")
    scene = _create_scene(client, campaign["id"], "Activation Scene")
    asset_a = _upload_image(client, campaign["id"], kind="map_image", name="Activation A")
    asset_b = _upload_image(client, campaign["id"], kind="map_image", name="Activation B")
    map_a = _create_map(client, campaign["id"], asset_a["id"], "Activation A")
    map_b = _create_map(client, campaign["id"], asset_b["id"], "Activation B")
    scene_map_a = _assign_scene_map(client, campaign["id"], scene["id"], map_a["id"])
    scene_map_b = _assign_scene_map(client, campaign["id"], scene["id"], map_b["id"])

    activate_a = client.post(f"/api/scene-maps/{scene_map_a['id']}/activate")
    activate_b = client.post(f"/api/scene-maps/{scene_map_b['id']}/activate")
    listed = client.get(f"/api/campaigns/{campaign['id']}/scenes/{scene['id']}/maps").json()

    assert activate_a.status_code == 200
    assert activate_a.json()["is_active"] is True
    assert activate_b.status_code == 200
    assert activate_b.json()["is_active"] is True
    assert [item["id"] for item in listed if item["is_active"]] == [scene_map_b["id"]]


def test_patch_map_grid_validates_and_normalizes_settings(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Grid Campaign")
    asset = _upload_image(client, campaign["id"], kind="map_image", name="Grid Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Grid Map")

    response = client.patch(
        f"/api/maps/{campaign_map['id']}/grid",
        json={
            "grid_enabled": True,
            "grid_size_px": 40,
            "grid_offset_x": -3.5,
            "grid_offset_y": 9.25,
            "grid_color": "#abc",
            "grid_opacity": 0.5,
        },
    )
    bad_color = client.patch(f"/api/maps/{campaign_map['id']}/grid", json={"grid_color": "url(javascript:bad)"})
    bad_size = client.patch(f"/api/maps/{campaign_map['id']}/grid", json={"grid_size_px": 3})
    bad_offset = client.patch(f"/api/maps/{campaign_map['id']}/grid", json={"grid_offset_x": "NaN"})

    assert response.status_code == 200
    body = response.json()
    assert body["grid_enabled"] is True
    assert body["grid_color"] == "#AABBCC"
    assert body["grid_offset_x"] == -3.5
    assert body["grid_opacity"] == 0.5
    assert bad_color.status_code == 400
    assert bad_color.json()["error"]["code"] == "invalid_grid_color"
    assert bad_size.status_code == 422
    assert bad_size.json()["error"]["code"] == "validation_error"
    assert bad_offset.status_code == 400
    assert bad_offset.json()["error"]["code"] == "invalid_grid_offset"


def test_show_map_empty_body_uses_active_runtime_scene_and_active_scene_map(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Public Map Campaign")
    scene = _create_scene(client, campaign["id"], "Public Map Scene")
    asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Public Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Public Map")
    client.patch(
        f"/api/maps/{campaign_map['id']}/grid",
        json={"grid_enabled": True, "grid_size_px": 32, "grid_color": "#123456", "grid_opacity": 0.4},
    )
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    before_runtime = client.post("/api/runtime/activate-scene", json={"scene_id": scene["id"]}).json()

    response = client.post("/api/player-display/show-map")
    after_runtime = client.get("/api/runtime").json()

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "map"
    assert body["title"] == "Public Map"
    assert body["active_scene_id"] == scene["id"]
    assert body["payload"]["type"] == "map"
    assert body["payload"]["scene_map_id"] == scene_map["id"]
    assert body["payload"]["map_id"] == campaign_map["id"]
    assert body["payload"]["asset_id"] == asset["id"]
    assert body["payload"]["asset_url"] == f"/api/player-display/assets/{asset['id']}/blob"
    assert body["payload"]["grid"]["visible"] is True
    assert body["payload"]["grid"]["size_px"] == 32
    assert body["payload"]["grid"]["color"] == "#123456"
    assert "relative_path" not in json.dumps(body["payload"])
    assert response.json()["updated_at"].endswith("Z")
    assert after_runtime == before_runtime

    blob = client.get(f"/api/player-display/assets/{asset['id']}/blob")
    assert blob.status_code == 200
    assert blob.headers["content-type"].startswith("image/png")


def test_show_map_explicit_scene_map_does_not_mutate_runtime_or_active_scene_map(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Explicit Map Campaign")
    scene_a = _create_scene(client, campaign["id"], "Active Runtime Scene")
    scene_b = _create_scene(client, campaign["id"], "Presented Scene")
    asset_a = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Runtime Map")
    asset_b = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Presented Map")
    map_a = _create_map(client, campaign["id"], asset_a["id"], "Runtime Map")
    map_b = _create_map(client, campaign["id"], asset_b["id"], "Presented Map")
    active_scene_map = _assign_scene_map(client, campaign["id"], scene_a["id"], map_a["id"], is_active=True)
    explicit_scene_map = _assign_scene_map(client, campaign["id"], scene_b["id"], map_b["id"], is_active=False)
    before_runtime = client.post("/api/runtime/activate-scene", json={"scene_id": scene_a["id"]}).json()

    response = client.post("/api/player-display/show-map", json={"scene_map_id": explicit_scene_map["id"]})
    after_runtime = client.get("/api/runtime").json()
    listed_scene_b = client.get(f"/api/campaigns/{campaign['id']}/scenes/{scene_b['id']}/maps").json()
    listed_scene_a = client.get(f"/api/campaigns/{campaign['id']}/scenes/{scene_a['id']}/maps").json()

    assert response.status_code == 200
    assert response.json()["payload"]["scene_map_id"] == explicit_scene_map["id"]
    assert response.json()["active_scene_id"] == scene_b["id"]
    assert after_runtime == before_runtime
    assert all(item["is_active"] is False for item in listed_scene_b)
    assert [item["id"] for item in listed_scene_a if item["is_active"]] == [active_scene_map["id"]]


def test_show_map_rejects_missing_active_scene_map_private_asset_and_missing_blob(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Map Error Campaign")
    scene = _create_scene(client, campaign["id"], "Map Error Scene")
    client.post("/api/runtime/activate-scene", json={"scene_id": scene["id"]})

    missing_active_map = client.post("/api/player-display/show-map")
    assert missing_active_map.status_code == 400
    assert missing_active_map.json()["error"]["code"] == "active_scene_map_required"

    private_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="private", name="Private Map")
    private_map = _create_map(client, campaign["id"], private_asset["id"], "Private Map")
    private_scene_map = _assign_scene_map(client, campaign["id"], scene["id"], private_map["id"], is_active=True)
    private_response = client.post("/api/player-display/show-map", json={"scene_map_id": private_scene_map["id"]})
    assert private_response.status_code == 400
    assert private_response.json()["error"]["code"] == "asset_not_public_displayable"

    public_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Missing Blob Map")
    public_map = _create_map(client, campaign["id"], public_asset["id"], "Missing Blob Map")
    public_scene_map = _assign_scene_map(client, campaign["id"], scene["id"], public_map["id"], is_active=True)
    (seeded_settings.asset_dir / public_asset["relative_path"]).unlink()
    missing_blob = client.post("/api/player-display/show-map", json={"scene_map_id": public_scene_map["id"]})
    invalid_scene_map = client.post("/api/player-display/show-map", json={"scene_map_id": str(uuid.uuid4())})

    assert missing_blob.status_code == 404
    assert missing_blob.json()["error"]["code"] == "asset_blob_not_found"
    assert invalid_scene_map.status_code == 404
    assert invalid_scene_map.json()["error"]["code"] == "scene_map_not_found"


def test_public_blob_endpoint_serves_only_active_map_asset(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Blob Map Campaign")
    scene = _create_scene(client, campaign["id"], "Blob Map Scene")
    active_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Active Map")
    inactive_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Inactive Map")
    active_map = _create_map(client, campaign["id"], active_asset["id"], "Active Map")
    inactive_map = _create_map(client, campaign["id"], inactive_asset["id"], "Inactive Map")
    active_scene_map = _assign_scene_map(client, campaign["id"], scene["id"], active_map["id"], is_active=True)
    _assign_scene_map(client, campaign["id"], scene["id"], inactive_map["id"], is_active=False)

    shown = client.post("/api/player-display/show-map", json={"scene_map_id": active_scene_map["id"]})
    active_blob = client.get(f"/api/player-display/assets/{active_asset['id']}/blob")
    inactive_blob = client.get(f"/api/player-display/assets/{inactive_asset['id']}/blob")

    assert shown.status_code == 200
    assert active_blob.status_code == 200
    assert active_blob.content == (seeded_settings.asset_dir / active_asset["relative_path"]).read_bytes()
    assert inactive_blob.status_code == 404
    assert inactive_blob.json()["error"]["code"] == "player_display_asset_not_active"


def test_entities_fields_party_projection_and_public_sanitizer(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Party Campaign")
    portrait = _upload_image(client, campaign["id"], kind="npc_portrait", visibility="public_displayable", name="Party Portrait")
    private_portrait = _upload_image(client, campaign["id"], kind="npc_portrait", visibility="private", name="Private Portrait")

    public_pc = client.post(
        f"/api/campaigns/{campaign['id']}/entities",
        json={
            "kind": "pc",
            "name": "Aria Vell",
            "display_name": "Aria",
            "visibility": "public_known",
            "portrait_asset_id": portrait["id"],
            "tags": ["secret-tag"],
            "notes": "PRIVATE PARTY NOTE",
        },
    )
    private_pc = client.post(
        f"/api/campaigns/{campaign['id']}/entities",
        json={"kind": "pc", "name": "Hidden PC", "visibility": "private", "portrait_asset_id": private_portrait["id"]},
    )
    npc = client.post(f"/api/campaigns/{campaign['id']}/entities", json={"kind": "npc", "name": "Not A PC"})
    level = client.post(
        f"/api/campaigns/{campaign['id']}/custom-fields",
        json={"key": "level", "label": "Level", "field_type": "number", "applies_to": ["pc"], "public_by_default": True},
    )
    hp = client.post(
        f"/api/campaigns/{campaign['id']}/custom-fields",
        json={"key": "hp", "label": "HP", "field_type": "resource", "applies_to": ["pc"], "public_by_default": True},
    )
    secret = client.post(
        f"/api/campaigns/{campaign['id']}/custom-fields",
        json={"key": "secret", "label": "Secret", "field_type": "long_text", "applies_to": ["pc"], "public_by_default": False},
    )
    values = client.patch(
        f"/api/entities/{public_pc.json()['id']}/field-values",
        json={"values": {"level": 5, "hp": {"current": 22, "max": 31}, "secret": "PRIVATE FIELD"}},
    )

    bad_roster = client.patch(
        f"/api/campaigns/{campaign['id']}/party-tracker",
        json={"member_ids": [npc.json()["id"]]},
    )
    party = client.patch(
        f"/api/campaigns/{campaign['id']}/party-tracker",
        json={
            "layout": "standard",
            "member_ids": [public_pc.json()["id"], private_pc.json()["id"]],
            "fields": [
                {"field_definition_id": level.json()["id"], "public_visible": True},
                {"field_definition_id": hp.json()["id"], "public_visible": True},
                {"field_definition_id": secret.json()["id"], "public_visible": False},
            ],
        },
    )
    shown = client.post("/api/player-display/show-party", json={"campaign_id": campaign["id"]})
    display = shown.json()
    public_blob = client.get(f"/api/player-display/assets/{portrait['id']}/blob")
    private_blob = client.get(f"/api/player-display/assets/{private_portrait['id']}/blob")

    assert public_pc.status_code == 201
    assert private_pc.status_code == 201
    assert npc.status_code == 201
    assert level.status_code == 201
    assert hp.status_code == 201
    assert secret.status_code == 201
    assert values.status_code == 200
    assert bad_roster.status_code == 400
    assert bad_roster.json()["error"]["code"] == "party_member_must_be_pc"
    assert party.status_code == 200
    assert [member["entity_id"] for member in party.json()["members"]] == [public_pc.json()["id"], private_pc.json()["id"]]
    assert shown.status_code == 200
    assert display["mode"] == "party"
    assert display["payload"]["type"] == "party"
    assert len(display["payload"]["cards"]) == 1
    card = display["payload"]["cards"][0]
    assert card["display_name"] == "Aria"
    assert card["portrait_url"] == f"/api/player-display/assets/{portrait['id']}/blob"
    assert {field["key"] for field in card["fields"]} == {"level", "hp"}
    serialized = json.dumps(display)
    assert "PRIVATE PARTY NOTE" not in serialized
    assert "secret-tag" not in serialized
    assert "PRIVATE FIELD" not in serialized
    assert "Hidden PC" not in serialized
    assert public_blob.status_code == 200
    assert private_blob.status_code == 404


def test_combat_tracker_public_initiative_projection_is_sanitized(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Combat Campaign")
    session = _create_session(client, campaign["id"], "Combat Session")
    scene = _create_scene(client, campaign["id"], "Combat Scene", session["id"])
    public_portrait = _upload_image(client, campaign["id"], kind="npc_portrait", visibility="public_displayable", name="Aria Portrait")
    private_portrait = _upload_image(client, campaign["id"], kind="npc_portrait", visibility="private", name="Secret Portrait")
    public_pc = client.post(
        f"/api/campaigns/{campaign['id']}/entities",
        json={
            "kind": "pc",
            "name": "Aria Vell",
            "display_name": "Aria",
            "visibility": "public_known",
            "portrait_asset_id": public_portrait["id"],
            "tags": ["private-tag"],
            "notes": "PRIVATE ENTITY NOTE",
        },
    ).json()
    private_portrait_pc = client.post(
        f"/api/campaigns/{campaign['id']}/entities",
        json={"kind": "pc", "name": "Private Portrait PC", "visibility": "public_known", "portrait_asset_id": private_portrait["id"]},
    ).json()
    encounter = client.post(
        f"/api/campaigns/{campaign['id']}/combat-encounters",
        json={"title": "Deck Fight", "session_id": session["id"], "scene_id": scene["id"]},
    )
    visible_pc = client.post(
        f"/api/combat-encounters/{encounter.json()['id']}/combatants",
        json={
            "entity_id": public_pc["id"],
            "initiative": 18,
            "armor_class": 15,
            "hp_current": 22,
            "hp_max": 31,
            "conditions": [{"label": "SECRET CONDITION"}],
            "public_status": ["Blessed"],
            "notes": "PRIVATE COMBAT NOTE",
        },
    )
    hidden_public_entity = client.post(
        f"/api/combat-encounters/{encounter.json()['id']}/combatants",
        json={"entity_id": public_pc["id"], "name": "Hidden Ally", "public_visible": False, "initiative": 12},
    )
    private_portrait_visible = client.post(
        f"/api/combat-encounters/{encounter.json()['id']}/combatants",
        json={"entity_id": private_portrait_pc["id"], "name": "No Portrait", "public_visible": True, "initiative": 10},
    )
    invalid_status = client.post(
        f"/api/combat-encounters/{encounter.json()['id']}/combatants",
        json={"name": "Bad Status", "public_status": [{"label": "ok", "secret": "bad"}]},
    )
    client.patch(f"/api/entities/{public_pc['id']}", json={"visibility": "private"})
    shown = client.post("/api/player-display/show-initiative", json={"encounter_id": encounter.json()["id"]})
    display = shown.json()
    public_blob = client.get(f"/api/player-display/assets/{public_portrait['id']}/blob")
    private_blob = client.get(f"/api/player-display/assets/{private_portrait['id']}/blob")

    assert encounter.status_code == 201
    assert visible_pc.status_code == 201
    assert visible_pc.json()["combatants"][0]["public_visible"] is True
    assert hidden_public_entity.status_code == 201
    assert private_portrait_visible.status_code == 201
    assert invalid_status.status_code == 400
    assert invalid_status.json()["error"]["code"] == "invalid_public_status"
    assert shown.status_code == 200
    assert display["mode"] == "initiative"
    assert display["payload"]["type"] == "initiative"
    names = [combatant["name"] for combatant in display["payload"]["combatants"]]
    assert names == ["Aria", "No Portrait"]
    first = display["payload"]["combatants"][0]
    assert first["portrait_url"] == f"/api/player-display/assets/{public_portrait['id']}/blob"
    assert first["public_status"] == ["Blessed"]
    assert display["payload"]["combatants"][1]["portrait_url"] is None
    serialized = json.dumps(display)
    assert "Hidden Ally" not in serialized
    assert "PRIVATE COMBAT NOTE" not in serialized
    assert "SECRET CONDITION" not in serialized
    assert "PRIVATE ENTITY NOTE" not in serialized
    assert "private-tag" not in serialized
    assert '"hp_current"' not in serialized
    assert '"armor_class"' not in serialized
    assert public_blob.status_code == 200
    assert private_blob.status_code == 404


def test_combat_turn_navigation_reorder_and_all_defeated_state(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Turn Campaign")
    encounter = client.post(f"/api/campaigns/{campaign['id']}/combat-encounters", json={"title": "Turn Order"}).json()
    aria = client.post(
        f"/api/combat-encounters/{encounter['id']}/combatants",
        json={"name": "Aria", "initiative": 18, "public_visible": True},
    ).json()["combatants"][0]
    enemy = client.post(
        f"/api/combat-encounters/{encounter['id']}/combatants",
        json={"name": "Enemy", "initiative": 14, "public_visible": True, "is_defeated": True},
    ).json()["combatants"][1]
    bram = client.post(
        f"/api/combat-encounters/{encounter['id']}/combatants",
        json={"name": "Bram", "initiative": 11, "public_visible": True},
    ).json()["combatants"][2]
    reordered = client.post(
        f"/api/combat-encounters/{encounter['id']}/reorder",
        json={"combatant_ids": [bram["id"], enemy["id"], aria["id"]]},
    )
    next_turn = client.post(f"/api/combat-encounters/{encounter['id']}/next-turn")
    previous_wrap = client.post(f"/api/combat-encounters/{encounter['id']}/previous-turn")
    for combatant_id in (aria["id"], enemy["id"], bram["id"]):
        client.patch(f"/api/combatants/{combatant_id}", json={"is_defeated": True})
    all_defeated = client.post(f"/api/combat-encounters/{encounter['id']}/next-turn")
    shown = client.post("/api/player-display/show-initiative", json={"encounter_id": encounter["id"]})

    assert reordered.status_code == 200
    assert [combatant["id"] for combatant in reordered.json()["combatants"]] == [bram["id"], enemy["id"], aria["id"]]
    assert next_turn.json()["active_combatant_id"] == bram["id"]
    assert next_turn.json()["round"] == 2
    assert previous_wrap.json()["active_combatant_id"] == aria["id"]
    assert previous_wrap.json()["round"] == 1
    assert all_defeated.status_code == 200
    assert all_defeated.json()["active_combatant_id"] is None
    assert all_defeated.json()["round"] == 1
    assert shown.status_code == 200
    assert shown.json()["payload"]["active_combatant_id"] is None


def test_token_entity_reference_validates_same_campaign(seeded_settings):
    client = _client(seeded_settings)
    campaign_a = _create_campaign(client, "Token Entity A")
    campaign_b = _create_campaign(client, "Token Entity B")
    scene = _create_scene(client, campaign_a["id"], "Token Entity Scene")
    map_asset = _upload_image(client, campaign_a["id"], kind="map_image", visibility="public_displayable", name="Token Entity Map")
    campaign_map = _create_map(client, campaign_a["id"], map_asset["id"], "Token Entity Map")
    scene_map = _assign_scene_map(client, campaign_a["id"], scene["id"], campaign_map["id"], is_active=True)
    entity_a = client.post(f"/api/campaigns/{campaign_a['id']}/entities", json={"kind": "pc", "name": "Local PC"}).json()
    entity_b = client.post(f"/api/campaigns/{campaign_b['id']}/entities", json={"kind": "pc", "name": "Foreign PC"}).json()

    created = client.post(f"/api/scene-maps/{scene_map['id']}/tokens", json={"name": "Linked", "entity_id": entity_a["id"]})
    rejected = client.post(f"/api/scene-maps/{scene_map['id']}/tokens", json={"name": "Foreign", "entity_id": entity_b["id"]})

    assert created.status_code == 201
    assert created.json()["token"]["entity_id"] == entity_a["id"]
    assert rejected.status_code == 400
    assert rejected.json()["error"]["code"] == "entity_campaign_mismatch"


def test_notes_and_public_snippets_snapshot_private_note_text(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Notes Campaign")
    session = _create_session(client, campaign["id"], "Notes Session")
    scene = _create_scene(client, campaign["id"], "Notes Scene", session["id"])
    asset = _upload_image(client, campaign["id"], kind="handout_image", visibility="private", name="Private Handout")
    secret_phrase = "SECRET: the duke is already dead"
    safe_text = "The silver key is cold to the touch."

    note_response = client.post(
        f"/api/campaigns/{campaign['id']}/notes",
        json={
            "title": "Vault clue",
            "private_body": f"{safe_text}\n\n{secret_phrase}",
            "tags": ["vault", "clue"],
            "session_id": session["id"],
            "scene_id": scene["id"],
            "asset_id": asset["id"],
        },
    )
    note = note_response.json()
    snippet_response = client.post(
        f"/api/campaigns/{campaign['id']}/public-snippets",
        json={"note_id": note["id"], "title": "Public clue", "body": safe_text, "format": "markdown"},
    )
    snippet = snippet_response.json()
    patched_note = client.patch(
        f"/api/notes/{note['id']}",
        json={"private_body": f"Changed private note\n\n{secret_phrase}\n\nA different clue."},
    )
    shown = client.post("/api/player-display/show-snippet", json={"snippet_id": snippet["id"]})

    assert note_response.status_code == 201
    assert note["private_body"].endswith(secret_phrase)
    assert note["source_label"] == "Internal Notes"
    assert snippet_response.status_code == 201
    assert patched_note.status_code == 200
    assert client.get(f"/api/campaigns/{campaign['id']}/public-snippets").json()["snippets"][0]["body"] == safe_text
    assert shown.status_code == 200
    display = shown.json()
    assert display["mode"] == "text"
    assert display["payload"] == {
        "type": "public_snippet",
        "snippet_id": snippet["id"],
        "title": "Public clue",
        "body": safe_text,
        "format": "markdown",
    }
    assert "note_id" not in display["payload"]
    assert secret_phrase not in json.dumps(display)
    assert display["updated_at"].endswith("Z")


def test_markdown_upload_import_copies_content_and_path_import_is_not_public(seeded_settings, tmp_path):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Import Notes Campaign")
    markdown_path = tmp_path / "session-secret.md"
    markdown_path.write_text("# Imported\n\nPrivate prep copied into SQLite.", encoding="utf-8")

    path_response = client.post(
        f"/api/campaigns/{campaign['id']}/notes/import-path",
        json={"source_path": str(markdown_path), "title": "Copied Import", "tags": ["imported"]},
    )
    upload_response = client.post(
        f"/api/campaigns/{campaign['id']}/notes/import-upload",
        data={"title": "Uploaded Import", "tags": "upload, note"},
        files={"file": ("upload.md", b"# Uploaded\n\nCopied upload body.", "text/markdown")},
    )
    bad_extension = client.post(
        f"/api/campaigns/{campaign['id']}/notes/import-upload",
        files={"file": ("bad.pdf", b"not markdown", "application/pdf")},
    )

    assert path_response.status_code == 404
    assert upload_response.status_code == 201
    assert upload_response.json()["source_label"] == "upload.md"
    assert upload_response.json()["tags"] == ["upload", "note"]
    assert bad_extension.status_code == 400
    assert bad_extension.json()["error"]["code"] == "unsupported_markdown_extension"


def test_adventure_import_is_gm_private_browse_only_until_review_and_establish(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Adventure Import Campaign")
    markdown = (
        "# Глава първа\n"
        "Бял-камък O'Varos hyphen-name clue stays GM-private.\n\n"
        "## Unsafe Preview\n"
        "<script>alert('x')</script>\n"
        "![spy](https://tracker.example/pixel.png)\n"
        '<img src="https://tracker.example/html-pixel.png">\n'
    )

    player_list = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources",
        headers={"x-myroll-role": "player"},
    )
    imported = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
        data={"title": "Lantern Vale"},
        files={"file": ("witchlight<script>.md", markdown.encode("utf-8"), "text/markdown")},
    )

    assert player_list.status_code == 403
    assert imported.status_code == 201
    detail = imported.json()
    assert detail["source"]["title"] == "Lantern Vale"
    assert "Бял-камък" not in json.dumps(detail, ensure_ascii=False)
    assert all("body" not in section and "excerpt" not in section for section in detail["sections"])

    clean_section = next(section for section in detail["sections"] if section["heading"] == "Глава първа")
    unsafe_section = next(section for section in detail["sections"] if section["heading"] == "Unsafe Preview")
    body_response = client.get(f"/api/campaigns/{campaign['id']}/adventure-sections/{unsafe_section['id']}")
    assert body_response.status_code == 200
    assert body_response.headers["cache-control"] == "no-store"
    assert "<script" not in body_response.json()["preview_body"]
    assert "https://tracker.example" not in body_response.json()["preview_body"]

    search = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{detail['source']['id']}/sections/search",
        params={"q": "Бял-камък"},
    )
    assert search.status_code == 200
    assert search.headers["cache-control"] == "no-store"
    assert search.json()["results"][0]["section_id"] == clean_section["id"]
    assert "card_id" not in json.dumps(search.json(), ensure_ascii=False)

    other_campaign = _create_campaign(client, "Other Adventure Campaign")
    cross_section = client.get(f"/api/campaigns/{other_campaign['id']}/adventure-sections/{unsafe_section['id']}")
    cross_source = client.get(f"/api/campaigns/{other_campaign['id']}/adventure-sources/{detail['source']['id']}")
    assert cross_section.status_code == 404
    assert cross_source.status_code == 404

    reviewed = client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{clean_section['id']}", json={"review_status": "reviewed"})
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "reviewed"
    established = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{detail['source']['id']}",
        json={"lifecycle_status": "established"},
    )
    assert established.status_code == 200
    assert established.json()["lifecycle_status"] == "established"

    with get_engine(migrated_settings).connect() as connection:
        cards = list(
            connection.execute(
                select(ScribeCorpusCard.source_id).where(ScribeCorpusCard.lane == "adventure_source")
            ).scalars()
        )
        unsafe_flags = connection.execute(
            select(AdventureSourceSection.extraction_flags_json).where(AdventureSourceSection.id == unsafe_section["id"])
        ).scalar_one()
    assert len(cards) == 1
    assert cards[0] == clean_section["id"]
    assert "dirty_html" in json.loads(unsafe_flags)

    canon = client.post(
        f"/api/campaigns/{campaign['id']}/scribe/recall",
        json={"query": "Бял-камък", "mode": "canon"},
    )
    debug = client.post(
        f"/api/campaigns/{campaign['id']}/scribe/recall",
        json={"query": "Бял-камък", "mode": "debug_history", "trace_visibility": "gm_private"},
    )
    adventure_mode = client.post(
        f"/api/campaigns/{campaign['id']}/scribe/recall",
        json={"query": "Бял-камък", "mode": "adventure"},
    )
    assert canon.status_code == 200
    assert canon.json()["hits"] == []
    assert debug.status_code == 200
    assert debug.json()["hits"] == []
    assert "adventure_source" not in json.dumps(debug.json().get("summary", {}), ensure_ascii=False)
    assert adventure_mode.status_code == 400
    assert adventure_mode.json()["error"]["code"] == "adventure_recall_workspace_only"

    deleted = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{detail['source']['id']}")
    assert deleted.status_code == 204
    with get_engine(migrated_settings).connect() as connection:
        assert connection.execute(select(AdventureSource)).first() is None
        assert connection.execute(select(AdventureSourceSection)).first() is None
        assert connection.execute(select(ScribeCorpusCard).where(ScribeCorpusCard.lane == "adventure_source")).first() is None


def test_adventure_import_rejects_oversized_content_length_before_multipart(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Adventure Upload Guard Campaign")

    response = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
        headers={"content-length": str(20 * 1024 * 1024)},
        content=b"x",
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "adventure_upload_too_large"


def test_adventure_import_rejects_chunked_body_before_multipart(migrated_settings):
    app = create_app(migrated_settings)
    path = f"/api/campaigns/{uuid.uuid4()}/adventure-sources/import-upload"
    prefix = (
        b"--upload\r\n"
        b'Content-Disposition: form-data; name="file"; filename="big.md"\r\n'
        b"Content-Type: text/markdown\r\n\r\n"
    )
    body = prefix + (b"x" * (ADVENTURE_MULTIPART_UPLOAD_BYTES + 1)) + b"\r\n--upload--\r\n"
    first = body[: ADVENTURE_MULTIPART_UPLOAD_BYTES // 2]
    second = body[ADVENTURE_MULTIPART_UPLOAD_BYTES // 2 :]
    messages = [
        {"type": "http.request", "body": first, "more_body": True},
        {"type": "http.request", "body": second, "more_body": False},
    ]
    sent: list[dict[str, object]] = []

    async def receive() -> dict[str, object]:
        if messages:
            return messages.pop(0)
        return {"type": "http.disconnect"}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": path,
                "raw_path": path.encode("ascii"),
                "query_string": b"",
                "headers": [
                    (b"host", b"127.0.0.1:8000"),
                    (b"content-type", b"multipart/form-data; boundary=upload"),
                ],
                "client": ("127.0.0.1", 51234),
                "server": ("127.0.0.1", 8000),
                "root_path": "",
            },
            receive,
            send,
        )
    )

    status = next(message for message in sent if message["type"] == "http.response.start")
    body = b"".join(
        message.get("body", b"")
        for message in sent
        if message["type"] == "http.response.body"
    )
    assert status["status"] == 413
    assert json.loads(body)["error"]["code"] == "adventure_upload_too_large"


def test_adventure_blocking_sections_cannot_be_compiled_by_review(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Flat Adventure Campaign")
    huge_text = "No headings here.\n" + "\n".join(["FlatRootSecret " * 20 for _ in range(180)])
    imported = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
        data={"title": "Flat Source"},
        files={"file": ("flat.txt", huge_text.encode("utf-8"), "text/plain")},
    )
    assert imported.status_code == 201
    section = imported.json()["sections"][0]
    assert "no_headings" in section["blocking_flags"]
    reviewed = client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{section['id']}", json={"review_status": "reviewed"})
    assert reviewed.status_code == 200
    established = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{imported.json()['source']['id']}",
        json={"lifecycle_status": "established"},
    )
    assert established.status_code == 200
    with get_engine(migrated_settings).connect() as connection:
        assert connection.execute(select(ScribeCorpusCard).where(ScribeCorpusCard.lane == "adventure_source")).first() is None


def test_gully_fixture_license_and_import_smoke(migrated_settings):
    fixture_dir = Path(__file__).parent / "fixtures" / "adventures" / "gully_golden_gorgon"
    required = {"LICENSE.md", "ATTRIBUTION.md", "SOURCE.md", "original.md", "dirty.md"}
    assert required.issubset({path.name for path in fixture_dir.iterdir() if path.is_file()})

    attribution = (fixture_dir / "ATTRIBUTION.md").read_text(encoding="utf-8")
    source_notes = (fixture_dir / "SOURCE.md").read_text(encoding="utf-8")
    dirty = (fixture_dir / "dirty.md").read_text(encoding="utf-8")

    assert "Robert Raulus" in attribution
    assert "https://creativecommons.org/licenses/by/4.0/" in attribution
    assert "text-only markdown conversion" in attribution
    assert "modified" in attribution.lower()
    assert "Downloaded artifact SHA256" in source_notes
    assert "d70bbcefe4952598cbca43ca2ed72f4caef30ea035b91edf101aacca3c664cb1" in source_notes
    assert "intentionally modified" in dirty
    assert "not a faithful play copy" in dirty

    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Gully Fixture Campaign")
    original = (fixture_dir / "original.md").read_bytes()
    clean_import = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
        data={"title": "Gully of the Golden Gorgon"},
        files={"file": ("gully-original.md", original, "text/markdown")},
    )
    assert clean_import.status_code == 201
    assert clean_import.json()["source"]["section_count"] >= 8

    dirty_import = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
        data={"title": "Gully dirty fixture"},
        files={"file": ("gully-dirty.md", dirty.encode("utf-8"), "text/markdown")},
    )
    assert dirty_import.status_code == 201
    dirty_body = json.dumps(dirty_import.json(), ensure_ascii=False)
    assert "unclosed_fence" in dirty_body
    assert "dirty_html" in dirty_body
    assert "contains_image" in dirty_body
    assert "https://tracker.example" not in dirty_body


def test_synthetic_large_rollup_fixture_import_smoke(migrated_settings):
    fixture_path = Path(__file__).parent / "fixtures" / "synthetic_large_rollup_adventure.md"
    fixture = fixture_path.read_bytes()
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Synthetic Rollup Fixture Campaign")

    imported = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
        data={"title": "Synthetic Large Rollup Fixture"},
        files={"file": ("synthetic-large-rollup.md", fixture, "text/markdown")},
    )
    assert imported.status_code == 201
    sections = imported.json()["sections"]
    assert len(sections) >= 20
    assert sum(1 for section in sections if section["heading"] == "The Same Door") == 2
    assert any(section["heading"].startswith("Appendix") for section in sections)


def test_adventure_fixture_metadata_validator():
    result = subprocess.run(
        [sys.executable, "scripts/check_adventure_fixtures.py"],
        cwd=Path(__file__).parents[2],
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_player_display_payload_excludes_adventure_private_terms(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Adventure Public Boundary Campaign")
    markdown = "# The Baron Is The Vampire\nAdventure spoiler body that must stay GM-private.\n"
    imported = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
        data={"title": "Vampire Baron Module"},
        files={"file": ("vampire-baron.md", markdown.encode("utf-8"), "text/markdown")},
    )
    assert imported.status_code == 201
    source = imported.json()["source"]
    section = imported.json()["sections"][0]
    snippet = client.post(
        f"/api/campaigns/{campaign['id']}/public-snippets",
        json={"title": "Safe public handout", "body": "The party sees a public festival.", "format": "markdown"},
    )
    assert snippet.status_code == 201
    shown = client.post("/api/player-display/show-snippet", json={"snippet_id": snippet.json()["id"]})
    assert shown.status_code == 200
    payload = json.dumps({"shown": shown.json(), "current": client.get("/api/player-display").json()}, ensure_ascii=False)
    for forbidden in (
        source["id"],
        section["id"],
        source["title"],
        section["heading"],
        "adventure_source",
        "adventure_source_section",
        "adventure_section_id",
        "adventure_source_id",
    ):
        assert forbidden not in payload


def _import_review_establish_adventure(client: TestClient, campaign_id: str) -> tuple[dict, list[dict]]:
    markdown = (
        "# Gate\n"
        "The brass gate introduces the silver seal.\n\n"
        "# Vault\n"
        "The silver seal opens the vault later.\n\n"
        "# Road\n"
        "The road is optional connective tissue.\n\n"
        "# Blocked Room\n"
        "The room may be changed at the table.\n"
    )
    imported = client.post(
        f"/api/campaigns/{campaign_id}/adventure-sources/import-upload",
        data={"title": "Progress Fixture"},
        files={"file": ("progress.md", markdown.encode("utf-8"), "text/markdown")},
    )
    assert imported.status_code == 201
    source = imported.json()["source"]
    sections = imported.json()["sections"]
    for section in sections:
        reviewed = client.patch(f"/api/campaigns/{campaign_id}/adventure-sections/{section['id']}", json={"review_status": "reviewed"})
        assert reviewed.status_code == 200
    established = client.patch(
        f"/api/campaigns/{campaign_id}/adventure-sources/{source['id']}",
        json={"lifecycle_status": "established"},
    )
    assert established.status_code == 200
    return source, sections


def test_adventure_progress_patch_pins_version_and_audit(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Adventure Progress Campaign")
    source, sections = _import_review_establish_adventure(client, campaign["id"])
    gate, vault = sections[0], sections[1]

    player = client.get(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/progress",
        headers={"x-myroll-role": "player"},
    )
    initial = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/progress")
    patched = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress",
        json={"stage": "current", "modified": True, "audit_reason": "<b>secret progress note</b>"},
    )
    conflict = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress",
        json={"blocked": True, "expected_version": 1},
    )
    blocked = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress",
        json={"blocked": True},
    )
    cleared_flags = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress",
        json={"clear_flags": True, "progress_needs_review": True},
    )
    stage_change = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress",
        json={"stage": "unreached"},
    )
    current_two = client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{vault['id']}/progress",
        json={"stage": "current"},
    )
    pin_one = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/pins",
        json={"pin_type": "pinned_next", "reason": "<script>not public</script>"},
    )
    pin_two = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/pins",
        json={"pin_type": "pinned_next", "reason": "updated reason"},
    )
    delete_pin = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/pins/pinned_next")
    delete_missing_pin = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/pins/pinned_next")

    assert player.status_code == 403
    assert initial.status_code == 200
    assert len(initial.json()["overlays"]) == len(sections)
    assert patched.status_code == 200
    assert patched.json()["stage"] == "current"
    assert patched.json()["modified"] is True
    assert patched.json()["version"] == 2
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "adventure_progress_version_conflict"
    assert blocked.status_code == 200
    assert blocked.json()["modified"] is True
    assert blocked.json()["blocked"] is True
    assert cleared_flags.json()["modified"] is False
    assert cleared_flags.json()["blocked"] is False
    assert cleared_flags.json()["progress_needs_review"] is True
    assert stage_change.json()["stage"] == "unreached"
    assert stage_change.json()["progress_needs_review"] is True
    assert current_two.json()["stage"] == "current"
    assert pin_one.status_code == 200
    assert pin_two.status_code == 200
    assert pin_one.json()["id"] == pin_two.json()["id"]
    assert delete_pin.status_code == 204
    assert delete_missing_pin.status_code == 204
    snippet = client.post(
        f"/api/campaigns/{campaign['id']}/public-snippets",
        json={"title": "Safe table note", "body": "The town bell rings.", "format": "markdown"},
    )
    shown = client.post("/api/player-display/show-snippet", json={"snippet_id": snippet.json()["id"]})
    assert shown.status_code == 200
    public_payload = json.dumps(shown.json(), ensure_ascii=False)
    assert "secret progress note" not in public_payload
    assert "adventure_progress" not in public_payload
    assert gate["id"] not in public_payload
    with get_engine(migrated_settings).connect() as connection:
        overlays = list(connection.execute(select(AdventureProgressOverlay).where(AdventureProgressOverlay.source_id == source["id"])))
        pins = list(connection.execute(select(AdventureProgressPin).where(AdventureProgressPin.source_id == source["id"])))
        events = list(connection.execute(select(AdventureProgressEvent).where(AdventureProgressEvent.source_id == source["id"])))
    assert len(overlays) == 2
    assert pins == []
    assert len(events) >= 7


def test_adventure_progress_eligibility_categories(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Adventure Eligibility Campaign")
    source, sections = _import_review_establish_adventure(client, campaign["id"])
    gate, vault, road, blocked_room = sections

    assert client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress", json={"stage": "current"}).status_code == 200
    assert client.post(f"/api/campaigns/{campaign['id']}/adventure-sections/{vault['id']}/pins", json={"pin_type": "pinned_next"}).status_code == 200
    assert client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{road['id']}/progress",
        json={"stage": "reached", "modified": True},
    ).status_code == 200
    assert client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{blocked_room['id']}/progress",
        json={"stage": "reached", "blocked": True},
    ).status_code == 200
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{blocked_room['id']}/pins",
        json={"pin_type": "manually_relevant"},
    ).status_code == 200

    progress = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/progress")
    assert progress.status_code == 200
    window = progress.json()["eligibility_window"]
    local_by_id = {item["section_id"]: item for item in window["local_sections"]}
    review_by_id = {item["section_id"]: item for item in window["review_required_sections"]}
    metadata_by_id = {item["section_id"]: item for item in window["metadata_only_sections"]}

    assert local_by_id[gate["id"]]["raw_text_eligible"] is True
    assert local_by_id[vault["id"]]["foresight_anchor_eligible"] is True
    assert review_by_id[road["id"]]["raw_text_eligible"] is False
    assert review_by_id[road["id"]]["foresight_anchor_eligible"] is True
    assert review_by_id[blocked_room["id"]]["raw_text_eligible"] is False
    assert review_by_id[blocked_room["id"]]["blocked_review_required"] is True
    assert review_by_id[blocked_room["id"]]["foresight_anchor_eligible"] is True
    assert blocked_room["id"] not in metadata_by_id

    stale_marked = client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}", json={"review_status": "quarantined"})
    assert stale_marked.status_code == 200
    stale_progress = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/progress").json()
    stale_rows = {item["section_id"]: item for item in stale_progress["eligibility_window"]["stale_progress_sections"]}
    assert gate["id"] in stale_rows
    assert "progress_stale_after_source_change" in stale_rows[gate["id"]]["exclusion_reasons"]


def test_prep_context_packet_preview_is_gm_private_hashable_and_purged(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Prep Packet Campaign")
    other_campaign = _create_campaign(client, "Other Prep Packet Campaign")
    source, sections = _import_review_establish_adventure(client, campaign["id"])
    gate, vault, road, blocked_room = sections

    assert client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress", json={"stage": "current"}).status_code == 200
    assert client.post(f"/api/campaigns/{campaign['id']}/adventure-sections/{vault['id']}/pins", json={"pin_type": "pinned_next"}).status_code == 200
    assert client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{road['id']}/progress",
        json={"stage": "reached", "modified": True},
    ).status_code == 200
    assert client.patch(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{blocked_room['id']}/progress",
        json={"stage": "reached", "blocked": True},
    ).status_code == 200
    assert client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sections/{blocked_room['id']}/pins",
        json={"pin_type": "manually_relevant"},
    ).status_code == 200

    player = client.post(
        f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/prep-context-packets/preview",
        headers={"x-myroll-role": "player"},
    )
    created = client.post(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/prep-context-packets/preview")
    second = client.post(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/prep-context-packets/preview")

    assert player.status_code == 403
    assert created.status_code == 201
    assert created.headers["cache-control"] == "no-store"
    assert second.status_code == 201
    packet = created.json()
    second_packet = second.json()
    assert packet["packet_hash"] == second_packet["packet_hash"]
    assert packet["eligibility_window_hash"] == second_packet["eligibility_window_hash"]
    assert packet["usable_for_6b1"] is True
    assert packet["stale"] is False
    packet_payload = json.dumps(packet["packet"], ensure_ascii=False)
    assert "The brass gate introduces" in packet_payload
    assert "The silver seal opens" in packet_payload
    assert "The road is optional connective tissue" not in packet_payload
    assert "The room may be changed at the table" not in packet_payload
    assert "blocked_review_required" in packet_payload
    first_item_ids = [
        item["packet_item_id"]
        for items in packet["packet"]["buckets"].values()
        for item in items
        if isinstance(item, dict)
    ]
    second_item_ids = [
        item["packet_item_id"]
        for items in second_packet["packet"]["buckets"].values()
        for item in items
        if isinstance(item, dict)
    ]
    assert first_item_ids == second_item_ids
    assert all(not item_id.endswith(":0") for item_id in first_item_ids)

    latest = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/prep-context-packets/latest")
    detail = client.get(f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}")
    cross = client.get(f"/api/campaigns/{other_campaign['id']}/prep-context-packets/{packet['id']}")
    player_detail = client.get(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet['id']}",
        headers={"x-myroll-role": "player"},
    )
    assert latest.status_code == 200
    assert latest.headers["cache-control"] == "no-store"
    assert "packet" not in latest.json()
    assert detail.status_code == 200
    assert cross.status_code == 404
    assert player_detail.status_code == 403

    assert client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress", json={"modified": True}).status_code == 200
    stale_latest = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/prep-context-packets/latest")
    assert stale_latest.status_code == 200
    assert stale_latest.json()["usable_for_6b1"] is False
    assert stale_latest.json()["stale"] is True
    assert stale_latest.json()["stale_reasons"]

    discard = client.patch(f"/api/campaigns/{campaign['id']}/prep-context-packets/{second_packet['id']}", json={"status": "discarded"})
    hidden_discarded = client.get(f"/api/campaigns/{campaign['id']}/prep-context-packets/{second_packet['id']}")
    explicit_discarded = client.get(
        f"/api/campaigns/{campaign['id']}/prep-context-packets/{second_packet['id']}",
        params={"include_discarded": "true"},
    )
    assert discard.status_code == 200
    assert hidden_discarded.status_code == 404
    assert explicit_discarded.status_code == 200
    assert explicit_discarded.json()["usable_for_6b1"] is False

    deleted = client.delete(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}")
    assert deleted.status_code == 204
    with get_engine(migrated_settings).connect() as connection:
        assert connection.execute(select(PrepContextPacket).where(PrepContextPacket.source_id == source["id"])).first() is None


def test_adventure_progress_jit_dependency_cards_are_scoped_and_non_mutating(migrated_settings):
    client = _client(migrated_settings)
    campaign = _create_campaign(client, "Adventure JIT Campaign")
    source, sections = _import_review_establish_adventure(client, campaign["id"])
    gate, vault, road, _blocked_room = sections
    now = utc_now_z()
    section_artifact_id = str(uuid.uuid4())
    group_artifact_id = str(uuid.uuid4())
    module_artifact_id = str(uuid.uuid4())

    with get_engine(migrated_settings).begin() as connection:
        connection.execute(
            insert(AdventureSpineArtifact),
            [
                {
                    "id": section_artifact_id,
                    "campaign_id": campaign["id"],
                    "source_id": source["id"],
                    "source_section_id": gate["id"],
                    "artifact_kind": "section_summary",
                    "artifact_scope_key": f"section:{gate['id']}",
                    "is_current": True,
                    "review_status": "generated",
                    "stale": False,
                    "input_hash": "section-input",
                    "provider_profile_hash": "profile",
                    "prompt_version": "v1",
                    "schema_version": "v1",
                    "source_refs_json": "[]",
                    "summary_json": "{}",
                    "warnings_json": "[]",
                    "created_at": now,
                    "updated_at": now,
                },
                {
                    "id": group_artifact_id,
                    "campaign_id": campaign["id"],
                    "source_id": source["id"],
                    "source_section_id": None,
                    "artifact_kind": "chapter_summary",
                    "artifact_scope_key": "group:000:gate",
                    "is_current": True,
                    "review_status": "generated",
                    "stale": False,
                    "input_hash": "group-input",
                    "provider_profile_hash": "profile",
                    "prompt_version": "v1",
                    "schema_version": "v1",
                    "source_refs_json": "[]",
                    "summary_json": "{}",
                    "warnings_json": "[]",
                    "created_at": now,
                    "updated_at": now,
                },
                {
                    "id": module_artifact_id,
                    "campaign_id": campaign["id"],
                    "source_id": source["id"],
                    "source_section_id": None,
                    "artifact_kind": "module_spine",
                    "artifact_scope_key": "module",
                    "is_current": True,
                    "review_status": "generated",
                    "stale": False,
                    "input_hash": "module-input",
                    "provider_profile_hash": "profile",
                    "prompt_version": "v1",
                    "schema_version": "v1",
                    "source_refs_json": "[]",
                    "summary_json": "{}",
                    "warnings_json": "[]",
                    "created_at": now,
                    "updated_at": now,
                },
            ],
        )
        connection.execute(
            insert(AdventureSpineArtifactInput),
            {
                "id": str(uuid.uuid4()),
                "campaign_id": campaign["id"],
                "source_id": source["id"],
                "parent_artifact_id": group_artifact_id,
                "input_artifact_id": section_artifact_id,
                "input_scope_key": f"section:{gate['id']}",
                "input_hash": "section-input",
                "input_kind": "section_summary",
                "input_review_status": "generated",
                "input_usability_state": "usable",
                "input_coverage_json": "{}",
                "input_order": 0,
                "included": True,
                "created_at": now,
            },
        )
        cards = [
            {
                "id": str(uuid.uuid4()),
                "campaign_id": campaign["id"],
                "source_id": source["id"],
                "fingerprint": "direct",
                "version": 1,
                "is_current_suggestion": True,
                "review_status": "reviewed",
                "intent": "preserve",
                "direction": "seeds",
                "suggested_impact": "critical",
                "confidence": "high",
                "stale": False,
                "generation_scope_key": "group:000:gate",
                "source_anchor_json": json.dumps({"label": "Gate", "section_ids": [gate["id"]]}),
                "target_anchor_json": json.dumps({"label": "Vault", "section_ids": [vault["id"]]}),
                "source_refs_json": "[]",
                "explanation": "Gate setup points at the vault.",
                "warnings_json": "[]",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": str(uuid.uuid4()),
                "campaign_id": campaign["id"],
                "source_id": source["id"],
                "fingerprint": "group",
                "version": 1,
                "is_current_suggestion": True,
                "review_status": "suggested",
                "intent": "unknown",
                "direction": "enables",
                "suggested_impact": "important",
                "confidence": "medium",
                "stale": False,
                "generation_scope_key": "group:000:gate",
                "source_anchor_json": json.dumps({"label": "Gate group", "artifact_refs": [{"artifact_id": group_artifact_id, "artifact_scope_key": "group:000:gate", "artifact_kind": "chapter_summary"}]}),
                "target_anchor_json": json.dumps({"label": "Gate group", "artifact_refs": [{"artifact_id": group_artifact_id, "artifact_scope_key": "group:000:gate", "artifact_kind": "chapter_summary"}]}),
                "source_refs_json": "[]",
                "explanation": "Group-level relationship stays local.",
                "warnings_json": "[]",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": str(uuid.uuid4()),
                "campaign_id": campaign["id"],
                "source_id": source["id"],
                "fingerprint": "metadata-cleared",
                "version": 1,
                "is_current_suggestion": True,
                "review_status": "reviewed",
                "intent": "preserve",
                "direction": "constrains",
                "suggested_impact": "important",
                "confidence": "high",
                "stale": False,
                "generation_scope_key": "group:002:road",
                "source_anchor_json": json.dumps({"label": "Road", "section_ids": [road["id"]]}),
                "target_anchor_json": json.dumps({"label": "Vault", "section_ids": [vault["id"]]}),
                "source_refs_json": "[]",
                "explanation": "Cleared metadata should not trigger JIT.",
                "warnings_json": "[]",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": str(uuid.uuid4()),
                "campaign_id": campaign["id"],
                "source_id": source["id"],
                "fingerprint": "module",
                "version": 1,
                "is_current_suggestion": True,
                "review_status": "reviewed",
                "intent": "defer",
                "direction": "foreshadows",
                "suggested_impact": "optional",
                "confidence": "medium",
                "stale": False,
                "generation_scope_key": "module",
                "source_anchor_json": json.dumps({"label": "Module", "artifact_refs": [{"artifact_id": module_artifact_id, "artifact_scope_key": "module", "artifact_kind": "module_spine"}]}),
                "target_anchor_json": json.dumps({"label": "Module", "artifact_refs": [{"artifact_id": module_artifact_id, "artifact_scope_key": "module", "artifact_kind": "module_spine"}]}),
                "source_refs_json": "[]",
                "explanation": "Module-only card may surface under a tiny cap.",
                "warnings_json": "[]",
                "created_at": now,
                "updated_at": now,
            },
            {
                "id": str(uuid.uuid4()),
                "campaign_id": campaign["id"],
                "source_id": source["id"],
                "fingerprint": "dismissed",
                "version": 1,
                "is_current_suggestion": True,
                "review_status": "dismissed",
                "intent": "preserve",
                "direction": "seeds",
                "suggested_impact": "critical",
                "confidence": "high",
                "stale": False,
                "generation_scope_key": "group:000:gate",
                "source_anchor_json": json.dumps({"label": "Gate", "section_ids": [gate["id"]]}),
                "target_anchor_json": json.dumps({"label": "Vault", "section_ids": [vault["id"]]}),
                "source_refs_json": "[]",
                "explanation": "Dismissed card must stay hidden.",
                "warnings_json": "[]",
                "created_at": now,
                "updated_at": now,
            },
        ]
        connection.execute(insert(AdventureDependencyCard), cards)

    assert client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{gate['id']}/progress", json={"stage": "current"}).status_code == 200
    assert client.patch(f"/api/campaigns/{campaign['id']}/adventure-sections/{road['id']}/progress", json={"stage": "cleared"}).status_code == 200

    before_card_rows = None
    with get_engine(migrated_settings).connect() as connection:
        before_card_rows = list(connection.execute(select(AdventureDependencyCard.updated_at, AdventureDependencyCard.review_status, AdventureDependencyCard.intent)))
    progress = client.get(f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/progress")
    assert progress.status_code == 200
    surfaced = progress.json()["eligibility_window"]["foresight_dependency_cards"]
    surfaced_explanations = [card["explanation"] for card in surfaced]
    assert "Gate setup points at the vault." in surfaced_explanations
    assert "Group-level relationship stays local." in surfaced_explanations
    assert "Module-only card may surface under a tiny cap." in surfaced_explanations
    assert "Cleared metadata should not trigger JIT." not in surfaced_explanations
    assert "Dismissed card must stay hidden." not in surfaced_explanations
    assert surfaced_explanations.index("Gate setup points at the vault.") < surfaced_explanations.index("Group-level relationship stays local.")
    with get_engine(migrated_settings).connect() as connection:
        after_card_rows = list(connection.execute(select(AdventureDependencyCard.updated_at, AdventureDependencyCard.review_status, AdventureDependencyCard.intent)))
    assert after_card_rows == before_card_rows


def test_public_snippet_validation_rejects_cross_campaign_note_and_show_does_not_mutate_runtime(seeded_settings):
    client = _client(seeded_settings)
    campaign_a = _create_campaign(client, "Snippet Campaign A")
    campaign_b = _create_campaign(client, "Snippet Campaign B")
    note_a = client.post(
        f"/api/campaigns/{campaign_a['id']}/notes",
        json={"title": "Private A", "private_body": "A secret"},
    ).json()
    scene = _create_scene(client, campaign_a["id"], "Runtime Scene")
    runtime_before = client.post("/api/runtime/activate-scene", json={"scene_id": scene["id"]}).json()

    cross_campaign = client.post(
        f"/api/campaigns/{campaign_b['id']}/public-snippets",
        json={"note_id": note_a["id"], "title": "Bad", "body": "Nope"},
    )
    snippet = client.post(
        f"/api/campaigns/{campaign_a['id']}/public-snippets",
        json={"note_id": note_a["id"], "title": "Safe", "body": "Public only"},
    ).json()
    shown = client.post("/api/player-display/show-snippet", json={"snippet_id": snippet["id"]})
    runtime_after = client.get("/api/runtime").json()

    assert cross_campaign.status_code == 400
    assert cross_campaign.json()["error"]["code"] == "note_campaign_mismatch"
    assert shown.status_code == 200
    assert runtime_after == runtime_before
    with get_engine(seeded_settings).connect() as connection:
        note_body = connection.execute(select(Note.private_body).where(Note.id == note_a["id"])).scalar_one()
        snippet_body = connection.execute(select(PublicSnippet.body).where(PublicSnippet.id == snippet["id"])).scalar_one()
    assert note_body == "A secret"
    assert snippet_body == "Public only"


def test_token_creation_sanitizes_public_payload_and_republishes_only_public_changes(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Token Campaign")
    scene = _create_scene(client, campaign["id"], "Token Scene")
    map_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Token Map")
    campaign_map = _create_map(client, campaign["id"], map_asset["id"], "Token Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    shown = client.post("/api/player-display/show-map", json={"scene_map_id": scene_map["id"]})

    gm_only = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={"name": "Secret Guard", "x": 12, "y": 14, "visibility": "gm_only"},
    )
    visible = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={
            "name": "Nameless Threat",
            "x": 18,
            "y": 22,
            "width": 40,
            "height": 44,
            "rotation": 450,
            "visibility": "player_visible",
            "label_visibility": "hidden",
            "shape": "square",
            "color": "#abc",
            "border_color": "#123456",
        },
    )

    assert shown.status_code == 200
    assert gm_only.status_code == 201
    assert gm_only.json()["player_display"] is None
    assert visible.status_code == 201
    body = visible.json()
    assert body["token"]["rotation"] == 90
    assert body["token"]["color"] == "#AABBCC"
    public_tokens = body["player_display"]["payload"]["tokens"]
    assert [token["id"] for token in public_tokens] == [body["token"]["id"]]
    assert public_tokens[0]["name"] is None
    assert public_tokens[0]["style"]["shape"] == "square"
    assert "relative_path" not in json.dumps(body["player_display"]["payload"])

    listed = client.get(f"/api/scene-maps/{scene_map['id']}/tokens")
    assert listed.status_code == 200
    assert len(listed.json()["tokens"]) == 2
    assert listed.json()["updated_at"].endswith("Z")


def test_portrait_token_public_blob_is_active_only(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Portrait Token Campaign")
    scene = _create_scene(client, campaign["id"], "Portrait Token Scene")
    map_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Portrait Map")
    portrait_asset = _upload_image(client, campaign["id"], kind="npc_portrait", visibility="public_displayable", name="Captain")
    inactive_asset = _upload_image(client, campaign["id"], kind="npc_portrait", visibility="public_displayable", name="Inactive Captain")
    campaign_map = _create_map(client, campaign["id"], map_asset["id"], "Portrait Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    client.post("/api/player-display/show-map", json={"scene_map_id": scene_map["id"]})

    created = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={
            "name": "Captain",
            "x": 20,
            "y": 20,
            "visibility": "player_visible",
            "label_visibility": "player_visible",
            "shape": "portrait",
            "asset_id": portrait_asset["id"],
        },
    )
    active_blob = client.get(f"/api/player-display/assets/{portrait_asset['id']}/blob")
    inactive_blob = client.get(f"/api/player-display/assets/{inactive_asset['id']}/blob")

    assert created.status_code == 201
    public_token = created.json()["player_display"]["payload"]["tokens"][0]
    assert public_token["asset_id"] == portrait_asset["id"]
    assert public_token["asset_url"] == f"/api/player-display/assets/{portrait_asset['id']}/blob"
    assert active_blob.status_code == 200
    assert inactive_blob.status_code == 404
    assert inactive_blob.json()["error"]["code"] == "player_display_asset_not_active"


def test_hidden_until_revealed_token_is_recalculated_by_fog_republish(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Hidden Token Campaign")
    scene = _create_scene(client, campaign["id"], "Hidden Token Scene")
    map_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", content=_image_bytes("PNG", (80, 80)), name="Hidden Map")
    campaign_map = _create_map(client, campaign["id"], map_asset["id"], "Hidden Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable")
    client.post("/api/player-display/show-map", json={"scene_map_id": scene_map["id"]})

    created = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={
            "name": "Ambusher",
            "x": 30,
            "y": 30,
            "visibility": "hidden_until_revealed",
            "label_visibility": "player_visible",
        },
    )
    revealed = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_rect", "rect": {"x": 20, "y": 20, "width": 20, "height": 20}}]},
    )

    assert created.status_code == 201
    assert created.json()["player_display"] is None
    assert revealed.status_code == 200
    tokens = revealed.json()["player_display"]["payload"]["tokens"]
    assert len(tokens) == 1
    assert tokens[0]["name"] == "Ambusher"


def test_token_update_delete_compare_public_payload_before_republish(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Token Mutation Campaign")
    scene = _create_scene(client, campaign["id"], "Token Mutation Scene")
    map_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Mutation Map")
    campaign_map = _create_map(client, campaign["id"], map_asset["id"], "Mutation Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    client.post("/api/player-display/show-map", json={"scene_map_id": scene_map["id"]})
    created = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={"name": "Public Token", "visibility": "player_visible", "label_visibility": "player_visible"},
    ).json()

    private_label_change = client.patch(
        f"/api/tokens/{created['token']['id']}",
        json={"label_visibility": "gm_only"},
    )
    delete_response = client.delete(f"/api/tokens/{created['token']['id']}")

    assert private_label_change.status_code == 200
    assert private_label_change.json()["player_display"] is not None
    assert private_label_change.json()["player_display"]["payload"]["tokens"][0]["name"] is None
    assert delete_response.status_code == 200
    assert delete_response.json()["deleted_token_id"] == created["token"]["id"]
    assert delete_response.json()["player_display"]["payload"]["tokens"] == []


def test_token_validation_rejects_cross_campaign_asset_and_bad_color(seeded_settings):
    client = _client(seeded_settings)
    campaign_a = _create_campaign(client, "Token Campaign A")
    campaign_b = _create_campaign(client, "Token Campaign B")
    scene = _create_scene(client, campaign_a["id"], "Token Validation Scene")
    map_asset = _upload_image(client, campaign_a["id"], kind="map_image", visibility="public_displayable", name="Validation Map")
    portrait_b = _upload_image(client, campaign_b["id"], kind="npc_portrait", visibility="public_displayable", name="Wrong Portrait")
    campaign_map = _create_map(client, campaign_a["id"], map_asset["id"], "Validation Map")
    scene_map = _assign_scene_map(client, campaign_a["id"], scene["id"], campaign_map["id"], is_active=True)

    cross_campaign = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={"name": "Wrong Portrait", "asset_id": portrait_b["id"], "shape": "portrait"},
    )
    bad_color = client.post(
        f"/api/scene-maps/{scene_map['id']}/tokens",
        json={"name": "Bad Color", "color": "url(javascript:bad)"},
    )
    missing_scene_map = client.post(
        f"/api/scene-maps/{uuid.uuid4()}/tokens",
        json={"name": "Missing"},
    )

    assert cross_campaign.status_code == 400
    assert cross_campaign.json()["error"]["code"] == "asset_campaign_mismatch"
    assert bad_color.status_code == 400
    assert bad_color.json()["error"]["code"] == "invalid_token_color"
    assert missing_scene_map.status_code == 404
    assert missing_scene_map.json()["error"]["code"] == "scene_map_not_found"


def test_scene_activation_does_not_publish_map_to_player_display(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Scene Activation Map Campaign")
    scene = _create_scene(client, campaign["id"], "Scene Activation Map Scene")
    asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Scene Activation Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Scene Activation Map")
    _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    before_display = client.get("/api/player-display").json()

    runtime = client.post("/api/runtime/activate-scene", json={"scene_id": scene["id"]})
    after_display = client.get("/api/player-display").json()

    assert runtime.status_code == 200
    assert runtime.json()["active_scene_id"] == scene["id"]
    assert after_display == before_display


def test_scene_context_staging_is_private_until_explicit_publish(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Scene Context Campaign")
    session = _create_session(client, campaign["id"], "Scene Context Session")
    scene = _create_scene(client, campaign["id"], "Scene Context Scene", session["id"])
    asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Context Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Context Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    note = client.post(
        f"/api/campaigns/{campaign['id']}/notes",
        json={
            "title": "Private scene note",
            "private_body": "SAFE TEXT\n\nPRIVATE SCENE SECRET",
            "scene_id": scene["id"],
        },
    ).json()
    snippet = client.post(
        f"/api/campaigns/{campaign['id']}/public-snippets",
        json={"note_id": note["id"], "title": "Public cue", "body": "SAFE TEXT", "format": "markdown"},
    ).json()
    entity = client.post(
        f"/api/campaigns/{campaign['id']}/entities",
        json={"kind": "npc", "name": "Private Ally", "notes": "PRIVATE ENTITY SECRET", "tags": ["private-tag"]},
    ).json()
    encounter = client.post(
        f"/api/campaigns/{campaign['id']}/combat-encounters",
        json={"title": "Context Fight", "session_id": session["id"], "scene_id": scene["id"]},
    ).json()
    client.post(
        f"/api/combat-encounters/{encounter['id']}/combatants",
        json={"name": "Hidden Foe", "notes": "PRIVATE COMBAT SECRET", "conditions": [{"label": "PRIVATE CONDITION"}]},
    )
    before_display = client.get("/api/player-display").json()

    activated = client.post("/api/runtime/activate-scene", json={"scene_id": scene["id"]})
    linked_entity = client.post(
        f"/api/scenes/{scene['id']}/entity-links",
        json={"entity_id": entity["id"], "role": "threat", "sort_order": 1, "notes": "GM-only scene link note"},
    )
    linked_snippet = client.post(
        f"/api/scenes/{scene['id']}/public-snippet-links",
        json={"public_snippet_id": snippet["id"], "sort_order": 0},
    )
    patched = client.patch(
        f"/api/scenes/{scene['id']}/context",
        json={
            "active_encounter_id": encounter["id"],
            "staged_display_mode": "public_snippet",
            "staged_public_snippet_id": snippet["id"],
        },
    )
    after_private_ops = client.get("/api/player-display").json()
    context = client.get(f"/api/scenes/{scene['id']}/context")
    published = client.post(f"/api/scenes/{scene['id']}/publish-staged-display")

    assert activated.status_code == 200
    assert linked_entity.status_code == 201
    assert linked_snippet.status_code == 201
    assert patched.status_code == 200
    assert after_private_ops == before_display
    assert context.status_code == 200
    context_body = context.json()
    assert context_body["scene"]["id"] == scene["id"]
    assert context_body["active_map"]["id"] == scene_map["id"]
    assert [item["id"] for item in context_body["notes"]] == [note["id"]]
    assert context_body["entities"][0]["entity_id"] == entity["id"]
    assert context_body["public_snippets"][0]["public_snippet_id"] == snippet["id"]
    assert context_body["active_encounter"]["id"] == encounter["id"]
    assert published.status_code == 200
    display = published.json()
    assert display["mode"] == "text"
    assert display["payload"]["type"] == "public_snippet"
    assert display["payload"]["body"] == "SAFE TEXT"
    serialized = json.dumps(display)
    assert "PRIVATE SCENE SECRET" not in serialized
    assert "PRIVATE ENTITY SECRET" not in serialized
    assert "PRIVATE COMBAT SECRET" not in serialized
    assert "PRIVATE CONDITION" not in serialized
    assert "private-tag" not in serialized


def test_scene_context_publish_validation_and_unlink_semantics(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Scene Context Validation")
    other_campaign = _create_campaign(client, "Other Scene Context Validation")
    scene = _create_scene(client, campaign["id"], "Context Validation Scene")
    other_scene = _create_scene(client, campaign["id"], "Other Scene")
    unlinked_snippet = client.post(
        f"/api/campaigns/{campaign['id']}/public-snippets",
        json={"title": "Unlinked", "body": "Unlinked public text", "format": "markdown"},
    ).json()
    linked_snippet = client.post(
        f"/api/campaigns/{campaign['id']}/public-snippets",
        json={"title": "Linked", "body": "Linked public text", "format": "markdown"},
    ).json()
    entity = client.post(f"/api/campaigns/{campaign['id']}/entities", json={"kind": "npc", "name": "Linked NPC"}).json()
    other_encounter = client.post(
        f"/api/campaigns/{campaign['id']}/combat-encounters",
        json={"title": "Wrong Scene Encounter", "scene_id": other_scene["id"]},
    ).json()
    foreign_encounter = client.post(
        f"/api/campaigns/{other_campaign['id']}/combat-encounters",
        json={"title": "Foreign Encounter"},
    ).json()

    none_publish = client.post(f"/api/scenes/{scene['id']}/publish-staged-display")
    missing_map_mode = client.patch(f"/api/scenes/{scene['id']}/context", json={"staged_display_mode": "active_map"})
    missing_map_publish = client.post(f"/api/scenes/{scene['id']}/publish-staged-display")
    unlinked_patch = client.patch(
        f"/api/scenes/{scene['id']}/context",
        json={"staged_display_mode": "public_snippet", "staged_public_snippet_id": unlinked_snippet["id"]},
    )
    wrong_scene_encounter_patch = client.patch(f"/api/scenes/{scene['id']}/context", json={"active_encounter_id": other_encounter["id"]})
    wrong_campaign_encounter_patch = client.patch(
        f"/api/scenes/{scene['id']}/context",
        json={"active_encounter_id": foreign_encounter["id"]},
    )
    linked_entity = client.post(f"/api/scenes/{scene['id']}/entity-links", json={"entity_id": entity["id"]})
    linked_snippet_response = client.post(
        f"/api/scenes/{scene['id']}/public-snippet-links",
        json={"public_snippet_id": linked_snippet["id"]},
    )
    entity_link_id = linked_entity.json()["entities"][0]["id"]
    snippet_link_id = linked_snippet_response.json()["public_snippets"][0]["id"]
    unlinked_entity = client.delete(f"/api/scene-entity-links/{entity_link_id}")
    unlinked_public_snippet = client.delete(f"/api/scene-public-snippet-links/{snippet_link_id}")
    entity_still_exists = client.get(f"/api/entities/{entity['id']}")
    snippets_still_exist = client.get(f"/api/campaigns/{campaign['id']}/public-snippets")

    assert none_publish.status_code == 400
    assert none_publish.json()["error"]["code"] == "no_staged_display"
    assert missing_map_mode.status_code == 200
    assert missing_map_publish.status_code == 400
    assert missing_map_publish.json()["error"]["code"] == "active_scene_map_required"
    assert unlinked_patch.status_code == 400
    assert unlinked_patch.json()["error"]["code"] == "public_snippet_not_linked_to_scene"
    assert wrong_scene_encounter_patch.status_code == 400
    assert wrong_scene_encounter_patch.json()["error"]["code"] == "combat_encounter_scene_mismatch"
    assert wrong_campaign_encounter_patch.status_code == 400
    assert wrong_campaign_encounter_patch.json()["error"]["code"] == "combat_encounter_campaign_mismatch"
    assert linked_entity.status_code == 201
    assert linked_snippet_response.status_code == 201
    assert unlinked_entity.status_code == 200
    assert unlinked_public_snippet.status_code == 200
    assert entity_still_exists.status_code == 200
    assert any(snippet["id"] == linked_snippet["id"] for snippet in snippets_still_exist.json()["snippets"])


def test_enable_fog_creates_hidden_all_mask_idempotently(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Fog Campaign")
    scene = _create_scene(client, campaign["id"], "Fog Scene")
    asset = _upload_image(client, campaign["id"], kind="map_image", name="Fog Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Fog Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)

    first = client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable")
    second = client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable")
    mask = client.get(first.json()["mask_url"])
    image = Image.open(io.BytesIO(mask.content)).convert("L")

    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert first.json()["revision"] == 1
    assert first.json()["width"] == campaign_map["width"]
    assert first.json()["height"] == campaign_map["height"]
    assert first.json()["mask_url"].startswith(f"/api/scene-maps/{scene_map['id']}/fog/mask?revision=1")
    assert mask.status_code == 200
    assert image.getextrema() == (0, 0)


def test_fog_operations_update_pixels_and_revision(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Fog Ops Campaign")
    scene = _create_scene(client, campaign["id"], "Fog Ops Scene")
    asset = _upload_image(client, campaign["id"], kind="map_image", content=_image_bytes("PNG", (100, 80)), name="Fog Ops Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Fog Ops Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable")

    reveal_rect = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_rect", "rect": {"x": 10, "y": 12, "width": 20, "height": 16}}]},
    )
    hide_rect = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "hide_rect", "rect": {"x": 12, "y": 14, "width": 4, "height": 4}}]},
    )
    mask_after_rects = client.get(hide_rect.json()["fog"]["mask_url"])
    image_after_rects = Image.open(io.BytesIO(mask_after_rects.content)).convert("L")
    brush = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_brush", "radius": 5, "points": [{"x": 70, "y": 40}, {"x": 75, "y": 45}]}]},
    )
    reveal_all = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_all"}]},
    )
    hide_all = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "hide_all"}]},
    )
    hidden_mask = client.get(hide_all.json()["fog"]["mask_url"])
    hidden_image = Image.open(io.BytesIO(hidden_mask.content)).convert("L")

    assert reveal_rect.status_code == 200
    assert reveal_rect.json()["fog"]["revision"] == 2
    assert hide_rect.status_code == 200
    assert brush.status_code == 200
    assert brush.json()["fog"]["revision"] == 4
    assert reveal_all.status_code == 200
    assert reveal_all.json()["fog"]["revision"] == 5
    assert hide_all.status_code == 200
    assert hide_all.json()["fog"]["revision"] == 6
    assert image_after_rects.getpixel((11, 13)) == 255
    assert image_after_rects.getpixel((13, 15)) == 0
    assert hidden_image.getextrema() == (0, 0)


def test_fog_operations_validate_shapes_coordinates_and_radius(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Fog Validation Campaign")
    scene = _create_scene(client, campaign["id"], "Fog Validation Scene")
    asset = _upload_image(client, campaign["id"], kind="map_image", name="Fog Validation Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Fog Validation Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)

    missing_rect = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_rect"}]},
    )
    bad_radius = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_brush", "radius": 0, "points": [{"x": 1, "y": 1}]}]},
    )
    unknown = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "summon_darkness"}]},
    )
    missing_scene_map = client.post(
        f"/api/scene-maps/{uuid.uuid4()}/fog/operations",
        json={"operations": [{"type": "reveal_all"}]},
    )

    assert missing_rect.status_code == 400
    assert missing_rect.json()["error"]["code"] == "invalid_fog_operation"
    assert bad_radius.status_code == 400
    assert bad_radius.json()["error"]["code"] == "invalid_fog_radius"
    assert unknown.status_code == 400
    assert unknown.json()["error"]["code"] == "invalid_fog_operation"
    assert missing_scene_map.status_code == 404
    assert missing_scene_map.json()["error"]["code"] == "scene_map_not_found"


def test_show_map_includes_fog_and_fog_operations_conditionally_republish(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Fog Publish Campaign")
    scene = _create_scene(client, campaign["id"], "Fog Publish Scene")
    asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Fog Publish Map")
    campaign_map = _create_map(client, campaign["id"], asset["id"], "Fog Publish Map")
    scene_map = _assign_scene_map(client, campaign["id"], scene["id"], campaign_map["id"], is_active=True)
    fog = client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable").json()

    shown = client.post("/api/player-display/show-map", json={"scene_map_id": scene_map["id"]})
    republished = client.post(
        f"/api/scene-maps/{scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_rect", "rect": {"x": 1, "y": 1, "width": 10, "height": 10}}]},
    )
    public_mask = client.get(republished.json()["player_display"]["payload"]["fog"]["mask_url"])

    assert shown.status_code == 200
    assert shown.json()["payload"]["fog"]["mask_id"] == fog["id"]
    assert shown.json()["payload"]["fog"]["mask_url"] == f"/api/player-display/fog/{fog['id']}/mask?revision=1"
    assert "relative_path" not in json.dumps(shown.json()["payload"])
    assert republished.status_code == 200
    assert republished.json()["player_display"]["mode"] == "map"
    assert republished.json()["player_display"]["payload"]["scene_map_id"] == scene_map["id"]
    assert republished.json()["player_display"]["payload"]["fog"]["revision"] == 2
    assert public_mask.status_code == 200
    assert public_mask.headers["content-type"].startswith("image/png")

    other_scene = _create_scene(client, campaign["id"], "Other Fog Scene")
    other_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Other Fog Map")
    other_map = _create_map(client, campaign["id"], other_asset["id"], "Other Fog Map")
    other_scene_map = _assign_scene_map(client, campaign["id"], other_scene["id"], other_map["id"], is_active=True)
    no_publish = client.post(
        f"/api/scene-maps/{other_scene_map['id']}/fog/operations",
        json={"operations": [{"type": "reveal_all"}]},
    )
    assert no_publish.status_code == 200
    assert no_publish.json()["player_display"] is None


def test_public_fog_endpoint_is_active_only_and_rejects_path_escape(seeded_settings):
    client = _client(seeded_settings)
    campaign = _create_campaign(client, "Fog Public Campaign")
    scene = _create_scene(client, campaign["id"], "Fog Public Scene")
    active_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Active Fog Map")
    inactive_asset = _upload_image(client, campaign["id"], kind="map_image", visibility="public_displayable", name="Inactive Fog Map")
    active_map = _create_map(client, campaign["id"], active_asset["id"], "Active Fog Map")
    inactive_map = _create_map(client, campaign["id"], inactive_asset["id"], "Inactive Fog Map")
    active_scene_map = _assign_scene_map(client, campaign["id"], scene["id"], active_map["id"], is_active=True)
    inactive_scene_map = _assign_scene_map(client, campaign["id"], scene["id"], inactive_map["id"], is_active=False)
    active_fog = client.post(f"/api/scene-maps/{active_scene_map['id']}/fog/enable").json()
    inactive_fog = client.post(f"/api/scene-maps/{inactive_scene_map['id']}/fog/enable").json()
    client.post("/api/player-display/show-map", json={"scene_map_id": active_scene_map["id"]})

    active = client.get(f"/api/player-display/fog/{active_fog['id']}/mask")
    inactive = client.get(f"/api/player-display/fog/{inactive_fog['id']}/mask")

    assert active.status_code == 200
    assert inactive.status_code == 404
    assert inactive.json()["error"]["code"] == "player_display_fog_not_active"

    engine = get_engine(seeded_settings)
    with engine.begin() as connection:
        connection.execute(
            SceneMapFogMask.__table__.update()
            .where(SceneMapFogMask.id == active_fog["id"])
            .values(relative_path="../fog-escape.png", updated_at=utc_now_z())
        )
    escaped = client.get(f"/api/player-display/fog/{active_fog['id']}/mask")
    assert escaped.status_code == 500
    assert escaped.json()["error"]["code"] == "fog_path_invalid"
    assert str(seeded_settings.asset_dir) not in escaped.text


def test_read_404s_use_error_envelope(seeded_settings):
    response = _client(seeded_settings).get(f"/api/campaigns/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "campaign_not_found", "message": "Campaign not found"}}


def test_uuid_path_validation_uses_error_envelope(seeded_settings):
    response = _client(seeded_settings).get("/api/campaigns/not-a-campaign")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["message"] == "Request validation failed"
    assert body["error"]["details"]


def test_request_validation_uses_error_envelope(seeded_settings):
    response = _client(seeded_settings).post("/api/campaigns", json={"name": "   "})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"]


def test_integrity_error_uses_safe_error_envelope(seeded_settings):
    app = create_app(seeded_settings)

    @app.get("/test-integrity-error")
    def test_integrity_error():  # noqa: ANN202
        raise IntegrityError("statement", "params", Exception("raw database detail"))

    response = TestClient(app, base_url="http://127.0.0.1:8000").get("/test-integrity-error")
    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "database_integrity_error",
            "message": "Database integrity error",
        }
    }


def test_workspace_widgets_return_defaults_in_deterministic_order(seeded_settings):
    response = _client(seeded_settings).get("/api/workspace/widgets")
    assert response.status_code == 200
    body = response.json()
    widgets = body["widgets"]
    assert body["updated_at"].endswith("Z")
    assert [widget["kind"] for widget in widgets] == [widget.kind for widget in DEFAULT_WORKSPACE_WIDGETS]
    assert [widget["z_index"] for widget in widgets] == sorted(widget["z_index"] for widget in widgets)
    assert widgets[0]["scope_type"] == "global"
    assert widgets[0]["scope_id"] is None
    assert widgets[0]["config"] == {}
    placeholder = next(widget for widget in widgets if widget["kind"] == "map_display")
    assert placeholder["config"]["placeholder"] is True


def test_workspace_widget_patch_persists_layout_and_returns_widget(seeded_settings):
    client = _client(seeded_settings)
    widget = client.get("/api/workspace/widgets").json()["widgets"][0]

    response = client.patch(
        f"/api/workspace/widgets/{widget['id']}",
        json={"x": 111, "y": 222, "width": 444, "height": 333, "z_index": 999, "minimized": True},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["x"] == 111
    assert body["y"] == 222
    assert body["width"] == 444
    assert body["height"] == 333
    assert body["z_index"] == 999
    assert body["minimized"] is True
    assert body["updated_at"].endswith("Z")

    stored = client.get("/api/workspace/widgets").json()["widgets"]
    updated = next(item for item in stored if item["id"] == widget["id"])
    assert updated["x"] == 111
    assert updated["minimized"] is True


def test_invalid_workspace_widget_id_returns_error_envelope(seeded_settings):
    response = _client(seeded_settings).patch(
        f"/api/workspace/widgets/{uuid.uuid4()}",
        json={"x": 10},
    )
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "workspace_widget_not_found",
            "message": "Workspace widget not found",
        }
    }


def test_workspace_reset_restores_defaults_and_preserves_unknown_widget(seeded_settings):
    client = _client(seeded_settings)
    first = client.get("/api/workspace/widgets").json()["widgets"][0]
    patched = client.patch(f"/api/workspace/widgets/{first['id']}", json={"x": 777, "y": 888})
    assert patched.status_code == 200
    unknown_id = str(uuid.uuid4())
    now = utc_now_z()
    with get_engine(seeded_settings).begin() as connection:
        connection.execute(
            insert(WorkspaceWidget).values(
                id=unknown_id,
                scope_type="global",
                scope_id=None,
                kind="custom_future_widget",
                title="Custom Future Widget",
                x=2000,
                y=1000,
                width=320,
                height=220,
                z_index=1000,
                locked=False,
                minimized=False,
                config_json="{}",
                created_at=now,
                updated_at=now,
            )
        )

    response = client.post("/api/workspace/widgets/reset")

    assert response.status_code == 200
    body = response.json()
    restored = next(widget for widget in body["widgets"] if widget["id"] == first["id"])
    expected = DEFAULT_WORKSPACE_WIDGETS[0]
    assert restored["x"] == expected.x
    assert restored["y"] == expected.y
    assert any(widget["id"] == unknown_id for widget in body["widgets"])
    assert len(body["widgets"]) == len(DEFAULT_WORKSPACE_WIDGETS) + 1
