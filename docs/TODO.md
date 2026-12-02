# Intellectual Roadmap / TODO

This document is the canonical implementation roadmap. Completed historical
work is kept compact; deferred work is explicitly separated from work that is
safe to implement as a standalone component.


## Current work-item system

The old Phase 5/6/7/8/9/10 numbering is historical and is no longer used for new work. Current tasks use stable domain-oriented identifiers:

- `CPU-*` — processor cores and CPU-specific timing/conformance.
- `BUS-*` — shared bus, transaction, timing-trace, and topology infrastructure.
- `PER-*` — peripheral ICs, with the part number embedded in the identifier.
- `MEM-*` — memory devices and memory-subsystem components.
- `SYS-*` — complete historical machine/topology integrations.
- `GUI-*` — graphical interface and debugger work.
- `IO-*` — serial, paper-tape, cassette, and other external I/O.
- `DOC-*` — documentation and research maintenance.
- `REL-*` — release/package and repository hygiene.

Identifiers are assigned when a task becomes active and are not renumbered when
other work is completed. Files named `phase*.md` are retained as historical
records only; they are not current roadmap identifiers.

## Current CPU roadmap

1. **[x] CPU-Z80-001 — Z80 family functional core** — the agreed functional and
   prefix-conformance audit is complete. The supplied seven-matrix
   `Z80 OPCODES.htm` reference was cross-checked against the instruction
   metadata; all documented/non-alias forms map to the table, while the
   disassembler tests check all metadata entries and execution of the major
   opcode families. Regressions cover DD/FD H/L substitution and indexed-memory
   exceptions, IXH/IXL/IYH/IYL, repeated/mixed prefixes and refresh counts, all
   DDCB/FDCB final opcodes, Q-factor edges, WZ/MEMPTR producers and wraparound,
   ED aliases/holes, block repeat/terminal behavior, NMI/INT/EI/RETN/RETI
   interactions, and interrupt/HALT refresh phases. The conditional-RET and
   RETI/RETN MEMPTR return paths are now explicitly covered. LDIR/LDDR repeat
   until BC reaches zero independently of Z, while CPIR/CPDR also stop on a
   match. This completion is based on the project regression suite and the
   supplied opcode reference; ZEXDOC/ZEXALL and physical-silicon validation
   have not been run. NMI re-entry suppression was corrected in v0.96.58.
2. **CPU-Z80-002 — Z80 cycle-accurate bus timing** — in progress. The core exposes machine-cycle traces plus phase-level per-T-state `Z80TState` entries, deterministic WAIT insertion, instruction-boundary BUSREQ/BUSACK high-impedance state, and instruction-specific M-cycle decomposition for the major instruction families. BUSREQ can suspend the resumable store subset documented in `cpu-z80-resumable-busreq.md`; other instructions retain instruction-boundary sampling. Remaining instruction families and the external DMA bus-available `Tx` interval remain open.
3. **[x] CPU-Z80-003 — Z80 CMOS family** — added Z84C00-family models (`Z84C00`/`Z84C0006`/`Z84C0008`/`Z84C0010`/`Z84C0020`), static-clock `min_clock_hz = 0`, and CMOS `ED 71` `OUT (C),255` behavior.

### CPU-Z80-002 implementation status

- [x] Add a public timing-event representation for Z80 machine cycles.
- [x] Trace opcode/prefix fetch, memory read/write, and I/O read/write bus accesses from the existing functional execution path.
- [x] Preserve instruction-returned T-state totals and expose cumulative timing state.
- [x] Add regression coverage for memory, I/O, internal-T-state, timing-state serialization, HALT refresh, NMI acknowledge, and maskable interrupt acknowledge cases.
- [ ] Replace remaining nominal cycle decomposition with the exact per-instruction M-cycle sequence from the Zilog timing tables; major 16-bit arithmetic, stack, call/return, relative-branch, exchange, indexed memory, ordinary register/memory, CB, ED extended, and DD/FD-CB prefix groups now use explicit profiles. DD/FD-prefixed conditional CALL timing is now explicit; remaining interrupt/control edge cases are tracked for subsequent passes.
- [x] Correct bus-trace and total-timing defects found by cross-checking every timing profile against the bus events (see "Unreleased" in `z80_timing.md`): `EX (SP),HL/IX/IY` write order, the read of `n` in `LD (IX/IY+d),n`, ED `IN r,(C)`/`OUT (C),r` direction, the DD/FD-before-ED profile (sub-opcode fetch, block-I/O layout, repeat rewind), the 4T cost of an ignored DD/FD prefix in `step()`, `PUSH IX/IY` (15T), DD/FD + `PUSH BC/DE/AF` and `INC/DEC BC/DE/SP`, and `DD/FD 76`.
- [x] `CPU-Z80-002` — Make timing-profile application strict: require exact ordered consumption of bus events and raise on missing, reordered, or trailing events rather than silently skipping them or returning an empty trace. The opcode refinement chain to `{(prefix, opcode): profile}` table conversion is tracked separately.
- [x] Complete the `_refine_instruction_timing()` dispatch-table conversion: all fixed base, DD/FD, CB, ED and DDCB/FDCB M-cycle profiles now use declarative lookup tables; only conditional control-flow and block-repeat outcome selection remains runtime-dependent. Repeated DD/FD and DD/FD-before-ED sequences retain each prefix M1 explicitly. See `cpu-z80-timing-profile-table.md`.
- [x] Add per-T-state timing entries through public `Z80TState` traces.
- [x] Add configurable WAIT-state insertion and instruction-boundary BUSREQ/BUSACK handling.
- [x] Place deterministic WAIT states at the documented T2/Tw/T3 boundary instead of after T3.
- [x] Add explicit NMI and maskable interrupt acknowledge cycles, including IM 1/2 vector behavior.
- [x] Refine ordinary M1, memory, and I/O T-state traces to phase-level control-line transitions against the Zilog timing diagrams.
- [x] Refine the NMI acknowledge T-state control-line transition against the Zilog Figure 10 timing diagram.
- [x] Refine the maskable interrupt-acknowledge T-state/control-line transition against Zilog Figure 9; expose the pre-interrupt PC on the acknowledge bus and the final M1 refresh phase.
- [x] Correct ED block transfer/search/I/O M-cycle decompositions, including the distinct `(4,5,3,4)` block-I/O bus-cycle ordering and repeat-only 5T cycles.
- [x] Add exact ED timing regression coverage for RRD/RLD (18T) and `LD dd,(nn)` / `LD (nn),dd` (20T) decompositions.
- [x] Add explicit high-impedance BUSACK representation in per-T-state traces.
- [x] Provide BUSREQ/BUSACK ownership and callback sampling. The initial resumable unprefixed `LD (nn),A` / `LD (nn),HL` and ED `LD (nn),rr` store paths sample each completed M-cycle; other instruction forms retain instruction-boundary sampling and preserve their complete traces.
- [ ] Expand resumable machine-cycle execution beyond unprefixed `LD (nn),A`, `LD (nn),HL`, `LD (HL),n`, `LD (HL),r`, DD/FD `LD (nn),IX/IY`, ED `LD (nn),rr` stores, and matching `LD A,(BC/DE/nn)`, `LD HL,(nn)`, DD/FD `LD IX/IY,(nn)`, ED `LD rr,(nn)` loads, `LD r,(HL)`, `POP rr`, and DD/FD `POP IX/IY`. These paths now suspend after each completed M-cycle, preserve pending writes in serialized CPU state, and resume them exactly once after BUSACK release. Other opcodes still use instruction-boundary callback sampling; callback-driven WAIT sampling is now integrated with the resumable store path. The external bus-available `Tx` interval remains unconstrained time.
- [x] Validate IM 0 acknowledge/bus-vector behavior for supplied NOP, immediate-load, RST, and CALL opcodes; subsequent operand bytes use normal memory-read cycles.
- [x] Validate remaining IM 0 multi-byte/prefix timing cases and variant-specific timing limits; ED and repeated DD/FD prefix acknowledge cases, rated-clock conversion, and state round-trip are now covered.

## Prioritized peripheral implementation roadmap

The following is the current priority order for the historical peripheral/chip
work. Items already implemented remain listed so the roadmap does not lose the
requested priority context. A question mark denotes a part whose exact target
identity or useful emulator scope still needs primary-source confirmation.

1. **8206 / 8207 ECC** — implemented functional 8206 EDCU, documented timing metadata, logical 8207/8206 16-bit ECC, Intel Table 6 global syndrome decoding, and the documented 80286 interface-topology boundary; remaining priority is exact processor-cycle timing and target-specific ECC integration; the documented dual-port PSEL/PSEN logical switching boundary is now modeled.
2. **8210** — implemented logical TTL-to-MOS/high-voltage driver and a logical 8107A RAM boundary; remaining priority
   is target-specific address/data/clock wiring and analog timing/electrical behavior; 8107A refresh-address and per-row 2 ms deadline tracking are now modeled.
3. **8282 / 8283** — implemented standalone octal latches with documented AC timing metadata and an explicit 8086 ALE/data-bus application boundary; remaining priority is target-specific board wiring beyond the generic ALE latch path.
4. **8293** — implemented logical GPIB transceiver; documented
   open-collector/three-state selection, 48 mA sink capability, receiver
   thresholds/hysteresis, power-down leakage, and output release are now
   modeled. Remaining priority is board-specific IEEE-488 termination/power
   sequencing and target-specific 8291/8292 wiring.
5. **8295** — implemented functional dot-matrix printer controller. Documented
   printer-interface timing is now modeled from the Intel timing waveform
   boundary (6 MHz clock, print delay, solenoid setup/hold, motor hold, PFEED/PFM
   intervals). The 64-character 7×7 character-generator interface now uses a
   clearly marked generic 5×7 replacement font centered in seven 7-bit rows so
   display/printing consumers have useful glyph data. **The replacement font is
   not the original Intel 8295 mask ROM and must be replaced if an authoritative
   ROM dump or bitmap transcription is recovered.**
6. **4308** — implemented; remaining priority is documented MCS-4/40 topology
   reconstruction and exact bus/timing attachment.
7. **4316** — implemented standalone; remaining priority is documented
   4040/4289 memory-topology attachment.
8. **4702** — implemented standalone; remaining priority is documented
   4040/4289 standard-memory attachment and programming-timing evidence.
9. **8185** — implemented with direct 8085A multiplexed-bus ALE/address-latch
   attachment; remaining work is only board-specific address decoding or
   electrical timing if a documented target requires it.
10. **8218 / 8219** — implemented standalone; remaining priority is exact
    board-level arbitration/timing and target wiring.
11. **8226** — implemented standalone and paired 8080-side attachment; remaining priority is only board-specific use beyond the documented 8080 data-bus boundary.
12. **8256** — implemented; remaining priority is exact bus/serial timing and
    target wiring.
13. **8272** — implemented as logical Intel 8272/8272A and NEC µPD765A-compatible
    models; exact raw encoding, timing, electrical DMA and any silicon-specific
    differences remain evidence-driven follow-up work.
14. **8274** — implemented; WR2 DMA/interrupt mode selection, logical RX/TX DMA
    request state, documented vectored interrupt-acknowledge sequencing, and the
    published AC timing boundary are now modeled; remaining priority is exact
    serial bit-cell waveforms, electrical DMA handshake timing, and target wiring.
15. **8276** — implemented; remaining priority is exact raster/character timing and target display integration;
    the documented BRDY row-buffer request/load boundary is now modeled.
16. **8278** — implemented; logical full 128-key scan debounce, multiple-key
    error handling, special-function release reporting and 10 ms tone timing
    are now modeled; logical capacitive HYS/KCL sequencing and the 400 kHz detector
    sync boundary are now also modeled; remaining priority is exact analog detector
    behavior and display multiplex waveform timing.
17. **8202 / 8203 / 8207** — implemented functional models; the 8202 now models the documented Advanced Read with logical ALE/S1 read-request sampling mode boundary where REFRQ/ALE is repurposed and external transparent refresh requests are unavailable; remaining priority is exact electrical waveform reconstruction and 8207 processor/ECC timing; documented bank selection, interleave wait-state behavior, arbitration, and PSEL/PSEN switching boundaries are modeled.
18. **8291 / 8292** — implemented functional GPIB models; the 8291/8292 boundary now includes an explicit logical IEEE-488 three-wire DAV/NRFD/NDAC data-transfer handshake and preserves bus observers across reset. Remaining priority is exact 8041 firmware timing, target-specific DMA bus timing, and 8293 electrical wiring; the documented 8291 interrupt-status bit positions, BO/BI data-transfer flags, DMAI/DMAO request masks, and eight-register read/write map are now modeled.
19. **WD2001 / WD2001A / WD2002** — functional WD2001/WD2002 DES block model now implemented; remaining work is exact WD2001A revision identification, CPU/DMA pin/register mapping, and WD2002 separate clear/cipher-bus timing.
20. **AM9518 / Zilog Z8068 (Z-DEP)** — implemented the logical DES data-ciphering processor boundary, including ECB/CBC/8-bit CFB, separate encryption/decryption/master keys, key parity, and master/slave/key ports. Remaining work is exact command encoding, auxiliary-control timing, DMA/pipeline behavior, and target-specific 8085/Z8000 wiring.
21. **Motorola MC6545 / MC6845 family** — base MC6845 and explicit MC6845-1 / Type-1 model implemented; MC6545 has an explicit model identity. Remaining work is exact silicon AC timing and target display wiring.
22. **Motorola MC6847 / MC6847Y** — implemented the documented mode-selection, display-memory address, scanline/field timing, and explicit interlaced/non-interlaced model boundary. Remaining work is fuller video-output/character-ROM behavior and target wiring.
23. **Hitachi HD46505 / HD6845 family** — implemented explicit HD46505/HD6845R/HD6845S
    logical variants with documented R/S feature and display-clock differences.
    Remaining work is A/B speed-grade coverage, exact silicon timing, and target wiring.
