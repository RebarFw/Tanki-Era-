# Skin Container

The Tier 50 bonus awards one Skin Container. Garage → Special shows it after the normal container. Open 1, 5 or 15 to get one missing XT or LC skin per container. After completing the collection, each additional container extends Premium by 10 days.

The garage preview uses resource 1962011 revision 1. The Battle Pass embeds the same PNG as Art25. A color filter on the closed and open crate layers preserves the original 1, 5 and 15 animations and shared cache entries. Normal containers keep the original textures.

The client sends `garage;containers_open;skin:5;<requestId>` for five Skin Containers. The normal command still takes a plain amount. Retries reuse the whole command. A full state carries both `count` and `skinCount`. Partial updates can omit `skinCount`.

## Rebuild

Use Java 21, FFDec 26.2.1, Python 3 and GNU patch. Run in an empty directory with REPO pointing at the checkout and FFDEC pointing at ffdec.jar.

```bash
set -eu
base=393e1c9ab6327a15c83c4b8b9a44bba9c0ce4d56
src="$REPO/client/containers"
git -C "$REPO" show "$base:assets/library.swf" >original.swf
git -C "$REPO" show "$base:assets/ClanAddon.swf" >base-clan.swf
ffdec() { java -Xmx1600m -jar "$FFDEC" "$@"; }
dialog=alternativa.tanks.model.item.container.gui.opening.ContainerOpenDialog
integration=era2019.containers.ContainerIntegration
ffdec -selectclass "$dialog,$integration" -export script exported original.swf
ffdec -selectclass bridge.BattlePassArtwork -export script exported base-clan.swf
for name in ContainerOpenDialog ContainerIntegration BattlePassArtwork; do
    sed 's/[[:space:]]*$//' "$(find exported -name "$name.as")" >"$name.as"
    patch "$name.as" <"$src/$name-skin.patch"
done
ffdec -replace original.swf edited.swf "$dialog" ContainerOpenDialog.as "$integration" ContainerIntegration.as
python3 -B "$src/assemble_skin.py" library
ffdec -replace base-clan.swf clan-image.swf 816 "$src/skin.png" lossless2
python3 -B "$src/assemble_skin.py" expand
ffdec -replace clan-expanded.swf clan-edited.swf bridge.BattlePassArtwork BattlePassArtwork.as
python3 -B "$src/assemble_skin.py" clan
```

The two outputs are release.swf for the game library and release-clan.swf for the full clan module.
