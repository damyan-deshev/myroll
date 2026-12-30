"""The south door. Blender background-mode source for the live, turnable garden.

blender -b -t 8 --factory-startup --python-exit-code 1 -P scripts/bavlorna_garden.py -- /absolute/staging [--render] [--final]
Distances are MyRoll squares. Stage origin is the threshold. x east, y up, z south.
"""

import gzip
import random
import sys
from collections import defaultdict
from math import cos, exp, pi, sin, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler
from mathutils import Vector as V

argv = sys.argv[sys.argv.index("--") + 1 :]
out = Path(argv[0])
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
sc.cycles.samples = 12
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 3
sc.cycles.transparent_max_bounces = 3
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.render.image_settings.color_mode = "RGB"
sc.render.film_transparent = False
sc.world = bpy.data.worlds.new("Bog")
sc.world.color = (0.058, 0.104, 0.127)
R = random.Random(1729)
u = R.uniform
pick = R.choice


def XYZ(p):
    return p[0], -p[2], p[1]


def rgb(c, factor=1):
    if isinstance(c, int):
        c = tuple((((c >> n) & 255) / 255) ** 2.2 for n in (16, 8, 0))
    return tuple(min(1, k * factor) for k in c)


# Grains are periodic and are embedded in both the .blend and glTF.
def grain(wood=False):
    rng = np.random.default_rng(16 + int(wood))
    n = 512
    y, x = np.mgrid[0:n, 0:n] / n

    def noise(h, w, xx=x, yy=y):
        p = rng.standard_normal((h, w))
        a, b = (xx % 1) * w, (yy % 1) * h
        i, j = a.astype(int), b.astype(int)
        a, b = a - i, b - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        return (p[j, i] * (1 - a) + p[j, (i + 1) % w] * a) * (1 - b) + (
            p[(j + 1) % h, i] * (1 - a) + p[(j + 1) % h, (i + 1) % w] * a
        ) * b

    if wood:
        t = x + 0.012 * noise(4, 6) + 0.002 * noise(8, 26)
        q = (
            noise(5, 44, t) * 0.45
            + noise(17, 193, t) * 0.38
            + noise(6, 351, t) * 0.3
            + noise(3, 8) * 0.21
        )
        q += 0.34 * np.sin(104 * t + 6 * noise(3, 7))
    else:
        q = sum(
            noise(k, k) * v
            for k, v in [
                (5, 0.3),
                (12, 0.33),
                (29, 0.27),
                (65, 0.35),
                (143, 0.25),
                (312, 0.28),
            ]
        )
    q += rng.standard_normal((n, n)) * 0.164
    maps = []
    for mode in ("color", "normal"):
        if mode == "color":
            g = np.clip(0.753 + 0.187 * q, 0.16, 1)
            raw = [g, g, g]
        else:
            dx = (np.roll(q, 1, 1) - np.roll(q, -1, 1)) * 0.68
            dy = (np.roll(q, 1, 0) - np.roll(q, -1, 0)) * 0.68
            l = 1 / np.sqrt(1 + dx**2 + dy**2)
            raw = [0.5 + dx * l * 0.5, 0.5 + dy * l * 0.5, 0.5 + l * 0.5]
        im = bpy.data.images.new(
            ("Oak" if wood else "Earth") + " " + mode, n, n, alpha=False
        )
        if mode == "normal":
            im.colorspace_settings.name = "Non-Color"
        im.pixels.foreach_set(np.dstack([*raw, np.ones_like(q)]).astype("f").ravel())
        im.pack()
        maps.append(im)
    return maps


textures = [grain(), grain(True)]
materials = {}


def material(kind):
    if kind in materials:
        return materials[kind]
    m = bpy.data.materials.new(kind)
    if not m.node_tree:
        m.use_nodes = True
    nodes = m.node_tree.nodes
    connect = m.node_tree.links.new
    bs = nodes.get("Principled BSDF")

    def put(k, v):
        bs.inputs[k].default_value = v

    put(
        "Roughness",
        {
            "Gold": 0.32,
            "Wet": 0.345,
            "Water": 0.14,
            "Skin": 0.5,
            "Nail": 0.32,
            "Iron": 0.52,
            "Eye": 0.13,
        }.get(kind, 0.78),
    )
    if kind in ("Gold", "Iron"):
        put("Metallic", 0.73)
    col = nodes.new("ShaderNodeVertexColor")
    col.layer_name = "Dye"
    col.location = (-900, 200)
    if kind in ("Lamp", "Honey", "Pane", "Eye"):
        tint, power = {
            "Lamp": ((1, 0.47, 0.091, 1), 10),
            "Honey": ((1, 0.238, 0.033, 1), 2.7),
            "Pane": ((1, 0.327, 0.055, 1), 1.25),
            "Eye": ((0.9, 0.37, 0.09, 1), 1.6),
        }[kind]
        put("Emission Color", tint)
        put("Emission Strength", power)
    if kind in ("Wood", "Bark", "Dirt", "Slate", "Skin", "Wet", "Rags", "Leaf"):
        paint, relief = textures[int(kind in ("Wood", "Bark", "Rags"))]
        base = nodes.new("ShaderNodeTexImage")
        base.image = paint
        base.location = (-960, 530)
        mix = nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1
        mix.location = (-490, 330)
        connect(base.outputs[0], mix.inputs[1])
        connect(col.outputs[0], mix.inputs[2])
        connect(mix.outputs[0], bs.inputs["Base Color"])
        normal = nodes.new("ShaderNodeTexImage")
        normal.image = relief
        normal.location = (-930, -220)
        bump = nodes.new("ShaderNodeNormalMap")
        bump.location = (-465, -110)
        bump.inputs[0].default_value = {
            "Skin": 0.21,
            "Wood": 0.65,
            "Dirt": 1.4,
            "Wet": 0.57,
            "Leaf": 0.36,
        }.get(kind, 0.84)
        connect(normal.outputs[0], bump.inputs["Color"])
        connect(bump.outputs[0], bs.inputs["Normal"])
    else:
        connect(col.outputs[0], bs.inputs["Base Color"])
    materials[kind] = m
    return m


# Batches follow editable scene parts. Vertex tints retain the shaded recesses.
class Batch:
    def __init__(self):
        self.p = []
        self.c = []
        self.f = []
        self.uv = []

    def point(self, p, c, uv):
        self.p.append(XYZ(p))
        self.c.append((*rgb(c), 1))
        self.uv.append(uv)
        return len(self.p) - 1

    def surface(self, k, n, m, reverse=False):
        for j in range(m - 1):
            for i in range(n - 1):
                a = k + j * n + i
                face = (a, a + 1, a + n + 1, a + n)
                self.f.append(face[::-1] if reverse else face)

    def finish(self, name, kind):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.p, [], self.f)
        mesh.update()
        mesh.materials.append(material(kind))
        colors = mesh.color_attributes.new(
            name="Dye", type="BYTE_COLOR", domain="POINT"
        )
        colors.data.foreach_set("color", np.array(self.c, dtype="f").ravel())
        uv = mesh.uv_layers.new(name="UVMap")
        indices = np.empty(len(mesh.loops), dtype="i")
        mesh.loops.foreach_get("vertex_index", indices)
        uv.data.foreach_set("uv", np.array(self.uv, dtype="f")[indices].ravel())
        mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
        obj = bpy.data.objects.new(name, mesh)
        sc.collection.objects.link(obj)
        return obj


