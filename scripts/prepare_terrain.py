"""Bake the tagged Living Court Blender scene into a staged Myroll terrain pack.

Run with Blender in background mode. This works only on the opened in-memory
copy and never saves the author's .blend file. See docs/living-maps.md.
"""
import gzip
import json
import math
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree


def prepare_objects(scene):
    selected = []
    bpy.ops.object.select_all(action="DESELECT")
    for obj in scene.objects:
        if obj.type != "MESH" or not {"level", "module"}.issubset(obj.keys()):
            continue
        if not obj.data.polygons:
            continue
        obj.hide_set(False)
        obj.hide_viewport = False
        obj.select_set(True)
        selected.append(obj)
        # Web motion is evaluated against the rest mesh, including on the rope.
        if obj.data.shape_keys:
            obj.shape_key_clear()
        if not obj.matrix_world.is_identity:
            raise ValueError(f"{obj.name}: apply transforms before exporting")
        for key in list(obj.keys()):
            if key not in {"level", "module"}:
                del obj[key]
    bpy.context.view_layer.update()
    return selected


def navigation(plan, selected):
    """Probe the support of a 0.78-cell base and clearance up to 1.23 cells high."""
    deps = bpy.context.evaluated_depsgraph_get()
    trees = [
        BVHTree.FromObject(o, deps) for o in selected if not o["module"].startswith("Pawn ")
    ]
    directions = [(math.cos(i * math.tau / 12), math.sin(i * math.tau / 12)) for i in range(12)]
    surfaces = {u["id"]: u for u in plan["surfaces"]}
    cells = []

    def hit(point, direction, limit):
        return any(tree.ray_cast(point, direction, limit)[0] is not None for tree in trees)

    def probe(x, y, z, support, level):
        if not hit((x, y, z + .09), (0, 0, -1), .115):
            return
        if hit((x, y, z + .081), (0, 0, 1), 1.15):
            return
        for a, b in directions:
            for h in (.10, .49, .92, 1.22):
                if hit((x, y, z + h), (a, b, 0), .39):
                    return
            if hit((x + a * .39, y + b * .39, z + .078), (0, 0, 1), 1.152):
                return
            if not hit((x + a * .39, y + b * .39, z + .09), (0, 0, -1), .145):
                return
        cells.append(dict(x=x, y=y, z=z, level=level, on=support, next=[]))

    for surface in surfaces.values():
        x0, y0, x1, y1 = surface["bounds"]
        for x in range(x0, x1):
            for y in range(y0, y1):
                probe(x + .5, y + .5, surface["z"], surface["id"], surface["level"])
    for stair in plan["stairs"]:
        upper = surfaces[stair["to"]]
        base = surfaces[stair["from"]]["z"]
        for j in range(stair["steps"]):
            z = base + (j + 1) * (upper["z"] - base) / stair["steps"]
            for i in range(stair["width"]):
                probe(stair["x"] + i + .5, stair["y0"] + j + .5, z, stair["id"], upper["level"])

    def connected(a, b):
        if a["on"] == b["on"]:
            return True
        if a["x"] != b["x"]:
            return False
        if a["y"] > b["y"]:
            a, b = b, a
        for stair in plan["stairs"]:
            if a["on"] == stair["from"] and b["on"] == stair["id"] and b["y"] == stair["y0"] + .5:
                return True
            if a["on"] == stair["id"] and b["on"] == stair["to"] and a["y"] == stair["y1"] - .5:
                return True
        return False

    def open_path(a, b):
        dx, dy = b["x"] - a["x"], b["y"] - a["y"]
        if abs(dx) + abs(dy) != 1 or abs(a["z"] - b["z"]) > .5 or not connected(a, b):
            return False
        for offset in (-.38, -.2, 0, .2, .38):
            for h in (.09, .47, .86, 1.22):
                point = (a["x"] + dy * offset, a["y"] - dx * offset, max(a["z"], b["z"]) + h)
                if hit(point, (dx, dy, 0), 1):
                    return False
        return True

    for i, a in enumerate(cells):
        for j, b in enumerate(cells[:i]):
            if open_path(a, b):
                a["next"].append(j)
                b["next"].append(i)

    # Discard shelf tops with no access from the playable floor.
    starts = plan["tokens"] + plan["movables"]
    indices = {(c["on"], c["x"], c["y"]): i for i, c in enumerate(cells)}
    pawns = {item["id"]: indices[item["surface"], item["x"], item["y"]] for item in starts}
    models = {obj["module"][5:] for obj in selected if obj["module"].startswith("Pawn ")}
    if models != set(pawns) or len(set(pawns.values())) != len(starts):
        raise ValueError("Check model names and starting supports")
    shortcut = plan["shortcut"]
    ends = [indices[shortcut[side], *shortcut[key]] for side, key in (("from", "boarding"), ("to", "landing"))]
    queue = [next(iter(pawns.values()))]
    seen = set(queue)
    while queue:
        for i in cells[queue.pop()]["next"]:
            if i not in seen:
                queue.append(i)
                seen.add(i)
    if not seen.issuperset(ends + list(pawns.values())):
        raise ValueError("A piece or rope endpoint cannot be reached by stairs")
    remap = {i: j for j, i in enumerate(sorted(seen))}
    return {
        **{key: plan[key] for key in ("map", "source", "grid", "surfaces", "stairs", "shortcut")},
        "positions": {name: remap[i] for name, i in pawns.items()},
        "rope": [remap[i] for i in ends],
        "cells": [dict(cells[i], next=[remap[j] for j in cells[i]["next"]]) for i in remap],
    }


