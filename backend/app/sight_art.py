"""Trace structural strokes in gridless art. Same deterministic pass for packs and uploads."""

from __future__ import annotations

from functools import lru_cache

from PIL import Image, ImageFilter, ImageOps

SAMPLES = 8


def _thin(mask, width):
    """Zhang–Suen thinning retains junctions and the topology of thick strokes."""
    offsets = (-width, 1 - width, 1, 1 + width, width, width - 1, -1, -width - 1)
    active = {i for i, pixel in enumerate(mask) if pixel}
    frontier = active.copy()
    while frontier:
        removed = set()
        for phase in (0, 1):
            drop = set()
            for i in frontier:
                ns = [i + d in active for d in offsets]
                if not 2 <= sum(ns) <= 6:
                    continue
                n, e, s, w = ns[::2]
                if (n and w and (e or s)) if phase else (e and s and (n or w)):
                    continue
                if sum(ns[j] and not ns[j - 1] for j in range(8)) == 1:
                    drop.add(i)
            active -= drop
            removed |= drop
            frontier |= {i + d for i in drop for d in offsets}
            frontier &= active
        frontier = {i + d for i in removed for d in offsets} & active
    return active


def _chains(active, w):
    adj = {}
    for i in active:
        ns = {i + d for d in (-1, 1, -w, w) if i + d in active}
        for u in (-1, 1):
            for v in (-w, w):
                if i + u not in ns and i + v not in ns and i + u + v in active:
                    ns.add(i + u + v)
        adj[i] = ns
    used = set()
    for start in sorted(adj, key=lambda i: (len(adj[i]) == 2, i)):
        for end in sorted(adj[start]):
            if (start, end) in used:
                continue
            path = [start]
            while True:
                used.add((path[-1], end))
                used.add((end, path[-1]))
                path.append(end)
                if len(adj[end]) != 2 or end == start:
                    break
                end = next(t for t in adj[end] if t != path[-2])
            yield path, sum(len(adj[j]) == 1 for j in (path[0], path[-1]))


def _simplify(points, tolerance):
    pending = [(0, len(points) - 1)]
    while pending:
        a, b = pending.pop()
        x, y = points[a]
        u, v = points[b]
        dx, dy = u - x, v - y
        size = dx * dx + dy * dy
        peak, split = tolerance**2, None
        for i in range(a + 1, b):
            px, py = points[i][0] - x, points[i][1] - y
            t = min(1, max(0, (px * dx + py * dy) / size)) if size else 0
            error = (px - dx * t) ** 2 + (py - dy * t) ** 2
            if error > peak:
                peak, split = error, i
        if split is not None:
            pending.extend(((split, b), (a, split)))
        elif size:
            yield x, y, u, v


