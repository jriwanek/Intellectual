# Integrated CPU/peripheral timing and compatibility validation

## Scope

This checkpoint validates the timing boundary between the Intel 8080/8085
CPU timing sessions and the peripherals already integrated through the generic
MCS-80/85 machine compositions:

- Intel 8250 UART
- Intel 8251/8251A USART
- Intel 8253 PIT
- 8080 external interrupt request handling
- 8085 INTR interrupt handling
- shared machine-clock advancement at one CPU T-state per peripheral tick
- simultaneous advancement of multiple attached peripherals
- peripheral progress preservation across machine state save/load

The tests intentionally use the CPU's stateful `begin_timed_instruction()`
interface rather than the ordinary instruction-level `Machine.step()` API.
This keeps the validation focused on the cycle-accurate CPU/peripheral boundary
without changing the established instruction-level machine API.

## Timing boundary

The integration harness advances every attached device once for every emitted
CPU T-state and advances the machine clock by the same amount. I/O transactions
are performed by the real `MCS80Bus`, so peripheral register accesses occur at
the CPU timing session's actual bus phases.

The validation covers both normal instruction timing and interrupt acknowledge
sequences. 8080 interrupt entry is validated at its documented 11-T-state RST
path; 8085 external INTR/RST entry is validated at its 12-T-state path.

## Results

The dedicated Phase 10-53 module contains **13 passing tests**.

The full project suite passes with:

```text
979 passed, 1 skipped
```

## Result

**Phase 10-53: PASS**

This completes the `Integrated CPU/peripheral timing and compatibility
validation` item in the Phase 10 Validation section.
