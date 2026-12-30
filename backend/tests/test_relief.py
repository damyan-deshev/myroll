import gzip
import struct
from collections import Counter
from itertools import pairwise
from types import SimpleNamespace

import pytest

from backend.app import terrain
from backend.app.map_index import IMAGES
from backend.tests.test_api import (
    _assign_scene_map,
    _client,
    _create_campaign,
    _create_scene,
)
from backend.tests.test_terrain import make_board, show


def test_outdoor_catalog():
    assert Counter(board["landscape"] for board in terrain.RELIEFS.values()) == {
        "cliff": 19,
        "beach": 17,
        "forest": 33,
        "glade": 13,
        "garden": 17,
    }
    assert {
        b["map"] for b in terrain.RELIEFS.values() if b["landscape"] == "cliff"
    } == {
        b["map"]
        for b in terrain.BOARDS.values()
        if "waterfall_cliff_crossing" in b["map"]
    }


@pytest.mark.parametrize("channel", ("rapid", "fork", "shelf"))
def test_baked_water_moves_through_loop(channel):
    binary = gzip.decompress((IMAGES / "water" / (channel + ".bin")).read_bytes())
    assert struct.unpack_from("<4sHH", binary) == (b"MRW1", 48, 96)
    length = 48**3
    assert len(binary) == 8 + 96 * length
    samples = memoryview(binary)[8:]
    fields = [samples[k : k + length] for k in range(0, len(samples), length)]
    assert len({hash(frame) for frame in fields}) == 96
    # Compare occupied volume across the wrap with the largest step inside the cycle.
    amounts = [sum(frame) for frame in fields]
    assert min(amounts) > length
    assert abs(amounts[-1] - amounts[0]) < 2 * max(
        abs(a - b) for a, b in pairwise(amounts)
    )


@pytest.mark.parametrize("kind", terrain.RELIEFS)
def test_one_support_per_square_and_connected_climbs(kind):
    b = terrain.RELIEFS[kind]
    cells, starts = b["cells"], b["positions"]
    g = b["grid"]
    assert len(cells) == len({(c["x"], c["y"]) for c in cells})
    assert sum(c["z"] == 0 for c in cells) > 0.8 * len(cells)
    assert not b["surfaces"] and not b["rope"]
    pieces = []
    for name, i in starts.items():
        x, y = terrain.pixels(i, kind)
        pieces.append(
            SimpleNamespace(id=name, miniature=name, x=x, y=y, surface=cells[i]["on"])
        )
    for i, c in enumerate(cells):
        x, y = terrain.pixels(i, kind)
        assert terrain.cell_of(SimpleNamespace(x=x, y=y, surface="deck1"), kind) == i
        if b["landscape"] == "cliff":
            assert x / g["pxPerCell"] >= 2
            assert x / g["pxPerCell"] >= 6 or y / g["pxPerCell"] >= 5
        assert c["z"] in (0, 0.5, 1, 1.5, 2)
        assert (c["on"] == "court") == (c["z"] == 0)
        assert c["next"]
        for j in c["next"]:
            n = cells[j]
            assert i in n["next"] and abs(n["z"] - c["z"]) <= 1
            assert abs(n["x"] - c["x"]) + abs(n["y"] - c["y"]) == 1
    for actor in pieces:
        occupied = set(starts.values()) - {starts[actor.id]}
        seen = set()
        todo = [starts[actor.id]]
        while todo:
            i = todo.pop()
            if i not in occupied and i not in seen:
                seen.add(i)
                todo.extend(cells[i]["next"])
        assert len(seen | occupied) == len(cells)
        dest = (
            max(seen, key=lambda k: cells[k]["z"])
            if actor.id != "red"
            else next(k for k in seen if not cells[k]["z"])
        )
        placed = SimpleNamespace(**vars(actor))
        terrain.move(placed, SimpleNamespace(cell=dest, x=None, y=None), pieces, kind, None)
        assert terrain.cell_of(placed, kind) == dest
        assert placed.surface == cells[dest]["on"]


def test_publish_switch_drag_and_fog_on_waterfall(seeded_settings):
    client = _client(seeded_settings)
    assert (
        client.patch(make_board(client), json={"view_relief": True}).status_code == 422
    )
    cid = _create_campaign(client)["id"]
    sid = _create_scene(client, cid)["id"]
    kind = "rise-waterfall-cliff-crossing-001-v1"
    relief = terrain.RELIEF_IDS[kind]
    layout = client.get("/api/terrain/" + relief).json()
    record = client.post(
        f"/api/campaigns/{cid}/bundled-maps",
        json={"pack_id": "myroll_battle_maps_production_v1", "asset_id": layout["map"]},
    ).json()["map"]
    link = _assign_scene_map(client, cid, sid, record["id"], is_active=True)
    assert not link["view_relief"]
    url = "/api/scene-maps/" + link["id"]
    assert client.patch(url, json={"view_3d": True, "view_relief": True}).json()[
        "view_relief"
    ]
    version = client.get(url + "/tokens").json()["version"]
    add = url + "/terrain/company"
    assert client.post(add, json={"version": version}).status_code == 409
    state = client.post(add, json={"version": version, "relief": True}).json()["board"]
    assert show(client, url)["terrain"] == relief
    wolf = next(t for t in state["tokens"] if t["miniature"] == "wolf")
    target = next(
        i
        for i, c in enumerate(layout["cells"])
        if c["z"] == 2 and i not in layout["positions"].values()
    )
    move = {"version": state["version"], "token_id": wolf["id"], "cell": target}
    endpoint = url + "/terrain/move"
    assert client.post(endpoint, json=move).status_code == 409
    move["relief"] = True
    assert (
        client.post(endpoint, json=dict(move, cell=len(layout["cells"]))).status_code
        == 422
    )
    result = client.post(endpoint, json=move).json()
    public = result["player_display"]["payload"]
    assert result["route"] == [] and "motion" not in public
    placed = next(t for t in public["tokens"] if t["id"] == wolf["id"])
    assert (placed["x"], placed["y"]) == terrain.pixels(target, relief)
    saved = result["board"]
    assert (
        next(t for t in saved["tokens"] if t["id"] == wolf["id"])["surface"]
        == "relief-ledge"
    )
    assert client.patch(url, json={"view_3d": False}).json()["view_relief"]
    assert client.get(url + "/tokens").json() == saved
    assert "terrain" not in show(client, url)
    client.patch(url, json={"view_3d": True, "view_relief": False})
    assert show(client, url)["terrain"] == kind
    move.update(cell=layout["positions"]["wolf"], version=saved["version"])
    assert client.post(endpoint, json=move).status_code == 409
    client.patch(url, json={"view_relief": True})
    payload = client.post(endpoint, json=move).json()["player_display"]["payload"]
    assert payload["terrain"] == kind and "motion" not in payload
    assert client.post(url + "/fog/enable").is_success
    assert client.get("/api/player-display").json()["payload"]["terrain"] == kind
    assert show(client, url)["terrain"] == terrain.RELIEF_IDS[kind]
