"""Bake an authored encounter list against a map pack. Run with python -m scripts.atlas.build.

The output freezes walkable squares for saved games. The app only needs the baked plans.
"""

import argparse
import csv
import json
import math
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from pathlib import Path

import numpy as np
from PIL import Image

from backend.app.atlas import DIRECTIONS, compile_board

ROOT = Path(__file__).resolve().parents[2] / "bundled"
PACK = ROOT / "asset_packs/myroll_battle_maps_production_v1"
ATLAS = ROOT / "terrain/atlas-v1"
BRIEFS = Path(__file__).with_name("encounters.csv")

# Materials, scenery and level names for each environment.
BIOMES = {
    "cave_complex": (
        "cavern mine",
        "rock crystal torch",
        "Проход|Галерия|Гребен|Гнездо",
    ),
    "stone_complex": (
        "ruin citadel bone",
        "pillar torch bone",
        "Зандани|Балкон|Стражеви пост|Светилище",
    ),
    "house_floor": ("inn moon", "crate torch", "Чардак|Таван"),
    "small_chamber": ("bone ruin citadel", "pillar torch", "Балкон|Олтар"),
    "arena_lair": (
        "citadel arena",
        "tower beacon pillar",
        "Вал|Галерии|Бастион|Бойница|Трон",
    ),
    "forest_road": (
        "wild wild moon",
        "tree tree rock tent",
        "Засада|Наблюдателница|Крони",
    ),
    "river_bridge": ("port wild", "tree rock crate", "Прелез|Скеле|Над реката"),
    "swamp_marsh": (
        "fungal wild moon",
        "mushroom tree rock",
        "Настил|Колиби|Висок бряг|Бърлога",
    ),
    "temple_shrine": ("ruin sand", "pillar beacon rock", "Аркада|Галерия|Пантеон|Връх"),
    "street_square": (
        "bazaar inn citadel",
        "crate tent tower",
        "Покриви|Караул|Камбанария",
    ),
    "prismatic_laboratory": (
        "alchemy",
        "vial orb crystal",
        "Лаборатория|Опити|Реактор",
    ),
    "crystal_blackrock": (
        "cavern storm",
        "crystal rock crystal",
        "Жила|Вътрешен мост|Призма|Сърцевина",
    ),
    "rooftops_fog": ("rain", "tower crate", "Стрехи|Покриви|Стражева кула"),
    "shipwreck_beach": (
        "port",
        "mast rock crate tree",
        "Пристан|Такелаж|Наблюдателница",
    ),
    "fey_clearing": (
        "fey moon fungal",
        "mushroom flower tree",
        "Корени|Листопад|Корони|Сърце",
    ),
    "lava_bridges": (
        "volcano forge",
        "furnace rock beacon",
        "Леярна|Мост|Пещ|Цитадела",
    ),
    "tavern_night": ("inn moon", "crate torch", "Балкон|Подпокривие"),
    "waterfall_cliff_crossing": (
        "wild port ruin",
        "rock tree crystal",
        "Брод|Скала|Водопад",
    ),
    "clean_arena": (
        "arena sand",
        "pillar beacon",
        "Ринг|Трибуни|Ложа|Златна стража|Корона",
    ),
    "toxic_sewer_canals": ("sewer", "vial crate furnace", "Шлюз|Тръби|Бент|Цистерна"),
    "bone_cathedral": (
        "bone",
        "bone pillar bone",
        "Крипта|Неф|Амвон|Реликварий|Престол",
    ),
    "starforge_sanctum": (
        "solar marble clockwork",
        "crystal orb pillar",
        "Орбита|Паралакс|Ковачница|Зенит|Слънце",
    ),
    "storm_glass_citadel": (
        "storm",
        "crystal beacon orb",
        "Пилони|Заряд|Гръмоотвод|Око на бурята|Връх",
    ),
    "giant_flower_court": (
        "fey",
        "flower tree mushroom flower",
        "Листа|Чашка|Венец|Прашец",
    ),
    "astral_orrery": (
        "astral",
        "crystal orb",
        "Полумесец|Звезден път|Пръстени|Обсерватория|Безкрай",
    ),
}


