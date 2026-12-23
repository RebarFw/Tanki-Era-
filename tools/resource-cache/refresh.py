"""Rebuild only cache buckets whose registered public resource bytes changed."""
from __future__ import annotations
import argparse,hashlib,json,os,pathlib,struct,uuid,time,re
from publish import MIN_COMPRESSION_SAVINGS,canonical,compressed_variant,sha,validate_cache

EXTENSIONS={'jpg','jpeg','xml','3ds','tara','swf','png','tnk','json','mp3'}

def atomic(path,data):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temporary.write_bytes(data)
        for attempt in range(20):
            try:os.replace(temporary,path);break
            except PermissionError:
                if attempt==19:raise
                time.sleep(.025)
    finally:
        if temporary.exists():temporary.unlink()

def snapshot(root,payload):
    root=pathlib.Path(root);digest=hashlib.sha256(payload).hexdigest()
    target=root/('manifest-'+digest+'.json')
    if target.exists():assert target.read_bytes()==payload,'Immutable manifest changed'
    else:atomic(target,payload)
    return digest

def encode_bundle(content, share=False):
    """Retain the v1 file table. The AIR reader seeks each record independently."""
    payload = bytearray()
    offsets = {}
    if share:
        # Keep whole archives intact. Loose files often already occur verbatim
        # inside them, even when filenames or image extensions differ.
        for path, data in content.items():
            if path.endswith('.tara') and data not in offsets:
                offsets[data] = len(payload)
                payload.extend(data)
    archive_end = len(payload)
    rows = []
    for path, data in content.items():
        offset = offsets.get(data, -1) if share else -1
        if offset < 0 and archive_end and data:
            offset = payload.find(data, 0, archive_end)
        if offset < 0:
            offset = len(payload)
            payload.extend(data)
        if share:
            offsets[data] = offset
        rows.append(dict(path=path, sha256=hashlib.sha256(data).hexdigest(),
                         size=len(data), offset=offset))
    header = canonical(dict(files=rows, format=1))
    return b'TEPK\x01' + struct.pack('>I', len(header)) + header + payload

def transfer_size(binary):
    return len(compressed_variant(binary) or binary)

def garage_bundle(content, original):
    # AIR readBytes(..., length=0) reads through EOF. Leave that layout alone.
    if not all(content.values()):
        return original
    compact = encode_bundle(content, share=True)
    # A smaller raw package can lose its zlib variant. Don't churn immutable
    # URLs unless both the fallback and the normal download improve.
    if len(original) - len(compact) < MIN_COMPRESSION_SAVINGS:
        return original
    if transfer_size(original) - transfer_size(compact) < MIN_COMPRESSION_SAVINGS:
        return original
    return compact

