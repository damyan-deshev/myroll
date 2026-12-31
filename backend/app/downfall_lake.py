"""Murky Lake. Author in east/south cells from D5, then centre on the 2D plan."""

import json
from math import hypot

from backend.app import downfall

KIND = "downfall-lake-v1"
ART = json.loads((downfall.PACK / "manifest.json").read_text())["assets"][1]
GRID = ART["grid"]
OX, OZ = 14, 28
# Shore contours are shared between the sculpted banks and the placement grid.
BANKS = [
    [
        (-28, 17),
        (-23, 15),
        (-20, 17),
        (-16, 18),
        (-12, 16),
        (-8, 15),
        (-6, 18),
        (-10, 22),
        (-4, 24),
        (-2, 29),
        (-6, 34),
        (-12, 33),
        (-15, 30),
        (-24, 32),
        (-28, 29),
    ],
    [
        (25, -2),
        (30, -5),
        (34, -6),
        (39, -7),
        (44, -6),
        (46, -3),
        (45, 2),
        (42, 5),
        (44, 9),
        (38, 14),
        (33, 13),
        (29, 10),
        (28, 5),
        (29, 2),
        (24, 0),
    ],
    [
        (26, 32),
        (30, 28),
        (34, 27),
        (37, 23),
        (42, 26),
        (47, 26),
        (51, 22),
        (56, 21),
        (56, 64),
        (35, 65),
        (28, 59),
        (26, 54),
        (29, 46),
        (26, 43),
        (28, 40),
        (24, 36),
    ],
    [
        (-28, 40),
        (-19, 39),
        (-14, 37),
        (-9, 41),
        (-3, 35),
        (3, 34),
        (8, 38),
        (11, 45),
        (14, 43),
        (14, 39),
        (17, 36),
        (21, 38),
        (23, 43),
        (21, 46),
        (24, 50),
        (20, 53),
        (22, 60),
        (19, 65),
        (-28, 65),
    ],
]
PADS = [(1, 13), (5, 9), (9, 14), (22, 14), (6, 25), (24, 24), (12, 29)]
BOATS = [(-10, 35), (-6, 37)]
STONES = [(-19, 8), (-18, 10), (-17, 12), (-16, 14), (-15, 16)]
PATHS = [
    ((16, -1), (29, -1)),
    ((41, -4), (50, -3)),
    ((-10, 21), (-3, 24)),
    ((11, 52), (26, 52)),
    ((26, 52), (41, 47)),
    ((41, 47), (46, 30)),
    ((16, 52), (12, 57)),
    ((19, 52), (19, 48)),
    ((2, 46), (11, 52)),
    ((-15, 16), (-10, 22)),
    ((-19, 8), (-11, 7)),
    ((37, 11), (42, 16)),
]
HUTS = [(40, -4, 2.4), (40, 51, 2.7), (19, 48, 2.6), (11, 58, 2.9)]
# x, south, aim height, framing half-height
SITES = [
    (-9, 36, 1, 6),
    (-7, 16, 6, 9.6),
    (-17, 12, 0.4, 6),
    (-10, 1, 1.3, 6),
    (0, 0, 1.3, 3),
    (10, -1, 1.3, 6),
    (8, 14, 1, 10),
    (40, -4, 1.4, 4),
    (36, 2, 1.3, 5),
    (51, -3, 6, 9.6),
    (33, 8, 2, 8),
    (16, 20, 9, 14),
    (32, 33, 3, 7),
    (46, 45, 1.4, 5),
    (40, 51, 1.3, 4.6),
    (19, 48, 1.3, 4.6),
    (11, 58, 1.3, 5),
    (17, 39, 1.8, 5),
    (0, 44, 2.7, 5),
]


def inside(x, z, polygon):
    hit = False
    for (a, b), (c, d) in zip(polygon, polygon[1:] + polygon[:1]):
        if (b > z) != (d > z) and x < a + (c - a) * (z - b) / (d - b):
            hit = not hit
    return hit


def lake_walls():
    yield from downfall.factory_walls(GRID, OX, OZ)
    dx, dy = GRID["cols"] / 2 - OX, GRID["rows"] / 2 - OZ
    for x, y, r in HUTS:
        yield from downfall.round_walls(
            dx + x, dy + y, r, 1, 3.25, 54, f"hut-{x}-{y}", entrance=True
        )
    for x, y, h in [(36, 2, 5.1), (33, 8, 8.95)]:
        yield from downfall.round_walls(
            dx + x, dy + y, 0.11 * h, 0.28, 0.67 * h, 8, f"tree-{x}-{y}"
        )


def support(x, z):
    if -17 <= x <= 17 and -8 <= z <= 8:
        original = downfall.support(x, -z)
        if not original or original[0] != "lake":
            return original
    if (x, z) in STONES:
        return "stone", 0.34
    if (x, z) in PADS:
        return "lily", 0.13
    if any(x == a and abs(z - b) <= 1 for a, b in BOATS):
        return "boat", 0.36
    if (x, z) == (-5, 17):
        return "ladder", 3.3
    if (x, z) in [(36, 2), (33, 8), (17, 39)]:
        return None
    if abs(x - 16) <= 5 and abs(z - 20) <= 5 or abs(x - 16) <= 4 and z == 26:
        return "cottage", 7
    if abs(x - 33) <= 4 and abs(z - 8) <= 4:
        return ("upper", 2.4) if z <= 7 else ("hall", 0.9)
    if abs(x - 51) <= 2 and abs(z + 3) <= 1:
        return "stall", 1.3
    if abs(x) <= 2 and abs(z - 44) <= 2:
        return "tower", 4
    if hypot(x, z - 44) < 4:
        return "mound", 1.9
    if abs(x + 7) <= 4 and abs(z - 16) <= 3:
        return "pier", 0.87
    for a, b, r in HUTS:
        if hypot(x - a, z - b) < r:
            return "hut", 1
    for (a, b), (c, d) in PATHS:
        t = max(
            0,
            min(
                1,
                ((x - a) * (c - a) + (z - b) * (d - b)) / ((c - a) ** 2 + (d - b) ** 2),
            ),
        )
        if hypot(x - a - t * (c - a), z - b - t * (d - b)) <= 0.79:
            return "east", 0.8
    if any(inside(x, z, p) for p in BANKS):
        return "mud", 0.65
    return "lake", 0


