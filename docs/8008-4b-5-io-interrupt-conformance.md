# Intel 8008 Phase 4b-5 — I/O and Interrupt Conformance

## Scope

This checkpoint covers functional I/O and interrupt behavior in the Intel 8008 core:

- All eight input ports (`INP 0` through `INP 7`)
- All twenty-four output ports (`OUT 8` through `OUT 31`)
- Accumulator data transfer through I/O
- Preservation of flags by I/O operations
- 32-port bus masking behavior
- Interrupt request acceptance
- Restart-vector interrupt entry
- Call-based interrupt entry
- Saving the interrupted PC
- Interrupt wake-up from `HLT`
- Single-consumption of an interrupt request
- Return from a restart-based interrupt handler
- Callable interrupt-opcode sources

The 8008 documentation describes eight input devices and twenty-four output devices. `INP` takes 8 states and `OUT` takes 6 states. Interrupt recognition occurs during the instruction-fetch cycle; T1I replaces T1 and the program counter is not advanced while the interrupt instruction is supplied. citeturn0search0turn0search12

## Implementation correction

The interrupt path previously delegated directly to normal instruction execution. That is sufficient for a simple restart instruction but is not correct for an interrupt-supplied `CAL`: the interrupted PC must be the saved return address even though the injected call obtains its target address from the current PC location.

The interrupt path now explicitly handles injected `CAL` instructions. It saves the pre-interrupt PC, obtains the two-byte target from that address, and transfers control without treating the target bytes as a normal instruction fetch. Restart instructions likewise retain the interrupted PC as the saved return address.

This matches the documented interrupt model, where the interrupted PC is held and the system supplies a restart or call instruction to enter the interrupt service routine. citeturn0search14turn0search13

## Test coverage

The dedicated 8008 test module now contains **46 passing tests**.

The Phase 4b-5 additions verify:

1. Every input port 0–7.
2. Every output port 8–31.
3. Correct 8-state `INP` timing.
4. Correct 6-state `OUT` timing.
5. I/O operations leave flags unchanged.
6. Bus port addressing is masked to 5 bits.
7. All eight restart vectors can be supplied as interrupt instructions.
8. The interrupted PC is saved for restart-based interrupt entry.
9. A supplied `CAL` transfers to its target while saving the interrupted PC.
10. Interrupt requests release the CPU from `HLT`.
11. An accepted interrupt clears the pending request and is consumed once.
12. A restart-based interrupt handler can return to the interrupted PC.
13. The bus may provide the interrupt opcode through a callable source.

## Result

**Phase 4b-5: PASS**

Command used:

```text
PYTHONPATH=. pytest -q tests/cpu/test_8008.py
```

Result:

```text
46 passed in 6.03s
```

Phase 4c remains responsible for externally visible bus-cycle timing, T1/T2/T3/T4/T5 state sequencing, and READY/WAIT behavior. The interrupt behavior here is functional instruction-level behavior, not yet a cycle-accurate electrical/bus model.
