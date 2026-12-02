# Changelog

## Version 0.98.00 (in progress)

### Validation tooling and performance

- Added an independent 8080 reference model (`tests/cpu/reference_8080.py`) and
  differential tests that compare the 8080 and 8085 cores against it for every
  opcode, exhaustive ALU/`DAA`/`INR`/`DCR`/rotate flag sweeps and 40,000 instructions of
  random code. They found the `DAA` defect above.
- The 8080 and 8085 historical harnesses now share `emulator/testing/cpm_com.py`.
  A run that hits the instruction limit keeps its partial result (`CPMInstructionLimit.result`,
  or `raise_on_limit=False`), and runs can report progress, stream console output, count
  T-states and be checkpointed and resumed. `scripts/run_com.py` is the command-line front
  end, and `.github/workflows/historical-validation.yml` runs `TST8080`, `8080PRE` and
  `CPUTEST` weekly.
- `CPUTEST.COM` passes on the 8080 core, and its summed T-states reproduce the
  255,653,383-cycle reference total once the reference emulator's CP/M stub is added.
- Memory and I/O buses no longer build a transaction object for every access when nothing
  is observing, `Machine.step` no longer subscribes a timing observer per instruction, and
  `machine_timing` events are built only when subscribed. The 8080 core runs about 2.1
  times faster on `CPUTEST.COM` (more on bus-heavy code) with identical results.

### Exerciser support, the Z80 and the 8008 bus

- ZEXDOC and ZEXALL are in `cpu_tests/ZEXALL` and run on the Z80 core through the shared CP/M
  runner (`emulator/testing/historical_z80.py`, `scripts/run_com.py --cpu z80`). 35 ZEXDOC
  groups and 7 ZEXALL groups pass against their own CRCs; five cheap groups of each run in the
  normal test suite, and the rest of both exercisers is still to be run.
- Fixed the Z80 `DAA` after a subtraction (N set): the correction was taken from the H and C
  flags only, so invalid BCD digits were not corrected (A=0Ah stayed 0Ah instead of 04h) and H
  was formed incorrectly. Found by ZEXALL's `<daa,cpl,scf,ccf>` group, which now passes, and
  covered by an exhaustive test of all 65,536 accumulator and flag combinations.
- `scripts/exerciser_subset.py` lists the test groups of 8080EXM, ZEXDOC or ZEXALL and builds
  an image that runs only chosen ones. With it the `dad` and `daa` groups of 8080EXM were run:
  both pass, and `daa` fails with the old `DAA` behaviour restored.
- `scripts/run_com.py` now exits 1 when the program prints `ERROR` or `FAILED`; it previously
  reported success for a failing exerciser it did not recognise.
- The 8008 bus no longer builds a transaction per access when nothing is observing (about 1.9
  times faster on a small loop, with identical timing).

### Documentation: HTML reference notes converted to Markdown

- Converted the 15 standalone HTML notes in `docs/` (the 4702A, 8107A/8210, 8202/8203,
  8207, 8274, 8276, 8282/8283, 8291/8292, 8293, 8295, AM9518/Z8068, 8272 family, 8250
  UART family and Z80 conformance notes) to Markdown with the same names and removed the
  HTML originals. Table captions are kept as italic lines above their tables, the note
  boxes became block quotes, and the interactive table filter in the peripheral reference
  was dropped because Markdown has no equivalent.
- `intel_early_cpu_peripherals.md` already existed and is newer than its HTML edition, so
  it was kept as the source of truth. Only the passages that existed solely in the HTML
  (WPM timing/state boundary, the H10-116 4289 address correction, the 8206 multi-chip
  boundary, the 0.97.36 8207 PSEL/PSEN update and the classification definitions) were
  appended under "Notes carried over from the retired HTML edition".
- Updated the two stale `.html` references (this changelog and the UART link in the
  peripheral reference).

### 8080/8085 auxiliary-carry corrections

- Fixed the `DCR` auxiliary carry on the 8080 and 8085 cores (functional and
  native-timed paths): AC is now set when there is no borrow out of bit 3, as
  `CPUTEST.COM` expects, instead of when there is one. `INR` was already correct.
- Fixed the auxiliary carry of `SUB`/`SBB`/`CMP` and `SUI`/`SBI`/`CPI` the same way:
  subtraction adds the complement, so AC is the carry out of bit 3.
- Fixed `DAA` on the 8080 and 8085: the high-digit correction no longer also triggers
  when only the low nibble is above 9, so 5 + 5 now adjusts to 10h (not 70h with carry)
  and 29 + 03 to 32h (not 92h).
- Fixed the 8080 `ANA`/`ANI` auxiliary carry: it is now bit 3 of (accumulator |
  operand) on the 8080. The 8085 keeps always setting AC for AND.
- With these fixes `CPUTEST.COM` prints `CPU TESTS OK` on the 8080 core, and its
  summed T-states reproduce the 255,653,383-cycle reference total once the
  reference emulator's CP/M stub overhead is added. The defects were found by
  running the Supersoft `CPUTEST.COM` diagnostic (failing at tests 0011H and
  017FH, then an `ANA` flag check). The unit tests that asserted the old
  behavior were corrected and regression tests added.
- Corrected `Intel8085.instruction_timing()` static metadata, which returned 8080
  state counts for about 100 opcodes (for example `HLT` 5, `Jcc` not taken 7,
  `Ccc` 18/9, `Rcc` 12/6, `XTHL` 16, `PUSH`/`RST`/`CALL` 12/12/18, `INX`/`DCX` 6,
  register `INR`/`DCR`/`MOV` 4). It now agrees with the native-timed execution
  path for every opcode, which a new test enforces.
