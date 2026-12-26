"""Combine the paint favorites helper with the two modified garage methods."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

repo = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(repo / 'client/containers'), str(repo / 'tools/library')]
from assemble_batch_art import read_swf, find
from compact import pack, unpack

base, patched, swc, output = map(Path, sys.argv[1:])
data = base.read_bytes()
if hashlib.sha256(data).hexdigest() != '3b54ec6985903d6bfbb17aea06c9d8c5efaf36478ab1264e54c727cfb4ae9b7d':
    raise ValueError('Expected the client with the Mammoth power fix')
version, header, tags = read_swf(data)
_, _, edited = read_swf(patched.read_bytes())
if [t[:2] for t in tags] != [t[:2] for t in edited]:
    raise ValueError('Unexpected tag order')
index, = (i for i, t in enumerate(tags) if t[:2] == (82, b'frame1') and len(t[2]) == 4984385)
with ZipFile(swc) as archive:
    _, _, helpers = read_swf(archive.read('library.swf'))
helper = helpers[find(helpers, b'era2019/garage/PaintFavorites')]
tags[index:index+1] = [helper, edited[index]]
body = header + b''.join(tag[2] for tag in tags)
result = pack(version, body)
if unpack(result) != (version, body):
    raise ValueError('Compressed library did not round trip')
output.write_bytes(result)
