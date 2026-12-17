# Battle and map previews

Team battles, deathmatch and Create Battle share `BattleInfoParamsView`. The original view centers a clipping rectangle on a 750 × 500 image. On large windows the rectangle extends past the image and exposes the panel background.

`PatchBattlePreview` changes the constructor of the artwork layer to use `BattlePreview`. The view sets that layer's `scrollRect` when an image loads and on each width or height change. The new layer keeps the original crop when it fits. Otherwise it scales the bitmap uniformly to cover the opening and centers it within the clip. This uses the actual bitmap dimensions, including maps with shorter previews. The frame, labels, ranks, loading indicator and copy-link row keep their existing sizes.

## Rebuild

Use Java 21, Python 3, the Flex SDK with AIR libraries and FFDec 26.2. Set `FLEX` and `FFDEC` to the SDK and FFDec directories. From the repository root, build from the public library immediately before this change.

```sh
work=$(mktemp -d)
git show 2fc56aa0c924f598f341764e69eb03942130dad9:assets/library.swf > "$work/base.swf"
printf '<flex-config/>\n' > "$work/minimal.xml"
java -jar "$FLEX/lib/compc.jar" -load-config="$work/minimal.xml" \
    -external-library-path="$FLEX/frameworks/libs/air/airglobal.swc" \
    -source-path="$PWD/client/battle-preview" -target-player=11.1 \
    -include-classes era.ui.preview.BattlePreview -output="$work/BattlePreview.swc"
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" client/battle-preview/PatchBattlePreview.java
java -Xmx1500m -cp "$cp_path" PatchBattlePreview "$work/base.swf" "$work/BattlePreview.swc" "$work/edited.swf"
python3 tools/library/compact.py "$work/edited.swf" "$work/library.swf"
```

## Verify in AIR

- Open a team battle with a copy link. At 3840 × 2160 the artwork should fill the 1256 × 805 opening inside the border. At 2560 × 1440 it should fill 829 × 517. Check the corners and the row below the picture.
- Switch between Space Mode and regular maps. Try Bobruisk (750 × 467) and Stadium (751 × 500). Confirm the loading icon keeps its size and each new image fills the opening.
- Repeat in deathmatch and Create Battle. Resize from 1080p to 4K and back without changing maps. The 1080p crop should match the initial view exactly.
