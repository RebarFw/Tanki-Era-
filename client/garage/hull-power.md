# Garage hull power

The garage multiplies acceleration by 100. For Mammoth M3 and Mammoth Legacy, the input `18.4` produces `1839.9999999999998` in AIR. That text extends over the mass and modification labels.

`PatchHullPower` formats the result of `UpgradableItemPropertyValue.getValue()` only for `HULL_POWER`. It rounds the text to at most two decimal places and drops trailing zeroes. The calculator, other stats and battle physics are unchanged.

## Rebuild

Use Java 21, FFDec 26.2.1 and Python 3. Set `FFDEC` to the FFDec installation directory and run from the repository root with the previous release available locally.

```sh
work=$(mktemp -d)
git show 6a9f0efb698f2d3a38c40754345a91cd481af3da:assets/library.swf > "$work/base.swf"
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" client/garage/PatchHullPower.java
java -Xmx1g -cp "$cp_path" PatchHullPower "$work/base.swf" "$work/edited.swf"
python3 tools/library/compact.py "$work/edited.swf" "$work/library.swf"
cmp "$work/library.swf" assets/library.swf
```

## Check in AIR

1. Select Mammoth in the garage and check the power column from M0 to M3. It should read `1100`, `1400`, `1600`, `1840`.
2. Check that the selected M3 row shows `3400` for mass and `1840` for power. Both labels should fit beside the M3 badge at narrow and wide window sizes.
3. Check Mammoth Legacy for `1840` and Mammoth XT for `1600`. Confirm that Mammoth M2 still displays `5.39` speed and `74.2` turn speed.
