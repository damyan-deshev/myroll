#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "backend" / "tests" / "fixtures" / "adventures"
SHA_RE = re.compile(r"`([0-9a-f]{64})`", re.IGNORECASE)
SIZE_RE = re.compile(r"Converted `original\.md` size:\s*([0-9,]+) bytes")
ORIGINAL_SHA_RE = re.compile(r"Converted `original\.md` SHA256:\s*`([0-9a-f]{64})`", re.IGNORECASE)


def fail(message: str) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def require_text(path: Path) -> str:
    if not path.is_file():
        fail(f"Missing adventure fixture file: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def main() -> int:
    if not FIXTURE_ROOT.exists():
        return 0
    for fixture_dir in sorted(path for path in FIXTURE_ROOT.iterdir() if path.is_dir()):
        license_text = require_text(fixture_dir / "LICENSE.md")
        attribution = require_text(fixture_dir / "ATTRIBUTION.md")
        source = require_text(fixture_dir / "SOURCE.md")
        original = fixture_dir / "original.md"
        if not original.is_file():
            fail(f"Missing original.md for {fixture_dir.relative_to(ROOT)}")

        if "creativecommons.org/licenses/" not in license_text.casefold():
            fail(f"LICENSE.md must include a Creative Commons license URL for {fixture_dir.name}")
        if not re.search(r"Source:\s*https?://", attribution):
            fail(f"ATTRIBUTION.md must include a source URL for {fixture_dir.name}")
        if "retrieval date:" not in source.casefold():
            fail(f"SOURCE.md must include retrieval date for {fixture_dir.name}")
        if "downloaded artifact sha256" not in source.casefold() or not SHA_RE.search(source):
            fail(f"SOURCE.md must include downloaded artifact SHA256 for {fixture_dir.name}")

        original_bytes = original.read_bytes()
        size_match = SIZE_RE.search(source)
        sha_match = ORIGINAL_SHA_RE.search(source)
        if not size_match or not sha_match:
            fail(f"SOURCE.md must include converted original.md size and SHA256 for {fixture_dir.name}")
        expected_size = int(size_match.group(1).replace(",", ""))
        actual_size = len(original_bytes)
        if expected_size != actual_size:
            fail(f"original.md size mismatch for {fixture_dir.name}: SOURCE.md={expected_size}, actual={actual_size}")
        expected_sha = sha_match.group(1).lower()
        actual_sha = hashlib.sha256(original_bytes).hexdigest()
        if expected_sha != actual_sha:
            fail(f"original.md SHA256 mismatch for {fixture_dir.name}: SOURCE.md={expected_sha}, actual={actual_sha}")

        dirty = fixture_dir / "dirty.md"
        if dirty.exists():
            dirty_text = dirty.read_text(encoding="utf-8").casefold()
            if "intentionally modified" not in dirty_text or "not a faithful play copy" not in dirty_text:
                fail(f"dirty.md must be clearly marked as modified test artifact for {fixture_dir.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