def layout():
    cells = []
    for z in range(OZ - GRID["rows"] // 2, OZ + GRID["rows"] // 2 + 1):
        for x in range(OX - GRID["cols"] // 2, OX + GRID["cols"] // 2 + 1):
            place = support(x, z)
            if place:
                label, h = place
                cells.append(
                    {
                        "x": x - OX,
                        "y": OZ - z,
                        "z": h,
                        "on": label,
                        "level": int(h > 0),
                        "next": [],
                    }
                )
    return {
        **downfall.BOARD,
        "id": KIND,
        "map": ART["id"],
        "source": ART["checksum"]["sha256"],
        "grid": GRID,
        "cells": cells,
        "sight": {
            "walls": list(lake_walls()),
            "veils": [
                {
                    "key": "d12",
                    "surface": "cottage",
                    "distance": 20,
                    "label": "Мъгла при колибата",
                }
            ],
        },
        "lake": {
            "origin": [OX, OZ],
            "banks": BANKS,
            "pads": PADS,
            "boats": BOATS,
            "stones": STONES,
            "paths": PATHS,
            "huts": HUTS,
            "sites": SITES,
        },
        "labels": {
            **downfall.BOARD["labels"],
            "east": "Мостче",
            "mud": "Бряг",
            "cottage": "Колиба",
            "upper": "Галерия",
            "hall": "Дворец",
            "tower": "Кула",
            "hut": "Колиба",
            "stall": "Сергия",
            "mound": "Хълм",
            "ladder": "Стълба",
            "stone": "Камък",
            "lily": "Лилия",
            "boat": "Лодка",
            "pier": "Кей",
        },
    }


BOARD = layout()
CELL = {(c["x"], c["y"]): i for i, c in enumerate(BOARD["cells"])}


def cast():
    pieces = []
    for t in downfall.CAST:
        c = downfall.BOARD["cells"][t["cell"]]
        pieces.append({**t, "cell": CELL[c["x"] - OX, c["y"] + OZ]})

    def add(site, model, name, x, z, size=0.8, hidden=False):
        pieces.append(
            {
                "miniature": model,
                "name": f"D{site} · {name}",
                "cell": CELL[x - OX, OZ - z],
                "color": "#98B771",
                "size": size,
                "rotation": (len(pieces) * 53) % 360,
                "hidden": hidden,
            }
        )

    for j, (x, z) in enumerate(BOATS):
        for i in range(2):
            add(1, "courtier", f"Гребец {2 * j + i + 1}", x, z + i)
    add(2, "mender", "Шивач", -5, 17)
    add(2, "mender", "Помощник", -5, 18)
    for i in range(3):
        add(2, "toad", f"Гигантска жаба {i + 1}", -10 + i, 18, 1.0)
    add(3, "boulder", "Galeb duhr", -17, 12, 1.62)
    for i in range(2):
        add(3, "merrow", f"Merrow {i + 1}", -14 + i, 11, 1.1, True)
    for i, (x, z) in enumerate(PADS):
        add(7, "courtier", f"На езерото {i + 1}", x, z)
    add(8, "knight", "Morgort", 40, -3)
    add(10, "merchant", "Trinket", 50, -3)
    add(10, "merchant", "Bauble", 52, -3)
    for j, (x, z) in enumerate([(30, 3), (36, 13)]):
        for i in range(2):
            add(11, "sentry", f"Страж {2 * j + i + 1}", x + i, z)
        add(11, "snoodle", f"Крокодил {j + 1}", x - 1, z, 1.32)
    for i in range(5):
        add(11, "courtier", f"Горен двор {i + 1}", 31 + i, 6)
        add(11, "courtier", f"Долен двор {i + 1}", 31 + i, 10)
    for i in range(3):
        add(11, "harpist", f"Музикант {i + 1}", 30, 9 + i)
    add(13, "barkless", "Big Barkless", 32, 33, 1)
    for i, name in enumerate(["Bitzi", "Dandy", "Mintleaf", "Timpella"]):
        add(
            13, "sprite", name, 32 + [1, -1, 0, 0][i], 33 + [0, 0, 1, -1][i], 0.52, True
        )
    add(14, "elf", "Octavian Meliamne", 46, 45)
    for i, name in enumerate(["Illig", "Glorig", "Grundelkrantz", "Gullibek", "Voolp"]):
        add(
            16,
            ["knight", "sentry", "courtier", "courtier", "courtier"][i],
            name,
            19 + [0, 0, 1, -1, -1][i],
            48 + [-1, 1, -1, 0, -1][i],
        )
    add(17, "toad", "Кралска крастава жаба", 10, 58, 1.55)
    add(17, "courtier", "Vlonk", 12, 58)
    for i in range(2):
        add(19, "sentry", f"Наблюдател {i + 1}", i * 2 - 1, 44)
    return pieces


CAST = cast()
BOARD["preview"] = [
    {k: p[k] for k in ("cell", "miniature", "rotation", "size")}
    for p in CAST
    if not p.get("hidden")
]
