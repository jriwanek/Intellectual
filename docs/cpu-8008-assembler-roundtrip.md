# CPU-8008-001 — Assembler/disassembler round-trip conformance

## Implemented

The Intel 8008 assembler accepts the instruction spellings emitted by the
table-driven disassembler for the supported opcode set:

- `RST 0` through `RST 7`
- `INP 0` through `INP 7`
- `OUT 8` through `OUT 31`
- register-specific `INC B`/`DEC B` through `INC L`/`DEC L`
- the existing immediate and conditional-control operands

The 8008 has multiple opcode encodings for several operations. To retain the
exact byte sequence, the disassembler emits a zero-based variant operand for
non-canonical aliases: `HLT 1` / `HLT 2`, `RET 1` through `RET 7`, and
`JMP variant,target` / `CAL variant,target` for variants 1 through 7. The
canonical encodings retain the shorter `HLT`, `RET`, `JMP target`, and
`CAL target` spellings. The assembler accepts both canonical and explicit
variant forms.

The six reserved opcode values remain reserved and are not made assemblable
by this change.

## Validation

A regression test disassembles each opcode value, assembles the emitted text,
and compares the resulting bytes with the original instruction bytes. All 250
supported opcode values pass. The six reserved values are excluded. This is a
software round-trip test, not a claim of physical-hardware validation.

## Deliberately deferred

No new 8008 instruction behavior, timing behavior, or reserved-opcode behavior
is introduced. This change is limited to assembler syntax and lossless
representation of the existing instruction table's aliases.