24. **8250-family UART revisions/variants** — implemented explicit 8250, 8250A,
    and 8250B identity boundaries; remaining work is revision-specific interrupt,
    diagnostic, register-reset, and electrical timing detail; the 8250-B scratch-register
    boundary is now kept distinct from the 8250A family.
25. **16450 and revisions** — implemented an explicit 16450 one-byte-buffer model;
    remaining work is revision-specific timing/diagnostic detail.
26. **16550 / 16550A and revisions** — implemented original 16550 FIFO identity
    (including the documented unreliable FIFO distinction), corrected 16550A
    16-byte FIFO behavior, and 16550D identity; remaining work is exact
    revision-specific timing and diagnostic behavior.

**New/explicitly tracked parts:** 8210, 8282, 8283, 8293, 8295, 8206, WD2001,
WD2001A, WD2002, AM9518/Z8068, Motorola MC6545/MC6845, Motorola MC6847,
Hitachi HD46505/HD6845, 8250-family revisions, 16450 revisions, and
16550/16550A revisions.

## Work item PER-WD2001-001 — Western Digital WD2001 / WD2001A / WD2002 DES devices

- [x] Implement the documented 64-bit block / 56-bit key DES operation.
- [x] Preserve the WD2001 single-port versus WD2002 dual-port topology distinction.
- [x] Model documented key parity checking.
- [x] Model the documented 500 kHz / 2 MHz / 3 MHz clock grades and 98-clock transfer boundary.
- [ ] Identify and model the WD2001A revision separately from WD2001 where primary documentation establishes differences.
- [ ] Reconstruct the exact CPU/DMA command, pin, and bus timing interface.
- [ ] Model the WD2002 separate clear/cipher bus behavior at pin level.

Primary validation source: Western Digital 1983 Network Products Handbook, WD2001/WD2002 section. It documents 64-bit DES blocks, 56-bit keys, key parity checking, 28-pin single-port WD2001, 40-pin dual-port WD2002, and the three clock grades. [Western Digital 1983 Network Products Handbook]

## Work item PER-6845-001 — Motorola/Hitachi 6845-family CRTC research and implementation

- [x] Implement the base Motorola MC6845 19-register processor interface, including the indirect register selector and documented read/write accessibility.
- [x] Implement register-width masking for horizontal/vertical timing, interlace, raster, cursor, start-address, and light-pen registers.
- [x] Implement character-clock timing state, refresh-memory address generation, raster progression, display-enable boundary, sync state, cursor state, and light-pen address latching.
- [x] Add an explicit Motorola MC6545 model identity while retaining the common documented CRTC boundary.
- [x] Add regression tests for register accessibility, address generation, timing/frame boundaries, cursor/light-pen state, and MC6545 identity.
- [x] Add the Motorola MC6845-1 / Type-1 variant, including programmable vertical-sync width and one-character display-enable/cursor skew controls.
- [x] Add Hitachi HD46505/HD6845R/HD6845S variants and preserve documented R/S differences.
- [x] Add HD68A45/HD68B45 speed-grade identities with documented 1.5 MHz and 2.0 MHz bus-timing grades; preserve the R (3.0 MHz max display) versus S (3.7 MHz max display) boundary.
- [ ] Add target-specific CRTC integrations only after documented hardware is selected.
- [ ] Add machine-specific display integrations only after a documented target is selected.

## Work item PER-6847-001 — Motorola MC6847 Video Display Generator

- [x] Transcribe and model the documented mode-selection matrix, including four alphanumeric, two semigraphics, and eight graphics modes.
- [x] Model documented display resolutions, memory footprints, pixels-per-byte, and display-memory address generation.
- [x] Model the 228-clock scanline / 262-line field timing boundary and explicit MC6847 versus MC6847Y interlace identity.
- [x] Add regression coverage for mode selection, display addressing, byte decoding, scanline timing, and MC6847Y identity.
- [x] Add fuller character-generator/semigraphics pixel generation and the documented Y/R-Y/B-Y video-output boundary.
- [ ] Defer machine-specific memory/video wiring until a documented target system is selected.

## Work item PER-UART-001 — 8250 / 16450 / 16550 revision family

- [x] Audit the existing Intel8250 model against original 8250/8250A/16450/16550 documentation for the major revision boundaries.
- [x] Add explicit 8250, 8250A, and 8250B revision identities, including the scratch-register boundary.
- [x] Add the 16450 family as a distinct one-byte-buffer model boundary.
- [x] Add the original 16550 separately, retaining an explicit unreliable-FIFO identity rather than equating it to the corrected part.
- [x] Add 16550A functional 16-byte FIFO behavior and 16550D identity.
- [x] Add conformance tests distinguishing one-byte-buffer and FIFO model behavior.
- [x] Keep existing 8080/8085 8250 integration stable while adding these variant models.
- [x] Correct the 8250-B model boundary so it does not inherit the 8250A scratch register.
- [x] Add explicit INS82C50A and NS16C450 CMOS model identities, including the documented post-reset divisor-latch requirement.
- [x] Model the documented 8250/8250-B versus 8250A/16450 interrupt and TEMT behavioral boundaries.
- [x] Record the documented NS16550 versus NS16550AF IIR FIFO-identification distinction.
- [x] Add a comprehensive HTML model-by-model comparison table, including the CMOS variants and documented AC-timing differences.
- [x] Add TI TL16C550B/C as explicit later-16550-family variants.
- [x] Model TL16C550C automatic CTS transmit gating and FIFO-level RTS control.
- [ ] Refine remaining board-level diagnostic/interrupt-edge behavior and manufacturer-specific later-16550 timing differences from additional part-specific primary data sheets.

Linux's current 8250 driver distinguishes ns8250, ns16450, ns16550, and ns16550a, with the 16550A exposing a 16-byte FIFO; this is useful as a compatibility cross-check, not as a substitute for original silicon documentation. [Linux 8250 compatibility tables]

## Work item PER-8282-001 — Intel 8282 / 8283 octal latches

- [x] Model transparent-high STB behavior and high-to-low capture.
- [x] Model active-low OE and three-state output behavior.
- [x] Preserve 8282 non-inverting and 8283 inverting output identities.
- [x] Add documented AC timing metadata: input-to-output, STB-to-output, output enable/disable, setup/hold, and minimum STB-high time.
- [x] Add regression coverage for the documented timing metadata.
- [x] Add the documented 8086 ALE/data-bus application boundary: active ALE drives transparent STB and the trailing ALE edge captures the byte.

Validation: Intel 8282/8283 documentation specifies 300 pF output loading, 35/25 ns maximum input-to-output delay for 8282/8283, 55/45 ns maximum STB-to-output delay, 25 ns output-disable maximum, 10–50 ns output-enable timing, 0 ns minimum setup, 25 ns minimum input hold, and 15 ns minimum STB-high time. The emulator exposes these as metadata rather than imposing analog delays on the logical latch.

- [x] 8207 dual-port processor requests are internally queued per port; selected-port retention, Port-A-priority/most-recent arbitration, LOCK masking, and refresh-vs-processor arbitration boundaries are modeled from the September 1987 Intel 8207 arbitration rules. The logical PSEL/PSEN switching boundary is modeled; documented MUX/PSEL/PSEN and LOCK timing limits are modeled; analog MUX-switching transients remain deferred.

## Work item PER-8210-001 — Intel 8210 TTL-to-MOS and high-voltage clock driver

- [x] Model the four low-voltage driver enable pairs and three-input high-voltage driver logic.
- [x] Record Intel's documented 5/13/20 ns low-driver and 10/30/40 ns high-driver delay-plus-rise/fall limits.
- [x] Record the documented 200 pF / 350 pF test loads, input capacitance, 5 V / 12 V supply tolerances, and external 2N5057-class PNP requirement.
- [x] Add a standalone logical 8107A 4096 x 1-bit RAM model with 12-bit addressing, logical CE/CS/WE/DIN/DOUT behavior, 64-row refresh tracking, and the documented 2 ms refresh requirement.
- [x] Model A0-A5 refresh-address selection and retain a per-row refresh deadline across state save/load.
- [ ] Add target-specific 8107A address/data/clock wiring from an Intel memory-system schematic.
- [x] Record the documented DC input/output limits, source/sink-current limits, input leakage, and output clamp-diode protection as electrical metadata.
- [ ] Model board-level analog output current, clamp behavior, PNP transistor dynamics, and load-dependent rise/fall behavior when a sufficiently detailed target circuit is selected.

Validation: Intel 8210 and 8107A data-sheet boundaries were used for the logical driver/RAM model. The 8210 high-voltage output is explicitly treated as the logical 8107A CE/clock boundary; target-specific low-voltage address/data wiring and analog behavior remain deferred.

## Work item PER-8206-001 — Intel 8206 exact single-chip modified-Hamming matrix

- [x] Replace the equivalent extended-Hamming codec with the Intel Table 5
  modified-Hamming check-bit matrix for the 8-bit and 16-bit single-8206
  configurations.
- [x] Preserve Intel's master CB0/CB1 XNOR behavior and XOR behavior for the
  remaining check-bit rows.
- [x] Use the Table 5 syndrome columns to identify and correct single data-bit
  errors.
- [x] Add regression coverage for every data-bit syndrome in both 8-bit and
  16-bit modes and retain double-bit detection coverage.
- [x] Add the documented 8206 master/slave partial-parity signal-flow boundary.
- [x] Model the documented external XOR depth for 2/3/4-5 chip cascades.
- [x] Expose the documented 32/48/64/80-bit 16-bit-8206 cascade widths and distinguish the master contribution from the external slave XOR tree.
- [x] Model the documented slave POS0/POS1 assignments and the NSL0/NSL1 total-slave configuration boundary.
- [x] Transcribe and independently validate Intel Table 6 global syndrome decoding for the documented 80-bit system.
- [x] Implement the exact aggregate 32/48/64/80-bit check generation using the Intel Table 6 syndrome columns, which are explicitly documented as the Table 5 syndrome representation; validate it against every documented single-data-bit syndrome.
- [x] Add documented 8206/8206-1 detection and correction delay metadata.
- [x] Account for the documented 0/1/2 external XOR levels for 2/3/4-5-chip
  cascaded timing through a configurable XOR-gate delay.
- [x] Integrate the 67 ns propagation boundary with the 8207 ECC memory-cycle model and expose clock-period conversion for processor/bus integration.

Validation: Intel September 1987 Table 5 and its explicitly documented Table 6
syndrome representation are used for the single-chip and aggregate code.
Processor-cycle timing and target-specific ECC wiring remain deferred.

## Work item PER-8207-001 — Intel 8207 / 8206 ECC memory boundary

- [x] Add an explicit 8207 ECC enable/configuration boundary using a 16-bit 8206.
- [x] Store the six generated check bits separately from the byte-addressable DRAM data.
- [x] Support ECC full-word writes and write-zero initialization.
- [x] Support ECC reads with single-bit correction and optional transparent scrub/write-back.
- [x] Add deterministic data-bit error injection for regression and board-testing models.
- [x] Serialize ECC data, controller state, and the last ECC result.
- [x] Model the documented one additional bus wait state for ECC-protected memory and the 67 ns maximum 8206 propagation boundary.
- [x] Expose conversion of the 67 ns boundary into whole processor clock periods without forcing a CPU-specific clock into the standalone 8207 model.
- [x] Expose the 8206 master/slave PPI/PPO signal-flow boundary through a reusable cascade model.
- [x] Model the documented external XOR tree as a slave-only combination feeding the master.
- [x] Add the September 1987 AC timing limits for read, partial-parity, syndrome, correction, write, and control paths.
- [x] Add the documented Table 6 aggregate syndrome decoder and global single-data-bit correction mapping.
- [x] Replace logical cascade check-bit generation with the exact global 32/48/64/80-bit code represented by Intel Table 5/Table 6.

Validation: Intel's September 1987 8207 documentation identifies the 8206 ERROR/CE inputs, WZ and R/W control signals, and ECC memory configuration; the current implementation deliberately stops at the documented logical 16-bit ECC boundary rather than claiming exact processor-cycle timing.

## Work item PER-8206-002 — Intel 8206 propagation timing metadata

- [x] Add Intel 8206 and 8206-1 documented maximum detection delays (42 ns / 35 ns).
- [x] Add Intel 8206 and 8206-1 documented maximum correction delays (67 ns / 55 ns).
- [x] Model the documented external XOR depth: none for 1-2 chips, one level for 3 chips, and two levels for 4-5 chips.
- [x] Add regression coverage and state compatibility for the 8206 speed-grade selection.
- [x] Connect the documented 67 ns ECC delay to the 8207 controller's one-wait-state access boundary.

Validation: Intel September 1987 8206 timing specifications and multi-chip XOR-level rules used as the source.

## Work item MEM-PROM-001 — Intel 8604 and 8702A PROMs

- [x] Add standalone `Intel8604` 512 × 8 non-erasable PROM model.
- [x] Add standalone `Intel8702A` 256 × 8 UV-erasable PROM model.
- [x] Model explicit programming as a device-programmer operation rather than a CPU-bus write.
- [x] Add state serialization and selected/read-data boundaries.
- [x] Synchronize the peripheral Markdown and HTML reference inventories.
- [x] Add dedicated regression coverage.
- [ ] Reconstruct target-specific PROM socket/address-decoder wiring where historical machine documentation warrants it.

Validation: dedicated PROM tests pass; full-suite validation performed for this release.

