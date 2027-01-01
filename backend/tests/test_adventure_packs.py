"""Portable adventures with a new identity, shared artwork and different geometry."""

import hashlib
import io
import json
import struct
import zipfile
from uuid import uuid4

import pytest
from PIL import Image

from backend.app import adventure_pack as pack
from backend.app import terrain
from backend.app.settings import Settings
from backend.app.storage_export import create_export_archive, restore_export_archive
from backend.tests.test_api import _assign_scene_map, _client
from backend.tests.test_terrain import show


def mesh(uri=None):
    data = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
    doc = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(data)}],
        "bufferViews": [{"buffer": 0, "byteLength": len(data)}],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [0, 0, 0],
                "max": [1, 1, 0],
            }
        ],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "nodes": [{"mesh": 0}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    if uri:
        doc["buffers"][0]["uri"] = uri
    block = json.dumps(doc).encode()
    block += b" " * (-len(block) % 4)
    return (
        struct.pack(
            "<4sIII4s", b"glTF", 2, 28 + len(block) + len(data), len(block), b"JSON"
        )
        + block
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )


def archive(revision=1, title="Tides", invalid=""):
    plan = io.BytesIO()
    Image.new("RGB", (80, 80), "navy").save(plan, "PNG")
    files = {
        "shared.png": plan.getvalue(),
        "story.md": b"# Harbour\n\nPrivate entry.\n",
        "cast.glb": mesh("external.bin" if invalid == "uri" else None),
    }
    boards = {}
    places = {}
    for i, k in enumerate(("pier", "cliff")):
        layout = {
            "grid": {"rows": 4, "cols": 4, "feetPerCell": 5, "pxPerCell": 20},
            "cells": [
                {
                    "x": x - 1.5,
                    "y": 1.5 - y,
                    "z": i * 2,
                    "on": k,
                    "level": i,
                    "next": [],
                }
                for x in range(4)
                for y in range(4)
            ],
            "sight": {"walls": []},
            "labels": {k: "Secret point"},
        }
        if k == "pier":
            layout["cells"].append(
                {"x": -0.5, "y": 0.5, "z": 2, "on": "deck", "level": 1, "next": []}
            )
        files[k + ".json"] = json.dumps(layout).encode()
        boards[k] = {
            "title": k,
            "plan": "shared.png",
            "model": "cast.glb",
            "layout": k + ".json",
            "shots": [],
            "cast": [
                {
                    "name": "Hidden" if i else "Sailor",
                    "actor": "guide",
                    "miniature": "s",
                    "color": "#aa11cc",
                    "cell": i,
                    "size": 1,
                    "hidden": bool(i),
                }
            ],
        }
        places[k + "/R1"] = {"label": k, "board": k, "section": "r"}
    boards["pier"]["cast"].append(
        {
            "name": "Coin",
            "miniature": "s",
            "cell": 4,
            "color": "#aa1122",
            "size": 1,
            "stored": True,
        }
    )
    boards["pier"]["passages"] = {
        "stairs": {"target": "cliff", "shot": "all", "label": "Steps", "cells": [3]}
    }
    manifest = {
        "format": 1,
        "id": "tidal",
        "revision": revision,
        "title": title,
        "start": "pier/R1",
        "books": {"bg": {"title": "Story", "file": "story.md", "sections": ["r"]}},
        "boards": boards,
        "places": places,
        "actors": {"guide": {"label": "Sailor", "sculpt": "s"}},
        "pieces": {"s": {"model": "cast.glb", "portrait": "shared.png"}},
        "tracks": {"moon": {"label": "Moon", "high": 3}},
        "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
    }
    if invalid == "xref":
        places["cliff/R1"]["section"] = "no"
    if invalid == "hash":
        files["story.md"] += b"bad"
    if invalid == "extra":
        files["helper.js"] = b""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("manifest.json", json.dumps(manifest))
        for k, b in files.items():
            z.writestr(k, b)
    return buf.getvalue()


@pytest.fixture
def client(migrated_settings, monkeypatch):
    for name in ("LAYOUTS", "SUPPORTS", "OUTDOOR_CELLS"):
        monkeypatch.setattr(terrain, name, dict(getattr(terrain, name)))
    return _client(migrated_settings)


def upload(client, **kwargs):
    return client.post(
        "/api/adventures", files={"file": ("Test.myroll", archive(**kwargs))}
    )


def bind(client, digest):
    url = "/api/adventures/" + digest + "/bind"
    cid = str(uuid4())
    data = {"request_id": cid}
    sel = client.post(url, json=data).raise_for_status().json()
    assert client.post(url, json=data).json() == sel
    api = "/api/campaigns/" + cid
    maps = client.get(api + "/scenes/" + sel["sceneId"] + "/maps").json()
    assert len(maps) == 1
    return cid, sel["sceneId"], api + "/adventure", "/api/scene-maps/" + maps[0]["id"]


@pytest.mark.parametrize("reason", ["xref", "hash", "extra", "uri"])
def test_failed_install_keeps_library_empty(client, reason):
    assert upload(client, invalid=reason).status_code == 422
    assert client.get("/api/adventures").json() == []


def test_pinned_tables_and_restore(client, migrated_settings, tmp_path):
    digest = upload(client).raise_for_status().json()["digest"]
    assert upload(client).json()["digest"] == digest
    assert upload(client, title="different").status_code == 409
    _, _, first, url = bind(client, digest)
    _, _, second, _ = bind(client, digest)
    patch = {"version": 0, "journal": "Private salt", "tracks": {"moon": 3}}
    assert client.patch(first, json=patch).json()["tracks"] == {"moon": 3}
    assert client.patch(first, json=patch).status_code == 409
    assert not client.get(second).json()["journal"]
    assert upload(client, revision=2).json()["digest"] != digest
    assert client.delete("/api/adventures/" + digest).is_success
    assert [r["revision"] for r in client.get("/api/adventures").json()] == [2]
    assert (
        client.post(
            "/api/adventures/" + digest + "/bind", json={"request_id": str(uuid4())}
        ).status_code
        == 404
    )
    assert show(client, url)["terrain"] == pack.terrain_ref(digest, "pier")
    target = tmp_path / "fresh"
    restore_export_archive(create_export_archive(migrated_settings).path, target)
    pack.manifest.cache_clear()
    for k in ("pier", "cliff"):
        terrain.LAYOUTS.pop(pack.terrain_ref(digest, k))
    other = _client(
        Settings.from_env({"MYROLL_DATA_DIR": str(target), "MYROLL_SEED_MODE": "none"})
    )
    assert other.get(first).json()["journal"] == patch["journal"]
    assert other.get(second).json()["tracks"] == {"moon": 0}
    assert show(other, url)["terrain"] == pack.terrain_ref(digest, "pier")
    assert (
        other.get("/api/boards/" + pack.terrain_ref(digest, "pier") + "/model").content
        == mesh()
    )


def test_same_image_separate_terrain_and_published_resources(client):
    digest = upload(client).json()["digest"]
    cid, sid, api, url = bind(client, digest)
    state = client.get(api).json()
    listing = client.get("/api/adventures", params={"campaign_id": cid}).json()
    assert listing[0]["current"] and not listing[0]["canAttach"]
    cover = "/api/adventures/" + digest + "/cover"
    assert client.get(cover).headers["content-type"] == "image/png"
    assert client.get(cover, headers={"x-myroll-role": "player"}).status_code == 403
    assert len(set(state["maps"].values())) == 2
    player = {"x-myroll-role": "player"}
    assert client.get(api, headers=player).status_code == 403
    kind = pack.terrain_ref(digest, "pier")
    base = "/api/boards/" + kind
    assert client.get(base, headers=player).status_code == 403
    assert client.get(base + "?audience=true").status_code == 404
    view = show(client, url)
    assert view["terrain"] == kind and len(view["tokens"]) == 1
    token = view["tokens"][0]
    piece = "/api/figures/" + token["miniature"] + "/model?audience=true"
    assert client.get(piece, headers=player).content == mesh()
    public = client.get(base + "?audience=true", headers=player).json()
    assert not public["labels"] and "cast" not in public and "sight" not in public
    assert public["cells"][0]["z"] == 0
    cliff = "/api/boards/" + pack.terrain_ref(digest, "cliff")
    dest = _assign_scene_map(client, cid, sid, state["maps"]["cliff"])
    assert client.get(cliff).json()["cells"][0]["z"] == 2
    assert client.get(cliff + "/model?audience=true").status_code == 404
    assert client.get(base + "/model?audience=true").is_success
    command = {
        "token_id": token["id"],
        "version": client.get(url + "/tokens").json()["version"],
    }
    client.post(url + "/terrain/move", json=dict(command, cell=7)).raise_for_status()
    command["version"] = client.get(url + "/tokens").json()["version"]
    move = (
        client.post(
            url + "/terrain/cross",
            json=dict(command, map_id=state["maps"]["cliff"], passage="stairs"),
        )
        .raise_for_status()
        .json()
    )
    assert move["player_display"]["payload"]["terrain"] == kind
    assert client.get(piece).status_code == 404
    dest_url = "/api/scene-maps/" + dest["id"]
    client.patch(dest_url, json={"view_3d": True}).raise_for_status()
    assert [t["id"] for t in show(client, dest_url)["tokens"]] == [token["id"]]
    client.post("/api/player-display/blackout").raise_for_status()
    assert client.get(cliff + "/model?audience=true").status_code == 404
    assert client.get(piece).status_code == 404


def test_table_identity_drafts_and_boxed_props(client):
    from backend.tests.test_api import _create_scene

    digest = upload(client).json()["digest"]
    cid, _, api, url = bind(client, digest)
    _, _, api2, _ = bind(client, digest)
    state = client.get(api).json()
    base = "/api/campaigns/" + cid
    source = state["books"]["bg"]["id"]
    assert client.delete(base + "/adventure-sources/" + source).status_code == 409
    assert client.get(base + "/adventure-sources/" + source).is_success
    assert state["books"]["bg"]["id"] != client.get(api2).json()["books"]["bg"]["id"]
    assert len(client.get(base + "/figure-case").json()) == 1
    other = _create_scene(client, cid)
    _assign_scene_map(client, cid, other["id"], state["maps"]["pier"])
    assert len(client.get(base + "/figure-case").json()) == 1
    for i, name in enumerate(["Otter", "Bob"]):
        client.put(
            base + "/party-names/guide", json={"version": i, "name": name}
        ).raise_for_status()
    assert client.get(base + "/party-names").json()["names"]["guide"] == [
        "Otter",
        "Bob",
    ]
    assert client.get(api2.rsplit("/", 1)[0] + "/party-names").json()["names"] == {}
    assert client.get(url + "/tokens").json()["tokens"][0]["nickname"] == "Bob"


def test_overlapping_support_preview_and_commit(client):
    digest = upload(client).json()["digest"]
    _, _, _, url = bind(client, digest)
    pc = (
        client.post(
            url + "/tokens",
            json={
                "x": 30,
                "y": 30,
                "visibility": "player_visible",
                "width": 10,
                "height": 10,
            },
        )
        .raise_for_status()
        .json()["token"]
    )
    assert pc["surface"] == "deck"
    config = client.get(url + "/vision").json()
    draft = {k: config[k] for k in ("version", "config", "actors")}
    draft["config"].update(mode="single", focus=pc["id"], ambient="dark")
    draft["actors"][pc["id"]]["dark"] = 20
    client.put(url + "/vision", json=draft).raise_for_status()
    assert "sight" in show(client, url)["fog"]
    client.patch(url, json={"view_3d": False}).raise_for_status()
    for x, support in [(50, "pier"), (30, "pier")]:
        preview = (
            client.post(
                url + "/vision/preview",
                json={"look": {"token_id": pc["id"], "x": x, "y": 30}},
            )
            .raise_for_status()
            .json()
        )
        result = (
            client.patch("/api/tokens/" + pc["id"], json={"x": x, "y": 30})
            .raise_for_status()
            .json()
        )
        assert result["token"]["surface"] == support
        field = result["player_display"]["payload"]["fog"]["sight"]
        assert preview["field"] == field