- Added a gated test that reproduces the TST8080 and 8080PRE reference instruction
  and T-state totals from the 8080 timing table.

### Z80 block-instruction flags and conformance

- Fixed `LDI`/`LDD`/`LDIR`/`LDDR` and `CPI`/`CPD`/`CPIR`/`CPDR` so the
  undocumented `Y` flag (bit 5 of `F`) is sourced from bit 1 of
  `A + (HL)` / `A - (HL) - H` rather than bit 5.
- Fixed `LDI`/`LDD` to set `P/V` when `BC` after decrement is nonzero.
- Added regression coverage for `LDI`/`LDD`/`CPI`/`CPD` flags, undocumented
  `ED` `NEG`/`IM` aliases, and `EX (SP),IX/IY` `WZ` updates.

### Z80 resumable BUSREQ expansion and WAIT integration

- Expanded resumable per-M-cycle execution to `LD (HL),n`, `LD (HL),r`,
  DD/FD `LD (nn),IX/IY`, `LD A,(BC/DE/nn)`, `LD HL,(nn)`, DD/FD
  `LD IX/IY,(nn)`, `ED` `LD rr,(nn)`, `LD r,(HL)`, `POP rr`, and DD/FD
  `POP IX/IY`.
- Integrated callback-driven `WAIT` sampling (`set_wait_sampler()`) with the
  resumable M-cycle path so `BUSREQ` sees wait-extended `final_tstate` values
  without double-sampling.

### Z80 package reorganization and CP/M machine class

- Reorganized `emulator/cpu/z80.py` and `emulator/cpu/z80_instructions.py`
  into `emulator/cpu/zilogz80/{__init__.py,cpu.py,instructions.py,timing.py}`
  to match the other CPU packages and updated all imports and docs.
- Added `Z80CPMMachine` (`emulator/machines/z80.py`) providing a 64 KiB
  CP/M 2.2-compatible flat-memory machine with `.COM` loading and interrupt
  helpers, and updated the GUI controller to use it instead of
  `GenericMachine`.

### Peripherals, Z84C00 CMOS, tape codecs, and workbench fixes

- Implemented `CPU-Z80-003` (`Z84C00*` CMOS variants, `min_clock_hz = 0`,
  and CMOS `ED 71` `OUT (C),255` behavior).
- Implemented `PER-6847-001` MC6847 internal 5x7 character ROM, SG4/SG6 pixel
  generation, and Y/R-Y/B-Y `MC6847_PALETTE`.
- Implemented `H10-122` Intel 8272 vs 8272A VCO Sync data-field timing
  difference and updated `docs/fdc_8272_family_compatibility.md`.
- Implemented `H5` historical tape codecs (`KCS_1200`, `CUTS_300`,
  `TARBELL_1500`, `CASSETTE_PROFILES`, `get_cassette_profile`).
- Fixed `EmulatorController.configure_machine()` `ram_banks=None` handling
  when switching to MCS-4/40 CPUs, and kept `QApplication` alive in
  `tests/gui/test_source_editor_gutter.py`.

### Static analysis, CI, and documentation

- Resolved remaining Pyright and Ruff findings across the CPU, device,
  machine, GUI, and test modules.
- Added `workflow_dispatch:` and `actions/upload-artifact@v4` to
  `.github/workflows/ci.yml`, and skipped the long-running historical `.COM`
  tests by default unless `INTELLECTUAL_8080_TEST_DIR` /
  `INTELLECTUAL_8085_TEST_DIR` are set.
- Updated `README.md` with an AI-assisted development note and credits/links
  for the `cpu_tests/` binaries, and synchronized stale `H10-129` checkboxes
  in `docs/TODO.md`.

### Z80 resumable BUSREQ for ED absolute register-pair stores

- Added resumable per-M-cycle execution for `ED 43/53/63/73` (`LD (nn),BC/DE/HL/SP`).
- BUSREQ can suspend between the low- and high-byte writes; the first write is
  retained and the second resumes exactly once after BUSACK release.
- Added coverage for all four source pairs, state round-trip, and `FFFFh` address
  wrap. CPU-Z80-002 remains open.

### Z80 resumable BUSREQ for 16-bit absolute stores

- Extended the resumable store path to unprefixed `LD (nn),HL`.
- BUSREQ can now suspend between the low- and high-byte writes; the completed
  low-byte write remains committed and the high-byte write resumes exactly once.
- The in-flight 16-bit store survives CPU state save/load, including the
  wrapped `FFFFh` to `0000h` destination case. CPU-Z80-002 remains open.

### Z80 first resumable BUSREQ instruction path

- Added per-machine-cycle BUSREQ sampling for unprefixed `LD (nn),A`.
- A request after either operand read suspends before the destination write; the
  pending target/data and instruction position survive CPU state save/load, and
  the write occurs once after BUSACK is released.
- Fixed WAIT-state counts are included in the sampled final T-state. Callback-
  driven WAIT sampling and all other instruction forms remain on the existing
  instruction-boundary path; CPU-Z80-002 remains open.
- Added suspension, exact-once resume, state round-trip and fixed-WAIT regressions.

### Z80 BUSREQ sampler boundary correction

- Corrected the BUSREQ sampler so it no longer truncates a multi-cycle instruction trace after the functional executor has already committed later memory/I/O side effects.
- The sampler now runs once after the complete operation and appends BUSACK after all of its bus cycles; its instruction-boundary limitation is explicit in the API documentation.
- Added regressions for `LD (nn),A`, immediate loads, 16-bit loads, HALT, NMI and INT acknowledge. Mid-instruction suspension/resumption remains open CPU-Z80-002 work.

