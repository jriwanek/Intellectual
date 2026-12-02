# Source/program workflow

The workbench now includes a small deterministic assembler and source editor for the Intel 4004, 4040, and 8008.

Features include labels and forward references, `ORG`, `DB`, `EQU`, hexadecimal/decimal constants, 4004/4040 instruction encoding, and 8008 instruction encoding. The source editor can assemble directly into the selected machine's program memory.

This is intentionally a workbench-oriented assembler subset, not a claim of compatibility with a historical vendor assembler. Unsupported syntax produces a source line number in the error.

## Program image export

The workbench tracks the start address and emitted byte count of the most
recently loaded binary or assembled source image. **Save Binary** writes only
that range, not the entire emulated address space. The output is a raw binary;
the load address is not embedded in the file.

**Save Punched Tape** writes captured physical punch output when the punch
buffer is non-empty. If no bytes have been punched, it exports the current
loaded/assembled program as a raw `.tap`/`.ptp` image. This fallback is also
available when the selected terminal profile has no paper-tape punch.
