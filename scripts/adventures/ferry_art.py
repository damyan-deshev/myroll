"""Blender background authoring of a river crossing and its loose tabletop pieces."""

import random
import sys
from math import cos, pi, sin
from pathlib import Path

import bpy
from mathutils import Vector

out = Path(sys.argv[-1]).resolve()
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.world = bpy.data.worlds.new("Dusk")
S.world.color = (0.17, 0.23, 0.31)
S.render.engine = "CYCLES"
S.cycles.samples = 12
S.cycles.use_denoising = True
S.render.image_settings.file_format = "PNG"
S.render.resolution_percentage = 100
S.view_settings.view_transform = "AgX"
R = random.Random(67)
mats = {}


def mat(c):
    if c not in mats:
        m = bpy.data.materials.new(c)
        m.diffuse_color = tuple(
            (int(c[i : i + 2], 16) / 255) ** 2.2 for i in [0, 2, 4]
        ) + (1,)
        m.use_nodes = True
        m.node_tree.nodes.get("Principled BSDF").inputs[
            "Base Color"
        ].default_value = m.diffuse_color
        if c == "ffca68":
            m.use_nodes = True
            bs = m.node_tree.nodes.get("Principled BSDF")
            bs.inputs["Emission Color"].default_value = (1, 0.47, 0.12, 1)
            bs.inputs["Emission Strength"].default_value = 2.2
        mats[c] = m
    return mats[c]


def clear():
    global groups
    groups = {}
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)


def mesh(c, points, faces):
    v, f = groups.setdefault(c, ([], []))
    n = len(v)
    v.extend((x, -z, y) for x, z, y in points)
    f.extend([n + i for i in reversed(face)] for face in faces)


