"""Pack a private authoring directory or verify an existing archive with the actual installer."""

import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path

from backend.app.adventure_pack import ASSET, MAX_ARCHIVE, Manifest, load_json, unpack


def build(root, output):
    if output.resolve().is_relative_to(root.resolve()) or output.suffix != ".myroll":
        raise ValueError("Place the output .myroll outside the staging folder")
    data = load_json((root / "manifest.json").read_bytes())
    paths = sorted(
        p
        for p in root.rglob("*")
        if p.is_file() and p != root / "manifest.json" and not p.name.startswith(".")
    )
    for p in paths:
        if (
            not ASSET.fullmatch(p.relative_to(root).as_posix())
            or p.is_symlink()
            or not p.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError(f"Unsupported resource {p.name}")
    data["files"] = {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in paths
    }
    manifest = Manifest.model_validate(data)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / "book.zip"
        with zipfile.ZipFile(path, "w") as archive:

            def put(name, b):
                entry = zipfile.ZipInfo(name)
                archive.writestr(
                    entry, b, compress_type=zipfile.ZIP_DEFLATED, compresslevel=5
                )

            put(
                "manifest.json",
                json.dumps(data, ensure_ascii=False, allow_nan=False).encode(),
            )
            for p in paths:
                put(p.relative_to(root).as_posix(), p.read_bytes())
        if path.stat().st_size > MAX_ARCHIVE:
            raise ValueError("Archive exceeds the installer size limit")
        with tempfile.TemporaryDirectory(dir=tmp) as verify:
            unpack(path, Path(verify))
        os.replace(path, output)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", action="store_true")
    parser.add_argument("source", type=Path, nargs="?")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.schema:
        print(json.dumps(Manifest.model_json_schema(), indent=2))
        return
    if not args.source:
        parser.error("expected a folder or archive")
    if args.source.is_file():
        with tempfile.TemporaryDirectory() as tmp:
            m = unpack(args.source, Path(tmp))
    else:
        if not args.output:
            parser.error("expected output.myroll")
        m = build(args.source, args.output)
    print(
        m.id,
        m.revision,
        len(m.boards),
        "boards",
        len(m.places),
        "locations",
        len(m.actors),
        "actors",
    )


if __name__ == "__main__":
    main()
