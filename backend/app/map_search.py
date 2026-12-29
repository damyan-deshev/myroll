"""Local search over a verified bundled asset pack. No campaign assets are indexed."""

from __future__ import annotations

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from threading import Lock
from zipfile import BadZipFile

from backend.app.bundled_assets import BundledPack
from backend.app.map_embeddings import MODEL, Encoder, model_id, search_dir
from backend.app.map_index import (
    Catalog,
    build,
    catalog,
    features,
    index_path,
    valid_matrix,
)

logger = logging.getLogger(__name__)
_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="map-index")
_pending: dict[Path, BundledPack] = {}
_schedule_lock = Lock()

# The query encoder is loaded once per worker. The lock also serializes device inference.
_lock = Lock()


def _normalized(scores):
    return (scores - scores.mean()) / max(float(scores.std()), 1e-6)


@lru_cache(maxsize=1)
def _encoder(root: Path, identity: str) -> Encoder:
    return Encoder(root / MODEL)


class MapIndex:
    def __init__(self, path: Path, identity: str, data: Catalog):
        import numpy as np

        self.ids = data.ids
        self.layered = np.array(list(data.previews), dtype=int)
        self.features = [features(doc.text) for doc in data.documents]
        self.identity = identity
        with np.load(path, allow_pickle=False) as archive:
            if (
                archive["ids"].tolist() != self.ids
                or str(archive["catalog"]) != data.fingerprint
                or str(archive["model"]) != identity
            ):
                raise ValueError("Map index out of date")
            self.art, self.text, self.scene = (archive[key] for key in ("art", "text", "scene"))
            if not all(valid_matrix(m, len(self.ids)) for m in (self.art, self.text, self.scene)):
                raise ValueError("Invalid map index")

    def rank(self, query: str | None, similar_to: str | None):
        import numpy as np

        if similar_to:
            i = self.ids.index(similar_to)
            score = 0.72 * (self.art @ self.art[i]) + 0.28 * (self.text @ self.text[i])
            if i in self.layered:
                # Compare like with like. A render and a flat map have different score distributions.
                ix = self.layered
                rendered = self.scene[ix] @ self.scene[i]
                score[ix] += 0.04 * _normalized(rendered)
        else:
            q = _encoder(search_dir(), self.identity).query(query)
            score = 0.54 * _normalized(self.text @ q) + 0.46 * _normalized(self.art @ q)
            ix = self.layered
            if len(ix) > 1:
                score[ix] = 0.84 * score[ix] + 0.16 * _normalized(self.scene[ix] @ q)
            wanted = features(query)
            if wanted:
                score += np.array([len(wanted & found) for found in self.features]) * 0.9
        return [self.ids[i] for i in np.argsort(-score, kind="stable") if self.ids[i] != similar_to]


_indexes: dict[Path, tuple[tuple, MapIndex]] = {}


def _current(path: Path, root: Path, data: Catalog) -> MapIndex | None:
    if not path.exists():
        return None
    identity = model_id(root)
    revision = (path.stat().st_mtime_ns, identity, data.fingerprint)
    cached = _indexes.get(path)
    if cached and cached[0] == revision:
        return cached[1]
    try:
        index = MapIndex(path, identity, data)
    except (ValueError, KeyError, OSError, EOFError, BadZipFile):
        return None
    _indexes[path] = (revision, index)
    return index


def _refresh(root: Path, path: Path, pack: BundledPack):
    try:
        data = catalog(pack)
        if _current(path, root, data) is None:
            counts = build(data, root)
            logger.info("Map index %s updated %s", pack.id, counts)
    except Exception:
        logger.warning("Map index refresh failed for %s", pack.id, exc_info=True)
    finally:
        with _schedule_lock:
            latest = _pending.get(path)
            if latest is not None and latest is not pack:
                _writer.submit(_refresh, root, path, latest)
            else:
                _pending.pop(path, None)


def schedule(pack: BundledPack) -> None:
    root = search_dir()
    if not pack.maps or not (root / MODEL).is_dir() or os.getenv("MYROLL_AUTO_INDEX") == "0":
        return
    path = index_path(root, pack.id)
    with _schedule_lock:
        # Coalesce simultaneous catalog reads. A release arriving during a build goes next.
        active = path in _pending
        _pending[path] = pack
        if not active:
            _writer.submit(_refresh, root, path, pack)


def indexing(pack: BundledPack) -> bool:
    with _schedule_lock:
        return index_path(search_dir(), pack.id) in _pending


def search(pack: BundledPack, query: str | None, similar_to: str | None) -> list[str] | None:
    root = search_dir()
    if not (root / MODEL).is_dir():
        return None
    path = index_path(root, pack.id)
    with _lock:
        try:
            index = _current(path, root, catalog(pack))
            if index is None:
                return None
            return index.rank(query, similar_to)
        except Exception:
            logger.warning("Local map retrieval failed", exc_info=True)
            return None
