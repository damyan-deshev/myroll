"""Private, reviewed player sheets. Field absence and an explicit zero differ."""

import hashlib
import json
import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from backend.app import character_figures
from backend.app.db.models import CustomFieldDefinition, CustomFieldValue, Entity

Distance = Annotated[float, Field(ge=0, le=5000, allow_inf_nan=False, strict=True)]


class CharacterSheet(BaseModel):
    # Text fields preserve multiple classes, modifiers, expressions and units.
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, coerce_numbers_to_str=True
    )
    name: str | None = Field(default=None, min_length=1, max_length=160)
    appearance: str | None = None
    species: str | None = None
    classes: str | None = None
    level: str | None = None
    background: str | None = None
    alignment: str | None = None
    xp: str | None = None
    ac: str | None = None
    hp: str | None = None
    hp_max: str | None = None
    hp_temp: str | None = None
    hit_dice: str | None = None
    initiative: str | None = None
    proficiency: str | None = None
    speed: str | None = None
    passive: str | None = None
    strength: str | None = None
    dexterity: str | None = None
    constitution: str | None = None
    intelligence: str | None = None
    wisdom: str | None = None
    charisma: str | None = None
    dark: Distance | None = None
    true_sight: Distance | None = None
    devil: Distance | None = None
    blindsight: Distance | None = None
    blind: bool | None = Field(default=None, strict=True)
    other_senses: str | None = None
    saves: str | None = None
    skills: str | None = None
    proficiencies: str | None = None
    languages: str | None = None
    attacks: str | None = None
    features: str | None = None
    spellcasting: str | None = None
    spells: str | None = None
    equipment: str | None = None
    currency: str | None = None
    notes: str | None = None


class Reviewed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sheet: CharacterSheet
    figure: character_figures.Design | None = None
    version: str | None = None


def view(entity: Entity, db):
    figure, location = character_figures.state(db, entity)
    values = json.loads(entity.sheet_json)
    sheet = {"name": entity.name, **values}
    version = hashlib.sha256(
        json.dumps(
            [entity.id, entity.kind, sheet, figure, location], sort_keys=True
        ).encode()
    ).hexdigest()
    return {
        "sheet": sheet,
        "version": version,
        "has_sheet": bool(values),
        "figure": figure,
        "figure_location": location,
    }


def store(entity: Entity, sheet: CharacterSheet):
    entity.name = sheet.name or entity.name
    entity.sheet_json = json.dumps(
        sheet.model_dump(exclude_none=True, exclude={"name"}), ensure_ascii=False
    )


# Character sheets predate the dedicated form. Honour range fields as well
# as a labelled Senses row, without scanning a character's story or spells.
SENSE_NAMES = {
    "dark": r"dark\s*vision|тъмнозрение|(?:зрение|вижда(?:не)?) в (?:тъмното|мрака)",
    "blindsight": r"blind\s*sight|сляпо зрение|слепозрение",
    "true_sight": r"true\s*sight|истинско зрение",
    "devil": r"devil(?:['’]?s)? sight|дяволски (?:взор|поглед)|дяволско зрение",
}
SENSE_KEYS = (*SENSE_NAMES, "blind")
_ROW = r"(?:senses?|vision|сетива|зрение)"
_UNIT = r"ft\.?|feet|foot|['′]|фут(?:а|ове)?|m(?:et(?:er|re)s?)?\.?|м(?:етра)?\.?"
_RANGE = re.compile(
    r"(?:до |up to )?(\d+(?:[.,]\d+)?)\s*(" + _UNIT + r")?(?![\w])", re.IGNORECASE
)


def _distance(text):
    m = _RANGE.match(text)
    if not m:
        return None
    n = float(m[1].replace(",", "."))
    if m[2] and m[2].lower()[0] in "mм":
        n = round(n * 5 / 1.5, 2)
    return n if 0 <= n <= 5000 else None


def _ranges(text):
    result = {}
    for key, name in SENSE_NAMES.items():
        match = re.search(r"\b(?:" + name + r")\b[\s:·–-]*", text, re.IGNORECASE)
        if match:
            distance = _distance(text[match.end() :])
            if distance is not None:
                result[key] = distance
    if "blindsight" in result and re.search(
        r"blind beyond|сляп[ао]? (?:извън|отвъд)", text, re.IGNORECASE
    ):
        result["blind"] = True
    return result


def _custom(entity, fields, values):
    inherited = {}
    for line in entity.notes.splitlines():
        if re.match(r"\s*" + _ROW + r"\b", line, re.IGNORECASE):
            inherited.update(_ranges(line))
    direct = {}
    for field in fields:
        if "pc" not in json.loads(field.applies_to_json):
            continue
        raw = values.get(field.id, field.default_value_json)
        if not raw:
            continue
        v = json.loads(raw)
        if isinstance(v, dict):
            v = v.get("current")
        if isinstance(v, list):
            v = ", ".join(map(str, v))
        if v is None:
            continue
        for label in (field.key, field.label):
            label = " ".join(re.sub(r"[_()-]", " ", label).lower().split())
            if re.fullmatch(_ROW, label):
                inherited.update(_ranges(str(v)))
                break
            if label in ("blind", "blindness", "слепота", "сляп") and isinstance(
                v, bool
            ):
                direct["blind"] = v
                break
            for key, name in SENSE_NAMES.items():
                m = re.fullmatch(
                    r"(?:" + name + r")(?: (?:range|обхват))?(?: (" + _UNIT + r"))?",
                    label,
                )
                if m:
                    value = _distance(f"{v} {m[1] or ''}".strip())
                    if value is not None:
                        direct[key] = value
                    break
            else:
                continue
            break
    return inherited | direct


def vision_defaults(db, campaign_id, tokens):
    ids = {t.entity_id for t in tokens if t.entity_id}
    if not ids:
        return {}
    pcs = list(
        db.scalars(
            select(Entity).where(
                Entity.campaign_id == campaign_id,
                Entity.kind == "pc",
                Entity.id.in_(ids),
            )
        )
    )
    if not pcs:
        return {}
    fields = list(
        db.scalars(
            select(CustomFieldDefinition).where(
                CustomFieldDefinition.campaign_id == campaign_id
            )
        )
    )
    values = {}
    if fields:
        for v in db.scalars(
            select(CustomFieldValue).where(
                CustomFieldValue.campaign_id == campaign_id,
                CustomFieldValue.entity_id.in_([p.id for p in pcs]),
            )
        ):
            values.setdefault(v.entity_id, {})[v.field_definition_id] = v.value_json
    result = {}
    for pc in pcs:
        stored = json.loads(pc.sheet_json)
        result["entity:" + pc.id] = _custom(pc, fields, values.get(pc.id, {})) | {
            k: stored[k] for k in SENSE_KEYS if k in stored
        }
    return result
