"""Pack a Tanki Era client SWF with LZMA. Only --optimize-art changes any tags."""

import argparse
import hashlib
import io
import lzma
import struct
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path


def unpack(data):
    signature, version, size = struct.unpack_from("<3sBI", data)
    if signature == b"ZWS":
        if struct.unpack_from("<I", data, 8)[0] != len(data) - 17:
            raise ValueError("Invalid LZMA stream length")
        stream = data[12:17] + struct.pack("<Q", size - 8) + data[17:]
        body = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(stream)
    elif signature == b"CWS":
        body = zlib.decompress(data[8:])
    elif signature == b"FWS":
        body = data[8:]
    else:
        raise ValueError("Unknown SWF signature")
    if len(body) != size - 8 or version < 13:
        raise ValueError("Expected SWF 13+ with a valid file length")
    return version, body


def pack(version, body):
    # Keep several variants of large animation sheets in the matching window.
    filters = [dict(id=lzma.FILTER_LZMA1, preset=7, dict_size=1 << 23)]
    encoded = lzma.compress(body, format=lzma.FORMAT_ALONE, filters=filters)
    return (struct.pack("<3sBII", b"ZWS", version, len(body) + 8, len(encoded) - 13)
            + encoded[:5] + encoded[13:])


def tags(body):
    pos = (5 + 4 * (body[0] >> 3) + 7) // 8 + 4
    while pos < len(body):
        start = pos
        header, = struct.unpack_from("<H", body, pos)
        pos += 2
        size = header & 63
        if size == 63:
            size, = struct.unpack_from("<I", body, pos)
            pos += 4
        if pos + size > len(body):
            raise ValueError("Truncated SWF tag")
        yield start, header >> 6, body[pos:pos + size]
        pos += size


def symbols(data):
    count, = struct.unpack_from("<H", data)
    pos = 2
    for _ in range(count):
        ident, = struct.unpack_from("<H", data, pos)
        end = data.index(0, pos + 2)
        yield ident, data[pos + 2:end].decode()
        pos = end + 1


def fit_palette(points):
    """Split by variance, then refine the centers on a fixed sample."""
    import numpy as np
    from scipy.spatial import cKDTree

    rng = np.random.default_rng(42)
    sample = points[rng.choice(len(points), min(80000, len(points)), replace=False)]
    cells = [sample]
    errors = [sample.var(0, dtype=np.float64) * len(sample)]
    while len(cells) < 255:
        i, axis = np.unravel_index(np.argmax(errors), (len(cells), points.shape[1]))
        if errors[i][axis] < 1e-6:
            break
        cell = cells.pop(i)
        errors.pop(i)
        values = cell[:, axis].astype(np.float64)
        left = values < values.mean()
        for part in (cell[left], cell[~left]):
            cells.append(part)
            errors.append(part.var(0, dtype=np.float64) * len(part))

    centers = np.array([p.mean(0, dtype=np.float64) for p in cells], dtype=np.float32)
    for _ in range(16):
        index = cKDTree(centers).query(sample)[1]
        counts = np.bincount(index, minlength=len(centers))
        for j in range(points.shape[1]):
            sums = np.bincount(index, weights=sample[:, j], minlength=len(centers))
            np.divide(sums, counts, out=centers[:, j], where=counts > 0)
    return centers


def assign(points, centers, shape, visible):
    """Dither smooth gradients between nearby colors without adding a visible grid."""
    import numpy as np
    from scipy.ndimage import gaussian_filter
    from scipy.spatial import cKDTree

    noise = np.random.default_rng(42).normal(size=shape)
    noise -= gaussian_filter(noise, .62)
    threshold = (np.argsort(np.argsort(noise.ravel()))[visible] + .5) / noise.size
    tree = cKDTree(centers)
    if len(centers) < 8:
        return tree.query(points)[1].astype(np.uint8) + 1
    labels = np.zeros(len(points), dtype=np.uint8)
    for start in range(0, len(points), 30000):
        chunk = slice(start, start + 30000)
        colors = points[chunk]
        dist, ids = tree.query(colors, k=8)
        nearest = centers[ids[:, 0]]
        delta = centers[ids[:, 1:]] - nearest[:, None, :]
        projection = np.einsum("ij,ikj->ik", colors - nearest, delta)
        length2 = np.einsum("ikj,ikj->ik", delta, delta).clip(min=1e-8)
        fraction = (projection / length2).clip(0, .5)
        score = fraction * (projection - .12 * (length2 - 2 * projection))
        row = np.arange(len(colors))
        col = np.argmax(score, axis=1)
        probability = .78 * fraction[row, col]
        use_second = ((probability > threshold[chunk]) & (score[row, col] > 0)
                      & (dist[row, col + 1] < dist[:, 0] + 30))
        labels[chunk] = np.where(use_second, ids[row, col + 1], ids[:, 0]) + 1
    return labels


