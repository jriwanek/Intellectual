# Source/Disassembly Experience

Phase 5-10 improves the development workbench without coupling the emulator core to Qt.

## Features

- Symbolic labels in 8008 disassembly.
- Symbolic labels in 4004/4040 control-flow disassembly.
- Lightweight assembly syntax highlighting in the source editor.
- Mixed source/disassembly view.
- Current instruction visibility in the mixed view.
- Source line/address mapping remains the authoritative bridge between source and machine state.
- Raw binary loading clears source/symbol mappings as before.

## Debugger behavior

The existing address breakpoint manager remains CPU-independent. Source breakpoints resolve through the controller's source-address map, so execution still stops on machine addresses rather than GUI text positions.

## Validation

- Targeted debugger/controller/assembler/8008 tests: 128 passed.
- Full non-exhaustive test suite: **199 passed**.
- Legacy `test_4004_exhaustive.py` remains excluded from the quick packaging gate because it is intentionally long-running.
