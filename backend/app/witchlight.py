"""Hand-staged miniatures and elevations. Shared with the plan exporter."""

import json
from itertools import pairwise
from math import ceil, hypot
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2] / "bundled"
JOURNEY = json.loads((ROOT / "terrain/witchlight/journey.json").read_text())
CHARACTERS = json.loads((ROOT / "terrain/witchlight/cast.json").read_text())
BG = json.loads((ROOT / "terrain/witchlight/bg.json").read_text())
BY_FIGURE = {(v["label"], v["sculpt"]): k for k, v in CHARACTERS.items()}
PACK = ROOT / "asset_packs/witchlight-journey-v1"
SHELLS = [
    "#db7195",
    "#508ac4",
    "#9164bb",
    "#81ad54",
    "#e8bc4e",
    "#df812f",
    "#c33732",
    "#3d3641",
]


def grid_for(b):
    return {
        "cols": b["cols"],
        "rows": b["rows"],
        "type": "square",
        "feetPerCell": 10 if b["page"] in (139, 181, 206, 228) else 5,
        "pxPerCell": 40,
        "offsetX": 0,
        "offsetY": 0,
    }


def layout(key, b):
    grid = grid_for(b)
    pads = {p["id"]: p for p in b["points"]}
    cells = []
    # Sample walkways once. A miniature and the plan use the same tread heights.
    steps = {}
    for path in b["paths"]:
        route = [pads[k] for k in path.split("-")]
        for a, d in pairwise(route):
            dx, dz = d["x"] - a["x"], d["z"] - a["z"]
            count = max(1, ceil(hypot(dx, dz) * 3))
            for n in range(count + 1):
                u = n / count
                x, z = round(a["x"] + dx * u), round(a["z"] + dz * u)
                steps[x, z] = round(a["h"] * (1 - u) + d["h"] * u, 2)
    labels = {k: p["label"] for k, p in pads.items()}
    for j in range(grid["rows"]):
        for i in range(grid["cols"]):
            x = i - grid["cols"] // 2
            z = j - grid["rows"] // 2

            def ratio(p, x=x, z=z):
                dx, dz = abs(x - p["x"]), abs(z - p["z"])
                if "d" in p and p["r"] != p["d"]:
                    return max(dx / (p["r"] + 0.38), dz / (p["d"] + 0.38))
                return hypot(dx, dz) / (p["r"] + 0.35)

            p = min(pads.values(), key=ratio)
            h = p["h"] if ratio(p) <= 1 else steps.get((x, z), 0)
            cells.append(
                {
                    "x": x,
                    "y": -z,
                    "z": h,
                    "level": int(h > 0),
                    "on": p["id"],
                    "next": [],
                }
            )
    public = [
        {k: v for k, v in p.items() if k not in ("label", "cast", "page", "link")}
        for p in pads.values()
    ]
    return {
        "id": f"witch-{key}-v1",
        "map": "witchlight." + key,
        "grid": grid,
        "angle": 0,
        "placement": "lift",
        "cells": cells,
        "surfaces": [],
        "rope": [],
        "positions": {},
        "labels": labels,
        "realm": {
            "style": b["style"],
            "overview": b["overview"],
            "points": public,
            "paths": b["paths"],
        },
    }


def nearest(board, p, occupied, x, z):
    cells = board["cells"]

    def rank(i):
        c = cells[i]
        return ((c["x"] - x) ** 2 + (c["y"] + z) ** 2, i)

    return min(
        (
            i
            for i in range(len(cells))
            if i not in occupied and cells[i]["on"] == p["id"]
        ),
        key=rank,
    )


def compile_board(key, b, art):
    board = layout(key, b)
    board["source"] = art["checksum"]["sha256"]
    xy = {(c["x"], c["y"]): i for i, c in enumerate(board["cells"])}
    cast = []
    # Leave set pieces, thresholds and the centre of each performance space open.
    used = {xy[p["x"], -p["z"]] for p in b["points"]}
    for p in b["points"]:
        for j, spec in enumerate(p.get("cast", [])):
            role, name = spec.lstrip("!").split(":", 1)
            color = ["#DAAC67", "#9398B4", "#79B1A2", "#C88276"][len(cast) % 4]
            x, z = p["x"], p["z"] + min(2, p.get("d", p["r"]))
            if p["id"] == "C14" and role == "snail":
                n = int(name[0]) - 1
                color = SHELLS[n]
                x, z = p["x"] + n % 4 - 2, p["z"] + n // 4 + 2
            if p["id"] == "C14" and role == "goblin":
                x, z = p["x"] + 3, p["z"] + j
            if p["id"] == "M2":
                if j >= 10:
                    row, col = divmod(j - 10, 9)
                    x, z = p["x"] + col - 4, p["z"] + row + 1
                else:
                    x, z = p["x"] + j % 5 - 2, p["z"] - 1 - j // 5
            cell = nearest(board, p, used, x, z)
            used.add(cell)
            cast.append(
                {
                    "name": name,
                    "miniature": role,
                    "color": color,
                    "rotation": (j * 37 + 18) % 70 - 35,
                    "size": 1.48
                    if role in ("wyrm", "owl")
                    else 0.61
                    if role in ("child", "sprite", "mouse")
                    else 0.81,
                    "cell": cell,
                    "hidden": spec.startswith("!"),
                }
            )
    for t in cast:
        t["rotation"] %= 360
    board["preview"] = [
        {k: t[k] for k in ("miniature", "cell", "size", "rotation")}
        for t in cast
        if not t["hidden"]
    ]
    return SimpleNamespace(
        KIND=board["id"], BOARD=board, ART=art, GRID=board["grid"], CAST=cast, CELL=xy
    )


def load():
    assets = {
        a["id"]: a for a in json.loads((PACK / "manifest.json").read_text())["assets"]
    }
    return [compile_board(k, b, assets["witchlight." + k]) for k, b in JOURNEY.items()]
