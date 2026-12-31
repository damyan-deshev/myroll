"""Set a new Witchlight table using an existing local MyRoll API. Run once per party."""

import argparse
from pathlib import Path

import httpx

from backend.app.adventure_import import parse_adventure_markdown
from backend.app.npc_sheets import BOOK
from backend.app.witchlight import BG


def attach_translation(client, campaign_id, file):
    base = f"/api/campaigns/{campaign_id}/adventure-sources"
    sources = client.get(base).raise_for_status().json()["sources"]
    by_title = {item["title"]: item for item in sources}
    if BOOK not in by_title:
        raise ValueError(f"Missing original edition: {BOOK}")
    parsed = parse_adventure_markdown(
        file.read_text(encoding="utf-8"), source_id="parallel"
    )
    if BG[BOOK] in by_title:
        existing = (
            client.get(base + "/" + by_title[BG[BOOK]]["id"])
            .raise_for_status()
            .json()["sections"]
        )
        if [(s["heading"], s["body_hash"]) for s in existing] != [
            (s.heading, s.body_hash) for s in parsed.sections
        ]:
            raise ValueError("A different Bulgarian edition is already attached")
        return
    original = (
        client.get(base + "/" + by_title[BOOK]["id"])
        .raise_for_status()
        .json()["sections"]
    )
    if len(original) != 378 or [(s["order_index"], s["depth"]) for s in original] != [
        (s.order_index, s.depth) for s in parsed.sections
    ]:
        raise ValueError("Edition outlines do not match")
    for a, b in zip(original, parsed.sections):
        code = a["heading"].split(".", 1)[0]
        if (
            len(code) > 1
            and code[0] in "DBLMP"
            and code[1:].isdigit()
            and not b.heading.startswith(code + ".")
        ):
            raise ValueError(f"Missing location {code}")
    result = (
        client.post(
            base + "/import-upload",
            data={"title": BG[BOOK]},
            files={"file": (file.name, file.read_bytes(), "text/markdown")},
        )
        .raise_for_status()
        .json()
    )
    print(BG[BOOK], result["source"]["section_count"], flush=True)


def stage(client, name, book=None, notes=None, translation=None, *, start="carnival"):
    def write(path, method="POST", **kwargs):
        response = client.request(method, "/api/" + path, **kwargs)
        response.raise_for_status()
        return response.json()

    campaign = write("campaigns", json={"name": name})
    base = "campaigns/" + campaign["id"]
    print("Campaign", campaign["id"], flush=True)
    for title, file in [
        ("The Wild Beyond the Witchlight", book),
        ("Призмир · бележки на водещия", notes),
    ]:
        if file:
            result = write(
                base + "/adventure-sources/import-upload",
                data={"title": title},
                files={"file": (file.name, file.read_bytes(), "text/markdown")},
            )
            print(title, result["source"]["section_count"], flush=True)
    if translation:
        attach_translation(client, campaign["id"], translation)
    opening = "Madryck’s Farm" if start == "farm" else "Witchlight Carnival"
    write(base + "/sessions", json={"title": "01 · " + BG[opening]})
    scene = write(base + "/scenes", json={"title": "Призмир"})
    record = write(
        base + "/bundled-maps",
        json={"pack_id": "witchlight-journey-v1", "asset_id": "witchlight." + start},
    )["map"]
    link = write(
        base + "/scenes/" + scene["id"] + "/maps",
        json={"map_id": record["id"], "is_active": True, "player_grid_visible": False},
    )
    scene_map = write(
        "scene-maps/" + link["id"], method="PATCH", json={"view_3d": True}
    )
    assert scene_map["map"]["terrain"] == f"witch-{start}-v1"
    print(BG[opening], scene_map["id"])
    return campaign, scene, scene_map


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--url",
        default="http://127.0.0.1:8000",
    )
    p.add_argument("--name", default=BG[BOOK])
    p.add_argument("--book", type=Path)
    p.add_argument("--notes", type=Path)
    p.add_argument("--translation", type=Path)
    p.add_argument("--attach-to", help="Existing campaign ID for a parallel edition")
    p.add_argument("--start", choices=("carnival", "farm"))
    args = p.parse_args()
    if args.attach_to and (
        not args.translation or args.book or args.notes or args.start
    ):
        p.error("--attach-to expects only --translation")
    if args.translation and not (args.attach_to or args.book):
        p.error("--translation needs --book or --attach-to")
    with httpx.Client(base_url=args.url, timeout=120) as api:
        if args.attach_to:
            attach_translation(api, args.attach_to, args.translation)
        else:
            stage(
                api,
                args.name,
                args.book,
                args.notes,
                args.translation,
                start=args.start or "carnival",
            )
