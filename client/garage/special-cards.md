# Garage Special cards

The normal Container, Skin Container, Rename and Premium Account share the bright green card style. The list sorts owned cards first by default. SpecialCards normalizes the four renderer rows before icon creation and sorting, so a change in stock leaves the order intact. Ownership, prices and balances in the item service stay unchanged.

The skin_containers receipt shows the amount received and the resulting Skin Container balance. The client keeps the existing receipt and acknowledgement protocol.

## Build

Use Java 21, FFDec 26.2.1, the Flex 4.6 SDK with AIR and Python 3. Set FFDEC to the FFDec directory and SDK to the Flex SDK directory. Run from the repository root.

```bash
set -eu
work=$(mktemp -d)
src="$PWD/client/garage"
git show c9e384507d5f3416da36a5ddb7b9ab698c363df1:assets/library.swf >"$work/base.swf"
mkdir -p "$work/src/era2019/garage"
cp "$src/SpecialCards.as" "$work/src/era2019/garage/"
echo '<flex-config/>' >"$work/minimal.xml"
(cd "$SDK/frameworks"
 java -jar "$SDK/lib/compc.jar" -load-config="$work/minimal.xml" \
   -external-library-path="$SDK/frameworks/libs/air/airglobal.swc" \
   -target-player=11.3 -source-path="$work/src" \
   -include-classes era2019.garage.SpecialCards -output="$work/cards.swc")
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" "$src/PatchSpecialCards.java"
java -Xmx1500m -cp "$cp_path" PatchSpecialCards "$work/base.swf" "$work/patched.swf"
python3 -B "$src/assemble_cards.py" "$work/base.swf" "$work/patched.swf" "$work/cards.swc" "$work/library.swf"
```

Check the four cards with empty and nonempty balances. Select each card and verify its title and controls. On a test server, grant Skin Containers while the garage is open and verify the receipt, balance and order. Repeat with a normal container grant.