def refresh(cache_root,static_root):
    """With static_root=None, only compact existing, verified garage packages."""
    cache_root=pathlib.Path(cache_root)
    if static_root is None:
        validate_cache(cache_root)
    else:
        static_root=pathlib.Path(static_root).resolve()
    manifest=json.loads((cache_root/'manifest.json').read_bytes());original_manifest=canonical(manifest);changed=[]
    for package_name,package in manifest['packages'].items():
        garage = package.get('group') == 'garage'
        if static_root is None and not garage:
            continue
        old=(cache_root/package['path']).read_bytes();assert hashlib.sha256(old).hexdigest()==package['sha256']
        header_length=struct.unpack('>I',old[5:9])[0];index=json.loads(old[9:9+header_length]);body=old[9+header_length:]
        content={row['path']:body[row['offset']:row['offset']+row['size']]for row in index['files']}
        original=dict(content)
        source_keys = package['resources'] if static_root is not None else ()
        for key in source_keys:
            resource=manifest['resources'].get(key)
            if resource is None or resource['package']!=package_name:continue
            files=resource['files'];before=canonical(files)
            parents={pathlib.PurePosixPath(meta['path']).parent for meta in files.values()}
            assert len(parents)==1,'Resource spans directories: '+key
            parent=next(iter(parents));directory=(static_root/str(parent)).resolve()
            directory.relative_to(static_root)
            if directory.is_dir():
                for path in sorted(directory.iterdir()):
                    if not path.is_file()or path.name.startswith('.')or path.suffix.lower().lstrip('.')not in EXTENSIONS:continue
                    path.resolve().relative_to(static_root)
                    relative=(parent/path.name).as_posix();data=path.read_bytes();digest=hashlib.sha256(data).hexdigest()
                    files[path.name]=dict(path=relative,sha256=digest,size=len(data));content[relative]=data
            # Missing source files remain recoverable from their already-verified
            # package. Removing a registered resource requires an explicit index edit.
            for meta in files.values():assert meta['path']in content and hashlib.sha256(content[meta['path']]).hexdigest()==meta['sha256']
            if canonical(files)!=before:resource['revision']=hashlib.sha256(canonical(files)).hexdigest()
        if content == original and static_root is not None:
            continue
        binary = old if static_root is None else encode_bundle(content)
        if garage:
            binary = garage_bundle(content, binary)
        if binary == old:
            continue
        digest=hashlib.sha256(binary).hexdigest();relative='packages/'+digest+'.tpk'
        atomic(cache_root/relative,binary)
        package.update(path=relative,sha256=digest,size=len(binary),version=digest);package.pop('url',None);package.pop('zlib',None)
        changed.append(package_name)
    if changed or canonical(manifest)!=original_manifest:
        manifest['version']=hashlib.sha256(canonical({k:v for k,v in manifest.items()if k!='version'})).hexdigest()
        payload=canonical(manifest);atomic(cache_root/'manifest.json',payload);atomic(cache_root/'manifest.sha256',(hashlib.sha256(payload).hexdigest()+'\n').encode())
    validate_cache(cache_root)
    return changed

def activate(source_root,runtime_root,candidate):
    source_root=pathlib.Path(source_root);runtime_root=pathlib.Path(runtime_root);candidate=pathlib.Path(candidate)
    payload=(candidate/'manifest.json').read_bytes();manifest=json.loads(payload);digest=hashlib.sha256(payload).hexdigest()
    assert (candidate/'manifest.sha256').read_text().strip()==digest
    receipt=json.loads((candidate/'publication.json').read_bytes())
    manifest_url=receipt['manifest_download_url']
    assert re.fullmatch(r'https://github\.com/RebarFw/Tanki-Era-/releases/download/resource-cache-v[0-9]+/manifest-'+digest+r'\.json',manifest_url)
    redirects={p['path']:p['url']for p in manifest['packages'].values()}
    for p in manifest['packages'].values():
        assert re.fullmatch(r'https://github\.com/RebarFw/Tanki-Era-/releases/download/resource-cache-v[0-9]+/'+p['sha256']+r'\.tpk',p['url'])
    redirects.update({'manifest-'+digest+'.json':manifest_url,'manifest-'+digest+'.sha256':manifest_url.replace('.json','.sha256'),
        'manifest.json':manifest_url,'manifest.sha256':manifest_url.replace('.json','.sha256')})
    # Content is installed before either active pointer moves. Older snapshots
    # and bundle names are retained so in-flight/reconnecting clients stay valid.
    for root in [source_root,runtime_root]:
        root.mkdir(parents=True,exist_ok=True)
        snapshot(root,payload)
        index=root/'github-downloads.properties';retained={}
        if index.exists():
            retained=dict(line.split('=',1)for line in index.read_text().splitlines()if '='in line)
        retained.update(redirects)
        atomic(index,(''.join(key+'='+value+'\n'for key,value in sorted(retained.items()))).encode())
        for package in manifest['packages'].values():
            target=root/package['path'];source=source_root/package['path']
            if target.resolve()!=source.resolve()and (not target.exists()or sha(target)!=package['sha256']):atomic(target,source.read_bytes())
        atomic(root/'manifest.json',payload)
        atomic(root/'manifest.sha256',(digest+'\n').encode())
    for root in [source_root,runtime_root]:atomic(root/'active-release.sha256',(digest+'\n').encode())
    return digest

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Repack a staging copy without scanning static assets or activating it.')
    parser.add_argument('--compact-garage', required=True, type=pathlib.Path, metavar='CACHE_ROOT')
    args = parser.parse_args()
    print('Repacked garage packages:', refresh(args.compact_garage, None))
