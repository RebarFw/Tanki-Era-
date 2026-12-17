# Garage Special item heading

The Garage reuses one information panel. When changing items, `showItemInfo` sets the new title and positions the buttons before binding the new selection. The button layout also refreshes the previous container count, which could replace the new title with `Container (count)`.

`PatchSpecialItemTitle` calls the existing `ContainerIntegration.unbind(this)` when the selected item changes, before the next layout. Refreshing the same item keeps the existing controls. The normal item service supplies the title, and the container count still updates while Container is selected.

## Rebuild

With Java 21, Python 3 and FFDec 26.2, set `FFDEC` to the FFDec installation directory. Run from the repository root with the previous release available locally.

```sh
work=$(mktemp -d)
git show 85e0d5054089908fc270aded55225c93c9c92bf3:assets/library.swf > "$work/base.swf"
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" client/garage/PatchSpecialItemTitle.java
java -Xmx1500m -cp "$cp_path" PatchSpecialItemTitle "$work/base.swf" "$work/edited.swf"
python3 tools/library/compact.py "$work/edited.swf" "$work/library.swf"
```

## Check in AIR

1. Open Garage → Special and select Container. Confirm the count appears in the heading.
2. Select Rename. Check the heading says Rename and the Change nickname button appears.
3. Return to Container, then select Premium Account. Check its heading and expiry time.
4. Resize the window and switch between the cards again. Only Container should show the container count.
