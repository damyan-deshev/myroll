"""Private adventure library and projection-only resources for the shared screen."""

import json
import struct
import zipfile
from uuid import UUID

from fastapi import APIRouter, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import Field
from sqlalchemy import select, text

from backend.app import adventure_pack as pack
from backend.app import terrain
from backend.app.adventure_import import (
    AdventureImportError,
    decode_adventure_bytes,
    parse_adventure_markdown,
)
from backend.app.api import routes as r
from backend.app.api.errors import api_error
from backend.app.api.routes import DbSession
from backend.app.asset_store import store_image_path
from backend.app.db.models import (
    AdventureRelease,
    AdventureSource,
    AdventureSourceSection,
    Campaign,
    CampaignMap,
    Note,
    Scene,
    SceneMap,
    SceneMapToken,
    Session,
)

router = APIRouter()


def summary(row):
    return {
        "digest": row.digest,
        "title": row.title,
        "code": row.code,
        "revision": row.revision,
    }


@router.get("/api/adventures")
def library(request: Request, db: DbSession, campaign_id: UUID | None = None):
    r._require_gm_request(request)
    c = r._require_campaign(db, campaign_id) if campaign_id else None
    prior = existing_cast_and_maps(db, c) if c and not c.adventure_json else None
    entries = []
    for row in db.scalars(
        select(AdventureRelease)
        .where(AdventureRelease.listed)
        .order_by(AdventureRelease.title)
    ):
        book = pack.release(db, row.digest)
        entries.append(
            {
                **summary(row),
                "boards": len(book.boards),
                "places": len(book.places),
                "canAttach": prior is not None and compatible(prior, book),
                "current": bool(c and pack.binding(c).get("digest") == row.digest),
            }
        )
    return entries


@router.get("/api/adventures/{digest}/cover")
def cover(digest: str, request: Request, db: DbSession):
    r._require_gm_request(request)
    book = pack.release(db, digest)
    first = book.boards[book.places[book.start].board]
    return FileResponse(
        pack.root(db, digest) / first.plan,
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.post("/api/adventures")
def install(request: Request, db: DbSession, file: UploadFile):
    r._require_gm_request(request)

    def commit(book, digest):
        nonlocal row
        db.execute(text("BEGIN IMMEDIATE"))
        row = db.scalar(
            select(AdventureRelease).where(
                AdventureRelease.code == book.id,
                AdventureRelease.revision == book.revision,
            )
        )
        if row and row.digest != digest:
            raise api_error(
                409, "pack_revision", "Версията е заета. Увеличи номера на изданието."
            )
        if not row:
            row = AdventureRelease(
                digest=digest, title=book.title, code=book.id, revision=book.revision
            )
            db.add(row)
        row.listed = True
        db.flush()

    row = None
    with db.begin():
        try:
            pack.install(request.app.state.settings, file.file, commit)
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            IndexError,
            struct.error,
            RecursionError,
            RuntimeError,
            zipfile.BadZipFile,
            OverflowError,
            AdventureImportError,
            OSError,
        ) as exc:
            raise api_error(
                422,
                "invalid_pack",
                "Неуспешна проверка на пакета. Провери архива, връзките и ресурсите.",
            ) from exc
    return summary(row)


@router.delete("/api/adventures/{digest}")
def remove(digest: str, request: Request, db: DbSession):
    r._require_gm_request(request)
    with db.begin():
        row = db.get(AdventureRelease, digest)
        if row:
            row.listed = False
    return {"removed": True}


class Bind(pack.Data):
    campaign_id: UUID | None = None
    request_id: UUID
    name: str = Field(default="", max_length=140)


def bind_books(db, base, campaign, book, now):
    sources = {}
    existing = db.scalars(
        select(AdventureSource).where(AdventureSource.campaign_id == campaign.id)
    ).all()
    for lang, b in book.books.items():
        key = r._new_id()
        doc = parse_adventure_markdown(
            decode_adventure_bytes((base / b.file).read_bytes()), source_id=key
        )
        source = next(
            (
                x
                for x in existing
                if x.source_hash == doc.source_hash
                and x.lifecycle_status != "quarantined"
            ),
            None,
        )
        if not source:
            source, _ = r._materialize_source(
                db, campaign.id, key, b.title, b.file, doc, now
            )
        sources[lang] = {
            "id": source.id,
            "revision": source.import_revision,
            "title": source.title,
            "sections": b.sections,
        }
    return sources