batches = defaultdict(Batch)
layer = "Bed"


def get(k):
    return batches[layer, k]


def tube(k, c, pts, radii, n=8, axis=None, squash=1, rough=0, tints=None, uv=1):
    b = get(k)
    start = len(b.p)
    points = list(map(V, pts))
    if isinstance(radii, (float, int)):
        radii = [radii] * len(pts)
    length = u(0, 1)
    first = u(0, 1)
    prev = V(axis) if axis else None
    for j, (p, rad) in enumerate(zip(points, radii)):
        if j:
            length += (p - points[j - 1]).length * uv
        t = (points[min(j + 1, len(pts) - 1)] - points[max(0, j - 1)]).normalized()
        if prev is None or abs(prev.dot(t)) > 0.98:
            prev = t.orthogonal().normalized()
        a = (prev - t * prev.dot(t)).normalized()
        prev = a
        d = t.cross(a)
        for i in range(n + 1):
            an = i * tau / n
            amp = rad * (
                1 + rough * (sin(an * 3 + j * 0.81) + 0.62 * cos(an * 7 + j * 0.51))
            )
            bv = cos(an) * a + sin(an) * d * squash
            b.point(
                p + amp * bv,
                rgb(c, (1 + rough * sin(4 * an)) * (tints[j] if tints else 1)),
                (first + i / n * max(0.12, tau * max(radii) * uv), length),
            )
    b.surface(start, n + 1, len(points))
    b.f.extend(
        [
            tuple(range(start + n - 1, start - 1, -1)),
            tuple(range(len(b.p) - n - 1, len(b.p) - 1)),
        ]
    )


def beam(k, c, p, q, r, end=None, n=7):
    tube(k, c, [p, q], [r, r if end is None else end], n)


def bean(k, c, p, s, rot=None, n=9, m=6, rough=0):
    b = get(k)
    start = len(b.p)
    mat = Euler(rot).to_matrix() if rot else None
    x, y, z = s
    for j in range(m + 1):
        a = (j / m - 0.5) * pi * 0.9995
        for i in range(n + 1):
            t = i * tau / n
            v = V((x * cos(a) * cos(t), y * sin(a), -z * cos(a) * sin(t)))
            if rough:
                v *= 1 + rough * (sin(3 * t + j * 0.87) + cos(7 * t - j * 1.1) * 0.6)
            if mat:
                v = mat @ v
            b.point(V(p) + v, rgb(c, 0.86 + 0.14 * sin(a)), (i / n, j / m))
    b.surface(start, n + 1, m + 1)


def ring(k, c, p, normal, r, wire, n=20):
    normal = V(normal).normalized()
    a = normal.orthogonal().normalized()
    d = normal.cross(a)
    tube(
        k,
        c,
        [
            V(p) + r * (a * cos(i * tau / n) + d * sin(i * tau / n))
            for i in range(n + 1)
        ],
        wire,
        6,
        normal,
    )


def plank(k, c, p, q, w, depth, d=(0, 0, 1), jag=0.008):
    # Bevelled, hand-hewn boards with grain down their length.
    a = V(p)
    t = V(q) - a
    L = t.length
    t.normalize()
    x = t.cross(V(d)).normalized()
    y = t.cross(x)
    w *= 0.5
    depth *= 0.5
    rim = min(0.013, depth * 0.28, w * 0.22)
    outline = [
        (-w + rim, -depth),
        (w - rim, -depth),
        (w, -depth + rim),
        (w, depth - rim),
        (w - rim, depth),
        (-w + rim, depth),
        (-w, depth - rim),
        (-w, -depth + rim),
    ]
    b = get(k)
    start = len(b.p)
    shift = u(0, 1)
    sy = u(0, 1)
    for j, h in enumerate([0, rim, L * 0.48, L - rim, L]):
        offset = jag * sin(h / L * pi)
        for i in range(9):
            r, s = outline[i % 8]
            v = a + t * h + x * (r + offset) + y * (s + offset * 0.38)
            b.point(
                v,
                rgb(c, 0.72 if j in (0, 4) else 1),
                (shift + r * 1.09 + s, sy + h * 0.47),
            )
    b.surface(start, 9, 5)
    b.f.extend(
        [tuple(range(start + 7, start - 1, -1)), tuple(range(start + 36, start + 44))]
    )


def arc(k, c, p, q, r, drift, steps=6):
    a = V(p)
    d = V(q) - a
    tube(
        k,
        c,
        [
            a + d * (i / steps) + V(drift) * sin(pi * i / steps)
            for i in range(steps + 1)
        ],
        r,
        6,
    )


# Two different people. Turn the nearer hand out toward us and let the other
# curl around it from below. The missing half of the gesture is behind it.
gold = 0xE6A348
black = 0x211810
ivory = 0xFFEFBF
skin = [0xEDC99E, 0xD3A58B]
cuff = [0x772425, 0x236058]
hx, hz = -1.42, 2.7


def hand(x, y, z):
    return V((hx + x, y, hz + z))


