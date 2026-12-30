from collections import Counter

from backend.app import downfall, terrain
from backend.tests.test_api import (
    _assign_scene_map,
    _client,
    _create_campaign,
    _create_scene,
)
from backend.tests.test_terrain import show


def test_downfall_cast_is_independent_and_playable(seeded_settings):
    client = _client(seeded_settings)
    cid = _create_campaign(client)["id"]
    record = client.post(
        f"/api/campaigns/{cid}/bundled-maps",
        json={"pack_id": "witchlight-v1", "asset_id": downfall.BOARD["map"]},
    ).json()["map"]
    assert record["terrain"] == downfall.KIND

    def assign():
        sid = _create_scene(client, cid)["id"]
        scene_map = _assign_scene_map(client, cid, sid, record["id"], is_active=True)
        assert scene_map["view_3d"]
        return f"/api/scene-maps/{scene_map['id']}"

    url = assign()
    board = client.get(url + "/tokens").json()
    tokens = board["tokens"]
    assert (
        len({(t["x"], t["y"]) for t in tokens}) == len({t["id"] for t in tokens}) == 33
    )
    assert Counter(t["miniature"] for t in tokens) == {
        "ickrind": 1,
        "ember": 6,
        "clapperclaw": 1,
        "old-king": 10,
        "gullop": 1,
        "snoodle": 1,
        "harpist": 1,
        "knight": 5,
        "courtier": 7,
    }
    assert all(t["y"] < 544 for t in tokens if t["miniature"] == "old-king")
    public = show(client, url)
    assert public["terrain"] == downfall.KIND
    assert len(public["tokens"]) == 33 and all(not t["name"] for t in public["tokens"])
    doll = next(t for t in tokens if t["miniature"] == "clapperclaw")
    assert (doll["x"], doll["y"], doll["surface"]) == (1120, 544, "bridge")
    move = url + "/terrain/move"
    command = {"version": board["version"], "token_id": doll["id"]}
    assert (
        client.post(move, json=dict(command, cell=downfall.CELL[10, 3])).status_code
        == 409
    )
    target = downfall.CELL[0, -3]
    moved = client.post(move, json=dict(command, cell=target)).json()
    public = moved["player_display"]["payload"]
    assert moved["route"] == [] and "motion" not in public
    placed = next(t for t in public["tokens"] if t["id"] == doll["id"])
    assert (placed["x"], placed["y"], placed["surface"]) == (1120, 736, "lake")
    assert placed["rotation"] == doll["rotation"]
    assert client.post(move, json=dict(command, cell=target)).status_code == 409
    assert (
        client.post(
            url + "/terrain/company", json={"version": moved["board"]["version"]}
        ).status_code
        == 409
    )
    assert client.patch(
        "/api/tokens/" + doll["id"], json={"visibility": "gm_only"}
    ).is_success
    assert doll["id"] not in str(show(client, url))
    assert client.post(url + "/fog/enable").is_success
    masked = show(client, url)
    assert masked["terrain"] == downfall.KIND and masked["tokens"] == []
    target = next(t for t in tokens if t["miniature"] == "ickrind")
    rect = {"x": target["x"] - 4, "y": target["y"] - 4, "width": 8, "height": 8}
    for mode, expected in (("reveal", [target["id"]]), ("hide", [])):
        result = client.post(
            url + "/fog/operations",
            json={"operations": [{"type": mode + "_rect", "rect": rect}]},
        ).json()["player_display"]["payload"]
        assert result["terrain"] == downfall.KIND
        assert [t["id"] for t in result["tokens"]] == expected
    assert client.patch(url, json={"view_3d": False}).is_success
    assert show(client, url)["tokens"] == []
    revealed = client.post(
        url + "/fog/operations", json={"operations": [{"type": "reveal_all"}]}
    ).json()["player_display"]["payload"]
    assert "terrain" not in revealed and len(revealed["tokens"]) == 32
    assert doll["id"] not in str(revealed)
    fresh = client.get(assign() + "/tokens").json()["tokens"]
    assert not {t["id"] for t in tokens}.intersection(t["id"] for t in fresh)
    saved = client.get(url + "/tokens").json()["tokens"]
    assert next(t for t in saved if t["id"] == doll["id"])["surface"] == "lake"
    assert len(fresh) == len(saved) == 33


def test_placements_agree_with_grid():
    for index, cell in enumerate(downfall.BOARD["cells"]):
        x, y = terrain.pixels(index, downfall.KIND)
        assert 0 < x < 2240 and 0 < y < 1088
        assert downfall.CELL[cell["x"], cell["y"]] == index
    assert not downfall.RESERVED.intersection(downfall.CELL)
    assert all(p["cell"] < len(downfall.CELL) for p in downfall.CAST)


def test_murky_lake_cast_and_cross_district_move(seeded_settings):
    from backend.app import downfall_lake as lake

    client = _client(seeded_settings)
    cid = _create_campaign(client)["id"]
    sid = _create_scene(client, cid)["id"]
    asset = client.post(
        f"/api/campaigns/{cid}/bundled-maps",
        json={
            "pack_id": "witchlight-v1",
            "asset_id": lake.ART["id"],
        },
    )
    assert asset.is_success, asset.text
    record = asset.json()["map"]
    assert record["terrain"] == lake.KIND
    scene_map = _assign_scene_map(client, cid, sid, record["id"], is_active=True)
    url = f"/api/scene-maps/{scene_map['id']}"
    data = client.get(url + "/tokens").json()
    assert len({(t["x"], t["y"]) for t in data["tokens"]}) == len(lake.CAST) == 89
    assert len(lake.BOARD["lake"]["sites"]) == 19
    assert len({terrain.pixels(i, lake.KIND) for i in range(len(lake.CELL))}) == len(
        lake.CELL
    )
    public = show(client, url)
    assert public["terrain"] == lake.KIND
    assert len(public["tokens"]) == 83
    assert not {t["miniature"] for t in public["tokens"]} & {"merrow", "sprite"}
    assert all(t["name"] is None for t in public["tokens"])
    doll = next(t for t in data["tokens"] if t["miniature"] == "clapperclaw")
    move = client.post(
        url + "/terrain/move",
        json={
            "token_id": doll["id"],
            "version": data["version"],
            "cell": lake.CELL[16 - lake.OX, lake.OZ - 26],
        },
    )
    assert move.is_success, move.text
    assert (
        next(
            t
            for t in move.json()["player_display"]["payload"]["tokens"]
            if t["id"] == doll["id"]
        )["surface"]
        == "cottage"
    )
    assert client.post(url + "/fog/enable").is_success
    assert show(client, url)["tokens"] == []
