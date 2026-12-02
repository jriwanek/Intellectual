# Intel 8085 timing foundation

This step begins the 8085 timing model separately from the completed 8080
cycle model.

## Implemented

- Dedicated `Intel8085MachineCycle` and `Intel8085TimingEvent` types.
- Explicit 8085 `IO/M`, `S1`, and `S0` status outputs.
- ALE asserted during T1 bus cycles.
- RD/WR modeled independently of the 8080 DBIN/WRITE vocabulary.
- INTA exposed as a distinct interrupt-acknowledge signal.
- The existing 8080 native architectural execution path is reused where the
  instruction bus sequence is electrically compatible, but events are
  translated into the 8085 bus view.
- SIM and RIM receive native four-state timing sessions.
- RESET has an explicit three-state timing session.

## Deliberate scope boundary

This is the timing foundation, not the final 8085 timing-conformance pass.
8085-specific differences that require dedicated treatment remain separate:
conditional instruction cycle optimization, interrupt-source-specific
acknowledge sequences, READY/WAIT insertion, HOLD/HLDA timing, and complete
ALE/address-latch behavior across every machine-cycle class.

Intel's 8080/8085 programming manual documents state timing separately and
notes that 8085 conditional control-flow timing differs because the processor
fetches the third instruction byte only when the condition is satisfied.
