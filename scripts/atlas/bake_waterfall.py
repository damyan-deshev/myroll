"""Run with Blender in background mode on Sid Bhargav's waterfall.blend.
Pass the cache folder, frame count, domain resolution and river profile after --.
Only simulated water is used by MyRoll.
"""

import math
import sys
import time
from pathlib import Path

import bpy

sc = bpy.context.scene
o = sc.objects["Cube"]
for s in list(sc.objects):
    if not any(m.type == "FLUID" for m in s.modifiers):
        bpy.data.objects.remove(s, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
o.select_set(True)
bpy.context.view_layer.objects.active = o
d = next(m for m in o.modifiers if m.type == "FLUID").domain_settings
args = sys.argv[sys.argv.index("--") + 1 :]
folder = Path(args[0]).resolve()
folder.mkdir(exist_ok=True, parents=True)
profile = args[3]
if profile not in ("rapid", "fork", "shelf"):
    raise ValueError(profile)
for i, name in enumerate(("Cube.001", "Cube.002")):
    flow = next(
        m for m in sc.objects[name].modifiers if m.type == "FLUID"
    ).flow_settings
    for frame in range(1, int(args[1]) + 9, 7):
        a = frame * 0.138 + i * 2.9
        flow.velocity_coord = (
            0.44 * math.sin(a * 0.62),
            -0.64 - 0.48 * math.sin(a) - 0.31 * math.sin(a * 1.78),
            -1,
        )
        flow.keyframe_insert(data_path="velocity_coord", frame=frame)


def obstacle(name, pos, size):
    obj = sc.objects[name]
    obj.location = pos
    obj.scale = size


if profile == "fork":
    obstacle("Icosphere.008", (-0.37, -1.38, 4.27), (1.24, 1.08, 1.43))
    obstacle("Icosphere.009", (0.18, -2.16, 2.69), (0.78, 0.89, 1.05))
elif profile == "shelf":
    obstacle("Icosphere.008", (-0.95, -2.32, 2.66), (1.83, 1.57, 0.82))
    obstacle("Icosphere.009", (1.13, -1.89, 2.87), (1.47, 1.39, 1.12))
else:
    obstacle("Icosphere.009", (0.89, -2.21, 2.03), (0.79, 1.16, 0.94))
d.cache_directory = str(folder)
d.cache_type = "ALL"
d.cache_frame_end = int(args[1])
d.resolution_max = int(args[2])
d.mesh_scale = 2
d.cache_resumable = False
d.use_spray_particles = False
d.use_speed_vectors = False
d.use_mesh = True
d.cache_frame_pause_data = 0
d.cache_frame_pause_mesh = 0
sc.frame_set(1)
bpy.context.view_layer.update()
print(
    "Ready",
    d.has_cache_baked_data,
    d.has_cache_baked_mesh,
    d.cache_directory,
    flush=True,
)
start = time.monotonic()
print(bpy.ops.fluid.bake_all(), time.monotonic() - start, flush=True)