### Z80 opcode-matrix and return-path audit completion

- Cross-checked the supplied seven-matrix Z80 opcode reference against the
  instruction metadata; all documented/non-alias instruction entries map to
  implemented metadata forms.
- Added WZ/MEMPTR regressions for all conditional RET encodings, both taken and
  not taken, plus RETI and every implemented RETN alias.
- Updated the Z80 conformance audit and marked CPU-Z80-001 complete for the
  agreed software/reference scope; external ZEXDOC/ZEXALL and hardware runs
  remain explicitly unclaimed.

### Z80 fixed timing-profile dispatch completion

- Completed declarative timing lookup coverage for all fixed base, DD/FD, CB,
  ED and DDCB/FDCB opcode forms, including the accumulator rotate profiles.
- Reduced `_refine_instruction_timing()` to table dispatch plus explicit
  conditional-control-flow and ED block-repeat outcome selection.
- Added a table-coverage regression and retained the exhaustive opcode-form
  timing sweep; no version bump.

### Z80 RETN interrupt-boundary correction

- Corrected patch 0017's RETN boundary conclusion: after NMI, RETN restores
  IFF1 from IFF2 but a pending maskable interrupt remains inhibited for one
  complete instruction when the IFF states differed before RETN.
- Retained RETI's distinct behavior: it returns and signals daisy-chain
  completion without restoring IFF1 from IFF2.
- Expanded RETN alias regressions to verify both the post-NMI delay and the
  no-delay case when IFF1 and IFF2 already match.

### Z80 RETN/RETI interrupt-enable behavior

- Corrected RETN so a pending maskable interrupt can be accepted at the
  instruction boundary immediately following RETN; it no longer inserts an
  undocumented extra instruction delay.
- Corrected RETI so it returns without copying IFF2 to IFF1. Re-enabling
  interrupts in a maskable interrupt handler still requires EI, whose existing
  one-instruction delay protects the following RETI.
- Added coverage for RETN aliases, RETI state preservation, and the EI; RETI
  sequence.

### Z80 NMI acknowledge refresh-address conformance

- Added a regression for the post-increment `I:R` address during the NMI
  acknowledge refresh phase, including R low-seven-bit wraparound and R7
  preservation.
- Verified the same acknowledge leaves IFF2 intact while clearing IFF1; no
  emulator implementation change or version bump.

### Z80 indexed-CB and block-I/O MEMPTR conformance

- Added an exhaustive 256-opcode DDCB/FDCB sweep for both IX and IY, checking
  indexed memory results, undocumented register copies, ordinary H/L targets,
  BIT X/Y sourcing, Q updates and effective-address MEMPTR.
- Added INIR/INDR/OTIR/OTDR MEMPTR coverage for both repeating and terminal
  iterations, including the different pre-/post-decrement BC phases.
- Updated the Z80 conformance note with the reference basis and remaining
  limits; no emulator version change.

### Z80 opcode/prefix conformance audit

- Expanded the DD/FD `LD r,r'` substitution matrix across every non-HALT
  register-transfer encoding, including the ordinary H/L exception when an
  indexed-memory operand is also present.
- Added mixed/repeated DD/FD Q-factor tests before SCF/CCF, ED flag writers,
  and `EX AF,AF'`.
- Expanded WZ/MEMPTR wraparound and not-taken conditional-CALL coverage.
- Added a focused conformance note distinguishing implemented regression
  coverage from undocumented behavior still requiring further evidence.

### Z80 prefixed timing-profile dispatch tables

- Extended declarative `(prefix, opcode)` timing lookup to fixed DD/FD, CB and
  ED instruction forms, including indexed-memory and DDCB/FDCB cycles.
- Normalized repeated DD/FD prefixes to the final effective index prefix while
  retaining a 4T M1 cycle for every earlier prefix.
- Kept conditional control flow and ED block-repeat/termination decisions in
  explicit runtime logic.
- Expanded the exhaustive timing sweep to mixed repeated-prefix, branch and
  block-opcode combinations.


Newest first. Release archives are built with `scripts/package_release.py`.
Detailed design notes for completed work are indexed in
[docs/implementation-notes.md](docs/implementation-notes.md).

### Z80 fixed-opcode timing profile table

- Moved fixed single-byte base-opcode M-cycle profiles into a declarative
  `(prefix, opcode)` lookup table. This covers the fixed base instruction
  forms while preserving the existing dynamic planner for conditional,
  repeat-sensitive, indexed, and prefixed families.
- Kept the exhaustive opcode-form timing sweep as the regression check for
  agreement between `step()`, machine-cycle events, and per-T-state traces.


### Strict Z80 timing-profile application

- The timing-profile applier now consumes bus events in exact order. Missing,
  reordered, or unexpected events raise a descriptive `ValueError` instead of
  being skipped or producing an empty per-T-state trace.
- Added direct regressions for truncated, reordered, and trailing bus-event
  streams.

### 8008 assembler/disassembler round-trip conformance

- Added assembler support for the disassembler's `RST`, `INP`, `OUT`, and
  register-specific `INC`/`DEC` spellings.
- Preserved alternate one-byte `HLT`/`RET` encodings and alternate `JMP`/`CAL`
  opcode variants with explicit zero-based variant operands when needed.
- Replaced the prior operand-family smoke test with byte-for-byte round-trip
  coverage for all 250 supported opcode values; the six reserved opcodes remain
  intentionally unassemblable.

