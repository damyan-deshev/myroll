"""The three storeys are non-overlapping on the plan so each has its own fog."""

import json

from backend.app import downfall, downfall_lake

KIND = "bavlorna-v1"
ART = next(
    a
    for a in json.loads((downfall.PACK / "manifest.json").read_text())["assets"]
    if a["id"] == "witchlight.downfall.cottage"
)
GRID = ART["grid"]
# Cells count east and south from the middle of a storey. The plan reads
# bottom to top, matching the digital reference. Distances are in 5 ft squares.
OFFSETS = [17, 0, -17]
HEIGHTS = [0, 2, 4]
# room, floor, inclusive rectangles. The exterior stair has a landing on each floor.
ROOMS = [
    (1, 1, -4, -6, 6, 4),
    (2, 1, -8, -4, -5, 2),
    (3, 1, 7, -5, 8, -4),
    (4, 1, 7, -2, 7, 0),
    (5, 1, 7, 1, 8, 3),
    (6, 1, -3, 5, 5, 6),
    (7, 2, -4, -6, -3, -3),
    (7, 2, -8, -2, -3, -2),
    (8, 2, -8, -7, -6, -3),
    (9, 2, -5, -6, -5, -3),
    (9, 2, -4, -6, -3, -6),
    (10, 2, -2, -7, 2, -1),
    (11, 2, 3, -6, 9, -3),
    (11, 2, 7, -7, 8, -7),
    (11, 2, 10, -5, 10, -4),
    (12, 2, 3, -2, 6, 1),
    (4, 2, 7, -2, 7, 1),
    (13, 2, 2, 2, 9, 7),
    (13, 2, 2, 0, 2, 1),
    (13, 2, -2, 6, 1, 6),
    (14, 2, 10, 3, 10, 6),
    (14, 2, 11, 3, 11, 3),
    (14, 2, 11, 5, 11, 5),
    (14, 2, 11, 6, 11, 6),
    (15, 2, -2, 0, 1, 5),
    (16, 2, -8, -1, -3, 3),
    (16, 2, -9, 0, -9, 2),
    (17, 2, -8, 4, -3, 6),
    (17, 2, -8, 7, -4, 7),
    (18, 3, -4, -4, 1, 3),
    (18, 3, 0, 4, 0, 4),
    (19, 3, 2, -4, 4, 3),
]
# Keep the arrival door and circulation space open while protecting built-ins.
BLOCKED = {
    1: {
        (1, -1),
        (-7, 1),
        (-8, -3),
        (-8, -2),
        (-8, -1),
        (-8, 0),
        (8, 2),
        (4, 4),
        (-1, 4),
        (4, -3),
        (0, -6),
        (-1, -6),
        (4, -6),
        (5, -6),
    },
    2: {
        (-7, -6),
        (-7, -5),
        (2, -6),
        (0, -4),
        (-6, 1),
        (-5, 1),
        (-7, 1),
        (-4, 1),
        (-6, 5),
        (-7, 5),
        (-6, 6),
        (-7, 6),
        (5, 4),
        (6, 4),
        (7, 4),
        (5, 0),
        (-2, 1),
        (-2, 2),
        (-2, 3),
        (1, 1),
        (1, 2),
        (1, 4),
        (9, 2),
    },
    3: {(-3, 2), (-2, 2), (1, -3), (4, -2), (4, 2), (2, 3)},
}


# Shared by the visual model and the sight solver. East / south owners.
DOORS = {
    "1/-5/-1/e",
    "1/6/-5/e",
    "1/6/-2/e",
    "1/6/2/e",
    "1/3/4/s",
    "2/-7/-3/s",
    "2/-5/-3/s",
    "2/-3/-3/e",
    "2/2/-3/e",
    "2/2/-1/s",
    "2/4/1/s",
    "2/7/1/s",
    "2/9/4/e",
    "2/1/3/e",
    "2/-4/3/s",
    "2/-3/6/e",
    "2/-9/1/e",
    "2/1/-1/s",
    "3/1/-1/e",
    "3/0/3/s",
}
WINDOWS = {
    "1/-9/-3/e",
    "1/-9/1/e",
    "1/2/-7/s",
    "1/-5/-5/e",
    "1/8/-4/e",
    "1/8/2/e",
    "1/0/4/s",
    "2/-7/-8/s",
    "2/0/-8/s",
    "2/7/-7/s",
    "2/9/-5/e",
    "2/-7/7/s",
    "2/5/7/s",
    "2/-9/-6/e",
    "2/9/2/e",
    "2/-6/-2/s",
    "3/0/-5/s",
    "3/4/0/e",
    "3/-5/0/e",
}


