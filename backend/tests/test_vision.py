"""Spatial invariants and the GM / shared-display publication boundary."""

import base64
from types import SimpleNamespace

import pytest
from PIL import Image

from backend.app import bavlorna, downfall_lake, terrain
from backend.app.sight_geometry import Grid, Point, Space, Wall, intersects, sphere
from backend.app.vision import (
    BRIGHT,
    DIM,
    HIDDEN,
    MEMORY,
    MONO,
    OUTLINE,
    Panel,
    Senses,
    Settings,
    Source,
    Zone,
    calculate,
    eye,
)
from backend.tests.test_api import _client
from backend.tests.test_terrain import make_board, show


def paper(**kwargs):
    return SimpleNamespace(
        **dict(
            {
                "width": 300,
                "height": 10,
                "grid_size_px": 10,
                "grid_offset_x": 0,
                "grid_offset_y": 0,
            },
            **kwargs,
        )
    )


def layout(kind, **kwargs):
    g = terrain.LAYOUTS[kind]["grid"]
    return Space(
        paper(width=g["cols"] * g["pxPerCell"], height=g["rows"] * g["pxPerCell"]),
        kind,
        Settings(**kwargs),
    )


def test_closed_segments_height_collinearity_corners_and_endpoints():
    a, b = Point(0, 0, 1), Point(4, 4, 5)
    assert intersects(a, b, Wall(2, 2, 2, 4, 1, 3))
    assert intersects(b, a, Wall(2, 2, 2, 4, 1, 3))
    assert not intersects(a, b, Wall(2, 2, 2, 4, 1, 2.99))
    assert not intersects(a, b, Wall(2, 2, 2, 4, 3.01, 6))
    assert intersects(a, b, Wall(3, 3, 1, 1, 2.25, 2.51))
    assert not intersects(a, b, Wall(3, 3, 1, 1, 5, 6))
    assert not intersects(a, b, Wall(-4, -4, -1, -1))
    assert intersects(a, Point(0, 0, 3), Wall(0, -1, 0, 1, 2, 5))
    assert not intersects(a, Point(0, 0, 3), Wall(0.1, -1, 0.1, 1, 2, 5))
    assert not sphere(a, b, Point(5, 5, 6), 1)
    assert sphere(a, b, Point(2, 2, 3), 0.2)
    assert sphere(a, a, a, 1)
    assert not sphere(a, b, Point(2, 2, 3, 1), 9)


def test_partial_edge_cells_and_any_gm_paint_wins():
    b = paper(grid_offset_x=4.5)
    g = Grid.create(b, terrain.TABLE, 5)
    assert (g.left, g.cols) == (-5.5, 31)
    assert [g.index(x, 0) for x in (0, 4.49, 4.5, 300)] == [0, 0, 1, 30]
    cfg = Settings(mode="party", zones=[Zone(kind="reveal", radius=1000, x=25, y=5)])
    space = Space(b, terrain.TABLE, cfg)
    mask = Image.new("L", (300, 10), 255)
    mask.putpixel((11, 3), 0)
    assert calculate(space, cfg, {}, manual=mask).states[:3] == bytes(
        [BRIGHT, HIDDEN, BRIGHT]
    )
    assert not any(calculate(space, cfg, {}, manual=False).states)


def solve(
    s=None,
    *,
    zones=None,
    ambient="dark",
    walls=None,
    opened=None,
    actors=None,
    **kwargs,
):
    cfg = Settings(
        mode="party",
        ambient=ambient,
        zones=zones or [],
        walls=walls or [],
        opened=opened or [],
    )
    return calculate(
        Space(paper(), terrain.TABLE, cfg),
        cfg,
        {"pc": (0, s or Senses(shares=True)), **(actors or {})},
        **kwargs,
    )


def test_ordinary_darkness_local_and_distant_lights_and_torch():
    pc = Senses(shares=True, dark=60)
    assert solve(pc).states[12:14] == bytes([MONO, HIDDEN])
    assert solve(pc, ambient="dim").states[12:14] == bytes([BRIGHT, DIM])
    assert solve(pc, ambient="day").states[-1] == BRIGHT
    lamp = Senses(source=Source(kind="light", radius=20, fringe=20))
    r = solve(actors={"torch": (20, lamp)})
    assert list(r.states[11:17]) == [0, DIM, DIM, DIM, DIM, BRIGHT]
    assert r.actors == {"torch": BRIGHT}
    assert solve(Senses(shares=True, source=lamp.source)).states[8:10] == bytes(
        [DIM, HIDDEN]
    )
    assert (
        solve(zones=[Zone(x=25, y=5, kind="dark", radius=5)], ambient="day").states[5]
        == BRIGHT
    )


