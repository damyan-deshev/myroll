import json
import re
from typing import get_args

from backend.app import terrain, witchlight
from backend.tests.test_api import (
    _assign_scene_map,
    _client,
    _create_campaign,
    _create_scene,
)
from backend.tests.test_terrain import show


def test_staging_and_bookmarks_are_consistent():
    index = json.loads((witchlight.ROOT / "terrain/witchlight/index.json").read_text())
    assert index.keys() == witchlight.JOURNEY.keys()
    for key, scene in witchlight.JOURNEY.items():
        board = terrain.JOURNEY[f"witch-{key}-v1"]
        assert board.GRID == witchlight.grid_for(scene)
        assert (
            terrain.terrain_id(
                board.BOARD["source"],
                board.ART["image"]["width"],
                board.ART["image"]["height"],
            )
            == board.KIND
        )
        assert len({piece["cell"] for piece in board.CAST}) == len(board.CAST)
        assert all(
            piece["miniature"] in get_args(terrain.Miniature) for piece in board.CAST
        )
        assert all("cast" not in p for p in board.BOARD["realm"]["points"])
        assert len(board.CELL) == scene["cols"] * scene["rows"]
        assert index[key]["places"] == [
            [p["id"], p["label"], p["page"], p.get("link", "")] for p in scene["points"]
        ]
        for p in scene["points"]:
            assert board.BOARD["cells"][board.CELL[p["x"], -p["z"]]]["z"] == p["h"]
            if "link" in p and not p["link"].startswith("lake."):
                other, _, spot = p["link"].partition(".")
                assert not spot or spot in [
                    place["id"] for place in witchlight.JOURNEY[other]["points"]
                ]
        for path in scene["paths"]:
            assert set(path.split("-")) <= set(board.BOARD["labels"])
    from backend.app.npc_sheets import SOURCES

    keys = {
        witchlight.BY_FIGURE.get((piece["name"], piece["miniature"]))
        for scene in terrain.DOWNFALL.values()
        for piece in scene.CAST
    }
    assert SOURCES.keys() <= keys
    assert witchlight.CHARACTERS.keys() - keys == {
        "Madryck Roslof",
        "Baba Yaga",
        "Wigglewog",
    }
    for prefix, count in (("L", 17), ("M", 22), ("P", 51)):
        assert {
            re.sub("[a-z]", "", p["id"])
            for b in witchlight.JOURNEY.values()
            for p in b["points"]
            if p["id"].startswith(prefix)
        } == {f"{prefix}{i + 1}" for i in range(count)}


def test_campaign_case_is_private_and_pieces_survive_changes_of_board(seeded_settings):
    c = _client(seeded_settings)
    cid = _create_campaign(c)["id"]
    scene = _create_scene(c, cid)

    def register(key):
        return c.post(
            f"/api/campaigns/{cid}/bundled-maps",
            json={"pack_id": "witchlight-journey-v1", "asset_id": "witchlight." + key},
        ).json()["map"]["id"]

    fair, way = map(register, ["carnival", "way"])
    start = _assign_scene_map(c, cid, scene["id"], fair, is_active=True)
    url = "/api/scene-maps/" + start["id"]
    board = c.get(url + "/tokens").json()
    snails = [t for t in board["tokens"] if t["miniature"] == "snail"]
    assert len({t["color"] for t in snails}) == 8
    public = show(c, url)
    assert all(
        not t["name"] and t["miniature"] not in ("light", "watch")
        for t in public["tokens"]
    )
    names = f"/api/campaigns/{cid}/party-names"
    assert c.get(names, headers={"x-myroll-role": "player"}).status_code == 403
    name_url = names + "/Nikolas Midnight"
    assert (
        c.put(
            name_url,
            json={"name": "Цък", "version": 0},
            headers={"x-myroll-role": "player"},
        ).status_code
        == 403
    )
    assert (
        c.put(name_url, json={"name": "Цък", "version": 0}).json()["player_display"]
        is None
    )
    assert c.put(name_url, json={"name": "Грешка", "version": 0}).status_code == 409
    assert c.put(name_url, json={"name": "Часовникът", "version": 1}).is_success
    assert c.get(names).json()["names"] == {"Nikolas Midnight": ["Цък", "Часовникът"]}
    assert (
        next(
            t
            for t in c.get(url + "/tokens").json()["tokens"]
            if t["cast_key"] == "Nikolas Midnight"
        )["nickname"]
        == "Часовникът"
    )
    assert (
        c.get("/api/campaigns/" + _create_campaign(c)["id"] + "/party-names").json()[
            "names"
        ]
        == {}
    )
    assert c.put(name_url, json={"name": None, "version": 2}).is_success
    token = snails[0]
    target = "/api/scene-maps/" + _assign_scene_map(c, cid, scene["id"], way)["id"]
    assert c.patch(target, json={"view_3d": True}).is_success
    other = c.get(target + "/tokens").json()
    case = f"/api/campaigns/{cid}/figure-case"

    def change(link, current, piece, store, **kw):
        return c.post(
            link + "/figure-case",
            json=dict(
                token_id=piece["id"],
                updated_at=piece["updated_at"],
                version=current["version"],
                store=store,
                **kw,
            ),
        )

    result = change(url, board, token, True).json()
    assert len(result["board"]["tokens"]) == len(board["tokens"]) - 1
    assert (
        len(result["player_display"]["payload"]["tokens"]) == len(public["tokens"]) - 1
    )
    assert change(url, board, token, True).status_code == 409
    assert c.get(case, headers={"x-myroll-role": "player"}).status_code == 403
    (packed,) = c.get(case).json()
    assert packed["id"] == token["id"]
    assert packed["visibility"] == token["visibility"]
    assert (
        c.get("/api/campaigns/" + _create_campaign(c)["id"] + "/figure-case").json()
        == []
    )
    layout = terrain.JOURNEY["witch-way-v1"]
    assert (
        change(target, other, packed, False, cell=layout.CAST[0]["cell"]).status_code
        == 409
    )
    free = next(
        i for i in layout.CELL.values() if all(t["cell"] != i for t in layout.CAST)
    )
    landed = change(target, other, packed, False, cell=free).json()
    assert landed["stored"] == []
    assert landed["player_display"] is None
    moved = next(t for t in landed["board"]["tokens"] if t["id"] == token["id"])
    assert (
        moved["miniature"] == "snail"
        and moved["scene_map_id"] == target.rsplit("/", 1)[1]
    )
    assert change(target, other, packed, False, cell=free).status_code == 409
    again = change(target, landed["board"], moved, True).json()["stored"][0]
    assert c.patch(url, json={"view_3d": False}).is_success
    back = change(url, result["board"], again, False, x=token["x"], y=token["y"]).json()
    assert len(back["board"]["tokens"]) == len(board["tokens"])
    piece = next(t for t in back["board"]["tokens"] if t["id"] == token["id"])
    assert piece["width"] == token["width"] and piece["surface"] == token["surface"]


