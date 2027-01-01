"""Resolve the old authored boards once, including geometry derived from artwork."""

import json
import sys
from pathlib import Path

from backend.app import bavlorna, sight_geometry, terrain, witchlight


def export(out):
    out.mkdir(parents=True, exist_ok=True)
    for k, b in terrain.DOWNFALL.items():
        area = {
            terrain.downfall.KIND: "bridge",
            terrain.downfall_lake.KIND: "lake",
            bavlorna.KIND: "house",
        }.get(k, k[6:-3])
        sight = {
            **b.BOARD.get("sight", {}),
            "walls": [w._asdict() for w in sight_geometry.architecture(k)],
        }
        cast = [
            {**p, "actor": witchlight.BY_FIGURE.get((p["name"], p["miniature"]))}
            for p in b.CAST
        ]
        passages = {}
        if area in ("lake", "house"):
            dest = bavlorna.KIND if area == "lake" else terrain.downfall_lake.KIND
            for key in bavlorna.PASSAGES:
                taken = set()
                slots = []
                while (index := bavlorna.landing(dest, key, taken)) is not None and len(
                    slots
                ) < 25:
                    assert index not in taken
                    slots.append(index)
                    taken.add(index)
                passages[key] = {
                    "target": "house" if area == "lake" else "lake",
                    "cells": slots,
                }
        row = {
            "layout": {**b.BOARD, "sight": sight},
            "cast": cast,
            "art": b.ART,
            "passages": passages,
        }
        (out / (area + ".json")).write_text(
            json.dumps(row, ensure_ascii=False, allow_nan=False)
        )


if __name__ == "__main__":
    export(Path(sys.argv[1]))