def test_magic_and_real_fog_block_the_path_at_distance_and_blind_ignores_optics_only():
    cloud = Zone(x=55, y=5, kind="magic", radius=10)
    lantern = Zone(x=5, y=5, kind="light", radius=70)
    pc = Senses(shares=True, dark=120)
    assert solve(pc, zones=[cloud, lantern], ambient="day").states[11] == 0
    assert (
        solve(
            pc, zones=[cloud.model_copy(update={"blocks_sight": False}), lantern]
        ).states[5]
        == MONO
    )
    assert (
        solve(
            pc,
            zones=[
                cloud.model_copy(update={"blocks_sight": False, "blocks_light": False}),
                lantern,
            ],
        ).states[5]
        == BRIGHT
    )
    assert (
        solve(pc, zones=[cloud], ambient="day", actors={"other": (12, pc)}).states[11]
        == BRIGHT
    )
    for attr in ("devil", "true_sight"):
        special = Senses(shares=True, **{attr: 55})
        assert solve(special, zones=[cloud]).states[11:13] == bytes([BRIGHT, HIDDEN])
        assert (
            solve(
                special, zones=[Zone(x=55, y=5, kind="fog", radius=5)], ambient="day"
            ).states[11]
            == 0
        )
    blind = Senses(shares=True, blind=True, blindsight=55)
    assert solve(blind, zones=[cloud]).states[11:13] == bytes([MONO, HIDDEN])
    door = Panel(x=40, y=0, end_x=40, end_y=10, kind="door", key="door")
    assert solve(blind, walls=[door]).states[11] == 0
    assert solve(blind, walls=[door], opened=["door"]).states[11] == MONO
    assert solve(walls=[door], zones=[lantern]).states[5] == 0
    assert (
        solve(
            walls=[door.model_copy(update={"kind": "window"})], zones=[lantern]
        ).states[5]
        == BRIGHT
    )


def test_hide_wins_and_memory_is_only_static():
    old = solve(ambient="day")
    assert solve(seen=old.seen).states[0] == MEMORY
    assert not solve(seen=old.seen).actors
    zones = [Zone(x=5, y=5, kind=k) for k in ("hide", "reveal")]
    assert solve(ambient="day", zones=zones, seen=old.seen).states[0] == 0
    assert solve(zones=zones[::-1], seen=old.seen).states[0] == 0


def test_house_windows_door_and_storey_separation():
    space = layout(bavlorna.KIND)

    def pair(s):
        return [eye(s.points[41 * s.grid.cols + i], s.eye) for i in [8, 9]]

    assert not space.clear(*pair(space))
    opened = layout(bavlorna.KIND, opened=["1/-5/-1/e"])
    assert opened.clear(*pair(opened))
    assert not opened.clear(opened.points[16 * 27], opened.points[17 * 27])
    assert not opened.clear(opened.points[33 * 27], opened.points[34 * 27])
    assert all(w.kind != "window" for *_, w in space.solid)
    assert sum(w.kind == "door" for w in space.walls) == 20


@pytest.mark.parametrize("x,expected", [(6, HIDDEN), (7, OUTLINE), (11, BRIGHT)])
def test_d12_mist_from_the_edge_not_the_middle_of_the_hut_or_the_camera(x, expected):
    space = layout(downfall_lake.KIND)

    def at(local_x):
        return space.keys[
            downfall_lake.CELL[local_x - downfall_lake.OX, downfall_lake.OZ - 20]
        ]

    field = calculate(
        space,
        Settings(mode="party"),
        {"observer": (at(x), Senses(shares=True)), "hag": (at(11), Senses())},
    )
    assert field.states[at(11)] == expected
    assert ("hag" in field.actors) == (x == 11)


def draft(client, url):
    cfg = client.get(url + "/vision").json()
    return {k: cfg[k] for k in ("version", "config", "actors")}