def test_campaign_stats_are_private_versioned_and_independent_from_names(
    seeded_settings,
):
    c = _client(seeded_settings)
    cid = _create_campaign(c)["id"]
    other = _create_campaign(c)["id"]
    base = f"/api/campaigns/{cid}"
    actor = "Bavlorna Blightstraw"
    sheet = base + "/npc-sheets/" + actor
    player = {"x-myroll-role": "player"}
    assert c.get(sheet, headers=player).status_code == 403
    original = c.get(sheet).json()
    assert original["overrides"] == {} and original["version"] == 0
    values = {
        "cr": "16",
        "hp": "322",
        "ac": "21",
        "wis": "24",
        "spells": "Тайна магия",
        "actions": "Тайна атака",
    }
    edit = {"version": 0, "overrides": values}
    assert c.put(sheet, json=edit, headers=player).status_code == 403
    assert c.put(sheet, json=edit).json()["overrides"] == values
    assert c.put(sheet, json=edit).status_code == 409
    assert c.get(sheet.replace(cid, other)).json() == original
    assert c.get(sheet + "?lang=en").json()["overrides"] == values
    enc = c.post(base + "/combat-encounters", json={"title": "Test"}).json()
    created = c.post(
        f"/api/combat-encounters/{enc['id']}/combatants",
        json={
            "cast_key": actor,
            "name": "Бавлорна",
            "public_visible": True,
            "hp_current": 204,
            "hp_max": 322,
            "initiative": 18,
            "armor_class": 21,
        },
    )
    assert created.is_success, created.text
    display = c.post(
        "/api/player-display/show-initiative", json={"encounter_id": enc["id"]}
    ).json()
    assert display["payload"]["combatants"][0]["name"] == "Бавлорна Блайтстроу"
    for version, name in enumerate(["Ви", "Леля Вили"]):
        response = c.put(
            base + "/party-names/" + actor, json={"name": name, "version": version}
        ).json()
        public = response["player_display"]["payload"]
        assert public["combatants"][0]["name"] == name
        for secret in (
            "cast_key",
            "hp_max",
            "hp_current",
            "armor_class",
            "spells",
            "Бавлорна",
            "Bavlorna",
            "Тайна",
        ):
            assert secret not in json.dumps(public, ensure_ascii=False)
    assert c.get(sheet).json()["overrides"] == values
    assert c.put(sheet, json={"version": 1, "overrides": {}}).json()["overrides"] == {}
    assert c.get(base + "/party-names").json()["names"][actor][-1] == "Леля Вили"