## Completed foundation

- [x] Intel 4004 implementation and exhaustive conformance
- [x] Intel 4040 implementation and hardening
- [x] Intel 8008 implementation, timing, READY, WAIT, HALT, and interrupt work
- [x] Shared debugger, breakpoints/watchpoints, stepping, disassembly, and trace
- [x] 4004 and 4040 disassemblers in `emulator.debug` (4040 extension instructions, same-page `JCN`/`ISZ` targets, assembler-compatible operand syntax, round-trip tested against the assembler for every opcode)
- [x] Assembler: full-address labels for 4004/4040 `JCN`, `ISZ`, `JUN` and `JMS` (a page offset up to `0FFH` still works; a full address must lie in the page of the following instruction, or the 4 KiB bank for `JUN`/`JMS`)
- [x] Disassemblers, assemblers and instruction tables for the 8080, 8085 and Z80, cross-checked against the cores (lengths for every form, register/ALU/condition/indexed encodings by execution); the 8008 disassembler now uses assembler syntax
- [x] GUI support for the 8080, 8085 and Z80 (the Z80 runs in a `GenericMachine` with 64 KiB of RAM through `Z80MemoryIOBus`; no Z80 machine class), with the teletype console mapped onto I/O ports
- [x] Z80 machine class for a documented CP/M system (`Z80CPMMachine` in `emulator/machines/z80.py`, used by the workbench)
- [x] GUI-001 — Workbench READY/WAIT controls, interrupt opcode/vector controls, and per-T-state bus-trace views for the 8080, 8085 and Z80; Z80 maskable interrupt request control
- [x] GUI-002 — Export the active loaded/assembled program as binary or raw paper-tape image; retain physical punch-buffer export
- [x] `CPU-8080-001` — Treat undocumented 8080 opcodes `CB`, `D9`, `DD`, `ED` and `FD` as `JMP`, `RET` and `CALL` aliases; retain one-byte NOP behavior for all twelve undocumented bytes on the 8085, including in its timed execution path.
- [x] `CPU-8080-002` — Add an independent 8080 reference model and differential tests (every opcode, exhaustive ALU/`DAA`/`INR`/`DCR`/rotate flag sweeps and a 40,000-step lockstep) for the 8080 and 8085 cores; they found and fixed the `DCR`, `SUB`/`SBB`/`CMP`, `ANA`/`ANI` and `DAA` defects. See `docs/validation-8080-reference-model.md`.
- [x] `CPU-8080-003` — Share one CP/M runner between the 8080 and 8085 historical harnesses with partial results at the instruction limit, progress and output callbacks, T-state counting, JSON checkpoint/resume, `scripts/run_com.py` and a scheduled workflow. `CPUTEST.COM` now passes on the 8080 core and reproduces the 255,653,383-cycle reference total. See `docs/validation-historical-run-tooling.md`.
- [x] `BUS-MCS80-002` — Skip per-access transaction objects, the per-step timing observer and the unused timing event when nothing is observing; about 2.1 times faster on `CPUTEST.COM` with identical results. See `docs/bus-mcs80-unobserved-fast-path.md`.
- [ ] `CPU-8080-004` — Run the remaining 23 `8080EXM.COM` groups and record the results (the `dad` and `daa` groups pass; see `docs/validation-8080-historical-software.md`).
- [x] `CPU-Z80-004` — Add ZEXDOC/ZEXALL to `cpu_tests/ZEXALL`, run the Z80 through the shared CP/M runner (`historical_z80.py`, `--cpu z80`) and add `scripts/exerciser_subset.py`; 35 ZEXDOC groups and 7 ZEXALL groups pass, and ZEXALL found and fixed a Z80 `DAA` defect after subtractions. See `docs/validation-z80-historical-software.md`.
- [ ] `CPU-Z80-005` — Run the remaining 32 ZEXDOC groups and 60 ZEXALL groups (the undocumented X/Y flag bits are the likeliest to differ) and investigate any CRC mismatch.
- [x] `CPU-8008-001` — Complete byte-for-byte 8008 disassembly/assembler round trips for `RST`, `INP`, `OUT`, register `INC`/`DEC`, and alternate `HLT`/`RET`/`JMP`/`CAL` encodings
- [x] PyQt6 GUI workbench and CPU/source/debugger integration
- [x] 4004/4040/8008 serial console and external serial adapter
- [x] ASR-33-style paper tape reader/punch
- [x] Cassette subsystem, waveform support, and GUI integration
- [x] Portable JSON/Base64 project state and deterministic replay
- [x] Unified CPU/bus/device timing and deterministic wait states
- [x] Historical compatibility/regression test coverage for the implemented CPUs

## Historical workstream H5 — cleanup and infrastructure

All Phase 5 implementation work is complete.

- [x] Paper-tape format and ASR-33 cleanup
- [x] Cassette subsystem and waveform fidelity
- [x] Portability / endianness audit
- [x] CPU timing audit
- [x] Memory/device timing
- [x] Unified timing model
- [x] Documentation set
- [x] Deterministic replay
- [x] Historical compatibility tests
- [x] Final architecture audit

Deferred Phase 5 follow-ups:

- [x] GUI paper-tape hex/ASCII inspector
- [x] Additional application-specific historical tape codecs where evidence justifies them

## Historical workstream H6 — CPU hardening and execution control

- [x] 6-1 Intel 4004 cycle accuracy and timing regression coverage
- [x] 6-2 Intel 4040 cycle accuracy, interrupt/HALT timing, and delayed bank switching
- [x] 6-3 Pause/continue, step-over/out, run-to-cursor, and unified breakpoint/watchpoint model
- [x] Qt6 compatibility fixes from supplied GUI error logs

## Historical workstream H7 — serial architecture and endpoints

- [x] 7-1 Interchangeable byte-oriented serial endpoint contract
- [x] 7-1 Deterministic virtual and logging endpoints
- [x] 7-1 Intel 8251/8251A asynchronous USART core
- [x] 7-2 Configurable 8251/8251A integration with the 8008 bus
- [x] 7-3 Intel 8253 baud-clock integration and Intellec-style 16X validation
- [x] 7-4 Host serial and TCP serial endpoints
- [x] 7-4 Endpoint lifecycle/state serialization and replay coverage
- [x] 7-5 Standalone Intel 8250 UART core and unit-level conformance coverage

### Phase 7 deferred

- [x] 8250 integration into a machine configuration
- [x] 8250 8080 bus/interrupt integration plumbing
- [x] 8250 integration testing against an 8080 system
- [x] 8250 integration testing against an 8085 system
- [x] Standalone Intel 8212 primitive parallel/latch core

The 8250 is deliberately not wired into the 8008. The 8250 is a later UART
and the project will gain more historically meaningful integration points when
8080/8085 machines exist.

## Historical workstream H8 — serial integration after 8080/8085 plumbing

Status note: the 8250 and 8251/8251A bus/interrupt connection items below were
previously left unchecked even though their implementation and integration
validation were completed in historical workstream. The entries are synchronized here;
the remaining items still require machine-specific historical evidence or
end-to-end validation.

- [x] Select historically justified 8080/8085 serial machine configurations
  - [x] Phase 8: Intel iSBC 80/10B (8080A/8251A) and iSBC 80/30 (8085A/8251A/8253) profiles with documented I/O mappings
- [x] Connect 8250 to those system buses and interrupt paths
  - [x] 10-43/10-48 configurable 8250 bus mapping, 8080/8085 interrupt routing, and integration validation
- [x] Connect 8251/8251A to historically justified 8080/8085 configurations
  - [x] 10-45/10-46 configurable 8251/8251A bus mapping, TXRDY/RXRDY interrupt routing, and 8080/8085 integration validation
- [x] Connect 8253 baud generation where documented by the target machine
  - [x] Phase 8: iSBC 80/30 PIT Counter 2 at DC-DF drives the 8251 baud clock
- [x] End-to-end deterministic serial replay on those machines
  - [x] Phase 8: deterministic 8251 external-input replay validated on both selected machines
- [x] Historical software/monitor compatibility tests for the selected systems
  - [x] Phase 8: documented 8251 initialization, RXRDY polling, input, and output sequences exercised on both selected machines

## Historical workstream H9 — historical early-Intel peripheral expansion

- [x] Integrate the standalone Intel 8212 into a historically documented target machine
  - [x] Intel 8080 reference 8212/8214 eight-level I/O and interrupt configuration
  - [x] Eight input 8212 ports, eight output 8212 ports, and interrupt-vector latch integration
  - [x] 8214 priority routing and 8080 RST-vector interrupt delivery
- [x] Additional early-Intel peripherals where both evidence and machine integration warrant them
  - [x] Integrate the Intel 8214 priority interrupt controller alongside the 8212 reference configuration
- [x] Add Intel 8254 Programmable Interval Timer (PIT) support where historically justified
  - [x] 8254-compatible three-counter register interface and 8253-compatible timing modes
  - [x] Count-latch/readback support used by historical software
- [x] Add Intel 8255 Programmable Peripheral Interface (PPI) support where historically justified
  - [x] Ports A/B/C, mode-control register, and Port C bit set/reset
  - [x] Mode 0 direction semantics plus mode 1/2 configuration state
- [x] Add Intel 8259 Programmable Interrupt Controller (PIC) support where historically justified
  - [x] IRR/IMR/ISR, initialization words, masking, priority, EOI, and 8080 RST-vector delivery
- [x] Add Intel 8237 DMA Controller support where historically justified
  - [x] Four-channel address/count programming, masking, requests, flip-flop, and transfer callbacks
- [x] Add Intel 8257 DMA Controller support where historically justified
  - [x] Four-channel 8257-compatible register/control surface using the shared DMA engine

## Historical implementation records

### Historical work item H10-73

- [x] Formalize the shared MCS-80/85 planning, commitment, and replay transaction boundary
- [x] Preserve `_8080PlanningBus` / `_8080ReplayBus` compatibility names
- [x] Validate replay addresses/ports and write values

### CPUs

- [x] Intel 8080 CPU implementation
  - [x] 10-1 establish the 8080 register/flag state model and generic bus boundary
  - [x] 10-1 implement the initial data-path instruction slice: MOV/MVI, LXI/INX/DCX, INR/DCR, ALU/compare, rotates, HLT, DI/EI, and state serialization
  - [x] 10-2 complete the remaining functional instruction families, including direct/pair-indirect memory access, DAA/miscellaneous accumulator operations, stack/register-pair operations, control-flow operations, I/O, and full opcode dispatch coverage
  - [x] 10-3 implement functional interrupt acceptance, EI delay semantics, interrupt wake-up from HLT, and restart/call entry
  - [x] 10-3 complete exhaustive stack/control-flow conformance and validation
- [x] Intel 8080 cycle-accurate timing and bus-state model
  - [x] 10-4 establish 8080 machine-cycle taxonomy and documented instruction state/cycle metadata
  - [x] 10-5 implement per-T-state execution, READY/WAIT handling, and bus/control signalling
    - [x] 10-5 establish the T-state event model, documented status-byte encoding, and control-signal vocabulary
    - [x] 10-5 implement T1/T2/TW/T3/T4/T5 trace generation with READY-driven wait-state insertion
    - [x] 10-5 bind atomic instruction execution to observed memory/I/O transactions in the T-state trace
    - [x] 10-54 close native per-T-state execution coverage across all 256 8080 opcodes, including undocumented one-byte NOPs
  - [x] 10-6 establish stateful T-state stepping with T3 transaction execution and deferred architectural commit
  - [x] 10-7 make READY/TW progression persistent across individual T-state calls and bus READY state
  - [x] 10-8 replace the planning/replay bridge with true per-T-state architectural execution
    - [x] 10-8 convert NOP/MOV/MVI to native T-state micro-operations
    - [x] 10-10 expand native T-state execution to INR/DCR and register/memory/immediate ALU operations
    - [x] 10-11 expand native T-state execution to register-pair, pair-indirect, and direct-memory instructions (LXI/INX/DCX/STAX/LDAX/LDA/STA/LHLD/SHLD)
    - [x] 10-12 expand native T-state execution to DAD/PCHL/SPHL/XCHG and preserve their documented flag/control behavior
    - [x] 10-13 expand native T-state execution to PUSH/POP/XTHL, including stack bus cycles and PSW handling
    - [x] 10-14 expand native T-state execution to JMP/Jcc, CALL/Ccc, RET/Rcc, and RST, including conditional timing and stack control-flow cycles
    - [x] 10-15 expand native T-state execution to IN/OUT and DI/EI, including I/O machine cycles and interrupt-enable state changes
    - [x] 10-16 expand native T-state execution to RLC/RRC/RAL/RAR, DAA, CMA, STC, and CMC, including four-state timing and flag behavior
    - [x] 10-17 implement native HLT timing/state entry and interrupt-acknowledge entry for supplied RST/CALL instructions
    - [x] 10-18 implement native HOLD/HLDA bus ownership, READY/TW recognition, release/resume, and HALT interaction
    - [x] 10-19 refine HOLD/HLDA acknowledgement to the documented T3/read and post-T3/write boundaries, with regression coverage for bus-cycle classes
    - [x] 10-20 complete HOLD internal T4/T5 processing before bus ownership is fully suspended, with regression coverage for long read/stack cycles
    - [x] 10-21 expose HLDA/bus-floating state in the native timing trace and make HOLD release an explicit non-replaying transition
    - [x] 10-22 exhaustively validate all 256 native opcode T-state counts and correct DBIN/WRITE T3 control signalling
    - [x] 10-23 implement external RESET timing, control-state clearing, and preservation of working registers/flags
    - [x] 10-24 validate RESET/HOLD/INT arbitration and prevent interrupt acceptance while HLDA is active
    - [x] 10-25 handle external RESET asserted during native timed execution, aborting the current instruction without replaying completed bus transactions
    - [x] 10-26 validate native status-word decoding and RESET/HALT/INT/control-signal trace invariants
    - [x] 10-27 validate cross-combinations of READY/WAIT, HOLD/HLDA, RESET, HALT, and INT without replaying completed bus transactions
    - [x] 10-28 audit the complete machine-cycle sequence and T1 status/SYNC trace for all 8080 opcodes and both conditional control-flow paths
    - [x] 10-29 perform the final substantial READY/WAIT, HOLD/HLDA, RESET, HALT, and interrupt boundary audit without replaying completed bus transactions
    - [x] 10-30 perform the final 8080 timing/status/control conformance audit and close remaining edge-case coverage
