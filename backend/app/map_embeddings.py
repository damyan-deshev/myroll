"""Local EmbeddingGemma 2 inference. The base app can run without the optional ML stack."""

from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from pathlib import Path

from backend.app.settings import project_root

MODEL = "embeddinggemma-2"
DIM = 768
PROFILE = "embeddinggemma-2:bf16:vision280:search-v1"


def search_dir() -> Path:
    data = Path(os.environ.get("MYROLL_DATA_DIR", project_root() / "data"))
    return Path(os.environ.get("MYROLL_MAP_SEARCH_DIR", data / "map-search")).expanduser()


@lru_cache(maxsize=1024)
def _file_digest(path: Path, modified: int, size: int) -> bytes:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def digest_file(path: Path) -> bytes:
    stat = path.stat()
    return _file_digest(path, stat.st_mtime_ns, stat.st_size)


def model_id(root: Path) -> str:
    # Includes the tokenizer and preprocessing config, not just the model name.
    digest = hashlib.sha256(PROFILE.encode())
    for path in sorted((root / MODEL).rglob("*")):
        if path.suffix in {".json", ".safetensors", ".model", ".jinja"} and ".cache" not in path.parts:
            digest.update(digest_file(path))
    return digest.hexdigest()


class Encoder:
    def __init__(self, path: Path, images: bool = False):
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
        import torch
        from sentence_transformers import SentenceTransformer

        torch.set_num_threads(min(5, torch.get_num_threads()))
        config = {"audio_config": None}
        if not images:
            config["vision_config"] = None
        self.device = os.environ.get("MYROLL_EMBED_DEVICE") or (
            "mps" if torch.backends.mps.is_available() else "cpu"
        )
        self.model = SentenceTransformer(
            str(path),
            device=self.device,
            local_files_only=True,
            trust_remote_code=False,
            model_kwargs={"dtype": torch.bfloat16},
            config_kwargs=config,
        )

    def encode(self, batch):
        import numpy as np

        opts = (
            {"processing_kwargs": {"image": {"max_soft_tokens": 280}}} if isinstance(batch[0], dict) else {}
        )
        raw = self.model.encode(
            batch, prompt="", convert_to_numpy=True, show_progress_bar=False, batch_size=len(batch), **opts
        ).astype(np.float32)
        norms = np.linalg.norm(raw, axis=1, keepdims=True)
        if raw.shape != (len(batch), DIM) or not np.isfinite(norms).all() or (norms == 0).any():
            raise ValueError("Invalid map embedding")
        return raw / norms

    def query(self, text: str):
        return self.encode(["task: search result | query: " + text])[0]
