# Intel 8080 RESET timing and state behavior

This step adds an explicit external RESET input to the MCS-80 bus and a three-T-state timed reset session.

## Hardware behavior modeled

Intel documents that RESET clears the program counter, disables interrupts,
clears the HLDA state, and does not clear the accumulator, flags, stack pointer,
or general registers. RESET must remain active for at least three clock cycles.
The emulator does not model the separate internal instruction-register bit
because that register is not part of the exposed architectural state.

The timed reset session emits RESET T1/T2/T3 and applies the control-state
transition without destroying working-register or flag contents.

## HOLD interaction

RESET clears HLDA but does not modify the external HOLD input. If HOLD remains
asserted after RESET is released, ordinary HOLD recognition can occur again on
the subsequent machine cycle.

## Scope

This models the documented digital RESET behavior and minimum assertion interval.
It does not attempt to model analog clock-generator/reset propagation delays.
