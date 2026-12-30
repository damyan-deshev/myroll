"""An outdoor board has one support per square, including the top of each outcrop."""

from backend.app.atlas import DIRECTIONS, contains

NAMES = {
    "rock": "Камък",
    "ledge": "Скала",
    "stump": "Пън",
    "log": "Повален ствол",
    "shelf": "Каменна тераса",
}


def compile_relief(plan: dict, base: dict) -> dict:
    grid = base["grid"]
    w, h = grid["cols"], grid["rows"]
    if plan["source"] != base["source"]:
        raise ValueError(f"Relief artwork mismatch for {base['map']}")
    labels = {
        "court": "Терен",
        **{"relief-" + name: title for name, title in NAMES.items()},
    }
    raised = {}
    for kind, x, y, z in plan["perches"]:
        if kind not in NAMES or z not in (0.5, 1, 1.5, 2) or (x, y) in raised:
            raise ValueError(f"Invalid relief at {x}, {y}")
        raised[x, y] = ("relief-" + kind, z)

    cells, by_xy = [], {}
    for y in range(h):
        for x in range(w):
            if not any(contains(rect, x + 0.5, y + 0.5) for rect in plan["land"]):
                continue
            support, z = raised.get((x, y), ("court", 0))
            by_xy[x, y] = len(cells)
            cells.append(
                {
                    "x": x + 0.5 - w / 2,
                    "y": h / 2 - y - 0.5,
                    "z": z,
                    "level": int(z > 0),
                    "on": support,
                    "next": [],
                }
            )
    if not raised or not raised.keys() <= by_xy.keys():
        raise ValueError(f"Unsupported outcrop on {base['map']}")
    for (x, y), i in by_xy.items():
        for dx, dy in DIRECTIONS.values():
            j = by_xy.get((x + dx, y + dy))
            if j is not None and abs(cells[i]["z"] - cells[j]["z"]) <= 1:
                cells[i]["next"].append(j)

    # Place the lookout on stone, with an unoccupied ascent on every route.
    def connected(blocked):
        todo = [next(i for i in range(len(cells)) if i not in blocked)]
        seen = set(blocked)
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                todo.extend(cells[i]["next"])
        return len(seen) == len(cells) and all(
            set(cells[i]["next"]) - blocked for i in blocked
        )

    positions = {}
    for model, u, v in (
        ("red", 0.61, 0.39),
        ("azure", 0.4, 0.63),
        ("wolf", 0.58, 0.72),
        ("chest", 0.74, 0.47),
    ):
        choices = [
            ((x - w * u) ** 2 + (y - h * v) ** 2, i)
            for (x, y), i in by_xy.items()
            if bool(cells[i]["z"]) == (model == "red") and i not in positions.values()
        ]
        for _, i in sorted(choices):
            if connected({*positions.values(), i}):
                positions[model] = i
                break
        else:
            raise ValueError(f"No reachable start for {model} in {base['map']}")
    return {
        "map": base["map"],
        "source": base["source"],
        "grid": grid,
        "angle": plan["angle"],
        "style": plan["style"],
        "sites": plan["sites"],
        "labels": labels,
        "positions": positions,
        "cells": cells,
        "rope": [],
        "surfaces": [],
        "relief": True,
        "landscape": plan["landscape"],
    }