- [x] Intel 8085 CPU implementation
  - [x] 10-31 establish the 8085 register/state model by reusing the 8080 core, and add SIM/RIM, serial I/O, and the five-input interrupt system
- [x] Intel 8085 cycle-accurate timing and bus-state model
  - [x] 10-55 audit and close the remaining 8085 cycle-accurate execution/bus-model boundary after the completed 8080 native-T-state work
  - [x] 10-32 establish the 8085 timing-event model with IO/M, S1/S0, ALE, RD/WR, INTA, and native SIM/RIM/RESET timing sessions
  - [x] 10-33 implement documented 8085-specific instruction state counts, including conditional fetch optimization and extended internal states
  - [x] 10-34 implement native 8085 ordinary bus cycles with ALE, multiplexed AD0-AD7 address/data phases, A8-A15 address visibility, RD/WR timing, and READY wait states
  - [x] 10-35 implement native 8085 HOLD/HLDA bus ownership and floating-bus release/resume behavior
  - [x] 10-36 implement native 8085 interrupt-acknowledge and RESET timing, including vectored interrupts and INTR-supplied RST/CALL entry
  - [x] 10-37 perform the final exhaustive 8085 timing/control conformance audit and close remaining bus-state edge cases

### Arithmetic processors

- [x] Intel 8231 / 8231A APU
  - [x] 10-38 standalone command/data stack, status, READY, END/SVREQ, arithmetic, conversion, and serialization model
- [x] AMD Am9511A compatibility/reference behavior for the 8231/8231A class
  - [x] 10-39 establish the AMD reference name as a shared 8231A behavior model, correct the documented status-bit positions and floating-point format, and add reference-format conformance coverage
- [x] Intel 8232 FPU
  - [x] 10-40 implement the standalone 8232/8232-8 stack, IEEE-format arithmetic, command/status interface, READY/END/SVREQ/ERROR handshaking, representative execution timing, and serialization
- [x] AMD Am9512 compatibility/reference behavior for the 8232 class
  - [x] 10-41 establish the Am9512 as the AMD reference model for the 8232 command/status/IEEE-format behavior, including the 2 MHz and 3 MHz speed grades and conformance coverage
- [x] Intel 8294 / 8294A
  - [x] 10-42 implement the 8294/8294A DES data-encryption/decryption unit, 56-bit key entry/parity checking, 64-bit block conversion, status/control interface, user output port, and serialization

### Peripheral integration

- [x] 8250 integration with historically justified 8080 systems
  - [x] 10-43 establish configurable eight-port 8250 mapping, 8080 interrupt request plumbing, serial endpoint routing, and deterministic machine/state integration
- [x] 8250 integration with historically justified 8085 systems
  - [x] 10-48 validate 8250 TX/RX interrupt routing, IER masking, 8085 INTR acceptance, and state preservation
- [x] 8251/8251A integration with historically justified 8080 systems
  - [x] 10-45 establish configurable two-port mapping, TXRDY/RXRDY board-level interrupt routing, serial endpoint reuse, and 8080 interrupt integration
- [x] 8251/8251A integration with historically justified 8085 systems
  - [x] 10-46 establish configurable two-port mapping, TXRDY/RXRDY routing to 8085 INTR, configurable interrupt opcode, and 8085-specific integration/state coverage
- [x] Appropriate interrupt, timer, bus, and I/O plumbing for selected machines
  - [x] 10-47 integrate the existing 8253 through the MCS-80/85 I/O bus with optional timer-output interrupt routing and machine-state coverage

### Validation

- [ ] 8080 historical software/conformance validation
  - [x] 10-56 add reusable CP/M COM harness and historical 8080 validation manifest
  - [x] 10-56 add optional execution checks for TST8080, 8080PRE, CPUTEST, and 8080EXM when external test media is supplied
  - [ ] 10-56 USER ACTION: supply/run the historical binaries and record the actual execution results (partial: TST8080, 8080PRE and CPUTEST have been run on the emulator and pass; 8080EXM is still outstanding, see docs/validation-8080-historical-software.md)
- [x] 8080 cycle/bus timing validation
  - [x] 10-51 independent opcode timing, machine-cycle, status/control, and conditional-path validation
- [ ] 8085 historical software/conformance validation
  - [x] 10-57 add reusable CP/M COM harness and historical 8080/8085 validation manifest
  - [x] 10-57 add optional execution checks for TST8080, CPUTEST, and 8080EXM when external test media is supplied
  - [ ] 10-57 USER ACTION: supply/run the historical binaries and record the actual 8085 execution results (partial: TST8080 and 8080PRE pass; CPUTEST has not been run to completion, and the 8085 core is known to diverge from the 8080 reference at ANA/ANI auxiliary carry, see docs/validation-8085-historical-software.md; 8080EXM is outstanding)
  - [x] 10-58 validate SIM/RIM, SID/SOD, and basic 8085 interrupt behavior against independent evidence
  - [x] 10-59 close software-side HOLD/HLDA boundary sequencing and bus-release regression coverage
  - [x] 10-67 persist common MCS-80/85 READY/HOLD/RESET bus-control state across machine save/load and reset
  - [x] 10-68 expose shared MCS-80 READY/HOLD/RESET/wait-state controls through a machine-layer API
  - [x] 10-69 close the integrated MCS-80/85 I/O peek/transaction boundary used by timed execution
  - [ ] 10-59 compare INTR/INTA and interrupt/READY/HOLD boundary timing against independent hardware traces
- [x] 8085 cycle/bus timing validation
- [x] Arithmetic-processor reference/conformance tests
  - [x] 10-52 independent 8231/Am9511A and 8232/Am9512 reference-format, arithmetic, status, handshake, and published-timing conformance validation
- [x] Integrated CPU/peripheral timing and compatibility validation
  - [x] 10-53 MCS-80/85 timed CPU integration with 8250, 8251/8251A, and 8253 peripheral timing, interrupt, multi-device, and state-preservation validation

### Historical work item H10-86 — Intel 4101 static RAM

- [x] Add standalone Intel 4101 256 × 4 static RAM model
- [x] Model separate data input/output behavior
- [x] Model CE1/CE2 selection, R/W control, and output-disable/high-impedance behavior
- [x] Add state save/load and non-consuming memory inspection
- [x] Add dedicated 4101 regression coverage
- [x] Update peripheral reference and phase documentation
- [x] Keep 4289/4040 machine wiring deferred until the documented standard-memory topology is reconstructed

### Historical work item H10-87 — Intel 4207 / 4209 / 4211 MCS-40 GPI/O

- [x] Add shared four-port functional GPI/O core for the 4207/4209/4211 family
- [x] Add Intel 4207 with 8-bit data output, 4-bit control output, and 4-bit status input
- [x] Add Intel 4209 with 8-bit strobed data input, 4-bit control output, and 4-bit status input
- [x] Add Intel 4211 with 8-bit strobed data input and 8-bit data output
- [x] Model SRC port selection and logical RDR/WRR behavior
- [x] Model 4207 CLR output clearing and 4209/4211 CLR/LD input latching
- [x] Add reset, state save/load, and non-consuming inspection
- [x] Add dedicated regression coverage for all three variants
- [x] Update peripheral reference and phase documentation
- [x] Keep CPU X2/CM timing and machine wiring deferred until the documented MCS-40 bus topology is reconstructed

### Historical work item H10-118 — Intel 4265 MCS-4 mode-12 attachment

- [x] Attach `Intel4265` to the 4004/4040 MCS-4 instruction path for mode 12
- [x] Route WMP to the 4265 mode selector when attached
- [x] Route WRM/RDM/SBM/ADM through the 4265 mode-12 memory window
- [x] Route RD0-RD3/WR0-WR3 through the 4265 external page selector
- [x] Preserve attached 4265 state through machine save/load
- [x] Add dedicated 4004/4040 integration regression coverage
- [x] **Functional mode matrix:** Reconstruct the documented 14-mode port direction/buffering matrix from Intel primary documentation; electrical CM/X2 timing remains separate deferred work.

### Historical work item H10-88 — Intel 4265 programmable general-purpose I/O

- [x] Add standalone `Intel4265` device model
- [x] Accept all 14 documented WMP-selected operating-mode values
- [x] Provide four selectable 4-bit logical I/O ports and stateful latches
- [x] Provide explicit mode-12 256-nibble external-memory interface behavior
- [x] Provide input-strobe, output-strobe, state save/load, reset, and non-consuming inspection
- [x] Add dedicated 4265 regression coverage
- [x] Update peripheral reference and phase documentation
- [x] Correct stale 4207/4209/4211 implementation checklist entries
- [x] Model the documented two-bit external page select for mode 12 with 1024-nibble backing memory
- [x] Reconstruct the documented functional direction/buffering matrix for all 14 modes from Intel primary documentation.
- [ ] Attach the remaining 4265 non-mode-12 functions to the 4040/MCS-40 bus after their exact CM/X2 handshake timing and target topology are reconstructed

### Historical work item H10-106 — Intel 4308 MCS-40 ROM/I/O

- [x] Add standalone `Intel4308` 1024 × 8 mask-ROM model.
- [x] Model the four-bit I/O function with configurable per-line input/output options.
- [x] Model configurable input inversion and output inversion at the logical pin boundary.
- [x] Model the optional buffered-input latch controlled by the common strobe.
- [x] Model the optional output-clear behavior associated with the common CL/LD/strobe function.
- [x] Add package/chip-select configuration without inventing machine-level address decoding.
- [x] Add non-consuming inspection, reset, save/load, and dedicated regression coverage.
- [x] Update the Markdown and HTML peripheral references.
- [x] Attach 4308 devices to the reconstructed logical 4040/MCS-40 ROM/I/O topology.

Validation: dedicated 4308 tests and full-suite validation recorded for version 0.95.12.

### Historical work item H10-108 — Intel 4702A MCS-40 EPROM

- [x] Add standalone `Intel4702` 256 × 8 UV-EPROM model.
- [x] Model three-state chip-select behavior and OR-tie-compatible output drive.
- [x] Model explicit programming enable and one-way EPROM bit programming.
- [x] Model complete-device UV erase as an emulator-level operation.
- [x] Add reset, state save/load, non-consuming inspection, and dedicated regression coverage.
- [x] Update the Markdown and HTML peripheral references.
- [x] Model the documented Intellec 4/MOD 40 programmer-level 4702A timing sequence (3.25 ms cycle, 15 ms cycle interval, 32 cycles/location).
- [ ] Model exact programming-voltage waveforms only when an analog programmer target is selected.
- [x] Attach 4702A devices to the reconstructed logical 4040/4289 standard-memory topology; external TTL-decoder propagation delay remains deferred.

Validation: 4702A standalone and programmer-timing regression coverage is maintained in `tests/test_4702.py`; voltage waveform modeling remains intentionally deferred.

### Historical work item H10-107 — Intel 4316 MCS-40 static ROM

- [x] Add standalone `Intel4316` 2048 × 8 mask-ROM model.
- [x] Model the three mask-programmable chip-select active polarities.
- [x] Model selected output drive and high-impedance deselection for OR-tie expansion.
- [x] Add reset, state save/load, non-consuming inspection, and dedicated regression coverage.
- [x] Update the Markdown and HTML peripheral references.
- [x] Attach 4316 devices to the reconstructed logical 4040/4289 standard-memory topology; external chip-select decoder timing remains deferred.

Validation: **5 dedicated 4316 tests passed; full-suite validation recorded for version 0.95.13**.

### Historical work item H10-110 — Intel 4289 pin-level interface boundary

- [x] Expose logical CPU-side D0-D3, OPR, OPA, clock, SYNC, CM, and RESET inputs
- [x] Expose decoded A0-A7/C0-C3, I/O data, IN, OUT, PM, and F/L outputs
- [x] Preserve the pin-level state through save/load without introducing phase timing
- [x] Add dedicated regression coverage
- [x] Update peripheral references and phase documentation
- [x] Attach the pin-level interface to the existing phase-accurate 4040 X1/X2/X3 timing events through a machine timing adapter
- [ ] Reconstruct exact analog/electrical X1/X2/X3 waveform levels, propagation delays, and negative-voltage timing

### Historical work item H10-113 — Intel 4004/4040 WPM programmable-memory bus extension

- [x] Add a functional external program-memory write path for WPM without modifying mask-ROM/program image storage.
- [x] Model the 4289-style external page selection used while C0-C3 are forced high during WPM.
- [x] Alternate lower/upper nibble writes for successive WPM operations.
- [x] Add dedicated 4004 and 4040 regression coverage.
- [x] Keep phase-level X1/X2/X3 write-strobe timing and physical machine wiring deferred.

Validation: dedicated WPM tests and full-suite validation recorded for version 0.95.20.

### Historical work item H10-112 — Intel 4289 program-memory chip-select boundary

