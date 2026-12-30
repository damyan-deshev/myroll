"""Sample a Mantaflow mesh sequence into a compact, looping liquid volume."""

import argparse
import gzip
import struct
from pathlib import Path

import numpy as np

SIZE = 48
FIRST = 65
FRAMES = 96
OVERLAP = 16


def volume(path, profile):
    # Blender BOBJ contains an array of vertices, normals, then triangle indices.
    data = gzip.decompress(path.read_bytes())
    vertices = struct.unpack_from("<i", data)[0]
    points = np.frombuffer(data, "<f4", count=vertices * 3, offset=4).reshape(-1, 3)
    normals = struct.unpack_from("<i", data, 4 + 12 * vertices)[0]
    offset = 8 + 12 * (vertices + normals)
    count = struct.unpack_from("<i", data, offset)[0]
    faces = np.frombuffer(data, "<i4", count=count * 3, offset=offset + 4).reshape(
        -1, 3
    )
    # Crop the central rapids. X is cross-stream, Y is vertical in MyRoll,
    # Z points downstream. Oversample the silhouette across each voxel.
    n = SIZE
    x, y, z = points.T
    # The riverside obstacle splits the inflow well outside the main channel.
    cross = (x + 0.35) / 0.62 if profile == "fork" else (x + 0.17) / 0.34
    units = np.stack((cross, (z + 0.142) / 0.282, (0.079 - y) / 0.469), axis=1)
    tri = (units * np.array([n, n * 2, n * 2]))[faces]
    lo = np.ceil(tri[:, :, 1:].min(axis=1) - 0.5).astype(int).clip(0, 2 * n)
    hi = np.ceil(tri[:, :, 1:].max(axis=1) - 0.5).astype(int).clip(0, 2 * n)
    span = hi - lo
    samples = span[:, 0] * span[:, 1]
    ids = np.repeat(np.arange(len(tri)), samples)
    i = np.arange(len(ids)) - np.repeat(np.cumsum(samples) - samples, samples)
    rows = lo[ids, 0] + i % span[ids, 0]
    layers = lo[ids, 1] + i // span[ids, 0]
    a, b, c = tri[ids].transpose(1, 2, 0)
    b = b - a
    c = c - a
    dy = rows + 0.5 - a[1]
    dz = layers + 0.5 - a[2]
    # Scan in X. Each oriented surface crossing adds or removes water.
    det = b[1] * c[2] - b[2] * c[1]
    with np.errstate(divide="ignore", invalid="ignore"):
        u = (dy * c[2] - dz * c[1]) / det
        v = (dz * b[1] - dy * b[2]) / det
        keep = (abs(det) > 1e-10) & (u >= 0) & (v >= 0) & (u + v < 1)
    col = (a[0][keep] + u[keep] * b[0][keep] + v[keep] * c[0][keep]).clip(0, n)
    left = np.floor(col).astype(int)
    fraction = col - left
    delta = np.zeros((n * 2, n * 2, n + 2), dtype=np.float32)
    sign = -np.sign(det[keep])
    for step, weight in enumerate([1 - fraction, fraction]):
        np.add.at(delta, (layers[keep], rows[keep], left + step), sign * weight)
    field = np.abs(delta[:, :, :n].cumsum(axis=2)).clip(0, 1)
    field = field.reshape(n, 2, n, 2, n).mean(axis=(1, 3))
    # Round off the crop on both banks and where the current joins the pool.
    edge = np.clip((0.46 - np.abs((np.arange(n) + 0.5) / n - 0.5)) * 11.0, 0, 1)
    field *= edge[None, None, :] * edge[:, None, None]
    field[:, :2] = field[:, -2:] = 0
    for axis in range(3):
        field = (np.roll(field, -1, axis) + 4 * field + np.roll(field, 1, axis)) / 6
    return field


def pack(cache, destination):
    samples = np.stack(
        [
            volume(cache / "mesh" / f"fluid_mesh_{i:04d}.bobj.gz", destination.stem)
            for i in range(FIRST, FIRST + FRAMES + OVERLAP)
        ]
    )
    # Crossfade in volume space. A curl can split or rejoin at the seam.
    for i in range(OVERLAP):
        t = (i + 1) / (OVERLAP + 1)
        samples[i] = samples[i + FRAMES] + (
            samples[i] - samples[i + FRAMES]
        ) * t * t * (3 - 2 * t)
    water = samples[:FRAMES]
    if not np.all(
        (water.mean(axis=(1, 2, 3)) > 0.03) & (water.mean(axis=(1, 2, 3)) < 0.5)
    ):
        raise ValueError(f"Bad fluid coverage in {cache}")
    # Six bits per sample retain subvoxel movement and compress repeated interiors.
    raw = (
        struct.pack("<4sHH", b"MRW1", SIZE, FRAMES)
        + np.rint(water * 63).astype("u1").tobytes()
    )
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_bytes(gzip.compress(raw, compresslevel=6, mtime=0))
    print(destination, destination.stat().st_size, "bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    pack(args.cache, args.output)