def _outside(x, z, n):
    return (
        n in (4, 6, 14)
        or (n == 11 and (x == 10 or z == -7))
        or (n == 16 and x == -9)
        or (n == 18 and z == 4)
    )


def edges(tiles):
    result = {}
    for (f, x, z), room in tiles.items():
        for dx, dz in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            nx, nz = x + dx, z + dz
            other = tiles.get((f, nx, nz))
            key = f"{f}/{min(x, nx)}/{min(z, nz)}/{'e' if dx else 's'}"
            if key in DOORS:
                result[key] = "door"
            elif key in WINDOWS:
                result[key] = "window"
            elif other != room and not (
                _outside(x, z, room) and (not other or _outside(nx, nz, other))
            ):
                result[key] = "wall"
    return result


def house_sight(tiles, boundaries):
    """Each floor has its own strip in the unfolded overhead plan."""
    w, h = GRID["cols"], GRID["rows"]
    walls = []
    for key, style in boundaries.items():
        f, x, y, side = key.split("/")
        x = int(x) + w // 2
        y = int(y) + h // 2 + OFFSETS[int(f) - 1]
        walls.append(
            {
                "x": x + (side == "e"),
                "y": y + (side == "s"),
                "end_x": x + 1,
                "end_y": y + 1,
                "key": key,
                "kind": style,
            }
        )
    return {
        "walls": walls,
        "storeys": [
            [0, h // 2 + offset - 8, w, h // 2 + offset + 9, f]
            for f, offset in enumerate(OFFSETS, 1)
        ],
        "floor_fill": [
            [w // 2 + x, h // 2 + y + OFFSETS[f - 1], HEIGHTS[f - 1]]
            for f, x, y in tiles
        ],
    }


def layout():
    tiles = {}
    for room, floor, x0, z0, x1, z1 in ROOMS:
        for x in range(x0, x1 + 1):
            for z in range(z0, z1 + 1):
                tiles[floor, x, z] = room
    cells = []
    for (floor, x, z), room in tiles.items():
        h = HEIGHTS[floor - 1]
        if floor == 1 and -2 <= x <= 4 and -4 <= z <= 2:
            h = -0.18
        if room == 4:
            h = (0.18 + 0.32 * (z + 2)) if floor == 1 else (1.14 + 0.27 * (z + 2))
        if room == 14 and x == 11:
            h = 1.6
        if (x, z) not in BLOCKED[floor]:
            cells.append(
                {
                    "x": x,
                    "y": -z - OFFSETS[floor - 1],
                    "z": round(h, 2),
                    "on": f"B{room}",
                    "level": floor,
                    "next": [],
                }
            )
    # The plank walk past B6 extends through the mud to the southern approach.
    # Append (rather than reorder) so existing miniature indices stay valid.
    for z in (7, 8):
        cells.append(
            {
                "x": 3,
                "y": -z - OFFSETS[0],
                "z": 0.008,
                "on": "B6",
                "level": 1,
                "next": [],
            }
        )
    boundaries = edges(tiles)
    return {
        **downfall.BOARD,
        "sight": house_sight(tiles, boundaries),
        "id": KIND,
        "map": ART["id"],
        "grid": GRID,
        "source": ART["checksum"]["sha256"],
        "cells": cells,
        "angle": 4,
        "house": {
            "edges": boundaries,
            "offsets": OFFSETS,
            "heights": HEIGHTS,
            "tiles": [[f, x, z, n] for (f, x, z), n in tiles.items()],
        },
        "labels": {f"B{n}": f"B{n}" for n in range(1, 20)},
    }


BOARD = layout()
CELL = {(c["x"], c["y"]): i for i, c in enumerate(BOARD["cells"])}


def cast():
    pieces = []

    def add(room, model, name, x, z, size=0.75, hidden=False, turn=0):
        floor = 1 if room <= 6 else 2 if room <= 17 else 3
        cell = CELL[x, -z - OFFSETS[floor - 1]]
        pieces.append(
            {
                "miniature": model,
                "name": f"B{room} · {name}",
                "cell": cell,
                "color": "#b9a15e",
                "size": size,
                "rotation": turn % 360,
                "hidden": hidden,
            }
        )

    add(1, "hat", "Darkmantle", 6, -6, 0.68)
    add(1, "ooze", "Желатинов цилиндър", 1, 0, 1.05, True)
    add(1, "pad", "Лилия", -1, 2, 1.16)
    add(2, "flies", "Мухи в сандъка", -7, -3, 0.64, True)
    add(4, "wasps", "Оси", 7, 0, 0.68, True)
    add(5, "dragon", "Sir Talavar · при пленяване", 8, 1, 0.62, True)
    for i, x in enumerate([-3, -1, 5]):
        add(6, "frogs", f"Жаби {i + 1}", x, 6, 0.83)
    add(10, "bavlorna", "Bavlorna Blightstraw", -1, -4, 0.95, turn=66)
    add(10, "charm", "Charm", 1, -4, 0.85, turn=-62)
    for i, (room, x, z) in enumerate(
        [
            (10, -1, -5),
            (10, -1, -3),
            (16, -4, -1),
            (16, -4, 3),
            (6, -2, 5),
            (6, 0, 5),
            (6, 3, 5),
        ]
    ):
        add(room, "lornling", f"Lornling {i + 1}", x, z, 0.48, i >= 2)
    add(10, "gloam", "Gloam", -2, -5, 0.68, True)
    for i, (x, z) in enumerate(
        [(4, -6), (7, -6), (9, -5), (8, -4), (6, -3), (4, -3), (5, -5)]
    ):
        add(11, "bird", f"Пратеник {i + 1}", x, z, 0.68, True, i * 57)
    add(13, "chef", "Bloody Toes", 5, 3, 0.8)
    add(13, "vulture", "Лешояд 1", 7, 3, 0.75, turn=50)
    add(13, "vulture", "Лешояд 2", 6, 5, 0.75, turn=-90)
    add(14, "satyr", "Vansel", 11, 5, 0.71)
    add(15, "campestri", "Campestri", 1, 3, 0.52, True)
    add(16, "flies", "Мухи над трапезата", -5, 0, 0.56)
    add(18, "wisp", "Блуждаещ огън", 0, 0, 0.8)
    for i, (x, z) in enumerate([(-4, -3), (-4, 2), (-1, 2), (1, 1)]):
        add(18, "twig", f"Изсъхнало растение {i + 1}", x, z, 0.74, turn=i * 80)
    add(19, "shadow", "Сянката на Charm", 3, -2, 0.75, True)
    add(19, "mannequin", "Манекен с шлем", 2, 1, 0.79)
    add(19, "fallen", "Издъхващ lornling", 3, 2, 0.49, turn=37)
    add(19, "skull", "Главата на Кратунчо", 3, -4, 0.73)
    return pieces


CAST = cast()
BOARD["preview"] = [
    {k: p[k] for k in ("cell", "miniature", "rotation", "size")}
    for p in CAST
    if not p["hidden"]
]

# GM controls which threshold is used. Exterior point, then interior landing.
# Additional windows let a flying or climbing party bypass the normal approaches.
PASSAGES = {
    "hatch": ((16, 26), (1, 0, 4)),
    "south": ((18, 26), (1, 3, 7)),
    "D4": ((11, 15), (1, -4, -5)),
    "D11": ((21, 15), (1, 7, -4)),
    "D13": ((20, 26), (1, 5, 5)),
    "D19": ((12, 26), (1, -3, 5)),
    "stairs": ((21, 20), (1, 7, -2)),
    "west": ((11, 20), (1, -8, 1)),
    "north": ((17, 15), (1, 2, -6)),
    "study": ((16, 15), (2, 0, -7)),
    "guest": ((11, 16), (2, -7, -7)),
    "yon": ((19, 15), (2, 7, -7)),
    "thither": ((21, 17), (2, 10, -4)),
    "cages": ((21, 23), (2, 10, 4)),
    "dining": ((11, 19), (2, -9, 1)),
    "still": ((12, 25), (2, -6, 7)),
    "kitchen": ((19, 25), (2, 6, 7)),
    "attic": ((16, 26), (3, 0, 4)),
    "bedroom": ((14, 15), (3, 0, -4)),
    "hoard": ((21, 19), (3, 4, 0)),
}


def landing(kind, passage, occupied):
    outside, (floor, x, z) = PASSAGES[passage]
    if kind == KIND:
        board = BOARD
        y = -z - OFFSETS[floor - 1]
    else:
        board = downfall_lake.BOARD
        x = outside[0] - downfall_lake.OX
        y = downfall_lake.OZ - outside[1]
    cells = board["cells"]
    origin = (CELL if kind == KIND else downfall_lake.CELL)[x, y]

    def rank(i):
        c = cells[i]
        return (
            c["on"] != cells[origin]["on"],
            (c["x"] - x) ** 2 + (c["y"] - y) ** 2,
            i,
        )

    return min(
        (
            i
            for i, c in enumerate(cells)
            if i not in occupied
            and (c["level"] == floor if kind == KIND else c["on"] == "cottage")
            and max(abs(c["x"] - x), abs(c["y"] - y)) <= 3
        ),
        key=rank,
        default=None,
    )