- [x] Force C0-C3 to `1111` during RPM/WPM as documented by Intel.
- [x] Preserve the normal C0-C3 decoded page value outside program-memory operations.
- [x] Document F/L polarity explicitly: high selects the first/lower half-byte; low selects the last/upper half-byte.
- [x] Add regression coverage for RPM and WPM chip-select behavior.
- [x] Keep external page decoding and full X1/X2/X3 timing deferred.

Validation: **2 dedicated boundary assertions passed; full-suite validation recorded for version 0.95.19**.

### Historical work item H10-111 — Intel 4289 RPM F/L half-byte sequencing

- [x] Correct the MCS-40 bus RPM path to honor the documented 4289 F/L state.
- [x] Return the low four bits first after reset, then the high four bits on the next RPM.
- [x] Toggle the modeled F/L state after each RPM operation.
- [x] Preserve the 4040 ROM-bank selection while applying the half-byte sequencing.
- [x] Add regression coverage using consecutive RPM instructions against one program byte.
- [x] Keep full X1/X2/X3 electrical timing and physical 4289 wiring deferred.

Validation: **5 dedicated RPM/F-L assertions passed; full-suite validation recorded for version 0.95.19**.

### Historical work item H10-89 — Intel 4269 programmable keyboard/display

- [x] Add standalone `Intel4269` functional device model
- [x] Model seven logical CPU-visible four-bit ports
- [x] Model an eight-entry keyboard character FIFO and interrupt indication
- [x] Model 8×8 keyboard and sensor matrix state with deterministic debounce/scan behavior
- [x] Model 128-element display storage and documented display organizations
- [x] Add encoded keyboard input path, display load/read helpers, reset, and state save/load
- [x] Add non-consuming inspection and dedicated regression coverage
- [x] Update peripheral reference and phase documentation
- [x] Keep encoded keyboard input separate from matrix scanning and distinguish keyboard versus sensor scan modes
- [x] Reconstruct the documented 4269 WRO software input/output mode encoding from primary documentation
- [x] Implement the documented mode-independent WR3 keyboard/display clear and blanking operation
  - [ ] Reconstruct exact CM/X2 electrical timing
- [x] Attach 4269 to the reconstructed logical 4040/MCS-40 CM-RAM topology at fixed RAM address #1
- [x] Route documented 4269 WRO/WR1/WR2/WRM/WMP/ROM/RD3/ADM/SBM and keyboard FIFO I/O boundaries through the selected device
- [x] Preserve attached 4269 state through machine save/load and add MCS-4/MCS-40 attachment regression coverage

## Teletype family expansion

- [x] Genericize the ASR-33 terminal endpoint into a reusable Teletype model/profile layer
  - [x] ASR-32 and ASR-42 five-level ITA2/Baudot support
  - [x] ASR-33, ASR-35, ASR-37, ASR-38, and ASR-43 ASCII profiles, plus the buffered Model 43 BSR profile
  - [x] Model-specific baud-rate, paper-tape, case, column, and character-rate metadata
  - [x] Correct model-specific baud choices, preserve fractional rates, and distinguish basic Model 43 ASR from buffered Model 43 BSR
  - [x] Shared non-UI endpoint API and state serialization
  - [x] GUI model/baud selection without moving terminal behavior into Qt
  - [x] Generic paper-tape reader/punch transport using the selected terminal profile

## Design rule for future phases

Standalone peripheral cores may be implemented before the CPU family that makes
them historically useful, provided their interfaces remain generic and they do
not invent a machine mapping. Machine plumbing, interrupt wiring, and
historical integration tests should wait until the relevant 8080/8085 platform
exists and the target hardware evidence has been established.

### Historical work item H10-70 — MCS-80/85 bus/device inspection boundary

- [x] Require an explicit non-consuming device `peek()` for integrated I/O planning.
- [x] Add non-consuming peeks to RAM/ROM and the currently integrated 8250/8251/8253 paths.
- [x] Add regression coverage proving queued serial input and modem status are not consumed by planning.
- [x] Audit remaining peripheral adapters for explicit non-consuming peek semantics before using them as timed I/O targets.
- [x] Extend the same inspection audit to any newly added MCS-80/85 peripheral devices before mapping them into timed I/O machines.
- [x] 10-72 make `MemoryBus.peek()` use the explicit device-level non-consuming `peek()` contract.
- [x] 10-72 make program/I/O peeks explicit members of the 8080 timed bus protocol.
- [x] 10-73 formalize the shared MCS-80/85 transaction plan and separate planning, commitment, and replay.
- [x] 10-74 add a reusable stateful MCS-80/85 transaction commitment session and route the 8080 timed executor through it.

### Historical work item H10-75 — Common MCS-80/85 machine-cycle abstraction

- [x] Add common semantic machine-cycle and T-state taxonomy.
- [x] Map 8080 and 8085 timing taxonomies into the common layer.
- [x] Keep CPU-specific status/control/electrical signaling outside the shared layer.

### Historical work item H10-76 — Common timing-event projection

- [x] Add a CPU-independent semantic timing-event representation.
- [x] Project 8080 timing events into the common representation.
- [x] Project 8085 timing events into the common representation.
- [x] Preserve CPU-specific electrical/status signals on native event types.
- [x] Validate common read/write, WAIT, HOLD, and interrupt-acknowledge semantics.

### Historical work item H10-77 — Reusable MCS-80/85 timing trace interface

- [x] Add reusable common timing trace storage.
- [x] Add observer/callback notification for common timing events.
- [x] Provide immutable trace snapshots for comparison/replay tooling.
- [x] Preserve CPU-specific electrical timing models outside the common trace.

### Historical work item H10-78 — Timing trace comparison and bounded capture

- [x] Build trace comparison/diff utilities on top of the common timing trace.
- [x] Add optional bounded trace capture infrastructure for 8080/8085 native event streams.
- [x] Compare semantic traces independently from CPU-specific electrical traces.

### Historical work item H10-79 — Direct timing trace attachment

- [x] Attach a common semantic trace directly to 8080 `timed_step()`.
- [x] Attach a common semantic trace directly to 8085 timed sessions.
- [x] Preserve native 8080/8085 timing-event return values and electrical fields.
- [x] Represent 8085 T6 states in the common timing vocabulary.
- [ ] Compare native 8080/8085 electrical traces against physical hardware when hardware and independent traces become available.

## Peripheral implementation targets — Essential and High relevance

### Historical work item H10-85 completed

- Intel 4008 standalone address-latch model.
- Intel 4009 standalone memory/I/O converter model.
- Machine-specific standard-memory topology and full phase-level WPM wiring remain deferred pending a documented system reconstruction.

This section is synchronized with `intel_early_cpu_peripherals.md` and identifies
peripheral ICs whose current support is absent or only partial despite an
**Essential** or **High** emulation-relevance classification. A target marked
Partial needs a standalone device model or a materially more explicit hardware
abstraction; a target marked Not implemented needs a new device model.

### Essential — still needs work

- [x] **4001** — add a dedicated MCS-4 ROM + 4-bit I/O device model, including chip selection, 256-byte ROM access, four-bit I/O, reset/output state, and machine attachment.
- [x] **8155 / 8155H** — implement the combined RAM/I/O/timer peripheral used by MCS-85 systems; standalone core, 8085 attachment, and state/regression coverage are complete.
- [x] **8224** — add a standalone 8080 clock-generator/reset/timing model and connect its READY/RESET boundary to the 8080/8085 machine buses; exact analog oscillator behavior remains deferred.
- [x] **8228 / 8238** — add standalone system-controller/bus-driver models, including status-latch decoding, bus enable/HLDA behavior, interrupt acknowledge/RST7 option, and the 8238 advanced write-control distinction.

### High — still needs work

#### MCS-4 / MCS-40

- [x] **4003** — implement the serial shift-register device used for expanded MCS-4 peripheral I/O.
- [x] **4008** — standalone address-latch model added in Phase 10-85; complete phase-level CPU/interface wiring remains deferred.
- [x] **4009** — standalone memory/I/O converter model added in Phase 10-85; complete phase-level CPU/interface wiring remains deferred.
- [x] **4101** — implement the 256 × 4-bit static RAM device where a board-level model requires the actual IC behavior.
- [x] **4201 / 4201A** — standalone clock-generator model added in Phase 10-91; documented divider/reset/TTL-MOS/single-step control boundary implemented, with analog oscillator and exact silicon phase decoding deferred.
- [x] **4207** — standalone functional model added in Phase 10-87; CPU X2/CM timing and machine wiring remain deferred.
- [x] **4209** — standalone functional model added in Phase 10-87; CPU X2/CM timing and machine wiring remain deferred.
- [x] **4211** — standalone functional model added in Phase 10-87; CPU X2/CM timing and machine wiring remain deferred.
- [x] **4265** — standalone functional model added in Phase 10-88, including the 14-mode selector and explicit mode-12 external-memory behavior; exact remaining mode equations remain deferred.
- [x] **4269** — standalone functional keyboard/display model added in Phase 10-89; exact mode encoding and machine wiring remain deferred.
- [x] **4289** — add a standalone standard-memory interface model; complete 4040 timing/topology wiring remains deferred.

#### MCS-8 / 8008

- [x] **8205** — standalone one-of-eight decoder added in Phase 10-92; machine-specific 8008/MCS-8 wiring remains deferred.
- [x] **8216** — standalone four-bit bidirectional bus-driver model added in Phase 10-93; machine-specific 8008/MCS-8 and MCS-80/85 wiring remains deferred.

#### MCS-80 / MCS-85

- [x] **8156 / 8156H** — standalone MCS-85 RAM/I/O/timer model added in Phase 10-94; active-high CE is explicitly modeled and machine-specific external decoding remains configurable.
- [x] **8355** — implement the 2 KiB ROM/two-port I/O peripheral used by MCS-85 systems (Phase 10-95).
- [x] **8755 / 8755A** — implement the 2 KiB EPROM/two-port I/O peripheral with distinct variant metadata and external programmer semantics (Phase 10-96).
- [x] **8205** — shared standalone one-of-eight decoder added in Phase 10-92; target-specific 8080/8085 wiring remains deferred.
- [x] **8271** — standalone logical floppy-disk controller model added in Phase 10-97; raw disk encoding and machine-specific DMA/drive wiring remain deferred.
- [x] **8272** — standalone logical single/double-density floppy-disk controller model added in Phase 10-122; raw FM/MFM encoding, exact drive timing and machine-specific DMA wiring remain deferred.
- [x] **8273** — implement the SDLC/serial communications controller for documented systems using it; raw NRZI/DPLL/bit-cell timing and machine-specific DMA wiring remain deferred.
- [x] **8275** — implement the programmable CRT/display controller for documented systems using it; raster timing, character generation and electrical DMA remain deferred.
- [x] **8279** — implement the keyboard/display controller for documented systems using it; scan/debounce/display multiplex timing remains deferred.

### Sequencing note

The list above is an inventory of **remaining work**, not a claim that every
item should be implemented immediately. Standalone cores can be developed
independently, but machine plumbing and historical integration should wait until
the relevant 8080/8085 or MCS-4/MCS-40 machine topology and documentary evidence
justify them. This follows the project's existing rule that depth and historical
fidelity take precedence over peripheral count.


### Historical work item H10-103 — Intel 8155 / 8155H Port A/B handshake signaling

- [x] Model ALT3 Port A strobed input/output control signaling.
- [x] Model ALT4 Port A and Port B handshake signaling.
- [x] Expose BF/INTR status bits and Port C handshake pin state.
- [x] Add external input-strobe and output-acknowledge entry points.
- [x] Preserve handshake state through save/load and reset.
- [x] Add regression coverage for ALT3 and ALT4 handshaking.

Validation: **current full-suite result recorded after this phase**.

### Historical work item H10-105 — Intel 8156 / 8156H handshake validation

- [x] Verify the shared ALT3 Port A handshake behavior against the documented 8156/8156H control-pin assignment.
- [x] Verify ALT4 Port A/Port B handshake behavior on the active-high-CE 8156 boundary.
- [x] Verify handshake state survives save/load.
- [x] Add dedicated 8156 regression coverage rather than relying only on inherited 8155 tests.
- [x] Keep CE polarity separate from the shared PPI/handshake logic.

Validation: dedicated 8156 handshake tests and full-suite validation recorded for version 0.95.10.

### Historical work item H10-104 — GUI paper-tape hex/ASCII inspector

- [x] Add a non-editable reader-tape inspector to the Serial Console tab.
- [x] Display 16-byte rows with hexadecimal offset, byte values and printable ASCII.
- [x] Refresh the inspector with reader-tape state.
- [x] Add an offscreen-capable GUI regression test; it remains skipped when PyQt6 is unavailable.

### Historical work item H10-82 — Intel 8155 / 8155H RAM, PPI and timer

- [x] Add a dedicated 256-byte RAM + PPI + 14-bit timer model.
- [x] Implement PA/PB direction and Port C simple I/O modes.
- [x] Implement command/status and timer register behavior.
- [x] Implement timer modes 0–3 and timer command sequencing.
- [x] Add explicit non-consuming inspection for the I/O and RAM portions.
- [x] Add 8155H logical compatibility without claiming separate pin-level CE modeling.
- [x] Add configurable 8085 machine mapping for the six I/O registers and 256-byte RAM.
- [x] Add save/load and regression coverage.
- [x] Extend Port A/B handshake-mode signaling for 8155/8155H ALT3/ALT4, including BF/INTR/STB state and output acknowledge behavior.

Validation: **1094 passed, 3 skipped**.

### Historical work item H10-81 — Intel 4001 MCS-4 ROM/I/O device

