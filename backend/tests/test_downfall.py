from collections import Counter

from backend.app import downfall, terrain
from backend.tests.test_api import (
    _assign_scene_map,
    _client,
    _create_campaign,
    _create_scene,
)
from backend.tests.test_terrain import show


def test_previous_downfall_prints_keep_their_3d_board():
    from backend.app import bavlorna, downfall_lake

    for source, board in [
        ("8a5f3b6dab01ef8888a097d485931345f40123aa853de2818db9c037455e243d", downfall),
        ("deac22b31079fcb35d7d55efb14d0a45b4d9ca776efd9575434f932efd405eae", downfall_lake),
        ("f9b91c11f1b340b3b715f3b3a0a58d18694cff1c2695a3d5bab6036845d36dce", bavlorna),
        ("e71c2e104e6d0876721d70bc378f9ac190cf27b6a5d15e8c7af1b5322cd21aec", downfall),
        ("3334c633f25dc1083c6a0a531529cab5bcca790a82d5f02f72e611f2bc374054", downfall_lake),
        ("2c9bcdf4138ad98a59fff2c05862bf3bca87c859d426f31768021311ec2f0284", bavlorna),
    ]:
        size = board.ART["image"]
        assert terrain.terrain_id(source, size["width"], size["height"]) == board.KIND
        assert terrain.terrain_id(source, size["height"], size["width"]) == terrain.TABLE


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


def test_cottage_entrances_and_roundtrip(seeded_settings):
    from backend.app import bavlorna as house
    from backend.app import downfall_lake as lake

    client = _client(seeded_settings)
    cid = _create_campaign(client)["id"]
    sid = _create_scene(client, cid)["id"]

    def load(module):
        response = client.post(
            f"/api/campaigns/{cid}/bundled-maps",
            json={"pack_id": "witchlight-v1", "asset_id": module.ART["id"]},
        )
        assert response.is_success, response.text
        record = response.json()["map"]
        assert record["terrain"] == module.KIND
        return record["id"]

    lake_id, house_id = load(lake), load(house)
    table = _assign_scene_map(client, cid, sid, lake_id, is_active=True)
    lake_url = "/api/scene-maps/" + table["id"]
    assert len({c["on"] for c in house.BOARD["cells"]}) == 19
    assert {c["level"] for c in house.BOARD["cells"]} == {1, 2, 3}
    assert all(
        p["name"].split(" · ")[0] == house.BOARD["cells"][p["cell"]]["on"]
        for p in house.CAST
    )
    locations = {
        "hatch": 1,
        "south": 6,
        "D4": 1,
        "D11": 3,
        "D13": 6,
        "D19": 6,
        "stairs": 4,
        "west": 2,
        "north": 1,
        "study": 10,
        "guest": 8,
        "yon": 11,
        "thither": 11,
        "cages": 14,
        "dining": 16,
        "still": 17,
        "kitchen": 13,
        "attic": 18,
        "bedroom": 18,
        "hoard": 19,
    }
    assert locations.keys() == house.PASSAGES.keys()
    for key, room in locations.items():
        first = house.landing(house.KIND, key, {p["cell"] for p in house.CAST})
        assert house.BOARD["cells"][first]["on"] == f"B{room}"
        group = set()
        for _ in range(6):
            spot = house.landing(lake.KIND, key, group)
            assert spot is not None and spot not in group
            assert lake.BOARD["cells"][spot]["on"] == "cottage"
            group.add(spot)
        for module in (house, lake):
            i = house.landing(module.KIND, key, set())
            assert i is not None
            x, y = terrain.pixels(i, module.KIND)
            assert (
                0 < x < module.ART["image"]["width"]
                and 0 < y < module.ART["image"]["height"]
            )
    source = client.get(lake_url + "/tokens").json()
    doll = next(t for t in source["tokens"] if t["miniature"] == "clapperclaw")
    assert len(show(client, lake_url)["tokens"]) == 83

    def move(url, version, target, entry="D13", token=doll["id"]):
        return client.post(
            url + "/terrain/cross",
            json={
                "version": version,
                "map_id": target,
                "token_id": token,
                "passage": entry,
            },
        )

    assert move(lake_url, source["version"], lake_id).status_code == 422
    assert move(lake_url, source["version"], house_id, "wrong").status_code == 422
    result = move(lake_url, source["version"], house_id)
    assert result.is_success, result.text
    data = result.json()
    assert data["section"] == "B6" and not data["destination"]["is_active"]
    assert data["player_display"]["payload"]["scene_map_id"] == table["id"]
    assert len(data["player_display"]["payload"]["tokens"]) == 82
    assert move(lake_url, source["version"], house_id).status_code == 409
    interior = "/api/scene-maps/" + data["destination"]["id"]

    def find(board):
        return next(t for t in board["tokens"] if t["id"] == doll["id"])

    inside = find(data["arrivals"])
    assert inside["surface"] == "B6" and inside["name"] == doll["name"]
    assert len(data["arrivals"]["tokens"]) == len(house.CAST) + 1 == 42
    assert len({(t["x"], t["y"]) for t in data["arrivals"]["tokens"]}) == 42
    visited = move(lake_url, data["source"]["version"], house_id, "hatch", None).json()
    assert visited["destination"]["is_active"] and visited["player_display"] is None
    assert visited["arrivals"] == data["arrivals"]
    visible = show(client, interior)
    assert len(visible["tokens"]) == len(house.BOARD["preview"]) + 1
    assert not {t["miniature"] for t in visible["tokens"]} & {
        "shadow",
        "dragon",
        "ooze",
        "gloam",
        "bird",
    }
    assert client.post(interior + "/fog/enable").is_success
    assert show(client, interior)["tokens"] == []
    out = move(interior, data["arrivals"]["version"], lake_id, "D19").json()
    assert out["destination"]["id"] == table["id"]
    assert len(out["arrivals"]["tokens"]) == 89
    back = find(out["arrivals"])
    assert back["surface"] == "cottage"
    for field in (
        "id",
        "name",
        "miniature",
        "visibility",
        "entity_id",
        "rotation",
        "width",
        "height",
        "label_visibility",
    ):
        assert back[field] == doll[field]
    assert not out["player_display"]
    assert not move(lake_url, out["arrivals"]["version"], house_id, "north").json()[
        "player_display"
    ]
    assert client.get(interior + "/fog").json()["revision"] == 1
