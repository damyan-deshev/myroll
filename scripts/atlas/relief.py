"""Bake low relief on natural, open-air maps. Run with python -m scripts.atlas.relief."""

import argparse
import json
import math
import random

from backend.app.relief import compile_relief
from scripts.atlas.build import ATLAS, PACK, components, rectangles, sample

LANDSCAPES = {
    "forest_road": ("forest", "wild"),
    "fey_clearing": ("glade", "fey"),
    "giant_flower_court": ("garden", "fey"),
    "waterfall_cliff_crossing": ("cliff", "wild"),
    "shipwreck_beach": ("beach", "port"),
}


def outline(landscape, rng):
    # The first face of each outcrop is a climbable step.
    ridge = [(0, 0, 1), (1, 0, 1.5), (1, 1, 1.5), (2, 0, 1), (2, 1, 0.5)]
    high = [
        (0, 0, 0.5),
        (1, 0, 1),
        (1, 1, 1.5),
        (2, 1, 2),
        (2, 2, 2),
        (3, 2, 1),
        (2, 0, 1),
    ]
    shelf = [(0, 0, 0.5), (1, 0, 1), (2, 0, 1), (1, 1, 1), (2, 1, 1)]
    log = [(n, 0, 0.5) for n in range(rng.randint(2, 4))]
    rock = [(0, 0, 1)]
    stump = [(0, 0, rng.choice([0.5, 1]))]
    features = [
        ("rock", rock),
        ("ledge", high if landscape == "cliff" or rng.random() < 0.42 else ridge),
    ]
    if landscape in ("cliff", "beach"):
        features.extend([("shelf", shelf), ("rock", rock), ("log", log)])
    else:
        features.extend(
            [
                ("stump", stump),
                ("log", log),
                rng.choice([("stump", stump), ("shelf", shelf), ("rock", rock)]),
            ]
        )
    if landscape == "forest":
        features.append(("rock", rock))
    return features


def choose(asset, base):
    w, h = base["grid"]["cols"], base["grid"]["rows"]
    landscape, style = LANDSCAPES[asset["categoryKey"].split(".")[-1]]
    if "Moonlit" in asset["title"]:
        style = "moon"
    metrics = sample(asset)
    rng = random.Random("relief-" + base["source"])
    # Discard deep water, disconnected islets and the printed edge.
    field = {
        (x, y)
        for x in range(1, w - 1)
        for y in range(1, h - 1)
        if metrics[y][x][0] < 0.44 and metrics[y][x][3] < 0.70
    }
    if landscape == "cliff":
        # Keep the headwall, pool and the rock face along the left bank scenic.
        field = {(x, y) for x, y in field if x >= 2 and (x >= 6 or y >= 5)}
    land = components(field)[0]
    for _ in range(20):
        perches = []
        sites = []
        taken = set()
        floor = land.copy()
        for kind, stamps in outline(landscape, rng):
            mx, my = rng.choice((-1, 1)), rng.choice((-1, 1))
            shape = [(mx * u, my * v, z) for u, v, z in stamps]
            if rng.randrange(2):
                shape = [(v, u, z) for u, v, z in shape]

            def score(pt, shape=shape, kind=kind, floor=floor, taken=taken):
                x, y = pt
                pts = [(x + u, y + v) for u, v, _ in shape]
                if not floor.issuperset(pts) or any(
                    math.dist(a, b) < 3.15 for a in pts for b in taken
                ):
                    return -math.inf
                if any(not (1 < a < w - 2 and 1 < b < h - 2) for a, b in pts):
                    return -math.inf

                def detail(a, b):
                    *_, contrast, green, red = metrics[b][a]
                    return contrast + (
                        0.26 * red if kind in ("log", "stump") else -0.26 * green
                    )

                return sum(detail(a, b) for a, b in pts) / len(pts) + rng.uniform(0, 20)

            ranking = [(score(pt), pt) for pt in sorted(floor)]
            value, (x, y) = max(ranking)
            if value == -math.inf:
                continue
            for u, v, z in shape:
                perches.append([kind, x + u, y + v, z])
                taken.add((x + u, y + v))
        # Reserve bases only. Leave sight lines open across the centre.
        count = {"beach": 2, "forest": 8, "glade": 5, "garden": 6, "cliff": 3}[
            landscape
        ]
        for j in range(count):

            def score_tree(pt, taken=taken):
                x, y = pt
                *_, light, contrast, green, _ = metrics[y][x]
                if (
                    min(math.dist(pt, q) for q in taken) < 2.36
                    or min(x, y, w - 1 - x, h - 1 - y) > 4
                ):
                    return -math.inf
                return green * 0.8 - light * 0.25 + contrast + rng.uniform(0, 26)

            best = max((score_tree(pt), pt) for pt in sorted(floor))
            if best[0] == -math.inf:
                break
            x, y = best[1]
            kind = (
                "flower"
                if landscape == "garden" and j % 2 == 0
                else "mushroom"
                if landscape == "glade" and j % 2
                else "tree"
            )
            sites.append([kind, x + 0.5, y + 0.5, round(rng.uniform(0.65, 1.01), 2)])
            taken.add((x, y))
            floor.remove((x, y))
        main = components(floor)[0]
        if len(perches) < 6 or not main.issuperset((x, y) for _, x, y, _ in perches):
            continue
        plan = {
            "source": base["source"],
            "landscape": landscape,
            "style": style,
            "angle": rng.randint(-12, 12),
            "land": rectangles(main),
            "perches": perches,
            "sites": sites,
        }
        try:
            compile_relief(plan, base)
        except ValueError:
            continue
        return plan
    raise ValueError("Unreachable relief on " + asset["id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    bases = {
        p["map"]: (key, p)
        for f in ("plans", "expansion", "collection")
        for key, p in json.loads((ATLAS / (f + ".json")).read_text()).items()
    }
    output = {}
    for asset in json.loads((PACK / "manifest.json").read_text())["assets"]:
        if asset["categoryKey"].split(".")[-1] not in LANDSCAPES:
            continue
        key, base = bases[asset["id"]]
        if "waterfall_cliff_crossing" not in asset["categoryKey"] and (
            base.get("boss") or len(base["decks"]) > 2
        ):
            continue
        output[key] = choose(asset, base)
    path = ATLAS / "relief.json"
    content = (
        "{\n"
        + ",\n".join(
            "  " + json.dumps(k) + ": " + json.dumps(v) for k, v in output.items()
        )
        + "\n}\n"
    )
    if args.check:
        if path.read_text() != content:
            parser.error("Saved relief differs from the original terrain")
    else:
        path.write_text(content)
    from scripts.atlas.sight import freeze
    freeze(args.check)
    print(
        len(output),
        "outdoor boards,",
        sum(len(plan["perches"]) for plan in output.values()),
        "raised squares",
    )


if __name__ == "__main__":
    main()
