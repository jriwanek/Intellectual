# Intel 8085 final timing and bus conformance

Phase 10-37 closes the planned 8085 cycle/bus timing sequence.

## Final audit

The timing model now has regression coverage for:

- all documented 8085 opcodes and their base T-state counts;
- both paths of every conditional JMP, CALL, and RET family;
- the 8085-specific six-state opcode-fetch cases;
- ALE and multiplexed AD0-AD7 address/data phase invariants;
- A8-A15 logical address visibility;
- RD/WR mutual exclusion and valid T-state boundaries;
- READY/TW behavior without replaying T1 or the completed transaction;
- HOLD/HLDA release and resume behavior;
- interrupt acknowledge, including vectored interrupts and INTR-supplied RST/CALL entry;
- RESET timing and interrupt-state clearing;
- HALT behavior and the documented HALT bus status.

The ten opcodes which Intel's 8085 opcode tables leave undefined are deliberately
excluded from the exhaustive *documented instruction* timing audit. They remain
available only where the shared 8080-compatible functional core already models
them; this pass does not assign undocumented 8085 timing semantics to them.

## Model boundary

The implementation models the CPU-visible digital bus protocol: T-states,
status outputs, ALE, RD, WR, INTA, READY/TW, HOLD/HLDA, and the multiplexed
address/data bus. It does not attempt to reproduce analog propagation delays,
clock-driver waveforms, or electrical high-impedance settling times.

## Result

The planned 8085 timing/bus implementation is considered complete after this
pass. Further changes should be driven by a newly discovered hardware/reference
discrepancy rather than by additional roadmap subdivision.
