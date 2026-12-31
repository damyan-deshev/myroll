"""Event-driven sight. Nothing from a GM configuration is sent to the projector."""

import base64
import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from types import SimpleNamespace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app import character_sheets, terrain
from backend.app.api.errors import api_error
from backend.app.sight_geometry import (
    EPS,
    Grid,
    Point,
    Space,
    architecture,
    distance2,
    metadata,
    sphere,
)

# Ordered by what the observer can resolve. A silhouette never reveals an actor.
HIDDEN, MEMORY, OUTLINE, MONO, DIM, BRIGHT = range(6)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(Model):
    kind: Literal["light", "magic", "fog", "dark", "dim", "hide", "reveal"]
    radius: float = Field(default=15, gt=0, le=5000)
    fringe: float = Field(default=0, ge=0, le=5000)
    magical: bool = False
    blocks_light: bool = True
    blocks_sight: bool = True


class Zone(Source):
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    layer: int = Field(default=0, ge=0, le=7)


class Senses(Model):
    shares: bool = False
    blind: bool = False
    dark: float = Field(default=0, ge=0, le=5000)
    devil: float = Field(default=0, ge=0, le=5000)
    true_sight: float = Field(default=0, ge=0, le=5000)
    blindsight: float = Field(default=0, ge=0, le=5000)
    source: Source | None = None


class Panel(Model):
    key: str = Field(max_length=80, min_length=1)
    kind: Literal["wall", "door", "window"]
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    end_x: float = Field(ge=0)
    end_y: float = Field(ge=0)
    base: float = Field(default=0, ge=-100, le=5000)
    height: float = Field(default=200, gt=0, le=5000)

    @model_validator(mode="after")
    def length(self):
        if math.hypot(self.x - self.end_x, self.y - self.end_y) < 0.01:
            raise ValueError("Zero length wall")
        return self


class Settings(Model):
    mode: Literal["manual", "party", "single"] = "manual"
    focus: str = Field(default="", max_length=64)
    ambient: Literal["day", "dim", "dark"] = "day"
    feet: float = Field(default=5, ge=1, le=500)
    # Optional GM limit for weather or an uncharted board. 0 = open horizon.
    horizon: float = Field(default=0, ge=0, le=5000000)
    memory: bool = True
    tracing: bool = True
    removed: list[str] = Field(default_factory=list)
    converted: list[str] = Field(default_factory=list)
    open_veils: list[str] = Field(default_factory=list, max_length=512)
    opened: list[str] = Field(default_factory=list, max_length=512)
    walls: list[Panel] = Field(default_factory=list, max_length=400)
    zones: list[Zone] = Field(default_factory=list, max_length=100)


class Change(Model):
    version: str
    config: Settings
    actors: dict[str, Senses]
    clear_memory: bool = False
    inherit: dict[
        str, list[Literal["dark", "devil", "true_sight", "blindsight", "blind"]]
    ] = Field(default_factory=dict)


class Look(Model):
    token_id: str
    cell: int | None = Field(default=None, ge=0)
    x: float | None = Field(default=None, ge=0)
    y: float | None = Field(default=None, ge=0)


def eye(p, h):
    return Point(p.x, p.y, p.z + h, p.storey)


@dataclass
class FieldOfView:
    space: Space
    states: bytearray
    actors: dict[str, int]
    seen: bytearray
    veils: list[int]

    def wire(self):
        g = self.space.grid
        # 2 bytes/slot. Elevations in tenths of a cell, offset by 4 unit.
        # Missing slots have no surface. No secret/source IDs or per-PC fields.
        packed = bytearray(len(self.states) * 2)
        for i, p in self.space.points.items():
            packed[2 * i] = self.states[i]
            packed[2 * i + 1] = round(40 + p.z * 10)
        return dict(
            **asdict(g),
            depth=self.space.depth,
            data=base64.b64encode(packed).decode(),
            veils=self.veils,
            layout=self.space.kind,
        )


def permitted(space, mask):
    if mask is None:
        return None
    if mask is False:
        return set()
    g = space.grid
    if mask.getextrema()[0] >= 128:
        return None
    if mask.getextrema()[1] < 128:
        return set()
    allowed = set()
    for i in range(space.count):
        row, col = divmod(i, g.cols)
        x, y = g.left + col * g.size, g.top + row * g.size
        bounds = (
            max(0, math.floor(x)),
            max(0, math.floor(y)),
            min(mask.width, math.ceil(x + g.size)),
            min(mask.height, math.ceil(y + g.size)),
        )
        if mask.crop(bounds).getextrema()[0] >= 128:
            allowed.add(i)
    return allowed


