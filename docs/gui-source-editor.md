# Source Editor Experience

Phase 5-11 upgrades the assembly editor from a plain text control into a debugger-aware source editor.

## Features

- Line-number gutter with dynamic width.
- Breakpoint markers in the gutter.
- Current source-line marker following the program counter.
- Assembly-error marker on the reported source line.
- Error text retained in the source status area.
- Gutter click toggles a source-line breakpoint when that line emitted code.
- Symbol navigation selector for assembled labels.
- Symbol addresses are displayed using the active CPU address width.
- Existing source-line/address mapping and mixed source/disassembly view are retained.

The editor remains a GUI-only component. Assembly, CPU execution, debugger state, and machine buses remain independent of PyQt6.
