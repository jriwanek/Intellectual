# Intel 8085 functional core

Phase 10-31 establishes the first Intel 8085 implementation. The 8085 reuses the
8080 architectural data path and instruction implementation where the two CPUs
are compatible, while adding the 8085-only architectural state and instructions.

## Added

- `emulator/cpu/intel8085/` with the `Intel8085` CPU class.
- 8085 interrupt inputs and fixed priority:
  - TRAP
  - RST 7.5
  - RST 6.5
  - RST 5.5
  - INTR
- RST 7.5 edge-latched pending state.
- RST 5.5 and RST 6.5 level-sensitive requests.
- SIM interrupt-mask, RST 7.5 reset, and SOD functions.
- RIM interrupt-mask, pending-state, IE, and SID reporting.
- SID/SOD architectural state and serialization.
- 8085-specific register/debugger metadata.
- RESET clearing of 8085 interrupt masks, pending state, and serial output state.

## Deliberately deferred

The 8085 cycle-accurate timing/bus model is not implemented here. ALE, IO/M,
S1/S0 status, READY/WAIT, HOLD/HLDA, interrupt-acknowledge timing, and the
8085-specific machine-cycle timing model belong to the subsequent timing work.

## Reference behavior

Intel's MCS-80/MCS-85 documentation identifies TRAP, RST 7.5, RST 6.5,
RST 5.5, and INTR in that priority order. RST 7.5 is edge-latched, while
RST 5.5 and RST 6.5 are level-sensitive. SIM programs the three masks, can
clear the RST 7.5 latch, and can drive SOD; RIM reports masks, pending state,
IE, and SID.