def export_geometry(scene, selected, path):
    # The runtime supplies the stone maps, bump detail, flame and magma shaders.
    for key in list(scene.keys()):
        del scene[key]
    for mat in {m for obj in selected for m in obj.data.materials if m}:
        node = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
        if not node:
            continue
        for socket in node.inputs:
            for link in list(socket.links):
                mat.node_tree.links.remove(link)
        # The Blender master keeps the game palette on the viewport material.
        node.inputs["Base Color"].default_value = mat.diffuse_color
        node.inputs["Metallic"].default_value = mat.metallic
        node.inputs["Roughness"].default_value = mat.roughness
        if mat.name == "Magma":
            node.inputs["Base Color"].default_value = (.51, .045, .009, 1)
            node.inputs["Emission Color"].default_value = (.65, .05, .01, 1)
        if mat.name in {"Blue glass", "Ruby glass"}:
            node.inputs["Transmission Weight"].default_value = 0
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_extras=True,
        export_apply=True, export_yup=True, export_cameras=False, export_lights=False,
        export_animations=False, export_morph=False, export_image_format="NONE",
    )


def main():
    if not bpy.app.background or not bpy.data.filepath or "--" not in sys.argv:
        raise RuntimeError("Run Blender in background mode with an input .blend and -- OUTPUT_DIRECTORY")
    directory = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    scene = bpy.context.scene
    plan = json.loads(scene["plan"])
    selected = prepare_objects(scene)
    board = navigation(plan, selected)
    with tempfile.TemporaryDirectory() as temp:
        files = {}
        for name in ("terrain", "miniatures"):
            path = Path(temp) / (name + ".glb")
            for obj in selected:
                obj.select_set(obj["module"].startswith("Pawn ") == (name == "miniatures"))
            export_geometry(scene, selected, path)
            data = path.read_bytes()
            manifest = json.loads(data[20:20 + int.from_bytes(data[12:16], "little")])
            if "images" in manifest or "animations" in manifest or "uri" in manifest["buffers"][0]:
                raise ValueError("Expected standalone rest geometry")
            files[path.name + ".gz"] = gzip.compress(data, compresslevel=9, mtime=0)
        directory.mkdir(parents=True, exist_ok=True)
        for name, encoded in files.items():
            (directory / name).write_bytes(encoded)
        rows = ",\n".join("    " + json.dumps(cell) for cell in board["cells"])
        header = json.dumps({k: v for k, v in board.items() if k != "cells"}, indent=2, ensure_ascii=False)
        (directory / "board.json").write_text(header[:-2] + ',\n  "cells": [\n' + rows + "\n  ]\n}\n")
        print(f"Prepared {len(selected)} meshes and {len(board['cells'])} playable cells in {directory}")


if __name__ == "__main__":
    main()