def quantize(pixels, width, height):
    import numpy as np

    # Transparent pixels keep index 0. Fit all variants jointly. In this space
    # squared distance equals the mean compositing error on black and white.
    visible = pixels[:, 0] != 0
    points = pixels[visible].astype(np.float32)
    points[:, 1:] -= .5 * points[:, :1]
    points[:, 0] *= .5 * np.sqrt(points.shape[1] - 1)
    centers = fit_palette(points)
    labels = np.zeros(len(pixels), dtype=np.uint8)
    labels[visible] = assign(points, centers, (height, width), visible)
    counts = np.bincount(labels, minlength=256).clip(min=1)
    means = [np.bincount(labels, weights=v, minlength=256) / counts for v in pixels.T]
    return np.rint(np.array(means).T).astype(np.uint8), labels


@lru_cache(maxsize=1)
def deflate(raw):
    import zopfli.zlib

    return zopfli.zlib.compress(raw, numiterations=10)


def indexed(ident, width, height, rgba, indices, shared):
    import numpy as np

    rows = indices.reshape(height, width)
    if width % 4:
        rows = np.pad(rows, ((0, 0), (0, -width % 4)))
    pixels = rows.tobytes()
    table = rgba.tobytes()
    if shared:
        # Start an independent DEFLATE block after the palette. The matching
        # blocks then compress together in ZWS, while each image is still a
        # standard, independently decodable DefineBitsLossless2.
        enc = zlib.compressobj(9)
        prefix = enc.compress(table) + enc.flush(zlib.Z_FULL_FLUSH)
        checksum = zlib.adler32(pixels, zlib.adler32(table))
        stream = prefix + deflate(pixels)[2:-4] + struct.pack(">I", checksum)
    else:
        stream = deflate(table + pixels)
    return struct.pack("<HBHHB", ident, 3, width, height, len(rgba) - 1) + stream


def compress_bitmaps(job):
    choices = {i: (data, error) for i, data, error in bitmaps(job)}
    result = []
    for ident, original in job[1]:
        data, error = choices.get(ident, (original, 0.))
        if len(data) >= len(original):
            data, error = original[:7] + deflate(zlib.decompress(original[7:])), 0.
        if len(data) < len(original):
            result.append((ident, data, error))
    return result


def bitmaps(job):
    import numpy as np

    (width, height, family, _), group = job
    arrays = [np.frombuffer(zlib.decompress(b[7:]), np.uint8).reshape(-1, 4)
              for _, b in group]
    if any(len(a) != width * height or not np.array_equal(a[:, 0], arrays[0][:, 0])
           for a in arrays):
        raise ValueError("Incompatible animation sheets")
    # Keep premultiplied component values, including alpha, in the SWF palette.
    pixels = np.column_stack([arrays[0]] + [a[:, 1:] for a in arrays[1:]])
    rows = pixels.view(np.dtype((np.void, pixels.shape[1]))).ravel()
    if len(np.unique(rows[:8192])) <= 256:
        unique, order, index = np.unique(rows, return_index=True, return_inverse=True)
        if len(unique) <= 256:
            return [(ident, indexed(ident, width, height, a[order][:, [1, 2, 3, 0]],
                                    index.astype(np.uint8), len(group) > 1), 0.)
                    for (ident, _), a in zip(group, arrays)]
    if not family and len(group[0][1]) < 10000:
        return []
    palette, index = quantize(pixels, width, height)
    result = []
    for j, ((ident, original), a) in enumerate(zip(group, arrays)):
        rgb = 3 * j + 1
        table = palette[:, [rgb, rgb + 1, rgb + 2, 0]]
        diff = table[index].astype(np.float32) - a[:, [1, 2, 3, 0]]
        visible = diff[a[:, 0] != 0]
        rms = np.sqrt(((visible[:, :3] - .5 * visible[:, 3:]) ** 2).mean()
                      + .25 * (visible[:, 3] ** 2).mean())
        if rms > (7 if family else 2.5):
            if len(group) > 1:
                return [item for pair in group for item in bitmaps((job[0], [pair]))]
            continue
        data = indexed(ident, width, height, table, index, len(group) > 1)
        result.append((ident, data, float(rms)))
    return result


def tip(data, shared):
    import numpy as np
    from PIL import Image

    im = Image.open(io.BytesIO(data[2:])).convert("RGB")
    pixels = np.asarray(im, dtype=np.float32)
    for quality in (78, 82, 86, 90):
        out = io.BytesIO()
        im.save(out, "JPEG", quality=quality, subsampling=0, optimize=not shared)
        if not shared and out.tell() + 2 >= len(data):
            break
        diff = pixels - np.asarray(Image.open(out))
        if (diff ** 2).mean() <= 4.2 ** 2:
            return data[:2] + out.getvalue()
    return data


def effects(name):
    return any(s in name for s in (
        "ShotColors_", "TwinsColorMuzzle_", "IsidaThunder2019Assets_",
        "Vulcan2019Effects_", "Vulcan2021Visuals_", "era2019.titan.",
        "era2019.viking.Assets_", "era2019.mammoth.Assets_", "era2019.wasp.Assets_",
    )) or (name.startswith("era2019.supplies.") and name.endswith("_beam"))


