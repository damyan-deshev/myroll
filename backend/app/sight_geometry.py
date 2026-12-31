"""Cell centre sight in board space. +x east, +y south, +z up (one unit per square)."""

import hashlib
import json
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import NamedTuple

from backend.app import terrain
from backend.app.api.errors import api_error
from backend.app.sight_art import trace_file

EPS = 1e-8


class Point(NamedTuple):
    x: float
    y: float
    z: float
    storey: int = 0


class Wall(NamedTuple):
    x: float
    y: float
    end_x: float
    end_y: float
    base: float = -10000
    top: float = 10000
    key: str = ""
    kind: str = "wall"


def intersects(a: Point, b: Point, w: Wall) -> bool:
    """Closed ray segment against a vertical panel, including parallel overlap."""
    dx, dy, dz = b.x - a.x, b.y - a.y, b.z - a.z
    ex, ey = w.end_x - w.x, w.end_y - w.y
    ox, oy = w.x - a.x, w.y - a.y
    det = dx * ey - dy * ex
    if abs(det) > EPS:
        t = (ox * ey - oy * ex) / det
        if not -EPS <= t <= 1 + EPS:
            return False
        u = (ox * dy - oy * dx) / det
        return -EPS <= u <= 1 + EPS and w.base - EPS <= a.z + t * dz <= w.top + EPS
    if abs(ox * ey - oy * ex) > EPS:
        return False
    # Collinear in plan. Clip the common parameter interval in all three axes.
    t0, t1 = 0.0, 1.0
    for p, d, l, h in (
        (a.x, dx, w.x, w.end_x),
        (a.y, dy, w.y, w.end_y),
        (a.z, dz, w.base, w.top),
    ):
        if abs(d) < EPS:
            if p < min(l, h) - EPS or p > max(l, h) + EPS:
                return False
        else:
            lo, hi = (l - p) / d, (h - p) / d
            t0, t1 = max(t0, min(lo, hi)), min(t1, max(lo, hi))
    return t0 <= t1 + EPS