- [x] Add a dedicated `ROM4001` device for the 256 × 8 mask-ROM and four-bit I/O function.
- [x] Add MCS-4 bus attachment by 4001 chip number, including program-memory selection.
- [x] Route 4004 `RDR`/`WRR` operations through an attached 4001 I/O port.
- [x] Preserve 4001 ROM image, I/O state, and chip selection through save/load.
- [x] Add regression coverage for ROM selection, I/O, 4004 RDR/WRR use, and state restoration.
- [x] Update the peripheral reference to mark 4001 as substantially implemented.

Validation: **1083 passed, 3 skipped**.

### Historical work item H10-80 — Timing trace interchange

- [x] Add a versioned dictionary representation for common MCS-80/85 timing traces.
- [x] Add deterministic JSON serialization/deserialization.
- [x] Preserve bounded-capture and truncation metadata.
- [x] Validate imported trace format, version, event objects, and capacity.
- [x] Keep CPU-specific electrical timing fields outside the common interchange format.
- [x] Correct and regression-test the `emulator.bus` public export list.
- [ ] Compare native 8080/8085 electrical traces against physical hardware when hardware and independent traces become available.
### Historical work item H10-91 — Intel 4201 / 4201A clock generator

- [x] Add standalone `Intel4201` and compatibility `Intel4201A` models.
- [x] Expose configurable external crystal frequency.
- [x] Model the documented mode-controlled /8 and /7 logical divider behavior.
- [x] Generate non-overlapping logical phase-1/phase-2 outputs.
- [x] Model MOS clock operation separately from TTL clock-output enable when GND is floating.
- [x] Model RESET IN/RESET OUT behavior.
- [x] Provide the 4040 STOP/STOP ACK single-step control boundary.
- [x] Add deterministic state save/load and non-consuming inspection.
- [x] Add dedicated 4201 regression coverage.
- [ ] Reconstruct transistor/analog oscillator behavior and exact internal phase-decoder equations.
- [ ] Connect 4201 phase outputs to the CPU timing engine as an authoritative external clock source; the current logical phase generator and STOP/ACK boundary are validated, but the CPU timing engine remains authoritative.

Validation: **1139 passed, 3 skipped**.

### Historical work item H10-92 — Intel 8205 decoder

- [x] Add standalone `Intel8205` one-of-eight binary decoder model.
- [x] Implement A0-A2 address decoding with exclusive active-low outputs.
- [x] Implement mixed-polarity E1/E2/E3 enable gating.
- [x] Add non-consuming inspection, reset, and state save/load.
- [x] Add dedicated regression coverage.
- [x] Update the peripheral reference for both MCS-8/8008 and MCS-80/85 use.
- [x] Model the documented Intel 8205 I/O decode boundary in the Intel iSBC 544 topology (A50 PROM chip-select code into A32 8205).
- [x] Attach the modeled decoder boundary to a functional iSBC 544 8085 machine composition, including the documented I/OACK/IOBA/ONBD paths.
- [ ] Model propagation delay or transistor-level electrical behavior where a target requires it.

Validation: **1282 passed, 4 skipped** after the iSBC 544 composition was added.

### Historical work item H10-93 — Intel 8216 bidirectional bus driver

- [x] Add standalone `Intel8216` four-bit non-inverting bidirectional bus-driver model.
- [x] Model active-low CS, DIEN direction control, DI/DO/DB paths and high-impedance inactive sides.
- [x] Add non-consuming inspection, reset, state save/load and regression coverage.
- [ ] Attach 8216 to a specific documented MCS-8/8008 or MCS-80/85 topology.
- [ ] Model propagation delay, contention and electrical drive characteristics where required.

Validation: **1155 passed, 3 skipped**.

### Historical work item H10-94 — Intel 8156 / 8156H

- [x] Add standalone `Intel8156` and `Intel8156H` logical-family models.
- [x] Preserve the 8155-compatible 256-byte RAM, programmable I/O and 14-bit timer behavior.
- [x] Model the 8156/8156H active-high CE distinction explicitly.
- [x] Gate deselected memory and I/O accesses without consuming device state.
- [x] Add `Intel8156IOAdapter` and `Intel8156MemoryAdapter`.
- [x] Add configurable `Intel8085Machine.attach_8156()` support.
- [x] Add CE-state save/load and dedicated regression coverage.
- [x] Extend the shared Port A/B handshake model for 8156/8156H; the documented ALT3/ALT4 control-pin assignment is shared with the 8155 family and is covered by dedicated 8156 regression tests.
- [ ] Reconstruct board-specific CE/address-decoder wiring.

Validation: **1162 passed, 3 skipped**.

### Historical work item H10-95 — Intel 8355 ROM/I/O

- [x] Add 2 KiB mask-ROM behavior and immutable ROM writes.
- [x] Add Port A/Port B with per-bit DDRA/DDRB direction control.
- [x] Model write-only DDR reads and mixed input/output port reads.
- [x] Model CE1 active-low and CE2 active-high selection.
- [x] Add I/O and memory adapters plus configurable 8085 attachment.
- [x] Add state serialization, non-consuming inspection, and regression coverage.
- [ ] Add exact ALE/address-latch/READY electrical timing if a reconstructed target machine requires it.

Validation: **1170 passed, 3 skipped**.

### Historical work item H10-99 — Intel 8275 programmable CRT controller

- [x] Add the two CPU-visible PREG and CREG/SREG ports.
- [x] Implement the eight documented commands and their parameter sequencing.
- [x] Implement reset screen-composition parameters, display start/stop, cursor and light-pen registers.
- [x] Implement interrupt enable/request state and status-read clearing behavior.
- [x] Add logical dual-row character buffering and deterministic DMA underrun/FIFO-overrun reporting hooks.
- [x] Add state serialization, inspection and regression coverage.
- [x] Add configurable 8085 machine attachment.
- [ ] Implement character-clock/raster timing, exact HRTC/VRTC generation and character-generator signaling.
- [ ] Integrate electrical 8257 DMA handshaking and bus timing for a documented target machine.

Validation: **8 dedicated tests passed; 1201 passed, 3 skipped full-suite validation**.

### Historical work item H10-98 — Intel 8273 HDLC/SDLC protocol controller

- [x] Add the CPU-visible command, parameter, result and status interface.
- [x] Implement the documented command set for mode registers, receive, transmit, abort and modem-control ports.
- [x] Add logical non-DMA frame transmit/receive paths and interrupt/result reporting.
- [x] Add Port A/Port B modem-control state and set/reset mask commands.
- [x] Add deterministic state serialization, inspection and regression coverage.
- [x] Add configurable 8085 machine attachment.
- [ ] Implement electrical NRZI encoding/decoding, DPLL clock recovery, zero-bit insertion/deletion and exact serial timing.
- [ ] Integrate 8273 DMA with a documented 8257/8257-compatible machine topology.

Validation: **8 dedicated tests passed; 1255 passed, 4 skipped in the current full-suite run**.

### Historical work item H10-97 — Intel 8271 floppy disk controller

- [x] Add the five logical CPU-interface register functions.
- [x] Implement command/parameter/result sequencing and status flags.
- [x] Add two logical drives with sector media, ready, write-protect and track state.
- [x] Implement logical read/write/verify/scan/seek/status/special-register/format foundations.
- [x] Implement non-DMA byte transfers and completion interrupts.
- [x] Add state serialization, inspection and regression coverage.
- [x] Add configurable 8085 machine attachment.
- [ ] Implement raw FM/data-separator behavior and exact disk-interface timing.
- [ ] Integrate 8271 DMA with a documented 8257/8257-compatible machine topology.

Validation: **1255 passed, 4 skipped** in the current full-suite run.

### Historical work item H10-96 — Intel 8755 / 8755A EPROM/I/O

- [x] Add standalone `Intel8755` and `Intel8755A` 2 KiB EPROM/two-port I/O models.
- [x] Preserve the four-register port/DDR interface and CE1 active-low / CE2 active-high selection.
- [x] Keep normal CPU-bus writes from modifying EPROM contents.
- [x] Add explicit external-programmer semantics with erase and one-way bit programming.
- [x] Distinguish 8755 and 8755A through explicit variant metadata and documented access-time metadata.
- [x] Add I/O and memory adapters plus configurable 8085 attachment.
- [x] Add state serialization, non-consuming inspection, and regression coverage.
- [ ] Model exact ALE/address-latch, READY and programming-pin pulse timing when a reconstructed target requires it.

Validation: **1177 passed, 3 skipped**.


### Historical work item H10-100 — Intel 8279 programmable keyboard/display interface

- [x] Add the CPU-visible data and command/status register interface.
- [x] Implement all eight documented command classes: mode set, clock, FIFO/sensor read, display read/write, display inhibit/blank, clear, and end-interrupt/error-mode.
- [x] Implement the 16-byte display RAM, 8-entry keyboard FIFO, and 8-byte logical sensor RAM.
- [x] Implement keyboard/strobed input injection, sensor-change signaling, FIFO status/error flags, and IRQ observation.
- [x] Add configurable 8085 two-port attachment.
- [x] Add save/load and regression coverage.
- [ ] Add scan-line, debounce, key-lockout/rollover timing, and display multiplex timing when a target machine requires cycle-level behavior.

Validation: **1210 passed, 3 skipped**.


### Historical work item H10-102 — Intel 8228 / 8238 system controller and bus driver

- [x] Add standalone Intel 8228 status-latch and control-decoding model.
- [x] Implement the documented eight-bit 8080 status word and ten machine-cycle decode boundary.
- [x] Generate logical active-low MEMR, MEMW, IOR, IOW and INTA outputs from status plus DBIN/WR/HLDA.
- [x] Implement BUSEN high-impedance behavior and HLDA read/control gating.
- [x] Implement the optional automatic RST 7 interrupt vector.
- [x] Add Intel 8238 with advanced MEMW/IOW generation.
- [x] Add state/peek support and regression coverage.
- [ ] Model propagation delays, electrical bus contention and exact waveform timing.

Validation: **7 dedicated tests passed; full-suite validation below**.

### Historical work item H10-101 — Intel 8224 clock generator and driver

- [x] Add a standalone 8224 clock-generator model with the documented crystal-to-CPU divide-by-nine relationship.
- [x] Expose logical phi1, phi2, phi2-TTL and oscillator outputs with non-overlapping phases.
- [x] Implement RESIN/RESET power-on/manual reset behavior.
- [x] Implement RDYIN synchronization to the READY output.
- [x] Implement SYNC-derived active-low STSTB behavior.
- [x] Add configurable 8080/8085 machine attachment for the READY/RESET boundary.
- [x] Add state serialization, inspection and regression coverage.
- [ ] Model exact analog oscillator startup, pulse widths, propagation delays and electrical power-on behavior.

Validation: **6 dedicated tests passed; 1216 passed, 3 skipped full-suite validation**.

### Historical work item H10-115 — MCS-40 WPM timing/state boundary

- [x] Distinguish 4040 WPM (`E3`) from ordinary I/O writes in the 4289 timing adapter.
- [x] Preserve the WPM external 8 KiB programmable-memory backing store across 4040 machine save/load.
- [x] Preserve the selected external WPM page and nibble phase across save/load.
- [x] Preserve the 4289/RPM F/L half-byte phase across save/load.
- [x] Keep backward-compatible defaults for older machine-state files.
- [x] Add dedicated regression coverage.

Validation: **18 dedicated tests; 1266 passed, 4 skipped full suite.**

### Historical work item H10-121 — Intel 8185 and 8226 medium-priority peripherals

### Historical work item H10-126 — Intel 8276 Small-System CRT Controller

- [x] Add documented character counter, line counter, row counter, and raster timing state.
- [x] Model HRTC/VRTC logical timing from programmed screen parameters.
- [x] Model BRDY at the beginning of a row refresh and retain dual row-buffer behavior.
- [x] Add configurable character-clock frequency and deterministic clock stepping.
- [x] Add regression coverage for character, raster, retrace, and BRDY timing.
- [ ] Verify exact AC timing against the complete Intel 8276 timing tables.
- [ ] Integrate target-specific dot-clock, character-ROM, and display wiring.

Validation: **10 dedicated 8276 tests passed.**

### Historical work item H10-127 — Intel 8274 Multi-Protocol Serial Controller

- [x] Add the two-channel Intel 8274 MPSC functional model and four-address CPU interface.
- [x] Implement WR0-WR7/RR0-RR2 programming, asynchronous transmit/receive, modem controls, buffering and receive-error status.
- [x] Add logical synchronous-mode register support, interrupt-vector/state handling, state serialization, inspection and I/O adaptation.
- [x] Add documented WR2 DMA/interrupt mode selection, logical RX/TX DMA request state, and vectored interrupt-acknowledge sequencing for 8085/8086 modes.
- [x] Add the published 8274 AC timing boundary as explicit timing metadata (CPU access, DMA/ready, interrupt-acknowledge, modem and serial-clock limits).
- [ ] Reconstruct exact serial bit-cell waveforms, electrical DMA handshake timing and target-specific 8080/8085/8086 board wiring from schematics.

Validation: **11 dedicated 8274 tests passed; combined 8218/8219 + 8256 + 8274 validation passed.**

### Historical work item H10-124 — Intel 8256 MUART multifunction peripheral

- [x] Add the processor-visible 16-register Intel 8256AH MUART model.
- [x] Model documented single-character break timing: one character-time break followed by two bit-times of marking before buffered transmission resumes.
- [x] Model continuous transmit-break release as a one-bit marking interval before buffered transmission resumes.
- [x] Implement the asynchronous receiver/transmitter, programmable character format, baud-rate selection, CTS behavior, receive errors and transmit/receive buffering.
- [x] Implement Port 1 bit-programmable I/O and Port 2 nibble/byte/handshake modes.
- [x] Implement five programmable timer/counters, event-counter inputs, Timer 5 external triggering and timer interrupt requests.
- [x] Implement the eight-level priority interrupt controller, interrupt masking, acknowledgement address, nested-service state and external interrupt input.
- [x] Add state serialization, non-consuming inspection, generic I/O adaptation and regression coverage.
- [x] Model the documented ALE falling-edge latch boundary for AD0-AD4 and CS, with subsequent bus reads/writes using the latched values.
- [ ] Reconstruct exact external TxC/RxC waveforms and target-specific 8080/8085 machine wiring from documented schematics.

