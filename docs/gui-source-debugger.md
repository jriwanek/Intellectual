# Source/Debugger Integration

Phase 5-9 connects the assembler's source-line metadata to the common debugger workbench.

## Implemented

- The controller retains the latest `AssemblyResult` after a successful source assembly.
- Every emitted byte is mapped to its originating source line.
- The first emitted address for each source line is retained for source breakpoints.
- Source lines can be resolved to debugger addresses.
- Source-line breakpoints use the existing address breakpoint manager.
- The source editor follows the current PC when the PC belongs to assembled source.
- The debugger disassembly can navigate back to the corresponding source line.
- A selected source line can move the PC to its assembled address.
- Loading a raw binary clears stale source mappings.
- The workflow is CPU-independent and works with the 4004, 4040, and 8008 assembler/controller path.

## Scope

The source map is deliberately based on emitted bytes rather than attempting to infer source ownership from raw memory. Unassembled/comment-only lines therefore have no executable address. This prevents misleading source breakpoints.

The existing address breakpoint manager remains the execution authority; source breakpoints are simply a source-level front end to it.
