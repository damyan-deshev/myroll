"""Server-owned terrain. The GM and player use the same immutable geometry version."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.app.legacy_boards import bavlorna, downfall, downfall_lake, witchlight, available
from backend.app.api.errors import api_error
from backend.app.atlas import compile_board
from backend.app.db.models import CampaignMap, SceneMapToken
from backend.app.relief import compile_relief

Miniature = Literal[
    "elder", "mouse", "ape", "bard", "can", "cat", "child", "flower", "goblin", "guard",
    "hag", "hand", "harengon", "horse", "light", "lion", "mask", "mime",
    "miner", "owl", "queen", "seer", "siren", "snail", "snake", "soldier",
    "stag", "swan", "treefolk", "unicorn", "watch", "witch", "wyrm",
    "azure", "red", "wolf", "chest", "ickrind", "ember", "clapperclaw", "old-king",
    "gullop", "knight", "harpist", "courtier", "snoodle",
    "mender", "toad", "boulder", "merrow", "merchant", "sentry", "barkless", "sprite", "elf",
    "hat", "ooze", "pad", "flies", "wasps", "dragon", "frogs", "bavlorna", "charm", "lornling", "fallen", "gloam",
    "bird", "chef", "vulture", "satyr", "campestri", "wisp", "twig", "shadow", "mannequin", "skull",
]
ModelId = Miniature | Annotated[str, Field(pattern=r"^piece-[a-f0-9]{64}$")]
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
DOWNFALL = {board.KIND: board for board in (downfall, downfall_lake, bavlorna) if available}
JOURNEY = {board.KIND: board for board in witchlight.load()}
DOWNFALL.update(JOURNEY)
for key, board in DOWNFALL.items():
    BY_IMAGE[board.BOARD["source"], board.ART["image"]["width"], board.ART["image"]["height"]] = key
# Existing campaigns keep the artwork they imported and share the current 3D board.
if available:
    BY_IMAGE["3fdd101458238af9ad7a0eb84857487d57b13a054fc64ec37a7158703873eb3a", 3400, 3000] = downfall_lake.KIND
    BY_IMAGE["007699cfc7c828340f84fea041dca6bc4cc5ba20db93e02d8629540ace22dedc", 1728, 3264] = bavlorna.KIND
    BY_IMAGE["8a5f3b6dab01ef8888a097d485931345f40123aa853de2818db9c037455e243d", 2240, 1088] = downfall.KIND
    BY_IMAGE["deac22b31079fcb35d7d55efb14d0a45b4d9ca776efd9575434f932efd405eae", 3400, 3000] = downfall_lake.KIND
    BY_IMAGE["f9b91c11f1b340b3b715f3b3a0a58d18694cff1c2695a3d5bab6036845d36dce", 1728, 3264] = bavlorna.KIND
    BY_IMAGE["e71c2e104e6d0876721d70bc378f9ac190cf27b6a5d15e8c7af1b5322cd21aec", 2240, 1088] = downfall.KIND
    BY_IMAGE["3334c633f25dc1083c6a0a531529cab5bcca790a82d5f02f72e611f2bc374054", 3400, 3000] = downfall_lake.KIND
    BY_IMAGE["2c9bcdf4138ad98a59fff2c05862bf3bca87c859d426f31768021311ec2f0284", 1728, 3264] = bavlorna.KIND
LAYOUTS = {**BOARDS, **RELIEFS, **{key: board.BOARD for key, board in DOWNFALL.items()}}
SUPPORTS = {
    key: {(c["on"], c["x"], c["y"]): i for i, c in enumerate(b["cells"])}
    for key, b in LAYOUTS.items()
}
OUTDOOR_CELLS = {
    key: {(c["x"], c["y"]): i for i, c in enumerate(b["cells"])}
    for key, b in RELIEFS.items()
}
OUTDOOR_CELLS.update({key: board.CELL for key, board in DOWNFALL.items()})
CELLS = BOARD["cells"]
GRID = BOARD["grid"]
CELL_BY_SUPPORT = SUPPORTS[COURT]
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


def plan_support(kind,x,y,previous=None):
    if not kind or not kind.startswith("pack-"):
        return None
    layout=LAYOUTS[kind]
    g=layout['grid']
    col=math.floor(x/g['pxPerCell'])+.5-g['cols']/2
    row=g['rows']/2-math.floor(y/g['pxPerCell'])-.5
    if (previous,col,row) in SUPPORTS[kind]:
        return previous
    matches=(c for c in layout['cells'] if c['x']==col and c['y']==row)
    hit=max(matches,key=lambda c:c['z'],default=None)
    if not hit:
        raise api_error(422,'invalid_landing','Избери поле с опора.')
    return hit['on']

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
    if not kind.startswith("pack-") and support.startswith("relief-"):
        support = "court"
    return SUPPORTS[kind].get((support, x, y))


def move(piece: SceneMapToken, request: Move, tokens: list[SceneMapToken], terrain: str,
         board: CampaignMap) -> None:
    if terrain in LAYOUTS:
        target = request.cell
        if target is None or request.x is not None or request.y is not None:
            raise api_error(422, "landing_required", "Избери поле и ниво.")
        cells = LAYOUTS[terrain]["cells"]
        if not 0 <= target < len(cells):
            raise api_error(422, "invalid_landing", "Няма опора на това място.")
        # Each support is a distinct spot, even when two floors share the same XY.
        if any(cell_of(token, terrain) == target for token in tokens):
            raise api_error(409, "occupied_landing", "Полето вече е заето.")
        piece.x, piece.y = pixels(target, terrain)
        piece.surface = cells[target]["on"]
        return
    if (request.cell is not None or request.x is None or request.y is None or
            not (0 <= request.x <= board.width and 0 <= request.y <= board.height)):
        raise api_error(422, "invalid_position", "Избери място върху картата.")
    piece.x, piece.y = request.x, request.y
