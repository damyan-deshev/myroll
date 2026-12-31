"""Bake private, editable sight geometry for all current layouts, independently of play."""

import argparse
import base64
import hashlib
import json
import math
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

from PIL import Image, ImageFilter

from backend.app.sight_art import SAMPLES, strokes, trace_file

ROOT = Path(__file__).resolve().parents[2]
TERRAIN = ROOT / "bundled/terrain"
OUT = TERRAIN / "sight-v1.json"
FRONT = ROOT / "frontend"

# Opaque core dimensions relative to the rendered scale, before the plinth,
# leaves, flame, glass and moving ornaments. Tiny objects can be seen over.
CORES = {
    "tree": (0.32, 0.32, 1.83),
    "rock": (0.92, 0.92, 0.95),
    "pillar": (0.49, 0.49, 1.78),
    "bone": (0.49, 0.49, 1.78),
    "crate": (0.54, 0.51, 1.11),
    "tower": (0.81, 0.81, 2.23),
    "tent": (1.08, 1.08, 1.12),
    "furnace": (0.58, 0.58, 1.87),
    "mast": (0.18, 0.18, 2),
    "crystal": (0.27, 0.29, 1.66),
    "vial": (0.56, 0.56, 1.46),
}
TRANSPARENT = {"orb", "beacon", "torch", "mushroom", "flower"}
INDOORS = {
    "stone_complex",
    "house_floor",
    "small_chamber",
    "tavern_night",
    "rooftops_fog",
}


def picture(job):
    kind, file, source, cols, rows, family = job
    if hashlib.sha256(file.read_bytes()).hexdigest() != source:
        raise ValueError(f"{kind}: updated artwork needs an updated plan")
    return kind, trace_file(file, source, cols, rows, family in INDOORS)


def sections(board, raw):
    w, h = board["grid"]["cols"], board["grid"]["rows"]
    floors = sorted(float(z) for z in raw)
    for z, bits in raw.items():
        floor = float(z)
        mask = Image.frombytes("L", (SAMPLES * w, SAMPLES * h), base64.b64decode(bits))
        # Join the inside and outside of a thin wall. Keep real passages.
        data = bytearray(
            mask.filter(ImageFilter.MaxFilter(3))
            .filter(ImageFilter.MinFilter(3))
            .tobytes()
        )
        for y in range(mask.height):
            data[y * mask.width] = data[(y + 1) * mask.width - 1] = 0
        data[: mask.width] = data[-mask.width :] = bytes(mask.width)
        ceiling = next((v for v in floors if v > floor + 1.0), floor + 1.8)
        for seg in strokes(data, *mask.size, w, h, geometry=True):
            yield [*seg, floor, min(floor + 1.8, ceiling - 0.1)]


def cutaways(rims):
    # The renderer lowers parapets towards the camera. Join collinear edges,
    # leaving the gaps it cut out where the authored trails enter.
    segments = {}
    for x, y, u, v, z in rims:
        vertical = x == u
        key = (vertical, x if vertical else y, y if vertical else x)
        segments[key] = max(z, segments.get(key, 0))
    runs = sorted((vert, line, z, start) for (vert, line, start), z in segments.items())
    for (vert, line, z), group in groupby(runs, key=lambda v: v[:3]):
        start = end = None
        for _, _, _, a in group:
            if end != a or a - start >= 4:
                if start is not None:
                    yield (
                        [line, start, line, end, 0, z + 1.6]
                        if vert
                        else [start, line, end, line, 0, z + 1.6]
                    )
                start = a
            end = a + 1
        if start is not None:
            yield (
                [line, start, line, end, 0, z + 1.6]
                if vert
                else [start, line, end, line, 0, z + 1.6]
            )


def solids(raw):
    for x, y, w, low, high in raw["columns"]:
        yield [x, y, w, w, low, high]
    for name, x, y, s in raw["sites"]:
        if name in TRANSPARENT:
            continue
        width, depth, height = CORES[name]
        yield [x, y, round(width * s, 3), round(depth * s, 3), 0, round(height * s, 3)]


