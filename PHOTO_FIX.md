# Native photo write correction

The phone-camera screenshot pipeline formats its memory destination as
`memory:$0x4000,514560,0:`. The original memory-device parser stops at `x`
and stores a null destination. The second JPEG pass consequently fails with
`Output file write error --- out of disk space?`, followed by fatal exit
cleanup. Available disk space does not fix this in-memory write.

`fix_photo_memory.py` makes the parser accept optional `0x` and `0X`
prefixes while preserving raw hexadecimal and 64-bit pointers. It also
corrects the separate screenshot resize branch to use the replacement
buffer and measured capacity after allocation. The active custom loader's
Wasm fetch receives `photo=memory-pointer-v1` to distinguish cached code.

Game binaries remain external. The patcher accepts only SHA-256-verified
variants of build `8b0b5899ed`: the original, the native JPEG diagnostic
variant, the earlier resize correction, and the installed combined correction.
The corrected original (without diagnostic logging) is also recognized on
repeat application.
It retains function/table indices and reconstructs the code-section length.
The parser insertion shifts subsequent file offsets by 31 bytes.

With Python 3 and a Node version supporting memory64 installed, stop the game
and run from the repository root:

```sh
python3 fix_photo_memory.py "/path/to/GrandV-assets/mirror/playgta5.com/b/8b0b5899ed"
python3 fix_photo_memory.py "/path/to/GrandV-assets/mirror/playgta5.com/b/8b0b5899ed" --apply
```

The first command validates without writing. The second retains adjacent
`.before-photo-fix` backups and atomically replaces each changed file after
validating the full binary and loader syntax. Repeated application is
idempotent. Unknown binaries and unsupported loaders are rejected before
installation. Restart the game to instantiate the corrected module.

## Verification

Run the installer checks using your external, unmodified build:

```sh
GTA_PHOTO_ORIGINAL_WASM="/path/to/original/game.movie.wasm" python3 -m unittest -v test_photo_fix
```

These checks cover the active fetch URL, version rejection, read-only
validation, installation, original backups, repeat application, and rejection
of an unsupported loader before binary writes. Packaging checks additionally
confirm that all supported input variants produce valid binaries whose
corrected parser and screenshot bodies match the installed native tests.
The corrected original's SHA-256 is
`d619757f1c92dfbbf87f5b40a73ef69fc1c92dbeb177154b63bc3587af9efe68`.

The captured native stack identifies the second encoder call in screenshot
function 43759, at `0x19eb6d9`, through JPEG `empty_output_buffer` and
`error_exit`. An isolated memory64 harness executing the actual formatter,
parser, stream methods, native JPEG compressor, and screenshot routine
reproduces the original failure even with sufficient capacity.

Repeated corrected Node runs pass 26 identical JPEG writes, 40 complete
screenshot captures alternating normal and resized buffers, and 63 cases
across seven dimensions, three qualities, and three pixel patterns per round.
Checks cover measured/written sizes, byte equality, photo headers, guard
bytes, untouched freed memory, and stream closure.

Chrome reproduces the original failure and passes three corrected rounds:
78 repeated JPEG writes, 120 complete captures, and 189 additional cases.
Its image decoder accepts the output in each round. Chrome also compiles
the entire served 63,192,900-byte diagnostic/corrected binary after verifying
SHA-256 `baf73b4214e32cc3dd221d732ed053f6a7786fe99ccee74423c39da704c072f2`.
macOS independently decodes the native JPEG.

Mount resolution and allocation use bounded fixtures; uncalled functions
are typed stubs. These results verify the native photo path, not full
mission completion. No game assets, logs, saves, settings, or personal
filesystem paths are included in this change.