def join_hands():
    for idx, side in enumerate((-1, 1)):
        col = skin[idx]

        def p(x, y, z, side=side):
            return hand(x * side, y, -z * side)

        wrist = [
            p(*xyz)
            for xyz in [
                (0.442, -0.05, -0.092),
                (0.396, 0.121, -0.03),
                (0.328, 0.217, 0.022),
                (0.26, 0.31, 0.043),
                (0.225, 0.358, 0.051),
                (0.193, 0.394, 0.055),
                (0.149, 0.427, 0.054),
                (0.088, 0.457, 0.053),
                (0.035, 0.465, 0.05),
                (0.005, 0.466, 0.044),
            ]
        ]
        tube(
            "Skin",
            col,
            wrist,
            [0.123, 0.103, 0.08, 0.063, 0.056, 0.056, 0.076, 0.094, 0.084, 0.057],
            20,
            (0.88 * side, 0.56, 0),
            0.63,
            0.022,
            [0.15, 0.42, 0.71, 0.83, 0.94, 1, 0.97, 0.99, 0.96, 0.72],
        )
        # A scalloped cuff, embroidered edge and seam on the inside of the sleeve.
        sleeve = [
            p(*xyz)
            for xyz in [
                (0.44, -0.06, -0.085),
                (0.402, 0.121, -0.031),
                (0.331, 0.21, 0.019),
                (0.31, 0.245, 0.031),
                (0.299, 0.263, 0.035),
            ]
        ]
        tube(
            "Rags",
            cuff[idx],
            sleeve,
            [0.172, 0.145, 0.12, 0.097, 0.106],
            18,
            (0.88 * side, 0.56, 0),
            0.87,
            0.08,
            [0.21, 0.56, 0.94, 1, 0.84],
        )
        normal = (side * 0.558, -0.8, -0.123 * side)
        for t in (0, 0.026):
            ring(
                "Iron" if idx else "Gold",
                0xEFCD85,
                p(0.315 + t * 0.67, 0.239 - t, 0.029),
                normal,
                0.109,
                0.006,
            )
        for j in range(13):
            an = j * tau / 13
            a = p(
                0.289 + 0.088 * cos(an),
                0.278 + 0.062 * cos(an),
                0.034 + 0.083 * sin(an),
            )
            bean("Rags", 0xE6D2A8, a, (0.029, 0.026, 0.023), n=7, m=4)
        bean("Gold", gold, p(0.357, 0.188, 0.128), (0.025, 0.025, 0.009))
    # Near fingers travel over the far hand. Each joint has a different angle.
    for j in range(4):
        level = 0.527 - j * 0.04
        reach = [0.154, 0.187, 0.17, 0.13][j]
        down = [0.009, 0.013, 0.024, 0.044][j]
        rad = [0.021, 0.022, 0.0205, 0.018][j]
        coords = [
            (-0.106, level - 0.017, 0.043),
            (-0.016, level, 0.081),
            (0.02, level + 0.007, 0.084),
            (reach * 0.47, level + 0.011, 0.081),
            (reach * 0.68, level + 0.004, 0.07),
            (reach * 0.86, level - down * 0.55, 0.059),
            (reach, level - down, 0.042),
            (reach + 0.011, level - down - 0.006, 0.027),
        ]
        pts = [hand(*q) for q in coords]
        tube(
            "Skin",
            skin[0],
            pts,
            [rad * k for k in (1.15, 1.1, 1, 0.92, 1, 0.86, 0.75, 0.32)],
            12,
            rough=0.016,
            tints=[0.92, 0.96, 1, 0.98, 0.89, 1, 0.88, 0.71],
        )
        bean(
            "Nail",
            0xFFD5A5,
            hand(reach * 0.92, level - down * 0.9, 0.061),
            (0.018, 0.012, 0.005),
            (0.01, 0.65, -down * 5),
        )
        for k in (0, 0.009):
            arc(
                "Skin",
                0xB9876A,
                hand(reach * 0.48 + k, level + 0.022, 0.093),
                hand(reach * 0.48 + k, level, 0.095),
                0.0014,
                (-0.002, 0, 0.003),
            )
        if j == 2:
            q = hand(0.028, level + 0.005, 0.084)
            ring("Gold", 0xF4BC53, q, (1, 0.045, -0.04), 0.024, 0.007, 24)
            bean("Gold", gold, q + V((0, 0, 0.024)), (0.017, 0.015, 0.008))
            bean("Gold", 0xFFD792, q + V((0, 0, 0.032)), (0.009, 0.008, 0.005))
            tube(
                "Gold",
                gold,
                [
                    q + V((0, f, 0.026 - 0.5 * abs(f)))
                    for f in (-0.023, -0.01, 0, 0.01, 0.023)
                ],
                0.005,
                8,
            )
        # Underhand support, hooked towards the camera.
        px = -0.075 - 0.038 * j
        dy = j * 0.017
        tube(
            "Skin",
            skin[1],
            [
                hand(0.073, 0.43 - dy, -0.07),
                hand(0.008, 0.398 - dy, -0.078),
                hand(px + 0.035, 0.376 - dy, -0.053),
                hand(px, 0.375 - dy, -0.001),
                hand(px - 0.007, 0.376 - dy, 0.054),
                hand(px, 0.385 - dy, 0.085),
                hand(px + 0.01, 0.401 - dy, 0.091),
            ],
            [0.028, 0.026, 0.024, 0.021, 0.022, 0.019, 0.01],
            12,
        )
        bean(
            "Nail",
            0xF1C6A9,
            hand(px, 0.388 - dy, 0.1),
            (0.011, 0.015, 0.003),
            (0.19, 0, -0.52),
        )
    tube(
        "Skin",
        skin[0],
        [
            hand(-0.151, 0.447, 0.041),
            hand(-0.123, 0.508, 0.031),
            hand(-0.087, 0.551, 0.015),
            hand(-0.024, 0.564, -0.009),
            hand(0.012, 0.553, -0.034),
            hand(0.024, 0.55, -0.051),
        ],
        [0.049, 0.039, 0.032, 0.027, 0.023, 0.011],
        14,
    )
    tube(
        "Skin",
        skin[1],
        [
            hand(0.15, 0.428, -0.03),
            hand(0.143, 0.498, -0.034),
            hand(0.106, 0.552, -0.009),
            hand(0.054, 0.568, 0.021),
            hand(0.003, 0.565, 0.046),
            hand(-0.037, 0.553, 0.058),
            hand(-0.046, 0.548, 0.055),
        ],
        [0.048, 0.042, 0.034, 0.028, 0.027, 0.023, 0.012],
        14,
    )
    bean(
        "Nail",
        0xF7C7AC,
        hand(-0.021, 0.563, 0.079),
        (0.019, 0.011, 0.006),
        (-0.4, 0.15, 0.26),
        12,
    )


layer = "Vow"
join_hands()


def sq(x):
    return x * x


def earth(x, z):
    a = (
        sin(9 * x + 2 * z) * 0.027
        + 0.013 * sin(23 * z + 6 * x)
        + 0.018 * sin(17 * x - 5 * z)
    )
    mound = exp(-sq((x + 1.49) / 1.32) - sq((z - 2.67) / 0.47)) + 0.95 * exp(
        -sq((x - 2.55) / 1.4) - sq((z - 2.96) / 0.83)
    )
    return (
        min(0.15, -0.044 + a + 0.138 * mound + 0.015 * cos(5.3 * x - 7 * z))
        - 0.48 * max(0, abs(x + 1.12) - 5.25, z - 4.04) ** 2
    )


layer = "Ground"
rock = [0x67554A, 0x423E37, 0x414939, 0x767061, 0x43332A]
greens = [0x374433, 0x899045, 0x576A36, 0x354334, 0x778749, 0x495C43, 0x355346]
wood = [0x643A28, 0x885735, 0x674532, 0x624437, 0x624935, 0x51382A]
soil = [0x4B372A, 0x56372D, 0x613720, 0x433326, 0x564835]


