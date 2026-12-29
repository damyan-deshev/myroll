import json
from dataclasses import replace

import pytest

from backend.app import map_index, map_search, terrain
from backend.app.bundled_assets import load_bundled_packs
from backend.app.map_embeddings import DIM, MODEL
from backend.tests.test_api import _client, _write_fixture_bundled_pack


def test_catalog_search_fallback_and_validation(seeded_settings, tmp_path, monkeypatch):
    folder = tmp_path / "bundled"
    monkeypatch.setenv("MYROLL_MAP_SEARCH_DIR", str(tmp_path / "missing"))
    settings = replace(seeded_settings, bundled_asset_pack_dirs=(folder,))
    client = _client(settings)
    assert client.get("/api/bundled-asset-packs").json() == []
    fixture = _write_fixture_bundled_pack(folder)
    url = f"/api/bundled-asset-packs/{fixture['pack_id']}/search"
    assert client.get("/api/bundled-asset-packs").json()[0]["id"] == fixture["pack_id"]
    assert client.post(url, json={"query": "засада"}).json() == {
        "available": False,
        "indexing": False,
        "ids": [],
    }
    for body in ({}, {"query": "   "}, {"query": "q" * 301}, {"query": "x", "similar_to": "y"}):
        assert client.post(url, json=body).status_code == 422
    assert client.post(url, json={"similar_to": "missing"}).status_code == 404
    assert client.post("/api/bundled-asset-packs/missing/search", json={"query": "sky"}).status_code == 404


def test_all_maps_have_theme_and_rendered_terrain_has_preview(test_settings):
    pack = next(p for p in load_bundled_packs(test_settings) if p.id == "myroll_battle_maps_production_v1")
    data = map_index.catalog(pack)
    assert len(data.documents) == len(data.ids) == 608
    assert len(data.previews) == len(terrain.BOARDS)
    assert {m.category_key for m in pack.maps} == set(map_index.THEMES)
    assert {doc.group for doc in data.documents} == {v["group"] for v in map_index.THEMES.values()}
    assert {"вода", "мрак"} <= map_index.features("Мрачни подземия над водата")
    assert "гора" not in map_index.features("Горната галерия")


def test_incremental_registration_and_atomic_refresh(seeded_settings, tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    root, folder = tmp_path / "index", tmp_path / "packs"
    (root / MODEL).mkdir(parents=True)
    monkeypatch.setenv("MYROLL_MAP_SEARCH_DIR", str(root))
    monkeypatch.delenv("MYROLL_AUTO_INDEX", raising=False)
    settings = replace(seeded_settings, bundled_asset_pack_dirs=(folder,))
    calls = []

    class Encoder:
        def __init__(self, path, images=False):
            assert path == root / MODEL

        def encode(self, batch):
            calls.extend(["art" if isinstance(value, dict) else "text" for value in batch])
            return np.eye(len(batch), DIM, dtype=np.float32)

        def query(self, text):
            return np.eye(1, DIM, dtype=np.float32)[0]

    monkeypatch.setattr(map_index, "Encoder", Encoder)
    monkeypatch.setattr(map_search, "Encoder", Encoder)
    fixture = _write_fixture_bundled_pack(folder)
    pack = load_bundled_packs(settings)[0]
    client = _client(settings)
    api = "/api/bundled-asset-packs/" + pack.id
    assert client.get(api + "/maps").is_success
    map_search._writer.submit(lambda: None).result(timeout=10)
    path = map_index.index_path(root, pack.id)
    assert path.is_file() and calls == ["art", "text"]
    assert client.post(api + "/search", json={"query": "руини"}).json()["ids"] == [fixture["asset_id"]]
    similar = client.post(api + "/search", json={"similar_to": fixture["asset_id"]}).json()
    assert similar == {"available": True, "ids": [], "indexing": False}
    assert map_index.build(map_index.catalog(pack), root) == {"art": 0, "text": 0, "preview": 0}

    # New manifest, same pixels. The old snapshot cannot rank the revised map.
    manifest = json.loads(fixture["manifest_path"].read_text())
    manifest["assets"][0]["title"] = "Distant moon"
    fixture["manifest_path"].write_text(json.dumps(manifest))
    changed = load_bundled_packs(settings)[0]
    assert changed.maps[0].title == "Distant moon"
    assert map_search.search(changed, "moon", None) is None
    assert client.get(api + "/maps").is_success
    map_search._writer.submit(lambda: None).result(timeout=10)
    assert calls == ["art", "text", "text"]
    assert map_search.search(changed, "moon", None) == [fixture["asset_id"]]

    old = path.read_bytes()
    monkeypatch.setattr(Encoder, "encode", lambda *_: np.zeros((1, DIM)))
    another = replace(changed, maps=(replace(changed.maps[0], title="New text"),))
    with pytest.raises(ValueError):
        map_index.build(map_index.catalog(another), root)
    assert path.read_bytes() == old
    assert map_search.search(changed, "moon", None) == [fixture["asset_id"]]
