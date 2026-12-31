"""A small set of cuts, fibres and pigments. The same recipe works on every table."""

import json
import re
from typing import Annotated, Literal, get_args
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from backend.app.db.models import CharacterFigure, Entity, SceneMapToken
from backend.app.time import utc_now

Pigment = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$", max_length=7)]


class Design(BaseModel):
    # This is the entire public render contract. Never add portrait references,
    # identity, sheet excerpts or free-form strings to the projected piece.
    model_config = ConfigDict(extra="forbid")
    frame: Literal["regular", "small", "tall", "stout"] = "regular"
    head: Literal[
        "plain",
        "elf",
        "horns",
        "tusks",
        "cat",
        "rabbit",
        "wolf",
        "dragon",
        "bird",
        "frog",
        "antlers",
        "mouse",
    ] = "plain"
    hair: Literal["bare", "crop", "bob", "mane", "braid", "braids", "bun", "crest"] = (
        "crop"
    )
    hat: Literal["none", "hood", "brim", "point", "helm", "turban", "crown"] = "none"
    coat: Literal["tunic", "robe", "cloak", "armor", "jacket"] = "tunic"
    detail: Literal[
        "none",
        "beard",
        "scarf",
        "patch",
        "flower",
        "plume",
        "glasses",
        "mask",
        "pendant",
    ] = "none"
    hand: Literal[
        "none",
        "bow",
        "staff",
        "sword",
        "axe",
        "hammer",
        "spear",
        "daggers",
        "wand",
        "lute",
        "book",
        "lantern",
        "shield",
    ] = "none"
    back: Literal["none", "pack", "wings", "tail", "quiver", "shield", "cape"] = "none"
    cloth: Pigment = "#366764"
    accent: Pigment = "#d49a46"
    timber: Pigment = "#c8915c"
    hair_color: Pigment = "#593520"


def prompt():
    cuts = "\n".join(
        f"{key}: {'|'.join(get_args(field.annotation)) or '#RRGGBB'}"
        for key, field in Design.model_fields.items()
    )
    return (
        """Return a nested "figure" object for a tiny handmade tabletop carving.
Use the actual character portrait on the sheet or attached separately and the written
appearance. Ignore decorative art and unrelated people. Describe the visible distinguishing
features briefly in Bulgarian in the appearance field. For the carving prefer the portrait's
silhouette, hair, headwear, cloak, colours and one recognisable prop. Keep the face blank,
one strong shape and one or two small details. A hood covers hair, a beard needs space.
Use timber for the face tint. Use actual six-digit hex colours. When visual evidence is
missing, use species, class and gear to make modest artistic choices for the carving only.
Use exactly one value for each of the following keys inside figure:
"""
        + cuts
    )


def propose(fields, raw):
    """Tolerate incomplete art direction without losing a usable sheet."""
    fallback = {}
    description = " ".join(
        str(fields.get(k, ""))
        for k in ("appearance", "species", "classes", "equipment", "attacks")
    ).lower()
    for key, pairs in {
        "head": [
            ("horns", "tiefling|тифлинг|рога"),
            ("dragon", "dragonborn|драконород"),
            ("elf", "elf|елф"),
            ("tusks", r"\borc\b|орк\b"),
            ("cat", "tabaxi|табакси"),
            ("rabbit", "harengon|rabbit|харенгон|заек|заеш"),
            ("bird", "kenku|aarakocra|кенку"),
        ],
        "frame": [
            ("small", "gnome|halfling|гном|полуръст"),
            ("stout", "dwarf|джудже"),
            ("tall", "goliath|голият"),
        ],
        "hand": [
            ("lute", r"\blute\b|лютня"),
            ("bow", "longbow|shortbow|ranger|рейнджър|лък"),
            ("lute", "bard|бард"),
            ("axe", "axe|брадва"),
            ("staff", "wizard|druid|sorcerer|жезъл|друид|магьосник"),
            ("sword", "fighter|paladin|паладин|меч"),
            ("daggers", "rogue|кинжал"),
            ("hammer", "hammer|чук"),
        ],
        "coat": [
            ("robe", "robe|wizard|мантия"),
            ("cloak", "cloak|наметало"),
            ("armor", "armor|броня"),
        ],
        "hat": [("hood", "hood|качулка"), ("helm", "helmet|шлем")],
        "hair": [("braid", "braid|плитка")],
        "detail": [
            ("patch", "eye ?patch|превръзка на окото"),
            ("beard", "beard|брада"),
        ],
    }.items():
        for option, pattern in pairs:
            if re.search(pattern, description):
                fallback[key] = option
                break
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = None
    if isinstance(raw, dict):
        for key, field in Design.model_fields.items():
            value = raw.get(key)
            if not isinstance(value, str):
                continue
            value = value.strip().lower()
            if value in get_args(field.annotation):
                fallback[key] = value
            elif field.annotation is str and re.fullmatch("#?[0-9a-f]{6}", value):
                fallback[key] = "#" + value.lstrip("#")
    return Design.model_validate(fallback)


def lookup(db, entity_id):
    return db.scalar(
        select(CharacterFigure).where(CharacterFigure.entity_id == entity_id)
    )


def state(db, entity):
    figure = lookup(db, entity.id)
    if not figure:
        return None, None
    token = db.get(SceneMapToken, figure.id)
    placed = token is not None and token.boxed_unit is None
    return json.loads(figure.design_json), "board" if placed else "case"


def save(db, entity, design):
    if design is None:
        return None
    row = lookup(db, entity.id)
    encoded = design.model_dump_json()
    if row and row.design_json == encoded:
        return None
    now = utc_now().isoformat(timespec="microseconds").replace("+00:00", "Z")
    if row is None:
        row = CharacterFigure(id=str(uuid4()), entity_id=entity.id, created_at=now)
        db.add(row)
    row.updated_at = now
    row.design_json = encoded
    token = db.get(SceneMapToken, row.id)
    if token:
        token.updated_at = now
        token.miniature = "hero"
    db.flush()
    return token


def carving(db, token, *, include_alternate=False):
    if token.miniature != "hero" and not (include_alternate and token.entity_id):
        return None
    figure = db.get(CharacterFigure, token.id)
    return Design.model_validate_json(figure.design_json) if figure else None


def unplaced(db, campaign_id, token_id=None):
    """Before its first placement a PC doesn't need a fictitious map or scene."""
    q = (
        select(CharacterFigure, Entity.name)
        .join(Entity, Entity.id == CharacterFigure.entity_id)
        .outerjoin(SceneMapToken, SceneMapToken.id == CharacterFigure.id)
        .where(
            Entity.kind == "pc",
            Entity.campaign_id == campaign_id,
            SceneMapToken.id.is_(None),
        )
    )
    if token_id:
        q = q.where(CharacterFigure.id == token_id)
    for row, name in db.execute(q.order_by(CharacterFigure.created_at.desc())):
        design = Design.model_validate_json(row.design_json)
        yield SceneMapToken(
            id=row.id,
            campaign_id=campaign_id,
            entity_id=row.entity_id,
            name=name,
            miniature="hero",
            boxed_unit=100,
            x=0,
            y=0,
            width=88,
            height=88,
            rotation=0,
            z_index=0,
            shape="circle",
            color=design.cloth,
            border_color=design.accent,
            visibility="player_visible",
            label_visibility="gm_only",
            opacity=1,
            status_json="[]",
            senses_json="{}",
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