Validation: **13 dedicated 8256 tests passed; focused 8256 validation passed.**

### Historical work item H10-123 — Intel 8218 / 8219 Multibus bus controllers

- [x] Add a standalone Intel 8218 MCS-80 bus-controller model with BCR1/BCR2 request latching and active-low 8218 BCR2 behavior.
- [x] Add a standalone Intel 8219 MCS-85 bus-controller model with 8085 WR/RD/IO/M transfer decoding and active-high BCR2 behavior.
- [x] Model logical Multibus arbitration inputs/outputs, bus ownership, ADEN/RDD/XCV, and memory/I/O command generation.
- [x] Model transfer-start/complete boundaries and OVRD-held consecutive transfers.
- [x] Add reset, inspection, state serialization and regression coverage for both variants.
- [x] Add the documented XSTR/XCP transfer-start and transfer-complete logical boundaries.
- [x] Expose the documented 8218/8219 AC timing limits as timing metadata without imposing analog delays on the logical model.
- [ ] Reconstruct exact TTL propagation, RC delay-adjust timing, and target-specific 8080/8085 board wiring from documented schematics.

Validation: **10 dedicated tests passed; full-suite validation: 1729 passed, 4 skipped**.

### Historical work item H10-122 — Intel 8272 floppy disk controller

- [x] Add four-drive logical sector-media model with ready/write-protect state.
- [x] Implement 8272 main-status and data-register CPU interface.
- [x] Implement documented command, execution and result phases for the 15-command set.
- [x] Implement read/write, read ID, format, scan, seek, recalibrate, sense interrupt/status and specify operations.
- [x] Implement non-DMA transfer requests with explicit DRQ observer plumbing.
- [x] Add 8085 machine attachment and interrupt routing.
- [x] Add save/load and non-consuming inspection coverage.
- [x] Keep raw FM/MFM bit-cell encoding, PLL/data-separator timing and exact DMA bus cycles deferred.
- [x] Add explicit 8272A and NEC µPD765A compatibility identities without inventing undocumented differences.
- [x] Add HTML compatibility reference documenting the evidence boundary.
- [x] Model the documented SPECIFY-command SRT/HUT/HLT timer conversions, including inverse clock scaling from the 8 MHz reference.
- [x] Verify any 8272-to-8272A silicon-visible differences from primary Intel 8272A documentation.


- [x] Add standalone Intel 8185/8185-2 1 KiB × 8 static RAM model.
- [x] Model the documented falling-ALE latch of AD0-AD7, A8, A9, CE1 and CE2.
- [x] Keep CS live and active-low, and implement the documented read/write/no-drive truth table.
- [x] Add state serialization, non-consuming inspection, and regression coverage.
- [x] Add a conventional memory adapter while keeping the multiplexed pin-level API separate.
- [x] Add standalone Intel 8226 inverting four-bit bidirectional bus-driver model using the existing 8216 control/direction boundary.
- [x] Add regression coverage for both medium-priority devices.
- [x] Update the Markdown and HTML peripheral references.
- [x] Add the documented direct 8085A ALE/address-latch bridge: ALE latches AD0-AD7/A8/A9 and CE1/CE2, while CS follows the mapped 1 KiB memory window.
- [ ] Add board-specific 8185 address-decoder wiring only where a primary schematic documents a concrete topology.
- [ ] Attach 8226 to a specific documented 8080/8085 board topology where its negative-true data path is explicitly established.

Validation: **28 focused tests passed** before full-suite validation.

### Historical work item H10-127 — Intel 8278 Programmable Keyboard Interface

- [x] Add the documented keyboard/display mode-set command and mode bits.
- [x] Implement write-display, read-FIFO, read-display, and clear/blank command paths.
- [x] Implement the 16×4 display RAM and eight-entry keyboard FIFO.
- [x] Implement keyboard closure/release event injection, FIFO overrun/error state and IRQ notification.
- [x] Implement status reporting, inspection, state serialization and a two-port 8085 I/O attachment helper.
- [x] Add dedicated regression coverage and update the Markdown/HTML peripheral references.
- [x] Add a logical complete 128-key scan boundary with full-scan debounce.
- [x] Model multiple-key closure error handling and the documented 10 ms tone interval.
- [x] Preserve special-function key release reporting through the scanned path.
- [x] Model the documented logical HYS/KCL detector sequencing and 400 kHz sync boundary.
- [ ] Reconstruct exact capacitive-keyboard analog behavior and display multiplex waveforms.

Validation: **17 dedicated 8278 regression tests passed**; full-suite validation performed after implementation.

### Historical work item H10-126 — Intel 8276 Small System CRT Controller

- [x] Add the documented seven-command CPU programming interface.
- [x] Implement four-byte reset/screen-composition programming.
- [x] Implement start/stop display, cursor load, interrupt enable/disable, and preset-counters commands.
- [x] Model the dual 80-character row-buffer boundary and documented special display control characters.
- [x] Add status, interrupt, state serialization, and an 8085 I/O attachment helper.
- [x] Add regression coverage and update the Markdown/HTML peripheral references.
- [ ] Reconstruct exact raster timing, BRDY behavior, character-clock timing, and electrical C/P/CS waveforms.
- [ ] Add a machine-specific display/character-ROM pipeline when a documented target topology requires it.

Validation: **8 dedicated 8276 regression tests passed**; full-suite validation performed after implementation.

## Project versioning

The emulator has progressed beyond the original phase numbering. The current
project version is **0.98.00**, reflecting a mature but still pre-1.0 emulator: the major CPU families, core debugger/GUI infrastructure, and a substantial MCS-80/85 peripheral layer
are present, while several historically important peripheral and machine-level
integrations remain incomplete. Future release archives should use
`intellectual_v<version>.zip`; documentation may retain phase numbers for
historical traceability.

### Historical work item H10-116 — MCS-40 4289 program-address/timing boundary correction

- [x] Preserve the full 13-bit 4040 program-memory address in timing events.
- [x] Stop the 4289 timing adapter from falling back to the unbanked 8-bit PC.
- [x] Propagate the active 4040 ROM bank into the 4289 logical address boundary.
- [x] Propagate the 4040 SRC register into the 4289 logical interface.
- [x] Add regression coverage for banked program addresses and SRC propagation.
- [ ] Reconstruct exact electrical X1/X2/X3 waveform timing and propagation delays.

Validation: 2 dedicated regression tests added; **1268 passed, 4 skipped** full-suite validation for version 0.95.23.


### Historical work item H10-117 — Intel 4201/4040 STOP control boundary

- [x] Add a documented 4201-to-4040 STOP/STOP-ACK control-only attachment.
- [x] Expose 4040 STOP input and STOP ACK state at the CPU boundary.
- [x] Synchronize 4201 STOP output to the 4040 control input without replacing
  the existing phase-accurate CPU timing engine.
- [x] Preserve the attached 4201 control state through machine save/load.
- [x] Add dedicated 4201/4040 control-boundary regression coverage.
- [ ] Connect the 4201 phase outputs to the CPU timing engine as an authoritative external clock source; the existing CPU timing engine remains authoritative until that boundary is validated.

Validation: superseded by later releases; see the current release validation below.



### Historical work item H10-120 — Intel 4308 MCS-4/40 bus attachment

- [x] Attach `Intel4308` devices to the MCS-4/40 program-memory bus.
- [x] Decode the documented two-bit 4308 package selection across the 1 KiB ROM window.
- [x] Route 4004/4040 RDR/WRR through the documented four-port SRC selection.
- [x] Add `attach_4308()` helpers to the 4004 and 4040 machine compositions.
- [x] Preserve attached 4308 state through machine save/load and reset.
- [x] Add regression coverage for ROM-window and SRC/I/O selection.
- [ ] Keep analog CM-ROM/X2/X3 waveform timing and propagation-delay reconstruction deferred.

Validation: **13 dedicated 4308 regression tests passed**; **1290 passed, 4 skipped** full-suite validation for version 0.95.29.

### Deferred / later hardware reconstruction

The following items remain explicitly deferred until the necessary primary
hardware evidence is available:

- [ ] **Intel 4265:** reconstruct exact CM/X2 electrical handshake timing and then consider non-mode-12 MCS-40 attachment; the functional 14-mode matrix is now implemented.
- [ ] **Intel 4201:** reconstruct transistor/analog oscillator behavior and exact phase-decoder transistor implementation; the documented 7-counter/4-counter logical phase relationship is now corrected.
- [ ] **Intel 4289:** reconstruct exact electrical X1/X2/X3 waveform timing and propagation delays; logical 4316/4702 standard-memory attachment is now implemented.


### Historical work item H10-133 — AMD Am9518 / AmZ8068 Data Ciphering Processor

- [x] Add logical `Am9518` and `AmZ8068` device identities.
- [x] Implement DES encryption/decryption with separate encryption and decryption key registers.
- [x] Implement the documented master key register and key-port boundary.
- [x] Enforce odd-parity checking on entered eight-byte DES keys.
- [x] Implement ECB, CBC, and documented 8-bit CFB operating modes.
- [x] Expose master, slave, and key logical ports and preserve them in state.
- [x] Add deterministic operation completion and save/load coverage.
- [x] Synchronize the Markdown and HTML peripheral inventories.
- [ ] Reconstruct the exact master-port command encoding and auxiliary-control state machine.
- [ ] Model the documented pipelined/DMA transfer behavior and exact bus timing.
- [ ] Add target-specific 8085 and Z8000 interface adapters only after the relevant machine topology is selected.

Validation: **4 dedicated Am9518/AmZ8068 regression tests passed** in v0.95.73.

### Historical work item H10-132 — Intel 8293 GPIB Transceiver

- [x] Add a logical nine-channel `Intel8293` GPIB transceiver model.
- [x] Implement the documented OPTA/OPTB mode-selection boundary and modes 0-3.
- [x] Implement the standard 8291/8293 mode-1 DIO1-DIO8/DAV group and mode-0 EOI/ATN/NDAC/NRFD/SRQ/REN/IFC group.
- [x] Implement T/R1/T/R2 direction state, bus sampling, state serialization, and regression coverage.
- [x] Synchronize the Markdown and HTML peripheral inventories.
- [x] Model documented open-collector/three-state output selection, including parallel-poll selection via EOI/ATN.
- [x] Expose the documented 48 mA sink-current capability and logical output-enable release.
- [x] Model the documented GPIB receiver voltage limits and nominal Schmitt hysteresis thresholds.
- [x] Model the documented 10 µA maximum bus-pin power-down leakage boundary.
- [x] Preserve IEEE-488 termination as an external board/cable property rather than inventing an internal resistor network.
- [ ] Reconstruct target-specific bus termination and power-up/power-down sequencing from board schematics.
- [ ] Add target-specific 8291/8292-to-8293 wiring and complete IEEE-488 electrical interaction after the remaining GPIB state-machine work.

Validation: **9 dedicated 8293 regression tests passed** in v0.95.76.

### Historical work item H10-131 — Intel 8282 / 8283 Octal Latches

Implemented logical 8-bit transparent latches with active-high STB, high-to-low
latch capture, active-low OE, three-state outputs, and the 8283 inverted-output
variant. Target-specific 8080/8085 ALE wiring remains deferred until that later
CPU integration phase.

### Historical work item H10-130 — Intel 8210 TTL-to-MOS Level Shifter and High Voltage Clock Driver

- [x] Implement four low-voltage drivers with EA/EB enable pairs
- [x] Implement D5-D7 high-voltage clock-driver logic boundary
- [x] Add reset, inspection, save/load and unit-test coverage
- [ ] Reconstruct 8107A memory-board wiring and external PNP behavior from documented systems
- [ ] Model analog propagation/rise/fall and power/current limits where justified

### Historical work item H10-129 — Intel 8206 Error Detection and Correction Unit

- [x] Add a standalone `Intel8206` EDCU model for 8-bit and 16-bit data paths.
- [x] Model 5/6 check-bit generation, single-bit correction, double-bit detection, and syndrome reporting.
- [x] Model correction enable/check-only behavior, byte-mark read-modify-write, and write-zero memory initialization.
- [x] Add DI/CBI strobe/latch state, error/CE state, save/load, non-consuming inspection, and regression coverage.
- [x] Synchronize the Markdown and HTML peripheral inventories with the source tree.
- [x] Replace the functional SEC/DED codec boundary with the exact Intel 8206 modified-Hamming matrix when the full parity table is transcribed and independently validated (completed in `PER-8206-001`).
- [x] Add multi-8206 master/slave partial-parity and 8207 ECC-mode plumbing after the documented 8206/8207 wiring is reconstructed (completed in `PER-8206-001` / `PER-8207-001`).

Validation: **7 dedicated 8206 regression tests passed; 1367 passed, 4 skipped** full-suite validation.

### Historical work item H10-128 — Intel 8202 / 8203 / 8207 DRAM controller family

