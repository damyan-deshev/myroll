"""Server-owned terrain. The GM and player use the same immutable geometry version."""
from __future__ import annotations

import hashlib
import heapq
import json
import math
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.app import downfall
from backend.app.api.errors import api_error
from backend.app.atlas import compile_board
from backend.app.db.models import CampaignMap, SceneMapToken
from backend.app.relief import compile_relief

Miniature = Literal[
    "azure", "red", "wolf", "chest", "ickrind", "ember", "clapperclaw", "old-king",
    "gullop", "knight", "harpist", "courtier", "snoodle",
]
COURT = "obsidian-v1"
TABLE = "table-v1"
ROOT = Path(__file__).resolve().parents[2] / "bundled" / "terrain"
BOARD = json.loads((ROOT / COURT / "board.json").read_text())
PLANS = json.loads((ROOT / "atlas-v1" / "plans.json").read_text())
EXPANSION = json.loads((ROOT / "atlas-v1" / "expansion.json").read_text())
COLLECTION = json.loads((ROOT / "atlas-v1" / "collection.json").read_text())
for additions in (EXPANSION, COLLECTION):
    if PLANS.keys() & additions.keys():
        raise ValueError("Duplicate atlas terrain ID")
    PLANS.update(additions)
BOARDS = {COURT: BOARD, **{key: compile_board(plan) for key, plan in PLANS.items()}}
BY_IMAGE = {
    (b["source"], b["grid"]["cols"] * b["grid"]["pxPerCell"], b["grid"]["rows"] * b["grid"]["pxPerCell"]): key
    for key, b in BOARDS.items()
}
if len(BY_IMAGE) != len(BOARDS):
    raise ValueError("Duplicate terrain artwork")
RELIEF_PLANS = json.loads((ROOT / "atlas-v1" / "relief.json").read_text())
RELIEF_IDS = {key: key.replace("rise-", "relief-", 1) for key in RELIEF_PLANS}
RELIEFS = {RELIEF_IDS[k]: compile_relief(p, PLANS[k]) for k, p in RELIEF_PLANS.items()}
BY_IMAGE[downfall.BOARD["source"], downfall.ART["image"]["width"], downfall.ART["image"]["height"]] = downfall.KIND
LAYOUTS = {**BOARDS, **RELIEFS, downfall.KIND: downfall.BOARD}
SUPPORTS = {
    key: {(c["on"], c["x"], c["y"]): i for i, c in enumerate(b["cells"])}
    for key, b in LAYOUTS.items()
}
OUTDOOR_CELLS = {
    key: {(c["x"], c["y"]): i for i, c in enumerate(b["cells"])}
    for key, b in RELIEFS.items()
}
OUTDOOR_CELLS[downfall.KIND] = downfall.CELL
CELLS = BOARD["cells"]
GRID = BOARD["grid"]
CELL_BY_SUPPORT = SUPPORTS[COURT]
ROPES = dict(zip(BOARD["rope"], reversed(BOARD["rope"])))
STARTERS = {
    "azure": ("Маг", "#1088CC"),
    "red": ("Страж", "#CB344B"),
    "wolf": ("Вълк", "#887969"),
    "chest": ("Сандък", "#B07537"),
}


class BoardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(pattern=r"^[a-f0-9]{64}$")
    relief: bool = False


class Move(BoardRequest):
    token_id: UUID
    cell: int | None = Field(default=None, ge=0, strict=True)
    x: float | None = Field(default=None, allow_inf_nan=False)
    y: float | None = Field(default=None, allow_inf_nan=False)


def terrain_id(checksum: str, width: int, height: int) -> str:
    return BY_IMAGE.get((checksum, width, height), TABLE)


def version(tokens: list[SceneMapToken]) -> str:
    # utc_now_z may have two edits in the same second. Include actual gameplay state.
    state = sorted((t.id, float(t.x), float(t.y), float(t.width), float(t.height), t.surface, t.miniature, t.visibility,
                    float(t.rotation), t.updated_at) for t in tokens)
    return hashlib.sha256(json.dumps(state, separators=(",", ":")).encode()).hexdigest()


def pixels(index: int, kind: str = COURT) -> tuple[float, float]:
    grid = LAYOUTS[kind]["grid"]
    c = LAYOUTS[kind]["cells"][index]
    return ((grid["cols"] / 2 + c["x"]) * grid["pxPerCell"],
            (grid["rows"] / 2 - c["y"]) * grid["pxPerCell"])


def cell_of(token: SceneMapToken, kind: str = COURT) -> int | None:
    # A legacy token is grounded on the courtyard. Never silently lift it onto a bridge.
    grid = LAYOUTS[kind]["grid"]
    x = math.floor(token.x / grid["pxPerCell"]) + .5 - grid["cols"] / 2
    y = grid["rows"] / 2 - math.floor(token.y / grid["pxPerCell"]) - .5
    # Relief has exactly one visible surface per XY. Project the saved
    # position without editing the user's token when switching views.
    if kind in OUTDOOR_CELLS:
        return OUTDOOR_CELLS[kind].get((x, y))
    support = token.surface or "court"
    if support.startswith("relief-"):
        support = "court"
    return SUPPORTS[kind].get((support, x, y))


def route(token: SceneMapToken, target: int, tokens: list[SceneMapToken], kind: str = COURT) -> list[int]:
    cells = LAYOUTS[kind]["cells"]
    if not 0 <= target < len(cells):
        raise api_error(422, "invalid_landing", "Няма опора на това място.")
    start = cell_of(token, kind)
    taken = {cell_of(other, kind) for other in tokens if other.id != token.id}
    if target in taken or start == target:
        raise api_error(409, "occupied_landing", "Полето вече е заето.")
    if start is None:
        # An off-board marker from a flat map can be placed explicitly from the GM's roster.
        return [target]
    if kind == downfall.KIND:
        # The GM picks up a physical piece. No path or swimming simulation.
        return [start, target]
    queue = [(0, start)]
    distance, parent = {start: 0}, {}
    while queue:
        cost, here = heapq.heappop(queue)
        if here == target:
            path = [here]
            while here != start:
                here = parent[here]
                path.append(here)
            return list(reversed(path))
        if cost != distance[here]:
            continue
        edges = [
            (n, 1 + (4 * abs(cells[n]["z"] - cells[here]["z"]) if kind in RELIEFS else 0))
            for n in cells[here]["next"]
        ]
        if kind == COURT and token.miniature in ("azure", "red") and here in ROPES:
            edges.append((ROPES[here], 6))
        for nxt, weight in edges:
            price = cost + weight
            if nxt not in taken and price < distance.get(nxt, math.inf):
                distance[nxt], parent[nxt] = price, here
                heapq.heappush(queue, (price, nxt))
    raise api_error(409, "no_route", "Няма свободен път до избраната опора.")


def move(piece: SceneMapToken, request: Move, tokens: list[SceneMapToken], terrain: str,
         board: CampaignMap) -> list[int]:
    if terrain in LAYOUTS:
        if request.cell is None or request.x is not None or request.y is not None:
            raise api_error(422, "landing_required", "Избери поле и ниво.")
        path = route(piece, request.cell, tokens, terrain)
        piece.x, piece.y = pixels(request.cell, terrain)
        piece.surface = LAYOUTS[terrain]["cells"][request.cell]["on"]
        return path
    if (request.cell is not None or request.x is None or request.y is None or
            not (0 <= request.x <= board.width and 0 <= request.y <= board.height)):
        raise api_error(422, "invalid_position", "Избери място върху картата.")
    piece.x, piece.y = request.x, request.y
    return []
