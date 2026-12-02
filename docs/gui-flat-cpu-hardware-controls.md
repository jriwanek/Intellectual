# GUI-001 — Flat-CPU Hardware Controls and Bus Traces

## Implemented

The Hardware tab exposes READY, configured WAIT states, and an interrupt
opcode/vector byte for the Intel 8080, Intel 8085, and Zilog Z80 in addition to
the existing Intel 8008 controls.

- 8080/8085 READY and WAIT configuration is routed through the shared
  `MCS80Bus`.
- Z80 WAIT configuration is routed through `Z80.set_wait_states()`. The
  hardware control is labeled as the active-low WAIT input for the Z80, not
  as an Intel-style READY pin. An asserted WAIT adds deterministic sampled
  waits on externally visible bus cycles.
- The interrupt byte is supplied to 8080 INTR, 8085 INTR, or Z80 maskable INT
  acknowledge. For the Z80 it is the first byte supplied during interrupt
  acknowledge (the IM 0 opcode / IM 2 vector byte, according to the active
  interrupt mode).
- The Z80 maskable INT request can be asserted from the Hardware tab; the
  controller also exposes a clear operation for tests and programmatic use.
- 8080, 8085 and Z80 bus traces show T-state, machine-cycle type, address,
  data, control signals, READY, WAIT and interrupt acknowledge. The existing
  8008 trace format remains unchanged.

## Trace boundary and limitations

The 8080 trace uses its existing timing bridge; the 8085 trace uses its
stateful timing session; the Z80 trace uses its existing M-cycle and T-state
trace. The 8080/8085 trace advances their existing timed-instruction sessions and
samples READY/WAIT at T2/TW boundaries. Configured WAIT counts are inserted
through those sessions; READY-low is bounded to one additional wait per
external bus cycle so a single GUI trace operation cannot hang indefinitely.
The ordinary functional `Machine.step()` run path is not a persistent,
externally clocked READY-stall session. Likewise, the generic Z80 machine
remains a workbench composition rather than a board-specific Z80 machine.

The 8085's additional TRAP/RST interrupt pins and the Z80 NMI input are not
exposed as GUI controls in this work item. No analog setup/hold or electrical
bus contention behavior is implied.

## Validation

Controller regression tests cover all three flat CPUs, hardware-control state,
non-empty per-T-state traces with WAIT entries, interrupt opcode routing, and
Z80 maskable interrupt request/clear behavior. The optional Qt table test is
skipped when PyQt6 is unavailable. These are emulator
and GUI tests, not physical-hardware validation.
