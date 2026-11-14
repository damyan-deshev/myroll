from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app.factory import create_app


def _encounter(client):
    campaign = client.post("/api/campaigns", json={"name": "Turn regression"}).json()
    encounter = client.post(f"/api/campaigns/{campaign['id']}/combat-encounters", json={"title": "A B C"}).json()
    for name in ("A", "B", "C"):
        response = client.post(f"/api/combat-encounters/{encounter['id']}/combatants", json={"name": name})
        assert response.status_code == 201
        encounter = response.json()
    return encounter, [combatant["id"] for combatant in encounter["combatants"]]


@pytest.mark.parametrize("current_index", [0, 1, 2])
@pytest.mark.parametrize("direction", ["next", "previous"])
def test_defeating_current_preserves_position_until_explicit_turn_navigation(migrated_settings, current_index, direction):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    encounter, ids = _encounter(client)
    endpoint = f"/api/combat-encounters/{encounter['id']}"
    for _ in range(current_index):
        client.post(f"{endpoint}/next-turn")
    defeated = client.patch(f"/api/combatants/{ids[current_index]}", json={"is_defeated": True})
    assert defeated.status_code == 200
    assert defeated.json()["active_combatant_id"] == ids[current_index]
    assert defeated.json()["round"] == 1
    advanced = client.post(f"{endpoint}/{direction}-turn").json()
    step = 1 if direction == "next" else -1
    assert advanced["active_combatant_id"] == ids[(current_index + step) % 3]
    assert advanced["round"] == (2 if current_index == 2 and direction == "next" else 1)


@pytest.mark.parametrize("current_index", [0, 1, 2])
def test_deleting_current_immediately_selects_successor_and_next_moves_on(migrated_settings, current_index):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    encounter, ids = _encounter(client)
    endpoint = f"/api/combat-encounters/{encounter['id']}"
    for _ in range(current_index):
        client.post(f"{endpoint}/next-turn")
    deleted = client.delete(f"/api/combatants/{ids[current_index]}")
    assert deleted.status_code == 200
    state = deleted.json()["encounter"]
    assert state["active_combatant_id"] == ids[(current_index + 1) % 3]
    assert state["round"] == (2 if current_index == 2 else 1)
    assert ids[current_index] not in [row["id"] for row in state["combatants"]]
    advanced = client.post(f"{endpoint}/next-turn").json()
    assert advanced["active_combatant_id"] == ids[(current_index + 2) % 3]
    assert advanced["round"] == (1 if current_index == 0 else 2)


def test_defeat_and_delete_skip_other_defeated_combatants_and_handle_empty_order(migrated_settings):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    encounter, ids = _encounter(client)
    endpoint = f"/api/combat-encounters/{encounter['id']}"
    client.patch(f"/api/combatants/{ids[1]}", json={"is_defeated": True})
    client.patch(f"/api/combatants/{ids[0]}", json={"is_defeated": True})
    advanced = client.post(f"{endpoint}/next-turn").json()
    assert advanced["active_combatant_id"] == ids[2]
    assert advanced["round"] == 1
    deleted = client.delete(f"/api/combatants/{ids[2]}").json()["encounter"]
    assert deleted["active_combatant_id"] is None
    assert deleted["round"] == 1
    assert client.post(f"{endpoint}/next-turn").json()["active_combatant_id"] is None
    for combatant_id in ids[:2]:
        client.delete(f"/api/combatants/{combatant_id}")
    assert client.get(endpoint).json()["combatants"] == []
    assert client.post(f"{endpoint}/previous-turn").json()["active_combatant_id"] is None


def test_deleting_current_skips_defeated_successor_and_counts_wrap(migrated_settings):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    encounter, ids = _encounter(client)
    endpoint = f"/api/combat-encounters/{encounter['id']}"
    client.post(f"{endpoint}/next-turn")
    client.patch(f"/api/combatants/{ids[2]}", json={"is_defeated": True})
    deleted = client.delete(f"/api/combatants/{ids[1]}").json()["encounter"]
    assert deleted["active_combatant_id"] == ids[0]
    assert deleted["round"] == 2
    advanced = client.post(f"{endpoint}/next-turn").json()
    assert advanced["active_combatant_id"] == ids[0]
    assert advanced["round"] == 3


def _map(client, campaign_id):
    scene = client.post(f"/api/campaigns/{campaign_id}/scenes", json={"title": "Fog scene"}).json()
    content = io.BytesIO()
    Image.new("RGB", (64, 40)).save(content, format="PNG")
    asset = client.post(
        f"/api/campaigns/{campaign_id}/assets/upload",
        data={"kind": "map_image", "visibility": "public_displayable", "name": "Fog map"},
        files={"file": ("map.png", content.getvalue(), "image/png")},
    )
    assert asset.status_code == 201
    campaign_map = client.post(f"/api/campaigns/{campaign_id}/maps", json={"asset_id": asset.json()["id"], "name": "Fog map"}).json()
    response = client.post(f"/api/campaigns/{campaign_id}/scenes/{scene['id']}/maps", json={"map_id": campaign_map["id"]})
    assert response.status_code == 201
    return response.json()


def test_enable_hidden_fog_republishes_already_visible_map_and_is_idempotent(migrated_settings):
    client = TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000")
    campaign = client.post("/api/campaigns", json={"name": "Fog regression"}).json()
    scene_map = _map(client, campaign["id"])
    shown = client.post("/api/player-display/show-map", json={"scene_map_id": scene_map["id"]}).json()
    assert not shown["payload"].get("fog")
    enabled = client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable")
    assert enabled.status_code == 200
    assert "player_display" not in enabled.json()  # Existing FogMaskOut contract.
    display = client.get("/api/player-display").json()
    assert display["revision"] == shown["revision"] + 1
    assert display["payload"]["fog"]["mask_id"] == enabled.json()["id"]
    assert display["payload"]["fog"]["enabled"] is True
    mask = client.get(display["payload"]["fog"]["mask_url"])
    assert mask.status_code == 200
    assert Image.open(io.BytesIO(mask.content)).convert("L").getextrema() == (0, 0)
    again = client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable")
    assert again.json()["id"] == enabled.json()["id"]
    assert client.get("/api/player-display").json() == display

    other_map = _map(client, campaign["id"])
    client.post(f"/api/scene-maps/{other_map['id']}/fog/enable")
    assert client.get("/api/player-display").json() == display
    client.post("/api/player-display/blackout")
    blackout = client.get("/api/player-display").json()
    client.post(f"/api/scene-maps/{scene_map['id']}/fog/enable")
    assert client.get("/api/player-display").json() == blackout
