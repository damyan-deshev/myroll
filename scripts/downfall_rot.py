"""Sculpt the marsh specimens in a private Blender process.

blender -b --factory-startup --python-exit-code 1 -P scripts/downfall_rot.py -- /absolute/staging
Local Y is height, +Z faces the viewer. Parts share one vertex-painted surface
so each specimen can be instanced, lit and clipped on either table.
"""

import gzip
import math
import random
import sys
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler
from mathutils import Vector as V

out = Path(sys.argv[sys.argv.index("--") + 1])
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
paint = bpy.data.materials.new("Stained clay")
if not paint.node_tree:
    paint.use_nodes = True
nodes = paint.node_tree.nodes
dye = nodes.new("ShaderNodeVertexColor")
dye.layer_name = "Glaze"
bs = nodes.get("Principled BSDF")
paint.node_tree.links.new(dye.outputs[0], bs.inputs["Base Color"])
bs.inputs["Roughness"].default_value = 0.59
R = random.Random(310)
u, pick = R.uniform, R.choice
bone, ochre, tar, rot, milk, clay, copper, lichen = (
    0xE2CC94,
    0xC08C40,
    0x261E1F,
    0x6C7436,
    0xFFF4BB,
    0xA74528,
    0x508679,
    0xA1A559,
)
peat = [0x412C28, 0x745331, 0x574F2C, 0x39271E]
mould = [0x5F6C39, 0x837E42, 0xA0984F, 0x39452E, 0x42634B]
shell = [0xCE8846, 0xCEAD63, 0xC96035, 0xAB5627, 0xE9BA72]
rust = [0x752E21, 0x462E26, 0x803722, 0x8B5427]
verts, faces, cols = [], [], []


def vertex(p, c, v=1):
    x, y, z = p
    verts.append((x, -z, y))
    cols.append((*[min(1, v * (((c >> s) & 255) / 255) ** 2.2) for s in (16, 8, 0)], 1))


def join(base, n, m, flip=False):
    for j in range(m - 1):
        for i in range(n):
            a = base + j * n + i
            b = base + j * n + (i + 1) % n
            face = (a, b, b + n, a + n)
            faces.append(face[::-1] if flip else face)


def pipe(c, points, width, n=7, ratio=1, axis=(1, 0, 0), twist=0):
    path = [V(p) for p in points]
    k = len(verts)
    if isinstance(width, (float, int)):
        width = [width] * len(path)
    a = V(axis)
    for i, (p, w) in enumerate(zip(path, width, strict=True)):
        t = (path[min(len(path) - 1, i + 1)] - path[max(0, i - 1)]).normalized()
        if abs(a.dot(t)) > 0.965:
            a = t.orthogonal()
        a = (a - t * a.dot(t)).normalized()
        b = t.cross(a)
        for j in range(n):
            angle = tau * j / n + twist * i
            vertex(
                p + w * (cos(angle) * a + sin(angle) * b * ratio),
                c,
                0.86 + 0.14 * cos(angle * 3 + i * 0.4),
            )
    join(k, n, len(path))
    faces.extend(
        [tuple(range(k, k + n))[::-1], tuple(range(len(verts) - n, len(verts)))]
    )


def lump(c, p, d, rot=None, n=9, m=5, h=0.057):
    start = len(verts)
    s = Euler(rot or (0, 0, 0)).to_matrix()
    for j in range(m + 1):
        t = pi * (j / m - 0.5) * 0.999
        for i in range(n):
            a = tau * i / n
            v = V((d[0] * cos(a) * cos(t), d[1] * sin(t), -d[2] * sin(a) * cos(t)))
            vertex(
                V(p) + s @ v * (1 + h * (sin(3 * a + j) + 0.45 * sin(5 * a - j))),
                c,
                0.75 + 0.25 * sin(t),
            )
    join(start, n, m + 1)


def band(c, p, r, w, tilt=0, n=17):
    pipe(
        c,
        [
            V(p)
            + V((r * sin(i * tau / n), tilt * cos(i * tau / n), r * cos(i * tau / n)))
            for i in range(n + 1)
        ],
        w,
        5,
    )


def save(name):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(paint)
    mesh.color_attributes.new(
        name="Glaze", type="BYTE_COLOR", domain="POINT"
    ).data.foreach_set("color", np.asarray(cols, dtype="f").ravel())
    mesh.polygons.foreach_set("use_smooth", np.ones(len(mesh.polygons), dtype=bool))
    obj = bpy.data.objects.new(name, mesh)
    sc.collection.objects.link(obj)
    obj.select_set(True)
    verts.clear()
    faces.clear()
    cols.clear()


