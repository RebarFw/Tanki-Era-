# Paint favorites

Click the star in the lower right of an owned paint card to put that paint at the front. The most recently starred paint comes first. Click a gold star to return the paint to its usual position. The selected and equipped paints stay unchanged.

The AIR client saves paint IDs in a local shared object for each account on the device. It uses the game's internal item names, so changing language does not reset the order. If local storage is disabled, favorites last for the current session.

## Rebuild

Use Java 21, FFDec 26.2.1, the Flex 4.6 SDK with AIR and Python 3. Set `FFDEC` and `SDK` to their installation directories. Start at the repository root with the preceding release available locally.

```bash
set -eu
work=$(mktemp -d)
src="$PWD/client/garage"
git show aaffc299c84160e6c9d7b9bfd0f2db1911d5b083:assets/library.swf > "$work/base.swf"
mkdir -p "$work/src/era2019/garage"
cp "$src/PaintFavorites.as" "$work/src/era2019/garage/"
echo '<flex-config/>' > "$work/minimal.xml"
(cd "$SDK/frameworks"
 java -jar "$SDK/lib/compc.jar" -load-config="$work/minimal.xml" \
   -external-library-path="$SDK/frameworks/libs/air/airglobal.swc" \
   -target-player=11.3 -source-path="$work/src" \
   -include-classes era2019.garage.PaintFavorites -output="$work/stars.swc")
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" "$src/PatchPaintFavorites.java"
java -Xmx1g -cp "$cp_path" PatchPaintFavorites "$work/base.swf" "$work/patched.swf"
python3 -B "$src/assemble_paint_favorites.py" "$work/base.swf" "$work/patched.swf" "$work/stars.swc" "$work/library.swf"
cmp "$work/library.swf" assets/library.swf
```

## Check in AIR

1. Select Orange. Star Flora and then White. White and Flora should lead the row and Orange should remain selected.
2. Unstar White and check that Flora stays first. Scroll several cards to the right, star another paint and check that the new favorite comes into view.
3. Drag from a star to scroll. Verify that dragging leaves the stars unchanged. Double-clicking the paint away from the star should still equip it.
4. Switch tabs, filter paints and reopen the garage. Check that the right stars reappear and that shop cards and other categories have none.
5. Restart the client and check the same account. Verify a different account has its own favorites.
