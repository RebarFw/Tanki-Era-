"""Install the garage card helper and retain only the patched main ABC."""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

repo = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(repo / 'client/containers'), str(repo / 'tools/library')]
from assemble_batch_art import read_swf, find
from compact import pack

base, patched, swc, output = map(Path, sys.argv[1:])
data = base.read_bytes()
if hashlib.sha256(data).hexdigest() != '367e1926d6a35505d34abdd21d3c8d24da6f60b1fc256c6d64747e32b90f164f':
    raise ValueError('Unexpected base library')
version, header, tags = read_swf(data)
_, _, edited = read_swf(patched.read_bytes())
if [t[:2] for t in tags] != [t[:2] for t in edited]:
    raise ValueError('Unexpected tag order')
index, = (i for i, t in enumerate(tags) if t[:2] == (82, b'frame1') and len(t[2]) == 4984019)
with ZipFile(swc) as archive:
    _, _, helpers = read_swf(archive.read('library.swf'))
helper = helpers[find(helpers, b'era2019/garage/SpecialCards')]
tags[index:index+1] = [helper, edited[index]]
output.write_bytes(pack(version, header + b''.join(tag[2] for tag in tags)))