def sample(asset):
    w, h = asset["grid"]["cols"], asset["grid"]["rows"]
    with Image.open(PACK / asset["file"]) as image:
        pix = (
            np.asarray(image.convert("RGB").resize((w * 8, h * 8)))
            .reshape(h, 8, w, 8, 3)
            .transpose(0, 2, 1, 3, 4)
            .astype(float)
        )
    r, g, b = pix.transpose(4, 0, 1, 2, 3)
    v = (r + g + b) / 3

    def avg(k):
        return k.mean(axis=(2, 3))

    masks = [
        avg((g > r * 1.25 + 6) & (b > r * 1.2 + 5) & (b > g * 0.58)),
        avg((g > r * 1.62) & (g > b * 1.5) & (g > 65)),
        avg((r > 195) & (g > 60) & (b < 90) & (r > 1.3 * g)),
        avg(v < 40),
        avg(v),
        v.std(axis=(2, 3)),
        avg(g - r),
        avg(r - b),
    ]
    return np.round(np.stack(masks, axis=-1), 2).tolist()


def components(points):
    left = points.copy()
    result = []
    while left:
        explore = [left.pop()]
        group = set()
        while explore:
            x, y = explore.pop()
            group.add((x, y))
            for dx, dy in DIRECTIONS.values():
                pair = x + dx, y + dy
                if pair in left:
                    left.remove(pair)
                    explore.append(pair)
        result.append(group)
    return sorted(result, key=lambda g: (-len(g), min(g)))


def rectangles(points):
    """Exact row runs. Merge only identical spans in consecutive rows."""
    out = []
    ends = {}
    for y, row in groupby(sorted((y, x) for x, y in points), lambda p: p[0]):
        for _, run in groupby(enumerate(row), lambda t: t[1][1] - t[0]):
            xs = [p[1] for _, p in run]
            key = xs[0], xs[-1] + 1
            prev = ends.get(key)
            if prev and prev[3] == y:
                prev[3] += 1
            else:
                ends[key] = [key[0], y, key[1], y + 1]
                out.append(ends[key])
    return out


def flights(high, low, avoid):
    """High landing, four half-height treads, low landing. Keep previous flight clear."""
    for d, (dx, dy) in DIRECTIONS.items():
        for x, y in sorted(high):
            if (x + dx, y + dy) in high or (x + dx * 5, y + dy * 5) not in low:
                continue
            lanes = set()
            cut = set()
            ends = set()
            for l in range(2):
                run = [
                    (x + dx * i + abs(dy) * l, y + dy * i + abs(dx) * l)
                    for i in range(6)
                ]
                if (
                    run[0] not in high
                    or run[-1] not in low
                    or high.intersection(run[1:5])
                    or avoid.intersection(run)
                ):
                    break
                lanes.update(run)
                cut.update(run[2:5])
                ends.add(run[-1])
                yield [x, y, d, l + 1], lanes.copy(), cut.copy(), ends.copy()


def connect(high, low, avoid, want, base, rng):
    choices = list(flights(high, low, avoid))
    stairs = []
    taken = set()
    cut = set()
    ends = set()
    regions = components(low) if base else []
    for _ in range(want):

        def score(v, ends=ends):
            s, _, holes, foot = v
            new_land = max(
                [len(g) for g in regions if g & foot and not g & ends] or [0]
            )
            sep = min([math.dist(s[:2], u[:2]) for u in stairs] or [0])
            return (
                new_land
                + sep * 0.74
                + 1.9 * s[3]
                - len(low & holes) * 0.72
                + rng.uniform(0, 3.8)
            )

        for s, area, holes, foot in sorted(choices, key=score, reverse=True):
            if area & taken or any(math.dist(s[:2], u[:2]) < 3 for u in stairs):
                continue
            if not base and len(components(low - cut - holes)) > 1:
                continue
            taken |= area
            cut |= holes
            ends |= foot
            stairs.append(s)
            break
        else:
            break
    unlinked = set()
    if base:
        unlinked = set().union(*(s for s in components(low - cut) if not ends & s))
    return stairs, taken, unlinked