def test_published_bridge_preview_memory_and_darkness(seeded_settings):
    c = _client(seeded_settings)
    url = make_board(c)
    ver = c.get(url + "/tokens").json()["version"]
    board = c.post(url + "/terrain/company", json={"version": ver}).json()["board"]
    ids = {t["miniature"]: t["id"] for t in board["tokens"]}
    cfg = draft(c, url)
    assert cfg["config"]["mode"] == "manual"
    cfg["config"].update(mode="single", focus=ids["azure"], ambient="dark")
    cfg["actors"][ids["azure"]]["dark"] = 10
    assert (
        c.get(url + "/vision", headers={"x-myroll-role": "player"}).status_code == 403
    )
    assert c.put(url + "/vision", json=cfg).json()["player_display"] is None
    assert c.put(url + "/vision", json=cfg).status_code == 409
    look = {"token_id": ids["azure"], "cell": terrain.BOARD["positions"]["red"]}
    proposal = c.post(url + "/vision/preview", json={"look": look}).json()
    assert ids["red"] in proposal["current"]
    pub = show(c, url)
    assert [t["id"] for t in pub["tokens"]] == [ids["azure"]]
    packed = base64.b64decode(pub["fog"]["sight"]["data"])
    assert MEMORY not in packed[::2]
    assert ids["red"] not in str(pub)
    assert "shares" not in str(pub) and "focus" not in str(pub)
    assert (
        c.post(url + "/vision/preview", json={"look": look}).json()["field"]
        != pub["fog"]["sight"]
    )
    assert c.get("/api/player-display").json()["payload"] == pub
    cfg = draft(c, url)
    cfg["actors"][ids["azure"]]["blind"] = True
    after = c.put(url + "/vision", json=cfg).json()["player_display"]["payload"]
    assert not after["tokens"]
    assert MEMORY in base64.b64decode(after["fog"]["sight"]["data"])[::2]
    assert c.post(url + "/fog/enable").is_success
    assert not any(base64.b64decode(show(c, url)["fog"]["sight"]["data"])[::2])


def test_uploaded_2d_republish_hide_gm_source_and_manual_reset(seeded_settings):
    c = _client(seeded_settings)
    url = make_board(c, court=False)
    c.patch(url, json={"view_3d": False})
    ids = [
        c.post(
            url + "/tokens", json={"name": vis, "visibility": vis, "x": 10, "y": 10}
        ).json()["token"]["id"]
        for vis in ["player_visible", "gm_only"]
    ]
    pub = show(c, url)
    assert "fog" not in pub
    d = draft(c, url)
    d["config"].update(mode="party", ambient="dark")
    d["actors"][ids[0]].update(shares=True)
    d["actors"][ids[1]].update(shares=True, source={"kind": "light"})
    r = c.put(url + "/vision", json=d).json()["player_display"]["payload"]
    assert not r["tokens"] and "terrain" not in r
    d = draft(c, url)
    d["actors"][ids[0]].update(source={"kind": "light"})
    r = c.put(url + "/vision", json=d).json()["player_display"]["payload"]
    assert [t["id"] for t in r["tokens"]] == ids[:1]
    d = draft(c, url)
    d["config"].update(mode="manual")
    assert c.put(url + "/vision", json=d).json()["player_display"]["payload"] == pub


def test_grid_patch_preview_and_portable_sight_with_portrait(seeded_settings):
    from backend.tests.test_api import _upload_image

    c = _client(seeded_settings)
    url = make_board(c, False)
    scene = show(c, url)
    grid_url = "/api/maps/" + scene["map_id"] + "/grid"
    assert c.patch(grid_url, json={"grid_size_px": 8}).is_success
    observer = c.post(
        url + "/tokens",
        json={"name": "Scout", "visibility": "player_visible", "x": 4, "y": 4},
    ).json()["token"]
    portrait = _upload_image(c, observer["campaign_id"], kind="token_image")
    blob = f"/api/player-display/assets/{portrait['id']}/blob"
    npc = c.post(
        url + "/tokens",
        json={
            "name": "Secret",
            "asset_id": portrait["id"],
            "shape": "portrait",
            "visibility": "player_visible",
            "x": 44,
            "y": 4,
        },
    ).json()["token"]
    d = draft(c, url)
    d["config"].update(mode="single", focus=observer["id"], ambient="dark")
    d["actors"][observer["id"]].update(shares=True, dark=10)
    r = c.put(url + "/vision", json=d).json()["player_display"]["payload"]
    assert c.get(blob).status_code == 404
    assert npc["id"] not in str(r) and "Secret" not in str(r)
    old = draft(c, url)
    assert c.patch(grid_url, json={"grid_size_px": 20, "grid_offset_x": 3}).is_success
    assert c.get(blob).status_code == 200
    assert c.put(url + "/vision", json=old).status_code == 409
    final = c.get("/api/player-display").json()["payload"]
    assert final["fog"]["sight"]["size"] == 20
    assert final["fog"]["sight"]["left"] == -17
    assert npc["id"] in str(final)

    def transfer(store):
        data = c.get(url + "/tokens").json()
        return c.post(
            url + "/figure-case",
            json={
                "token_id": observer["id"],
                "version": data["version"],
                "updated_at": observer["updated_at"],
                "store": store,
                **({} if store else {"x": 4, "y": 4}),
            },
        ).json()

    res = transfer(True)
    observer = res["stored"][0]
    assert not res["player_display"]["payload"]["tokens"]
    assert c.get(blob).status_code == 404
    assert c.get("/api/player-display").json()["payload"]["tokens"] == []
    assert transfer(False)["player_display"]["payload"]["tokens"]
    assert draft(c, url)["actors"][observer["id"]]["dark"] == 10
    assert (
        c.patch("/api/tokens/" + observer["id"], json={"visibility": "gm_only"}).json()[
            "player_display"
        ]["payload"]["tokens"]
        == []
    )


