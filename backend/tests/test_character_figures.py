"""The hero's miniature belongs to the character, including before the first scene."""

import json
from io import BytesIO

from PIL import Image

from backend.app import terrain
from backend.app.api.llm import provider
from backend.tests.test_api import _client
from backend.tests.test_auto_sight import realm
from backend.tests.test_character_sheets import make
from backend.tests.test_terrain import show
from backend.tests.test_vision import draft


def test_import_and_redesign_are_private_previews(seeded_settings, monkeypatch):
    c = _client(seeded_settings)
    _, base, url = make(c)
    profile = c.post(
        "/api/llm/provider-profiles",
        json={
            "label": "Reader",
            "vendor": "custom",
            "transport": "chat_completions",
            "base_url": "http://local.test/v1",
            "model_id": "read",
            "key_source": {"type": "none"},
        },
    ).json()
    data = {
        "provider": profile["id"],
        "provider_revision": profile["updated_at"],
        "text_input": "Mira",
        "make_figure": "true",
    }
    result = {
        "name": "Mira",
        "species": "Human",
        "appearance": "Rabbit with an eyepatch",
        "classes": "Ranger",
        "dark": "90",
        "blindsight": 10,
        "figure": {
            "head": "rabbit",
            "hand": "lute",
            "detail": "patch",
            "cloth": "AA1234",
            "notes": "private",
            "hat": "unknown",
            "timber": "invalid",
        },
    }

    sent = []

    def read(profile, payload, timeout):
        # Responses separates system instructions from input. JSON mode needs
        # an explicit request in the user input on both import paths.
        assert "JSON" in str(payload["messages"][-1]["content"])
        sent.append(json.dumps(payload))
        return json.dumps(result), {}

    monkeypatch.setattr(provider, "_send_chat", read)
    preview = url + "/preview"
    portrait = BytesIO()
    Image.new("RGB", (16, 24), "purple").save(portrait, "PNG")
    attachment = {"portrait": ("face.png", portrait.getvalue(), "image/png")}
    response = c.post(preview, data=data, files=attachment)
    assert "last image" in sent[0] and "data:image/jpeg;base64," in sent[0]
    assert response.status_code == 200, response.text
    value = response.json()
    assert value["sheet"]["dark"] == 90
    art = value["figure"]
    assert (
        art["head"] == "rabbit" and art["hand"] == "lute" and art["detail"] == "patch"
    )
    assert art["cloth"] == "#aa1234" and art["hat"] == "none"
    assert "private" not in str(art) and "invalid" not in str(art)
    solo = c.post(preview, data=data | {"figure_only": "true"}).json()
    assert solo == {"sheet": {"appearance": result["appearance"]}, "figure": art}
    result.pop("figure")
    fallback = c.post(preview, data=data).json()["figure"]
    assert fallback["head"] == "rabbit" and fallback["detail"] == "patch"
    assert fallback["hand"] == "bow"
    without = c.post(preview, data=data | {"make_figure": "false"}, files=attachment)
    assert "figure" not in without.json() and "data:image" not in sent[-1]
    assert c.get(base + "/figure-case").json() == []
    assert (
        c.post(url, json=value | {"figure": art | {"notes": "hidden"}}).status_code
        == 422
    )
    assert (
        c.post(url, json=value | {"figure": art | {"cloth": "#abcdefg"}}).status_code
        == 422
    )
    assert c.get(base + "/entities").json()["entities"] == []


def test_one_carving_survives_level_up_travel_redesign_and_both_displays(
    seeded_settings,
):
    c = _client(seeded_settings)
    cid, base, url = make(c)
    case = base + "/figure-case"
    created = c.post(
        url,
        json={
            "sheet": {"name": "Mira", "appearance": "private note", "dark": 90},
            "figure": {"head": "rabbit", "hand": "lute", "cloth": "#530d12"},
        },
    )
    assert created.status_code == 201, created.text
    pc = created.json()
    hero = pc["entity"]["id"]
    sheet = url + "/" + hero
    assert pc["figure_location"] == "case"
    (packed,) = c.get(case).json()
    key = packed["id"]
    assert packed["scene_map_id"] is None and packed["scene_id"] is None
    assert packed["carving"] == pc["figure"]
    assert packed["entity_id"] == hero
    assert c.get(case, headers={"x-myroll-role": "player"}).status_code == 403
    _, other, _ = make(c)
    assert c.get(other + "/figure-case").json() == []
    leveled = c.put(
        sheet, json={"sheet": pc["sheet"] | {"level": "6"}, "version": pc["version"]}
    )
    assert leveled.status_code == 200, leveled.text
    assert leveled.json()["figure"] == pc["figure"]
    assert c.get(case).json() == [packed]

    def transfer(link, piece, **landing):
        return c.post(
            link + "/figure-case",
            json={
                "token_id": key,
                "updated_at": piece["updated_at"],
                "version": c.get(link + "/tokens").json()["version"],
                "store": not landing,
                **landing,
            },
        )

    def tabletop(place):
        link = realm(c, cid, place)
        assert c.patch(link, json={"view_3d": True}).is_success
        board = terrain.JOURNEY["witch-" + place + "-v1"]
        occupied = {t["cell"] for t in board.CAST}
        free = next(i for i in board.CELL.values() if i not in occupied)
        return link, free, occupied

    link, cell, taken = tabletop("way")
    assert transfer(link, packed, cell=next(iter(taken))).status_code == 409
    assert c.get(case).json() == [packed]
    first = transfer(link, packed, cell=cell)
    assert first.is_success, first.text
    assert c.get(case).json() == []
    assert transfer(link, packed, cell=cell).status_code == 409
    assert draft(c, link)["actors"][key]["dark"] == 90

    def public():
        (mine,) = [t for t in show(c, link)["tokens"] if t["id"] == key]
        assert mine["name"] is None and mine["entity_id"] is None
        assert "private note" not in str(mine)
        return mine["carving"]

    assert public() == pc["figure"]
    token = "/api/tokens/" + key
    assert c.patch(token, json={"entity_id": None}).status_code == 422
    alternate = c.patch(token, json={"miniature": "wolf"})
    assert alternate.is_success, alternate.text
    assert alternate.json()["token"]["carving"] == pc["figure"]
    assert all("carving" not in p for p in show(c, link)["tokens"] if p["id"] == key)
    assert c.patch(token, json={"miniature": "hero"}).is_success
    assert public() == pc["figure"]
    version = c.get(sheet).json()
    assert version["figure_location"] == "board"
    edit = {
        "sheet": version["sheet"],
        "version": version["version"],
        "figure": pc["figure"] | {"hand": "bow"},
    }
    edited = c.put(sheet, json=edit)
    assert edited.is_success, edited.text
    visible = c.get("/api/player-display").json()["payload"]["tokens"]
    assert next(t for t in visible if t["id"] == key)["carving"] == edit["figure"]
    assert c.put(sheet, json=edit).status_code == 409
    assert c.get(case).json() == []
    assert public() == edit["figure"]
    assert c.patch(link, json={"view_3d": False}).is_success
    assert public() == edit["figure"]
    (placed,) = [p for p in c.get(link + "/tokens").json()["tokens"] if p["id"] == key]
    (returned,) = transfer(link, placed).json()["stored"]
    assert returned["carving"] == edit["figure"] and returned["id"] == key
    link, cell, _ = tabletop("carnival")
    assert transfer(link, returned, cell=cell).is_success
    assert draft(c, link)["actors"][key]["dark"] == 90
    assert public() == edit["figure"]
