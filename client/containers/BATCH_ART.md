# Container batch artwork

The 5- and 15-container openings share a content-addressed TEPK bundle from
`resource-cache-v1`. The client checks the package on disk when the player first
opens a batch, downloads it from GitHub on a cache miss, and keeps the decoded
bitmaps for the rest of the session. If the art is still unavailable when the
reveal starts, that opening uses the built-in container artwork.

The package contains the four closed and open sprites and the shared glow
under `containers/`. The digest and byte size in `ContainerBatchArt.as` pin
the release asset. Publish and verify the corresponding hash-named asset before
publishing a library that references a new package.

## Rebuild

Use the previous library from commit `6c7071eb2758f9e6d3c16ae55dfb62a324635081`
as the baseline and FFDec 26.2.1 to export `ContainerOpenDialog`. Normalize
trailing whitespace in the exported source and apply
`ContainerOpenDialog-batch-art.patch` to it. Compile `ContainerBatchArt.as` as
an SWC with Flex CompC targeting Flash Player 11.3, using the class name
`era2019.containers.ContainerBatchArt`.

Run `assemble_batch_art.py baseline.swf ContainerBatchArt.swc with-helper.swf`
with Python to insert the compiled helper. Use FFDec `-replace` on
`with-helper.swf` with the patched dialog source, writing to `edited.swf`.
Then run the assembler with the same baseline and helper, the final output
path, and `--edited edited.swf`. The final assembly takes the dialog tag from
the edited SWF and retains the other baseline tags.