### 8080/8085 undocumented opcode behavior

- The 8080 now executes undocumented `CB` as `JMP`, `D9` as `RET`, and
  `DD`/`ED`/`FD` as `CALL`, including native T-state bus sequences and timing.
  The other seven undocumented bytes remain one-byte NOPs.
- The 8085 deliberately continues to execute all twelve undocumented bytes as
  one-byte NOPs, including through its stateful timed-execution path.

### Program binary and paper-tape export

- Added Save Binary to the File menu and workbench controls. It writes only
  the byte range belonging to the currently loaded binary or assembled source,
  preserving its original load address as metadata-free raw binary content.
- Save Punched Tape continues to save bytes captured by the physical punch;
  when that buffer is empty, it exports the current loaded/assembled program
  as a raw paper-tape image. The action is available for a loaded program even
  when the selected terminal profile has no paper-tape punch.

### Serial Console baud-rate profiles

- Corrected the selectable rates and defaults for the ASR-32, ASR-33,
  ASR-35, ASR-37, ASR-38 and ASR-42 profiles using historical terminal
  specifications and operator documentation.
- Added fractional baud-rate handling (including 49.5 and 82.5 baud) without
  truncating values in the GUI, controller or saved terminal state.
- Split the basic Model 43 ASR (110/300 baud) from the buffered Model 43 BSR
  (110–2400 baud options); the BSR profile does not expose paper-tape controls.

### Workbench hardware controls and bus traces

- Extended READY, WAIT-state and interrupt opcode/vector controls to the 8080,
  8085 and Z80 hardware tab. The Z80 interrupt control now requests a
  maskable INT using the configured vector byte.
- Added per-T-state bus-trace views for 8080, 8085 and Z80 instructions,
  including cycle type, address/data, active control signals, READY/WAIT and
  interrupt-acknowledge indication.
- Retained the existing 8008-specific bus trace and controls.

### Z80 resumable BUSREQ stores

- Extended the resumable BUSREQ execution path to `LD (BC),A` and
  `LD (DE),A`. A request after the opcode-fetch M1 suspends before the memory
  write; the captured address and accumulator value are retained for exact-once
  completion after BUSACK is released.


### Fixed: Z80 DJNZ WZ/MEMPTR update

- A taken `DJNZ` now records its branch target in WZ/MEMPTR. A non-taken
  `DJNZ` leaves WZ unchanged. Added regression coverage for both paths.

### Fixed: Intel 8008 RST assembly

- The 8008 assembler now accepts `RST 0` through `RST 7` and emits the
  corresponding one-byte restart opcode. Previously, the instruction table
  recognized the `RST` mnemonic but the operand-bearing forms could not be
  assembled.

### Fixed: Intel 4004/4040 register-pair operands

- `FIM`, `SRC`, `FIN` and `JIN` now accept an even register name (`R0`, `R2`,
  ... `RE`) as an alias for its register pair (`P0` through `P7`). Odd
  registers are rejected because they cannot begin a register pair.

### Licensing and project metadata

- Intellectual is licensed under GPL-2.0-or-later (`LICENSE.md`). Every Python
  source file now carries a copyright and SPDX header, and
  `scripts/add_license_headers.py` adds missing headers (`--check` verifies
  them, for CI).
- `pyproject.toml` declares the license, the `gui`, `dev`, `test-gui` and `all`
  extras, the `intellectual-gui` launcher, and ruff, pyright and pytest
  settings. `requirements-gui.txt` is removed in favor of the `gui` extra.
- Added a GitHub Actions workflow (ruff, pyright, pytest) and a `.gitignore`.
- Added `AGENTS.md`, with the project conventions for contributors and coding
  agents.
- The previous `README.md`, which was a changelog, is now this file; a new
  `README.md` describes the project.

### Added

- **Assemblers, disassemblers and GUI support for the 8080, 8085 and Z80.**
  - `Assembler("Intel 8080")`, `Assembler("Intel 8085")` and `Assembler("Zilog Z80")`
    assemble Intel and Zilog syntax, including the Z80's undocumented forms, with
    labels, `EQU`, `ORG`, `DB`/`DW`/`DS`, `END`, `$`, and expressions
    (`+ - * / % & | ^ ~ << >>`, `HIGH`, `LOW`, hex/binary/octal/character
    literals), on a shared two-pass driver (`emulator/assembler/common.py`).
  - `Intel8080Disassembler`, `Intel8085Disassembler` and `Z80Disassembler` in
    `emulator.debug`, driven by the instruction tables
    `emulator/cpu/intel8080/instructions.py`, `intel8085/instructions.py` and
    `emulator/cpu/z80_instructions.py` (1,268 Z80 forms generated from the opcode
    structure). The tests cross-check the tables against the cores: instruction
    lengths for every form, the `ED` and `DD`/`FD` forms the cores implement, and
    the register, ALU, rotate, bit, condition, indexed and block encodings by
    executing them.
  - The workbench can create, assemble for, run, step, debug and disassemble all six
    processors. The 8080 and 8085 use their machines; the Z80 has no machine class
    yet, so it runs in a `GenericMachine` with 64 KiB of RAM through the new
    `Z80MemoryIOBus` adapter (`emulator/bus/z80.py`). The teletype console is mapped
    onto I/O ports on these CPUs (`IOBus.unmap()` and
    `ASR33SerialConsole.peek_port()` were added for this), and register editing,
    step over/out and the unified trace work for them.