def distance2(a: Point, b: Point) -> float:
    return (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2


def sphere(a: Point, b: Point, c: Point, r: float) -> bool:
    """Closest point of the *segment*, not the infinite line, to a sphere."""
    if a.storey != c.storey:
        return False
    x, y, z = b.x - a.x, b.y - a.y, b.z - a.z
    u, v, w = c.x - a.x, c.y - a.y, c.z - a.z
    d = x * x + y * y + z * z
    t = min(1.0, max(0.0, (u * x + v * y + w * z) / d)) if d else 0.0
    return (u - t * x) ** 2 + (v - t * y) ** 2 + (w - t * z) ** 2 <= r * r + EPS


@dataclass(frozen=True)
class Grid:
    cols: int
    rows: int
    size: int
    left: float
    top: float
    feet: float

    @classmethod
    def create(cls, board, kind, feet):
        if kind in terrain.LAYOUTS:
            g = terrain.LAYOUTS[kind]["grid"]
            return cls(g["cols"], g["rows"], g["pxPerCell"], 0, 0, g["feetPerCell"])
        size = board.grid_size_px
        # A partial cell on either side is still a playable cell.
        left, top = -((-board.grid_offset_x) % size), -((-board.grid_offset_y) % size)
        cols, rows = (
            math.ceil((board.width - left) / size),
            math.ceil((board.height - top) / size),
        )
        return cls(cols, rows, size, left, top, feet)

    def xy(self, x, y):
        return (x - self.left) / self.size, (y - self.top) / self.size

    def index(self, x, y):
        x, y = self.xy(x, y)
        return min(self.rows - 1, max(0, int(y))) * self.cols + min(
            self.cols - 1, max(0, int(x))
        )


def metadata(kind):
    """Optional authored geometry. All coordinates here are in grid units."""
    return terrain.LAYOUTS.get(kind, {}).get("sight", {})


@lru_cache(maxsize=1)
def _catalog():
    path = terrain.ROOT / "sight-v1.json"
    if not path.exists():
        return {"models": {}, "art": {}}
    return json.loads(path.read_text())


def _key(source, values):
    return source + ":" + hashlib.sha256(json.dumps(values).encode()).hexdigest()[:20]


def _contour(source, line, base, top):
    # Raster diagonals may pass exactly through a playable cell centre. Use
    # one consistent subpixel tie-break for the entire contour so it stays
    # closed and the observer falls on one side. Hash unmodified coordinates.
    x, y, u, v = line[:4]
    dx, dy = 0.0007, 0.0007 * math.sqrt(2)
    return Wall(x + dx, y + dy, u + dx, v + dy, base, top, _key(source, line))


def traced_segments(rows, g, *, uploaded=False):
    for x, y, u, v in rows:
        if uploaded:
            x, y = x - g.left / g.size, y - g.top / g.size
            u, v = u - g.left / g.size, v - g.top / g.size
        # A long stroke can have a local correction without removing a whole wing.
        n = max(1, math.ceil(math.hypot(u - x, v - y) / 2.5))
        for i in range(n):
            line = (
                x + (u - x) * i / n,
                y + (v - y) * i / n,
                x + (u - x) * (i + 1) / n,
                y + (v - y) * (i + 1) / n,
            )
            yield _contour("art", line, 0, 10 / g.feet)


def imported_plan(board, path, checksum):
    """Trace once per immutable image and grid. The editor can rescale heights later."""
    g = Grid.create(board, terrain.TABLE, 5)
    if g.cols * g.rows > 40000 or max(g.cols, g.rows) > 2048:
        return ()
    rows = trace_file(path, checksum, board.width / g.size, board.height / g.size)
    return tuple(traced_segments(rows, g, uploaded=True))


@lru_cache(maxsize=64)
def _model(kind, source):
    catalog = _catalog()
    model = catalog["models"].get(kind)
    if not model or model["source"] != source:
        return ()
    g = Grid.create(None, kind, 5)
    parts = list(traced_segments(catalog["art"].get(source, []), g))
    for line in model["lines"]:
        parts.append(_contour("mesh", line, *line[4:]))
    for solid in model["solids"]:
        x, y, w, d, base, top = solid
        key = _key("solid", solid)
        l, t, r, b = (
            max(0, x - w / 2),
            max(0, y - d / 2),
            min(g.cols, x + w / 2),
            min(g.rows, y + d / 2),
        )
        for edge in ((l, t, r, t), (r, t, r, b), (r, b, l, b), (l, b, l, t)):
            parts.append(Wall(*edge, base, top, key))
    return tuple(parts)


def architecture(kind, extra=()):
    authored = [Wall(**w) for w in metadata(kind).get("walls", [])]
    source = terrain.LAYOUTS.get(kind, {}).get("source")
    if source and not metadata(kind):
        authored.extend(_model(kind, source))
    return authored + list(extra)


def active_walls(kind, config, g, extra):
    removed = set(config.removed)
    doors = set(config.converted)
    for w in architecture(kind, extra):
        if w.key in removed and w.key.startswith(("art:", "mesh:", "solid:")):
            continue
        if w.key.startswith("art:"):
            if not config.tracing:
                continue
            w = w._replace(top=10 / g.feet)
        if w.key in doors and w.key.startswith(("art:", "mesh:")):
            w = w._replace(kind="door")
        yield w


# A ray on a large plan visits only the buckets on its path. Every panel
# is inserted with EPS padding, so even exact corner hits are retained.
BUCKET = 4


def _buckets(panels):
    bins, long = {}, []
    if len(panels) < 80:
        return bins, panels
    for panel in panels:
        x, y, u, v = (math.floor(n / BUCKET) for n in panel[:4])
        if (u - x + 1) * (v - y + 1) > 64:
            long.append(panel)
            continue
        for col in range(x, u + 1):
            for row in range(y, v + 1):
                bins.setdefault((col, row), []).append(panel)
    return bins, long


def _path(bins, a, b):
    x, y = math.floor(a.x / BUCKET), math.floor(a.y / BUCKET)
    u, v = math.floor(b.x / BUCKET), math.floor(b.y / BUCKET)
    dx, dy = b.x - a.x, b.y - a.y
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    tx = ((x + (sx > 0)) * BUCKET - a.x) / dx if dx else math.inf
    ty = ((y + (sy > 0)) * BUCKET - a.y) / dy if dy else math.inf
    step_x = BUCKET / abs(dx) if dx else math.inf
    step_y = BUCKET / abs(dy) if dy else math.inf
    while True:
        bucket = bins.get((x, y))
        if bucket:
            yield from bucket
        if x == u and y == v:
            return
        if y == v or (x != u and tx <= ty):
            x += sx
            tx += step_x
        else:
            y += sy
            ty += step_y


class Space:
    def __init__(self, board, kind, config, flat=False, extra=()):
        self.kind = kind
        self.grid = g = Grid.create(board, kind, config.feet)
        if g.cols * g.rows > 40000 or max(g.cols, g.rows) > 2048:
            raise api_error(
                422,
                "vision_grid",
                "Увеличи размера на клетката за автоматично зрение (до 40 000 полета).",
            )
        self.single = kind in terrain.OUTDOOR_CELLS
        self.plan = flat
        self.width = board.width
        self.height = board.height
        self.count = n = g.cols * g.rows
        floors = [{} for _ in range(n)]
        self.keys = {}
        details = metadata(kind)
        self.veils = [(rule["distance"], set()) for rule in details.get("veils", [])]
        veil_by_surface = {
            rule["surface"]: i for i, rule in enumerate(details.get("veils", []))
        }
        self.veil_keys = [rule["key"] for rule in details.get("veils", [])]
        self.slabs = {}
        layout = terrain.LAYOUTS.get(kind, {})
        for i, c in enumerate(layout.get("cells", [])):
            col = int(c["x"] + g.cols / 2)
            row = int(g.rows / 2 - c["y"])
            p = row * g.cols + col
            z = c["z"]
            floors[p][z] = i
            if c["on"] in veil_by_surface:
                self.veils[veil_by_surface[c["on"]]][1].add(p)
            if not self.single and z > 0:
                self.slabs.setdefault(z, set()).add((col, row))
        # Navigation also has solid patches on which a token cannot stand
        # (railings, occupied tiles). Keep those in the field and the deck
        # without inventing walkable cells or filling actual openings.
        if not self.single:
            for surface in layout.get("surfaces", []):
                z = surface["z"]
                if z <= 0:
                    continue
                west, south, east, north = surface["bounds"]
                for row in range(
                    max(0, round(g.rows / 2 - north)),
                    min(g.rows, round(g.rows / 2 - south)),
                ):
                    for col in range(
                        max(0, round(g.cols / 2 + west)),
                        min(g.cols, round(g.cols / 2 + east)),
                    ):
                        floors[row * g.cols + col].setdefault(z, None)
                        self.slabs.setdefault(z, set()).add((col, row))
        for x, y, z in details.get("floor_fill", []):
            p = y * g.cols + x
            if not floors[p]:
                floors[p][z] = None
        storeys = details.get("storeys", [])
        self.points = {}
        self.stacks = []
        self.depth = 1
        for p, col in enumerate(floors):
            r, q = divmod(p, g.cols)
            if not col or (not self.single and min(col) >= 1.5):
                col[0] = None
            storey = next(
                (k for l, t, u, b, k in storeys if l <= q < u and t <= r < b), 0
            )
            x = (
                max(q, -g.left / g.size) + min(q + 1, (board.width - g.left) / g.size)
            ) * 0.5
            y = (
                max(r, -g.top / g.size) + min(r + 1, (board.height - g.top) / g.size)
            ) * 0.5
            self.stacks.append(sorted(col))
            self.depth = max(self.depth, len(col))
            for layer, z in enumerate(self.stacks[-1]):
                idx = p + layer * n
                self.points[idx] = Point(x, y, z, storey)
                if col[z] is not None:
                    self.keys[col[z]] = idx
        self.walls = list(active_walls(kind, config, g, extra))
        if kind in terrain.RELIEFS:
            # Relief is a continuous surface. A ray below a step's top cannot
            # pass through its side, while an observer above can see over it.
            for i, stack in enumerate(self.stacks):
                y, x = divmod(i, g.cols)
                z = stack[0]
                for step, ex, ey in [(1, x + 1, y), (g.cols, x, y + 1)]:
                    if ex >= g.cols or ey >= g.rows:
                        continue
                    neighbour = self.stacks[i + step][0]
                    if abs(z - neighbour) > EPS:
                        self.walls.append(
                            Wall(
                                ex,
                                ey,
                                x + 1,
                                y + 1,
                                min(z, neighbour),
                                max(z, neighbour),
                            )
                        )
        for w in config.walls:
            x, y = g.xy(w.x, w.y)
            u, v = g.xy(w.end_x, w.end_y)
            self.walls.append(
                Wall(
                    x,
                    y,
                    u,
                    v,
                    w.base / g.feet,
                    (w.base + w.height) / g.feet,
                    w.key,
                    w.kind,
                )
            )
        # Bounding box rejection is important for the long sight lines on the lake.
        self.solid = [
            (
                min(w.x, w.end_x) - EPS,
                min(w.y, w.end_y) - EPS,
                max(w.x, w.end_x) + EPS,
                max(w.y, w.end_y) + EPS,
                w,
            )
            for w in self.walls
            if w.kind != "window" and not (w.kind == "door" and w.key in config.opened)
        ]
        self.bins, self.long = _buckets(self.solid)
        self.eye = 4 / g.feet

    def at(self, x, y, layer=0):
        p = self.grid.index(x, y)
        surface = self.points.get(p + layer * self.count)
        if surface is None:
            return None
        return Point(*self.grid.xy(x, y), surface.z, surface.storey)

    def token_index(self, token):
        if not (0 <= token.x <= self.width and 0 <= token.y <= self.height):
            return None
        if self.kind == terrain.TABLE or (self.plan and self.single):
            return self.grid.index(token.x, token.y)
        if self.plan and token.surface is None:
            return self.grid.index(token.x, token.y)
        return self.keys.get(terrain.cell_of(token, self.kind))

    def clear(self, a, b):
        if a.storey != b.storey:
            return False
        if self.solid:
            lx, hx = (a.x, b.x) if a.x <= b.x else (b.x, a.x)
            ly, hy = (a.y, b.y) if a.y <= b.y else (b.y, a.y)
            if self.bins:
                for x, y, u, v, w in _path(self.bins, a, b):
                    if (
                        x <= hx
                        and y <= hy
                        and u >= lx
                        and v >= ly
                        and intersects(a, b, w)
                    ):
                        return False
            for x, y, u, v, w in self.long:
                if x <= hx and y <= hy and u >= lx and v >= ly and intersects(a, b, w):
                    return False
        if self.slabs:
            # Closed slab faces: a vertical look between levels crosses the deck,
            # while a ray through an open stairwell may pass between levels.
            dz = b.z - a.z
            for z, cells in self.slabs.items():
                if z > max(a.z, b.z) + EPS or z < min(a.z, b.z) - EPS:
                    continue
                if abs(dz) < EPS:
                    # Grazing the top face, including rays along its edge.
                    if any(_crosses_tile(a, b, x, y) for x, y in cells):
                        return False
                    continue
                t = (z - a.z) / dz
                x, y = a.x + t * (b.x - a.x), a.y + t * (b.y - a.y)
                for col in {math.floor(x - EPS), math.floor(x + EPS)}:
                    for row in {math.floor(y - EPS), math.floor(y + EPS)}:
                        if (col, row) in cells:
                            return False
        return True


def _crosses_tile(a, b, x, y):
    if x <= a.x <= x + 1 and y <= a.y <= y + 1:
        return True
    return any(
        intersects(a, b, w)
        for w in (
            Wall(x, y, x + 1, y),
            Wall(x, y + 1, x + 1, y + 1),
            Wall(x, y, x, y + 1),
            Wall(x + 1, y, x + 1, y + 1),
        )
    )
