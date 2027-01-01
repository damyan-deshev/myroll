"""One-time adapter. Convert the authored campaign, without copying private play history."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from backend.app import npc_sheets as npc
from backend.app import witchlight as w
from backend.app.adventure_import import parse_adventure_markdown

from .build import build


def dump(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def generate(src, work, out):
    base = work / "release"
    base.mkdir(exist_ok=True)
    data = {
        "format": 1,
        "id": "witchlight",
        "revision": 1,
        "title": w.BG[npc.BOOK],
        "start": "carnival/C1",
        "books": {},
        "boards": {},
        "places": {},
        "actors": {},
        "pieces": {},
        "tables": {},
        "tracks": {
            "hour": {
                "label": "Час",
                "low": 1,
                "initial": 1,
                "high": 8,
                "marks": {1: "Подаръци", 4: "Спектакъл", 8: "Коронация"},
                "board": "carnival",
            },
            "mood": {
                "label": "Настроение",
                "low": -4,
                "high": 4,
                "marks": {-4: "Покана · PDF 60", 4: "Покана · PDF 60"},
                "board": "carnival",
            },
        },
        "journal": "s377",
        "legacyJournal": "witchlight-tracker",
        "legacyClock": "fair",
    }
    places = data["places"]
    docs = {}
    for lang, title, file in [
        ("bg", data["title"], "Witchlight.bg.md"),
        ("en", npc.BOOK, "Witchlight.md"),
        ("guide", "Призмир · бележки на водещия", "Director.md"),
    ]:
        text = (src / file).read_text()
        docs[lang] = parse_adventure_markdown(text, source_id="export").sections
        data["books"][lang] = {
            "title": title,
            "file": lang + ".md",
            "sections": [
                ("g" if lang == "guide" else "s") + str(s.order_index)
                for s in docs[lang]
            ],
        }
        (base / (lang + ".md")).write_text(text)
    meta = json.loads(
        subprocess.check_output(
            ["node", "scripts/adventures/bind-witchlight.mjs"],
            cwd="frontend",
            input=json.dumps(
                {
                    lang: [
                        {
                            "order_index": s.order_index,
                            "body": s.body if s.order_index in (77, 137, 182) else "",
                        }
                        for s in docs[lang]
                    ]
                    for lang in ("bg", "en")
                }
            ).encode(),
        )
    )
    director = {
        s.heading.split(" ")[0]: "g" + str(s.order_index) for s in docs["guide"]
    }
    head = {
        s.heading.split(".")[0]: s.order_index for s in docs["en"] if "." in s.heading
    }
    models = work / "models"

    def add(src, name):
        dest = base / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        return name

    for key in json.loads((models / "figures.json").read_text()):
        data["pieces"][key] = {
            "model": add(models / ("piece-" + key + ".glb"), "figures/" + key + ".glb"),
            "portrait": add(
                Path("frontend/public/terrain/case") / (key + ".webp"),
                "figures/" + key + ".webp",
            ),
        }
    profiles = json.loads((src / "Witchlight.profiles.json").read_text())

    def translated(v):
        return re.sub(r"^(?:[DB]\d+|\d+) · ", "", w.BG.get(v, v)).split(" · ")[0]

    for key, actor in {
        **w.CHARACTERS,
        **{k: {"sculpt": v, "label": k} for k, v in profiles["extras"].items()},
    }.items():
        prof = profiles["records"].get(key, {})
        index = npc.SOURCES.get(key)
        if index is not None and not prof.get("source"):
            seed = {
                lang: npc.extract(docs[lang][index].body, key) for lang in ("bg", "en")
            }
            seed = {k: v for k, v in seed.items() if v}
            if seed:
                prof["source"] = seed
        data["actors"][key] = {
            **actor,
            "en": actor["label"],
            "label": translated(actor["label"]),
            "profile": prof,
            "section": "s" + str(index) if index is not None else None,
        }
    for path in sorted((work / "raw").glob("*.json")):
        area = path.stem
        obj = json.loads(path.read_text())
        layout = obj["layout"]
        art = obj["art"]
        group = "witchlight-journey-v1" if area in w.JOURNEY else "witchlight-v1"
        plan = add(
            w.ROOT / "asset_packs" / group / art["file"], "plans/" + area + ".webp"
        )
        model = add(models / (area + ".glb"), "models/" + area + ".glb")
        effects = json.loads((models / (area + ".json")).read_text())
        del effects["size"], effects["tracks"]
        effects["patina"] = (
            0.71 if area in ("lake", "house", "bridge", "hither") else 0.19
        )
        if area in ("bridge", "lake"):
            ox, oz = layout["lake"]["origin"] if area == "lake" else (0, 0)
            effects["wetland"] = [-ox, -oz, area == "lake"]
            effects["covered"] = area == "lake"
        if "realm" in layout:
            effects["lights"] = [
                [
                    p["x"] + 0.7,
                    p["h"] + 1.9,
                    p["z"] + 1.32,
                    0xFFBC68,
                    8 if area == "carnival" else 4,
                    7,
                ]
                for p in layout["realm"]["points"]
            ]
        layout_name = "plans/" + area + ".json"
        dump(
            base / layout_name,
            {k: layout[k] for k in ("grid", "cells", "sight", "labels")},
        )
        title = w.BG.get(art["title"], art["title"])
        b = {
            "title": title,
            "en": art["title"],
            "plan": plan,
            "model": model,
            "layout": layout_name,
            "shots": [],
            "legacy": layout["id"],
            "cast": obj["cast"],
            "effects": effects,
            "passages": obj["passages"],
        }
        data["boards"][area] = b
        for p in b["cast"]:
            if p.get("actor"):
                p["name"] = data["actors"][p["actor"]]["label"]
            else:
                p["name"] = w.BG.get(p["name"], p["name"])
        for key, p in b["passages"].items():
            shot = (
                "D12"
                if area == "house"
                else "south"
                if key == "south"
                else json.loads((work / "raw/house.json").read_text())["layout"][
                    "cells"
                ][p["cells"][0]]["on"]
            )
            p.update(shot=shot, label=meta["entries"][key])

        def place(code, label, n, page=None, links=None, en="", b=b, area=area, **shot):
            if code != "all":
                b["shots"].append(dict(id=code, **shot))
            places[area + "/" + code] = {
                "label": label,
                "en": en,
                "board": area,
                "shot": code,
                "section": "s" + str(n),
                "page": page,
                "guide": director.get(area + "." + code, director.get(area)),
                "links": links or [],
            }

        chapter = meta["chapters"].get(
            area, head.get("B1" if area == "house" else "D1")
        )
        place("all", title, chapter, en=art["title"])
        if area in w.JOURNEY:
            for p in w.JOURNEY[area]["points"]:
                code = p["id"]
                num = (
                    meta["focus"]
                    .get(area, {})
                    .get(
                        code,
                        134 if area == "thither" and code.startswith("R") else chapter,
                    )
                )
                if re.match(r"^[DBLMP]\d+", code):
                    num = head.get(re.match(r"^[DBLMP]\d+", code)[0], num)
                place(
                    code,
                    translated(p["label"]),
                    num,
                    p.get("page"),
                    [p["link"]] if "link" in p else [],
                    p["label"].split(" · ")[-1],
                    **{k: p[k] for k in ("x", "z", "r", "h", "d") if k in p},
                    phi=0.454 if code == "C1" else 0.91 if p.get("d") else 0.64,
                )
                if re.fullmatch(r"[A-Z]+[0-9]+[a-z]", code) and all(
                    re.search(
                        r"(?m)^(?:\*\*)?" + re.escape(code) + r"\.", docs[l][num].body
                    )
                    for l in ("en", "bg")
                ):
                    places[area + "/" + code]["anchor"] = code
            if area == "carnival":
                b["start"] = "C1"
        elif area in ("bridge", "lake"):
            lake = json.loads((work / "raw/lake.json").read_text())["layout"]["lake"]
            for (code, label, page), (x, z, h, r) in zip(meta["lake"], lake["sites"]):
                if area == "bridge" and code not in ("D4", "D5", "D6"):
                    continue
                dx, dz = lake["origin"] if area == "lake" else (0, 0)
                yaw, pitch, *params = meta["lakeViews"].get(code, [0.147, 0.79])
                if len(params) == 4:
                    x, z, h = params[1:]
                place(
                    code,
                    label,
                    head[code],
                    page,
                    ["house.south"] if code == "D12" else [],
                    x=x - dx,
                    z=z - dz,
                    h=h,
                    r=r * 0.68,
                    span=params[0] if params else r,
                    distance=43.75,
                    theta=yaw,
                    phi=pitch,
                    reveal=code == "D12",
                )
        else:
            b["start"] = "F1"
            titles = {id: name for id, name, _ in meta["house"]}
            for code, (floor, x, z, h, r, *pose) in meta["shots"].items():
                room = meta["closeups"].get(code, code)
                label = titles.get(
                    code,
                    {
                        "F1": "Първи етаж",
                        "F2": "Втори етаж",
                        "F3": "Таван",
                        "garden": "Градината",
                        "south": "Южен вход",
                        "eyes": "Стената от очи",
                        "mouths": "Устите",
                        "bronze": "Бронз",
                        "specimens": "Образци",
                        "cistern": "Цистерна",
                        "bed": "Леглото",
                        "hooks": "Куките",
                        "tea": "Чай",
                    }.get(code, code),
                )
                place(
                    code,
                    label,
                    head.get(room, chapter),
                    x=x,
                    z=z + layout["house"]["offsets"][floor - 1],
                    h=h + layout["house"]["heights"][floor - 1],
                    r=r,
                    theta=pose[0] if pose else 0.21,
                    phi=pose[1] if len(pose) > 1 else 0.71,
                    layer="4" if code in ("garden", "south") else str(floor),
                    level=floor,
                    alsoLayers=["4"] if floor == 1 else [],
                    on="B6" if code in ("garden", "south") else None,
                    span=r,
                    distance=pose[2] if len(pose) > 2 else 24,
                )
    order = ["farm", *w.JOURNEY, "lake", "bridge", "house"]
    data["boards"] = {k: data["boards"][k] for k in order}
    for k, item in places.items():
        area = item["board"]
        dest = meta["routes"].get(area)
        if dest and not item["links"]:
            item["links"] = [dest]
        item["links"] = [
            d.replace(".", "/") if "." in d else d + "/all" for d in item["links"]
        ]
        if item["section"] in ("s77", "s137", "s182"):
            n = item["section"][1:]
            data["tables"][k] = {
                "sides": 8,
                "rows": [
                    {
                        "lo": i + 1,
                        "hi": i + 1,
                        "text": {l: meta["rows"][l][n][i] for l in ("en", "bg")},
                    }
                    for i in range(8)
                ],
            }
        for d in item["links"]:
            if d not in places:
                print("UNKNOWN", k, d)
    for n, area in [(77, "way"), (137, "glade"), (182, "pass")]:
        k = area + "/road"
        places[k] = {
            **places[area + "/all"],
            "section": "s" + str(n),
            "label": "По пътя",
        }
        data["tables"][k] = {
            "sides": 8,
            "rows": [
                {
                    "lo": i + 1,
                    "hi": i + 1,
                    "text": {l: meta["rows"][l][str(n)][i] for l in ("en", "bg")},
                }
                for i in range(8)
            ],
        }
    for a in data["actors"].values():
        a["places"] = [
            data["boards"]
            .get({"downfall-lake": "lake", "bavlorna": "house"}.get(k, k), {})
            .get("title", k)
            for k in a.get("places", [])
        ]
    dump(base / "manifest.json", data)
    return build(base, out)


if __name__ == "__main__":
    generate(*map(Path, sys.argv[1:]))
