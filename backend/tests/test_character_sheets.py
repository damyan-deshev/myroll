"""Player sheet import, sight inheritance and explicit DM decisions."""

from io import BytesIO

from PIL import Image

from backend.app.api.llm import provider
from backend.app.api.llm.llm_transport import responses_payload
from backend.tests.test_api import _client, _create_campaign, _create_map, _upload_image
from backend.tests.test_auto_sight import assign, diagram, piece, realm
from backend.tests.test_terrain import show
from backend.tests.test_vision import draft


def make(c):
    cid = _create_campaign(c)["id"]
    base = f"/api/campaigns/{cid}"
    return cid, base, base + "/character-sheets"


def create(c, url, **fields):
    result = c.post(url, json={"sheet": {"name": "Kira", **fields}})
    assert result.status_code == 201, result.text
    data = result.json()
    assert data["entity"]["visibility"] == "private"
    assert data["entity"]["kind"] == "pc"
    return data["entity"]["id"]


def edit(c, url, **fields):
    old = c.get(url).json()
    response = c.put(
        url, json={"version": old["version"], "sheet": old["sheet"] | fields}
    )
    assert response.is_success, response.text
    return response.json()


def test_sheet_drives_published_vision_across_scenes_until_reset(seeded_settings):
    c = _client(seeded_settings)
    cid, base, url = make(c)
    hero = create(c, url, dark=60, hp=17, spells="Secret Fog", notes="Private journal")
    sheet = url + "/" + hero
    buf = BytesIO()
    diagram().save(buf, "PNG")
    art = _upload_image(c, cid, kind="map_image", content=buf.getvalue())
    mid = _create_map(c, cid, art["id"])["id"]
    c.patch(f"/api/maps/{mid}/grid", json={"grid_size_px": 64}).raise_for_status()
    first = assign(c, cid, mid)
    later = realm(c, cid, "carnival")
    a, b = piece(c, first, 160, hero), piece(c, first, 480)
    twin = piece(c, later, 240, hero)
    show(c, first)
    d = draft(c, first)
    assert d["actors"][a]["dark"] == 60
    assert not d["actors"][a]["shares"]
    d["actors"][a]["shares"] = True
    d["config"].update(mode="party", ambient="dark", memory=False)
    c.put(first + "/vision", json=d).raise_for_status()

    def visible():
        public = c.get("/api/player-display").json()["payload"]
        for private in (
            hero,
            "Secret Fog",
            "Private journal",
            "sheet_json",
            "sheets",
            "blindsight",
        ):
            assert private not in str(public)
        return {t["id"] for t in public["tokens"]}

    assert visible() == {a, b}
    assert "Secret Fog" not in c.get(base + "/entities").text
    stale = draft(c, later)
    assert stale["actors"][twin] == draft(c, first)["actors"][a]
    edit(c, sheet, dark=10)
    assert visible() == {a}
    assert c.put(later + "/vision", json=stale).status_code == 409
    active = draft(c, later)
    assert active["actors"][twin]["dark"] == 10
    active["actors"][twin]["dark"] = 0
    changed = c.put(later + "/vision", json=active)
    changed.raise_for_status()
    # Persisting a profile sorts its keys. The editor's optimistic version
    # must stay valid for the next edit, independent of JSON key order.
    assert changed.json()["editor"]["version"] == draft(c, later)["version"]
    edit(c, sheet, dark=120, blindsight=5, blind=True)
    view = c.get(first + "/vision").json()
    assert view["sheets"][a]["overrides"] == ["dark"]
    assert view["actors"][a]["dark"] == 0 and view["actors"][a]["blindsight"] == 5
    assert visible() == {a}
    d = draft(c, first)
    d["actors"][a]["blind"] = False
    c.put(first + "/vision", json=d).raise_for_status()
    edit(c, sheet, dark=0)
    d = draft(c, first)
    # The book and the manual 0 coincide today. Re-enable inheritance for tomorrow.
    d["inherit"] = {a: ["dark"]}
    c.put(first + "/vision", json=d).raise_for_status()
    edit(c, sheet, dark=90)
    assert visible() == {a, b}
    assert c.get(first + "/vision").json()["sheets"][a]["overrides"] == ["blind"]
    active = draft(c, later)
    assert active["actors"][twin]["dark"] == 90
    assert active["actors"][twin]["blind"] is False
    active["inherit"] = {twin: ["blind"]}
    assert c.put(later + "/vision", json=active).status_code == 422
    active["actors"][twin]["blind"] = True
    c.put(later + "/vision", json=active).raise_for_status()
    assert draft(c, first)["actors"][a]["blind"] is True
    assert visible() == {a}
    assert (
        c.get("/api/player-display").json()["payload"]["scene_map_id"]
        == first.split("/")[-1]
    )


