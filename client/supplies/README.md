# Supplies HUD

The battle worker includes two optional booleans in `init_inventory`. The client reads them before creating the slots, including when a player rejoins directly. A missing flag defaults to false. Spectators keep their empty inventory.

| withoutSupplies | withoutBonuses | Display |
| --- | --- | --- |
| false | either | Standard inventory with existing counts and shortcuts |
| true | false | Five centered gray icons for repair, armor, damage, speed and mines |
| true | true | No supplies row |

The slot objects still receive pickup, cooldown and quantity updates. When supplies are disabled, the client leaves the number labels off the display list and applies the gray overlay. Layout uses the visible icons to center the row on each resize.

## Build

Start from the public library at commit `06c484ff6597e73817554fd594e3e07a24def3ef`. Set `FLEX` to the Flex SDK directory containing the AIR libraries and `FFDEC` to the FFDec 26.2 installation. Run these commands from the repository root with Java 21 and Python 3.

```sh
work=$(mktemp -d)
git show 06c484ff6597e73817554fd594e3e07a24def3ef:assets/library.swf > "$work/base.swf"
printf '<flex-config/>\n' > "$work/minimal.xml"
java -jar "$FLEX/lib/compc.jar" -load-config="$work/minimal.xml" \
    -external-library-path="$FLEX/frameworks/libs/air/airglobal.swc" \
    -source-path="$PWD/client/supplies" -target-player=11.1 \
    -include-classes era2019.supplies.SupplyHud -output="$work/SupplyHud.swc"
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" client/supplies/PatchSupplyHud.java
java -Xmx1500m -cp "$cp_path" PatchSupplyHud "$work/base.swf" "$work/SupplyHud.swc" "$work/edited.swf"
python3 tools/library/compact.py "$work/edited.swf" "$work/library.swf"
```

Check all four combinations in AIR. Test respawning, picking up bonuses, updating counts, resizing and switching to a normal battle. Verify that empty and stocked inventories show the same five icons when only bonus boxes are enabled.
