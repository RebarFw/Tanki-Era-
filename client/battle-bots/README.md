# Bots in Create Battle

The Bots checkbox appears under Supplies and starts unchecked on each new form. It is available with or without PRO Battle. The client sends a Boolean `botsEnabled` field with the existing battle creation request. Servers supporting the option treat a missing field as false.

The patch reuses the native checkbox, its event listeners and the battle feature change handler. In compact windows, Alterations follows Bots in the left column. The tall layout keeps Alterations on the right.

## Build

Use Java 21, FFDec 26.2 and Python 3. From the repository root with FFDEC pointing to your FFDec directory, run

```sh
work=$(mktemp -d)
git show fa33e1fb05593b83443e54a6412fbac1c71a790c:assets/library.swf > "$work/base.swf"
cp_path="$work:$FFDEC/lib/*:$FFDEC/ffdec.jar"
javac -proc:none -cp "$cp_path" -d "$work" client/battle-bots/PatchBattleBots.java
java -Xmx1250m -cp "$cp_path" PatchBattleBots "$work/base.swf" "$work/edited.swf"
python3 tools/library/compact.py "$work/edited.swf" "$work/library.swf"
```

Check the output against the checksum for this release. Open Create Battle at normal and compact heights, toggle Bots twice, and verify that the other checkboxes keep their values. Create separate battles with Bots on and off and confirm that the next form always starts unchecked.
