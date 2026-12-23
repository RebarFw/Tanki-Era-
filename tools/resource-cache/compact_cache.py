"""Lossless TEPK v1 compaction of a staging copy. Never publishes or activates."""
import argparse
import collections
import copy
import ctypes
import ctypes.util
import hashlib
import json
from pathlib import Path
import struct
import zlib

from publish import MIN_COMPRESSION_SAVINGS, canonical, validate_cache
from refresh import atomic, encode_bundle

# Avoid replacing a large package for a tiny change to its compressed version.
MIN_VARIANT_SAVINGS = 8192


def digest(data):
    return hashlib.sha256(data).hexdigest()


def wire(package):
    return package.get('zlib', package)['size']


class Deflate:
    """Optional offline encoder. AIR decodes the same standard zlib stream."""
    def __init__(self):
        name = ctypes.util.find_library('deflate')
        if not name:
            raise RuntimeError('libdeflate is unavailable. Omit --libdeflate to use Python zlib.')
        lib = ctypes.CDLL(name)
        ptr, size = ctypes.c_void_p, ctypes.c_size_t

        def bind(name, result, *args):
            fn = getattr(lib, 'libdeflate_' + name)
            fn.argtypes = args
            fn.restype = result
            return fn

        self.alloc = bind('alloc_compressor', ptr, ctypes.c_int)
        self.free = bind('free_compressor', None, ptr)
        self.bound = bind('zlib_compress_bound', size, ptr, size)
        self.compress = bind('zlib_compress', size, ptr, ptr, size, ptr, size)

    def __call__(self, data):
        context = self.alloc(12)
        if not context:
            raise MemoryError('Unable to allocate DEFLATE encoder')
        try:
            capacity = self.bound(context, len(data))
            out = ctypes.create_string_buffer(capacity)
            length = self.compress(context, data, len(data), out, capacity)
            if not length:
                raise RuntimeError('DEFLATE failed')
            return out.raw[:length]
        finally:
            self.free(context)


def shortest(data, encoder=None):
    variants = [data, zlib.compress(data, 6), zlib.compress(data, 9)]
    if encoder:
        variants.append(encoder(data))
    result = min(variants, key=len)
    if result != data and zlib.decompress(result) != data:
        raise ValueError('Lossless compression check failed')
    return result


def read_bundle(root, package):
    data = (root / package['path']).read_bytes()
    if digest(data) != package['sha256']:
        raise ValueError('Input changed during compaction')
    start = 9 + struct.unpack_from('>I', data, 5)[0]
    content = {}
    for row in json.loads(data[9:start])['files']:
        pos = start + row['offset']
        content[row['path']] = data[pos:pos + row['size']]
    return data, content


def destinations(manifest):
    """Choose one existing owner for byte-identical sets of files."""
    resources = manifest['resources']
    packages = manifest['packages']
    historical = {key for name, pkg in packages.items() for key in pkg['resources']
                  if key not in resources or resources[key]['package'] != name}
    matches = collections.defaultdict(list)
    for key, resource in resources.items():
        if key in historical:
            continue
        signature = tuple(sorted((name, f['size'], f['sha256'])
                                 for name, f in resource['files'].items()))
        matches[signature].append(key)

    def rank(key):
        owner = resources[key]['package']
        return resources[key]['scope'] != 'common', wire(packages[owner]), owner

    moves = {}
    for keys in matches.values():
        winner = min(keys, key=rank)
        target = resources[winner]['package']
        for key in keys:
            source = resources[key]['package']
            group = packages[source]['group']
            # Optional battle copies may already exist in a smaller common
            # package. Never route a common resource into an optional package.
            common_battle_copy = (group == 'battle' and resources[key]['scope'] == 'optional'
                                  and resources[winner]['scope'] == 'common')
            if source != target and (group == packages[target]['group'] or common_battle_copy):
                moves[key] = target
    return moves