def _remove_grid(gray):
    """Estimate a repeated printed square from phase medians across the page."""
    w, h = gray.size
    if min(w, h) < SAMPLES * 4:
        return gray
    data = gray.tobytes()
    tile = []
    for y in range(SAMPLES):
        strip = b"".join(data[row * w : (row + 1) * w] for row in range(y, h, SAMPLES))
        tile.append(
            [
                sorted(strip[x::SAMPLES])[len(strip[x::SAMPLES]) // 2]
                for x in range(SAMPLES)
            ]
        )
    # Only a strong line extending in both axes qualifies. Leave isolated
    # walls alone, including any heavier stroke drawn on top of the grid.
    if min(map(max, tile)) > 224 or min(map(max, zip(*tile))) > 224:
        return gray
    corrected = bytes(
        min(255, v + 255 - tile[(i // w) % SAMPLES][i % SAMPLES])
        for i, v in enumerate(data)
    )
    return Image.frombytes("L", gray.size, corrected)


def trace(image, cols, rows, *, detailed=False):
    """Return open strokes in board units. A dark region or a colour edge alone isn't a wall."""
    scale = min(SAMPLES, 1024 / max(cols, rows))
    w, h = max(1, round(cols * scale)), max(1, round(rows * scale))
    if min(w, h) < 4:
        return []
    rgb = image.convert("RGB").resize((w, h), Image.Resampling.BOX)
    gray = rgb.convert("L")
    histogram = gray.histogram()
    light = sum(histogram[245:])
    dark = sum(histogram[:11])
    paper = light > 0.40 * w * h
    chalk = dark > 0.40 * w * h and dark > light
    diagram = paper or chalk
    if chalk:
        gray = ImageOps.invert(gray)
    if diagram and scale == SAMPLES and w % SAMPLES == 0:
        gray = _remove_grid(gray)
    lum = gray.filter(ImageFilter.GaussianBlur(0.4 if diagram else 0.65))

    def quantile(p):
        remaining = w * h * p
        for i, n in enumerate(lum.histogram()):
            remaining -= n
            if remaining <= 0:
                return i
        return 255

    bright = quantile(0.82)
    black = quantile(0.10)
    # Short strokes and doorway jambs matter in high contrast floor plans.
    threshold = (
        48
        if diagram
        else max(31, round((bright - black) * (0.43 if detailed else 0.60)))
    )
    ceiling = bright - threshold
    # Look across a stroke, in four orientations at multiple widths. On
    # either side we must find lighter ground. Skip coloured water and fire.
    data = lum.tobytes()
    pixels = rgb.tobytes()
    mask = bytearray(w * h)
    for i, light in enumerate(data):
        if light > ceiling:
            continue
        r, g, b = pixels[3 * i : 3 * i + 3]
        if (
            (b > r + 22 and g > r + 16)
            or g > max(b, r) + 25
            or (r > 180 and r > g * 1.5)
        ):
            continue
        y, x = divmod(i, w)
        if not (0 < x < w - 1 and 0 < y < h - 1):
            continue
        for step in (2, 4, 6):
            found = False
            for dx, dy in (
                (step, 0),
                (0, step),
                (round(step * 0.707), round(step * 0.707)),
                (-round(step * 0.707), round(step * 0.707)),
            ):
                d = dx + w * dy
                if abs(dx) <= min(x, w - 1 - x) and dy <= min(y, h - 1 - y):
                    l, r = data[i - d], data[i + d]
                    if min(l, r) >= light + threshold * 0.76 and l + r >= 2 * (
                        light + threshold
                    ):
                        found = True
                        break
            if found:
                mask[i] = 255
                break
    # Close hairline gaps in the ink, but preserve full-size entrances.
    ink = (
        Image.frombytes("L", (w, h), bytes(mask))
        .filter(ImageFilter.MaxFilter(3))
        .filter(ImageFilter.MinFilter(3))
    )
    mask = bytearray(ink.tobytes())
    for y in range(h):
        mask[y * w] = mask[y * w + w - 1] = 0
    mask[:w] = mask[-w:] = bytes(w)
    return strokes(mask, w, h, cols, rows, detailed=detailed, geometry=diagram)


def strokes(mask, w, h, cols, rows, *, detailed=False, geometry=False):
    """Vectorize either a raster drawing or an eye-height mesh section."""
    active = _thin(mask, w)
    result = []
    for path, tips in _chains(active, w):
        limit = (3, 6, 8) if geometry else ((3, 10, 14) if detailed else (5, 13, 22))
        if len(path) < limit[tips]:
            continue
        if not tips and path[0] == path[-1] and len(path) < (10 if geometry else 25):
            continue
        coords = [(i % w + 0.5, i // w + 0.5) for i in path]
        for x, y, u, v in _simplify(coords, 0.93 if geometry else 1.35):
            result.append(
                [
                    round(x * cols / w, 3),
                    round(y * rows / h, 3),
                    round(u * cols / w, 3),
                    round(v * rows / h, 3),
                ]
            )
    return result


@lru_cache(maxsize=64)
def trace_file(path, checksum, cols, rows, detailed=False):
    # The checksum is part of the cache key even for a replaced file.
    with Image.open(path) as im:
        return trace(im, cols, rows, detailed=detailed)