def score(a, target, senses, level, volumes, space):
    d2 = distance2(a, target) * space.grid.feet**2
    tactile = bool(senses.blindsight and d2 <= senses.blindsight**2 + EPS)
    if senses.blind and not tactile:
        return HIDDEN
    true = bool(senses.true_sight and d2 <= senses.true_sight**2 + EPS)
    devil = bool(senses.devil and d2 <= senses.devil**2 + EPS)
    dark = bool(senses.dark and d2 <= senses.dark**2 + EPS)
    if not level and not (true or devil or dark or tactile):
        return HIDDEN
    if not space.clear(a, target):
        return HIDDEN
    if senses.blind:
        return MONO
    for p, r, kind in volumes:
        if (kind == "fog" or not (true or devil)) and sphere(a, target, p, r):
            return MONO if tactile else HIDDEN
    if level == 2 or true or (level == 1 and dark) or (not level and devil):
        return BRIGHT
    return DIM if level else MONO


def calculate(space, config, actors, seen=None, manual=None):
    """Solve light and observers separately; a remote torch can light an otherwise dark target."""
    n = space.count * space.depth
    states = bytearray(n)
    memory = bytearray(seen) if seen and len(seen) == n else bytearray(n)
    allow = permitted(space, manual)
    feet = space.grid.feet
    horizon2 = (config.horizon / feet) ** 2 if config.horizon else math.inf
    ambient = {"day": 2, "dim": 1, "dark": 0}[config.ambient]
    viewers = []
    sources = []
    indices = {}
    for token_id, (idx, s) in actors.items():
        if idx is None:
            continue
        indices[token_id] = idx
        pos = eye(space.points[idx], space.eye)
        if s.source:
            sources.append((pos, s.source))
        if (config.mode == "party" and s.shares) or (
            config.mode == "single" and config.focus == token_id
        ):
            viewers.append((pos, s))
    for z in config.zones:
        anchor = space.at(z.x, z.y, z.layer)
        if anchor is not None:
            sources.append((eye(anchor, space.eye), z))
    lamps = []
    zones = []
    volumes = []
    for p, effect in sources:
        r = effect.radius / feet
        if effect.kind == "light":
            lamps.append(
                (
                    p,
                    r * r,
                    ((effect.radius + effect.fringe) / feet) ** 2,
                    effect.magical,
                )
            )
        else:
            zones.append((p, r * r, effect))
            if effect.kind == "fog" or (effect.kind == "magic" and effect.blocks_sight):
                volumes.append((p, r, effect.kind))

    def illumination(q):
        level = ambient
        hidden = forced = blackout = False
        for p, r2, e in zones:
            if p.storey != q.storey or distance2(p, q) > r2 + EPS:
                continue
            if e.kind == "hide":
                hidden = True
            elif e.kind == "reveal":
                forced = True
            elif e.kind in ("magic", "dark"):
                level = 0
                blackout |= e.kind == "magic" and e.blocks_light
            elif e.kind == "dim":
                level = min(level, 1)
        if level < 2:
            for p, inner, outer, magic in lamps:
                if p.storey != q.storey or (blackout and not magic):
                    continue
                d = distance2(p, q)
                if d > outer + EPS or not space.clear(p, q):
                    continue
                if not magic and any(
                    e.kind == "magic"
                    and e.blocks_light
                    and sphere(p, q, c, math.sqrt(r))
                    for c, r, e in zones
                ):
                    continue
                level = max(level, 2 if d <= inner + EPS else 1)
                if level == 2:
                    break
        return level, hidden, forced

    # Optional approach fog. Distance is measured in plan to the nearest
    # footprint cell. At its edge one can make out a silhouette at eye
    # height. Only observers on the feature's elevation see occupants.
    gates = {}
    signals = []
    for j, (distance, footprint) in enumerate(space.veils):
        opened = space.veil_keys[j] in config.open_veils
        eligible = []
        silhouette = False
        for a, s in viewers:
            if opened:
                eligible.append((a, s))
                continue
            if s.blind:
                continue
            state = 0
            for i in footprint:
                c = space.points[i]
                if (
                    a.storey != c.storey
                    or (a.x - c.x) ** 2 + (a.y - c.y) ** 2
                    > min(horizon2, (distance / feet) ** 2) + EPS
                ):
                    continue
                q = Point(c.x, c.y, a.z, c.storey)
                level, hidden, _ = illumination(q)
                if (
                    (allow is None or i in allow)
                    and not hidden
                    and score(a, q, s, level, volumes, space) >= MONO
                ):
                    state = max(state, 2 if a.z >= c.z else 1)
            if state == 2:
                eligible.append((a, s))
            elif state == 1:
                silhouette = True
        # The renderer can use the best silhouette, but a viewer on the
        # upper deck cannot lend their vantage point to a viewer below.
        signals.append(2 if opened or eligible else int(silhouette))
        for i in footprint:
            gates[i] = (j, eligible, OUTLINE if silhouette else HIDDEN)
    for idx, pt in space.points.items():
        col = idx % space.count
        if allow is not None and col not in allow:
            continue
        q = eye(pt, space.eye)
        level, hidden, forced = illumination(q)
        if hidden:
            continue
        gate = gates.get(col)
        if forced:
            if gate:
                signals[gate[0]] = 2
            value = BRIGHT
        else:
            value = gate[2] if gate else HIDDEN
            for a, s in gate[1] if gate else viewers:
                if config.horizon and distance2(a, q) > horizon2 + EPS:
                    continue
                value = max(value, score(a, q, s, level, volumes, space))
                if value == BRIGHT:
                    break
        if value >= MONO and config.memory:
            memory[idx] = 1
        states[idx] = value or (MEMORY if memory[idx] and config.memory else 0)

    visible = {k: states[i] for k, i in indices.items() if states[i] >= MONO}
    return FieldOfView(space, states, visible, memory, signals)


