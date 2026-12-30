import json
from collections import Counter, defaultdict
from types import SimpleNamespace

import pytest

from backend.app import terrain
from backend.tests.test_api import (
    _assign_scene_map,
    _client,
    _create_campaign,
    _create_scene,
)
from backend.tests.test_terrain import show


def test_atlas_uses_distinct_existing_maps_and_exact_dimensions():
    pack = terrain.ROOT.parent / "asset_packs" / "myroll_battle_maps_production_v1"
    by_id = {a["id"]: a for a in json.loads((pack / "manifest.json").read_text())["assets"]}
    assert Counter(len(b["decks"]) + 1 for b in terrain.PLANS.values()) == {
        2: 224, 3: 259, 4: 93, 5: 24, 6: 7,
    }
    assert {b["map"] for b in terrain.BOARDS.values()} == set(by_id)
    assert len(terrain.COLLECTION) == 457
    assert len({json.dumps([(d["tiles"], d["stairs"]) for d in p["decks"]])
                for p in terrain.COLLECTION.values()}) == len(terrain.COLLECTION)
    assert sum(bool(p.get("boss")) for p in terrain.COLLECTION.values()) == 69
    assert sum(bool(p.get("crawl")) for p in terrain.COLLECTION.values()) == 128
    assert len({b["source"] for b in terrain.BOARDS.values()}) == 608
    assert len({b["title"] for b in terrain.PLANS.values()}) == 607
    assert Counter(len(b["decks"]) + 1 for b in terrain.EXPANSION.values()) == {2: 50, 3: 50}
    categories = Counter((by_id[p["map"]]["categoryKey"], len(p["decks"])) for p in terrain.EXPANSION.values())
    assert len(categories) == 50 and set(categories.values()) == {2}
    for kind, plan in terrain.PLANS.items():
        asset = by_id[plan["map"]]
        assert all(asset["grid"][key] == value for key, value in plan["grid"].items())
        width, height = asset["image"]["width"], asset["image"]["height"]
        checksum = asset["checksum"]["sha256"]
        assert terrain.terrain_id(checksum, width, height) == kind
        assert terrain.terrain_id(checksum, width + 1, height) == terrain.TABLE


@pytest.mark.parametrize("kind", terrain.PLANS)
def test_connected_supports_and_traversable_stairs(kind):
    b = terrain.BOARDS[kind]
    cells, starts = b["cells"], b["positions"]
    g = b["grid"]
    top = len(terrain.PLANS[kind]["decks"])
    levels = set(range(top + 1))
    assert {c["level"] for c in cells} == levels
    occupied = {cells[i]["level"] for i in starts.values()}
    assert {0, top} <= occupied <= levels
    if kind not in terrain.COLLECTION:
        assert occupied == levels
    if b.get("boss"):
        assert cells[starts["red"]]["on"] == f"deck{top}"
        assert b["crown"] in {"gate", "fang", "laurel", "eclipse"}
        if g["cols"] >= 20:
            assert len(terrain.PLANS[kind]["decks"][-1]["stairs"]) >= 2
    if top == 5:
        assert b["boss"]
        assert [len(d["stairs"]) for d in terrain.PLANS[kind]["decks"]] == [3, 2, 2, 2, 2]
    heights = defaultdict(list)
    for i, c in enumerate(cells):
        x, y = terrain.pixels(i, kind)
        assert 0 < x < g["cols"] * g["pxPerCell"] and 0 < y < g["rows"] * g["pxPerCell"]
        assert terrain.cell_of(SimpleNamespace(x=x, y=y, surface=c["on"]), kind) == i
        assert c["on"] in b["labels"]
        assert all(abs(z - c["z"]) >= 2 for z in heights[x, y])
        heights[x, y].append(c["z"])
        assert c["next"] and len(c["next"]) == len(set(c["next"]))
        for j in c["next"]:
            n = cells[j]
            assert i in n["next"]
            assert abs(c["x"] - n["x"]) + abs(c["y"] - n["y"]) == 1
            assert abs(c["z"] - n["z"]) <= .5
        if c["on"].startswith("stair"):
            assert sorted(cells[j]["z"] - c["z"] for j in c["next"]) == [-.5, .5]
    assert any(len(stack) > 1 for stack in heights.values())
    pieces = []
    for model, i in starts.items():
        x, y = terrain.pixels(i, kind)
        pieces.append(SimpleNamespace(id=model, x=x, y=y, surface=cells[i]["on"], miniature=model))
    for actor in pieces:
        blocked = {starts[t.id] for t in pieces if t is not actor}
        todo, visited = [starts[actor.id]], set()
        while todo:
            i = todo.pop()
            if i not in visited and i not in blocked:
                visited.add(i)
                todo.extend(cells[i]["next"])
        assert len(visited) + len(blocked) == len(cells)
        dest = 0 if cells[starts[actor.id]]["level"] else top
        target = next(i for i in visited if cells[i]["level"] == dest and not cells[i]["on"].startswith("stair"))
        placed = SimpleNamespace(**vars(actor))
        terrain.move(placed, SimpleNamespace(cell=target, x=None, y=None), pieces, kind, None)
        assert terrain.cell_of(placed, kind) == target
        assert placed.surface == cells[target]["on"]