def test_only_pc_senses_fields_are_inherited_and_sheet_takes_precedence(
    seeded_settings,
):
    c = _client(seeded_settings)
    cid, base, url = make(c)
    scene = realm(c, cid, "way")

    def add(kind):
        result = c.post(
            base + "/entities",
            json={
                "name": "Kira",
                "kind": kind,
                "notes": "Сетива: Тъмнозрение 18 м, сляпо зрение 10 фута\nSpells: Devil's Sight 120 ft",
            },
        )
        result.raise_for_status()
        return result.json()["id"]

    pc, npc = add("pc"), add("npc")
    a, b = piece(c, scene, 160, pc), piece(c, scene, 260, npc)

    def get():
        return c.get(scene + "/vision").json()

    assert get()["sheets"] == {
        a: {"values": {"dark": 60, "blindsight": 10}, "overrides": []}
    }
    assert get()["actors"][b]["dark"] == 0
    assert c.get(url + "/" + npc).status_code == 422
    for key, label, kind, default in [
        ("darkvision_ft", "Darkvision", "number", 45),
        ("senses", "Сетива", "short_text", None),
    ]:
        c.post(
            base + "/custom-fields",
            json={
                "key": key,
                "label": label,
                "field_type": kind,
                "default_value": default,
                "applies_to": ["pc", "npc"],
            },
        ).raise_for_status()
    assert get()["actors"][a]["dark"] == 45
    for who in [pc, npc]:
        c.patch(
            "/api/entities/" + who + "/field-values",
            json={
                "values": {
                    "darkvision_ft": 0,
                    "senses": "Blindsight 15 ft (blind beyond this radius), truesight 30 ft",
                }
            },
        ).raise_for_status()
    assert get()["sheets"][a]["values"] == {
        "dark": 0,
        "blindsight": 15,
        "true_sight": 30,
        "blind": True,
    }
    assert get()["actors"][b]["blindsight"] == 0
    edit(c, url + "/" + pc, dark=90, blind=False)
    assert get()["sheets"][a]["values"] == {
        "dark": 90,
        "blindsight": 15,
        "true_sight": 30,
        "blind": False,
    }
    edit(c, url + "/" + pc, dark=None)
    assert get()["actors"][a]["dark"] == 0


def test_gm_only_scoped_versioned_review(seeded_settings):
    c = _client(seeded_settings)
    _, _, url = make(c)
    _, _, elsewhere = make(c)
    hero = create(c, url, level="4", hp=0, strength=17, classes="Bard 3 / Fighter 1")
    sheet = url + "/" + hero
    prev = c.get(sheet).json()
    assert prev["sheet"]["hp"] == "0"
    assert c.get(elsewhere + "/" + hero).is_error
    change = {"sheet": {"name": "Hero", "dark": 10}, "version": prev["version"]}
    player = {"x-myroll-role": "player"}
    assert c.get(sheet, headers=player).status_code == 403
    assert c.post(url, json=change, headers=player).status_code == 403
    assert c.put(sheet, json=change, headers=player).status_code == 403
    assert (
        c.post(
            url + "/preview",
            data={"provider": "openai_api", "text_input": "Kira"},
            headers=player,
        ).status_code
        == 403
    )
    for invalid in [
        {"dark": -10},
        {"dark": True},
        {"blindsight": 5001},
        {"shares": True},
        {"unknown": "?"},
    ]:
        assert c.put(sheet, json=change | {"sheet": invalid}).status_code == 422
    c.patch("/api/entities/" + hero, json={"name": "Moonlight"}).raise_for_status()
    assert c.put(sheet, json=change).status_code == 409
    assert c.get(sheet).json()["sheet"] == prev["sheet"] | {"name": "Moonlight"}


