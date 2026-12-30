"""Build the standalone, read-only MyRoll atlas from an exported map catalog."""

import argparse
import gzip
import json
import shutil
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from backend.app import terrain

ROOT = terrain.ROOT.parents[1]
FRONT = ROOT / "frontend"
MEDIA = FRONT / "public" / "terrain"
PACK = ROOT / "bundled" / "asset_packs" / "myroll_battle_maps_production_v1"


def transcode(job):
    source, dest, width, quality = job
    subprocess.run(
        [
            "cwebp",
            "-quiet",
            "-resize",
            str(width),
            "0",
            "-q",
            str(quality),
            str(source),
            "-o",
            str(dest),
        ],
        check=True,
    )


def build(catalog, output):
    # Only use public bundled IDs and a fixed set of fields. Ignore local links,
    # absolute provenance paths, player tokens and all campaign data.
    raw = catalog.read_text().split("const data = ", 1)[1]
    rows, _ = json.JSONDecoder().raw_decode(raw)
    pack = json.loads((PACK / "manifest.json").read_text())
    sources = {asset["id"]: asset["file"] for asset in pack["assets"]}
    kinds = {b["map"]: k for k, b in terrain.BOARDS.items()}
    outdoor = json.loads((terrain.ROOT / "atlas-v1" / "landscapes.json").read_text())
    assets = [parse_qs(urlparse(r["url"]).query)["asset"][0] for r in rows]
    if set(assets) != kinds.keys() or len(set(assets)) != len(rows):
        raise ValueError("Catalog and terrain set differ")
    for folder in ("art", "previews", "layouts", "terrain"):
        (output / folder).mkdir(exist_ok=True, parents=True)
    data, jobs = [], []
    chunks = defaultdict(dict)
    for i, (row, asset) in enumerate(zip(rows, assets, strict=True)):
        kind = kinds[asset]
        if any(j < 0 or j >= len(rows) or i == j for j in row["similar"]):
            raise ValueError("Invalid related map in " + kind)
        fields = (
            "title",
            "group",
            "about",
            "levels",
            "new",
            "boss",
            "crawl",
            "labels",
            "grid",
            "similar",
        )
        item = {key: row[key] for key in fields}
        item["id"] = kind
        item["chunk"] = i // 16
        if kind in terrain.RELIEF_IDS:
            mode = terrain.RELIEF_IDS[kind]
            board = terrain.RELIEFS[mode]
            item["relief"] = mode
            item["landscape"] = outdoor[board["landscape"]][0]
            item["falls"] = board["landscape"] == "cliff"
            item["high"] = terrain.PLANS[kind]["about"]
            chunks[i // 16][mode] = board
        chunks[i // 16][kind] = terrain.BOARDS[kind]
        data.append(item)
        jobs.append((PACK / sources[asset], output / "art" / (kind + ".webp"), 832, 66))
        for mode in (kind, item.get("relief")):
            if not mode:
                continue
            thumb = (
                MEDIA / "atlas-v1" / (mode + ".jpg")
                if mode != terrain.COURT
                else MEDIA / mode / "preview.jpg"
            )
            jobs.append((thumb, output / "previews" / (mode + ".webp"), 480, 73))
    for k, chunk in chunks.items():
        binary = json.dumps(chunk, separators=(",", ":"), ensure_ascii=False).encode()
        (output / "layouts" / f"{k}.bin").write_bytes(gzip.compress(binary, mtime=0))
    (output / "maps.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    )
    for name in ("obsidian-v1", "water"):
        shutil.copytree(MEDIA / name, output / "terrain" / name, dirs_exist_ok=True)
    shutil.copyfile(ROOT / "LICENSE.md", output / "LICENSE.md")
    shutil.copyfile(
        FRONT / "node_modules" / "three" / "LICENSE", output / "three-license.txt"
    )
    subprocess.run(
        [
            str(FRONT / "node_modules" / ".bin" / "esbuild"),
            "src/map/living/runtime.js",
            "--bundle",
            "--minify",
            "--format=esm",
            "--target=es2022",
            "--outfile=" + str(output / "board.js"),
        ],
        check=True,
        cwd=FRONT,
    )
    with ThreadPoolExecutor(max_workers=7) as workers:
        list(workers.map(transcode, jobs))
    print(len(data), "maps,", sum(map(len, chunks.values())), "layouts")


def page(output):
    for path in Path(__file__).with_name("mobile").glob("*"):
        if path.suffix in {".html", ".css", ".js", ".svg"}:
            shutil.copyfile(path, output / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--page-only", action="store_true")
    args = parser.parse_args()
    if not args.page_only:
        build(args.catalog, args.output.resolve())
    page(args.output)
