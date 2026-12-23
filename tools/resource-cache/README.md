# Tanki Era resource cache releases

Public bundles live in the `RebarFw/Tanki-Era-` GitHub Releases, separate from the
v1.3 launcher/library Git history. Each `.tpk` asset is named by its SHA-256 and
is never overwritten. New manifests reference existing assets for unchanged
bundles. Releases roll over before the 1,000-asset limit; older assets remain
available for old manifests and rollback.

The publisher also uploads lossless zlib variants when they save at least 32 KiB. The manifest references both representations so existing clients can still request the original TEPK files.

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

## Garage packages

The v1 TEPK index gives each file its own offset, size and SHA-256. A garage
package can store a model or image once when a loose file has exactly the same
bytes as a range inside a TARA archive. Other duplicate files in the same
package can also share an offset. AIR still verifies and installs every file
under its original name. File hashes, resource revisions, cache namespace and
the contents of the archives stay unchanged.

The publisher uses this layout when rebuilding a changed garage package if it
saves at least 32 KiB both on the raw package and on the preferred download
after applying the zlib selection rule. All other groups keep their layout.

To repack existing garage packages, run the following from the tool directory
with a **staging copy** of the cache including its packages.

```sh
python refresh.py --compact-garage /path/to/staging/assets/resource-cache/v1
```

This checks the input, reads only indexed packages, writes new hash-named
packages and updates the staging manifest and checksum. It skips source scans
and leaves the active release pointer alone. Publish the staging copy with
`publish.py`, verify the public downloads with `verify_public.py`, then activate
using the normal release procedure. Keep the previous packages for rollback.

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
