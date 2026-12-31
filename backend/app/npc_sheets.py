"""Read the GM's own paired editions. The campaign stores only field overrides."""

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app import witchlight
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
    overrides: dict[KEYS, str]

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


def profile(db: Session, campaign: Campaign, key: str, lang: str):
    saved = json.loads(campaign.npc_profiles_json).get(key, {})
    base = {}
    index = SOURCES.get(key)
    section = None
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
    return {
        "base": base,
        "section": section,
        "overrides": saved.get("overrides", {}),
        "version": saved.get("version", 0),
    }