def bed():
    b = get("Wet")
    w = 153
    d = 75
    for j in range(d):
        for i in range(w):
            x = 4.91 - i * 11.96 / (w - 1)
            z = j * 4.86 / (d - 1)
            y = earth(x, z)
            color = rgb(
                0x493729, 0.75 + 1.84 * y + 0.16 * sin(9 * x + z * 2) + u(-0.14, 0.11)
            )
            b.point((x, y, z), color, (x * 0.85, z * 0.85))
    b.surface(0, w, d)
    # Mossy plank walk and a staggered run of old brick.
    for i in range(19):
        z = 0.09 + i * 0.205
        width = 0.69 + u(-0.066, 0.15)
        x = 0.067 + 0.092 * sin(z * 1.76)
        left = (x - width, -0.053, z)
        right = (x + width, -0.053, z + u(-0.034, 0.034))
        plank(
            "Wood",
            rgb(pick(wood), 1.57),
            left,
            right,
            0.195,
            0.11,
            (0, 1, 0),
            u(-0.01, 0.01),
        )
        for pt, s in [(left, 1), (right, -1)]:
            if u(0, 1) < 0.74:
                bean(
                    "Iron",
                    0x88614C,
                    (pt[0] + s * 0.11, 0.007, pt[2]),
                    (0.018, 0.009, 0.017),
                    n=6,
                    m=3,
                )
    for x in range(-6, 4):
        if x == -1 or x == 0:
            continue
        for z in (0.5, 1.5):
            for i in range(3):
                x0 = x + (i - 1) * 0.321
                for j in (-1, 1):
                    v = z + j * 0.224 + u(-0.018, 0.018)
                    plank(
                        "Slate",
                        pick(rock),
                        (x0, -0.077, v - 0.208),
                        (x0 + u(-0.017, 0.017), -0.073, v + 0.221),
                        0.301,
                        0.141,
                        (0, 1, 0),
                    )
    # A thin film on the low ground.
    b = get("Water")
    for p in [
        (-6.48, -0.035, 0.03),
        (-6.48, -0.035, 3.98),
        (4.36, -0.035, 3.98),
        (4.36, -0.035, 0.03),
    ]:
        b.point(p, 0x32433C, (p[0], p[2]))
    b.f.append((0, 1, 2, 3))
    for j in range(850):
        x = u(-6.3, 4.27)
        z = u(0.15, 4.16)
        if abs(x) < 0.79 or z < 1.93:
            continue
        y = earth(x, z)
        size = u(0.009, 0.058)
        bean(
            "Dirt",
            pick(soil),
            (x, y, z),
            (size * 1.24, size * 0.75, size),
            (0, u(-1, 1), 0),
            6,
            4,
            0.14,
        )
    for j in range(43):
        x = u(-6.15, 4)
        z = u(2, 4.16)
        if abs(x) < 0.79:
            continue
        steps = 9
        tube(
            "Bark",
            pick(wood),
            [
                (
                    x + sin(j + i * 0.75) * 0.14 + i / 18,
                    earth(x + i / 18, z + i / 15) + 0.018,
                    z + i / 15,
                )
                for i in range(steps)
            ],
            [0.034 * (1 - i / 9) for i in range(steps)],
            6,
            rough=0.126,
        )
    for i in range(124):
        x = u(-6.49, 4.43)
        z = 3.89 + u(-0.16, 0.19)
        if abs(x) < 0.97:
            continue
        r = u(0.04, 0.18)
        bean(
            "Slate",
            pick(rock),
            (x, earth(x, z) - 0.014, z),
            (1.2 * r, r * 0.83, r),
            (0, u(-1, 1), 0),
            7,
            4,
            0.15,
        )


bed()


def reaching(x, z, height, tilt, twist, gesture):
    # Local joints. Each successive phalanx curls away from the back of the hand.
    col = pick([0xD1AE89, 0xE3BB95, 0xB8A782, 0xABB58F, 0xC0AD99, 0xAA906C])
    scale = u(0.74, 1.26)
    m = Euler((u(-0.28, 0.25), twist, tilt)).to_matrix()
    y = earth(x, z)
    origin = V((x, y, z))

    def p(a, b, d=0):
        return origin + m @ V((a * scale, b, d * scale))

    tube(
        "Skin",
        col,
        [
            p(0.033, -0.126),
            p(0.02, 0.02),
            p(0.019, height * 0.38, -0.023),
            p(-0.01, height * 0.79),
            p(0, height),
            p(0.006, height + 0.08 * scale),
            p(0.004, height + 0.155 * scale),
            p(0, height + 0.179 * scale),
        ],
        [t * scale for t in (0.112, 0.106, 0.08, 0.056, 0.058, 0.094, 0.1, 0.078)],
        13,
        m @ V((1, 0, 0)),
        0.648,
        0.047,
        [0.05, 0.14, 0.53, 0.74, 0.96, 1, 0.89, 0.82],
    )
    for j in range(4):
        x0 = (j - 1.5) * 0.045
        a = x0 * gesture * 2.7 + 0.036
        step = [0.153, 0.191, 0.174, 0.133][j] * scale
        q = p(x0, height + 0.153 * scale)
        bend = u(0.07, 0.65) + (1 - min(1, gesture)) * 0.65
        pts = [q]
        for i, d in enumerate((0.18, 0.32, 0.28, 0.18, 0.04)):
            v = bend * i * 0.74 - 0.14
            q = q + m @ V(
                (d * step * sin(a), d * step * cos(v) * cos(a), -d * step * sin(v))
            )
            pts.append(q)
        r = 0.02 * scale * (0.86 if j == 3 else 1)
        tube(
            "Skin",
            col,
            pts,
            [r * f for f in (1.32, 1.08, 0.96, 0.91, 0.74, 0.24)],
            8,
            tints=[0.92, 0.98, 0.85, 1, 0.77, 0.41],
        )
        tube(
            "Nail",
            0xB7A586,
            [pts[-2], pts[-1], pts[-1] + (pts[-1] - pts[-2]) * 0.63],
            [r * 0.71, r * 0.68, 0.001],
            6,
        )
    tube(
        "Skin",
        col,
        [
            p(-0.05, height + 0.04 * scale),
            p(-0.091, height + 0.084 * scale, -0.012),
            p(-0.137, height + 0.115 * scale, -0.054),
            p(-0.163, height + 0.171 * scale, -0.08),
            p(-0.161, height + 0.198 * scale, -0.096),
        ],
        [scale * v for v in (0.04, 0.036, 0.028, 0.021, 0.006)],
        9,
    )


# Freshly turned earth overlaps both cuffs. Each mound has a higher outer lip.
R.seed(1764)
layer = "Mounds"
for s in (-1, 1):
    for j in range(90):
        a = u(0, tau)
        r = u(0.126, 0.291)
        x = hx + 0.393 * s + r * cos(a)
        z = hz - 0.043 * s + r * sin(a)
        h = 0.164 + 0.015 * cos(3 * a) - 0.41 * (r - 0.125) + s * cos(a) * 0.021
        b = u(0.028, 0.067)
        bean(
            "Dirt",
            pick(soil),
            (x, h, z),
            (b * 1.1, b * u(0.79, 1.18), b),
            (0, a, u(-0.68, 0.7)),
            9,
            6,
            0.098,
        )
    for j in range(44):
        a = u(0, tau)
        r = u(0.101, 0.151)
        x = hx + 0.379 * s + r * cos(a)
        z = hz - 0.042 * s + r * sin(a)
        b = u(0.004, 0.023)
        bean(
            "Dirt",
            pick(soil),
            (x, u(0.185, 0.222), z),
            (b, b * 0.92, b),
            None,
            6,
            3,
            0.18,
        )
