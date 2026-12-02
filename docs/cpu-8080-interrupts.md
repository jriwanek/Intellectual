# Intel 8080 functional interrupt acceptance

This step adds instruction-level interrupt acceptance to the functional Intel
8080 core. It does not model the electrical interrupt-acknowledge bus cycle or
T-state timing.

## Implemented

- Pending interrupt requests remain pending while interrupts are disabled.
- An accepted interrupt does not fetch an opcode from the normal program
  stream; it executes the opcode supplied by the interrupt request.
- Acceptance clears the pending request and disables further interrupts until
  software re-enables them.
- A pending interrupt can release the processor from `HLT` when it is accepted.
- Restart-vector entry saves the current PC on the stack.
- A supplied `CALL` uses the normal 8080 call semantics and obtains its target
  operand from the current PC location.
- `EI` has the 8080 one-instruction enable delay.
- `DI` cancels a pending delayed enable.
- Interrupt-enable delay state is included in save/load state.

## Bus/platform naming correction

The standalone bus boundary is part of the **MCS-80 platform**, not a device
named after the 8080 CPU. It is therefore implemented as:

```text
emulator/devices/mcs80.py
MCS80Bus
```

The Intel 8080 CPU remains under:

```text
emulator/cpu/intel8080/
```

No `mcs8080.py` module is retained.

## Validation completed

The 8080 functional core now has focused coverage for all MOV encodings, all
INR/DCR encodings, all register and immediate ALU families, all conditional
jump/call/return conditions, all eight RST vectors, nested call/return stack
ordering, EI-delay state serialization, and DI cancellation. In addition, the
ALU and INR/DCR flag rules are checked exhaustively across all 8-bit operand
values.

The dedicated 8080 test module contains 154 passing tests.

## Explicitly deferred

- Cycle-accurate interrupt acknowledge and T-state sequencing.
- READY/WAIT interaction during interrupt acceptance.
- Intel 8085 interrupt behavior.