- 4004 and 4040 disassemblers in `emulator.debug` (`Intel4004Disassembler`,
  `Intel4040Disassembler`), used by the GUI disassembly view. They decode the
  4040's fourteen extension instructions, resolve `JCN` and `ISZ` symbols in the
  page of the following instruction (including the last-two-bytes-of-a-page
  case), keep `JUN`/`JMS` within the instruction's bank, show non-instructions as
  `DB`, and write operands in the assembler's syntax. Every opcode round-trips
  through the assembler in the tests.
- `emulator/cpu/intel4040/instructions.py`, the 4040 instruction table; the
  assembler now takes the 4040 extension mnemonics from it.
- A Help menu with **About Intellectual** (version, copyright, license notice,
  supported processors, Python and Qt versions) and **About Qt**. The content
  lives in the Qt-free `emulator/about.py`; the version is read from
  `pyproject.toml` in a source checkout or from package metadata when installed.

### Fixed: Z80 LDIR and LDDR repeat condition

- `LDIR` and `LDDR` incorrectly used the Z flag as part of their repeat
  condition. They now repeat solely while the 16-bit `BC` counter is nonzero;
  `CPIR` and `CPDR` retain their additional stop-on-match condition (`Z=1`).
- Added regression tests that start `LDIR` and `LDDR` with Z already set, plus
  a `CPIR` match test proving that compare-repeat still terminates on Z.

### Fixed: Z80 SUB and SBC

- The Z80 core had `SUB` and `SBC` swapped for the register and immediate forms
  (`SUB r`, `SUB n`, `SBC A,r`, `SBC A,n`): `SUB` subtracted the carry flag and
  `SBC` ignored it. The `DD`/`FD` indexed forms were correct. Existing tests only
  subtracted with carry clear, where the two behave identically, so the bug went
  unnoticed. It corrupted any code that subtracts with carry set, such as
  multi-byte arithmetic. Found by cross-checking the new Z80 instruction table
  against the core.
- Expanded `SUB`/`SBC` regression coverage across all eight base register
  operands, including `(HL)` and `A`, plus IXH/IXL/IYH/IYL. The matrix checks
  carry-set and carry-clear behavior and arithmetic flags at signed, zero,
  half-carry, and borrow boundaries; no execution behavior was changed in
  this coverage-only increment.

### Fixed: Z80 bus traces and timing

Found by cross-checking every timing profile against the bus events the
functional core produced, across every opcode form. A profile that does not
match its events made the refinement fall back silently to an empty
per-T-state trace.

- `LD (IX+d),n` and `LD (IY+d),n` now show the real 5T read of `n` at PC+3
  (the last two clocks are intrinsic, not WAIT). It previously appeared as an
  operand-less internal cycle, so the bus never saw the read.
- `EX (SP),HL/IX/IY` writes the high byte to SP+1 first (3T), then the low byte
  to SP (5T), as documented.
- `ED` `IN r,(C)` and `OUT (C),r`: direction is bit 0 of the opcode; the profile
  used bit 3, which left eight opcodes without a T-state trace.
- A `DD`/`FD` prefix before `ED` now includes the fetch of the ED sub-opcode
  (`DD ED 4B nn nn` is 24T, not 20T), uses the plain block-I/O layout, and
  repeating block instructions rewind to the `ED` byte.
- `step()` counts an ignored `DD`/`FD` prefix as its own 4T M1 cycle
  (`DD 00` is 8T, not 4T), and `PUSH IX/IY` is 15T, not 14T.
- `DD`/`FD` before `PUSH BC/DE/AF` and `INC/DEC BC/DE/SP` keeps the longer
  (5T/6T) first M1; `DD 76` and `FD 76` are an ignored prefix plus `HALT`.
- `step()`, the sum of the `step_timed()` events and the per-T-state trace now
  agree for every opcode form. `tests/cpu/test_z80_bus_trace_regressions.py`
  guards this. See `docs/z80_timing.md` for details.

### Fixed

- The source editor's line-number gutter overlapped the left edge of the text
  area: it was painted inside the editor's viewport while a separate margin of the
  same width was also reserved, so the first characters of every line and of the
  placeholder text were hidden under it. The gutter is now a child widget that
  occupies the reserved margin, and clicking a line number (not the text) toggles
  its breakpoint.
- MCS-4 program memory contained a dead stub of `write_program_memory_nibble()`
  that referenced an undefined name and was shadowed by the real method; it is
  removed. The MC6847 model no longer carries a class attribute that its `name`
  property immediately replaced.

