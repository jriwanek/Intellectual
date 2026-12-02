# Intel 8080 RESET during timed execution

## Scope

This step closes the remaining reset/arbitration edge case in the native
8080 T-state executor: external RESET asserted while a timed instruction is
already in progress.

## Behavior

When RESET becomes active between T-state calls, the current timed instruction
is abandoned. Architectural control state is reset and the session emits the
three-state RESET sequence instead of completing or replaying the interrupted
instruction.

The working registers, accumulator, flags, and stack pointer remain intact,
while PC, HALT, INTE, pending interrupt state, interrupt opcode, and HLDA are
cleared. This follows the documented 8080 RESET behavior. RESET is specified
to remain active for at least three clock cycles. citeturn0search12turn0search5

A bus transaction that already reached T3 is not undone. RESET therefore does
not attempt to roll back an external memory or I/O side effect that the CPU
has already performed.

## Validation

Regression tests cover RESET during an instruction fetch and RESET after a
completed memory write, verifying that the write is not replayed and that the
instruction does not subsequently commit its architectural result.
