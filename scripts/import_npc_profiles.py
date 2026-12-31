"""Install the GM's private NPC data into one local MyRoll campaign."""

import argparse
import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.app import npc_sheets, witchlight
from backend.app.settings import get_settings

Editions = dict[Literal["bg", "en"], dict[npc_sheets.KEYS, str]]


class Variant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    seed: Editions


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = ""
    source: Editions | None = None
    variants: dict[str, Variant] = Field(default_factory=dict)
    active: str = "campaign"


class Pack(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format_version: Literal[1] = Field(alias="schema")
    sources: dict[str, str] = Field(default_factory=dict)
    extras: dict[str, str] = Field(default_factory=dict)
    records: dict[str, Record]


def validate_seed(seed: Editions):
    if not seed:
        raise ValueError("Missing edition")
    for fields in seed.values():
        npc_sheets.ProfilePatch(version=0, overrides=fields)
        if not any(fields.values()):
            raise ValueError("Empty profile")


def merge(sheets: dict, pack: Pack) -> int:
    extras = dict(sheets.get("_extras", {}))
    for actor, sculpt in pack.extras.items():
        if (
            actor in witchlight.CHARACTERS
            or actor not in pack.records
            or not re.fullmatch(r"[\w][\w .·’'-]{0,89}", actor)
            or not re.fullmatch("[a-z0-9-]+", sculpt)
        ):
            raise ValueError(f"Invalid extra actor: {actor}")
        extras[actor] = sculpt
    if extras:
        sheets["_extras"] = extras
    changed = 0
    for actor, data in pack.records.items():
        if actor not in witchlight.CHARACTERS and actor not in extras:
            raise ValueError(f"Unknown actor: {actor}")
        if data.active != "campaign" and data.active not in data.variants:
            raise ValueError(f"Unknown active variant for {actor}")
        old = sheets.get(actor, {})
        item = {**old, "active": old.get("active", "campaign") if old else data.active}
        if data.source is not None:
            validate_seed(data.source)
            item["source"] = data.source
        if data.reference:
            item["reference"] = data.reference
        variants = dict(old.get("variants", {}))
        for key, entry in data.variants.items():
            validate_seed(entry.seed)
            if not re.fullmatch("[a-z][a-z0-9-]{0,79}", key) or key == "campaign":
                raise ValueError(f"Invalid variant: {key}")
            previous = variants.get(key)
            if previous:
                if not previous.get("imported") or previous["seed"] != entry.seed:
                    raise ValueError(f"Give the revision a new ID: {actor} / {key}")
                continue
            title = " ".join(entry.title.split())
            if not title or title.casefold() in {
                "кампания",
                "по книгата",
                *(v["title"].casefold() for v in variants.values()),
            }:
                raise ValueError(f"Invalid title: {actor} / {title}")
            variants[key] = {"title": title, "seed": entry.seed, "imported": True}
        if variants:
            item["variants"] = variants
        if old != item:
            changed += 1
            sheets[actor] = {**item, "version": old.get("version", 0) + 1}
    return changed


def install(path: Path, campaign_id: str, pack: Pack):
    with sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT npc_profiles_json FROM campaigns WHERE id=?", (campaign_id,)
        ).fetchone()
        if not row:
            raise ValueError("Unknown campaign")
        sheets = json.loads(row[0])
        count = merge(sheets, pack)
        if count or sheets != json.loads(row[0]):
            db.execute(
                "UPDATE campaigns SET npc_profiles_json=?, updated_at=? WHERE id=?",
                (
                    json.dumps(sheets, ensure_ascii=False),
                    datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                    campaign_id,
                ),
            )
        return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=UUID, required=True)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    print(
        "Updated profiles:",
        install(
            get_settings().db_path,
            str(args.campaign),
            Pack.model_validate_json(args.file.read_bytes()),
        ),
    )
