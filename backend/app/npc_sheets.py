"""Read the GM’s paired editions and manage private campaign profiles."""

import json
import re
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.legacy_boards import witchlight, available
from backend.app.db.models import AdventureSource, AdventureSourceSection, Campaign

BOOK = "The Wild Beyond the Witchlight"
# Order in the digital edition, independently of page breaks and translated headings.
SOURCES = {
    "Mister Witch": 28,
    "Mister Light": 29,
    "Kettlesteam": 56,
    "Agdon Longscarf": 81,
    "Clapperclaw": 90,
    "Big Barkless": 99,
    "Star": 140,
    "Squirt": 140,
    "Pollenella": 181,
    "Amidor": 181,
    "Zybilna": 289,
    "Bavlorna Blightstraw": 305,
    "Endelyn Moongrave": 306,
    "Skabatha Nightshade": 307,
    "Kelek": 309,
    "Skylla · Charmay": 310,
    "Warduke": 311,
    "Zarak": 312,
    "Zargash": 313,
    "Elkhorn": 315,
    "Mercion": 316,
    "Molliver": 317,
    "Ringlerun": 318,
    "Strongheart": 319,
    "Gullop XIX": 325,
    "Morgort": 324,
    "Illig": 324,
    "Zarli": 322,
    "Oyla": 322,
    "Elidon": 161,
    # The text directs the GM to a common profile. Overrides stay per actor.
    "Candlefoot": 30,
    "Thaco": 30,
    "Northwind": 41,
    "Ajak": 322,
    "Golmo": 322,
    "Obud": 322,
    "Trinket": 328,
    "Bauble": 328,
    "Charm": 329,
    "Jebbek": 333,
    "Queen Argantle": 336,
    "Jagu": 336,
    "Pincushion": 337,
    "Break-a-leg": 337,
    "Bloody Toes": 339,
    "Jabberwock": 335,
    "Gleam": 340,
    "Glister": 340,
    **{
        key: 331
        for key, entry in witchlight.CHARACTERS.items()
        if entry["sculpt"] == "snail"
    },
}
SKILLS = ("str", "dex", "con", "int", "wis", "cha")
KEYS = Literal[
    "cr",
    "ac",
    "hp",
    "speed",
    "str",
    "dex",
    "con",
    "int",
    "wis",
    "cha",
    "proficiency",
    "defences",
    "traits",
    "actions",
    "spells",
    "extra",
]


class ProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    overrides: dict[KEYS, str] = Field(default_factory=dict)
    operation: Literal["save", "copy", "select", "rename", "delete"] = "save"
    target: str | None = None
    title: str = Field(default="", max_length=80)

    @model_validator(mode="after")
    def check_fields(self):
        for k, v in self.overrides.items():
            limit = {"hp": 10000, "ac": 100}.get(k)
            if len(v) > 24000 or (
                limit
                and v
                and (
                    not v.isascii() or not v.isdecimal() or len(v) > 5 or int(v) > limit
                )
            ):
                raise ValueError(f"Invalid value for {k}")
        return self


def extract(body: str, key: str):
    # English and Bulgarian stat blocks can be split by page markers.
    plain = re.sub(
        r"(?m)^\[PDF \d+[^\]]*\].*$", "", body.replace("*", "").replace("−", "-")
    )
    blocks = re.split(
        r"(?im)^(?:AC|Armor Class|Клас на бронята|Броня|Клас броня|КБ|Клас на защита)\s+(?=\d)",
        plain,
    )
    n = 2 if key in {"Squirt", "Amidor"} else 1
    if n >= len(blocks):
        return {}
    block = blocks[n].strip()
    # Inline blocks have no section boundary before the adventure resumes.
    stop = {
        "Mister Witch": ("Witchlight Watch", "Часовникът на Вещерската светлина"),
        "Mister Light": ("Mister Light’s Description", "Външност на мистър Лайт"),
        "Kettlesteam": ("Talking with Kettlesteam", "Разговор с Чайничето"),
        "Agdon Longscarf": ("The arrival of the Hour", "С идването на Ковена"),
        "Star": ("The Getaway Gang", "Бандата на бегълците"),
        "Squirt": ("Development", "Развитие"),
        "Elidon": ("Whether he stays with", "Независимо дали ще остане"),
        "Northwind": ("Dragonfly Riding", "Езда на водно конче"),
        "Amidor": ("Appendix D has additional", "В приложение D ще"),
    }.get(key, ())
    if stop:
        block = re.split("(?m)^(?:" + "|".join(map(re.escape, stop)) + ")", block)[0]

    def find(pattern):
        m = re.search(pattern, block, re.MULTILINE | re.IGNORECASE)
        return m[1].strip() if m else ""

    stats = {
        "ac": find(r"^(\d+)"),
        "hp": find(r"^(?:Hit Points|Точки живот|Жизнени точки|ТЖ)\s+(\d+)"),
        "cr": find(
            r"^(?:Challenge|Предизвикателство|Опасност|Степен на опасност|Степен на предизвикателство)\s+([0-9/]+)"
        ),
        "speed": find(r"^(?:Speed|Скорост)\s+([^\n]+)"),
        "proficiency": find(
            r"(?:Proficiency Bonus|Бонус за владеене|Бонус за майсторство)\s*([+-]?\d+)"
        ),
    }
    scores = list(re.finditer(r"\b(\d{1,2})\s*\([+–-]?\d+\)", block))
    if len(scores) >= 6:
        stats.update(zip(SKILLS, [m[1] for m in scores[:6]]))
        lines = block[scores[5].end() :].lstrip(" |\n").splitlines()
        capture = "defences"
        for line in lines:
            line = line.strip()
            if re.match(
                r"^(?:Challenge|Предизвикателство|Опасност|Степен на опасност|Степен на предизвикателство)\s",
                line,
                re.IGNORECASE,
            ):
                capture = "traits"
                continue
            if line.lower() in ("actions", "действия"):
                capture = "actions"
                continue
            if line.lower() in (
                "reactions",
                "реакции",
                "legendary actions",
                "легендарни действия",
                "bonus actions",
                "бонус действия",
                "допълнителни действия",
                "бонусни действия",
            ):
                capture = "extra"
            if re.match(
                r"^(?:(?:Innate )?Spellcasting|Заклинания|Заклинателство|Правене на заклинания|Изричане на заклинания|Магии)\b",
                line,
                re.IGNORECASE,
            ):
                capture = "spells"
            if capture == "spells" and line.startswith(
                (
                    "Twilight Sleep (",
                    "Здрачен сън (",
                    "Time Lapse (",
                    "Ускоряване на времето (",
                )
            ):
                capture = "actions"
            if line.isupper() and len(line) > 5:
                break
            stats[capture] = stats.get(capture, "") + "\n" + line
    return {k: v.strip() for k, v in stats.items() if v.strip()}


