# 8085 interrupt acknowledge and RESET timing

This pass completes the native 8085 interrupt-entry timing model.

## Interrupt acknowledge

The timed 8085 model now represents the interrupt-acknowledge machine cycle with
IO/M=1, S1=1, S0=1 and INTA active during T2/T3. The normal RST hardware
interrupts use a six-state acknowledge cycle followed by two three-state stack
write cycles. TRAP uses vector 0024h; RST 5.5, 6.5 and 7.5 use 002Ch, 0034h,
and 003Ch respectively.

INTR accepts a supplied RST opcode through the same six-state acknowledge cycle.
A supplied CALL uses three acknowledge cycles (6+3+3 states), followed by the
two three-state stack writes. The optional `interrupt_call_address` provides the
external CALL address without fabricating a memory transaction.

The interrupted PC is pushed unchanged; it is not incremented by interrupt
acknowledge. Acceptance disables maskable interrupts and clears HALT.

## RESET

The existing three-state RESET session remains separate from ordinary bus
transactions. RESET clears the 8085 interrupt state and HLDA state while the
working register/flag state is preserved by the inherited 8080 reset behavior.

## Scope

HOLD/HLDA remains a separate bus-ownership mechanism from interrupt
acknowledge. The final timing audit will verify their cross-interaction.
