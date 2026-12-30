import sqlite3

from backend.app import terrain
from backend.app.storage_export import create_export_archive, restore_export_archive
from backend.tests.test_api import (
    _assign_scene_map, _client, _create_campaign, _create_map, _create_scene, _upload_image,
)


def make_board(client, court=True):
    cid = _create_campaign(client)["id"]
    sid = _create_scene(client, cid)["id"]
    if court:
        record = client.post(
            f"/api/campaigns/{cid}/bundled-maps",
            json={"pack_id": "myroll_battle_maps_production_v1", "asset_id": terrain.BOARD["map"]},
        ).json()["map"]
        assert record["terrain"] == terrain.COURT
    else:
        asset = _upload_image(client, cid, kind="map_image", visibility="public_displayable", name="Map")
        record = _create_map(client, cid, asset["id"], "Map")
        assert record["terrain"] == terrain.TABLE
    scene_map = _assign_scene_map(client, cid, sid, record["id"], is_active=True)
    assert scene_map["view_3d"] is False
    url = f"/api/scene-maps/{scene_map['id']}"
    assert client.patch(url, json={"view_3d": True}).json()["view_3d"]
    return url


def show(client, url):
    return client.post("/api/player-display/show-map", json={"scene_map_id": url.split("/")[-1]}).json()["payload"]


def test_court_places_pieces_across_blocked_bridge_and_shares_visible_positions(seeded_settings):
    client = _client(seeded_settings)
    url = make_board(client)
    version = client.get(url + "/tokens").json()["version"]
    board = client.post(url + "/terrain/company", json={"version": version}).json()["board"]
    assert client.get(url + "/tokens").json()["version"] == board["version"]
    assert client.post(url + "/terrain/company", json={"version": version}).status_code == 409
    people = {t["miniature"]: t for t in board["tokens"]}
    mage, guard = people["azure"], people["red"]
    assert (mage["x"], mage["y"]) == (guard["x"], guard["y"])
    assert (mage["surface"], guard["surface"]) == ("court", "bridge")
    assert show(client, url)["terrain"] == terrain.COURT
    command = {"version": board["version"], "token_id": mage["id"]}
    move = url + "/terrain/move"
    assert client.post(move, json=dict(command, cell=999)).status_code == 422
    assert client.post(move, json=dict(command, cell=terrain.BOARD["positions"]["red"])).status_code == 409
    # A blocked bridge cannot restrict the GM's choice of destination for any miniature.
    bridge = terrain.CELL_BY_SUPPORT["bridge", 2.5, 1.5]
    blocked = client.post(move, json=dict(command, token_id=people["chest"]["id"], cell=bridge)).json()
    command["version"] = blocked["board"]["version"]
    target = terrain.BOARD["rope"][-1]
    wolf_id = people["wolf"]["id"]
    placed = client.post(move, json=dict(command, token_id=wolf_id, cell=target)).json()
    assert placed["route"] == []
    public = placed["player_display"]["payload"]
    assert "motion" not in public
    wolf = next(t for t in public["tokens"] if t["id"] == wolf_id)
    assert (wolf["x"], wolf["y"]) == terrain.pixels(target)
    assert wolf["surface"] == "gallery"
    command.update(version=placed["board"]["version"], cell=target)
    assert client.post(move, json=command).status_code == 409
    command["cell"] = next(i for i, c in enumerate(terrain.BOARD["cells"]) if c["on"] == "gallery"
                           and i != target and i not in terrain.BOARD["positions"].values())
    result = client.post(move, json=command).json()
    assert result["route"] == [] and "motion" not in result["player_display"]["payload"]
    assert client.post(move, json=command).status_code == 409
    saved = client.get(url + "/tokens").json()
    assert next(t for t in saved["tokens"] if t["id"] == mage["id"])["surface"] == "gallery"
    client.patch("/api/tokens/" + mage["id"], json={"visibility": "gm_only"})
    public = show(client, url)
    assert mage["id"] not in str(public)
    private = client.post(move, json={**command, "version": client.get(url + "/tokens").json()["version"],
                                     "cell": terrain.BOARD["positions"]["azure"]}).json()
    assert private["player_display"] is None
    assert client.post(url + "/fog/enable").is_success
    masked = show(client, url)
    assert masked["terrain"] == terrain.COURT and masked["fog"]["enabled"]
    assert masked["tokens"] == []


def test_table_uses_original_pixels_and_public_view_is_pinned(seeded_settings):
    client = _client(seeded_settings)
    url = make_board(client, court=False)
    assert show(client, url)["terrain"] == terrain.TABLE
    token = client.post(url + "/tokens", json={"name": "PC", "visibility": "player_visible"}).json()["token"]
    version = client.get(url + "/tokens").json()["version"]
    command = {"version": version, "token_id": token["id"]}
    assert client.post(url + "/terrain/move", json=dict(command, cell=54)).status_code == 422
    assert client.post(url + "/terrain/move", json=dict(command, x=-1, y=2)).status_code == 422
    placed = client.post(url + "/terrain/move", json=dict(command, x=1.5, y=2)).json()["board"]["tokens"][0]
    assert placed["x"] == 1.5 and placed["y"] == 2
    client.patch(url, json={"view_3d": False})
    updated = client.patch("/api/tokens/" + token["id"], json={"x": 3}).json()
    assert updated["player_display"]["payload"]["terrain"] == terrain.TABLE
    assert "terrain" not in show(client, url)


def test_staged_display_and_restored_campaign_keep_support_and_visibility(seeded_settings, tmp_path):
    client = _client(seeded_settings)
    url = make_board(client)
    version = client.get(url + "/tokens").json()["version"]
    tokens = client.post(url + "/terrain/company", json={"version": version}).json()["board"]["tokens"]
    guard = next(t for t in tokens if t["miniature"] == "red")
    mage = next(t for t in tokens if t["miniature"] == "azure")
    token_url = "/api/tokens/" + guard["id"]
    client.patch(token_url, json={"name": "Private captain", "label_visibility": "gm_only"})
    client.patch("/api/tokens/" + mage["id"], json={"visibility": "gm_only"})
    scene = "/api/scenes/" + guard["scene_id"]
    assert client.patch(scene + "/context", json={"staged_display_mode": "active_map"}).is_success
    projection = client.post(scene + "/publish-staged-display").json()["payload"]
    assert projection == show(client, url)
    assert projection["terrain"] == terrain.COURT
    assert mage["id"] not in str(projection) and "Private captain" not in str(projection)
    assert next(t for t in projection["tokens"] if t["id"] == guard["id"])["surface"] == "bridge"

    backup = create_export_archive(seeded_settings)
    restored = restore_export_archive(backup.path, tmp_path / "restored")
    with sqlite3.connect(restored / "myroll.dev.sqlite3") as db:
        assert db.execute(
            "SELECT surface, miniature, view_3d FROM scene_map_tokens t "
            "JOIN scene_maps s ON t.scene_map_id = s.id WHERE t.id = ?", (guard["id"],)
        ).fetchone() == ("bridge", "red", 1)

    # Editing a name or resizing in 2D preserves support. Repositioning on the source
    # image is an explicit return to ground level.
    assert client.patch(token_url, json={"width": 60}).json()["token"]["surface"] == "bridge"
    assert client.patch(token_url, json={"x": 17}).json()["token"]["surface"] is None