def bind_boards(db, base, campaign, book, digest):
    existing = list(
        db.scalars(select(CampaignMap).where(CampaignMap.campaign_id == campaign.id))
    )
    maps = {}
    for key, b in book.boards.items():
        kind = pack.terrain_ref(digest, key)
        pack.register(base, kind, b)
        grid = terrain.LAYOUTS[kind]["grid"]
        # Only adopt exact legacy artwork with matching authored identity, never an arbitrary upload.
        found = [
            m
            for m in existing
            if b.legacy
            and not m.terrain_ref
            and db.get(r.Asset, m.asset_id).checksum == book.files[b.plan]
            and r._map_out(db, m).terrain == b.legacy
            and b.legacy in terrain.DOWNFALL
        ]
        if len(found) == 1:
            m = found[0]
            for link in db.scalars(select(SceneMap).where(SceneMap.map_id == m.id)):
                memory = json.loads(link.explored_json)
                for k, encoded in list(memory.items()):
                    parts = json.loads(k)
                    if parts[0] == b.legacy:
                        memory[json.dumps([kind, *parts[1:]], sort_keys=True)] = encoded
                link.explored_json = json.dumps(memory)
            previously_placed = db.scalars(
                select(SceneMapToken)
                .join(SceneMap, SceneMap.id == SceneMapToken.scene_map_id)
                .where(SceneMap.map_id == m.id)
            )
            for piece in previously_placed:
                if piece.miniature in book.pieces:
                    piece.miniature = pack.model_id(book, piece.miniature)
        else:
            stored = store_image_path(db.info["settings"], base / b.plan)
            asset = r._create_asset_record(
                db,
                campaign.id,
                kind="map_image",
                visibility="public_displayable",
                name=b.title,
                tags=["adventure", book.id],
                stored=stored,
            )
            db.flush()
            m, _ = r._create_campaign_map_for_asset(
                db,
                campaign.id,
                asset,
                name=b.title,
                grid_enabled=True,
                grid_size_px=grid["pxPerCell"],
            )
        m.terrain_ref = kind
        maps[key] = m.id
    db.flush()
    return maps


def existing_cast_and_maps(db, c):
    saved = json.loads(c.npc_profiles_json)
    old = set(saved) - {"_extras"} | set(json.loads(c.npc_names_json))
    for model in (SceneMapToken, r.Combatant):
        old.update(
            db.scalars(
                select(model.cast_key).where(
                    model.campaign_id == c.id, model.cast_key.is_not(None)
                )
            )
        )
    previous = {
        r._map_out(db, m).terrain
        for m in db.scalars(select(CampaignMap).where(CampaignMap.campaign_id == c.id))
    }
    return old - set(saved.get("_extras", {})), previous & set(terrain.DOWNFALL)


def compatible(prior, book):
    actors, boards = prior
    legacy = {b.legacy for b in book.boards.values() if b.legacy}
    return actors <= book.actors.keys() and boards <= legacy


def seed_profiles(campaign, book):
    saved = json.loads(campaign.npc_profiles_json or "{}")
    actors = {}
    for key, a in book.actors.items():
        actors[key] = {
            "label": a.label,
            "en": a.en,
            "sculpt": pack.model_id(book, a.sculpt),
            "also": a.also,
            "places": a.places,
            "section": a.section,
        }
        slot = saved.setdefault(key, {})
        slot.setdefault("version", 0)
        if a.profile.get("source"):
            slot.setdefault("source", a.profile["source"])
        slot.setdefault("reference", a.profile.get("reference", ""))
        slot.setdefault("active", a.profile.get("active", "campaign"))
        for k, v in a.profile.get("variants", {}).items():
            slot.setdefault("variants", {}).setdefault(
                k, {"title": v["title"], "seed": v["seed"], "imported": True}
            )
    for key, sculpt in saved.get("_extras", {}).items():
        actors.setdefault(
            key,
            {
                "label": key,
                "en": key,
                "sculpt": pack.model_id(book, sculpt)
                if sculpt in book.pieces
                else sculpt,
                "also": [],
                "places": [],
            },
        )
    campaign.npc_profiles_json = json.dumps(saved, ensure_ascii=False)
    return actors


