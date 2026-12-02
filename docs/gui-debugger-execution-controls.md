# Debugger Breakpoint Synchronization and Execution Controls

Implemented a shared debugger execution layer for Intel 4004, 4040, and 8008.

## Features

- `Run-to-Cursor` execution through the controller.
- Address breakpoints remain the single source of truth for source and disassembly views.
- Conditional breakpoint expressions may reference architectural register names.
- Breakpoint hit counts are retained.
- Conditional breakpoint evaluation is isolated from Python builtins.
- Existing source-line and disassembly breakpoint mappings remain compatible.

## Validation

Targeted debugger, controller, assembler, and CPU regression suite: **164 passed**.

The legacy long-running 4004 exhaustive test remains outside the quick GUI packaging gate.