def test_registered_layout_publication_and_placement(seeded_settings):
    client = _client(seeded_settings)
    assert client.get("/api/terrain/unknown").status_code == 404
    cid = _create_campaign(client)["id"]
    sid = _create_scene(client, cid)["id"]
    for kind in ("rise-merchant-v1", "rise-nebula-v1", "rise-coliseum-v1",
                 "rise-hoard-v1", "rise-delta-v1", "rise-arena-lair-006-v1",
                 "rise-astral-orrery-006-v1", "rise-small-chamber-004-v1", "rise-cave-complex-031-v1"):
        layout = client.get("/api/terrain/" + kind).json()
        assert layout == terrain.BOARDS[kind]
        board = client.post(f"/api/campaigns/{cid}/bundled-maps", json={
            "pack_id": "myroll_battle_maps_production_v1", "asset_id": layout["map"]
        }).json()["map"]
        assert board["terrain"] == kind
        link = _assign_scene_map(client, cid, sid, board["id"], is_active=True)
        url = "/api/scene-maps/" + link["id"]
        assert client.patch(url, json={"view_3d": True}).is_success
        v = client.get(url + "/tokens").json()["version"]
        state = client.post(url + "/terrain/company", json={"version": v}).json()["board"]
        assert show(client, url)["terrain"] == kind
        tokens = {t["miniature"]: t for t in state["tokens"]}
        move = {"version": state["version"], "token_id": tokens["wolf"]["id"]}
        assert client.post(url + "/terrain/move", json=dict(move, x=10, y=10)).status_code == 422
        assert client.post(url + "/terrain/move", json=dict(move, cell=layout["positions"]["red"])).status_code == 409
        highest = "deck" + str(len(terrain.PLANS[kind]["decks"]))
        target = next(i for i, c in enumerate(layout["cells"])
                      if c["on"] == highest and i not in layout["positions"].values())
        result = client.post(url + "/terrain/move", json=dict(move, cell=target)).json()
        assert result["route"] == []
        payload = result["player_display"]["payload"]
        assert "motion" not in payload
        public = next(t for t in payload["tokens"] if t["id"] == tokens["wolf"]["id"])
        assert (public["x"], public["y"], public["surface"]) == (*terrain.pixels(target, kind), highest)
        saved = client.get(url + "/tokens").json()["tokens"]
        assert next(t for t in saved if t["id"] == tokens["wolf"]["id"])["surface"] == highest
        assert client.post(url + "/fog/enable").is_success
        assert show(client, url)["terrain"] == kind