def extras(campaign: Campaign) -> dict[str, str]:
    return json.loads(campaign.npc_profiles_json).get("_extras", {})


def update(saved: dict, patch: ProfilePatch):
    # The original flat record remains the campaign slot, including existing edits.
    active = saved.get("active", "campaign")
    variants = saved.setdefault("variants", {})
    slot = saved if active == "campaign" else variants[active]
    op = patch.operation
    if op in ("copy", "rename"):
        title = " ".join(patch.title.split())
        other = [
            v["title"].casefold()
            for k, v in variants.items()
            if op == "copy" or k != active
        ]
        if not title or title.casefold() in (*other, "кампания", "по книгата"):
            raise ValueError("Избери различно име за версията.")
        if op == "copy":
            uid = str(uuid4())
            variants[uid] = {"title": title, "overrides": patch.overrides}
            if "seed" in slot:
                variants[uid]["seed"] = slot["seed"]
            saved["active"] = uid
        elif active == "campaign":
            raise ValueError("Дай име на ново копие.")
        else:
            slot["title"] = title
    elif op == "select":
        if patch.target != "campaign" and patch.target not in variants:
            raise ValueError("Няма такава версия.")
        saved["active"] = patch.target
    elif op == "delete":
        if active == "campaign" or slot.get("imported"):
            raise ValueError("Можеш да изтриваш свои копия.")
        del variants[active]
        saved["active"] = "campaign"
    else:
        slot["overrides"] = patch.overrides
    saved["version"] = patch.version + 1


def profile(db: Session, campaign: Campaign, key: str, lang: str):
    saved = json.loads(campaign.npc_profiles_json).get(key, {})
    base = {}
    index = None if campaign.adventure_json or not available else SOURCES.get(key)
    section = None
    if campaign.adventure_json:
        binding = json.loads(campaign.adventure_json)
        ref = binding["actors"].get(key, {}).get("section")
        books = binding["books"]
        edition_ref = books.get(lang) or books.get("bg") or books.get("en")
        if ref and edition_ref and ref in edition_ref["sections"]:
            section = db.scalar(select(AdventureSourceSection.id).where(
                AdventureSourceSection.source_id == edition_ref["id"],
                AdventureSourceSection.import_revision == edition_ref["revision"],
                AdventureSourceSection.order_index == edition_ref["sections"].index(ref),
                AdventureSourceSection.review_status != "quarantined",
            ))
    if index is not None:
        sheets = db.execute(
            select(AdventureSource.title, AdventureSourceSection)
            .join(
                AdventureSourceSection,
                AdventureSourceSection.source_id == AdventureSource.id,
            )
            .where(
                AdventureSource.campaign_id == campaign.id,
                AdventureSource.title.in_([BOOK, witchlight.BG[BOOK]]),
                AdventureSourceSection.import_revision
                == AdventureSource.import_revision,
                AdventureSource.lifecycle_status != "quarantined",
                AdventureSourceSection.review_status != "quarantined",
                AdventureSourceSection.order_index == index,
            )
        ).all()
        editions = dict(sheets)
        for title in [BOOK, witchlight.BG[BOOK]] if lang == "bg" else [BOOK]:
            source = editions.get(title)
            if not source:
                continue
            parsed = extract(source.body, key)
            if parsed:
                section = source.id
                base.update(parsed)

    def edition(src):
        return src.get(lang) or src.get("bg") or src.get("en") or {}

    if saved.get("source"):
        base = edition(saved["source"])
    variants = saved.get("variants", {})
    active = saved.get("active", "campaign")
    slot = saved if active == "campaign" else variants[active]
    return {
        "base": base,
        "defaults": edition(slot["seed"]) if slot.get("seed") else base,
        "active": active,
        "label": saved.get("reference", ""),
        "variants": [
            {"id": k, "title": v["title"], "imported": bool(v.get("imported"))}
            for k, v in variants.items()
        ],
        "section": section,
        "overrides": slot.get("overrides", {}),
        "version": saved.get("version", 0),
    }