# Brackets with pale growing rims and a bruised, radially ridged cap.
for cultivar in range(2):
    for j in range(7 if cultivar else 4):
        x, y, z = u(-0.15, 0.15), j * 0.077, u(-0.04, 0.012)
        r = u(0.134, 0.28) * (1.18 - 0.08 * j)
        start = len(verts)
        tint = pick(shell) if not cultivar else pick(mould)
        for k, (w, h, col) in enumerate(
            [
                (0.02, 0, tar),
                (0.63, -0.07, bone),
                (0.97, 0.015, milk),
                (1, 0.11, bone),
                (0.9, 0.22, tint),
                (0.69, 0.31, tint),
                (0.61, 0.36, ochre),
                (0.51, 0.42, tint),
                (0.04, 0.44, 0x55291E),
            ]
        ):
            for i in range(19):
                a = tau * i / 19
                q = r * w * (1 + 0.11 * cos(a * 3 + j) + 0.063 * sin(5 * a))
                vertex(
                    (
                        x + q * cos(a),
                        y + r * h + q * (0.12 * sin(4 * a + j) + 0.23 * cos(a + j)),
                        z - q * 0.72 * sin(a) + r * 0.43,
                    ),
                    col,
                    0.78 + 0.19 * sin(8 * a),
                )
        join(start, 19, 9)
    save(["Conks", "Gill"][cultivar])

# Fronds grow from a single leaking seam. Tear the blades lengthwise.
for kind in range(2):
    for j in range(17):
        cx = u(-0.26, 0.26)
        a = u(-0.61, 0.61)
        length = u(0.29, 1.58)
        c = pick(mould if not kind else peat + [ochre])
        samples = []
        for i in range(7):
            t = i / 6
            samples.append(
                (
                    cx + a * t**1.5 + sin(7 * t + j) * 0.04,
                    -length * t,
                    0.04 + sin(t * 5 + j) * 0.037 + 0.083 * sin(pi * t),
                )
            )
        pipe(
            c,
            samples,
            [0.016, 0.031, 0.023, 0.039, 0.012, 0.017, 0.002],
            4,
            0.32,
            twist=0.12,
        )
        if j % 2 == 0:
            k = R.randrange(1, 5)
            p = V(samples[k])
            pipe(
                pick(mould),
                [p, p + V((0.089, -0.009, 0.057)), p + V((0.129, -0.136, 0.064))],
                [0.008, 0.043, 0.001],
                5,
                0.28,
                (0.4, 0.74, 0),
            )
            if kind:
                lump(0xB29D55, samples[-1], (0.019, 0.046, 0.017), n=5, m=3)
    save(["Beard", "Tangle"][kind])


# A damp hollow pressed into the straw. Everything lies flatter at its centre.
def hollow(x, z):
    return min(1.0, (x / 0.48) ** 2 + ((z + 0.07) / 0.83) ** 2)


for i in range(524):
    x, z = u(-0.58, 0.58), u(-0.91, 0.91)
    vx, vz = u(-0.173, 0.173), u(-0.32, 0.32)
    col = pick([0x643E24, 0x99713D, 0x897247, 0x957649, 0xC19A53, 0x71613B])
    if hollow(x, z) < 0.69:
        col = pick(peat)
    samples = []
    layer = u(0.108, 0.174)
    for t in [-0.5, 0, 0.5]:
        X, Z = x + vx * t, z + vz * t
        edge = min(0.66 - abs(X), 1.01 - abs(Z))
        y = (
            layer
            + 0.105 * hollow(X, Z)
            + 0.029 * sin(12 * Z + 7 * X)
            + min(0, edge) * 1.58
        )
        samples.append((X, y + u(-0.02, 0.02), Z))
    pipe(col, samples, [0.004, 0.011, 0.005], 4, 0.38, twist=0.26)
save("Straw")

