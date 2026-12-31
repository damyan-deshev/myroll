"""The sight pipeline, private GM overrides and recurring character identities."""

from io import BytesIO
from random import Random

from PIL import Image, ImageDraw, ImageOps

from backend.app import terrain
from backend.app.sight_art import trace
from backend.app.sight_geometry import (
    Point,
    Space,
    Wall,
    _catalog,
    architecture,
    intersects,
)
from backend.app.vision import Settings
from backend.tests.test_api import (
    _assign_scene_map,
    _client,
    _create_campaign,
    _create_map,
    _create_scene,
    _upload_image,
)
from backend.tests.test_terrain import show
from backend.tests.test_vision import draft, layout, paper


def test_catalog_is_complete_for_every_registered_board_and_relief():
    catalog = _catalog()
    layouts = terrain.LAYOUTS
    assert catalog["models"].keys() == {
        k for k, b in layouts.items() if not b.get("sight")
    }
    for kind, b in layouts.items():
        if b.get("sight"):
            continue
        model = catalog["models"][kind]
        assert model["source"] == b["source"]
        if "sites" in b:
            assert b["source"] in catalog["art"]
        edges = architecture(kind)
        assert edges or model.get("open") or b.get("relief"), kind
        for e in edges:
            assert e.key and e.base < e.top and (e.x != e.end_x or e.y != e.end_y)
        if kind in terrain.RELIEF_IDS:
            alt = architecture(terrain.RELIEF_IDS[kind])
            assert [w for w in edges if w.key.startswith("art:")] == [
                w for w in alt if w.key.startswith("art:")
            ]


def test_real_entrances_and_non_public_plans(seeded_settings):
    c = _client(seeded_settings)
    for k in ("witch-carnival-v1", terrain.COURT, terrain.downfall_lake.KIND):
        public = c.get("/api/terrain/" + k)
        assert public.is_success
        assert {"sight", "edges", "art", "models"}.isdisjoint(public.json())
    s = layout("witch-carnival-v1")
    tent = Point(27.5, 14.5, 0.8)
    assert not s.clear(tent, Point(27.5, 10.5, 0.8))
    assert s.clear(tent, Point(27.5, 18.5, 0.8))
    lake = terrain.downfall_lake
    s = layout(lake.KIND)
    for x, y, radius in lake.HUTS:
        cx = x + s.grid.cols / 2 - lake.OX
        cy = y + s.grid.rows / 2 - lake.OZ
        assert s.clear(Point(cx, cy, 1.8), Point(cx, cy + radius + 1, 1.8))
        assert not s.clear(Point(cx, cy, 1.8), Point(cx, cy - radius - 1, 1.8))


def test_bucket_walk_matches_all_panels_in_both_directions():
    rng = Random(31)

    def xy():
        return rng.randrange(-8, 41) / 2 * 4

    def panel():
        x, y = xy(), xy()
        return Wall(
            x, y, x + rng.choice([0, 2, 4, 8]), y + rng.choice([-3, 1, 6]), -1, 3
        )

    walls = [panel() for _ in range(230)] + [Wall(-10, -5, 172, 140, 0, 2)]
    space = Space(paper(), terrain.TABLE, Settings(), extra=walls)
    assert space.bins and space.long

    def point():
        return Point(xy(), xy(), rng.randrange(-3, 6))

    for _ in range(1100):
        a, b = point(), point()
        if rng.random() < 0.1:
            b = b._replace(x=a.x, y=a.y)
        clear = not any(intersects(a, b, w) for w in walls)
        assert space.clear(a, b) == space.clear(b, a) == clear


def diagram():
    return Image.new("RGB", (640, 448), "white")