def test_model_preview_multiple_pages_form_and_invalid_output(
    seeded_settings, monkeypatch
):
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
        "text_input": "Kira",
    }
    image = Image.new("RGB", (110, 210), "white")
    doc, png = BytesIO(), BytesIO()
    image.save(doc, "PDF", save_all=True, append_images=[image])
    image.save(png, "PNG")
    sent = []
    result = '```json\n{"name":"Kira","hp":0,"dark":"60","attacks":"Strike"}\n```'

    def read(profile, payload, timeout):
        assert profile.model_id == "read"
        sent.append(payload)
        return result, {}

    monkeypatch.setattr(provider, "_send_chat", read)
    preview = url + "/preview"
    res = c.post(
        preview,
        data=data,
        files=[
            ("files", ("sheet.pdf", doc.getvalue(), "application/pdf")),
            ("files", ("portrait.png", png.getvalue(), "image/png")),
            ("files", ("notes.md", "Умения".encode(), "text/plain")),
        ],
    )
    assert res.status_code == 200, res.text
    assert res.json() == {
        "sheet": {"name": "Kira", "hp": "0", "dark": 60, "attacks": "Strike"}
    }
    wire = responses_payload(sent[0], codex=False)
    assert not wire["tools"] and wire["store"] is False
    parts = wire["input"][0]["content"]
    assert "JSON" in parts[0]["text"] and "Умения" in parts[0]["text"]
    assert len(parts) == 4
    for p in parts[1:]:
        assert p["type"] == "input_image" and p["image_url"].startswith(
            "data:image/jpeg;base64,"
        )
    assert (
        c.post(preview, data=data | {"provider_revision": "stale"}).status_code == 409
    )
    assert c.post(preview, data=data | {"text_input": ""}).status_code == 422
    assert (
        c.post(
            preview, data=data, files={"files": ("bad.pdf", b"%PDF-not-a-file")}
        ).status_code
        == 422
    )
    assert len(sent) == 1
    for result in ("{}", "[]", '{"dark":-10}', '{"shares":true}', "???"):
        assert c.post(preview, data=data).status_code == 422
    assert c.get(base + "/entities").json()["entities"] == []


def test_import_honors_the_session_model_without_binding_a_new_one(
    migrated_settings, monkeypatch
):
    from backend.tests.test_session_ai_provider import (
        _campaign_session,
        _provider,
        _session,
    )

    c = _client(migrated_settings)
    cid, session = _campaign_session(c)
    url = f"/api/campaigns/{cid}/character-sheets/preview"
    pid = _provider(c, monkeypatch)
    current = c.get("/api/llm/provider-profiles").json()["profiles"][0]
    form = {
        "provider": pid,
        "provider_revision": current["updated_at"],
        "session_id": session,
        "text_input": "Kira",
    }
    sent = []

    def read(profile, payload, timeout):
        sent.append(profile.model_id)
        return '{"name":"Kira"}', {}

    monkeypatch.setattr(provider, "_send_chat", read)
    c.post(url, data=form).raise_for_status()
    assert _session(c, cid, session)["ai_provider"] is None
    c.post(
        f"/api/sessions/{session}/ai-provider", json={"provider_profile_id": pid}
    ).raise_for_status()
    c.patch(
        f"/api/llm/provider-profiles/{pid}", json={"model_id": "replaced"}
    ).raise_for_status()
    c.post(url, data=form).raise_for_status()
    assert c.post(url, data=form | {"provider": "openai_api"}).status_code == 409
    assert sent == ["original-model", "original-model"]
