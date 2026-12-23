"""Update BridgePassWindow.drawPass in the ClanAddon from b57393f.

Run with Python 3 and the input and output SWF paths. The server supplies
cumulative season totals and cumulative targets. Tier one therefore starts
at its target minus 40 stars. Later tiers still use the preceding target.
"""
from pathlib import Path
import hashlib
import sys
import zlib

BASE = "2b412dd31d0d740ae2717f3effb18d661361349e391ea354a83cc3f4ba16bd02"

# Slot 1 is the zero-based tier, slot 2 the target and slot 3 the
# previous threshold. The activation object is already on the stack
# for setslot 3. Reuse it to keep the branch and method the same size.
BEFORE = bytes.fromhex("65 01 6c 01 24 00 ab 12 07 00 00 24 00 73")
AFTER = bytes.fromhex(
    "2a 6c 01 "        # dup, getslot 1
    "11 0b 00 00 "     # iftrue -> existing previous-tier lookup
    "65 01 6c 02 "     # getscopeobject 1, getslot 2
    "24 28 c6"         # pushbyte 40, subtract_i
)


def patch(data):
    if hashlib.sha256(data).hexdigest() != BASE or data[:3] != b"CWS":
        raise ValueError("Unexpected ClanAddon input")
    body = zlib.decompress(data[8:])
    prefix = bytes.fromhex("6d 02 f0 dd 01 65 01")
    suffix = bytes.fromhex("10 16 00 00 5d 6d")
    if len(BEFORE) != len(AFTER) or body.count(prefix + BEFORE + suffix) != 1:
        raise ValueError("Unexpected tier calculation")
    edited = body.replace(prefix + BEFORE + suffix, prefix + AFTER + suffix)
    return data[:8] + zlib.compress(edited, 9)


if __name__ == "__main__":
    Path(sys.argv[2]).write_bytes(patch(Path(sys.argv[1]).read_bytes()))
