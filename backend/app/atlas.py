"""Compile the authored tile footprints into a shared movement and drawing graph."""
from __future__ import annotations

import itertools
import math

DIRECTIONS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
RISE = 2.5


def contains(shape: list[float], x: float, y: float) -> bool:
    if len(shape) == 3:
        return math.hypot(shape[0] - x, shape[1] - y) < shape[2]
    if len(shape) == 4:
        return shape[0] <= x < shape[2] and shape[1] <= y < shape[3]
    # Even-odd fill of a polygon, sampled at the centre of each square.
    inside = False
    a, b = shape[-2:]
    for c, d in zip(shape[::2], shape[1::2]):
        if (b > y) != (d > y) and x < a + (c - a) * (y - b) / (d - b):
            inside = not inside
        a, b = c, d
    return inside


def compile_board(plan: dict) -> dict:
    grid = plan["grid"]
    w, h = grid["cols"], grid["rows"]
    floors = [plan["land"]] + [deck["tiles"] for deck in plan["decks"]]
    labels = {"court": "Терен"}
    cells, index, runs = [], {}, []
    blocked = [tuple(shape) for shape in plan["holes"]]
    blocked.extend((x, y, .49 * s + .31) for _, x, y, s in plan["sites"])
    stairs = {}
    for level, deck in enumerate(plan["decks"], 1):
        labels[f"deck{level}"] = deck["title"]
        labels[f"stair{level}"] = f"Стълби към {deck['title'].lower()}"
        for x, y, direction, width in deck["stairs"]:
            dx, dy = DIRECTIONS[direction]
            for lane in range(width):
                path = [(x + abs(dy) * lane + i * dx, y + abs(dx) * lane + i * dy) for i in range(6)]
                for i, point in enumerate(path[1:-1], 1):
                    if (level, *point) in stairs:
                        raise ValueError(f"Stair overlap at {point}")
                    stairs[level, *point] = RISE * level - i * .5
                runs.append((level, path))

    def add(level, x, y, z, support):
        index[level, x, y] = len(cells)
        cells.append({"x": x + .5 - w / 2, "y": h / 2 - y - .5, "z": z, "level": level, "on": support, "next": []})

    for level, shapes in enumerate(floors):
        for y in range(h):
            for x in range(w):
                point = x + .5, y + .5
                if not any(contains(shape, *point) for shape in shapes):
                    continue
                if level == 0 and any(contains(shape, *point) for shape in blocked):
                    continue
                if (level, x, y) in stairs:
                    raise ValueError(f"Stair cuts through its own landing at {level, x, y}")
                # No standing room under the lower treads.
                if stairs.get((level + 1, x, y), math.inf) - level * RISE < 2:
                    continue
                add(level, x, y, level * RISE, f"deck{level}" if level else "court")
    for (level, x, y), i in index.items():
        for dx, dy in DIRECTIONS.values():
            j = index.get((level, x + dx, y + dy))
            if j is not None:
                cells[i]["next"].append(j)
    for (level, x, y), z in stairs.items():
        add(level, x, y, z, f"stair{level}")
    entrances = set()
    for level, path in runs:
        # A staircase connects at its ends only, even when it passes a neighbouring ledge.
        chain = [index[level, *p] for p in path[:-1]] + [index[level - 1, *path[-1]]]
        entrances.update((chain[0], chain[-1]))
        for i, j in itertools.pairwise(chain):
            cells[i]["next"].append(j)
            cells[j]["next"].append(i)

    # Keep walkways and all entrances usable with the four pieces in place.
    def connected(blockers):
        todo = [next(i for i in range(len(cells)) if i not in blockers)]
        seen = set(blockers)
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                todo.extend(cells[i]["next"])
        return len(seen) == len(cells)

    positions = {}
    top = len(floors) - 1
    boss = plan.get("boss", False)
    for name, level, u, v in (("azure", 0, .45, .74), ("wolf", 0, .64, .69),
                              ("red", top if boss else 1, .5 if boss else .32, .44),
                              ("chest", max(1, top // 2) if boss else top, .68, .39)):
        choices = []
        for (height, x, y), i in index.items():
            if height != level or i in entrances or i in positions.values() or cells[i]["on"].startswith("stair"):
                continue
            score = (int((level + 1, x, y) in index) * 6 + max(0, 3 - len(cells[i]["next"])) * 3
                     + math.hypot(x + .5 - w * u, y + .5 - h * v))
            choices.append((score, i))
        for _, i in sorted(choices):
            blocked_cells = {*positions.values(), i}
            if connected(blocked_cells) and all(any(j not in blocked_cells for j in cells[k]["next"])
                                                for k in blocked_cells):
                positions[name] = i
                break
        else:
            raise ValueError(f"No open start for {name} in {plan['map']}")

    return dict(map=plan["map"], source=plan["source"], grid=grid, angle=plan["angle"],
                style=plan["style"], sites=plan["sites"], labels=labels, positions=positions,
                cells=cells, rope=[], surfaces=[],
                **{k: plan[k] for k in ("boss", "crawl", "crown") if k in plan})