def test_grid_lines_colour_edges_and_a_one_cell_opening_in_chalk_and_ink():
    plan = diagram()
    ink = ImageDraw.Draw(plan)
    for x in range(0, 640, 64):
        ink.line((x, 0, x, 448), fill="black", width=3)
    for y in range(0, 448, 64):
        ink.line((0, y, 640, y), fill="black", width=3)
    assert not trace(plan, 10, 7)
    for y in [0, 256]:
        ink.line((320, y, 320, y + 192), fill="black", width=10)
    for image in [plan, ImageOps.invert(plan)]:
        lines = [Wall(*row) for row in trace(image, 10, 7)]
        for y in (1.5, 3.5, 5.5):
            assert any(
                intersects(Point(2, y, 1), Point(8, y, 1), w) for w in lines
            ) == (y != 3.5)
    ink.rectangle((0, 0, 640, 448), fill="red")
    ink.rectangle((320, 0, 640, 448), fill="green")
    assert not trace(plan, 10, 7)


def assign(c, cid, mid):
    scene = _create_scene(c, cid)
    placed = _assign_scene_map(c, cid, scene["id"], mid, is_active=True)
    return "/api/scene-maps/" + placed["id"]


def piece(c, url, x, entity=None):
    res = c.post(
        url + "/tokens",
        json={
            "x": x,
            "y": 224,
            "name": "Kira",
            "visibility": "player_visible",
            "entity_id": entity,
        },
    )
    assert res.is_success, res.text
    return res.json()["token"]["id"]


def test_imported_wall_sight_door_overrides_and_scene_isolation(seeded_settings):
    c = _client(seeded_settings)
    cid = _create_campaign(c)["id"]
    plan = diagram()
    ImageDraw.Draw(plan).line((320, 0, 320, 448), fill="black", width=10)
    buf = BytesIO()
    plan.save(buf, "PNG")
    asset = _upload_image(c, cid, kind="map_image", content=buf.getvalue())
    mid = _create_map(c, cid, asset["id"])["id"]
    assert c.patch(f"/api/maps/{mid}/grid", json={"grid_size_px": 64}).is_success
    url = assign(c, cid, mid)
    a, b = piece(c, url, 160), piece(c, url, 480)
    show(c, url)
    edges = c.get(url + "/vision").json()["edges"]
    panel = next(
        w["key"]
        for w in edges
        if min(w["y"], w["end_y"]) < 3.5 < max(w["y"], w["end_y"])
    )
    assert panel.startswith("art:")

    def visible(**overrides):
        d = draft(c, url)
        d["actors"][a]["shares"] = True
        d["config"].update(mode="party", **overrides)
        result = c.put(url + "/vision", json=d).json()["player_display"]["payload"]
        assert panel not in str(result) and "shares" not in str(result)
        return {t["id"] for t in result["tokens"]}

    assert visible() == {a}
    assert visible(tracing=False) == {a, b}
    assert visible(tracing=True, converted=[panel]) == {a}
    assert visible(opened=[panel]) == {a, b}
    assert visible(opened=[]) == {a}
    assert visible(removed=[panel], converted=[]) == {a, b}
    other = assign(c, cid, mid)
    cfg = c.get(other + "/vision").json()
    assert cfg["edges"] == edges
    assert not cfg["config"]["removed"] and cfg["config"]["tracing"]


def realm(c, cid, place):
    result = c.post(
        f"/api/campaigns/{cid}/bundled-maps",
        json={"pack_id": "witchlight-journey-v1", "asset_id": "witchlight." + place},
    )
    return assign(c, cid, result.json()["map"]["id"])


