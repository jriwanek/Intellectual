# Intel 8085-specific conformance

## Purpose

Close the remaining 8085 validation gap that cannot be established by the
shared 8080/8085 CP/M software harness or by the already-completed bus timing
validation.

## Independent evidence

The Intel MCS-80/85 User's Manual documents SIM as controlling the RST 5.5,
6.5, and 7.5 masks, resetting the RST 7.5 latch, and loading the SOD latch.
It documents RIM as reporting the masks, pending interrupt inputs, IE, and SID.
Intel's AP-29 application note independently documents the SIM/RIM serial-I/O
bit layout and the four-state instruction timing.

The 8085 interrupt priority is TRAP, RST 7.5, RST 6.5, RST 5.5, then INTR;
RST 5.5 and RST 6.5 are level-sensitive, RST 7.5 is edge-sensitive and
latched, and TRAP is both edge- and level-sensitive. The documented vectors
are 0024h, 003Ch, 0034h, and 002Ch respectively.

## Implemented in this step

- SIM mask-set-enable behavior.
- SIM RST 7.5 latch clearing.
- SIM SOD latch enable/data behavior.
- RIM mask/pending/IE/SID reporting.
- RST 7.5 rising-edge latch behavior and re-arm requirement.
- TRAP edge/level behavior: acceptance clears the internal request and the
  input must return low before a new rising edge is recognized.
- RST 6.5 and RST 5.5 level-sensitive behavior.
- Interrupt priority regression coverage.
- Serialization coverage for the 8085-specific interrupt state.

## Remaining 8085-specific validation

- Independent hardware/emulator comparison of INTR/INTA behavior against
  historical hardware traces.
- Independent validation of READY/WAIT and HOLD/HLDA interaction with each
  interrupt source.
- Additional timing comparison for SIM/RIM and interrupt acceptance boundaries.
- User-run historical 8080/8085 software remains a separate outstanding task.

## Status

Automated source-level conformance tests are implemented. This does **not**
claim physical-hardware validation.