R.seed(7291)
layer = "Harvest"
for args in [
    (-3.43, 2.52, 0.68, -0.24, 0.46, 1.8),
    (-2.87, 3.1, 0.3, 0.43, 1.1, 0.2),
    (-2.55, 2.15, 0.42, -0.49, -1.89, 1.1),
    (-0.8, 1.97, 0.235, -0.78, 2.24, 1.66),
    (-4.25, 3.32, 0.48, 0.59, 1.89, 0.8),
    (1.42, 2.28, 0.52, 0.33, -0.77, 2.18),
    (1.98, 3.06, 0.38, -0.36, 1.45, 0.2),
    (2.89, 2.23, 0.84, 0.17, -0.37, 1.36),
    (3.48, 3.14, 0.21, 0.9, -1.22, 1.4),
    (4.07, 1.54, 0.48, -0.35, -1.18, 0.26),
    (-5.82, 1.74, 0.51, -0.66, 0.08, 1.5),
]:
    reaching(*args)
for x, z, sign in [(-4.96, 2.24, 1), (2.53, 3.3, -1)]:
    col = 0xB79B80
    tube(
        "Skin",
        col,
        [
            (x, -0.06, z),
            (x, 0.145, z),
            (x + 0.063 * sign, 0.406, z),
            (x + 0.1 * sign, 0.483, z),
            (x + 0.016 * sign, 0.542, z),
            (x - 0.107 * sign, 0.584, z + 0.009),
        ],
        [0.155, 0.131, 0.079, 0.084, 0.085, 0.081],
        13,
        rough=0.028,
        tints=[0.12, 0.18, 0.75, 0.9, 0.98, 0.98],
    )
    for j in range(5):
        a = z + (j - 2) * 0.034
        beam(
            "Skin",
            col,
            (x - 0.081 * sign, 0.587, a),
            (x - (0.211 - j * 0.016) * sign, 0.614, a),
            0.022,
            0.013,
            8,
        )
        bean(
            "Skin",
            col,
            (x - (0.211 - j * 0.016) * sign, 0.614, a),
            (0.027, 0.021, 0.016),
            n=7,
            m=4,
        )


def leaf(c, p, d, w, bend, axis=(1, 0, 0)):
    b = get("Leaf")
    a = V(p)
    direction = V(d)
    side = V(axis).cross(direction).normalized() * w
    start = len(b.p)
    for i, t in enumerate((0, 0.25, 0.65, 1)):
        mid = a + direction * t + V(bend) * sin(t * pi)
        for s in (-1, 0, 1):
            v = (
                mid
                + side * (s * [0.024, 0.81, 1, 0.01][i])
                + V((0, w * 0.32 if not s else 0, 0))
            )
            b.point(v, rgb(c, (0.58 + 0.14 * i) * (1 if s else 1.24)), (s * 0.25, t))
    b.surface(start, 3, 4)


def grass(x, y, z, height, count=6):
    b = get("Sedge")
    for _ in range(count):
        a = u(0, tau)
        len0 = u(0.56, 1.37) * height
        w = u(0.027, 0.086) * height
        d = V((cos(a), 0, sin(a)))
        anchor = V((x, y, z)) + d * u(0.016, 0.14) * height
        side = V((-sin(a), 0, cos(a))) * w
        c = pick(greens)
        mid = anchor + d * (len0 * 0.219) + V((0, len0 * 0.67, 0))
        tip = anchor + d * u(0.15, 0.83) * len0 + V((0, len0, 0))
        i = len(b.p)
        for pt, col in [
            (anchor - side, 0.24),
            (anchor + side, 0.27),
            (mid - side, 0.81),
            (mid + side, 0.77),
            (tip, 1.45),
        ]:
            b.point(pt, rgb(c, col), (0, 0))
        b.f.extend([(i, i + 1, i + 3, i + 2), (i + 2, i + 3, i + 4)])


layer = "Rushes"
for _ in range(780):
    x = u(-6.6, 4.5)
    z = u(0, 4.12)
    if abs(x) < 0.756 or (z < 1.91 and 0.22 < z and -6.08 < x < 2.6):
        continue
    h = u(0.076, 0.398) if abs(x) > 2.34 else u(0.037, 0.184)
    grass(x, earth(x, z) - 0.018, z, h)
for i in range(190):
    x = u(-6.55, 4.4)
    z = u(2.07, 4.06)
    if abs(x) < 0.91 or (abs(x - hx) < 0.59 and abs(z - hz) < 0.33):
        continue
    y = earth(x, z)
    for j in range(4):
        t = tau * j / 4 + u(0.01, 0.92)
        a = u(0.068, 0.27)
        leaf(
            pick(greens),
            (x, y, z),
            (a * cos(t), a * u(0.26, 1), a * sin(t)),
            a * 0.259,
            (0, a * 0.26, 0),
            (0, 1, 0),
        )
    if i % 6 == 0:
        q = V((x + 0.087, y + u(0.13, 0.35), z))
        beam("Stem", 0x96A366, (x, y, z), q, 0.006, 0.003, 5)
        for k in range(6):
            a = tau * k / 6
            bean(
                "Petal",
                0xF6E2B9,
                q + V((0.031 * cos(a), 0.002, 0.031 * sin(a))),
                (0.023, 0.007, 0.013),
                (0, -a, 0.2),
                6,
                3,
            )
        bean("Petal", 0xD28A2F, q, (0.019, 0.014, 0.019), n=6, m=3)


layer = "Walls"
R.seed(996)
dark = 0x291E1A
moss = [0x566126, 0x444922, 0x445033, 0x5D5A29, 0x79843B]
sill = 0x795030


def post(a, b, width, depth=None, c=dark):
    plank("Wood", c, a, b, width, depth or width)


def ledge(x, y, z, w, h, d, c=dark):
    post((x - w / 2, y, z), (x + w / 2, y, z), h, d, c)


def window(x, y, width, height):
    # Leaded diamond lattice over uneven horn panes.
    ledge(x, y, -0.101, width + 0.19, height + 0.25, 0.14, 0x1B1715)
    for i in range(2):
        for j in range(4):
            q = x + width * (i * 0.5 - 0.25)
            yy = y + height * ((j + 0.5) / 4 - 0.5)
            plank(
                pick(["Pane", "Pane", "Honey"]),
                0xCE8242,
                (q - width * 0.247, yy, 0.005),
                (q + width * 0.247, yy, 0.005),
                height * 0.25,
                0.029,
            )
    for i in (-1, 0, 1):
        q = x + i * width * 0.5
        post(
            (q, y - height * 0.5 - 0.047, 0.049),
            (q, y + height * 0.5 + 0.054, 0.049),
            0.091 if i else 0.048,
            0.109,
            sill,
        )
    for i in (-1, 1):
        yy = y + i * height * 0.5
        ledge(x, yy, 0.079, width + 0.286, 0.087, 0.266, sill)
    ledge(x, y + 0.122, 0.079, width + 0.09, 0.053, 0.106)
    for s in (-1, 1):
        for k in range(-5, 6):
            low = max(-width / 2, (-height / 2 - 0.304 * k) / 1.52)
            hi = min(width / 2, (height / 2 - 0.304 * k) / 1.52)
            if hi - low > 0.005:
                beam(
                    "Iron",
                    0x342622,
                    (x + s * low, y + 0.304 * k + 1.52 * low, 0.049),
                    (x + s * hi, y + 0.304 * k + 1.52 * hi, 0.049),
                    0.01,
                    0.01,
                    5,
                )
    for i in (-1, 1):
        q = x + i * (width * 0.5 + 0.043)
        p = q + 0.246 * i
        for j in range(3):
            off = (j - 1) * 0.142
            post(
                (p + off, y - height * 0.51, 0.113),
                (p + off - i * 0.038, y + height * 0.5, 0.111),
                0.136,
                0.056,
                pick(wood),
            )
        for t in (-1, 1):
            ledge(p, y + t * height * 0.35, 0.178, 0.49, 0.068, 0.074)
        post(
            (p - 0.163, y - height * 0.347, 0.179),
            (p + 0.17, y + height * 0.345, 0.179),
            0.068,
            0.068,
            sill,
        )


