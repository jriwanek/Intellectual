# 8085 historical software validation harness

The 8085 now has a reusable CP/M COM execution harness and a historical
validation manifest. The harness deliberately reuses the CP/M execution model
rather than introducing CP/M into the production 8085 machine model.

## Historical corpus

The initial corpus is the historically documented 8080/8085 CPU validation set
sourced from [Altair Clone CPU Tests](https://altairclone.com/downloads/cpu_tests/):

- Microcosm Associates (Kelly Smith) `TST8080.COM` (1980)
- Supersoft Associates `CPUTEST.COM` Diagnostics II v1.2 (1981)
- Ian Bartholomew and Frank Cringle `8080EXM.COM` 8080/8085 CPU Exerciser

By default, `tests/test_historical_8085_software.py` reads from `cpu_tests/`
in the repository root (or from `INTELLECTUAL_8085_TEST_DIR` if set).

`8080PRE.COM` remains part of the 8080-specific manifest because it is useful
for the 8080 validation pass, but it is not required by the initial 8085
manifest.

## Execution environment

`emulator.testing.historical_8085` supplies:

- COM loading at `0100h`.
- Execution starting at `0100h`.
- CP/M BDOS interception at `0005h`.
- BDOS functions 0, 2, and 9.
- Console capture for functions 2 and 9.
- Stack-based return from intercepted BDOS calls.
- `0000h` termination/warm-boot handling.

This is a test harness only. It does not add CP/M services to the 8085
machine implementation. The runner is shared with the 8080 harness; see
[validation-historical-run-tooling.md](validation-historical-run-tooling.md).

## 8085-specific validation boundary

The shared 8080/8085 corpus exercises the common instruction architecture and
CP/M execution environment. It does **not**, by itself, prove all 8085-only
behavior.

The dedicated 8085 validation work must additionally cover:

- SIM and RIM.
- SID/SOD behavior.
- INTR and the five 8085 interrupt inputs.
- INTA interrupt-acknowledge behavior.
- 8085-specific interrupt masking/priority behavior.
- 8085 timing differences already represented by the native timing model.

Those items are to be validated with targeted tests and, where historically
appropriate, real 8085 software or hardware traces.

## User-executed historical media

The project deliberately does **not** claim that the external historical
binaries have passed merely because the harness exists.

The user must eventually supply and execute the historical test media through
`INTELLECTUAL_8085_TEST_DIR`, then record the actual results. This is a
manual/external validation step and must remain visible in the TODO list until
those executions have actually been performed.

## Known 8085 difference from the shared corpus

`TST8080.COM` and `8080PRE.COM` pass on the 8085 core. `CPUTEST.COM` is derived
from 8080 behavior. The 8080 sets the `ANA`/`ANI` auxiliary carry to the logical
OR of bit 3 of the operands, while the 8085 always sets AC for AND, and the 8085
core implements the 8085 behavior. In a lockstep run against an independent 8080
interpreter, the 8085 core first diverges at an `ANA A` with A=00h (instruction
33,814,325 of `CPUTEST.COM`). `CPUTEST.COM` has not been run to completion on the
8085 core, so whether anything else differs is unknown. The 8085 behavior has not
been confirmed against real 8085 hardware or traces.
