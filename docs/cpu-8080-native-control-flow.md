# 8080 native control-flow T-state execution

This increment extends the native per-T-state executor through the ordinary
control-flow families:

- JMP and conditional JMP
- CALL and conditional CALL
- RET and conditional RET
- RST 0 through RST 7

The control-flow instructions now perform their actual operand and stack bus
transactions at T3, while the architectural PC/SP changes are committed at
the appropriate instruction boundary.

## Conditional timing

The 8080 has distinct timing for conditional CALL and RET depending on whether
the condition is satisfied. Conditional JMP always performs the complete
three-byte fetch sequence, so its timing remains 10 states regardless of the
condition result.

The native session preserves those distinctions:

- conditional CALL: 11 states when not taken, 17 when taken
- conditional RET: 5 states when not taken, 11 when taken
- conditional JMP: 10 states

## Stack behavior

CALL and RST push the sequential return address with the 8080 high-byte/low-byte
stack ordering. RET reads the low byte first and the high byte second, then
increments SP by two.

The existing stack bus-cycle implementation is reused, so READY/TW handling
continues to apply to every stack machine cycle.

## Scope boundary

This increment does not yet implement interrupt-acknowledge timing, HLT bus
behavior, or the remaining I/O and miscellaneous instruction families in the
native T-state path. Those remain separate timing work items.