def box(c, x, z, y, w, d, h, a=0):
    pts = [
        (x + i * cos(a) - j * sin(a), z + i * sin(a) + j * cos(a), y + k)
        for k in (-h / 2, h / 2)
        for i, j in [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    ]
    mesh(
        c,
        pts,
        [
            (3, 2, 1, 0),
            (4, 5, 6, 7),
            *((i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)),
        ],
    )


def pole(c, x, z, y, r, h, top=None, n=12):
    pts = [
        (x + rr * cos(2 * pi * i / n), z + rr * sin(2 * pi * i / n), yy)
        for rr, yy in ((r, y), (top if top is not None else r, y + h))
        for i in range(n)
    ]
    mesh(
        c,
        pts,
        [
            tuple(reversed(range(n))),
            tuple(range(n, n * 2)),
            *((i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)),
        ],
    )


def line(c, a, b, r=0.028):
    d = Vector(b) - Vector(a)
    up = Vector((0, 0, 1)) if abs(d.normalized().z) < 0.99 else Vector((1, 0, 0))
    u = d.cross(up).normalized() * r
    v = d.normalized().cross(u)
    pts = [
        Vector(p) + u * cos(i * pi / 3) + v * sin(i * pi / 3)
        for p in (a, b)
        for i in range(6)
    ]
    mesh(c, pts, [(i, (i + 1) % 6, (i + 1) % 6 + 6, i + 6) for i in range(6)])


def loop(c, x, z, h, r, vertical=False, thick=0.018):
    def p(i):
        a = i * pi / 10
        return (
            x + r * cos(a),
            z + (0 if vertical else r * sin(a)),
            h + (r * sin(a) if vertical else 0),
        )

    for j in range(20):
        line(c, p(j), p(j + 1), thick)


def make(name):
    for c, (v, f) in groups.items():
        data = bpy.data.meshes.new(c)
        data.from_pydata(v, [], f)
        obj = bpy.data.objects.new("m" + c, data)
        S.collection.objects.link(obj)
        data.materials.append(mat(c))
        if c not in ["ffca68", "387276"]:
            bevel = obj.modifiers.new("Edges", "BEVEL")
            bevel.width = 0.012
            bevel.segments = 1
            bevel.limit_method = "ANGLE"
    bpy.ops.export_scene.gltf(
        filepath=str(out / (name + ".glb")),
        export_format="GLB",
        export_apply=True,
        export_animations=False,
    )


def render(name, size, dims, front=False):
    for p, power, color in [
        ((-6, -6, 9), 3.7, (1, 0.79, 0.55)),
        ((5, 4, 8), 1.9, (0.60, 0.79, 1)),
    ]:
        bpy.ops.object.light_add(type="SUN", location=p)
        l = bpy.context.object
        l.rotation_euler = (-l.location).to_track_quat("-Z", "Y").to_euler()
        l.data.energy = power
        l.data.color = color
        l.data.angle = 0.13
    bpy.ops.object.camera_add(location=(1.15, -3, 2) if front else (0, 0, 34))
    camera = bpy.context.object
    if front:
        camera.rotation_euler = (
            (Vector((0, 0, 0.60)) - camera.location).to_track_quat("-Z", "Y").to_euler()
        )
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = size
    S.camera = camera
    S.render.film_transparent = front
    S.render.resolution_x, S.render.resolution_y = dims
    S.render.filepath = str(out / (name + ".png"))
    bpy.ops.render.render(write_still=True)


wood = ["92613e", "b07951", "84583b", "c79161", "805742"]
stone = ["81796e", "948c78", "8e877d", "a39785", "606967"]
iron = "333c40"
gold = "c78e41"
rope = "d7b674"
clear()
# An old causeway over the river. Cell centres are integers.
box("387276", 0, 0, -0.54, 25, 17, 0.10)
for x0, x1, z0, z1, h in [
    (-12, -5, -5, 2, 0),
    (-4, 10, 0, 1, 0),
    (5, 10, -6, -2, 2),
    (-4, 4, -4, -3, 0),
]:
    for x in range(x0, x1 + 1):
        for z in range(z0, z1 + 1):
            y = (x + 5) * 0.2 if z in [-3, -4] and -4 <= x <= 4 else h
            rock = x > 4 or (-4 <= x <= 4 and z < 0) or x < -9
            if rock:
                for j in [-0.25, 0.25]:
                    box(
                        R.choice(stone),
                        x,
                        z + j,
                        y - 0.14,
                        0.99,
                        0.488,
                        0.28,
                        R.uniform(-0.009, 0.009),
                    )
                if (x + z) % 3 == 0:
                    pole("54595a", x, z, -0.64, 0.24, y + 0.4, 0.22, 8)
            else:
                for j in [-0.33, 0, 0.33]:
                    box(
                        R.choice(wood),
                        x + j,
                        z,
                        y - 0.08,
                        0.316,
                        0.993,
                        0.16,
                        R.uniform(-0.02, 0.02),
                    )
            if z in (z0, z1) and x % 2 == 0:
                pole(wood[2], x, z, -0.65, 0.095, y + 1.15, 0.087)
                for k in range(3):
                    loop(rope, x, z, y + 0.29 + k * 0.04, 0.092)
for z in (-4.65, -2.36):
    line("724932", (-4.65, z, -0.33), (5.4, z, 1.66), 0.14)
    for x in [-4, -2, 0, 2, 4]:
        h = (x + 5) * 0.2
        pole(wood[2], x, z, -0.57, 0.087, 1.44 + h)
        if x < 4:
            for j in range(10):

                def ramp(i, x=x, z=z, h=h):
                    return (
                        x + i / 5,
                        z,
                        h + 0.76 + i * 0.04 - 0.125 * sin(pi * i / 10),
                    )

                line(rope, ramp(j), ramp(j + 1))
# Lighthouse, belfry and oil lamp
for y, r, h, t, c in [
    (2, 1.29, 0.36, 1.2, iron),
    (2.36, 1.16, 1.9, 0.86, "e3c9a1"),
    (4.26, 0.86, 0.54, 0.79, "a04232"),
    (4.8, 1.13, 0.14, 1.13, iron),
    (4.94, 0.56, 1, 0.56, "ffca68"),
    (5.96, 1.11, 0.85, 0.07, "30615e"),
    (6.78, 0.11, 0.44, 0.03, gold),
]:
    pole(c, 8, -5, y, r, h, t, 16)
for j in range(12):
    a = j * pi / 6
    pole(iron, 8 + 0.73 * cos(a), -5 + 0.73 * sin(a), 4.95, 0.046, 1.08)
    pole(iron, 8 + 1.05 * cos(a), -5 + 1.05 * sin(a), 4.9, 0.021, 0.54)
loop(iron, 8, -5, 5.42, 1.05, thick=0.04)
box("432619", 8, -3.96, 2.89, 0.59, 0.22, 1.2)
for x in [5.4, 6.6]:
    pole(wood[2], x, -2.4, 2, 0.084, 2)
box(wood[1], 6, -2.4, 4, 1.72, 0.23, 0.24)
pole(gold, 6, -2.4, 3.18, 0.39, 0.69, 0.19)
pole(iron, 6, -2.4, 3.08, 0.072, 0.44)
line(rope, (6, -2.4, 3.1), (6.1, -2.31, 2.33))
# Ferry and moorings
for i in range(17):
    box(
        R.choice(wood),
        -5 + i * 0.37,
        4.52,
        -0.122,
        0.36,
        2.67 - 0.009 * (i - 8) ** 2,
        0.18,
    )
for z in (3.15, 5.86):
    box("68372b", -2, z, -0.06, 6.43, 0.2, 0.77)
    box("cb8844", -2, z, 0.33, 6.57, 0.24, 0.079)
for x in [-5.1, 1.11]:
    box(wood[2], x, 4.5, -0.05, 0.17, 2.66, 0.47)
for x in [-3.6, 0.2]:
    box(wood[0], x, 4.48, 0.26, 0.45, 2.65, 0.14)
for i in range(6):
    box(wood[i % 5], -5.31, 2.61 + i * 0.149, 0.09, 2.17, 0.142, 0.16)
for i in range(6):
    loop(rope, -4.58, 5.2, 0.08 + i * 0.043, 0.32 + i * 0.006, thick=0.035)
for x, z in [(-7, 1), (-9, -2), (0, 1), (4, 0), (10, 1), (5, -4), (10, -3)]:
    h = 2 if z < -2 else 0
    pole(iron, x, z, h, 0.048, 1.35)
    pole(gold, x, z, h + 1.26, 0.22, 0.11, 0.15)
    pole("ffca68", x, z, h + 1.37, 0.132, 0.35)
    pole(iron, x, z, h + 1.72, 0.224, 0.18, 0.04)
pole(iron, -5, -2, 0, 0.055, 3.7)
for x, z in [
    (-11, -3),
    (-10, 1),
    (-7, -4),
    (-8, -4),
    (-8, -3.1),
    (-11, -2),
    (-10, -2.1),
    (9, -2.1),
]:
    h = 2 if x > 4 else 0
    pole(wood[2], x, z, h, 0.36, 0.91, 0.35)
    for delta in [0.13, 0.68]:
        pole(iron, x, z, h + delta, 0.375, 0.072)
for j in range(260):
    x = R.uniform(-12.2, 12.2)
    z = R.choice([R.uniform(6.65, 8.35), R.uniform(-8.26, -6.41)])
    r = R.uniform(0.061, 0.55)
    pole(R.choice(stone), x, z, -0.74, r, 0.38 + r * 0.8, r * 0.53, 7)
    for k in range(R.randrange(1, 6)):
        line(
            R.choice(["858548", "53734b", "58734a"]),
            (x, z, -0.34),
            (
                x + R.uniform(-0.17, 0.17),
                z + R.uniform(-0.19, 0.17),
                R.uniform(0.1, 0.83),
            ),
            0.019,
        )
for j in range(60):
    x = R.uniform(-12, 12)
    z = R.uniform(2.4, 6.61)
    if -5.8 < x < 1.6:
        continue
    for i in range(R.randint(1, 4)):
        pole(
            R.choice(["58764b", "72874d"]),
            x + R.uniform(-0.35, 0.35),
            z + R.uniform(-0.29, 0.29),
            -0.35,
            0.155,
            0.05,
            0.17,
        )
make("river")
render("river", 25, (1600, 1088))
for i, name in enumerate(["boatman", "nell", "p1", "p2", "p3", "ribbon", "key"]):
    clear()
    pole("aa7855", 0, 0, 0, 0.43, 0.089, 0.415, 20)
    loop(rope, 0, 0, 0.074, 0.409, thick=0.014)
    if i < 5:
        c = ["2a6466", "96392f", "80452f", "aba074", "485577"][i]
        pole(wood[0], 0, 0, 0.08, 0.113, 0.84, 0.13, 9)
        pole(c, 0, 0, 0.19, 0.273, 0.51, 0.142, 9)
        pole(rope, 0, 0, 0.68, 0.193, 0.032, 0.209)
        pole("c18953", 0, 0, 0.69, 0.173, 0.294, 0.155, 9)
        pole(c, 0, 0, 0.933, 0.232, 0.21, 0.057)
        if i == 0:
            pole(c, 0, 0, 0.932, 0.36, 0.05, 0.34)
            line(wood[3], (0.32, 0.08, 0.09), (0.43, 0, 1.48), 0.032)
        if i == 1:
            for j in range(3):
                loop(rope, 0.192, -0.133 - j * 0.03, 0.57, 0.181, True, 0.022)
        if i == 2:
            line(rope, (0.21, -0.022, 0.78), (-0.21, 0.153, 0.4), 0.026)
            box(wood[2], -0.193, 0.144, 0.45, 0.28, 0.128, 0.26)
            box(gold, -0.193, 0.218, 0.44, 0.045, 0.02, 0.061)
        line(wood[1], (-0.26, 0, 0.51), (-0.14, 0, 0.71), 0.038)
        line(wood[1], (0.31, 0, 0.57), (0.14, 0, 0.71), 0.037)
    elif i == 5:
        for x in (-0.11, 0.11):
            loop("3076ab", x, 0.04, 0.31, 0.152, True, 0.047)
        for a in [-1, 1]:
            box("3076ab", a * 0.087, 0.02, 0.183, 0.09, 0.07, 0.29, a * 0.3)
    else:
        loop(gold, 0, 0, 0.59, 0.16, True, 0.055)
        pole(gold, 0, 0, 0.11, 0.048, 0.36)
        box(gold, 0.071, 0, 0.167, 0.187, 0.11, 0.109)
    make(name)
    render(name, 1.87, (192, 192), True)
clear()
for x in [5.66, 6.34]:
    line(wood[0], (x, -1.34, 0.04), (x, -1.7, 2.4), 0.065)
for i in range(7):
    box(wood[3], 6, -1.34 - 0.047 * i, 0.2 + i * 0.298, 0.75, 0.095, 0.082)
make("steps")
for intact in (True, False):
    clear()
    x = -5
    z = -2
    pts = [
        (x, z, 3.54),
        (x, z, 2.84),
        (x + 0.65, z + 0.14, 2.9),
        (x + 0.65, z + 0.14, 3.52),
        (x + 1.66, z - 0.14, 3.13) if intact else (x + 0.43, z, 3.15),
    ]
    for face in [(0, 1, 2, 3), (3, 2, 4)]:
        mesh("c52622", pts, [face, tuple(reversed(face))])
    make("cloth" if intact else "scrap")