def varint(value):
    if value < 128:
        return bytes([value])
    return bytes([128 | (value & 127)]) + varint(value >> 7)


def inline_art(abc):
    """Update only image constants in the inspected public frame1 ABC."""
    import base64

    import numpy as np
    from PIL import Image

    # Offsets below refer to the inspected ABC tag, including its name.
    # Require the exact ABC so a future build cannot acquire a new reference
    # to the discarded string or be edited at a stale offset.
    digest = "07e3af044fdd7700f90b130b8aa5c49c851339a6166d123383552c8bbd4f4f2d"
    if hashlib.sha256(abc).hexdigest() != digest:
        return abc
    # Old full-size Legend source (string #37242) is unreferenced. The four
    # active icons are #37503..37506. Keep the slot to preserve all indices.
    abc = abc[:1777394] + b"\0" + abc[3449153:]
    # Base64 PNG sheets used by preparePtAssets, in decreasing offset order.
    for offset, size in [(1291695, 440940), (1151884, 139808), (999561, 152320)]:
        raw = base64.b64decode(abc[offset:offset + size], validate=True)
        im = Image.open(io.BytesIO(raw)).convert("RGBA")
        rgba = np.asarray(im, dtype=np.uint16).reshape(-1, 4)
        rgba[:, :3] = (rgba[:, :3] * rgba[:, 3:] + 127) // 255
        palette, indices = quantize(rgba[:, [3, 0, 1, 2]], *im.size)
        rgb = palette[:, 1:].astype(float) * 255 / palette[:, :1].clip(min=1)
        out = Image.frombytes("P", im.size, indices.tobytes())
        out.putpalette(np.rint(rgb).clip(0, 255).astype(np.uint8).tobytes())
        png = io.BytesIO()
        out.save(png, "PNG", transparency=palette[:, 0].tobytes(), optimize=True)
        text = base64.b64encode(png.getvalue())
        abc = abc[:offset - len(varint(size))] + varint(len(text)) + text + abc[offset + size:]
    return abc


def optimize(body, workers):
    records = list(tags(body))
    names = {i: name for _, kind, data in records if kind in (56, 76)
             for i, name in symbols(data)}
    from PIL import Image

    groups = defaultdict(list)
    replacements = {}
    tips = {}
    for _, kind, data in records:
        if kind not in (36, 21):
            continue
        ident, = struct.unpack_from("<H", data)
        name = names.get(ident, "")
        if kind == 21:
            if "LoaderTips_coldload" in name:
                image = Image.open(io.BytesIO(data[2:])).convert("RGB")
                top = image.crop((0, 0, image.width, 160))
                tips[ident] = (data, hashlib.sha256(top.tobytes()).digest())
        elif data[2] == 5 and len(data) >= 300:
            width, height = struct.unpack_from("<HH", data, 3)
            alpha = zlib.decompress(data[7:])[::4]
            family = effects(name) and len(data) >= 5000
            key = hashlib.sha256(alpha).digest() if family and 0 in alpha else ident
            groups[width, height, family, key].append((ident, data))

    # Translations often differ only at the bottom. A shared Huffman table
    # gives identical JPEG prefixes for the same scene in both languages.
    counts = Counter(key for _, key in tips.values())
    for ident, (data, key) in tips.items():
        replacements[ident] = tip(data, counts[key] > 1)

    jobs = sorted(groups.items(), key=lambda p: -sum(len(b) for _, b in p[1]))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for variants in pool.map(compress_bitmaps, jobs):
            for ident, data, error in variants:
                replacements[ident] = data
                if error:
                    print(f"{ident} {names.get(ident)} RMS {error:.2f}", flush=True)

    out = bytearray()
    last = changed = 0
    for start, kind, data in records:
        if kind == 82 and len(data) > 4000000:
            replacement = inline_art(data)
        elif kind in (36, 21):
            ident, = struct.unpack_from("<H", data)
            replacement = replacements.get(ident)
        else:
            continue
        if replacement is None or replacement == data:
            continue
        out.extend(body[last:start])
        out.extend(struct.pack("<HI", kind << 6 | 63, len(replacement)))
        out.extend(replacement)
        last = start + (6 if body[start] & 63 == 63 else 2) + len(data)
        changed += 1
    out.extend(body[last:])
    print(f"Updated artwork in {changed} tags")
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--optimize-art", action="store_true",
                        help="Apply palette reduction and recompress loading tips once on original art")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    version, body = unpack(args.source.read_bytes())
    if args.optimize_art:
        body = optimize(body, args.workers)
    result = pack(version, body)
    if unpack(result) != (version, body):
        raise ValueError("SWF round trip failed")
    with args.output.open("xb") as file:
        file.write(result)
    print(f"{args.source.stat().st_size:,} -> {len(result):,} bytes")


if __name__ == "__main__":
    main()