def geometry(layouts, glbs):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp)
        inputs = {}
        for kind, b in layouts.items():
            item = {
                k: b[k]
                for k in (
                    "grid",
                    "realm",
                    "cells",
                    "style",
                    "sites",
                    "id",
                    "relief",
                    "surfaces",
                    "crown",
                    "boss",
                    "crawl",
                )
                if k in b
            }
            if kind in glbs:
                item["glb"] = str(glbs[kind])
            elif "realm" not in b and "sites" not in b:
                raise ValueError(
                    f"{kind}: supply sight metadata, a GLB, or a supported scene builder"
                )
            inputs[kind] = item
        (path / "layout.json").write_text(json.dumps(inputs))
        subprocess.run(
            [
                "node",
                "scripts/bake-sight.mjs",
                path / "layout.json",
                path / "slices.json",
                path / "geometry.mjs",
            ],
            cwd=FRONT,
            check=True,
        )
        return json.loads((path / "slices.json").read_text())


def freeze(check=False):
    from backend.app import terrain

    # Bespoke maps with explicit walls are already authoritative.
    boards = {k: b for k, b in terrain.LAYOUTS.items() if not b.get("sight")}
    glbs = {
        k: FRONT / "public/terrain" / k / "terrain.glb.gz"
        for k in boards
        if (FRONT / "public/terrain" / k / "terrain.glb.gz").is_file()
    }
    models = geometry(boards, glbs)
    if models.keys() != boards.keys():
        raise ValueError(f"Missing or outdated models: {models.keys() ^ boards.keys()}")
    arts = {}
    for manifest in sorted((ROOT / "bundled/asset_packs").glob("*/manifest.json")):
        for a in json.loads(manifest.read_text())["assets"]:
            arts[a["id"], a["checksum"]["sha256"]] = (
                manifest.parent / a["file"],
                a.get("categoryKey", "").split(".")[-1],
            )
    jobs = []
    pictures = {}
    for kind, b in boards.items():
        if kind in glbs or b.get("realm") or b.get("relief"):
            continue
        file, family = arts[b["map"], b["source"]]
        jobs.append(
            (kind, file, b["source"], b["grid"]["cols"], b["grid"]["rows"], family)
        )
    with ProcessPoolExecutor(max_workers=4) as pool:
        for kind, lines in pool.map(picture, jobs, chunksize=8):
            pictures[boards[kind]["source"]] = lines
    records = {}
    for key, model in models.items():
        b = boards[key]
        body = {
            "source": b["source"],
            "solids": list(solids(model)),
            "lines": [*sections(b, model["sections"]), *cutaways(model["rims"])],
        }
        for item in body["solids"] + body["lines"]:
            if not all(map(math.isfinite, item)) or item[4] >= item[5]:
                raise ValueError((key, item))
        if not any(
            (body["lines"], body["solids"], pictures.get(b["source"]), b.get("relief"))
        ):
            if not any(c["z"] > 0 for c in b["cells"]):
                raise ValueError(f"{key}: verify open ground and mark it explicitly")
            body["open"] = True
            print(f"{key}: only elevated platforms")
        records[key] = body

    def encoded(data):
        return (
            "{\n"
            + ",\n".join(
                json.dumps(k) + ":" + json.dumps(v, separators=(",", ":"))
                for k, v in sorted(data.items())
            )
            + "\n}"
        )

    text = '{"art":' + encoded(pictures) + ',\n"models":' + encoded(records) + "}\n"
    if check:
        if not OUT.exists() or OUT.read_text() != text:
            raise SystemExit("Stale sight geometry. Run python -m scripts.atlas.sight")
    else:
        with tempfile.NamedTemporaryFile("w", dir=OUT.parent, delete=False) as f:
            f.write(text)
        Path(f.name).chmod(0o644)
        Path(f.name).replace(OUT)
    print(
        f"{len(pictures)} drawings, {len(records)} models, {len(terrain.LAYOUTS) - len(records)} authored plans, {len(terrain.LAYOUTS)} layouts"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    freeze(parser.parse_args().check)