@router.post("/api/adventures/{digest}/bind")
def bind(digest: str, body: Bind, request: Request, db: DbSession):
    r._require_gm_request(request)
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        registry = db.get(AdventureRelease, digest)
        if not registry or not registry.listed:
            raise api_error(404, "pack_missing", "Липсва пакетът.")
        book = pack.release(db, digest)
        base = pack.root(db, digest)
        now = r.utc_now_z()
        cid = str(body.campaign_id or body.request_id)
        c = db.get(Campaign, cid)
        if c and c.adventure_json:
            bound = pack.binding(c)
            if bound["digest"] != digest:
                raise api_error(
                    409,
                    "pack_pinned",
                    "Тази кампания вече има приключение. Избери нова маса.",
                )
            return bound["selection"]
        if body.campaign_id:
            c = r._require_campaign(db, body.campaign_id)
            if not compatible(existing_cast_and_maps(db, c), book):
                raise api_error(
                    409,
                    "pack_conflict",
                    "Масата вече има герои или карти от друго приключение. Избери нова маса.",
                )
        elif c:
            raise api_error(
                409, "duplicate_request", "Идентификаторът вече се използва."
            )
        else:
            c = Campaign(
                id=cid,
                name=body.name.strip() or book.title,
                created_at=now,
                updated_at=now,
            )
            db.add(c)
            db.flush()
        books = bind_books(db, base, c, book, now)
        maps = bind_boards(db, base, c, book, digest)
        actors = seed_profiles(c, book)
        scene = db.scalar(
            select(Scene)
            .where(Scene.campaign_id == cid)
            .order_by(Scene.updated_at.desc())
        )
        if not scene:
            session = Session(
                id=r._new_id(),
                campaign_id=cid,
                title=book.title,
                created_at=now,
                updated_at=now,
            )
            db.add(session)
            db.flush()
            scene = Scene(
                id=r._new_id(),
                campaign_id=cid,
                session_id=session.id,
                title=book.title,
                created_at=now,
                updated_at=now,
            )
            db.add(scene)
            db.flush()
        selection = {
            "campaignId": cid,
            "sessionId": scene.session_id,
            "sceneId": scene.id,
        }
        journal = ""
        if book.journal:
            ref = books.get("bg") or next(v for k, v in books.items() if k != "guide")
            journal = (
                db.scalar(
                    select(AdventureSourceSection.body).where(
                        AdventureSourceSection.source_id == ref["id"],
                        AdventureSourceSection.import_revision == ref["revision"],
                        AdventureSourceSection.order_index
                        == ref["sections"].index(book.journal),
                    )
                )
                or ""
            )
        if book.legacyJournal and body.campaign_id:
            notes = db.scalars(
                select(Note)
                .where(Note.campaign_id == cid, Note.recall_status == "private_prep")
                .order_by(Note.updated_at.desc())
            )
            journal = next(
                (
                    n.private_body
                    for n in notes
                    if book.legacyJournal in json.loads(n.tags_json)
                ),
                journal,
            )
        c.adventure_json = json.dumps(
            {
                "digest": digest,
                "books": books,
                "maps": maps,
                "actors": actors,
                "selection": selection,
                "tracks": {k: t.initial for k, t in book.tracks.items()},
                "journal": journal,
                "version": 0,
                "legacyClock": book.legacyClock if body.campaign_id else None,
            },
            ensure_ascii=False,
        )
        active = db.scalar(
            select(SceneMap).where(SceneMap.scene_id == scene.id, SceneMap.is_active)
        )
        start = book.places[book.start]
        if not active and not db.scalar(
            select(SceneMap.id).where(SceneMap.scene_id == scene.id)
        ):
            link = SceneMap(
                id=r._new_id(),
                scene_id=scene.id,
                campaign_id=cid,
                map_id=maps[start.board],
                view_3d=True,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            db.add(link)
            db.flush()
            pack.seed(db, link, pack.terrain_ref(digest, start.board), now)
    return selection


def describe(db, c):
    state = pack.binding(c)
    if not state:
        return None
    book = pack.release(db, state["digest"])
    return {
        **state,
        "title": book.title,
        "start": book.start,
        "places": book.places,
        "counters": book.tracks,
        "boards": {
            k: {
                "title": b.title,
                "en": b.en,
                "passages": b.passages,
                "start": b.start,
                "decor": pack.decor(book, b, state),
            }
            for k, b in book.boards.items()
        },
        "tables": book.tables,
        "cards": book.cards,
        "journalSection": book.journal,
    }


@router.get("/api/campaigns/{campaign_id}/adventure")
def current(campaign_id: UUID, request: Request, db: DbSession):
    r._require_gm_request(request)
    return describe(db, r._require_campaign(db, campaign_id))


class Progress(pack.Data):
    version: int
    journal: str | None = Field(default=None, max_length=500000)
    tracks: dict[str, int] = Field(default_factory=dict)


@router.patch("/api/campaigns/{campaign_id}/adventure")
def update(campaign_id: UUID, body: Progress, request: Request, db: DbSession):
    r._require_gm_request(request)
    with db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        c = r._require_campaign(db, campaign_id)
        state = pack.binding(c)
        if not state or body.version != state["version"]:
            raise api_error(409, "stale", "Друга промяна е записана. Презареди.")
        book = pack.release(db, state["digest"])
        if body.journal is not None:
            state["journal"] = body.journal
        for key, n in body.tracks.items():
            track = book.tracks.get(key)
            if not track or not track.low <= n <= track.high:
                raise api_error(422, "counter", "Невалидна стойност.")
            state["tracks"][key] = n
        state["version"] += 1
        c.adventure_json = json.dumps(state, ensure_ascii=False)
        return describe(db, c)


def public(db):
    display = db.get(r.PlayerDisplayRuntime, r.PLAYER_DISPLAY_ID)
    return json.loads(display.payload_json) if display and display.mode == "map" else {}


def deny():
    raise api_error(404, "resource", "Ресурсът не е показан.")


def view(db, kind, request, audience):
    if audience:
        if public(db).get("terrain") != kind:
            deny()
    else:
        r._require_gm_request(request)
    m = pack.BOARD.fullmatch(kind)
    if not m:
        deny()
    digest, key = m.groups()
    book = pack.release(db, digest)
    if key not in book.boards:
        deny()
    b = book.boards[key]
    base = pack.root(db, digest)
    pack.register(base, kind, b)
    return base, b


@router.get("/api/boards/{kind}")
def layout(kind: str, request: Request, db: DbSession, audience: bool = False):
    _, b = view(db, kind, request, audience)
    layout = terrain.LAYOUTS[kind]
    cells = [{k: c[k] for k in ("x", "y", "z", "on", "level")} for c in layout["cells"]]
    labels = {} if audience else layout.get("labels", {})
    g = layout["grid"]
    return {
        "id": kind,
        "angle": 0,
        "grid": {k: g[k] for k in ("cols", "rows", "feetPerCell", "pxPerCell")},
        "cells": cells,
        "positions": {},
        "labels": labels,
        "surfaces": [],
        "rope": [],
        "placement": "lift",
        "single": kind in terrain.OUTDOOR_CELLS,
        "pack": {
            "effects": b.effects,
            "maxZoom": b.maxZoom,
            "start": b.start,
            "audience": audience,
        },
        "realm": {"points": b.shots},
    }


@router.get("/api/boards/{kind}/model")
def model(kind: str, request: Request, db: DbSession, audience: bool = False):
    base, b = view(db, kind, request, audience)
    return FileResponse(
        base / b.model,
        media_type="model/gltf-binary",
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/api/figures/{piece}/{part}")
def piece_resource(
    piece: str, part: str, request: Request, db: DbSession, audience: bool = False
):
    if audience:
        if part != "model" or not any(
            p.get("miniature") == piece for p in public(db).get("tokens", [])
        ):
            deny()
    else:
        r._require_gm_request(request)
    for digest in db.scalars(select(AdventureRelease.digest)):
        m = pack.release(db, digest)
        for key, p in m.pieces.items():
            if pack.model_id(m, key) != piece:
                continue
            if part == "model":
                return FileResponse(
                    pack.root(db, digest) / p.model,
                    media_type="model/gltf-binary",
                    headers={"Cache-Control": "private, no-store"},
                )
            if part == "portrait":
                return FileResponse(pack.root(db, digest) / p.portrait)
    deny()


@router.get("/api/boards/{kind}/decor/{sha}")
def decoration(
    kind: str, sha: str, request: Request, db: DbSession, audience: bool = False
):
    base, b = view(db, kind, request, audience)
    if audience and sha not in public(db).get("decor", []):
        deny()
    m, _ = pack.package_board(db, kind)
    for choices in b.variants.values():
        for path in choices.values():
            if m.files[path] == sha:
                return FileResponse(
                    base / path,
                    media_type="model/gltf-binary",
                    headers={"Cache-Control": "private, no-store"},
                )
    deny()
