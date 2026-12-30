"""Run in Blender background mode with -- <staging folder>."""

import gzip
import math
import sys
from pathlib import Path

import bpy

out = Path(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)


def finish(name, rgb, metal):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = 0.45
    return mat


brass = finish("Burnished edges", (0.59, 0.302, 0.066), 0.6)
bronze = finish("Antique bronze", (0.23, 0.144, 0.059), 0.62)
patina = finish("Verdigris", (0.044, 0.17, 0.126), 0.42)
black = finish("Void", (0.001, 0.0006, 0.002), 0)


def bean(name, m, x, y, z, a, b, c, rot=0):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, location=(x, y, z))
    ob = bpy.context.object
    ob.name = name
    ob.scale = (a, b, c)
    ob.rotation_euler.x = rot
    ob.data.materials.append(m)


bean("Back", bronze, 0, 0.03, 0.35, 0.47, 0.45, 0.37)
bean("Brow", patina, 0, -0.17, 0.54, 0.51, 0.32, 0.28)
bean("Lower jaw", brass, 0, -0.38, 0.22, 0.46, 0.206, 0.109)
for s in (-1, 1):
    bean("Haunch", patina, s * 0.479, 0.13, 0.25, 0.219, 0.39, 0.244)
    bean("Leg", bronze, s * 0.42, -0.22, 0.255, 0.128, 0.16, 0.253, 0.3)
    bean("Brow", bronze, s * 0.276, -0.203, 0.747, 0.161, 0.155, 0.16)
    bean("Eye", brass, s * 0.276, -0.306, 0.782, 0.113, 0.091, 0.115)
    bean("Slit", black, s * 0.276, -0.386, 0.798, 0.074, 0.02, 0.025)
    for k in range(3):
        bean(
            "Toe",
            brass,
            s * (0.33 + 0.108 * k),
            -0.414,
            0.075,
            0.05,
            0.216 - k * 0.021,
            0.048,
        )
# Hand-shaped oval mouth with a raised rim and a dark recessed throat.
for j in range(32):
    a = j * math.tau / 32
    bean(
        "Lip",
        brass,
        0.415 * math.cos(a),
        -0.449 + 0.064 * math.sin(a),
        0.455 + 0.25 * math.sin(a),
        0.066,
        0.068,
        0.062,
    )
bean("Mouth", black, 0, -0.45, 0.461, 0.424, 0.078, 0.254, -0.26)
bpy.ops.wm.save_as_mainfile(filepath=str(out / "Bronze.blend"))
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.join()
bpy.ops.export_scene.gltf(filepath=str(out / "bronze.glb"), export_format="GLB")
(out / "bronze.glb.gz").write_bytes(
    gzip.compress((out / "bronze.glb").read_bytes(), mtime=0)
)
