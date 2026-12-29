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

from backend.app.api.errors import api_error
from backend.app.db.models import CampaignMap, SceneMapToken

Miniature = Literal["azure", "red", "wolf", "chest"]
COURT = "obsidian-v1"
TABLE = "table-v1"
BOARD = json.loads((Path(__file__).resolve().parents[2] / "bundled" / "terrain" / COURT / "board.json").read_text())
CELLS = BOARD["cells"]
GRID = BOARD["grid"]
CELL_BY_SUPPORT = {(cell["on"], cell["x"], cell["y"]): i for i, cell in enumerate(CELLS)}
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


class Move(BoardRequest):
    token_id: UUID
    cell: int | None = Field(default=None, ge=0, strict=True)
    x: float | None = Field(default=None, allow_inf_nan=False)
    y: float | None = Field(default=None, allow_inf_nan=False)


def terrain_id(checksum: str, width: int, height: int) -> str:
    if (checksum == BOARD["source"] and width == GRID["cols"] * GRID["pxPerCell"]
            and height == GRID["rows"] * GRID["pxPerCell"]):
        return COURT
    return TABLE


def version(tokens: list[SceneMapToken]) -> str:
    # utc_now_z may have two edits in the same second. Include actual gameplay state.
    state = sorted((t.id, float(t.x), float(t.y), float(t.width), float(t.height), t.surface, t.miniature, t.visibility,
                    float(t.rotation), t.updated_at) for t in tokens)
    return hashlib.sha256(json.dumps(state, separators=(",", ":")).encode()).hexdigest()


def pixels(index: int) -> tuple[float, float]:
    c = CELLS[index]
    return ((GRID["cols"] / 2 + c["x"]) * GRID["pxPerCell"],
            (GRID["rows"] / 2 - c["y"]) * GRID["pxPerCell"])


def cell_of(token: SceneMapToken) -> int | None:
    # A legacy token is grounded on the courtyard. Never silently lift it onto a bridge.
    x = math.floor(token.x / GRID["pxPerCell"]) + .5 - GRID["cols"] / 2
    y = GRID["rows"] / 2 - math.floor(token.y / GRID["pxPerCell"]) - .5
    return CELL_BY_SUPPORT.get((token.surface or "court", x, y))


def route(token: SceneMapToken, target: int, tokens: list[SceneMapToken]) -> list[int]:
    if not 0 <= target < len(CELLS):
        raise api_error(422, "invalid_landing", "Няма опора на това място.")
    start = cell_of(token)
    taken = {cell_of(other) for other in tokens if other.id != token.id}
    if target in taken or start == target:
        raise api_error(409, "occupied_landing", "Полето вече е заето.")
    if start is None:
        # An off-board marker from a flat map can be placed explicitly from the GM's roster.
        return [target]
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
        edges = [(n, 1) for n in CELLS[here]["next"]]
        if token.miniature in ("azure", "red") and here in ROPES:
            edges.append((ROPES[here], 6))
        for nxt, weight in edges:
            price = cost + weight
            if nxt not in taken and price < distance.get(nxt, math.inf):
                distance[nxt], parent[nxt] = price, here
                heapq.heappush(queue, (price, nxt))
    raise api_error(409, "no_route", "Няма свободен път до избраната опора.")


def move(piece: SceneMapToken, request: Move, tokens: list[SceneMapToken], terrain: str,
         board: CampaignMap) -> list[int]:
    if terrain == COURT:
        if request.cell is None or request.x is not None or request.y is not None:
            raise api_error(422, "landing_required", "Избери поле и ниво.")
        path = route(piece, request.cell, tokens)
        piece.x, piece.y = pixels(request.cell)
        piece.surface = CELLS[request.cell]["on"]
        return path
    if (request.cell is not None or request.x is None or request.y is None or
            not (0 <= request.x <= board.width and 0 <= request.y <= board.height)):
        raise api_error(422, "invalid_position", "Избери място върху картата.")
    piece.x, piece.y = request.x, request.y
    return []
