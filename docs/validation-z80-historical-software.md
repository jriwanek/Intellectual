# Z80 Historical Validation: ZEXDOC and ZEXALL

Work item: `CPU-Z80-004`.

## What is covered

`cpu_tests/ZEXALL/` holds Frank D. Cringle's Z80 instruction exercisers as released
with YAZE-AG 2.51.3 (GNU GPL v2): `zexdoc.com`, which checks only the documented
flag bits, and `zexall.com`, which also checks the undocumented X and Y bits. The
binaries are kept with their sources, README and license as distributed (byte-identical;
only the distribution's `.gitattributes` is left out, so git does not normalise their line endings). Each
exerciser runs 67 groups; a group executes one instruction family over many register
and flag combinations and compares a CRC of the results with the CRC it carries.

## What is implemented

- `emulator/testing/historical_z80.py` runs a COM image on `Z80CPMMachine` through
  the shared runner described in
  [validation-historical-run-tooling.md](validation-historical-run-tooling.md), with a
  manifest of the two programs. For the Z80 `result.cycles` is a real T-state count,
  because `Z80.step()` returns the instruction's T-states; the MCS-80 table-based
  `count_t_states` option is rejected with an explanatory error.
- `scripts/run_com.py --cpu z80` runs a program with progress, checkpoint/resume and a
  time limit. `scripts/exerciser_subset.py` lists the 67 groups of either exerciser and
  builds an image that runs only chosen ones.
- Tests (`tests/test_historical_z80_software.py`): the harness on the Z80 (output,
  121 T-states for a small program, limit, checkpoint/resume, CLI), both exercisers
  starting correctly, and five of the cheapest real groups (`ld <bc,de>,(nnnn)`,
  `ld hl,(nnnn)`, `ld a,(nnnn) / ld (nnnn),a`, `ld (<ix,iy>+1),a`, `ld (<bc,de>),a`) run
  to completion on both exercisers in about five seconds, in the normal CI job. Breaking
  `LD (nn),A` makes them fail. Setting `INTELLECTUAL_Z80_TEST_DIR` enables a manual
  test that runs the complete exercisers.
- `tests/cpu/test_z80_daa.py` checks `DAA` against the published algorithm for all 65,536
  accumulator and flag combinations (see the finding below).

## Recorded results

These show agreement with the CRCs the exercisers carry; they are emulator evidence,
not a hardware run.

| Exerciser | Groups run | Result |
| --- | --- | --- |
| `zexdoc.com` | 35 of 67 | all `OK`, none failed |
| `zexall.com` | 7 of 67 | all `OK` (`<daa,cpl,scf,ccf>` after the `DAA` fix below) |

The ZEXDOC groups that passed are `<adc,sbc> hl,<bc,de,hl,sp>` and
`add hl,<bc,de,hl,sp>` plus 33 cheap groups: the 16-bit `inc/dec` forms, every
`ld` family (including the IX/IY indexed forms and `ld a,(nnnn)` / `ld (nnnn),a`),
`ldi<r>`/`ldd<r>` and the 16-bit loads. The cheap groups took 31.9 million instructions
in total; `add hl,…` took 139.2 million.

The two ZEXALL groups beyond the quick ones are `shf/rot (<ix,iy>+1)` and
`<daa,cpl,scf,ccf>`; the latter took 136,056,617 instructions.

The core runs the exercisers at roughly 230,000 instructions per second. A group costs
between about 2,000 and 7,000 instructions per iteration, and the 66 groups whose
iteration counts could be read from the source add up to about 1.66 million iterations,
so a complete run of either exerciser is very roughly 5 to 15 hours (an estimate, not a
measurement). Running selected groups is the practical route.

## Finding: `DAA` after a subtraction

ZEXALL's `<daa,cpl,scf,ccf>` group first reported
`ERROR **** crc expected:6d2dd213 found:9655d023`. An exhaustive comparison with the
published `DAA` algorithm showed that the core corrected a subtraction (N set) using only
the H and C flags: 11,328 of the 65,536 accumulator and flag combinations differed (for
example A=0Ah with N set stayed 0Ah instead of becoming 04h). The correction (06h for a low
digit above 9 or H, 60h for a value above 99h or C) is chosen the same way for additions and
subtractions, and for N set H becomes "H and low digit below 6". After the fix the group
reports `OK` against the same CRC and `tests/cpu/test_z80_daa.py` covers all 65,536 inputs.
`CPL`, `SCF` and `CCF` were already correct. The 8080 has no N flag, so its `DAA` was not
affected by this.

## Not yet run

- The other 32 ZEXDOC groups, including `<daa,cpl,scf,ccf>`, `cpd<r>`/`cpi<r>`, the
  `rld/rrd`, shift/rotate and `set/res` families, `neg`, `bit` and the `inc/dec` 8-bit
  groups.
- Sixty of ZEXALL's 67 groups. Its extra checking of the undocumented X/Y flag bits makes it
  the likelier of the two to report differences; the one group that failed so far is the
  `DAA` finding above.
- There is no independent Z80 reference model of the kind described in
  [validation-8080-reference-model.md](validation-8080-reference-model.md).