def selected_kind(kind, scene_map):
    if scene_map.view_relief:
        return terrain.RELIEF_IDS.get(kind, kind)
    return kind


def display_layout(scene, kind, published):
    """Editor previews and publication must use the exact same pinned layout."""
    selected = selected_kind(kind, scene)
    if published is None:
        return selected, not scene.view_3d
    # Resume may supply a bare "2d" from an older tab or the exact plan
    # ("2d:<layout>"). Only an actual terrain ID belongs to the 3D view.
    choices = (kind, terrain.RELIEF_IDS.get(kind))
    projected = published.get("terrain")
    if projected and projected in choices:
        return projected, False
    stored = (published.get("fog") or {}).get("sight", {}).get("layout")
    if isinstance(projected, str) and projected.startswith("2d:"):
        stored = projected[3:]
    if stored and stored in choices:
        selected = stored
    return selected, True


def character(t):
    if t.entity_id:
        return "entity:" + t.entity_id
    if t.cast_key:
        return "cast:" + t.cast_key
    return None


@dataclass
class Context:
    campaign: object
    profiles: dict
    extra: tuple

    defaults: dict = field(default_factory=dict)

    def overrides(self, t):
        key = character(t)
        if key and key in self.profiles:
            return self.profiles[key]
        return json.loads(t.senses_json)

    def senses(self, t):
        return Senses.model_validate(
            self.defaults.get(character(t), {}) | self.overrides(t)
        )

    def commit(self, tokens, actors, inherit):
        # A fresh appearance shares a character profile, never a position,
        # visibility flag, room, exploration history or another campaign's data.
        changes = {}
        for t in tokens:
            key = character(t)
            entry = actors[t.id]
            if not key:
                t.senses_json = entry.model_dump_json(exclude_defaults=True)
            elif key in self.defaults:
                # A manual 0 (or False) can override a non-zero sheet value.
                # Changing the lamp or the fog must not freeze a sheet value.
                updated = self.overrides(t).copy()
                prior = self.senses(t)
                base = Senses.model_validate(self.defaults[key])
                for name, value in entry.model_dump().items():
                    if name in inherit.get(t.id, ()) or (
                        getattr(prior, name) != getattr(entry, name)
                        and getattr(entry, name) == getattr(base, name)
                    ):
                        updated.pop(name, None)
                    elif getattr(prior, name) != getattr(entry, name):
                        updated[name] = value
                if updated != self.overrides(t):
                    changes[key] = updated
            elif self.senses(t) != entry:
                changes[key] = entry.model_dump(exclude_defaults=True)
        if changes:
            self.profiles.update(changes)
            self.campaign.sight_profiles_json = json.dumps(
                self.profiles, sort_keys=True
            )

        return {key.removeprefix("entity:") for key in changes if key in self.defaults}

    def check(self, tokens, actors, inherit):
        shared = {}
        for t in tokens:
            key = character(t)
            reset = frozenset(inherit.get(t.id, ()))
            if reset:
                base = Senses.model_validate(self.defaults.get(key, {}))
                if key not in self.defaults or any(
                    getattr(actors[t.id], k) != getattr(base, k) for k in reset
                ):
                    raise api_error(
                        422, "invalid_inheritance", "Провери зрението по листа."
                    )
            identity = (actors[t.id], reset)
            if key and shared.setdefault(key, identity) != identity:
                raise api_error(
                    422,
                    "inconsistent_senses",
                    "Двете фигурки на героя трябва да споделят едни и същи сетива.",
                )