for side, span in ((-1, 6.51), (1, 4.52)):
    ledge(side * (span + 0.67) / 2, 1.378, -0.348, span - 0.67, 3.49, 0.173, 0x211711)
    for i in range(11):
        y = 0.144 + i * 0.284
        post(
            (side * 0.62, y, -0.18),
            (side * span, y + u(-0.12, 0.12), -0.182),
            0.31,
            0.119,
            rgb(pick(wood), 0.83),
        )
    for x in [0.69, 1.51, 3.39, 4.42] + ([5.64, 6.41] if side < 0 else []):
        post(
            (x * side, -0.06, -0.035),
            (x * side + u(-0.099, 0.099), 3.12, -0.024),
            u(0.155, 0.276),
            0.216,
            rgb(dark, 1.49),
        )
    ledge(side * (span + 0.69) / 2, 0.175, -0.006, span - 0.69, 0.193, 0.196)
    post((1.41 * side, 0.271, 0.011), (0.72 * side, 1.318, 0.032), 0.112, 0.144, sill)
    for i in range(4):
        ledge(
            side * (span + 0.69) / 2,
            0.057 + i * 0.108,
            -0.023,
            span - 0.69,
            0.054,
            0.14,
            pick(wood),
        )
window(-2.41, 1.447, 1.014, 1.276)
window(2.42, 1.401, 0.959, 1.149)
window(-5.011, 1.518, 0.67, 1.04)
# Recess, jambs, the dark inner hall and a door swung out to the left.
for s in (-1, 1):
    post((s * 0.639, 0, 0.001), (s * 0.598, 2.037, -0.06), 0.192, 0.278, sill)
    for w in range(4):
        ledge(0.64 * s, 0.13 + w * 0.09, 0.033, 0.24, 0.082, 0.296, 0x503320)
    plank(
        "Wood",
        pick(wood),
        (s * 0.62, 0, -1.22),
        (s * 0.62, 2.34, -1.22),
        2.22,
        0.108,
        (1, 0, 0),
    )
for i in range(9):
    ledge(0, 1.919 + 0.15 * i, -0.133, 1.263, 0.155, 0.16, pick(wood))
for y in (0.057, 0.116):
    ledge(0, y, 0.006, 1.28, 0.059, 0.376, sill)
for i in range(12):
    plank(
        "Wood",
        pick(wood),
        (-0.56, 0.075, -0.12 - i * 0.18),
        (0.56, 0.075, -0.12 - i * 0.18),
        0.171,
        0.051,
        (0, 1, 0),
    )
    ledge(0, i * 0.197, -2.16, 1.28, 0.213, 0.148, 0x693521)
for i in range(5):
    q = -0.33 + i * 0.129
    beam("Wood", 0x351E15, (q, 0.07, -1.997), (q, 0.692, -1.99), 0.032)
ledge(-0.085, 0.711, -1.989, 0.76, 0.047, 0.246)
for i in range(5):
    q = -0.41 + i * 0.116
    h = u(0.127, 0.35)
    beam("Rags", ivory, (q, 0.73, -1.932), (q, 0.73 + h, -1.932), 0.029)
    bean("Lamp", 0xFFAC69, (q, 0.76 + h, -1.932), (0.019, 0.046, 0.017), n=6, m=4)
# Pointed portico with worn brass bolts, hinge leaves and ring pull.
for s in (-1, 1):
    post((s * 0.88, 1.84, 0.077), (0, 2.39, 0.11), 0.154, 0.197, sill)
    for i in range(3):
        bean("Iron", 0x5D4739, (s * 0.64, 0.47 + 0.66 * i, 0.161), (0.036, 0.04, 0.022))
ledge(0, 1.91, 0.121, 1.67, 0.147, 0.235)
ring("Gold", 0xAF804A, (0, 2.103, 0.09), (0, 0, 1), 0.115, 0.022)


def door(a, y, z):
    return V((-0.533 - 0.602 * a + 0.798 * z, y, 0.034 + 0.798 * a + 0.602 * z))


for i in range(6):
    a = 0.082 + 0.168 * i
    plank(
        "Wood",
        pick(wood),
        door(a, 0.121, 0),
        door(a, 1.816 - u(0.01, 0.079), 0),
        0.166,
        0.089,
        (0.798, 0, 0.602),
    )
for y in (0.427, 1.562):
    plank(
        "Iron",
        0x795443,
        door(0.003, y, 0.064),
        door(0.769, y, 0.064),
        0.087,
        0.041,
        (0.798, 0, 0.602),
    )
    for i in range(4):
        bean("Iron", 0x916337, door(0.085 + 0.186 * i, y, 0.092), (0.023, 0.026, 0.023))
ring("Gold", 0xB68451, door(0.82, 0.93, 0.102), (0.798, 0, 0.602), 0.078, 0.014)
bean("Gold", 0xAA8432, door(0.82, 1.024, 0.084), (0.038, 0.037, 0.045))

layer = "Eaves"
for i in range(7):
    x = -6.32 + i * 1.711
    post((x, 1.935, -0.025), (x, 2.751, 0.7), 0.136, 0.14, sill)
    plank("Wood", pick(wood), (x, 2.638, -1.1), (x, 2.638, 1.07), 0.19, 0.18, (0, 1, 0))
ledge(-1, 2.43, 0.418, 11.87, 0.154, 0.211, sill)
for j in range(8):
    for i in range(36):
        x = -6.974 + i * 0.333 + (j % 2) * 0.159
        y = 2.61 + 0.366 * j + 0.041 * cos(1.3 * x + j * 0.53)
        z = 1.106 - 0.303 * j
        plank(
            "Slate",
            pick([0x3E4543, 0x454239, 0x51483C, 0x414949, 0x3B4145]),
            (x, y + u(-0.045, 0.045), z + u(-0.038, 0.052)),
            (x + 0.032, y + 0.452, z - 0.39),
            0.337,
            0.052,
            (0, 0.68, 0.72),
        )
        if u(0, 1) < 0.47:
            bean(
                "Dirt",
                pick(moss),
                (x, y + 0.067, z - 0.013),
                (0.192, 0.073, 0.086),
                (0.394, 0, 0.04),
                7,
                4,
                0.169,
            )