def check_layout(before, after):
    """Guard all client entry points, including a one-resource cache miss."""
    left, right = before['resources'], after['resources']
    if left.keys() != right.keys():
        raise ValueError('Resource coverage changed')
    for field in ('maps', 'common', 'cacheVersionBump', 'format'):
        if before[field] != after[field]:
            raise ValueError('Cache contract changed: ' + field)
    for key, old in left.items():
        new = right[key]
        if dict(new, package=old['package']) != old:
            raise ValueError('Resource metadata changed: ' + key)
        if wire(after['packages'][new['package']]) > wire(before['packages'][old['package']]):
            raise ValueError('Larger single-resource download: ' + key)

    def cost(manifest, keys):
        names = {manifest['resources'][k]['package'] for k in keys}
        return sum(wire(manifest['packages'][n]) for n in names), len(names)

    scopes = {name: item['resources'] for name, item in before['maps'].items()}
    scopes['common'] = before['common']
    for name, keys in scopes.items():
        prior, current = cost(before, keys), cost(after, keys)
        if current[0] > prior[0] or current[1] > prior[1]:
            raise ValueError('Heavier preload: ' + name)


def compact(root, encoder=None):
    root = Path(root)
    before, coverage = validate_cache(root)
    if digest((root / 'manifest.json').read_bytes()) != (root / 'manifest.sha256').read_text().strip():
        raise ValueError('Unexpected input manifest checksum')
    after = copy.deepcopy(before)
    packages = after['packages']
    resources = after['resources']
    moves = destinations(before)
    incoming = collections.defaultdict(list)
    for key, target in moves.items():
        incoming[target].append(key)

    incoming_bytes = {}
    for name in {resources[k]['package'] for k in moves}:
        _, files = read_bundle(root, before['packages'][name])
        for key in before['packages'][name]['resources']:
            if key in moves:
                for f in resources[key]['files'].values():
                    incoming_bytes[f['path']] = files[f['path']]

    for name, old in before['packages'].items():
        data, content = read_bundle(root, old)
        keys = []
        for key in old['resources']:
            if key not in moves:
                keys.append(key)
                continue
            for f in resources[key]['files'].values():
                del content[f['path']]
        # Read only one original package at a time. Never use a package being
        # rebuilt as a source, even if two buckets exchange resources.
        for key in incoming[name]:
            keys.append(key)
            for f in resources[key]['files'].values():
                if f['path'] in content:
                    raise ValueError('Duplicate file path: ' + f['path'])
                content[f['path']] = incoming_bytes[f['path']]
            resources[key]['package'] = name
        if not keys:
            if content:
                raise ValueError('Unindexed data left behind: ' + name)
            del packages[name]
            continue
        moved = keys != old['resources']
        if not all(content.values()):
            raise ValueError('Cannot repack an empty AIR member: ' + name)
        binary = encode_bundle(content, share=True)
        if not moved and len(data) - len(binary) < MIN_COMPRESSION_SAVINGS:
            binary = data
        transfer = shortest(binary, encoder)
        if not moved and wire(old) - len(transfer) < MIN_VARIANT_SAVINGS:
            continue
        new = packages[name]
        if binary != data:
            sha = digest(binary)
            path = 'packages/' + sha + '.tpk'
            atomic(root / path, binary)
            new.update(path=path, sha256=sha, size=len(binary), version=sha, resources=keys)
            new.pop('url', None)
        new.pop('zlib', None)
        if transfer != binary:
            sha = digest(transfer)
            atomic(root / 'variants' / (sha + '.tpk.zlib'), transfer)
            new['zlib'] = dict(sha256=sha, size=len(transfer))

    check_layout(before, after)
    original_size = sum(map(wire, before['packages'].values()))
    new_size = sum(map(wire, packages.values()))
    if new_size >= original_size:
        return 0
    after['version'] = digest(canonical({k: v for k, v in after.items() if k != 'version'}))
    payload = canonical(after)
    _, checked = validate_cache(root, manifest=after)
    for field in ('verified_file_records', 'historical_package_records'):
        if coverage[field] != checked[field]:
            raise ValueError('Package coverage changed: ' + field)
    atomic(root / 'manifest.json', payload)
    atomic(root / 'manifest.sha256', (digest(payload) + '\n').encode())
    return original_size - new_size


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-root', type=Path, required=True)
    parser.add_argument('--libdeflate', action='store_true', help='also try libdeflate level 12')
    args = parser.parse_args()
    print('Saved bytes', compact(args.cache_root, Deflate() if args.libdeflate else None))
