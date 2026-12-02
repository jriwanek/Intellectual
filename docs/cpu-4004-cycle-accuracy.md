# Intel 4004 Hardening and Cycle Accuracy

The 4004 timing model is now treated as an architectural timing boundary rather than merely an instruction-length estimate. A normal machine cycle contains eight clock periods: A1, A2, A3, M1, M2, X1, X2, and X3. Intel's timing documentation identifies these phases and shows the address, instruction, and execution/data-transfer roles across them. citeturn0search24turn0search3

A critical metadata correction is included in this phase: **FIN is a one-byte instruction but takes two complete machine cycles (16 clock periods)** because its second cycle performs the indirect ROM fetch. citeturn0search1

The 4004 CPU now advertises `cycle_accurate=True`, and instruction execution obtains timing from instruction metadata rather than deriving timing solely from encoded instruction length. The phase trace therefore represents the same eight-phase boundary used by the documented MCS-4 bus protocol.

Phase 6-1 does not claim analog waveform accuracy. The emulator models the architectural clock/phase timing and CPU-visible bus protocol; electrical rise/fall times and PMOS-level waveform behavior remain outside the emulator's timing contract.