# Narrow peaked eyebrow over the door.
for side in (-1, 1):
    for j in range(9):
        x = j * 0.124 * side
        y = 3.15 - j * 0.083
        plank(
            "Slate",
            0x454334,
            (x, y + 0.528, -0.125),
            (x, y, 1.147),
            0.149,
            0.124,
            (0.669 * side, 1, 0.26),
        )
    post((0, 3.109, 1.154), (side * 1.2, 2.254, 1.154), 0.137, 0.128, sill)
    post((0, 3.234, 1.158), (side * 1.232, 2.389, 1.158), 0.04, 0.154, 0x995827)
for j in range(140):
    x = u(-6.66, 4.66)
    z = u(0.87, 1.044)
    h = u(0.049, 0.416)
    if abs(x) < 0.98:
        continue
    bean("Dirt", pick(moss), (x, 2.598, z), (0.125, 0.101, 0.142), None, 6, 3, 0.18)
    tube(
        "Leaf",
        pick(moss),
        [(x, 2.627, z), (x - 0.013, 2.521, z), (x + 0.013, 2.48 - h, z + 0.018)],
        [0.034, 0.024, 0.002],
        5,
        rough=0.14,
    )


def lamp(x, y, z, big, chain):
    r = 0.16 * big
    q = V((x, y, z))
    for s in (-1, 1):
        beam(
            "Iron",
            0x755332,
            q + V((0, 1.17 * s * r, 0)),
            q + V((0, 1.44 * s * r, 0)),
            r * 1.01,
            n=8,
        )
        ring(
            "Gold",
            0x9A6A32,
            q + V((0, 1.17 * s * r, 0)),
            (0, 1, 0),
            r * 0.946,
            r * 0.056,
            12,
        )
    beam(
        "Iron",
        0x514331,
        q + V((0, r * 1.39, 0)),
        q + V((0, r * 2.08, 0)),
        r * 1.23,
        r * 0.372,
        8,
    )
    for j in range(6):
        a = j * tau / 6
        p = V((0.766 * r * cos(a), 0, 0.766 * r * sin(a)))
        beam(
            "Iron",
            0x593A2A,
            q + p - V((0, r * 1.17, 0)),
            q + p + V((0, r * 1.17, 0)),
            r * 0.064,
            n=5,
        )
    beam("Honey", 0xFF9A29, (x, y - r, z), (x, y + 0.97 * r, z), 0.675 * r, n=6)
    bean("Lamp", 0xFFEF88, q, (r * 0.69, r * 0.878, r * 0.697), n=8, m=5)
    ring("Iron", 0x4A2D21, (x, y + 2.318 * r, z), (0, 0, 1), r * 0.373, 0.016, 12)
    for i in range(chain):
        ring(
            "Iron",
            0x493729,
            (x, y + 2.938 * r + 0.064 * i, z),
            (i % 2, 0, (1 - i % 2)),
            0.037,
            0.009,
            9,
        )


layer = "Lamps"
lamp(1.122, 1.479, 0.38, 0.96, 12)
lamp(-3.571, 1.263, 0.513, 0.69, 18)
layer = "Votive"
lamp(-2.133, 0.347, 2.837, 0.54, 0)
bean(
    "Slate",
    0x795640,
    (-2.134, 0.163, 2.84),
    (0.182, 0.083, 0.162),
    n=9,
    m=5,
    rough=0.06,
)

layer = "Vines"
for i in range(39):
    x = pick([-4.1, -3.28, -1.59, 1.59, 3.49, 4.02]) + u(-0.228, 0.228)
    h = u(0.546, 2.79)
    ph = u(0, 6)
    ps = [
        V(
            (
                x + 0.167 * sin(1.38 * j + ph),
                h * (1 - j / 12),
                0.233 + sin(j * 0.657) * 0.068,
            )
        )
        for j in range(13)
    ]
    tube("Bark", 0x544022, ps, [0.019 + 0.013 * j / 12 for j in range(13)], 6)
    for j, p in enumerate(ps):
        size = u(0.084, 0.235)
        sign = (-1) ** j
        leaf(
            pick(greens),
            p,
            (sign * size, -size * 0.646, 0.061),
            size * 0.475,
            (0, 0.046, 0.051),
            (0, 0, 1),
        )
        if j > 8 and i % 3 == 0:
            bean("Dirt", pick(moss), p, (0.091, 0.089, 0.056), n=7, m=4, rough=0.194)
for i in range(88):
    x = u(-6.4, 4.5)
    if abs(x) < 0.743:
        continue
    grass(x, 0, 0.167, u(0.216, 0.57))


# Waterlogged loam clinging to each sleeve and compacted around the other limbs.
layer = "Mounds"
R.seed(77)
for cx, cz in [
    (hx - 0.396, hz + 0.048),
    (hx + 0.396, hz - 0.048),
    (-3.43, 2.52),
    (-2.87, 3.1),
    (-2.55, 2.15),
    (-0.8, 1.97),
    (1.42, 2.28),
    (1.98, 3.06),
    (2.89, 2.23),
    (3.48, 3.14),
    (-4.25, 3.32),
]:
    near = abs(cx - hx) < 0.52
    b = get("Wet")
    start = len(b.p)
    for j in range(10):
        for i in range(39):
            a = i * tau / 38
            r = (
                0.102
                + 0.031 * j
                + 0.017 * sin(a * 3 + cx)
                + 0.012 * sin(a * 9 + j * 0.63)
            )
            x = cx + cos(a) * r
            z = cz + sin(a) * r
            fall = 1 - j / 9
            h = earth(x, z)
            h = max(h, h * fall * 0.33 + (0.184 if near else 0.124) * fall**0.57)
            h += u(-0.011, 0.011) + 0.017 * cos(a * 7 + j * 0.228)
            b.point((x, h, z), rgb(0x51341D, u(0.55, 1.09)), (x * 2, z * 2))
    b.surface(start, 39, 10)
    for j in range(14):
        a = u(0, tau)
        r = u(0.17, 0.35)
        x = cx + r * sin(a)
        z = cz + r * cos(a)
        y = earth(x, z)
        grass(x, y, z, u(0.041, 0.108), 4)