# A faded coverlet kicked down the bed, pooling over one edge.
# Grid normals face up on the mattress and out at the hem.
base = len(verts)
for j in range(19):
    t = j / 18
    for i in range(39):
        x = i / 38 * 1.35 - 0.675
        fold = sin(17 * x + t * 5 + 0.93 * cos(8 * x + t * 3)) + 0.42 * cos(
            51 * x - t * 8 + sin(x * 15)
        )
        d = t * 1.04 + 0.21 * x - 0.08 * cos(x * 6) + 0.015 * fold
        y = 0.29 + 0.033 * fold + 0.055 * sin(t * 9 + x * 3) - max(0, d - 0.61) * 1.1
        z = 0.385 + min(0.61, d) + 0.019 * fold + 0.072 * max(0, d - 0.61)
        c = (
            0x9E8156
            if j in (2, 14, 16) or i in (1, 37)
            else 0x4C5746
            if j < 17
            else 0x34433D
        )
        vertex((x, y, z), c, 0.72 + 0.18 * fold)
        a = base + j * 39 + i
        if i and j:
            faces.append((a - 40, a - 1, a, a - 39))
for i in range(37):
    x, y, z = verts[base + 18 * 39 + i]
    pipe(
        pick([0x594B32, 0x86724D, 0x39463C]),
        [(x, z, -y), (x + 0.014, z - u(0.024, 0.102), -y + 0.03)],
        [0.01, 0.003],
        4,
    )
save("Coverlet")

# A line of wet hemp, left in uneven coils at a mooring.
for k in range(3):
    path = []
    for i in range(98):
        a = i * 0.221
        r = 0.27 + i * 0.0022 + 0.014 * cos(3 * a) + 0.013 * sin(i * 0.88 + k * tau / 3)
        path.append(
            (
                r * cos(a) + 0.082 * sin(2 * a),
                0.035 + 0.014 * cos(i * 0.88 + k * tau / 3),
                r * 0.78 * sin(a),
            )
        )
    pipe([0x85714C, 0x7B603E, 0x574329][k], path, 0.014, 5)
pipe(
    0x705B39,
    [
        path[-1],
        (-0.51, 0.045, -0.22),
        (-0.28, 0.074, -0.271),
        (-0.04, 0.015, -0.17),
        (0.11, 0.015, -0.12),
    ],
    [0.027, 0.023, 0.02, 0.025, 0.007],
)
save("Hawser")

# Mismatched ceramic plates. Rings of dried tea under the glaze, a missing chip.
for j, (x, z, r, c) in enumerate(
    [
        (0, 0, 0.27, 0xAEAE82),
        (-0.049, 0.011, 0.217, 0x506D64),
        (0.017, -0.022, 0.24, 0xC1B58A),
        (0.069, 0.013, 0.207, 0x98936F),
    ]
):
    h = 0.016 + j * 0.055
    k = len(verts)
    for rad, v, tint in [
        (0.03, -0.014, c),
        (0.63, -0.014, c),
        (1, 0.067, c),
        (1, 0.082, 0x7E6439),
        (0.96, 0.082, c),
        (0.87, 0.066, 0x586357),
        (0.82, 0.058, c),
        (0.59, 0.013, c),
        (0.49, 0.013, 0x765633),
        (0.41, 0.013, c),
        (0.01, 0.013, 0x958054),
    ]:
        for i in range(32):
            a = tau * i / 32
            s = r * rad
            if j == 3 and i in (6, 7):
                s = min(s, 0.68 * r)
            vertex((x + s * sin(a), h + v + 0.017 * cos(a) * rad, z + s * cos(a)), tint)
    join(k, 32, 11)
save("Dishes")

# Three bottles and a cork in a puddle of coagulated preservative.
for j, (x, z, h) in enumerate(
    [(-0.17, 0, 0.52), (0.157, -0.052, 0.66), (0.048, 0.172, 0.31)]
):
    c = [copper, 0x985922, 0x7B8040][j]
    rad = 0.13 if j != 2 else 0.099
    pipe(
        c,
        [(x, t * h, z) for t in (0, 0.05, 0.64, 0.71, 0.81, 0.94, 1)],
        [rad * k for k in (0.88, 1, 1, 0.92, 0.44, 0.44, 0.49)],
        12,
    )
    band(ochre, (x, h - 0.02, z), 0.059, 0.012)
    pipe(peat[1], [(x, h, z), (x, h + 0.044, z)], [0.037, 0.048])
    pipe(bone, [(x, 0.18 * h, z), (x, 0.48 * h, z)], rad + 0.004, 10)
    for i in range(3):
        pipe(
            tar,
            [
                (x - 0.051, h * (0.22 + 0.071 * i), z + rad),
                (x + u(0.01, 0.06), h * (0.21 + 0.068 * i), z + rad),
            ],
            0.005,
            4,
        )
    for i in range(6):
        a = u(0, tau)
        lump(
            pick(mould),
            (x + 0.142 * cos(a), 0.018, z + 0.142 * sin(a)),
            (0.062, 0.018, 0.039),
            n=6,
            m=3,
        )
