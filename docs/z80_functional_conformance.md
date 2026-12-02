**v0.96.66** NMOS `LD A,I`/`LD A,R` interrupt-race behavior is modeled: an interrupt arriving during either instruction clears P/V while remaining pending for the subsequent interrupt boundary. Dedicated regressions cover both forms.

**v0.96.65** ED I/O conformance now uses the complete BC 16-bit port address for all ED `IN/OUT (C)` forms, including ED70/ED71; dedicated regressions cover the address behavior.

**v0.96.87:** corrected the opcode-fetch/HALT refresh T3/T4 control-signal waveform: T3 is RFSH-only and T4 is MREQ+RFSH; added exact T-state regression coverage.

**v0.96.86:** added exact HALT-exit T-state regressions for both INT and NMI, verifying the final HALT M1 waveform and the separate following interrupt acknowledge cycle.

**v0.96.78:** corrected interrupt-entry WZ/MEMPTR state: NMI =\> 0066h, IM 1 =\> 0038h, and IM 2 =\> the resolved interrupt-service address; added dedicated regressions for all three modes.

**v0.96.74:** corrected the timing total for repeated DD/FD prefixes so each prefix contributes its own 4T M1 cycle, including repeated DDCB/FDCB and DD/FD-before-ED forms; added timing regressions.

**v0.96.73:** added exhaustive 1–4 byte repeated DD/FD prefix matrices for main indexed instructions and DDCB/FDCB, verifying last-prefix-wins semantics and exact R-refresh counts.

**v0.96.67:** Corrected invalid ED opcodes as NMOS NONI+NOP behavior, including maskable-interrupt suppression at the following boundary; DD/FD cancellation before ED now preserves the prefix M1/NONI edge. Added direct ED-hole, NMI, and DD/FD-ED regressions.

**v0.96.64:** implemented undocumented ED70 `IN (C)`/`IN F,(C)` and ED71 `OUT (C),0`, including 12T I/O timing, flags for ED70, and BC+1 WZ/MEMPTR behavior.

**v0.96.62:** IM 0 DDCB/FDCB now uses additional INTA cycles only for DD/FD and CB prefixes; the displacement and final CB opcode use normal memory-read cycles, with dedicated timing and functional regression coverage.

**v0.96.60:** IM 2 now uses the interrupting device supplied vector byte and preserves 16-bit vector-table address wrapping at FFFFh to 0000h.

**v0.96.59:** expanded interrupt/prefix conformance coverage for NMI priority over EI delay and IM 0 supplied-prefix operand fetches.

**v0.96.75:** corrected DD/FD-before-ED interrupt-boundary behavior: valid ED instructions no longer inherit an extra maskable-interrupt delay from the canceled DD/FD prefix; invalid ED holes retain their NONI delay. Added regression coverage for interrupt arrival during a valid DD ED sequence.

# Z80 Functional Conformance

v0.96.57; RETN/RETI post-NMI interrupt suppression was corrected when IFF1 differs from IFF2, with dedicated interrupt-conformance regressions. v0.96.56 expands prefix-conformance regression coverage for DD/FD cancellation before ED, last-prefix-wins DD/FD sequences, DD/FD-CB decoding, and associated Q/R behavior. Immediate operand fetches were also corrected so they no longer increment R.

v0.96.55 corrects Q-factor propagation after an IM 0 interrupt supplies a flag-modifying opcode directly; Q now reflects the resulting F register at the interrupt instruction boundary.

v0.96.51 corrects WZ/MEMPTR producer behavior for absolute A stores, EX (SP), RET, and immediate IN/OUT; regression coverage now distinguishes pre/post-instruction accumulator address formation. v0.96.50 corrects NMOS Q-factor handling for POP AF: POP AF loads F without marking the instruction as a flag-modifying predecessor for SCF/CCF, with regression coverage.

v0.96.49 corrects WZ/MEMPTR for 16-bit arithmetic and JP (HL)/(IX)/(IY), and adds terminal-iteration coverage for block search and block I/O. v0.96.48 extended the audit to indexed memory operations, ED I/O, RRD/RLD, EX (SP), and RETN/RETI.

v0.96.47 extends WZ/MEMPTR coverage to ED absolute 16-bit load/store forms and JP (IX)/(IY), with regression coverage for the resulting internal address state.

v0.96.46 extends the Q/WZ prefix-edge audit. DD/FD immediately before SCF/CCF now clears the prior Q dependency on the NMOS model, and observable WZ/MEMPTR producers for indirect/absolute memory and control-transfer forms have regression coverage. v0.95.92 adds NMOS DAA subtraction/BCD adjustment conformance and regression coverage.

v0.96.58: added NMOS NMI re-entry suppression so a second NMI is deferred until one ordinary instruction completes after the preceding NMI acknowledge.

## Coverage

- All 256 CB opcodes exercised by regression tests.
- RLC, RRC, RL, RR, SLA, SRA, SLL, SRL.
- BIT, RES, and SET.
- Register operands and indexed-memory DDCB/FDCB operations.
- DDCB/FDCB rotate/RES/SET results copied to the register selected by the opcode.

v0.96.39: SCF/CCF undocumented X/Y flags now model the internal Q factor; flag-modifying predecessors retain Q as the resulting F value, while flag-neutral instructions and interrupt/HALT boundaries clear Q. CPU state serialization includes Q.

v0.95.96: NMOS block-I/O addressing and undocumented flags are covered for INI/INIR/IND/INDR and OUTI/OTIR/OUTD/OTDR; repeat termination uses the documented 8-bit B counter.

NMOS X/Y flag behavior is also covered for CP, accumulator rotates, CPL, SCF, and CCF; remaining undocumented prefix/flag cases are tracked separately; DAA addition/subtraction correction and arithmetic P/V overflow semantics are covered. Cycle-accurate machine timing is tracked separately under CPU-Z80-002.

v0.95.95: ED block transfer/search operations now use the full 16-bit BC counter; block-search P/V and NMOS X/Y flag behavior is covered by regression tests.

v0.96.52: corrected the low byte of WZ/MEMPTR for `LD (nn),A` and corrected terminal `OUTI`/`OUTD` to use BC after B decrement, while `INI`/`IND` use the pre-decrement BC value.

v0.96.53: corrected `EX (SP),HL/IX/IY` to use the original stack word for WZ/MEMPTR and corrected `RST` to use the pre-RST PC.

v0.96.54: repeating `LDIR`/`LDDR`/`CPIR`/`CPDR` and block-I/O repeat cycles now fold PC.13/PC.11 into undocumented Y/X flags while retaining WZ/MEMPTR at the second opcode byte; repeating block-I/O cycles also apply the reverse-engineered H/P adjustment. Q is updated from the resulting flags.

v0.96.63: corrected the DD/FD indexed register/memory exception: H and L remain the ordinary H/L registers in `LD H,(IX+d)`, `LD L,(IX+d)`, `LD (IX+d),H`, and `LD (IX+d),L`, with equivalent IY forms. Regression coverage now exercises both index registers and both transfer directions.

## Timing status

v0.96.00 refines `Z80TState` into phase-level traces for M1, memory, and I/O cycles, holds bus strobes during inserted WAIT states, and marks BUSACK address/data/control buses as high impedance.

`step_timed()` exposes opcode-fetch, memory read/write, I/O read/write, and residual internal T-state cycles. CPU-Z80-002 now exposes per-T-state timing entries, deterministic WAIT insertion, and instruction-boundary BUSREQ/BUSACK handling; exact phase-level signal transitions and final interrupt/HALT timing validation remain open.
