# GUI paper-tape hex/ASCII inspector

## Scope

Add the remaining Phase 5 GUI follow-up for inspecting a loaded paper-tape
reader image without modifying its bytes.

## Implemented

- Non-editable reader-tape table in the Serial Console tab.
- 16-byte rows.
- Hexadecimal byte offset.
- Hexadecimal byte display.
- Printable ASCII display with non-printable frames rendered as `.`.
- Automatic refresh with the paper-tape state.
- GUI regression coverage that runs when PyQt6 is installed and otherwise
  remains skipped with the rest of the optional GUI suite.