- [x] Add functional Intel 8202 dynamic-RAM controller model with multiplexed row/column address handling, RAS/CAS/WE control, refresh arbitration, READY/ACK state, and logical DRAM backing storage.
- [x] Add Intel 8203 16K/64K-oriented controller variant and bank-selection state.
- [x] Add Intel 8207 Advanced DRAM Controller with single/dual-port request handling, port locking, programmable arbitration priority, refresh interval, and logical DRAM control.
- [x] Add state serialization, non-consuming inspection, and regression coverage for the three controllers.
- [x] Update the peripheral inventory and project version to 0.95.37.
- [x] Model the documented internal distributed-refresh interval as a clocked timer, with configurable clock, 10.56-15.625 us period boundary, refresh-row population, and timer reset on refresh start.
- [x] Transcribe the documented 8202 A.C. characteristics and expose tp-dependent timing at the configured clock without assuming external tpH.
- [x] Expose the documented 8202 normal-cycle edge ordering separately from timestamped constraints; exact analog/electrical waveform reconstruction and 8203-specific timing remain evidence-dependent.
- [x] Model the four documented fast-cycle 80286 interface topologies (synchronous/asynchronous status and command) and their documented address-latch boundary.
- [x] Add documented 8207 synchronous processor-port AC timing boundaries, including PE/status/command setup-hold, RAM-interface delays, and the CFS-dependent AACK duration; this remains a logical timing boundary, not an 80286 CPU implementation.
- [ ] Reconstruct the remaining exact 8207 electrical waveform transitions and dual-port arbitration timing; documented A1/A2 bank selection, same-bank interleave wait-state behavior, and port-switching/LOCK timing limits are now modeled.

Validation: **8 dedicated DRAM-controller tests passed; 1355 passed, 4 skipped** full-suite validation.

### Historical work item H10-128 — Intel 8291/8292 GPIB interface

- [x] Add functional 8291/8291A talker/listener and 8292 controller models.
- [x] Add a shared logical IEEE-488 bus boundary and CPU I/O adapters.
- [x] Implement primary/secondary addressing, logical talk/listen data movement, interrupt/DMA request state, controller-in-charge, IFC, REN and ATN control.
- [x] Add the documented 8291A eight-register read/write organization and logical interrupt-status/enable, serial-poll, addressing, command-pass-through, and parallel-poll boundaries.
- [x] Add state serialization, dedicated regression coverage, and the IEEE-488 state/register HTML reference.
- [x] Reconstruct the documented 8291A secondary addressing modes 2/3 and auxiliary-command encoding.
- [ ] Reconstruct exact 8291A 8041 firmware behavior, target-specific DMA bus timing, and remaining 8293 electrical details from the Intel documentation and target schematics; documented interrupt register bit positions, BO/BI data-transfer flags, DMAI/DMAO request masking, logical listener/talker state boundaries, and 8292 synchronous control-seizure sequencing are now modeled.

## Release/archive hygiene

- [x] Exclude `__pycache__/`, `.pyc`, and `.pycache_test/` from release archives.
- [x] Keep the source tree clean of generated Python cache directories before packaging.


## Work item CPU-Z80-001 — Z80 family functional core
- [x] Add Z80/Z80A/Z80B/Z80H identities and clock grades.
- [x] Implement primary register/alternate-register state, IX/IY, I/R, IFF1/IFF2, IM, HALT, NMI, and maskable interrupts.
- [x] Correct base 8-bit ALU opcode-group decoding and flags.
- [x] Add 16-bit register-pair arithmetic/increment/decrement and conditional relative branches.
- [x] Add ED I/O, interrupt-mode/return operations, decimal rotate, and block I/O operations.
- [x] Add indexed IX/IY arithmetic, memory INC/DEC, and stack exchange operations.
- [x] Add regression coverage for the implemented functional boundaries.
- [x] Add ED IM/RETN/RETI aliases, RRD/RLD, and repeated block-I/O operations.
- [x] Complete the documented CB opcode matrix and exhaustive CB register-encoding regression coverage.
- [ ] Complete remaining exhaustive opcode/prefix conformance against the Z80 instruction-set reference; DD/FD H/L substitution now has a complete `LD r,r'` matrix, IXH/IXL/IYH/IYL immediate loads and flag-writer Q propagation remain covered, repeated/mixed-prefix Q behavior before SCF/CCF and ED flag writers has expanded coverage, and WZ/MEMPTR wraparound plus not-taken conditional-CALL producers are covered. Continue the audit of less-common undocumented/prefix interactions and any WZ producers not yet independently verified. The taken `DJNZ` WZ/MEMPTR producer is covered and corrected in v0.98.00, and `LDI`/`LDD`/`CPI`/`CPD` Y/P-V flags plus undocumented ED aliases and `EX (SP),IX/IY` WZ are verified.
- [x] Correct DDCB/FDCB indexed rotate/RES/SET result-copy behavior.
- [x] Complete NMOS Z80 RETN opcode aliases and ED 16-bit memory transfer forms.
- [x] Correct NMOS `CP` undocumented X/Y flags for register, immediate, and indexed forms.
- [x] Correct ED block-transfer/search 16-bit BC repeat semantics and block-search P/V/X/Y flags; add full-BC regression coverage.
- [x] Correct NMOS block-I/O BC addressing, B repeat termination, and undocumented S/Z/X/Y/N/H/C/PV flags for INI/INIR/IND/INDR/OUTI/OTIR/OUTD/OTDR.
- [x] Correct NMOS RETN/RETI post-NMI maskable-interrupt suppression when IFF1 and IFF2 differ on entry; a pending INT is deferred through the following ordinary instruction.
- [x] Resolve the remaining undocumented-flag and prefix-edge cases covered to date; DD/FD cancellation before ED, repeated DD/FD timing, DD/FD-CB R-register behavior, NMOS `BIT n,(HL)` X/Y flags, WZ/MEMPTR-dependent `BIT n,(HL)` cases, and SCF/CCF Q-factor X/Y behavior are covered. Q-factor propagation from direct F-register writes was corrected in v0.96.45; DD/FD-to-SCF/CCF Q reset behavior was added in v0.96.46. ED absolute 16-bit memory forms and JP (IX)/(IY) WZ/MEMPTR producers were added in v0.96.47; indexed memory, ED I/O/rotation, EX (SP), and RETN/RETI WZ producers were added in v0.96.48; v0.96.49 corrected 16-bit arithmetic and JP (HL)/(IX)/(IY) WZ behavior and added terminal block-search/block-I/O coverage; v0.96.50 corrected the NMOS POP AF Q-factor edge, where POP AF does not count as a flag-modifying predecessor for SCF/CCF; v0.96.51 corrected WZ/MEMPTR producers for absolute A stores, EX (SP), RET, and immediate IN/OUT; v0.96.52 corrected the low-byte rule for LD (nn),A and the distinct terminal OUTI/OUTD versus INI/IND block-I/O MEMPTR producers; v0.96.53 corrected EX (SP),rr to use the original stack word and RST to use the pre-RST PC for WZ/MEMPTR; v0.96.54 corrected the repeat M-cycle X/Y/Q fold-in for LDIR/LDDR/CPIR/CPDR and block-I/O repeat instructions, including the documented WZ=PC+1 repeat state; v0.96.55 corrected Q propagation when an IM 0 interrupt directly supplies a flag-modifying opcode; v0.96.57 added the NMOS RETN/RETI post-NMI maskable-interrupt suppression window; v0.96.59 expanded interrupt/prefix coverage for NMI priority over EI delay and IM 0 supplied-prefix operand fetches; v0.96.60 corrected IM 2 to use the supplied interrupt vector byte and added 16-bit vector-table wrap coverage; v0.96.61 corrected IM 0 DDCB/FDCB so only prefixes consume additional INTA cycles while displacement/final-opcode bytes use normal memory reads; v0.96.62 restored the complete Z80 regression corpus after an accidental test-file truncation in the prior archive and expanded indexed-register, prefix-cancellation, and last-prefix-wins coverage; v0.96.63 corrected the DD/FD indexed LD H/L memory-operand exception so H/L remain the base registers when paired with (IX+d)/(IY+d); v0.96.67 corrected invalid ED holes as NMOS NONI+NOP operations and corrected DD/FD cancellation before ED to retain the NONI interrupt-suppression edge; v0.96.73 exhaustively covers 1–4 repeated DD/FD prefixes and DDCB/FDCB combinations, verifying last-prefix-wins and R-refresh behavior; v0.96.74 corrects the instruction timing total for repeated DD/FD prefixes, including repeated DDCB/FDCB and DD/FD-to-ED sequences, and adds timing regressions; v0.96.75 corrects DD/FD-before-valid-ED interrupt-boundary behavior so the canceled prefix does not add a second interrupt-suppression delay; invalid ED holes retain their NONI delay. v0.96.82 adds explicit per-M1 I:R refresh-address regressions for repeated DD/FD, DDCB/FDCB, and HALT; v0.96.83 extends these checks to the individual RFSH T-states and interrupt-acknowledge refresh phase; v0.96.85 corrects HALT refresh T1 to the normal M1/MREQ/HALT waveform and adds the corresponding regression; v0.96.86 adds exact HALT-exit INT/NMI T-state waveform regressions; v0.96.87 corrects opcode-fetch and HALT refresh T3/T4 control-signal modeling so T3 is RFSH-only and T4 is MREQ+RFSH, with exact regression coverage. The remaining audit is focused on exhaustive opcode/prefix and interrupt-refresh conformance and bus-cycle edge cases.
- [x] Correct interrupt-entry WZ/MEMPTR state for NMI, IM 1, and IM 2; dedicated regressions cover the 0066h, 0038h, and resolved IM 2 service-address targets.
- [x] Correct NMOS DAA subtraction/BCD adjustment and carry/half-carry flag handling.
- [x] Correct 8-bit ADD/ADC/SUB/SBC P/V overflow flag generation and add regression coverage.
- [x] Correct DD/FD indexed ALU group decoding for AND/XOR/OR/CP and central CP Z/P/V flag generation; add indexed regression coverage.
- [x] Correct NMOS accumulator-operation X/Y flags for RLCA/RRCA/RLA/RRA, CPL, SCF, and CCF.
- [x] Add exhaustive regression coverage for all 256 CB register encodings.
- [x] Extend `SUB`/`SBC` conformance across all base register operands and IXH/IXL/IYH/IYL, with carry and arithmetic-flag boundary cases.
- [x] Add indexed DDCB/FDCB memory/result-copy regression coverage.


## Work item CPU-Z80-002 — Z80 cycle/bus timing
- [x] Add deterministic WAIT-state insertion at T2/Tw boundaries.
- [x] Add external WAIT sampling at T2 and successive Tw boundaries.
- [x] Add instruction-boundary BUSREQ sampling and BUSACK/high-impedance entry while preserving complete instruction traces; add resumable M-cycle execution for `LD (BC/DE),A`, `LD (nn),A`, `LD (nn),HL`, and ED `LD (nn),BC/DE/HL/SP`. Mid-instruction suspension for the remaining instruction families remains open.
- [x] Implement IM 0 interrupt-vector opcode injection, with subsequent operands fetched from the interrupted PC.
- [x] Validate CPU-side BUSACK release/reacquisition boundary and bus-available status; retain the external DMA `Tx` interval as unconstrained time.
- [ ] Add a clock-by-clock external DMA ownership interface if future machine-level integration requires explicit modeling of the arbitrary bus-available `Tx` interval.
- [x] Refine the maskable interrupt-acknowledge T-state/control-line transition against Zilog Figure 9; expose the pre-interrupt PC on the acknowledge bus and the final M1 refresh phase.
- [x] Correct ED block transfer/search/I/O M-cycle decompositions, including the distinct `(4,5,3,4)` block-I/O bus-cycle ordering and repeat-only 5T cycles.
- [x] Add exact ED timing regression coverage for RRD/RLD (18T) and `LD dd,(nn)` / `LD (nn),dd` (20T) decompositions.
- [x] Extend interrupt-acknowledge timing with externally requested WAIT states while retaining the two mandatory acknowledge waits.
- [x] Validate HALT refresh/exit timing for direct BUSREQ and deferred maskable INT, including NMI priority when NMI and INT are simultaneously pending.
- [x] Correct the EI maskable-interrupt delay so the instruction immediately following EI executes before INT acceptance.
- [x] Validate Z80/Z80A/Z80B/Z80H nominal timing rates separately; reject inconsistent serialized clock rates.
- [x] Correct indexed POP/LD SP/EX (SP) timing decompositions against the Zilog timing tables.


- [x] Z80 control-flow timing matrix: conditional RET, CALL/JP/RET/RST, JR, and DJNZ taken/not-taken decomposition.

## Work item PERIPH-8256 — Intel 8256 MUART
- [x] Model processor-visible registers, asynchronous UART, parallel I/O, timers/counters, and interrupt controller.
- [x] Model documented SBRK/TBRK serial-break timing.
- [x] Model external TxC/RxC serial-clock selections: 1x, 32x, and 64x logical clock division.
- [x] Serialize external serial-clock phase and partial receive frame state.
- [ ] Exact pin-level ALE/multiplexed-bus timing and analog serial edge behavior.


### 0.97.38 update — Intel 8207 refresh arbitration
- Corrected the 8207 clock/arbitration path so a pending refresh request actually reaches the inherited refresh-cycle implementation when no selected/locked processor-port request is pending.
- A selected or LOCKed processor-port request defers refresh until that processor cycle completes; LOCK continues to mask only the opposite processor port.
- Added regression coverage for both refresh execution and processor-cycle deferral.

### 0.97.39 update — Intel 8207 refresh arbitration priority
- Implemented the documented arbitration rule that when the opposite processor port requests service before or simultaneously with the refresh request during an active processor cycle, Port C is selected after the current processor cycle completes.
- LOCK continues to mask only the opposite processor port; refresh remains eligible while LOCK is active.
- Added regression coverage for selected-port/refresh/opposite-port and LOCK/refresh interactions.