save("Brine")

# Wet mass of ruined pears, bursting skins, fly eggs.
for i in range(13):
    a = 2.4 * i
    r = 0.101 * math.sqrt(i)
    p = V((r * cos(a), 0.209 - 0.009 * i, r * sin(a)))
    lump(pick([ochre, rot, clay, 0x704031]), p, (0.132, 0.121, 0.113), h=0.156)
    pipe(peat[0], [p, p + V((0.03, 0.168, 0))], [0.017, 0.009], 5)
    for k in range(5):
        d = u(-0.08, 0.08)
        lump(
            pick([milk, bone, lichen]),
            p + V((d, 0.101 - abs(d) * 0.31, u(0.02, 0.076))),
            (0.022, 0.019, 0.023),
            n=5,
            m=3,
        )
save("Spoil")


# Tallow collapses in folds round the stubs.
for x, z, h, r in [
    (-0.1, 0.07, 0.29, 0.081),
    (0.017, -0.062, 0.52, 0.094),
    (0.126, 0.047, 0.155, 0.066),
]:
    lump(bone, (x, 0.018, z), (r * 1.6, 0.02, r * 1.5))
    pipe(
        bone,
        [(x, y, z) for y in (0, h * 0.09, h * 0.89, h)],
        [r * 1.16, r, r * 0.91, r],
        10,
    )
    for j in range(8):
        a = u(0, tau)
        dx, dz = r * cos(a), r * sin(a)
        pipe(
            milk,
            [
                (x + dx * t, h - v, z + dz * t)
                for t, v in ((0.8, 0), (1, 0.016), (1, u(0.04, h * 0.99)))
            ],
            [0.017, 0.02, 0.006],
            5,
        )
    pipe(tar, [(x, h, z), (x + 0.012, h + 0.046, z)], 0.008)
    lump(
        0xFFB343,
        (x + 0.009, h + 0.071, z),
        (0.028, 0.062, 0.032),
        (0.1, 0.05, -0.21),
        7,
    )
save("Tallow")


# Flooded brocade. Ribs disappear into a ragged hem, sleeves stay hollow.
def drape(name, c, flag):
    n = 48
    base = len(verts)
    for j in range(14):
        t = j / 13
        for i in range(n):
            a = tau * i / n
            fringe = (
                0.029
                + 0.11 * (sin(7 * a + 0.5) * 0.5 + 0.5) ** 5
                + 0.18 * (i in [14, 15, 28, 44, 6, 7])
            ) * (1 - t) ** 6
            r = (
                0.136
                + 0.356 * (1 - t) ** 2
                + 0.105 * math.exp(-(((t - 0.815) * 9) ** 2))
            ) * (1 + 0.118 * sin(11 * a + t) + 0.06 * cos(19 * a - t * 3))
            if flag:
                x = 0.426 * cos(a)
                z = (
                    0.017 * sin(a)
                    + 0.045 * sin(x * 23 + t)
                    + 0.046 * sin(8 * t + 2 * x)
                )
                r = 0.08
                fringe *= 2.6
            else:
                x, z = r * cos(a), r * sin(a)
            col = (
                ochre
                if j in [1, 9, 12] or (i % 9 == 0 and j < 9)
                else (pick(mould) if j == 0 else c)
            )
            vertex((x, t * 1.46 + fringe, z), col, 0.75 + 0.23 * sin(11 * a + t))
    join(base, n, 14, True)
    if not flag:
        for s in (-1, 1):
            lump(c, (s * 0.235, 1.176, 0), (0.16, 0.18, 0.176), h=0.14)
            pipe(
                c,
                [
                    (s * 0.271, 1.167, 0),
                    (s * 0.372, 0.953, 0.051),
                    (s * 0.407, 0.651, 0.133),
                ],
                [0.11, 0.066, 0.132],
                13,
            )
            band(bone, (s * 0.407, 0.664, 0.133), 0.136, 0.017)
        pipe(tar, [(0, 1.37, 0), (0, 1.59, 0)], 0.034)
        lump(ochre, (0, 1.584, 0), (0.072, 0.081, 0.072))
        band(milk, (0, 1.44, 0), 0.154, 0.032)
    else:
        pipe(ochre, [(-0.56, 1.45, 0), (0.56, 1.45, 0)], 0.036)
        for i in range(7):
            a = i * tau / 7
            pipe(
                ochre,
                [(0, 0.89, 0.075), (0.23 * cos(a), 0.89 + 0.23 * sin(a), 0.075)],
                [0.032, 0.008],
            )
        lump(bone, (0, 0.91, 0.08), (0.092, 0.092, 0.032))
    save(name)