def rebind(db, campaign, token, entity_id):
    """Adopt an unbound piece once. Never copy a different hero's traits."""
    if token.entity_id == entity_id:
        return
    context = Context(
        campaign,
        json.loads(campaign.sight_profiles_json),
        (),
        character_sheets.vision_defaults(db, campaign.id, [token]),
    )
    old = character(token)
    prior = context.senses(token)
    token.entity_id = entity_id
    new = character(token)
    if not new:
        token.senses_json = prior.model_dump_json(exclude_defaults=True)
    else:
        if not old and new not in context.profiles and prior != Senses():
            context.profiles[new] = prior.model_dump(exclude_defaults=True)
            campaign.sight_profiles_json = json.dumps(context.profiles, sort_keys=True)
        token.senses_json = "{}"


def revision(scene, board, kind, tokens, fog, flat, context):
    key = (
        scene.vision_json,
        scene.view_3d,
        scene.view_relief,
        kind,
        flat,
        board.grid_size_px,
        board.grid_offset_x,
        board.grid_offset_y,
        terrain.version(tokens),
        [
            (
                t.id,
                character(t),
                context.defaults.get(character(t)),
                context.overrides(t),
            )
            for t in tokens
        ],
        fog.revision if fog else 0,
    )
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()


def editor(scene, board, kind, tokens, fog, flat, context):
    cfg = Settings.model_validate_json(scene.vision_json)
    g = Grid.create(board, kind, cfg.feet)

    return {
        "config": cfg,
        "version": revision(scene, board, kind, tokens, fog, flat, context),
        "flat": flat,
        "grid": asdict(g),
        "kind": kind,
        "edges": [w._asdict() for w in architecture(kind, context.extra)],
        "veils": metadata(kind).get("veils", []),
        "actors": {t.id: context.senses(t) for t in tokens},
        "characters": {t.id: character(t) for t in tokens if character(t)},
        "sheets": {
            t.id: {
                "values": context.defaults[character(t)],
                "overrides": [
                    k for k in character_sheets.SENSE_KEYS if k in context.overrides(t)
                ],
            }
            for t in tokens
            if character(t) in context.defaults
        },
    }


def landing(space, look, source):
    # A 2D drag explicitly returns to ground. A 3D drag carries an authored
    # surface. Interpret the resulting position in the audience's layout.
    if look.cell is not None:
        cells = terrain.LAYOUTS.get(source, {}).get("cells", [])
        if look.cell >= len(cells):
            raise api_error(422, "vision_cell", "Липсва опора.")
        x, y = terrain.pixels(look.cell, source)
        surface = cells[look.cell]["on"]
    elif look.x is not None and look.y is not None:
        x, y, surface = look.x, look.y, None
    else:
        raise api_error(422, "vision_cell", "Избери позиция.")
    return space.token_index(SimpleNamespace(x=x, y=y, surface=surface))


def projection(
    scene,
    board,
    kind,
    flat,
    tokens,
    mask,
    context,
    *,
    draft=None,
    look=None,
    source=None,
    commit=False,
):
    cfg = draft.config if draft else Settings.model_validate_json(scene.vision_json)
    space = Space(board, kind, cfg, flat, context.extra)
    # Different layouts can have unrelated floors at the same image coordinates.
    key = json.dumps([kind, asdict(space.grid)], sort_keys=True)
    records = json.loads(scene.explored_json)
    # The first revision stored the same 3D field under a third view flag.
    old = records.get(key) or records.get(
        json.dumps([kind, asdict(space.grid), False], sort_keys=True)
    )
    seen = base64.b64decode(old) if old and not (draft and draft.clear_memory) else None
    people = {}
    for t in tokens:
        if t.boxed_unit is not None or t.visibility == "gm_only":
            continue
        index = space.token_index(t)
        if look and t.id == look.token_id:
            index = landing(space, look, source or kind)
        people[t.id] = (
            index,
            draft.actors[t.id] if draft else context.senses(t),
        )
    result = calculate(space, cfg, people, seen, mask)
    if cfg.memory and commit:
        # View changes keep all support layers. A different grid or relief
        # layout must never inherit discoveries by pixel position alone.
        records = {k: v for k, v in records.items() if json.loads(k)[0] != kind}
        records[key] = base64.b64encode(result.seen).decode()
        scene.explored_json = json.dumps(records)
    return result
