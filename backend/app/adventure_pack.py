"""Portable, inert adventure releases. Only validated files enter the private asset tree."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
import struct
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from backend.app import npc_sheets, terrain
from backend.app.adventure_import import (
    decode_adventure_bytes,
    parse_adventure_markdown,
)
from backend.app.api.errors import api_error
from backend.app.db.models import AdventureRelease
from backend.app.sight_geometry import Wall

Key = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}$")]
Ref = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_./-]{0,158}$")]
Name = Annotated[str, Field(min_length=1, max_length=160)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
MAX_ARCHIVE = 1024**3
MAX_EXPANDED = 3 * MAX_ARCHIVE
ASSET = re.compile(
    r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*\.(?:glb|json|webp|jpg|png|md)\Z"
)
BOARD = re.compile(r"pack-([a-f0-9]{64})-([A-Za-z0-9_-]{1,63})\Z")


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Book(Data):
    title: Name
    file: Ref
    sections: list[Ref]


class Actor(Data):
    label: Name
    en: str = ""
    sculpt: Key
    places: list[str] = []
    also: list[str] = []
    profile: dict = {}
    section: Ref | None = None


class Piece(Data):
    model: Ref
    portrait: Ref


class Placement(Data):
    name: Name
    actor: str | None = None
    miniature: Key
    cell: int = Field(ge=0)
    color: str = Field(pattern="^#[0-9A-Fa-f]{6}$")
    size: float = Field(gt=0, le=10)
    rotation: float = 0
    hidden: bool = False
    stored: bool = False


class Shot(Data):
    id: Key
    x: float
    z: float
    h: float = 0
    r: float = Field(gt=0)
    d: float = Field(default=0, ge=0)
    phi: float = Field(default=0.64, gt=0, le=1.58)
    theta: float = 0.21
    layer: Key | None = None
    alsoLayers: list[Key] = []
    level: int | None = None
    on: Key | None = None
    reveal: bool = False
    distance: float | None = Field(default=None, gt=0)
    span: float | None = Field(default=None, gt=0)


class Passage(Data):
    target: Key
    cells: list[int] = Field(min_length=1)
    label: Name
    shot: Key


class Effects(Data):
    sky: int = Field(default=0x304346, ge=0, le=0xFFFFFF)
    lights: list[tuple[float, float, float, int, float, float]] = []
    mist: float = Field(default=0.28, ge=0, le=1)
    layers: dict[Key, Key] = {}
    water: float | None = None
    wetland: tuple[float, float, bool] | None = None
    covered: bool = False
    dust: bool = True
    patina: float = Field(default=0, ge=0, le=1)


class Board(Data):
    title: Name
    en: str = ""
    plan: Ref
    model: Ref
    layout: Ref
    shots: list[Shot]
    start: Key = "all"
    cast: list[Placement] = []
    effects: Effects = Effects()
    passages: dict[Key, Passage] = {}
    variants: dict[Key, dict[int, Ref]] = {}
    maxZoom: float = Field(default=21, ge=1, le=100)
    legacy: Key | None = None


class Location(Data):
    label: Name
    en: str = ""
    board: Key
    shot: Key = "all"
    section: Ref
    guide: Ref | None = None
    anchor: str = ""
    page: int | None = None
    links: list[Ref] = []


class Track(Data):
    label: Name
    low: int = 0
    high: int
    initial: int = 0
    marks: dict[int, str] = {}
    board: Key | None = None


class Row(Data):
    lo: int
    hi: int
    text: dict[Key, str]


class Roll(Data):
    sides: int = Field(gt=0, le=100000)
    rows: list[Row]


class Manifest(Data):
    format: Literal[1]
    id: Key
    revision: int = Field(gt=0, le=2147483647)
    title: Name
    start: Ref
    files: dict[Ref, Digest]
    books: dict[Key, Book]
    boards: dict[Key, Board]
    places: dict[Ref, Location]
    actors: dict[str, Actor]
    pieces: dict[Key, Piece]
    tracks: dict[Key, Track] = {}
    tables: dict[Ref, Roll] = {}
    cards: dict[Ref, dict[Key, str]] = {}
    journal: Ref | None = None
    legacyJournal: Key | None = None
    legacyClock: Key | None = None


def check(ok, where):
    if not ok:
        raise ValueError(f"Invalid adventure field: {where}")


def no_duplicates(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs), "duplicate keys")
    return obj


def load_json(b):
    def invalid(value):
        raise ValueError("Non-finite number")

    return json.loads(b, object_pairs_hook=no_duplicates, parse_constant=invalid)


def validate_glb(path):
    size = path.stat().st_size
    with path.open("rb") as f:
        magic, version, length, n, chunk = struct.unpack("<4sIII4s", f.read(20))
        check(
            (magic, version, length, chunk) == (b"glTF", 2, size, b"JSON")
            and 0 < n <= min(size - 28, 16 << 20),
            path.name,
        )
        doc = load_json(f.read(n))
        binary, kind = struct.unpack("<I4s", f.read(8))
        check(kind == b"BIN\0" and binary + 28 + n == size, "binary")
    check(
        doc["asset"]["version"] == "2.0"
        and len(doc["buffers"]) == 1
        and doc["buffers"][0]["byteLength"] <= binary,
        "buffer",
    )
    allowed = {
        "KHR_materials_unlit",
        "KHR_materials_emissive_strength",
        "EXT_mesh_gpu_instancing",
        "KHR_texture_transform",
        "KHR_materials_transmission",
        "KHR_materials_ior",
        "KHR_materials_specular",
    }

    def walk(v):
        if isinstance(v, dict):
            check(
                "uri" not in v and not (set(v.get("extensions", {})) - allowed),
                "embedded glTF only",
            )
            for val in v.values():
                walk(val)
        elif isinstance(v, list):
            for val in v:
                walk(val)

    walk(doc)
    for img in doc.get("images", []):
        check(
            "bufferView" in img
            and img.get("mimeType") in ("image/png", "image/jpeg", "image/webp"),
            "texture",
        )
    for view in doc["bufferViews"]:
        check(
            view["buffer"] == 0
            and 0 <= view.get("byteOffset", 0) <= binary - view["byteLength"],
            "buffer view",
        )
    for a in doc["accessors"]:
        check(
            0 < a["count"] <= binary
            and "sparse" not in a
            and 0 <= a["bufferView"] < len(doc["bufferViews"]),
            "accessor",
        )
        view = doc["bufferViews"][a["bufferView"]]
        nbytes = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}[
            a["componentType"]
        ] * {
            "SCALAR": 1,
            "VEC2": 2,
            "VEC3": 3,
            "VEC4": 4,
            "MAT2": 4,
            "MAT3": 9,
            "MAT4": 16,
        }[a["type"]]
        stride = view.get("byteStride", nbytes)
        check(
            stride >= nbytes
            and 0
            <= a.get("byteOffset", 0)
            <= view["byteLength"] - ((a["count"] - 1) * stride + nbytes),
            "accessor range",
        )
    check(doc["scenes"] and doc["meshes"] and doc["nodes"], "scene")
    parents = set()
    for i, node in enumerate(doc["nodes"]):
        for child in node.get("children", []):
            check(0 <= child < len(doc["nodes"]) and child not in parents, "child")
            parents.add(child)
    seen = set()

    def descend(i):
        check(i not in seen, "recursive nodes")
        seen.add(i)
        for j in doc["nodes"][i].get("children", []):
            descend(j)

    for i in range(len(doc["nodes"])):
        if i not in parents:
            descend(i)
    check(len(seen) == len(doc["nodes"]), "node tree")
    check(0 <= doc.get("scene", 0) < len(doc["scenes"]), "scene index")
    for s in doc["scenes"]:
        check(
            all(0 <= i < len(doc["nodes"]) and i not in parents for i in s["nodes"]),
            "scene root",
        )
    for node in doc["nodes"]:
        if "mesh" in node:
            check(0 <= node["mesh"] < len(doc["meshes"]), "mesh")
    for mesh in doc["meshes"]:
        for primitive in mesh["primitives"]:
            check(
                0 <= primitive["attributes"]["POSITION"] < len(doc["accessors"]),
                "mesh position",
            )
    return {node.get("name") for node in doc["nodes"]}


def section_ids(b):
    return set(b.sections)


def validate(root: Path, book: Manifest):
    files = set()

    def file(key, *suffix):
        check(key in book.files and key.endswith(suffix), key)
        files.add(key)
        return root / key

    def image(key):
        path = file(key, ".webp", ".jpg", ".png")
        with Image.open(path) as im:
            check(
                im.format in ("WEBP", "JPEG", "PNG")
                and im.width * im.height <= 50000000,
                key,
            )
            dims = im.size
            im.verify()
            return dims

    check(
        {loc.board for loc in book.places.values()} == set(book.boards),
        "unreachable board",
    )
    check(book.start in book.places and any(k != "guide" for k in book.books), "start")
    for lang, b in book.books.items():
        parsed = parse_adventure_markdown(
            decode_adventure_bytes(file(b.file, ".md").read_bytes()), source_id="pack"
        )
        check(len(parsed.sections) == len(b.sections) == len(section_ids(b)), lang)

    def linked(section):
        return all(
            section in section_ids(b) for k, b in book.books.items() if k != "guide"
        )

    if book.journal:
        check(linked(book.journal), "journal")
    for key, p in book.pieces.items():
        file(p.model, ".glb")
        image(p.portrait)
    for key, a in book.actors.items():
        check(
            key
            and len(key) <= 128
            and not key.startswith("_")
            and "/" not in key
            and a.sculpt in book.pieces,
            key,
        )
        if a.section:
            check(linked(a.section), "actor section")
        if a.profile:
            validate_profile(a.profile)
    cells = {}
    for key, b in book.boards.items():
        file(b.model, ".glb")
        raw = load_json(file(b.layout, ".json").read_bytes())
        g = raw["grid"]
        check(
            g.get("type", "square") == "square"
            and all(
                isinstance(g[k], int) and g[k] > 0
                for k in ("rows", "cols", "pxPerCell")
            )
            and g["cols"] * g["rows"] <= 40000
            and max(g["cols"], g["rows"]) <= 2048,
            "grid",
        )
        check(not g.get("offsetX") and not g.get("offsetY"), "aligned grid")
        check(
            isinstance(raw.get("labels", {}), dict)
            and all(isinstance(v, str) for v in raw.get("labels", {}).values()),
            "labels",
        )
        heights = {}
        for node, mode in b.effects.layers.items():
            check(
                mode
                in {"open", "roof", "cover", "veil", "mist"}
                | {x.layer for x in b.shots}
                | {v for x in b.shots for v in x.alsoLayers},
                node,
            )
        for x, y, z, tint, power, radius in b.effects.lights:
            check(0 <= tint <= 0xFFFFFF and power >= 0 and radius > 0, "light")
        w, h = image(b.plan)
        check(
            g["cols"] * g["pxPerCell"] == w
            and g["rows"] * g["pxPerCell"] == h
            and 4 <= g["pxPerCell"] <= 500
            and g["feetPerCell"] > 0,
            b.plan,
        )
        xy = set()
        cells[key] = len(raw["cells"])
        check(0 < cells[key] <= 200000, key)
        for c in raw["cells"]:
            x, y = c["x"], c["y"]
            check(
                0 <= x + g["cols"] / 2 < g["cols"]
                and 0 <= g["rows"] / 2 - y < g["rows"]
                and math.isfinite(c["z"])
                and isinstance(c["on"], str)
                and isinstance(c["level"], int),
                "cell",
            )
            check(
                (x + g["cols"] / 2) % 1 == 0.5
                and (g["rows"] / 2 - y) % 1 == 0.5
                and c["on"],
                "cell alignment",
            )
            height = round(40 + c["z"] * 10)
            levels = heights.setdefault((x, y), set())
            check(
                0 < height < 256 and len(levels) < 8 and height not in levels,
                "sight surface",
            )
            levels.add(height)
            check((x, y, c["on"]) not in xy, "duplicate support")
            xy.add((x, y, c["on"]))
        for x, y, z in raw["sight"].get("floor_fill", []):
            check(
                isinstance(x, int)
                and isinstance(y, int)
                and 0 <= x < g["cols"]
                and 0 <= y < g["rows"]
                and 0 < round(40 + z * 10) < 256,
                "fill",
            )
        for x1, y1, x2, y2, floor in raw["sight"].get("storeys", []):
            check(
                0 <= x1 < x2 <= g["cols"]
                and 0 <= y1 < y2 <= g["rows"]
                and isinstance(floor, int),
                "floor",
            )
        for veil in raw["sight"].get("veils", []):
            check(
                veil["surface"] in {c["on"] for c in raw["cells"]}
                and veil["distance"] >= 0
                and isinstance(veil["key"], str),
                "veil",
            )
        for w in raw["sight"]["walls"]:
            wall = Wall(**w)
            check(
                wall.kind in ("door", "window", "wall")
                and all(map(math.isfinite, wall[:6])),
                "wall",
            )
        ids = {s.id for s in b.shots}
        check(
            len(ids) == len(b.shots) and "all" not in ids and b.start in ids | {"all"},
            "camera",
        )
        occupied = set()
        for p in b.cast:
            check(
                (not p.actor or p.actor in book.actors)
                and p.miniature in book.pieces
                and p.cell < cells[key]
                and p.size * g["pxPerCell"] <= 1000,
                p.name,
            )
            if not p.stored:
                check(p.cell not in occupied, "occupied")
                occupied.add(p.cell)
    for b in book.boards.values():
        for track, choices in b.variants.items():
            check(track in book.tracks, "decor")
            for choice, path in choices.items():
                check(
                    book.tracks[track].low <= choice <= book.tracks[track].high, "decor"
                )
                file(path, ".glb")
        for p in b.passages.values():
            check(
                p.target in cells
                and all(0 <= i < cells[p.target] for i in p.cells)
                and p.shot in {s.id for s in book.boards[p.target].shots} | {"all"},
                "passage",
            )
    for k, p in book.places.items():
        check(
            p.board in book.boards
            and p.shot in {s.id for s in book.boards[p.board].shots} | {"all"},
            k,
        )
        check(set(p.links) <= book.places.keys(), k)
        check(
            all(
                p.section in section_ids(b)
                for lang, b in book.books.items()
                if lang != "guide"
            ),
            p.section,
        )
        if p.guide:
            check(
                "guide" in book.books and p.guide in book.books["guide"].sections,
                "guide",
            )
    for k, t in book.tables.items():
        check(k in book.places, k)
        n = 1
        for row in t.rows:
            check(row.lo == n and row.lo <= row.hi <= t.sides and row.text, k)
            n = row.hi + 1
        check(n == t.sides + 1, k)
    for t in book.tracks.values():
        check(
            t.low <= t.initial <= t.high and (not t.board or t.board in book.boards),
            t.label,
        )
    check(set(book.cards) <= book.places.keys(), "card")
    check(files == book.files.keys(), "unreferenced assets")
    models = {
        path: validate_glb(root / path) for path in files if path.endswith(".glb")
    }
    for b in book.boards.values():
        check(set(b.effects.layers) <= models[b.model], "missing layer")


def validate_profile(p):
    for k, d in p.get("variants", {}).items():
        check(
            re.fullmatch("[a-z][a-z0-9-]{0,79}", k) and k != "campaign" and d["title"],
            "variant",
        )
    check(
        p.get("active", "campaign") in {"campaign", *p.get("variants", {})}, "profile"
    )
    for editions in [
        p.get("source", {}),
        *(d["seed"] for d in p.get("variants", {}).values()),
    ]:
        for fields in editions.values():
            npc_sheets.ProfilePatch(version=0, overrides=fields)


def unpack(archive, root):
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        names = {i.filename for i in infos}
        check(
            len(infos) == len(names) <= 10000
            and sum(i.file_size for i in infos) <= MAX_EXPANDED,
            "size or duplicate",
        )
        check(z.getinfo("manifest.json").file_size <= 32 << 20, "manifest")
        book = Manifest.model_validate(load_json(z.read("manifest.json")))
        check(names == set(book.files) | {"manifest.json"}, "inventory")
        for info in infos:
            k = info.filename
            check(
                ASSET.fullmatch(k)
                and not stat.S_ISLNK(info.external_attr >> 16)
                and info.file_size <= 512 << 20,
                k,
            )
            dst = root / k
            dst.parent.mkdir(exist_ok=True, parents=True)
            with z.open(info) as inp, dst.open("xb") as out:
                digest = hashlib.sha256()
                while block := inp.read(1024**2):
                    digest.update(block)
                    out.write(block)
                if k != "manifest.json":
                    check(digest.hexdigest() == book.files[k], k)
        validate(root, book)
        return book


def install(settings, fp, accept=None):
    area = settings.asset_dir / "adventures"
    area.mkdir(exist_ok=True, parents=True)
    incoming = settings.asset_dir / ".tmp"
    incoming.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=incoming) as stage:
        path = Path(stage) / "upload"
        with path.open("wb") as out:
            while chunk := fp.read(1 << 20):
                if out.tell() + len(chunk) > MAX_ARCHIVE:
                    raise api_error(413, "pack_size", "Твърде голям архив.")
                out.write(chunk)
        tmp = Path(stage) / "release"
        tmp.mkdir()
        book = unpack(path, tmp)
        digest = hashlib.sha256((tmp / "manifest.json").read_bytes()).hexdigest()
        if accept:
            accept(book, digest)
        try:
            os.rename(tmp, area / digest)
        except OSError:
            if not (area / digest / "manifest.json").exists():
                raise
        return book, digest


@lru_cache(maxsize=32)
def manifest(base, digest):
    return Manifest.model_validate_json(
        (base / "adventures" / digest / "manifest.json").read_bytes()
    )


def root(db, digest):
    return db.info["settings"].asset_dir / "adventures" / digest


def release(db, digest):
    if not db.get(AdventureRelease, digest):
        raise api_error(404, "pack_missing", "Липсва пакетът за това приключение.")
    return manifest(db.info["settings"].asset_dir, digest)


def terrain_ref(digest, key):
    return f"pack-{digest}-{key}"


def board_kind(db, m, asset):
    if not m.terrain_ref:
        return terrain.terrain_id(asset.checksum if asset else "", m.width, m.height)
    kind = m.terrain_ref
    if kind not in terrain.LAYOUTS:
        _, digest, key = kind.split("-", 2)
        b = release(db, digest).boards[key]
        register(root(db, digest), kind, b)
    return kind


def check_piece(db, campaign, model):
    if model and model.startswith("piece-"):
        state = binding(campaign)
        if state:
            book = release(db, state["digest"])
            if any(model_id(book, k) == model for k in book.pieces):
                return
        raise api_error(
            422, "missing_piece", "Избери фигурка от приключението на тази маса."
        )


def model_id(book, name):
    return "piece-" + book.files[book.pieces[name].model]


def register(base, kind, b):
    if kind in terrain.LAYOUTS:
        return
    data = load_json((base / b.layout).read_bytes())
    cells = data["cells"]
    terrain.SUPPORTS[kind] = {(c["on"], c["x"], c["y"]): i for i, c in enumerate(cells)}
    single = {(c["x"], c["y"]): i for i, c in enumerate(cells)}
    if len(single) == len(cells):
        terrain.OUTDOOR_CELLS[kind] = single
    terrain.LAYOUTS[kind] = {**data, "id": kind}


def binding(campaign):
    return json.loads(campaign.adventure_json or "{}")


def package_board(db, kind):
    _, digest, key = kind.split("-", 2)
    book = release(db, digest)
    return book, book.boards[key]


def support(db, board, x, y, previous=None):
    if not board.terrain_ref:
        return None
    return terrain.plan_support(board_kind(db, board, None), x, y, previous)


def seed(db, scene, kind, now):
    from uuid import NAMESPACE_URL, uuid4, uuid5

    from backend.app.db.models import SceneMapToken

    book, b = package_board(db, kind)
    layout = terrain.LAYOUTS[kind]
    unit = layout["grid"]["pxPerCell"]
    for i, p in enumerate(b.cast):
        # A boxed prop belongs to the campaign and can already be in use elsewhere.
        token_id = (
            str(uuid5(NAMESPACE_URL, f"case:{scene.campaign_id}:{kind}:{i}"))
            if p.stored
            else str(uuid4())
        )
        if p.stored and db.get(SceneMapToken, token_id):
            continue
        x, y = terrain.pixels(p.cell, kind)
        db.add(
            SceneMapToken(
                id=token_id,
                campaign_id=scene.campaign_id,
                scene_id=scene.scene_id,
                scene_map_id=scene.id,
                name=p.name,
                cast_key=p.actor,
                miniature=model_id(book, p.miniature),
                color=p.color,
                width=unit * p.size,
                height=unit * p.size,
                x=x,
                y=y,
                surface=layout["cells"][p.cell]["on"],
                rotation=p.rotation % 360,
                z_index=i,
                visibility="gm_only" if p.hidden else "player_visible",
                label_visibility="gm_only",
                boxed_unit=unit if p.stored else None,
                created_at=now,
                updated_at=now,
            )
        )
    db.flush()


def decor(book, b, state):
    return [
        book.files[choices[state["tracks"][k]]]
        for k, choices in b.variants.items()
        if state["tracks"][k] in choices
    ]
