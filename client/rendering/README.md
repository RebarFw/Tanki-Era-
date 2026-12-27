# Battle texture resolution

The previous GPU budget counted all process-private memory. At 1,210 MiB it could restrict textures to 512 × 512 pixels, then to 256 × 256 at 1,280 MiB. The renderer clears sampler bindings between frames. The maintenance pass could therefore select a visible texture for eviction immediately after drawing it, then reload it at the smaller size.

`PatchTextureQuality.java` changes two methods in `BattleGpuCare`.

- `bitmap` requests the original upload dimensions through the existing allocator. Allocation retries, idle trimming and the smaller emergency upload on an actual failure remain available.
- `maintain` only targets unbound GPU uploads unused for at least 15 seconds during proactive cleanup. A rescued upload becomes eligible for a full-size retry after the eight-second error cooldown, even if process memory remains high. The code still protects bound textures and spaces upgrades at least 650 ms apart.

Original bitmap data, sampling settings, normal mip generation and the short paint preview during a tank join are unchanged. The shared library also honors the cache location supplied by compatible launchers. Clients without that provider retain their AppData path.

## Reproduce the library

Use JDK 21, FFDec 26.2.1 and Python 3. Run from the repository root with `FFDEC` pointing to the FFDec directory. Apply these patches once to the indicated base.

```bash
set -eu
work=$(mktemp -d)
git show 58f2aada84d97ce29c81f94536837937ed795c7c:assets/library.swf > "$work/base.swf"
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" client/rendering/PatchTextureQuality.java client/resource-cache/PatchCacheRoot.java
java -Xmx900m -cp "$cp_path" PatchTextureQuality "$work/base.swf" "$work/render.swf"
java -Xmx900m -cp "$cp_path" PatchCacheRoot "$work/render.swf" "$work/compatible.swf"
python3 -B tools/library/compact.py "$work/compatible.swf" "$work/library.swf"
cmp "$work/library.swf" assets/library.swf
```

## AIR regression check

Use an isolated AIR test folder with the game runtime, its own application ID, direct rendering, depth and stencil enabled, and the candidate `library.swf`. Compile `tests/TextureCheck.as` as its startup SWF with the AIR SDK and the Flex `mx.core.BitmapAsset` dependency. Place these images from the game resource cache in the folder.

| Test input | Resource | TARA member |
| --- | --- | --- |
| grass.jpg | 644412, version 1 | grass3_3_3.jpg |
| tile.jpg | 89699, version 2 | road_7.jpg |
| paint.png | 6000451, version 1 | i |

The probe compares actual Stage3D renders against a reference at 800 MiB. It injects readings of 1,220, 1,290 and 1,380 MiB into the policy without exhausting host memory. It also checks a simulated allocation failure, temporary reduction, paint queue completion, recovery, active and bound texture retention, and idle eviction. Check the isolated AIR storage directory for `check.log` ending in `PASS` and the rendered PNGs.
