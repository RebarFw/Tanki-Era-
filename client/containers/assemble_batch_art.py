"""Insert the compiled artwork helper and retain only the edited dialog tag."""

import argparse
import lzma
import struct
import zlib
from pathlib import Path
from zipfile import ZipFile


HELPER = b"era2019/containers/ContainerBatchArt"
DIALOG = b"alternativa/tanks/model/item/container/gui/opening/ContainerOpenDialog"


def read_swf(swf):
    signature, version, length = struct.unpack_from("<3sBI", swf)
    if signature == b"ZWS":
        if struct.unpack_from("<I", swf, 8)[0] != len(swf) - 17:
            raise ValueError("Invalid LZMA stream length")
        stream = swf[12:17] + struct.pack("<Q", length - 8) + swf[17:]
        body = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(stream)
    elif signature in (b"FWS", b"CWS"):
        body = zlib.decompress(swf[8:]) if signature == b"CWS" else swf[8:]
    else:
        raise ValueError(f"Unsupported SWF signature {signature!r}")
    if len(body) != length - 8:
        raise ValueError("Invalid SWF length")
    frame_header_end = (5 + (body[0] >> 3) * 4 + 7) // 8 + 4
    position = frame_header_end
    tags = []
    while position < len(body):
        begin = position
        header, = struct.unpack_from("<H", body, position)
        position += 2
        kind, size = header >> 6, header & 63
        if size == 63:
            size, = struct.unpack_from("<I", body, position)
            position += 4
        end = position + size
        if end > len(body):
            raise ValueError("Truncated SWF tag")
        name = body[position + 4:end].split(b"\0", 1)[0] if kind == 82 else None
        tags.append((kind, name, body[begin:end]))
        position = end
    return version, body[:frame_header_end], tags


def write_swf(output, version, frame_header, tags):
    body = frame_header + b"".join(tag[2] for tag in tags)
    output.write_bytes(struct.pack("<3sBI", b"CWS", version, len(body) + 8) + zlib.compress(body))


def find(tags, name):
    index, = (i for i, tag in enumerate(tags) if tag[:2] == (82, name))
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("helper_swc", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--edited", type=Path, help="Library after FFDec replaces ContainerOpenDialog")
    args = parser.parse_args()

    version, header, tags = read_swf(args.baseline.read_bytes())
    dialog_index = find(tags, DIALOG)
    with ZipFile(args.helper_swc) as archive:
        _, _, helper_tags = read_swf(archive.read("library.swf"))
    tags.insert(dialog_index, helper_tags[find(helper_tags, HELPER)])

    if args.edited:
        edited_version, edited_header, edited_tags = read_swf(args.edited.read_bytes())
        if (version, header) != (edited_version, edited_header) or len(tags) != len(edited_tags):
            raise ValueError("The edited SWF has a different frame header or tag count")
        dialog_index += 1
        if not all(a[:2] == b[:2] for a, b in zip(tags, edited_tags)):
            raise ValueError("FFDec changed the SWF tag order")
        tags[dialog_index] = edited_tags[dialog_index]

    write_swf(args.output, version, header, tags)


if __name__ == "__main__":
    main()
