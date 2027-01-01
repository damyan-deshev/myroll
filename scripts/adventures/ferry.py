"""Private source and handouts stay in the author's directory."""

import json
import shutil
import sys
from pathlib import Path

from backend.app.adventure_import import parse_adventure_markdown

from .build import build


def generate(source, root, output):
    data = {
        "format": 1,
        "id": "last-ferry",
        "revision": 1,
        "title": "Последният ферибот",
        "start": "wharf/R1",
        "boards": {},
        "places": {},
        "actors": {},
        "pieces": {},
        "books": {},
    }
    for lang, f, title in [
        ("bg", "Book.bg.md", data["title"]),
        ("en", "Book.md", "The Last Ferry"),
        ("guide", "Guide.md", "Бележки за водещия"),
    ]:
        path = lang + ".md"
        shutil.copyfile(source / f, root / path)
        sections = parse_adventure_markdown(
            (source / f).read_text(), source_id="bind"
        ).sections
        data["books"][lang] = {
            "title": title,
            "file": path,
            "sections": [
                ("g" if lang == "guide" else "s") + str(s.order_index) for s in sections
            ],
        }
    data["tracks"] = {
        "bell": {
            "label": "Удари на камбаната",
            "high": 2,
            "marks": {2: "Бележка за играчите"},
        },
        "low": {"label": "Стълба", "high": 1, "marks": {0: "Скрита", 1: "Разкрита"}},
        "cloth": {"label": "Флагче", "high": 1, "marks": {0: "Здраво", 1: "Скъсано"}},
    }
    data["tables"] = {
        "river/crossings": {
            "sides": 4,
            "rows": [
                {"lo": l, "hi": h, "text": {"bg": bg, "en": en}}
                for l, h, bg, en in [
                    (1, 2, "Пъстърва изскача от водата.", "A trout jumps."),
                    (
                        3,
                        3,
                        "Капак на прозорец хлопва два пъти.",
                        "A shutter taps twice.",
                    ),
                    (4, 4, "Червеното флагче се къса.", "The red pennant tears."),
                ]
            ],
        }
    }
    data["cards"] = {
        "note/01": {
            l: (source / f"cards/01.{l}.txt").read_text().strip() for l in ["bg", "en"]
        }
    }
    grid = {
        "cols": 25,
        "rows": 17,
        "feetPerCell": 5,
        "pxPerCell": 64,
        "type": "square",
        "offsetX": 0,
        "offsetY": 0,
    }
    cells = []

    def index(x, z):
        return (z + 8) * 25 + x + 12

    labels = {
        "bank": "Бряг",
        "wharf": "Кей",
        "deck": "Ферибот",
        "water": "Река",
        "platform": "Площадка",
        "steps": "Стъпала",
        "path": "Пътека",
    }
    for z in range(-8, 9):
        for x in range(-12, 13):
            h, tag = -0.34, "water"
            if x <= -5 and -5 <= z <= 2:
                h, tag = 0, "wharf"
            if -4 <= x <= 10 and z in (0, 1):
                h, tag = 0, "path"
            if -4 <= x <= 4 and z in (-3, -4):
                h, tag = 0.2 * (x + 5), "steps"
            if 5 <= x <= 10 and -6 <= z <= -2:
                h, tag = 2, "platform"
            if -5 <= x <= 1 and 3 <= z <= 5:
                h, tag = 0, "deck"
            cells.append(
                {"x": x, "y": -z, "z": h, "level": int(h >= 2), "on": tag, "next": []}
            )
    for x in range(5, 11):
        cells.append({"x": x, "y": 2, "z": 0, "level": 0, "on": "path", "next": []})
    walls = [
        {
            "x": x + 12.5,
            "y": z + 8.5,
            "end_x": u + 12.5,
            "end_y": v + 8.5,
            "base": 2,
            "top": 7,
            "key": "mesh:tower" + str(i),
        }
        for i, (x, z, u, v) in enumerate(
            [(7, -6, 9, -6), (9, -6, 9, -4), (9, -4, 7, -4), (7, -4, 7, -6)]
        )
    ]
    (root / "layout.json").write_text(
        json.dumps(
            {"grid": grid, "cells": cells, "labels": labels, "sight": {"walls": walls}}
        )
    )
    lights = [
        [x, y, z, 0xFFA245, 4, 5]
        for x, z, y in [
            (-7, 1, 1.58),
            (-9, -2, 1.58),
            (0, 1, 1.6),
            (4, 0, 1.6),
            (10, 1, 1.6),
            (5, -4, 3.52),
            (8, -5, 5.4),
        ]
    ]
    b = {
        "title": "Кеят и фарът",
        "en": "Wharf and beacon",
        "plan": "river.png",
        "layout": "layout.json",
        "model": "river.glb",
        "start": "A",
        "shots": [],
        "cast": [],
        "effects": {"sky": 0x304957, "water": -0.345, "lights": lights, "patina": 0.14},
        "variants": {
            "low": {1: "steps.glb"},
            "cloth": {0: "cloth.glb", 1: "scrap.glb"},
        },
    }
    data["boards"]["river"] = b
    for code, x, z, h, r, theta, phi in [
        ("A", -7, -0.8, 0, 3.6, 0.38, 0.62),
        ("B", 1, -3, 1, 4.4, -0.78, 0.53),
        ("C", 6.9, -3, 2, 3.8, 0.53, 0.58),
        ("D", 5.5, 0.4, 0, 3.5, -0.4, 0.28),
        ("E", 6, -1.7, 0.7, 1.94, 0.37, 0.45),
        ("F", -2, 4.1, 0, 3.89, -0.27, 0.62),
        ("return", -6, 0.5, 0, 4, 0.9, 0.42),
    ]:
        b["shots"].append(
            {"id": code, "x": x, "z": z, "h": h, "r": r, "theta": theta, "phi": phi}
        )
    labels = {
        "start/choice": ("all", "Двата подхода", "Approaches"),
        "wharf/R1": ("A", "Кей", "Dock"),
        "river/ferry": ("F", "Ферибот", "Ferry"),
        "river/crossings": ("F", "Прекосяване", "Crossings"),
        "wharf/return": ("return", "Завръщане", "Return"),
        "route/stairs": ("B", "Сухите стъпала", "Dry stairs"),
        "beacon/R1": ("C", "Площадка", "Platform"),
        "beacon/towpath": ("D", "Долна пътека", "Towpath"),
        "beacon/R1a": ("E", "Скрита стълба", "Concealed ladder"),
        "ending/release": ("F", "Освобождаване", "Release"),
        "ending/walk": ("B", "Пеш до кея", "On foot"),
        "note/01": ("A", "Синята панделка", "Blue ribbon"),
    }
    for entry in json.loads((source / "locations.json").read_text()):
        key = entry.pop("id")
        shot, label, en = labels[key]
        entry["section"] = "s" + str(entry["section"])
        data["places"][key] = dict(
            **entry,
            guide="g2" if key == "river/crossings" else "g1",
            label=label,
            en=en,
            board="river",
            shot=shot,
        )
    for k, bg, en, x, z in [
        ("boatman", "Фериботчик", "Ferryman", -6, -1),
        ("nell", "Нел", "Nell", -6, 2),
        ("p1", "Пътник 1", "Passenger 1", -8, 1),
        ("p2", "Пътник 2", "Passenger 2", -8, 0),
        ("p3", "Пътник 3", "Passenger 3", -7, -1),
        ("ribbon", "Синя панделка", "Blue ribbon", -8, -2),
        ("key", "Месингов ключ", "Brass key", -8, -3),
    ]:
        data["pieces"][k] = {"model": k + ".glb", "portrait": k + ".png"}
        stored = k in ("ribbon", "key")
        if not stored:
            data["actors"][k] = {
                "label": bg,
                "en": en,
                "sculpt": k,
                "places": ["Кей"],
                "also": [en],
                "profile": {"reference": "Куриер · PDF 1"} if k == "p1" else {},
            }
        b["cast"].append(
            {
                "name": bg,
                "miniature": k,
                "cell": index(x, z),
                "color": "#bc8359",
                "size": 0.88,
                "actor": None if stored else k,
                "stored": stored,
                "hidden": k == "key",
            }
        )
    (root / "manifest.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    build(root, output)


if __name__ == "__main__":
    generate(*map(Path, sys.argv[1:]))
