"""Portable atlas with embedded thumbnails, keyword lookup and nearest neighbours."""

import base64
import io
import json
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image

from backend.app import terrain
from backend.app.map_embeddings import model_id
from backend.app.map_index import LANDSCAPES, Catalog, features, index_path
from backend.app.map_search import MapIndex


def _thumbnail(path: Path) -> str:
    buffer = io.BytesIO()
    with Image.open(path) as image:
        image.thumbnail((440, 330), Image.Resampling.LANCZOS)
        image.convert("RGB").save(buffer, "JPEG", quality=81)
    return base64.b64encode(buffer.getvalue()).decode()


def export_html(data: Catalog, root: Path, destination: Path, base_url: str):
    index = MapIndex(index_path(root, data.pack.id), model_id(root), data)
    numbers = {key: i for i, key in enumerate(index.ids)}
    rows = []
    for i, (asset, doc) in enumerate(zip(data.pack.maps, data.documents, strict=True)):
        kind = terrain.terrain_id(asset.checksum_sha256, asset.width, asset.height)
        plan = terrain.PLANS.get(kind, {})
        landscape = terrain.RELIEF_PLANS.get(kind, {}).get("landscape")
        url = (
            base_url.rstrip("/")
            + "/gm/map?"
            + urlencode({"levels": "all", "pack": data.pack.id, "asset": asset.id})
        )
        rows.append(
            {
                "title": doc.title,
                "group": doc.group,
                "about": LANDSCAPES[landscape][1] if landscape else doc.about,
                "relief": bool(landscape),
                "falls": landscape == "cliff",
                "levels": doc.levels,
                "new": kind in terrain.COLLECTION,
                "boss": bool(plan.get("boss")),
                "crawl": bool(plan.get("crawl")),
                "labels": " ".join(
                    [asset.id, asset.title, doc.text, *sorted(features(doc.text)), *asset.tags]
                ),
                "grid": f"{asset.grid.cols} × {asset.grid.rows}",
                "url": url,
                "thumb": _thumbnail(data.previews.get(i, asset.path)),
                "similar": [numbers[key] for key in index.rank(None, asset.id)[:24]],
            }
        )
    template = Path(__file__).with_name("map_catalog.html").read_text(encoding="utf-8")
    blob = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    destination.write_text(template.replace("/* MAPS */", blob), encoding="utf-8")
