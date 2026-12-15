# Compact game library

The player still downloads one self-contained SWF. Flash decodes each bitmap by its original character ID. Color variants with matching transparency share an indexed pixel layout, with a different palette per variant. Each bitmap has an independent zlib stream. A block boundary after the palette lets SWF LZMA compression reuse the identical pixel data across variants. No runtime image generator or additional download is involved.

## Future client changes

Keep the published SWF as the starting point for code patches. If a tool outputs an uncompressed or zlib SWF, repack it with Python 3 before publishing.

```sh
python3 tools/library/compact.py edited.swf library.swf
```

This default mode uses the standard library, preserves the complete decompressed SWF body and verifies a round trip. It writes a new file. Test it in AIR, then update `assets/library.swf` and its entry in `SHA256SUMS.txt` together.

## Reproducing the artwork pass

Use the original public library from `da300c1aea2fd4bdfdc3f7079bc8a9e5638c23eb`. The artwork pass is lossy. Running it again on a previously optimized library can degrade JPEG quality.

```sh
git show da300c1aea2fd4bdfdc3f7079bc8a9e5638c23eb:assets/library.swf > original.swf
python3 -m pip install numpy==2.5.5 scipy==1.18.1 Pillow==13.0.0 zopfli==0.4.3
python3 tools/library/compact.py original.swf library.swf --optimize-art --workers 3
```

The build used Python 3.12. The palette pass keeps fully transparent pixels separate and measures error over black and white backgrounds. It falls back to individual palettes or the original pixels when a group exceeds its error limit. English and Russian loading tips retain their own captions. JPEG quality is selected separately for each image.

A hash check limits the embedded artwork edits to the inspected ABC block. Three Base64 PNG sheets in `preparePtAssets` are re-encoded. The obsolete Legend source image in string slot 37242 is cleared without renumbering the pool. The four live icons in slots 37503 through 37506 are preserved. When validating a rebuild, compare all method bodies and symbol bindings, check the bitmap sizes and transparency masks, and exercise the rank icons, shot colors and login screen in AIR.
