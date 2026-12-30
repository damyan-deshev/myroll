"""Content-addressed image and text indexing for validated MyRoll map packs."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from backend.app import terrain
from backend.app.bundled_assets import BundledPack
from backend.app.map_embeddings import DIM, MODEL, Encoder, digest_file, model_id
from backend.app.settings import project_root

THEMES = json.loads((terrain.ROOT / "atlas-v1" / "themes.json").read_text())
LANDSCAPES = json.loads((terrain.ROOT / "atlas-v1" / "landscapes.json").read_text())
IMAGES = project_root() / "frontend" / "public" / "terrain"

# Soft matches for physical details that can be lost when a query also describes mood.
# Category keys and English art titles are supplied by the production pack.
FEATURES = {
    "вода": "pool pools water canal canals river riverbanks flooded waterfall stream swamp marsh bog shore beach ford",
    "водопад": "waterfall waterfalls cascade rapids",
    "релеф": "relief",
    "река": "river riverbanks stream waterfall ford",
    "мост": "bridge bridges boardwalk causeway walkway",
    "гора": "forest woodland trees grove",
    "лава": "lava volcanic infernal",
    "мрак": "night moonlit foggy dark shadowed blackrock underdark ghostfire necrotic abyss crypt",
    "нощ": "night moonlit moonlight rooftops",
    "покрив": "roof roofs rooftop rooftops",
    "пясък": "sand sandbar desert beach",
    "кристал": "crystal crystals geode",
    "цветя": "flower flowers blossom petal petals wildflowers",
    "камина": "fireplace hearth",
    "библиотека": "library",
    "гъби": "mushroom mushrooms fungus fungal",
    "кула": "tower watch",
    "остров": "island astral",
    "море": "beach cove reef pirate wreck coast",
    "руини": "ruin ruins ruined rubble",
    "крипта": "crypt catacombs ossuary",
    "отрова": "toxic poison sewer",
    "кръчма": "tavern inn alehouse",
}
FEATURE_TERMS = {name: set(terms.split()) for name, terms in FEATURES.items()}
STEMS = {
    "мрак": ("мрак", "мрач", "тъм"),
    "пясък": ("пясък", "пясъч"),
    "гора": ("гора", "горск", "гори"),
    "вода": ("вода", "воден", "водн"),
    "река": ("река", "реки", "речн"),
    "цветя": ("цветя", "цвете"),
    "гъби": ("гъб",),
    "нощ": ("нощ",),
    "отрова": ("отров",),
    "лава": ("лава", "лавов"),
    "кръчма": ("кръчм", "таверн", "хан"),
    "кула": ("кула", "кули"),
    "камина": ("камин",),
    "библиотека": ("библиотек",),
    "руини": ("руин",),
    "крипта": ("крипт",),
    "море": ("море", "морск"),
}


def features(text: str) -> set[str]:
    words = set(re.findall(r"[^\W_]+", text.casefold()))
    return {
        name
        for name, terms in FEATURE_TERMS.items()
        if words & terms or any(w.startswith(STEMS.get(name, (name,))) for w in words)
    }


@dataclass(frozen=True)
class Document:
    title: str
    group: str
    about: str
    levels: int
    text: str
    preview: Path | None


@lru_cache(maxsize=4096)
def describe(title: str, category: str, label: str, tags: tuple[str, ...], kind: str) -> Document:
    theme = THEMES.get(category)
    group = theme["group"] if theme else label
    about = theme["description"] if theme else ", ".join(tags) or label
    name = title
    details = [label, about]
    preview = None
    levels = 1
    if kind in terrain.PLANS:
        plan = terrain.PLANS[kind]
        name, about = plan["title"], plan["about"]
        levels = len(plan["decks"]) + 1
        details.extend([name, about, *(d["title"] for d in plan["decks"])])
        if plan.get("boss"):
            details.append("Битка с бос · boss arena")
        if plan.get("crawl"):
            details.append("Изследване на подземие · dungeon crawl")
        preview = IMAGES / "atlas-v1" / (kind + ".jpg")
        if kind in terrain.RELIEF_PLANS:
            landscape = terrain.RELIEF_PLANS[kind]["landscape"]
            group_name, outdoor = LANDSCAPES[landscape]
            details.extend(["Релеф · relief", group_name, outdoor])
            preferred = IMAGES / "atlas-v1" / (terrain.RELIEF_IDS[kind] + ".jpg")
            if preferred.is_file():
                preview = preferred
    elif kind == terrain.COURT:
        name, about = "Обсидиановият двор", "Двор, мост и галерия над лавата"
        details.append(name + ". " + about + ".")
        levels = 3
        preview = IMAGES / terrain.COURT / "preview.jpg"
    details.extend(sorted(features(category + " " + title)))
    if theme:
        details.extend(
            tag
            for tag in tags
            if tag not in ("battle-map", "fantasy", "core", "diverse", "weird")
            and tag.replace("-", "_") not in category
        )
    text = "title: " + title + " | text: " + ". ".join(details)
    return Document(name, group, about, levels, text, preview)


@dataclass
class Catalog:
    pack: BundledPack
    documents: list[Document]
    previews: dict[int, Path]
    fingerprint: str

    @property
    def ids(self) -> list[str]:
        return [asset.id for asset in self.pack.maps]


def catalog(pack: BundledPack) -> Catalog:
    documents, previews = [], {}
    digest = hashlib.sha256(pack.id.encode())
    for i, asset in enumerate(pack.maps):
        kind = terrain.terrain_id(asset.checksum_sha256, asset.width, asset.height)
        doc = describe(asset.title, asset.category_key, asset.category_label, asset.tags, kind)
        documents.append(doc)
        digest.update(json.dumps([asset.id, asset.checksum_sha256, doc.text]).encode())
        if doc.preview and doc.preview.is_file():
            previews[i] = doc.preview
            digest.update(digest_file(doc.preview))
    return Catalog(pack, documents, previews, digest.hexdigest())


def index_path(root: Path, pack_id: str) -> Path:
    return root / "indexes" / (hashlib.sha256(pack_id.encode()).hexdigest() + ".npz")


def _atomic(path: Path, write) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as staging:
        tmp = Path(staging) / path.name
        with tmp.open("wb") as stream:
            write(stream)
        tmp.replace(path)


def valid_matrix(matrix, count: int) -> bool:
    import numpy as np

    return (
        matrix.shape == (count, DIM)
        and np.isfinite(matrix).all()
        and np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-4)
    )


def build(data: Catalog, root: Path) -> dict[str, int]:
    """Reuse unchanged content across releases. Publish a complete snapshot in one rename."""
    import numpy as np

    identity = model_id(root)
    cache = root / "cache" / identity
    encoder = None
    encoded = {"art": 0, "text": 0, "preview": 0}

    def collect(name: str, entries):
        nonlocal encoder
        images = name != "text"
        batch_size = 6 if images else 16
        vectors = np.empty((len(entries), DIM), dtype=np.float32)
        pending = {}

        def flush():
            nonlocal encoder
            if not pending:
                return
            if encoder is None:
                encoder = Encoder(root / MODEL, images=True)
            batch = []
            for content, _ in pending.values():
                if images:
                    with Image.open(content) as im:
                        batch.append({"image": im.convert("RGB")})
                else:
                    batch.append(content)
            results = encoder.encode(batch)
            if not valid_matrix(results, len(batch)):
                raise ValueError("Invalid map embeddings")
            for (file, (_, indices)), vec in zip(pending.items(), results, strict=True):
                vectors[indices] = vec
                _atomic(file, lambda stream, v=vec: np.save(stream, v, allow_pickle=False))
            encoded[name] += len(batch)
            pending.clear()

        for i, content in enumerate(entries):
            digest = digest_file(content).hex() if images else hashlib.sha256(content.encode()).hexdigest()
            if name == "art" and digest != data.pack.maps[i].checksum_sha256:
                raise ValueError("Map changed since validation")
            file = cache / (digest + ".npy")
            if file.is_file():
                try:
                    vec = np.load(file, allow_pickle=False)
                    if vec.shape == (DIM,) and valid_matrix(vec[None], 1):
                        vectors[i] = vec
                        continue
                except (ValueError, EOFError, OSError):
                    pass
            pending.setdefault(file, (content, []))[1].append(i)
            if len(pending) == batch_size:
                flush()
        flush()
        return vectors

    art = collect("art", [m.path for m in data.pack.maps])
    text = collect("text", [doc.text for doc in data.documents])
    scene = art.copy()
    if data.previews:
        scene[list(data.previews)] = collect("preview", list(data.previews.values()))
    if catalog(data.pack).fingerprint != data.fingerprint or model_id(root) != identity:
        raise ValueError("Catalog changed during indexing")
    path = index_path(root, data.pack.id)
    _atomic(
        path,
        lambda stream: np.savez(
            stream, model=identity, catalog=data.fingerprint, ids=data.ids, art=art, text=text, scene=scene
        ),
    )
    return encoded