- The 4004/4040 assembler accepts full-address labels for `JCN` and `ISZ` (in the
  page of the following instruction) and for `JUN`/`JMS` on the 4040 (in the
  instruction's bank); `JCN 8,LABEL` previously failed for any label above `0FFH`.
- The 4004/4040 assembler accepts `R0` to `RF` register names, which is what its
  own instruction table and the disassembler print; previously only `R0`-`R9`
  and decimal forms such as `R10` worked.
- The GUI's 4004/4040 disassembly resolved `JCN` and `ISZ` symbols against the
  raw 8-bit operand, so labels only matched in page 0; it also showed the 4040's
  extension instructions as data and printed `FIM` operands as `FIM P0,# 05`.
- `tests/gui/test_paper_tape_inspector.py` passed the bytes `HELLO\x00\x7f` with
  doubled backslashes, so the test could never pass; it was never noticed
  because GUI tests are skipped without PyQt6.

### Changed

- The 8008 disassembler writes operands in assembler syntax (`LAI 42H`,
  `JMP 1234H`). It printed bare hex (`LAI 42`), which the assembler reads as
  decimal, so its output assembled to different bytes.
- The machine-configuration dialog passed `cpu.currentText` (the bound method)
  instead of its value to `update_ram()`.
- The whole tree is formatted with `ruff format`; imports are sorted and unused
  imports removed. No behavior change.
- The 133 `docs/phase*.md` notes are renamed by area and subject, with the
  phase prefix removed from their titles. `docs/implementation-notes.md` indexes
  them and keeps each former sequence number for traceability.
- All ruff findings reported for the previous tree are resolved: re-exported
  names are listed in `__all__`, dead locals and over-long lines are removed or
  wrapped, and one late import is moved to the top of its module. No behavior
  change.
- Test modules and functions that carried phase numbers are renamed by what
  they cover (for example `test_phase8_serial_integration.py` is now
  `test_historical_serial_configurations.py`).
- Documentation corrected to match the code: CPU coverage (8080, 8085 and the
  Z80 core), the GUI and assembler scope (4004/4040/8008), the real event flow,
  installation and the test suite, and the Z80 status and timing history.

### Removed

- `refine.txt`, a stale copy of a Z80 timing-planner function.
- `emulator/cpu/intel{4004,4040,8008}/README.md`, leftover early-development
  notes; their unique content is in `docs/cpu-technical-reference.md`.

## Earlier history (0.96.89 through 0.97.46)

Recovered from archive diffs (`0.97.00`–`0.97.07`), `docs/z80_timing.md`,
`docs/TODO.md`, and development history. Builds `0.96.89`–`0.96.90`, `0.96.94`,
`0.96.96`, `0.97.08`–`0.97.43`, and `0.97.46` lack recoverable archive diffs
beyond the `0.97.38`/`0.97.39` `TODO.md` entries below.

### Version 0.97.45

- Added Z80 timing profiles for DD/FD-prefixed conditional `CALL cc,nn`
  across all eight conditions (taken 21T, not-taken 14T).

### Version 0.97.44 (history-derived)

- Recorded an inspection pass identifying remaining Z80 interrupt and
  control-cycle timing edge cases.

### Version 0.97.00–0.97.07 — Z80 timing refinement

- **0.97.07**: Corrected ED block-I/O timing profiles to expose both M1
  fetches separately plus the 1T internal clock, 4T I/O, and 3T memory
  cycles.
- **0.97.06**: Added terminal (16T) and repeat (21T, 5T internal repeat)
  coverage across all ED block transfer, compare, and I/O families.
- **0.97.05**: Separated CPU-generated 5T timing from external WAIT states
  across ED block instructions.
- **0.97.04**: Refined DDCB/FDCB timing into distinct bus cycles plus 2T
  decode and 1T execution internal intervals (20T BIT, 23T RMW).
- **0.97.03**: Corrected `LD (IX+d),n` and `LD (IY+d),n` to
  `4T + 4T + 3T + 5T internal + 3T` (19T).
- **0.97.02**: Classified the fifth T-state in NMI acknowledge as
  `intrinsic_tstates=1` rather than external WAIT.
- **0.97.01**: Isolated the 5T indexed address/decode interval from external
  WAIT (`intrinsic_tstates=5`, `Z80TState.internal=True`).
- **0.97.00**: Completed the ordinary 7T (`4T M1 + 3T`) WAIT matrix.

### Version 0.96.91–0.96.99 — Z80 WAIT and intrinsic T-state classification

- **0.96.99**: Added explicit `4T M1 + 3T` WAIT separation for 7T forms.
- **0.96.98**: Classified the two automatic `int_ack` waits as
  `intrinsic_tstates=2` (`internal=True`).
- **0.96.97**: Added `wait_states` and `intrinsic_tstates` to
  `Z80TimingEvent` and represented 6T single-M-cycle instructions cleanly.
- **0.96.95**: Audited 5T M1 (`PUSH`, `RST`, taken `DJNZ`) and 16T ED
  block-I/O profiles.
- **0.96.93**: Added WAIT stretching to HALT refresh cycles.
- **0.96.92**: Made NMI acknowledge WAIT-stretchable.
- **0.96.91**: Refined I/O and `int_ack` WAIT sampling around automatic waits.

### Version 0.97.39 (recovered from `docs/TODO.md`)

- Intel 8207 refresh arbitration: when the opposite processor port requests
  service before or simultaneously with the refresh request during an active
  processor cycle, Port C is selected after the current processor cycle
  completes. LOCK continues to mask only the opposite processor port, and
  refresh remains eligible while LOCK is active.
- Added regression coverage for the selected-port, refresh and opposite-port
  interactions and for LOCK with refresh.

### Version 0.97.38 (recovered from `docs/TODO.md`)

- Corrected the 8207 clock/arbitration path so a pending refresh request
  reaches the inherited refresh-cycle implementation when no selected or
  locked processor-port request is pending. A selected or LOCKed processor-port
  request defers refresh until that processor cycle completes.
- Added regression coverage for refresh execution and for processor-cycle
  deferral.

## Version 0.96.88
0.96.88 corrects Z80 M1 opcode-fetch WAIT handling: WAIT is sampled at T2 and each Tw before the refresh T3/T4 phase, with regressions for fixed and callback-driven waits.

## Version 0.96.87
Added explicit HALT-exit bus-waveform regressions for both INT and NMI. The final HALT M1 remains a four-T-state refresh cycle, and the following acknowledge cycle is separately verified at the T-state/control-signal level. No emulator behavior was changed in this pass; the new tests strengthen the executable timing specification.

## Version 0.96.85
0.96.85 adds executable HALT-exit bus regressions: the final HALT M1 samples INT/NMI at T4, the following cycle is the interrupt acknowledge, the HALT refresh consumes one R increment, and the acknowledge consumes the next M1 refresh increment. NMI priority over INT and preservation of a pending INT are covered.

## Version 0.96.85
0.96.85 corrects the Z80 HALT refresh waveform so T1 is modeled as the beginning of a normal M1/MREQ cycle with HALT asserted. The Z80 manual specifies that each HALT cycle is a normal M1 fetch cycle, with the fetched data ignored; this pass adds/updates the corresponding T-state regression while preserving the existing per-M1 I:R refresh-address coverage.

- Corrected Z80 refresh-phase bus addresses to use the per-M1 I:R refresh address, including repeated DD/FD, DDCB/FDCB, HALT, and interrupt acknowledge cycles.

## Version 0.96.80

- Corrected the Z80 interrupt-acknowledge timing trace to expose the pre-interrupt PC on the acknowledge bus and the final M1 refresh phase. Added IM 1 and IM 0 bus-trace regressions.

## Version 0.96.79

- Corrected Z80 interrupt-entry WZ/MEMPTR state: NMI now loads WZ with 0066h, IM 1 with 0038h, and IM 2 with the resulting interrupt-service address. Added dedicated regressions for all three interrupt modes.

## Version 0.96.17

- Corrected Z80 indexed timing decompositions for POP IX/IY (14T), LD SP,IX/IY (10T), and EX (SP),IX/IY (23T), and corrected unprefixed EX (SP),HL (19T). Added regression coverage for the exact M-cycle/T-state sequences. Full suite: 1552 passed, 4 skipped.

## Version 0.95.99

- Extended Z80 CPU-Z80-002 timing with public per-T-state `Z80TState` traces.
- Added configurable WAIT-state insertion for memory and I/O cycles.
- Added instruction-boundary BUSREQ/BUSACK handling and state serialization.
- Added regression coverage for WAIT and BUSREQ/BUSACK behavior.

## Version 0.95.98

Z80 timing continuation: prefix bytes are now represented as true M1 opcode-fetch cycles, HALT refresh is traced explicitly, and NMI/IM 1/IM 2 interrupt-acknowledge sequences expose their documented machine-cycle structure. IM 2 vector-table reads are traced as memory-read cycles. Z80 timing regression coverage now totals 32 dedicated tests.


- Added the first CPU-Z80-002 machine-cycle timing layer. Z80 execution now exposes `step_timed()` and `last_timing` traces with nominal opcode-fetch, memory-read/write, I/O-read/write, and internal T-state cycles while preserving the existing functional core. Added regression coverage and full-suite validation.

## Version 0.95.94

- Corrected DD/FD indexed ALU decoding for AND/XOR/OR/CP and corrected CP zero/overflow flag generation, with focused regression coverage.

## Version 0.95.79

- Added a standalone logical Intel 8107A 4096 x 1-bit dynamic RAM model to complement the Intel 8210 TTL-to-MOS/high-voltage driver boundary. The model covers 12-bit addressing, logical CE/CS/WE/DIN/DOUT behavior, 64-row refresh tracking, the documented 2 ms refresh requirement, and 420 ns maximum access-time metadata. Target-specific board wiring and analog 8210/PNP behavior remain deferred.
- Removed a duplicate `@property` decorator in the Intel 8210 driver.

## Version 0.95.73

- Refined the Intel 8293 logical GPIB transceiver with the documented open-collector/three-state output-selection boundary, 48 mA sink-current metadata, and output-enable release behavior. Schmitt thresholds, termination impedance, and power-up/power-down behavior remain deferred.

- Added explicit Hitachi HD46505/HD6845R/HD6845S CRTC variants. The R model preserves the MC6845-compatible fixed vertical-sync behavior and 3.0 MHz display-clock boundary; the S model adds readable start-address registers, programmable vertical-sync width, and the documented 3.7 MHz display-clock boundary.

## Version 0.95.57

- Added a standalone logical Motorola MC6845 CRT controller and explicit MC6545 model identity, covering the documented 19-register interface, character-clock timing boundary, refresh-memory address generation, cursor state, and light-pen latch. Silicon-variant and machine-specific display differences remain deferred.

## Version 0.95.55

- Added logical Western Digital WD2001 and WD2002 DES devices using the existing verified DES core. The model covers the documented 64-bit block / 56-bit key operation, key parity checking, clock grades, 98-clock transfer boundary, and WD2001 single-port versus WD2002 dual-port distinction. WD2001A revision behavior and exact pin/register/DMA mapping remain deferred pending primary-source reconstruction.

## Version 0.95.54

- Extended the Intel 8207 ECC model with the documented 67 ns maximum 8206 propagation boundary and one additional ECC bus wait-state contribution.
- Added regression coverage for ECC wait-state reporting and state serialization.

Extended the Intel 8210 model with documented switching and electrical metadata: low-voltage and high-voltage delay-plus-rise/fall limits, test-load conditions, input capacitance, 5 V / 12 V supply tolerances, and the documented external 2N5057-class PNP requirement. Added regression coverage. Target-specific 8107A wiring and board-level analog/current/clamp behavior remain deferred.

## Version 0.95.50

- Added a logical Intel 8207/8206 16-bit ECC memory boundary with separate check-bit storage, write-zero initialization, single-bit correction, optional transparent scrubbing, deterministic error injection, and state serialization.
- Kept exact multi-8206 partial-parity wiring and processor-cycle timing explicitly deferred until the required system-level evidence is reconstructed.


- Added the documented 8206 master/slave partial-parity signal-flow boundary and reusable cascade model.
- Kept the complete multi-chip syndrome matrix explicitly deferred pending source reconstruction.

## Version 0.95.48

Repository and release-structure cleanup: the peripheral reference Markdown/HTML now live only under `docs/`; obsolete `patch.py` and `snippet.txt` scratch files were removed; `pyproject.toml` now identifies the project as `intellectual`; and the release packager requires and writes the release version. The roadmap now uses domain-oriented work-item identifiers for new work instead of the obsolete Phase 10 numbering.



### Historical work item H10-114 — 4040/4289 timing bridge

The 4040 machine can now optionally attach the existing 4289 logical interface
to the CPU's phase-accurate A1-A3/M1-M2/X1-X2-X3 timing stream.
`Intel4040Machine.step_timed()` returns the resulting logical MCS-40 bus-phase
events. This does not model analog negative-voltage levels or propagation
delays.


### Historical work item H10-117 — Intel 4201/4040 STOP control boundary

The 4040 machine can now attach the 4201's documented STOP/STOP-ACK control
boundary. This is deliberately separate from the still-deferred complete 4201
X1/X2 clock-topology reconstruction.


## Version 0.95.47

Added Intel 8206/8206-1 propagation-timing metadata from the September 1987 data sheet: 42/67 ns maximum detection/correction for 8206 and 35/55 ns for 8206-1. Added documented cascaded external-XOR depth (0 levels for 1-2 chips, 1 for 3 chips, 2 for 4-5 chips) with configurable XOR delay and regression coverage. Multi-chip partial-parity equations and exact 8207 ECC-cycle integration remain deferred.

## Version 0.95.46

Replaced the Intel 8206 equivalent extended-Hamming codec with the documented Table 5 modified-Hamming matrix for the standalone 8-bit and 16-bit configurations, including the master CB0/CB1 XNOR behavior and Table 5 syndrome-column correction. Added exhaustive single-data-bit regression coverage. Multi-chip partial parity and propagation timing remain deferred.

## Version 0.95.45

Implemented Intel 8604 and 8702A PROM models: 512 × 8 permanent PROM and 256 × 8 UV-erasable PROM, including explicit programmer operations, erase behavior for 8702A, state serialization, and regression coverage. Added release-archive hygiene so Python cache directories are excluded from output archives. Synchronized the peripheral Markdown and HTML inventories.

## Version 0.95.44

Implemented the Intel 8295 dot-matrix printer controller as a functional peripheral model: documented command set, 40-character buffering, automatic line printing, tabs, density and double-width modes, programmable strobe width, DMA count/transfer boundary, serial/parallel host boundary, two general-purpose outputs, interrupt/status state, save/load, and regression coverage. Synchronized the peripheral Markdown and HTML reference inventories. Exact printer-side pin timing and the fixed 64-character 7×7 ROM remain deferred.

## Version 0.95.42

Implemented Intel 8282 and 8283 8-bit transparent octal latches with active-high STB, high-to-low latch transition, active-low OE, three-state output behavior, and the 8283 inverted-output variant. Synchronized the peripheral Markdown and HTML reference inventories with the current implementation status.

## Version 0.95.41

Implemented the Intel 8210 TTL-to-MOS level shifter/high-voltage clock driver as a logical peripheral model. Synchronized the Intel peripheral Markdown and HTML reference tables with the current implementation status.

## Version 0.95.40

Added the Intel 8206 Error Detection and Correction Unit as the next prioritized peripheral implementation. The model covers 8/16-bit data paths, 5/6 check bits, single-bit correction, double-bit detection, check-only operation, byte-mark read-modify-write, write-zero initialization, syndrome/error state, and save/load. The peripheral reference Markdown and HTML inventories were synchronized with the current implementation status.

## Z80 family

The emulator now includes an initial functional Z80-family CPU core with
explicit Z80, Z80A, Z80B, and Z80H model identities. Cycle-accurate Z80 bus
timing is tracked separately as the next CPU work item.


### v0.95.87

Z80 functional-core conformance pass: corrected 8-bit ALU decoding/flags and added 16-bit arithmetic, conditional relative branches, ED I/O/block transfers, and additional IX/IY indexed operations with regression coverage. Exact Z80 bus timing remains a separate work item.

### v0.95.89

Z80 CB-prefix conformance pass: corrected CB rotate/shift, BIT, RES, and SET execution, added exhaustive coverage of all 256 CB register encodings, and corrected DDCB/FDCB indexed-memory operations to write the selected register result where specified.



### v0.95.91

Z80 conformance pass: corrected NMOS accumulator-operation X/Y flag behavior for RLCA/RRCA/RLA/RRA, CPL, SCF, and CCF.

### v0.95.92

Z80 conformance pass: corrected NMOS DAA addition/subtraction adjustment and carry/half-carry handling, with regression coverage for BCD edge cases.

### v0.95.93

Z80 functional conformance pass: corrected 8-bit ADD/ADC/SUB/SBC P/V generation so arithmetic uses signed-overflow semantics rather than inheriting the parity calculation used by logical operations. Added regression coverage for both overflowing and non-overflowing signed cases.

### v0.95.90

Z80 functional conformance pass: corrected NMOS Z80 `CP` undocumented X/Y flag behavior for register, immediate, and indexed forms. The X/Y bits now reflect the compared operand rather than the subtraction result, with regression coverage for the affected execution paths. Cycle-accurate Z80 bus timing remains deferred to CPU-Z80-002.


## Z80 functional conformance

Release v0.95.92 corrects the NMOS Z80 DAA addition/subtraction adjustment and carry/half-carry handling, with regression coverage for BCD edge cases.