drape("Brocade", 0x96444A, False)
drape("Weeds", 0x34716B, False)
drape("Livery", 0x8B2F35, True)

# What remains of two costumes from the carnival, side by side under burlap.
for s in (-1, 1):
    shade = 0x8B3234 if s == 1 else 0x285F59
    x = s * 0.175
    lump(0xC8AE81, (x, 0.108, -0.389), (0.136, 0.134, 0.137))
    for j in range(29):
        a = j * 2.39
        lump(
            pick(peat if s < 0 else shell),
            (x + 0.116 * sin(a), 0.14 + u(0.01, 0.056), -0.406 + 0.1 * cos(a)),
            (0.034, 0.052, 0.045),
            n=6,
            m=4,
        )
    for j in (-1, 1):
        lump(peat[1], (x + j * 0.042, 0.234, -0.351), (0.026, 0.007, 0.004))
        pipe(
            shade,
            [
                (x + j * 0.096, 0.14, -0.214),
                (x + j * 0.145, 0.072, -0.089),
                (x + j * 0.112, 0.077, 0.044),
            ],
            [0.071, 0.048, 0.045],
        )
        pipe(bone, [(x + j * 0.112, 0.077, 0.024), (x + j * 0.11, 0.077, 0.061)], 0.049)
        lump(peat[1], (x + j * 0.07, 0.062, 0.416), (0.063, 0.078, 0.115))
    pipe(
        shade,
        [(x, 0.112, -0.281), (x, 0.129, -0.205), (x, 0.111, -0.037), (x, 0.076, 0.106)],
        [0.07, 0.15, 0.13, 0.14],
        15,
        0.72,
    )
    pipe(
        0xAD926B,
        [(x, 0.093, -0.117), (x, 0.112, 0.026), (x, 0.074, 0.219), (x, 0.069, 0.397)],
        [0.157, 0.159, 0.162, 0.134],
        14,
        0.76,
        twist=0.164,
    )
    for i in range(6):
        pipe(
            0x47312B,
            [
                (x - 0.044, 0.227 - i * 0.007, -0.069 + i * 0.06),
                (x + 0.021, 0.239 - i * 0.01, -0.05 + i * 0.06),
            ],
            0.005,
            4,
        )
    for j in range(28):
        z = u(0.016, 0.411)
        lump(
            pick([bone, ochre]),
            (x + u(-0.15, 0.151), 0.021, z),
            (0.026, 0.024, 0.044),
            n=5,
            m=3,
        )
save("Vigil")

# A single cut hung up to cure. A linen wrapping puckers under its ties.
pipe(
    0x49382E,
    [
        (0, 1.42, 0),
        (0, 1.128, 0),
        (0.068, 1.056, 0),
        (0.145, 1.067, 0),
        (0.168, 1.157, 0),
    ],
    [0.016, 0.021, 0.022, 0.018, 0.002],
)
pipe(
    0x4C2924,
    [
        (0.077, 1.123, 0),
        (0.047, 0.945, 0.012),
        (-0.023, 0.641, 0.033),
        (0.015, 0.39, 0.02),
        (0.008, 0.296, 0.019),
    ],
    [0.052, 0.119, 0.152, 0.093, 0.017],
    12,
    0.76,
    twist=0.316,
)
pipe(
    0x918062,
    [
        (0.062, 1.029, 0),
        (0.048, 0.952, 0.007),
        (0.034, 0.911, 0.018),
        (0, 0.737, 0.027),
        (-0.031, 0.654, 0.024),
        (-0.024, 0.52, 0.021),
        (0.013, 0.404, 0.022),
    ],
    [0.097, 0.142, 0.125, 0.186, 0.166, 0.162, 0.126],
    14,
    0.79,
    twist=0.18,
)
for x, y, r in [(0.042, 0.91, 0.124), (-0.022, 0.65, 0.164), (0.014, 0.417, 0.128)]:
    band(0x443020, (x, y, 0.021), r, 0.009, 0.014)
