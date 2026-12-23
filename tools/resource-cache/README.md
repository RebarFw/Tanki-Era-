# Tanki Era resource cache releases

Public bundles live in the `RebarFw/Tanki-Era-` GitHub Releases, separate from the
v1.3 launcher/library Git history. Each `.tpk` asset is named by its SHA-256 and
is never overwritten. New manifests reference existing assets for unchanged
bundles. Releases roll over before the 1,000-asset limit; older assets remain
available for old manifests and rollback.

Ordinary incremental builds also upload lossless zlib variants when they save at least 32 KiB. The manifest references both representations so existing clients can still request the original TEPK files.

Manifests and all cache bundles download exclusively from GitHub Releases. The
game connection supplies the immutable manifest URL and its expected SHA-256.
A URL fragment carries the original local cache identity and is stripped before
HTTP, preserving verified objects and receipts already on players' computers.
Package `url` fields select GitHub. Relative `path` fields remain local authoring
identifiers, not a client fallback. HTTP/stall/integrity failures stop the cache
operation; they never download cache data from the game server. Streams stop
after 45 seconds without progress.

The server intercepts all `/assets/resource-cache/` responses before sending
file content. Published legacy paths return empty HTTP 302 responses to verified
GitHub URLs; unknown paths return empty 404 responses. Case, encoded, and dot
path variants are normalized. This applies to both resource ports and loopback.
Local source copies remain available for publishing and rollback, but are not
served as cache payloads. Other HTTP resources retain their existing rate limits.

## Lossless packaging

A v1 TEPK index stores a byte offset, length and SHA-256 for each path.
The AIR client reads each range independently. Loose files and identical
ranges inside TARA archives can share storage in the same package. File
contents, individual paths and checksums are retained. The normal incremental
refresh uses this layout in any group when it saves at least 32 KiB both on
the raw package and after the normal zlib selection rule.

### Optimizing the full catalog

Run this from the tool directory on a **staging copy** of the cache. Include
the current manifest, checksum, release pointer, immutable manifest snapshot
and packages. Keep the staging area separate from the live cache and watcher.

```sh
python compact_cache.py --cache-root /path/to/staging/assets/resource-cache/v1 --libdeflate
```

The optional `--libdeflate` switch tries libdeflate level 12 as well as
Python zlib levels 6 and 9. Both emit standard zlib streams. The client
requires no additional decoder. The optimizer compares complete transfers
and leaves an unchanged package in place for savings below 8 KiB. Packages
that receive or lose resource entries are rebuilt as a set.

Resources with matching filenames, sizes and hashes can share one package.
An optional battle resource can reuse a common package that already contains
its files. Only package routing changes. Each ID, version, revision, scope
and individual path remains valid. The optimized layout is rejected if the
preferred download for one resource grows, or if any map or the common
preload would require more bytes or more packages. Raw fallbacks can grow
slightly from additional file table entries. Published assets and earlier
manifest snapshots remain available for rollback.

The tool stages new packages, updates the authoring manifest and checksum,
and writes compressed streams under `variants/`. It never moves the active
pointer. Keep the variants with the staging copy through publication.
The publisher verifies that each staged stream expands to its original
package. For a subsequent release, it can reuse an existing compressed
variant from the active snapshot when the GitHub asset still matches.

Publish with `publish.py`, validate unauthenticated downloads using
`verify_public.py`, and activate through the usual release procedure.
The release tag can advance independently of the cache format. One manifest
can use files from several release tags.

To limit a staging pass to the existing garage packages without moving any
resources between packages, use the original command instead.

```sh
python refresh.py --compact-garage /path/to/staging/assets/resource-cache/v1
```

## Automatic publication on this host

Once enabled after validation, `Start-Watch.ps1` starts a hidden, single-instance
publisher with below-normal CPU priority whenever the ordinary server launcher
starts. The publisher checks public resource/index metadata every 10 seconds,
waits for 20 seconds of stability, and then:

1. Rebuilds only affected registered resource buckets, including newly added
   texture files in those resources. Explicit feature/map resource registration
   remains authoritative; arbitrary unregistered files are not exposed or
   invented as common resources.
2. Validates all indexed resources, package and file hashes, common resources,
   and every map reference.
3. Uploads only missing hash assets, with two upload workers sharing a 2 MiB/s
   upload budget. Existing Git credentials are used in memory; none are embedded
   in game files or receipts.
4. Verifies new public downloads without credentials, publishes a hash-named
   manifest/checksum, installs immutable local snapshots and redirect mappings,
   and only then atomically replaces `active-release.sha256`.

The idle watcher owns a separate lock from actual publication jobs, so an explicit
publication can run immediately while the watcher is idle. Publications serialize
against one another, and disabling the publisher also prevents final activation.

The developer's `Distribution/Tools/Publish-Game-Update.ps1` also runs this stage
before publishing a game library. Resource-only updates do not require a client
ZIP or a server restart. Already loaded battle scenes are not broadcast a reload.

This publisher runs on the host that owns the source resources. It does not use
paid runners and cannot observe edits while that PC is off. Already published
bundles are independently downloadable from GitHub. Publisher failures retain the
previous active generation and retry after five minutes. See
`Server/Runtime/resource-publication/state.json` and timestamped watcher logs.

For an immediate explicit build/publication:

```powershell
python Server/Runtime/tools/resource-cache/auto_publish.py --runtime Server/Runtime --once
```

Automatic publication refuses global `cacheVersionBump` changes because those
require a coordinated decoder/session deployment. This does not prevent normal
resource-byte, new registered resource, or map updates.

## Rollback

Disable `resource-publication/enabled.json` first. To roll back a resource release,
atomically restore a previous published GitHub digest to `active-release.sha256` in both
`src/main/resources/data/assets/resource-cache/v1` and `build/data/assets/resource-cache/v1`.
Keep its `manifest-<digest>.json`, verified GitHub URLs in `github-downloads.properties`,
and referenced hash bundles. Existing clients
can continue their current generation; reconnects receive the restored one.
No database, account, or gameplay setting is involved.

The original mutable `manifest.json` / `manifest.sha256` remain the authoring
interface for existing feature scripts. They are not the active-generation
pointer, so an unfinished local edit cannot expose a partially uploaded release.

## Tests

`python Server/Runtime/tools/resource-cache/test_pipeline.py -v` tests changed-only
rebuilds, unchanged reuse, registration boundaries, integrity failures, atomic
activation, and rollback snapshots. Real native AIR and full game test evidence
is in the implementation's development folder.
