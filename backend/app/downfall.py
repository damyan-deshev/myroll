"""One continuous tabletop in Hither. Coordinates in five-foot cells, north is +y."""

from __future__ import annotations

import json
from math import cos, hypot, sin, tau
from pathlib import Path

KIND = "downfall-v1"
PACK = Path(__file__).resolve().parents[2] / "bundled" / "asset_packs" / "witchlight-v1"
ART = json.loads((PACK / "manifest.json").read_text())["assets"][0]
GRID = ART["grid"]

# Front of the bench, the throne, the pillars and the edges of the factory wall.
PILLARS = (
    (6, 2),
    (7, 4),
    (10, 5),
    (13, 4),
    (14, 1),
    (13, -2),
    (10, -3),
    (7, -2),
)
RESERVED = {(-12, 1), (-11, 1), (-10, 1), (10, 4), *PILLARS}


def support(x: int, y: int) -> tuple[str, float] | None:
    if (x, y) in RESERVED:
        return None
    if y == 0 and -5 <= x <= 5:
        return "bridge", 1.0 if x == -5 else 0.8
    if x == -10 and y in (-7, -6):
        return "ramp", 0.4 if y == -7 else 0.8
    if x in (-11, -12) and y in (-6, -7, -8):
        return "stairs", 0.3 * (9 + y)
    a = hypot(x + 10, y + 1)
    if a <= 5.2:
        if 3.42 < a < 4.45 and not (y == 0 and x >= -7 or x == -10 and y < -3):
            return None
        return "factory" if a <= 3.42 else "deck", 1.2
    b = hypot(x - 10, y - 1)
    if b <= 5.42:
        if 9 <= x <= 11 and 3 <= y <= 4:
            return "dais", 1.60
        if b <= 4.18:
            return "court", 1.2
        return "bank", 1.0 if b < 4.88 else 0.8
    if y == 1 and x >= 16:
        return "east", 0.8
    return "lake", 0


def round_walls(x, y, radius, base, top, count, key, entrance=False):
    """Match the radial construction of the drums and open-front huts."""

    def point(angle):
        return x + radius * sin(angle), y + radius * cos(angle)

    for i in range(count):
        if entrance and cos(i * tau / count) > 0.92:
            continue
        x0, y0 = point((i - 0.5) * tau / count)
        x1, y1 = point((i + 0.5) * tau / count)
        yield {
            "x": x0,
            "y": y0,
            "end_x": x1,
            "end_y": y1,
            "base": base,
            "top": top,
            "key": f"mesh:{key}-{i}" if entrance else f"solid:{key}",
        }


def factory_walls(grid, ox=0, oy=0):
    """Factory with gaps to the bridge and south stairs, and court columns."""
    for x, y in PILLARS:
        yield from round_walls(
            x + grid["cols"] / 2 - ox,
            -y + grid["rows"] / 2 - oy,
            0.24,
            1.2,
            4.893 - 0.062 * (x - 10) + 0.027 * (1 - y),
            8,
            f"pillar-{x}-{y}",
        )

    def at(i):
        a = i * tau / 72
        return -10 + 3.98 * sin(a), 1 + 3.98 * cos(a)

    for i in range(72):
        x, y = at(i)
        if (x > -8 and abs(y) < 0.79) or (y > 3 and abs(x + 10) < 0.77):
            continue
        x0, y0 = at(i - 0.5)
        x1, y1 = at(i + 0.5)
        yield {
            "x": x0 + grid["cols"] / 2 - ox,
            "y": y0 + grid["rows"] / 2 - oy,
            "end_x": x1 + grid["cols"] / 2 - ox,
            "end_y": y1 + grid["rows"] / 2 - oy,
            "base": 0,
            "top": 4,
        }


def layout() -> dict:
    cells = []
    for y in range(GRID["rows"] // 2, -GRID["rows"] // 2, -1):
        for x in range(-(GRID["cols"] // 2), GRID["cols"] // 2 + 1):
            place = support(x, y)
            if place:
                label, z = place
                cells.append(
                    {
                        "x": x,
                        "y": y,
                        "z": z,
                        "level": int(z > 0),
                        "on": label,
                        "next": [],
                    }
                )
    return {
        "id": KIND,
        "map": ART["id"],
        "source": ART["checksum"]["sha256"],
        "grid": GRID,
        "angle": 6,
        "placement": "lift",
        "sight": {"walls": list(factory_walls(GRID))},
        "cells": cells,
        "surfaces": [],
        "rope": [],
        "positions": {},
        "labels": {
            "factory": "Фабрика",
            "deck": "Палуба",
            "ramp": "Рампа",
            "stairs": "Стълби",
            "lake": "Езеро",
            "bridge": "Мост",
            "court": "Беседка",
            "bank": "Бряг",
            "dais": "Подиум",
            "east": "Изход",
        },
    }


BOARD = layout()
CELL = {(c["x"], c["y"]): i for i, c in enumerate(BOARD["cells"])}


def cast() -> list[dict]:
    """First placement only. Several independent tokens can use the same sculpture."""
    pieces = []

    def add(model, name, x, y, color, size=0.76, turn=0):
        pieces.append(
            {
                "miniature": model,
                "name": name,
                "cell": CELL[x, y],
                "color": color,
                "size": size,
                "rotation": turn % 360,
            }
        )

    add("ickrind", "Duke Ickrind", -11, 0, "#DE984B", 0.86, -31)
    coals = [(-13, -2), (-12, -3), (-10, -2), (-9, 1), (-8, -1), (-8, -3)]
    for i, (x, y) in enumerate(coals, 1):
        add("ember", f"Въглен {i}", x, y, "#FF592C", 0.46, 67 * i)
    add("clapperclaw", "Clapperclaw", 0, 0, "#EDC175", 0.94, -9)
    for i, x in enumerate((-4, -2, 1, 2, 4, -4, -3, -1, 2, 3)):
        add("old-king", f"Бивш монарх {i + 1}", x, 1 + i // 5, "#BD943F", 0.7, 7 * x)
    add("gullop", "Gullop XIX", 10, 3, "#FFCE37", 0.99)
    add("snoodle", "Snoodle", 9, 3, "#A2C95E", 0.73, 36)
    for i, (x, y, angle) in enumerate(
        [(7, 3, -50), (12, 4, 25), (13, 2, 63), (13, -1, 93), (8, -2, 219)], 1
    ):
        add("knight", f"Рицар {i}", x, y, "#7DCEB5", 0.81, angle)
    add("harpist", "Арфист", 8, 2, "#C48DEA", 0.82, -62)
    for i, (x, y, angle) in enumerate(
        [
            (9, 2, -52),
            (11, 2, 47),
            (12, 2, 81),
            (8, 0, 236),
            (9, -1, 210),
            (11, 0, 118),
            (12, -1, 135),
        ],
        1,
    ):
        add("courtier", f"Придворен {i}", x, y, "#D0A1AB", 0.72, angle)
    return pieces


CAST = cast()
BOARD["preview"] = [
    {k: p[k] for k in ("cell", "miniature", "rotation", "size")} for p in CAST
]