layer = "Thicket"
# Twisted alder roots and rushes crop the edges of the diorama.
for i in range(17):
    x = pick([-1, 1]) * u(3.92, 7.1)
    z = u(0.3, 4.53)
    if -5.7 < x < 3.96 and z < 2:
        continue
    for _ in range(3):
        qx = x + u(-0.3, 0.3)
        qz = z + u(-0.3, 0.3)
        s = u(-0.35, 0.35)
        pts = [
            (qx, -0.48, qz),
            (qx, 0.46, qz),
            (qx + s, 1.25, qz + 0.132),
            (qx + s * 3, 2.07, qz + 0.022),
            (qx + s * 4, 4, qz - 0.26),
            (qx + s * 7, 6, qz + 0.81),
        ]
        tube(
            "Bark",
            pick(wood),
            pts,
            [0.262, 0.18, 0.103, 0.071, 0.047, 0.009],
            9,
            rough=0.112,
        )
        for j in range(2):
            t = V(pts[j + 2])
            tube(
                "Bark",
                dark,
                [
                    t,
                    t + V((s + u(-0.7, 0.7), 0.59, 0.18)),
                    t + V((s + u(-0.66, 0.66), 1.87, 0.39)),
                ],
                [0.068, 0.022, 0.005],
                7,
            )
        for j in range(4):
            q = V(pts[0])
            a = u(0, tau)
            d = V((cos(a), 0, sin(a)))
            tube(
                "Bark",
                dark,
                [
                    q + V((0, 0.93, 0)),
                    q + d * 0.32 + V((0, 0.63, 0)),
                    q + d * 0.57 + V((0, 0.38, 0)),
                    q + d + V((0, 0.169, 0)),
                ],
                [0.103, 0.09, 0.069, 0.021],
                7,
                rough=0.14,
            )
for side in [-1, 1]:
    for j in range(72):
        x = u(2.78, 4.56) * side
        z = u(3.54, 4.52)
        y = earth(x, z)
        grass(x, y, z, u(0.18, 0.67))
        if j % 5:
            continue
        h = u(0.5, 1.36)
        end = V((x + u(-0.12, 0.12), y + h, z))
        beam("Sedge", 0x5C6033, (x, y, z), end, 0.013, 0.008, 5)
        beam("Sedge", 0x79432B, end, end + V((0.039, 0.213, 0)), 0.043, 0.032, 7)
# Airy hanging moss and scattered leaves keep the frame irregular.
layer = "Veil"
for x in (-5.61, -4.73, -3.22, -1.62, 1.67, 3.56):
    for j in range(21):
        a = x + u(-0.32, 0.32)
        z = u(0.584, 1.098)
        h = u(0.24, 1.311)
        pts = [
            V(
                (
                    a + 0.054 * sin(t * 1.2 + j),
                    2.675 - t * h * 0.118,
                    z + 0.05 * sin(0.54 * t),
                )
            )
            for t in range(10)
        ]
        tube("Sedge", pick(moss), pts, [0.02 - 0.0019 * i for i in range(10)], 5)
        for p in pts[::2]:
            if R.random() < 0.54:
                leaf(
                    pick(greens),
                    p,
                    (u(-0.118, 0.118), u(-0.223, -0.057), 0.063),
                    0.049,
                    (0.02, 0.01, 0.042),
                    (0, 0, 1),
                )


for (name, kind), b in batches.items():
    obj = b.finish(name + "_" + kind, kind)
    obj.select_set(True)
print("Mesh", sum(len(b.p) for b in batches.values()), "verts", flush=True)
glb = out / "garden.glb"
bpy.ops.export_scene.gltf(
    filepath=str(glb),
    export_format="GLB",
    use_selection=True,
    export_yup=True,
    export_vertex_color="ACTIVE",
    export_texcoords=True,
    export_materials="EXPORT",
    export_cameras=False,
    export_lights=False,
)
(out / "garden.glb.gz").write_bytes(
    gzip.compress(glb.read_bytes(), compresslevel=7, mtime=0)
)


def light(name, position, tint, power, r):
    l = bpy.data.lights.new(name, "POINT")
    l.color = rgb(tint)
    l.energy = power
    l.shadow_soft_size = r
    o = bpy.data.objects.new(name, l)
    sc.collection.objects.link(o)
    o.location = XYZ(position)
    return o


sun = light("Skylight", (-5, 7, -4), 0x92CAFC, 2, 1)
sun.data.type = "SUN"
sun.data.angle = 0.3
sun.rotation_euler = V(XYZ((4, -6, 2))).to_track_quat("-Z", "Y").to_euler()
light("Votive", (-1.952, 0.43, 2.94), 0xFFAC5C, 6.5, 0.096)
light("Threshold", (-0.13, 1.11, 0.21), 0xFFAF54, 97, 0.36)
light("Oil", (1.12, 1.45, 0.665), 0xFF922B, 37, 0.19)
light("Window", (-2.42, 1.4, 0.11), 0xFF9B4B, 39, 0.32)
light("Hall", (-0.022, 1.16, -1.53), 0xFF8929, 27, 0.133)
light("Hanging", (-3.5, 1.33, 0.728), 0xFF9737, 21, 0.156)
light("Rim", (3.11, 4.2, 3.8), 0x8BCBD9, 532, 2.1)


def camera(name, target, dist, half, bearing, pitch, focus):
    cam = bpy.data.cameras.new(name)
    cam.lens = cam.sensor_width * dist / (2 * half * 16 / 9)
    cam.clip_start = 0.02
    cam.dof.use_dof = True
    cam.dof.focus_distance = dist
    cam.dof.aperture_fstop = focus
    o = bpy.data.objects.new(name, cam)
    sc.collection.objects.link(o)
    f = V((sin(bearing) * cos(pitch), sin(pitch), cos(bearing) * cos(pitch)))
    o.location = XYZ(V(target) + f * dist)
    o.rotation_euler = (
        (-o.location + V(XYZ(target))).to_track_quat("-Z", "Y").to_euler()
    )
    return o


gate = camera("South door", (-0.57, 1.039, 1.66), 6.68, 1.91, -0.165, 0.222, 2.8)
vow = camera("In the mud", (-1.42, 0.352, 2.7), 1.69, 0.374, 0.076, 0.327, 2.8)
# A little blue-green air between the visitor and the door.
if not sc.world.node_tree:
    sc.world.use_nodes = True
sky = sc.world.node_tree
sky.nodes.get("Background").inputs[0].default_value = (0.092, 0.161, 0.192, 1)
sky.nodes.get("Background").inputs[1].default_value = 0.59
vol = bpy.data.materials.new("Marsh air")
if not vol.node_tree:
    vol.use_nodes = True
tree = vol.node_tree
scatter = tree.nodes.new("ShaderNodeVolumeScatter")
scatter.inputs["Density"].default_value = 0.027
scatter.inputs["Color"].default_value = (0.31, 0.482, 0.49, 1)
scatter.inputs["Anisotropy"].default_value = 0.37
sink = tree.nodes.get("Material Output")
tree.nodes.remove(tree.nodes.get("Principled BSDF"))
tree.links.new(scatter.outputs[0], sink.inputs["Volume"])
bpy.ops.mesh.primitive_cube_add(size=24, location=(0, 0, 4))
box = bpy.context.object
box.name = "Marsh air"
box.display_type = "WIRE"
box.data.materials.append(vol)
sc.cycles.volume_bounces = 1
sc.camera = gate
bpy.ops.wm.save_as_mainfile(filepath=str(out / "South Door.blend"))
if "--render" in argv:
    sc.render.resolution_x, sc.render.resolution_y = (
        (1600, 900) if "--final" in argv else (960, 540)
    )
    if "--final" in argv:
        sc.cycles.samples = 28
    for cam, path in [(vow, "Vow"), (gate, "Door")]:
        sc.camera = cam
        sc.render.filepath = str(out / (path + ".png"))
        bpy.ops.render.render(write_still=True)
