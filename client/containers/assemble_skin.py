"""Keep only the two edited container scripts and the new Battle Pass artwork."""
import argparse
from pathlib import Path
import struct
import sys
import zlib

from assemble_batch_art import DIALOG, find, read_swf

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/library"))
from compact import pack, symbols


def tag(kind, data):
    return kind, None, struct.pack("<HI", (kind << 6) | 63, len(data)) + data


def payload(entry):
    raw = entry[2]
    return raw[6 if raw[0] & 63 == 63 else 2:]


def read(path):
    return read_swf(Path(path).read_bytes())


def library():
    version, header, tags = read("original.swf")
    edited = read("edited.swf")[2]
    for name in (DIALOG, b"era2019/containers/ContainerIntegration"):
        tags[find(tags, name)] = edited[find(edited, name)]
    body = header + b"".join(t[2] for t in tags)
    Path("release.swf").write_bytes(pack(version, body))


def clan(final):
    version, header, tags = read("base-clan.swf")
    images = read("clan-image.swf")[2]
    icon, = (t for t in images if t[0] == 36 and payload(t)[:2] == struct.pack("<H", 816))
    assert struct.unpack_from("<HH", payload(icon), 3) == (151, 94)

    # Keep Viking XT intact. Copy the bitmap wrapper under a new symbol.
    base = b"bridge/BattlePassArtwork_Art18"
    new = base[:-2] + b"25"
    new_id = 30000
    definitions = {2, 6, 7, 10, 11, 14, 20, 21, 22, 32, 33, 34, 35, 36, 37,
                   39, 46, 48, 60, 75, 83, 84, 87, 90, 91}
    assert all(int.from_bytes(payload(t)[:2], "little") != new_id
               for t in tags if t[0] in definitions)
    names = dict(pair for t in tags if t[0] == 76 for pair in symbols(payload(t)))
    assert names[816] == base.decode().replace("/", ".")
    assert new.decode().replace("/", ".") not in names.values()
    wrapper = payload(tags[find(tags, base)])
    assert b"_Art18" in wrapper
    extra = tag(82, wrapper.replace(b"_Art18", b"_Art25"))
    symbol = tag(76, struct.pack("<HH", 1, new_id) + new.replace(b"/", b".") + b"\0")
    art = tag(36, struct.pack("<H", new_id) + payload(icon)[2:])
    name = b"bridge/BattlePassArtwork"
    index = find(tags, name)
    tags[index:index] = [art, extra, symbol]
    path = Path("clan-expanded.swf")
    if final:
        edited = read("clan-edited.swf")[2]
        tags[index + 3] = edited[find(edited, name)]
        path = Path("release-clan.swf")
    body = header + b"".join(t[2] for t in tags)
    path.write_bytes(struct.pack("<3sBI", b"CWS", version, len(body) + 8) + zlib.compress(body, 9))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("library", "expand", "clan"))
    step = parser.parse_args().step
    if step == "library":
        library()
    else:
        clan(step == "clan")
