"""Refresh semantic indexes for validated local packs after curation or rendering."""

from __future__ import annotations

import argparse
from pathlib import Path

from backend.app.bundled_assets import load_bundled_packs
from backend.app.map_embeddings import MODEL, search_dir
from backend.app.map_index import build, catalog
from backend.app.settings import Settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", help="Limit to one registered pack ID")
    parser.add_argument("--html", type=Path, help="Export a portable HTML catalog for one pack")
    parser.add_argument("--url", default="http://127.0.0.1:5173", help="Base URL for MyRoll preview links")
    args = parser.parse_args()
    root = search_dir()
    if not (root / MODEL).is_dir():
        parser.error(f"Install the local model in {root / MODEL}")
    packs = [p for p in load_bundled_packs(Settings.from_env()) if not args.pack or p.id == args.pack]
    if not packs:
        parser.error("No matching registered pack")
    if args.html and len(packs) != 1:
        parser.error("Choose one pack with --pack for HTML export")
    for pack in packs:
        data = catalog(pack)
        print(pack.id, len(pack.maps), "maps,", len(data.previews), "3D views", flush=True)
        print("New vectors", build(data, root), flush=True)
        if args.html:
            from scripts.map_catalog import export_html

            export_html(data, root, args.html, args.url)


if __name__ == "__main__":
    main()
