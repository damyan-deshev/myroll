"""Install multiple private releases together on an isolated table and rehearse every board."""

import argparse
import tempfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app import adventure_pack as pack
from backend.app import sight_geometry as geo
from backend.app import terrain, vision
from backend.app.db.migrate import upgrade_head
from backend.app.factory import create_app
from backend.app.settings import Settings
from backend.app.storage_export import create_export_archive, restore_export_archive


def settings(root):
    return Settings.from_env({"MYROLL_DATA_DIR": str(root), "MYROLL_SEED_MODE": "none"})


def client(cfg):
    return TestClient(create_app(cfg), base_url="http://127.0.0.1:8000")


def sight(kind, b):
    g = terrain.LAYOUTS[kind]["grid"]
    size = SimpleNamespace(
        width=g["cols"] * g["pxPerCell"], height=g["rows"] * g["pxPerCell"]
    )
    for light in ("day", "dark"):
        config = vision.Settings(mode="party", ambient=light)
        space = geo.Space(size, kind, config)
        assert len(space.keys) == len(terrain.LAYOUTS[kind]["cells"])
        party = {
            str(i): (space.keys[p.cell], vision.Senses()) for i, p in enumerate(b.cast)
        }
        party["eye"] = (
            space.keys[b.cast[0].cell if b.cast else 0],
            vision.Senses(shares=True, dark=60),
        )
        current = vision.calculate(space, config, party)
        current.wire()
        if b.legacy in terrain.DOWNFALL:
            assert geo.architecture(kind) == geo.architecture(b.legacy), kind
            old = geo.Space(size, b.legacy, config)
            assert old.keys == space.keys and old.points == space.points, kind
            previous = vision.calculate(old, config, party)
            assert (
                current.states == previous.states
                and current.actors == previous.actors
                and current.veils == previous.veils
            ), kind
    return len(geo.architecture(kind))


def read(r):
    r.raise_for_status()
    return r.json()


def run(cfg, c, file):
    with file.open("rb") as f:
        digest = read(c.post("/api/adventures", files={"file": (file.name, f)}))[
            "digest"
        ]
    book = pack.manifest(cfg.asset_dir, digest)
    bind = "/api/adventures/" + digest + "/bind"
    cid = str(uuid4())
    data = {"request_id": cid}
    selection = read(c.post(bind, json=data))
    assert selection == read(c.post(bind, json=data))
    api = f"/api/campaigns/{cid}"
    state = read(c.get(api + "/adventure"))
    assert set(state["actors"]) == set(book.actors)
    route = api + "/scenes/" + selection["sceneId"] + "/maps"
    assignments = read(c.get(route))
    urls = {}
    walls = 0
    count = 0
    for key, b in book.boards.items():
        kind = pack.terrain_ref(digest, key)
        mid = state["maps"][key]
        link = next((x for x in assignments if x["map_id"] == mid), None)
        if not link:
            link = read(c.post(route, json={"map_id": mid}))
        url = urls[key] = "/api/scene-maps/" + link["id"]
        read(c.patch(url, json={"view_3d": True}))
        board = read(c.get(url + "/tokens"))
        actors = board["tokens"]
        assert len(actors) == sum(not p.stored for p in b.cast), (key, len(actors))
        assert sorted((t["x"], t["y"], t["miniature"]) for t in actors) == sorted(
            (*terrain.pixels(p.cell, kind), pack.model_id(book, p.miniature))
            for p in b.cast
            if not p.stored
        ), key
        count += len(actors)
        view = read(
            c.post("/api/player-display/show-map", json={"scene_map_id": link["id"]})
        )["payload"]
        assert view["terrain"] == kind and all(not t["name"] for t in view["tokens"])
        drawn = read(c.get("/api/boards/" + kind + "?audience=true"))
        assert not drawn["labels"] and "sight" not in drawn and "cast" not in drawn
        assert c.get("/api/boards/" + kind + "/model?audience=true").is_success
        walls += sight(kind, b)
        print(key, len(actors), "figures", flush=True)
    tested = 0
    for key, b in book.boards.items():
        if not b.passages:
            continue
        origin = urls[key]
        for gate, passage in b.passages.items():
            dest = urls[passage.target]
            # Exercise each gate in the disposable campaign without filling its landing.
            free = next(
                i
                for i in range(
                    len(terrain.LAYOUTS[pack.terrain_ref(digest, key)]["cells"])
                )
                if i not in {p.cell for p in b.cast if not p.stored}
            )
            x, y = terrain.pixels(free, pack.terrain_ref(digest, key))
            marker = read(
                c.post(
                    origin + "/tokens",
                    json={
                        "name": "Probe",
                        "x": x,
                        "y": y,
                        "width": 12,
                        "height": 12,
                        "visibility": "player_visible",
                    },
                )
            )
            token = marker["token"]["id"]
            source = read(c.get(origin + "/tokens"))
            before = read(
                c.post(
                    "/api/player-display/show-map",
                    json={"scene_map_id": origin.split("/")[-1]},
                )
            )["payload"]
            out = read(
                c.post(
                    origin + "/terrain/cross",
                    json={
                        "version": source["version"],
                        "token_id": token,
                        "map_id": state["maps"][passage.target],
                        "passage": gate,
                    },
                )
            )
            assert out["player_display"]["payload"]["terrain"] == before["terrain"]
            assert token in {t["id"] for t in read(c.get(dest + "/tokens"))["tokens"]}
            assert token not in {
                t["id"] for t in read(c.get(origin + "/tokens"))["tokens"]
            }
            tested += 1
            c.delete("/api/tokens/" + token).raise_for_status()
    c.delete("/api/adventures/" + digest).raise_for_status()
    assert read(c.get(api + "/adventure")) == state
    print(
        book.id,
        len(book.boards),
        "boards",
        walls,
        "walls",
        count,
        "placed",
        tested,
        "passages",
        len(book.places),
        "locations",
        flush=True,
    )
    return api, state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path, nargs="+")
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        cfg = settings(root / "test")
        upgrade_head(cfg)
        with client(cfg) as c:
            records = [run(cfg, c, f) for f in parser.parse_args().sources]
        restore_export_archive(create_export_archive(cfg).path, root / "restored")
        pack.manifest.cache_clear()
        with client(settings(root / "restored")) as c:
            assert not read(c.get("/api/adventures"))
            for api, state in records:
                assert read(c.get(api + "/adventure")) == state
                for key in state["maps"]:
                    c.get(
                        "/api/boards/"
                        + pack.terrain_ref(state["digest"], key)
                        + "/model"
                    ).raise_for_status()
        print("Restore OK")


if __name__ == "__main__":
    main()