def test_event_reveal_for_published_2d_and_private_mask_before_release(seeded_settings):
    c = _client(seeded_settings)
    url = make_board(c, False)
    c.patch(url, json={"view_3d": False})
    pub = show(c, url)
    c.patch("/api/maps/" + pub["map_id"] + "/grid", json={"grid_size_px": 8})
    pc = c.post(
        url + "/tokens",
        json={"name": "Scout", "visibility": "player_visible", "x": 4, "y": 4},
    ).json()["token"]["id"]
    npc = c.post(
        url + "/tokens",
        json={"name": "Otter", "visibility": "hidden_until_revealed", "x": 60, "y": 4},
    ).json()["token"]["id"]
    d = draft(c, url)
    d["config"].update(mode="party", ambient="dark")
    d["actors"][pc].update(shares=True, source={"kind": "light", "radius": 10})
    out = c.put(url + "/vision", json=d).json()["player_display"]["payload"]
    assert npc not in str(out)
    assert (
        npc
        in c.post(
            url + "/vision/preview", json={"look": {"token_id": pc, "x": 52, "y": 4}}
        ).json()["current"]
    )
    assert c.get("/api/player-display").json()["payload"] == out
    r = c.patch("/api/tokens/" + pc, json={"x": 52}).json()["player_display"]["payload"]
    assert npc in str(r)
    assert "terrain" not in r
    tones = base64.b64decode(r["fog"]["sight"]["data"])[::2]
    assert tones[0] == MEMORY and tones[3] == HIDDEN and tones[7] == BRIGHT
    assert npc not in str(
        c.patch("/api/tokens/" + pc, json={"x": 4}).json()["player_display"]["payload"]
    )


def test_new_campaign_layout_defines_its_own_floor_regions_walls_and_approach(
    monkeypatch,
):
    # Artificial board with no authored map imports, in ten-foot squares.
    ident = "warehouse"
    cells = [
        {
            "x": i - 4.5,
            "y": 0,
            "z": 2 if i == 6 else 0,
            "on": "silo" if i == 6 else "yard",
        }
        for i in range(10)
    ]
    monkeypatch.setitem(
        terrain.LAYOUTS,
        ident,
        {
            "grid": {"cols": 10, "rows": 1, "pxPerCell": 20, "feetPerCell": 10},
            "cells": cells,
            "sight": {
                "walls": [
                    {
                        "x": 3,
                        "y": 0,
                        "end_x": 3,
                        "end_y": 1,
                        "key": "entry",
                        "kind": "door",
                    }
                ],
                "storeys": [[8, 0, 10, 1, 7]],
                "veils": [
                    {"key": "bin", "label": "Silo", "surface": "silo", "distance": 10}
                ],
            },
        },
    )
    monkeypatch.setitem(terrain.OUTDOOR_CELLS, ident, {})

    def at(i, **options):
        cfg = Settings(mode="party", **options)
        return calculate(
            layout(ident, **options), cfg, {"pc": (i, Senses(shares=True))}
        )

    assert at(1).states[4] == HIDDEN
    assert at(1, opened=["entry"]).states[4] == BRIGHT
    assert at(4).states[6] == HIDDEN
    assert at(5).states[6] == OUTLINE
    assert at(5, ambient="dark").states[6] == HIDDEN
    assert at(5, open_veils=["bin"]).states[6] == BRIGHT
    assert at(6).states[8] == HIDDEN
    assert at(6).states[6] == BRIGHT
    assert "bin" not in str(at(5).wire())


def test_complete_atlas_has_representable_surfaces():
    for kind, board in terrain.LAYOUTS.items():
        space = layout(kind)
        assert len(space.keys) == len(board["cells"]), kind
        assert space.depth <= 8 and all(
            0 < round(40 + p.z * 10) < 256 for p in space.points.values()
        ), kind
        assert space.grid.rows * space.depth <= 2048 and space.grid.cols <= 2048, kind
