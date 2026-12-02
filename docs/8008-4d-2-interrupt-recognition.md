# Intel 8008 Phase 4d-2 — Interrupt Recognition Boundary

## Scope

Phase 4d-2 tightens the functional interrupt model around the documented
8008 instruction-fetch recognition boundary. It does not attempt to model the
analog synchronization circuitry or individual clock-phase propagation.

## Behavior

- An asserted interrupt is eligible for recognition at the next instruction
  fetch boundary.
- Releasing the interrupt line before that boundary cancels the pending
  request; it is not latched indefinitely by the CPU model.
- An interrupt cannot retroactively replace an instruction that has already
  completed.
- An accepted interrupt clears the modeled request/line state before the next
  PCI cycle.
- The accepted interrupt produces `T1I`, not `T1`, in the cycle trace.
- During `T1I`, the interrupted PC is retained rather than incremented.
- Restart/call interrupt handling saves that interrupted PC as the return
  address.
- STOPPED/HALT release remains an interrupt-driven transition; READY does not
  release STOPPED.

## Hardware basis

Intel documents that an interrupt request is recognized at the next PCI
instruction-fetch cycle when the interrupt input is asserted, with `T1I`
replacing `T1`. The lower and upper portions of the current PC are presented,
but the PC is not advanced during `T1I`. Intel also documents that the
interrupt should be returned low before the beginning of the next PCI cycle.

The emulator models those externally observable rules while leaving detailed
synchronizer propagation and electrical setup/hold timing outside the scope of
this software phase.

## Regression

Dedicated Phase 4d-2 tests cover:

- release before the recognition boundary;
- recognition only at an instruction boundary;
- `T1I` generation;
- interrupted-PC preservation;
- acknowledgement clearing the interrupt line.

Combined CPU and framework regression: **122 tests passed**.