def platform(rng, pattern, w, h, level, top, boss, focus):
    """Trace orthogonal causeways between offset bastions with alternate switchbacks."""
    final = boss and level == top
    scale = 1 - (level - 1) * 0.43 / max(top - 1, 1)
    width = min(w - 1, max(5, round(w * scale * rng.uniform(0.61, 0.84))))
    depth = min(h - 1, max(4, round(h * scale * rng.uniform(0.45, 0.73))))
    if final:
        width = min(width, rng.randint(6, 10))
        depth = min(depth, rng.randint(4, 7))

    def place(size, n, center):
        start = round(center - size / 2 + rng.uniform(-0.135, 0.135) * n)
        return max(0, min(n - size, start))

    left = place(width, w, focus[0])
    back = place(depth, h, focus[1])
    points = set()
    flipx = rng.choice([True, False])
    flipy = rng.choice([True, False])

    def box(x, y, a, b):
        for i in range(max(0, x), min(width, a)):
            for j in range(max(0, y), min(depth, b)):
                points.add(
                    (
                        left + (width - 1 - i if flipx else i),
                        back + (depth - 1 - j if flipy else j),
                    )
                )

    a, b = width - 2, depth - 2
    m, n = round(a * rng.uniform(0.33, 0.67)), round(b * rng.uniform(0.35, 0.65))
    if final:
        radius = rng.choice([1, 2])
        for i in range(width):
            trim = max(0, radius - min(i, width - i - 1))
            box(i, trim, i + 1, depth - trim)
        if width > 5:
            box(m - 1, 0, m + 3, depth)
        return points

    # Lines are two squares wide. Forks, off-axis pads and asymmetric arms
    # keep the silhouettes distinct even on similarly sized maps.
    def line(x, y, u, v):
        box(min(x, u), min(y, v), max(x, u) + 2, max(y, v) + 2)

    if pattern in ("ring", "horseshoe", "spiral"):
        line(0, 0, a, 0)
        line(0, 0, 0, b)
        line(a, 0, a, b)
        if pattern == "ring":
            line(0, b, a, b)
        if pattern == "spiral":
            line(0, b, m, b)
            line(m, b, m, n)
    elif pattern in ("twin", "cross"):
        line(0, n, a, n)
        if pattern == "twin":
            line(0, 0, 0, b)
            line(a, 0, a, b)
        else:
            line(m, 0, m, b)
            box(m - 1, n - 1, m + 3, n + 3)
    elif pattern in ("comb", "fork"):
        line(0, 0, a, 0)
        line(m, 0, m, b)
        if pattern == "comb":
            line(0, 0, 0, b)
            line(a, 0, a, n)
        else:
            line(m // 2, b, m, b)
            box(a - 1, 0, a + 2, 3)
    elif pattern in ("towers", "ridge"):
        line(0, n, a, n)
        box(0, 0, 3, n + 2)
        box(a - 1, n, a + 2, b + 2)
        if pattern == "towers":
            box(0, 0, 4, min(4, depth))
            box(a - 2, b - 2, a + 2, b + 2)
    elif pattern == "elbow":
        line(0, 0, m, 0)
        line(m, 0, m, b)
        line(m, b, a, b)
    else:
        line(0, 0, 0, n)
        line(0, n, a, n)
        line(a, n, a, b)
        line(0, 0, m, 0)
        line(m, b, a, b)
    for _ in range(rng.randint(1, 3)):
        u, v = rng.choice(sorted(points))
        x, y = u - left, v - back
        if flipx:
            x = width - x - 1
        if flipy:
            y = depth - y - 1
        box(x - 1, y - 1, x + 2, y + 2)
    return points


def scenery(asset, metrics, rng):
    key = asset["categoryKey"].split(".")[-1]
    title = asset["title"].lower()
    materials, props, labels = BIOMES[key]
    style = rng.choice(materials.split())
    for term, look, objects in [
        ("lava", "volcano", "furnace rock"),
        ("crypt", "bone", "bone pillar torch"),
        ("fungal", "fungal", "mushroom rock torch"),
        ("mine", "mine", "rock crate crystal"),
        ("spider", "bone", "bone rock crystal"),
        ("dragon", "citadel", "tower rock bone"),
        ("orc", "mine", "tent torch crate"),
        ("barracks", "citadel", "crate torch"),
        ("alchemist", "alchemy", "vial orb"),
        ("moonlit", "moon", "tree mushroom"),
        ("harbor", "port", "crate mast"),
        ("desert", "sand", "pillar beacon"),
        ("starforge", "clockwork", "orb pillar"),
        ("solar", "solar", "crystal orb"),
        ("marble", "marble", "pillar crystal"),
    ]:
        if term in title and not (key == "crystal_blackrock" and term == "moonlit"):
            style, props = look, objects
            break
    w, h = asset["grid"]["cols"], asset["grid"]["rows"]
    pad = int(w > 10)
    ground = set()
    water = key in (
        "cave_complex",
        "stone_complex",
        "river_bridge",
        "waterfall_cliff_crossing",
        "forest_road",
        "shipwreck_beach",
        "swamp_marsh",
        "temple_shrine",
        "arena_lair",
    )
    for x in range(pad, w - pad):
        for y in range(pad, h - pad):
            blue, green, heat, dark, light, *_ = metrics[y][x]
            if (
                (water and blue > 0.45)
                or (style == "sewer" and (green > 0.28 or metrics[y][x][6] > 27))
                or (style in ("volcano", "forge") and heat > 0.21)
                or (
                    dark > 0.72
                    and style not in ("volcano", "forge", "sewer", "cavern", "bone")
                )
                or (style in ("marble", "solar", "clockwork", "astral") and light < 54)
            ):
                continue
            if (
                key == "clean_arena"
                and ((x + 0.5 - w / 2) / (0.48 * w)) ** 2
                + ((y + 0.5 - h / 2) / (0.47 * h)) ** 2
                > 1
            ):
                continue
            ground.add((x, y))
    sites = []
    options = props.split()
    rng.shuffle(options)
    for j in range(min(10, max(2, len(ground) // 60))):
        kind = options[j % len(options)]

        def score(pt, kind=kind):
            x, y = pt
            *_, contrast, leaves, red = metrics[y][x]
            color = (
                leaves
                if kind in ("tree", "mushroom")
                else -red
                if kind in ("crystal", "orb")
                else red * 0.27
            )
            edge = math.hypot((x + 0.5 - w / 2) / w, (y + 0.5 - h / 2) / h)
            return contrast + color * 0.51 + edge * 42 + rng.uniform(0, 25)

        choices = [
            p
            for p in sorted(ground)
            if all(
                math.dist(p, (x - 0.5, y - 0.5)) > min(4, w * 0.29)
                for _, x, y, _ in sites
            )
        ]
        if not choices:
            break
        x, y = max(choices, key=score)
        size = round(rng.uniform(0.87, 1.34 if w < 20 else 1.83), 2)
        sites.append([kind, x + 0.5, y + 0.5, size])
        ground = {p for p in ground if math.dist((x, y), p) >= 0.49 * size + 0.31}
    return ground, sites, style, labels.split("|")


def design(asset, brief, metrics):
    key = asset["categoryKey"].split(".")[-1]
    code = asset["checksum"]["sha256"]
    rng = random.Random(code)
    grid = {k: asset["grid"][k] for k in ("cols", "rows", "pxPerCell", "feetPerCell")}
    w, h = grid["cols"], grid["rows"]
    top = int(brief["levels"]) - 1
    boss = brief["boss"] == "1"
    crawl = key in (
        "cave_complex",
        "stone_complex",
        "small_chamber",
        "crystal_blackrock",
        "toxic_sewer_canals",
        "bone_cathedral",
    )
    ground, sites, style, labels = scenery(asset, metrics, rng)
    if not ground:
        raise ValueError(asset["id"])
    floor = tuple(sum(p[i] + 0.5 for p in ground) / len(ground) for i in (0, 1))
    plan = {
        "map": asset["id"],
        "source": code,
        "grid": grid,
        "title": brief["title"],
        "about": brief["about"],
        "style": style,
        "angle": rng.choice([-1, 1]) * rng.randint(13, 34),
        "sites": sites,
        "holes": [],
    }
    if crawl:
        plan["crawl"] = True
    if boss:
        plan["boss"] = True
        plan["crown"] = (
            "fang"
            if "Dragon" in asset["title"]
            or "Spider" in asset["title"]
            or style in ("volcano", "forge")
            else "laurel"
            if key in ("clean_arena", "giant_flower_court", "fey_clearing")
            or "Ruined Arena" in asset["title"]
            else "eclipse"
            if style in ("astral", "storm", "solar", "clockwork", "marble", "alchemy")
            or key == "crystal_blackrock"
            else "gate"
        )
    want = 3 if w >= 24 else 2
    for attempt in range(90):
        decks = []
        low = ground
        avoid = set()
        focus = floor
        for level in range(1, top + 1):
            base = level == 1
            best = None
            routes = want if base else 2 if boss or w >= 22 else 1
            for _ in range(12 if base else 30):
                pattern = (
                    brief["pattern"]
                    if base
                    else rng.choice(
                        [
                            "ring",
                            "elbow",
                            "towers",
                            "fork",
                            "twin",
                            "cross",
                            "ridge",
                            "horseshoe",
                        ]
                    )
                )
                high = platform(rng, pattern, w, h, level, top, boss, focus)
                stairs, used, lost = connect(high, low, avoid, routes, base, rng)
                if not stairs or len(ground) - len(lost) < 10:
                    continue
                if (
                    level == top
                    and boss
                    and len(stairs) < 2
                    and w >= 20
                    and attempt < 20
                ):
                    continue
                overlap = len(high & low)
                cost = (
                    len(lost) * 2
                    + (routes - len(stairs)) * 5
                    + max(0, overlap - len(high) * 0.45) * 0.13
                )
                if not best or cost < best[0]:
                    best = cost, high, stairs, used, lost
                if cost < 1.6:
                    break
            if not best:
                break
            _, low, stairs, avoid, lost = best
            if base:
                plan["land"] = rectangles(ground - lost)
            focus = tuple(sum(p[i] + 0.5 for p in low) / len(low) for i in (0, 1))
            label = labels[level - 1] if level <= len(labels) else "Връх"
            decks.append({"title": label, "tiles": rectangles(low), "stairs": stairs})
        if len(decks) == top:
            plan["decks"] = decks
            try:
                compile_board(plan)
            except ValueError as err:
                if "No open start" not in str(err):
                    raise
                continue
            return plan
    raise ValueError(f"No valid stairs: {asset['id']}")


def serialize(plans):
    def fmt(v):
        return json.dumps(v, ensure_ascii=False)

    blocks = []
    for k, plan in plans.items():
        fields = []
        for f, v in plan.items():
            s = (
                fmt(v)
                if f != "decks"
                else "[\n      " + ",\n      ".join(map(fmt, v)) + "\n    ]"
            )
            fields.append("    " + fmt(f) + ": " + s)
        blocks.append("  " + fmt(k) + ": {\n" + ",\n".join(fields) + "\n  }")
    return "{\n" + ",\n".join(blocks) + "\n}\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Verify committed layouts without writing"
    )
    args = parser.parse_args()
    assets = {
        a["id"]: a for a in json.loads((PACK / "manifest.json").read_text())["assets"]
    }
    with BRIEFS.open() as f:
        briefs = list(csv.DictReader(f))
    plans = {}
    existing = [
        p
        for name in ("plans", "expansion")
        for p in json.loads((ATLAS / (name + ".json")).read_text()).values()
    ]
    titles = {p["title"] for p in existing}
    sources = {p["source"] for p in existing}
    with ThreadPoolExecutor(4) as pool:
        for brief, metrics in zip(
            briefs, pool.map(sample, (assets[b["map"]] for b in briefs))
        ):
            a = assets[brief["map"]]
            plan = design(a, brief, metrics)
            kind = (
                "rise-"
                + a["categoryKey"].split(".")[-1].replace("_", "-")
                + "-"
                + a["id"].split(".")[-1]
                + "-v1"
            )
            if kind in plans or plan["title"] in titles or plan["source"] in sources:
                raise ValueError(f"Duplicate plan {kind} {plan['title']}")
            plans[kind] = plan
            sources.add(plan["source"])
            titles.add(plan["title"])
    path = ATLAS / "collection.json"
    content = serialize(plans)
    if args.check:
        if path.read_text() != content:
            parser.error(
                "The encounter list and original artwork do not reproduce the saved layouts"
            )
    else:
        path.write_text(content)
    print(len(plans), Counter(len(p["decks"]) + 1 for p in plans.values()))
    from scripts.atlas.sight import freeze
    freeze(args.check)


if __name__ == "__main__":
    main()
