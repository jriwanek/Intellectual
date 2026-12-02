# 8080 historical software validation harness

The project now has a reusable CP/M COM execution harness for historical Intel
8080 CPU validation programs.

## Historical programs

The validation manifest covers binaries sourced from
[Altair Clone CPU Tests](https://altairclone.com/downloads/cpu_tests/):

- Microcosm Associates (Kelly Smith) `TST8080.COM` (1980)
- Ian Bartholomew and Frank Cringle `8080PRE.COM` preliminary tests
- Supersoft Associates `CPUTEST.COM` Diagnostics II v1.2 (1981)
- Ian Bartholomew and Frank Cringle `8080EXM.COM` 8080 instruction exerciser

By default, `tests/test_historical_8080_software.py` reads from `cpu_tests/`
in the repository root (or from `INTELLECTUAL_8080_TEST_DIR` if set).

## Execution environment

`emulator.testing.historical_8080` supplies a minimal CP/M-compatible wrapper:

- COM images load at 0100h.
- Execution begins at 0100h.
- BDOS entry is intercepted at 0005h.
- BDOS functions 0, 2, and 9 are supported.
- Function 2 captures the character in E.
- Function 9 captures the `$`-terminated string addressed by DE.
- Function 0 returns through the caller's stack frame.
- Reaching 0000h is treated as the CP/M warm-boot/test termination path.

This environment is deliberately a test harness, not part of the production
8080 machine model. CP/M is software surrounding the CPU, not an 8080
peripheral.

## Reference results

The known reference corpus reports these results for the 8080-compatible
implementation family used as an independent comparison source:

| Program | Expected result | Reference instructions | Reference cycles |
|---|---|---:|---:|
| TST8080.COM | CPU IS OPERATIONAL | 651 | 4924 |
| 8080PRE.COM | Preliminary tests complete | 1061 | 7817 |
| CPUTEST.COM | CPU TESTS OK | — | 255653383 |
| 8080EXM.COM | All exerciser groups pass | — | — |

The binaries are loaded from `cpu_tests/` by default or through `INTELLECTUAL_8080_TEST_DIR`.
The automated test then checks the historical output, termination, and BDOS
coverage. The repository itself does not require those third-party binaries
for its normal test suite.

## Evidence

The four-program corpus and the reported Microcosm/Supersoft/exerciser results
are independently documented by multiple 8080 emulator projects. In
particular, the `superzazu/8080` project reports successful execution of all
four programs and gives the 651/4924 and 1061/7817 reference counts. The
PCjs project independently reports passing the 8080 Exerciser.

This validation is intentionally kept separate from instruction-level unit
and timing tests: passing a historical program exercises instruction semantics,
stack/control flow, flags, memory access, I/O conventions, and the surrounding
CP/M execution assumptions as one integrated workload.
