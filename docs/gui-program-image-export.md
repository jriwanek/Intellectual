# GUI-002 — Program Binary and Paper-Tape Export

## Implemented

The controller tracks the origin and emitted size of the active program image
when a binary is loaded or source is assembled. `save_binary()` writes exactly
that contiguous byte range, so unrelated memory contents are not included.

`save_punched_tape()` preserves the physical punch workflow: captured punch
bytes take precedence. When the punch buffer is empty, it writes the active
loaded/assembled program through `PaperTapeImage` as a raw tape image. The GUI
allows this fallback even when the selected terminal profile has no punch.

The File menu and main workbench controls expose **Save Binary** alongside
**Load Binary**. The save action remains disabled until a binary or assembled
program image exists.

## Validation

Controller tests cover binary round-trip export at a nonzero load address,
assembled-source export, program-to-tape fallback, and preservation of actual
punch-buffer precedence. The full test suite is run for the patch.

## Deliberately deferred

Raw binary files do not contain load-address metadata; users select the load
address when loading them. Program-image length is tracked for the active
session and is not added to the project-file format by this change.