def test_one_hero_across_realms_after_recreation_and_reassignment(seeded_settings):
    c = _client(seeded_settings)
    cid = _create_campaign(c)["id"]

    def hero():
        return c.post(
            f"/api/campaigns/{cid}/entities", json={"kind": "pc", "name": "Kira"}
        ).json()["id"]

    pc, other = hero(), hero()
    start, end = realm(c, cid, "carnival"), realm(c, cid, "way")
    a, b = piece(c, start, 160, pc), piece(c, end, 320, pc)
    twin = piece(c, end, 440, other)
    unbound = piece(c, end, 520)
    old = draft(c, end)
    d = draft(c, start)
    d["actors"][a].update(
        shares=True,
        dark=60,
        devil=30,
        blindsight=15,
        true_sight=10,
        source={"kind": "light", "radius": 20, "fringe": 10},
    )
    d["config"].update(mode="party", ambient="dark", memory=False)
    assert c.put(start + "/vision", json=d).is_success
    assert c.put(end + "/vision", json=old).status_code == 409
    active = draft(c, end)
    assert active["actors"][b] == draft(c, start)["actors"][a]
    assert active["actors"][unbound] == active["actors"][twin] == old["actors"][b]
    assert active["config"]["mode"] == "manual" and active["config"]["memory"]
    active["actors"][b].update(dark=120, blind=True)
    assert c.put(end + "/vision", json=active).is_success
    assert draft(c, start)["actors"][a] == active["actors"][b]
    assert c.delete("/api/tokens/" + a).is_success
    assert c.delete("/api/tokens/" + b).is_success
    new = piece(c, start, 200, pc)
    assert draft(c, start)["actors"][new] == active["actors"][b]
    assert c.patch("/api/tokens/" + new, json={"entity_id": other}).is_success
    assert draft(c, start)["actors"][new] == old["actors"][b]
    assert c.patch("/api/tokens/" + new, json={"entity_id": pc}).is_success
    assert draft(c, start)["actors"][new] == active["actors"][b]


def test_cast_identity_scoped_to_campaign(seeded_settings):
    c = _client(seeded_settings)
    cid = _create_campaign(c)["id"]
    first = realm(c, cid, "carnival")
    second = realm(c, cid, "carnival")
    elsewhere = realm(c, _create_campaign(c, "Other")["id"], "carnival")

    def cast(url):
        return {
            k: v
            for k, v in c.get(url + "/vision").json()["characters"].items()
            if v.startswith("cast:")
        }

    key = next(iter(cast(first).values()))
    d = draft(c, first)
    for ident, ref in cast(first).items():
        if key == ref:
            d["actors"][ident].update(devil=45)
    assert c.put(first + "/vision", json=d).is_success
    for url, value in [(second, 45), (elsewhere, 0)]:
        ident = next(k for k, v in cast(url).items() if v == key)
        assert draft(c, url)["actors"][ident]["devil"] == value


def test_migration_adopts_old_profiles_and_a_newly_bound_figure(seeded_settings):
    import sqlite3

    from alembic import command

    from backend.app.db.engine import reset_engine_cache
    from backend.app.db.migrate import alembic_config

    c = _client(seeded_settings)
    cid = _create_campaign(c)["id"]
    pc = c.post(
        f"/api/campaigns/{cid}/entities", json={"kind": "pc", "name": "Kira"}
    ).json()["id"]
    url = realm(c, cid, "carnival")
    token = piece(c, url, 160)
    d = draft(c, url)
    d["actors"][token].update(shares=True, dark=90)
    assert c.put(url + "/vision", json=d).is_success
    assert c.patch("/api/tokens/" + token, json={"entity_id": pc}).is_success
    other = realm(c, cid, "way")
    copy = piece(c, other, 320, pc)
    assert draft(c, other)["actors"][copy]["dark"] == 90
    cast = next(
        k
        for k, v in c.get(url + "/vision").json()["characters"].items()
        if v.startswith("cast:")
    )

    reset_engine_cache()
    cfg = alembic_config(seeded_settings)
    command.downgrade(cfg, "20261231_0040")
    with sqlite3.connect(seeded_settings.db_path) as db:
        assert db.execute(
            "SELECT json_extract(senses_json,'$.dark') FROM scene_map_tokens WHERE id=?",
            (copy,),
        ).fetchone() == (90,)
        db.execute("UPDATE scene_map_tokens SET senses_json='{}' WHERE id=?", (copy,))
        db.execute(
            "UPDATE scene_map_tokens SET senses_json=? WHERE id=?",
            ('{"devil":60}', cast),
        )
    command.upgrade(cfg, "head")
    c = _client(seeded_settings)
    assert draft(c, other)["actors"][copy]["dark"] == 90
    assert draft(c, url)["actors"][cast]["devil"] == 60