save("Hook")

# Thorny dead reeds, cottony breeding sacs and fly caps.
for j in range(23):
    x, z = u(-0.31, 0.32), u(-0.27, 0.33)
    h = u(0.34, 1.32)
    dx, dz = x * 0.73 + u(-0.14, 0.11), z * 0.7
    end = (x + dx, h, z + dz)
    pipe(
        pick(mould + peat),
        [(x, -0.12, z), (x + dx * 0.32, h * 0.47, z + dz * 0.31), end],
        [0.018, 0.032, 0.001],
        4,
        0.37,
    )
    if j % 5 == 1:
        pipe(peat[0], [(x, 0.02, z), end], 0.012, 4)
        pipe(
            pick(shell),
            [end, V(end) + V((dx * 0.16, 0.206, dz * 0.16))],
            [0.035, 0.029],
            6,
        )
save("Sedge")
for j in range(8):
    a = j * 2.4
    h = u(0.135, 0.39)
    x, z = cos(a) * 0.1, sin(a) * 0.13
    pipe(
        bone,
        [(x, 0, z), (x * 0.95, h * 0.63, z), (x * 1.55, h, z * 1.6)],
        [0.027, 0.018, 0.012],
        6,
    )
    lump(
        pick(shell),
        (x * 1.55, h, z * 1.6),
        (0.094, 0.074, 0.092),
        (x * 3, 0, -z * 2),
        n=10,
        m=5,
        h=0.078,
    )
save("Spawn")

# Bent wrought iron carriage lantern. The runtime supplies the hot core.
for i in range(6):
    a = tau * i / 6
    x, z = sin(a) * 0.145, cos(a) * 0.145
    pipe(peat[0], [(x, 0.052, z), (x * 1.17, 0.419, z * 1.17)], 0.018, 5)
pipe(0xFFAC43, [(0, 0.065, 0), (0, 0.412, 0)], [0.135, 0.158], 6)
for i in (0.055, 0.414):
    band(ochre, (0, i, 0), 0.165, 0.026, 0, 6)
pipe(0x43332C, [(0, 0.423, 0), (0, 0.58, 0)], [0.216, 0.057], 6)
pipe(peat[0], [(0, 0, 0), (0, 0.051, 0)], 0.171, 6)
pipe(
    ochre,
    [(0.058 * cos(i * pi / 8), 0.578 + 0.117 * sin(i * pi / 8), 0) for i in range(9)],
    0.012,
    5,
)
save("Lamp")

bpy.ops.export_scene.gltf(
    filepath=str(out / "relics.glb"),
    export_format="GLB",
    use_selection=True,
    export_yup=True,
    export_vertex_color="ACTIVE",
    export_materials="EXPORT",
    export_cameras=False,
    export_lights=False,
)
(out / "relics.glb.gz").write_bytes(
    gzip.compress((out / "relics.glb").read_bytes(), compresslevel=8, mtime=0)
)
for i, obj in enumerate(list(sc.objects)):
    obj.location = (
        (i % 5 - 2) * 1.84,
        (i // 5) * 2.12,
        1.54 if obj.name in ("Beard", "Tangle") else 0,
    )
sc.world = bpy.data.worlds.new("Murk")
sc.world.color = (0.024, 0.039, 0.037)


def aim(obj, target):
    obj.rotation_euler = (V(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


for xyz, color, w in [
    ((-3, -3, 6), (1, 0.57, 0.27), 1100),
    ((4, 6, 5), (0.38, 0.72, 1), 700),
]:
    bpy.ops.object.light_add(type="AREA", location=xyz)
    light = bpy.context.object
    light.data.color = color
    light.data.energy = w
    light.data.shape = "DISK"
    light.data.size = 4
    aim(light, (0, 2, 0))
bpy.ops.object.camera_add(location=(0, -6, 16))
sc.camera = bpy.context.object
aim(sc.camera, (0, 3.21, 0.61))
sc.camera.data.type = "ORTHO"
sc.camera.data.ortho_scale = 11.6
sc.render.engine = "CYCLES"
sc.cycles.samples = 6
sc.render.resolution_x, sc.render.resolution_y = 1400, 1150
sc.render.resolution_percentage = 100
sc.render.filepath = str(out / "Specimens.png")
bpy.ops.wm.save_as_mainfile(filepath=str(out / "Marsh specimens.blend"))
if "--render" in sys.argv:
    bpy.ops.render.render(write_still=True)