def test_bilingual_stat_blocks_preserve_spells_and_end_before_story():
    from backend.app.npc_sheets import extract

    abilities = "12 (+1) | 9 (−1) | 12 (+1) | 15 (+2) | 9 (−1) | 9 (−1)"
    for text, spell in [
        (
            f"**AC** 10\n**Точки живот** 12\n{abilities}\nОпасност 1/2\nДействия\nУдар\nЗаклинателство.\nМагия\nВъншност на мистър Лайт\nAFTER",
            "Магия",
        ),
        (
            f"Armor Class 10\nHit Points 12\n{abilities}\nChallenge 1/2\nActions\nHit\nSpellcasting.\nMagic\nMister Light’s Description\nAFTER",
            "Magic",
        ),
    ]:
        parsed = extract(text, "Mister Light")
        assert parsed["ac"] == "10" and parsed["hp"] == "12"
        assert parsed["cr"] == "1/2" and parsed["int"] == "15"
        assert spell in parsed["spells"]
        assert "AFTER" not in str(parsed)


def test_version_library_migrates_flat_edits_and_never_resets_a_dm_choice(
    seeded_settings,
):
    import pytest

    from scripts.import_npc_profiles import Pack, install

    c = _client(seeded_settings)
    cid = _create_campaign(c)["id"]
    other = _create_campaign(c)["id"]
    base = f"/api/campaigns/{cid}"
    actor = "Bavlorna Blightstraw"
    extra = "Лунен бръмбар"
    sheet = base + "/npc-sheets/" + actor
    assert c.put(sheet, json={"version": 0, "overrides": {"hp": "175"}}).is_success
    assert c.put(
        base + "/party-names/" + actor, json={"version": 0, "name": "Леля"}
    ).is_success
    pack = Pack.model_validate(
        {
            "schema": 1,
            "extras": {extra: "mask"},
            "records": {
                actor: {
                    "variants": {
                        "winter": {
                            "title": "Зима",
                            "seed": {
                                "bg": {"ac": "20", "hp": "300", "spells": "Тайна"}
                            },
                        }
                    }
                },
                extra: {
                    "source": {
                        "bg": {"hp": "17", "actions": "Тайна"},
                        "en": {"hp": "17", "actions": "Secret"},
                    }
                },
            },
        }
    )

    def sync():
        return install(seeded_settings.db_path, cid, pack)

    assert sync() == 2
    assert sync() == 0
    data = c.get(sheet).json()
    assert data["active"] == "campaign" and data["overrides"] == {"hp": "175"}
    assert c.get(base + "/party-names").json()["names"][actor] == ["Леля"]

    def op(operation, status=200, **kwargs):
        response = c.put(
            sheet,
            json={
                "version": c.get(sheet).json()["version"],
                "operation": operation,
                **kwargs,
            },
        )
        assert response.status_code == status, response.text
        return response.json()

    op("select", 422, target="unknown")
    assert op("select", target="winter")["defaults"]["hp"] == "300"
    op("delete", 422)
    op("copy", 422, title="  зима ")
    op("save", overrides={"ac": "22"})
    copy = op("copy", title="Буря", overrides={"ac": "23"})
    assert copy["active"] != "winter" and copy["defaults"]["hp"] == "300"
    assert c.put(sheet, json={"version": data["version"]}).status_code == 409
    op("rename", title="Градушка")
    assert sync() == 0
    assert c.get(sheet).json()["overrides"] == {"ac": "23"}
    assert c.get(base + "/party-names").json()["version_titles"][actor] == [
        "Зима",
        "Градушка",
    ]
    assert op("select", target="winter")["overrides"] == {"ac": "22"}
    assert op("save", overrides={})["defaults"]["ac"] == "20"
    op("select", target=copy["active"])
    assert op("delete")["overrides"] == {"hp": "175"}
    pack.records[actor].variants["winter"].seed["bg"]["hp"] = "400"
    with pytest.raises(ValueError):
        sync()
    assert op("select", target="winter")["defaults"]["hp"] == "300"
    url = base + "/npc-sheets/" + extra
    assert c.get(url + "?lang=en").json()["base"]["actions"] == "Secret"
    assert c.get(url.replace(cid, other)).status_code == 404
    assert c.get(url, headers={"x-myroll-role": "player"}).status_code == 403
    assert c.put(
        base + "/party-names/" + extra, json={"version": 0, "name": "Бръм"}
    ).is_success
    enc = c.post(base + "/combat-encounters", json={"title": "Test"}).json()
    response = c.post(
        f"/api/combat-encounters/{enc['id']}/combatants",
        json={
            "cast_key": extra,
            "name": extra,
            "public_visible": True,
            "initiative": 15,
        },
    )
    assert response.is_success, response.text
    display = c.post(
        "/api/player-display/show-initiative", json={"encounter_id": enc["id"]}
    ).json()
    assert display["payload"]["combatants"][0]["name"] == "Бръм"
    for secret in ["Зима", "Тайна", extra, "version_titles", "variants"]:
        assert secret not in json.dumps(display, ensure_ascii=False)
