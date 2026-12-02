## Unreleased — bus-trace and total-timing corrections

Found by cross-checking every timing profile against the bus events produced by
the functional core, over every opcode form (base, CB, ED, DD, FD, DDCB/FDCB,
DD/FD before ED, and repeated DD/FD prefixes), for both terminating and
looping block instructions. A profile that does not match the events makes the
refinement fall back silently to an empty per-T-state trace.

- **`LD (IX+d),n` / `LD (IY+d),n` (supersedes v0.97.03).** The sequence is
  `4+4+3+5+3` = 19T, where the fourth machine cycle is a real 5T memory read
  of `n` at PC+3; its last two clocks are CPU-intrinsic
  (`intrinsic_tstates=2`) and are not WAIT states. The earlier model replaced
  the read with an `internal` 5T event, so the read of `n` never appeared on
  the bus trace.
- **`EX (SP),HL/IX/IY`.** The high byte is written to SP+1 first (3T), then the
  low byte to SP (5T), as documented. The low byte was previously written
  first.
- **ED `IN r,(C)` / `OUT (C),r`.** The direction is bit 0 of the ED opcode
  (even is IN, odd is OUT). The profile used bit 3, so `ED 41/48/51/58/61/68/
  71/78` produced an empty per-T-state trace.
- **DD/FD before ED.** The profile omitted the fetch of the ED sub-opcode, so
  most such sequences produced an empty trace; `DD ED 4B nn nn` is now 24T
  (`4+4+4+3+3+3+3`) rather than 20T, consistent with v0.96.36. The block-I/O
  layout in this path now matches the plain ED profile, and repeating block
  instructions rewind to the ED byte rather than to the ignored prefix.
- **Ignored DD/FD prefixes in `step()`.** A DD/FD prefix that does not apply
  to the following opcode is its own 4T M1 cycle; `step()` returned the base
  instruction's count without it (for example `DD 00` returned 4 instead of
  8).
- **`PUSH IX` / `PUSH IY`** return 15T (`4+5+3+3`) from `step()`; they returned
  14T.
- **`DD/FD` + `PUSH BC/DE/AF` and `INC/DEC BC/DE/SP`.** These have no
  index-register form, but their first M1 is longer than 4T (5T and 6T). The
  step-timed total was short by 1T and 2T respectively; they are now 15T and
  10T.
- **`DD 76` / `FD 76`** is an ignored 4T prefix followed by HALT (8T), not an
  indexed `LD r,(IX+d)` form.

`step()`, the sum of the `step_timed()` events, and the length of
`last_tstates` now agree for every opcode form. This is guarded by
`tests/cpu/test_z80_bus_trace_regressions.py`.

## v0.97.04 — DDCB/FDCB intrinsic timing and WAIT isolation

Added regression coverage for DDCB/FDCB timing with external WAIT enabled. The
DD/FD and CB prefix fetches, displacement read, final sub-opcode read, and
indexed operand access remain externally stretchable bus cycles. The 2T
address/decode interval and 1T execution interval remain CPU-internal and are
reported through `intrinsic_tstates`/`Z80TState.internal` rather than as WAIT
states. BIT forms retain the 20T nominal total; read-modify-write forms retain
their 23T nominal total.

## v0.97.03 — indexed immediate-store intrinsic timing

> **Superseded.** The model described here (a 5T `internal` event in place of
> the read of `n`) was incorrect; see "Unreleased — bus-trace and total-timing
> corrections" at the top of this file.

- Corrected `LD (IX+d),n` and `LD (IY+d),n` timing to model the documented
  19T sequence as `4T + 4T + 3T + 5T internal + 3T`, rather than treating
  the final operand cycle as a 5T memory bus cycle.
- The five-clock address/decode interval is now represented explicitly as an
  `internal` event with `intrinsic_tstates=5`; it therefore cannot absorb
  externally supplied WAIT states.
- Added IX/IY regression coverage with external WAIT enabled to verify the
  separation between bus WAIT and CPU-intrinsic timing.

## v0.97.02 — NMI intrinsic extra T-state classification

The NMI acknowledge path now explicitly distinguishes its CPU-generated fifth
T-state from externally inserted WAIT states.  The NMI acknowledge remains a
5T machine cycle, but `intrinsic_tstates=1` identifies the extra CPU-owned
clock beyond the normal M1/refresh sequence; `Z80TState.internal` marks that
clock without setting `wait`.  External WAIT extension remains separately
reported by `wait_states` and `wait=True`.  This brings NMI in line with the
existing intrinsic classification used for extended M1, memory, I/O, and
maskable interrupt-acknowledge timing.

## v0.97.01 — indexed 5T internal-cycle WAIT isolation

Indexed DD/FD memory instructions now have explicit regression coverage proving that their documented 5T address/decode interval remains CPU-internal when external WAIT is enabled. WAIT extension is applied only to the actual memory bus cycles surrounding that interval; the 5T internal event retains `wait_states=0`, `intrinsic_tstates=5`, and `Z80TState.internal=True`. This closes the remaining ambiguity between a 5T machine-cycle-shaped interval and a genuine externally visible memory transaction.


## v0.97.00 — complete ordinary 7T two-M-cycle WAIT matrix

Expanded the timing regression matrix to cover the complete ordinary Z80 7T
instruction families: immediate register loads, immediate ALU operations,
`LD A,(BC)/(DE)`, and `LD (BC)/(DE),A`.  Each is explicitly verified as a
4T M1 followed by a 3T memory cycle.  External WAIT extension is checked on
both machine cycles, while `intrinsic_tstates` remains zero throughout; this
prevents a total 7T instruction from being mistaken for a single intrinsic
7T machine cycle.

The separate indexed 5T timing forms remain classified according to their
actual M-cycle decomposition rather than being folded into this 7T class.
Zilog's instruction tables document ordinary 7T forms as `(4, 3)` and
indexed forms such as `RLC (IX+d)` as `(4, 4, 3, 5, 4, 3)`. citeturn1search17turn1search20

## v0.96.99 — explicit 7T two-M-cycle WAIT separation

Added regression coverage for the common 7T instruction forms whose timing is
`4T M1 + 3T operand/data cycle` (for example `LD r,n`, immediate ALU, and
`LD A,(BC)`/`LD (BC),A`). With external WAIT enabled, each affected machine
cycle is extended independently and reports only the inserted Tw states in
`wait_states`; `intrinsic_tstates` remains zero because these 7T forms contain
no CPU-generated extra T-state inside either bus cycle. Their per-T-state trace
therefore contains no `internal=True` states.

## v0.96.98 — interrupt acknowledge intrinsic WAIT classification

The maskable interrupt-acknowledge M1 cycle now distinguishes its two CPU-generated automatic wait intervals from externally inserted WAIT states. `Z80TimingEvent.intrinsic_tstates` reports the two inherent intervals, while `wait_states` counts only additional external extension. The per-T-state trace marks the automatic intervals with `internal=True` and leaves externally inserted Tw states with `wait=True`. This preserves the nominal 7T interrupt-acknowledge cycle while making its inherent timing distinguishable from external WAIT extension.

This follows the Zilog timing description: interrupt acknowledge is a special M1 cycle with two automatically inserted wait states for interrupt-priority propagation, and additional wait states may be added externally. citeturn0search15turn1search6

## v0.96.97 — intrinsic extended T-state classification

Extended timing traces so instruction-specific T-states remain distinguishable from externally inserted WAIT states. `Z80TimingEvent` now records `wait_states` and `intrinsic_tstates`, while `Z80TState.internal` marks CPU-owned internal clocks without changing the modeled external bus signals.

The 5T I/O cycles used by INI/IND/OUTI/OUTD and the 5T memory cycles used by their output forms retain their CPU-generated extended timing when WAIT is added. External WAIT states remain `wait=True`; intrinsic clocks remain `internal=True`. The documented 6T single-M-cycle forms such as `INC rr` and `LD SP,HL` are represented as 6T opcode-fetch M-cycles rather than flattened into a 4T fetch plus an untyped residual internal event.

Regression coverage verifies intrinsic 5T/6T timing, external WAIT extension, and the two classifications independently. The Zilog manual specifies M-cycles of 3–6 T-states, with M1 fetch cycles of 4–6 T-states and later memory/I/O operations of 3–5 T-states. citeturn0search12

## v0.96.93 — HALT refresh WAIT stretching

HALT refresh cycles are normal M1 fetch cycles with the fetched data ignored, so they now participate in the same WAIT-stretching model as opcode fetches. WAIT sampled at T2 or during subsequent Tw states holds M1/MREQ/RD/HALT active until release; RFSH/HALT begins only afterward. Fixed wait-state insertion likewise preserves HALT throughout the stretched M1 cycle. Added regressions for callback-driven and deterministic HALT WAIT extension.

## v0.96.92 — NMI acknowledge WAIT stretching

NMI acknowledge is now treated as a WAIT-stretchable external machine cycle, consistent with the Zilog description of NMI response as similar to a normal memory-read operation. WAIT is sampled at T2 and at each subsequent Tw; an asserted request inserts Tw before the refresh portion of the five-clock acknowledge cycle. The refresh/control phases remain ordered as T1, T2, Tw*, refresh, and final MREQ. Added a regression covering sampler-driven NMI WAIT extension and exact T-state signals.

## v0.96.91 — I/O and interrupt-acknowledge WAIT sampling

Refined external WAIT sampling to distinguish CPU-generated automatic wait states from user-requested extensions. Z80 I/O cycles contain one automatic TWA state; WAIT is observed at T2 and during TWA, but only an asserted WAIT during TWA adds an additional Tw. Maskable interrupt acknowledge contains two automatic Tw* states; WAIT is observed at T2 and during the automatic waits, while an asserted WAIT at the end of the automatic sequence begins additional user wait states. Each added Tw is sampled again until WAIT releases. Added regressions for I/O read/write behavior and interrupt acknowledge extension.

## 0.96.88 — M1 WAIT stretching

Opcode-fetch M1 cycles are stretchable by WAIT. WAIT is sampled at T2 and every subsequent Tw; the RFSH T3/T4 phase starts only after WAIT is released.

## v0.96.87 — opcode-fetch RFSH waveform correction

Corrected opcode-fetch and HALT refresh T-state control-signal modeling so T3 carries RFSH alone and T4 carries MREQ+RFSH. Added regression coverage for the exact four-T-state opcode-fetch waveform.

## v0.96.86 — HALT-exit waveform regression coverage

Added exact T-state regressions for HALT exit through both maskable INT and NMI. The final HALT M1 is verified as `M1+MREQ+HALT`, `M1+MREQ+RD+HALT`, `RFSH+MREQ+HALT`, `RFSH+HALT`; the subsequent interrupt acknowledge is verified as a separate machine cycle. This keeps the HALT refresh and interrupt acknowledge from being accidentally merged by future timing changes.

## v0.96.85 — HALT exit to interrupt acknowledge

Added bus-level regressions for the transition from the final HALT M1 refresh into the following interrupt acknowledge cycle. INT and NMI are sampled during the HALT M1 T4 boundary; the refresh M1 increments R once, and the subsequent interrupt acknowledge has its own M1/refresh increment. When both requests are present, NMI is acknowledged first and the maskable request remains pending.

Bus-trace regressions now explicitly verify the captured I:R refresh address for repeated DD/FD M1 cycles, DDCB/FDCB, and HALT refresh.

## v0.96.85 — HALT refresh M1 T1 correction

The HALT refresh cycle now begins with `M1 + MREQ + HALT` in T1, matching the documented behavior that every HALT cycle is a normal M1 fetch cycle with the memory data ignored. The RFSH phases remain on T3/T4 and continue to use the captured post-increment I:R refresh address.

### v0.96.83 — per-M1 refresh-address bus-state coverage

Refresh T-states now expose the Z80 I:R refresh address captured for that individual M1 cycle. Repeated DD/FD prefixes and DDCB/FDCB therefore show distinct refresh addresses instead of all refresh phases inheriting the final R value. Interrupt acknowledge retains the interrupted PC during acknowledge while its refresh phase exposes the incremented I:R address.

## v0.96.78 — interrupt-entry WZ/MEMPTR conformance

Corrected interrupt-entry WZ/MEMPTR state. NMI now leaves WZ at 0066h; IM 1 leaves WZ at 0038h; IM 2 leaves WZ at the resolved interrupt-service address. This matches the documented/reverse-engineered model that interrupt calls overwrite the prior WZ state. Added regressions for NMI, IM 1, and IM 2.

## v0.96.77 — interrupt acknowledge R7/IM 0 refresh conformance

Added regression coverage for the refresh register during NMI and maskable interrupt acknowledge, including low-seven-bit wrap while preserving R7. IM 0 supplied DD/FD prefix chains are also checked as independent 7T acknowledge M1 cycles, with R7 preserved across the complete chain. The Z80 increments R on every M1 cycle, including interrupt acknowledge, while bit 7 is not changed by the automatic increment. citeturn0search12turn0search1

## v0.96.76 — interrupt acceptance across prefix M1 sequences

Added exhaustive interrupt-boundary regression coverage for repeated DD/FD prefixes and DDCB/FDCB sequences. INT and NMI requests injected during prefix fetches remain pending until the complete prefixed instruction reaches its boundary; the prefix M1 cycles still advance R independently. IM 0 supplied DD/FD prefix chains are also checked against their individual acknowledge/refresh cycles.

## v0.96.75 — DD/FD-before-ED interrupt-boundary correction

DD/FD prefixes immediately before ED cancel their index effect but do not impose an additional interrupt-suppression delay after a valid ED instruction. Invalid ED holes retain their existing NONI interrupt delay. Added a regression covering a valid `DD ED 4A` sequence with an interrupt arriving during the prefix fetch.

## v0.96.74 — repeated DD/FD timing-total correction

Repeated DD/FD prefixes now contribute their own 4T M1 cycles to the instruction timing total. This includes repeated DDCB/FDCB forms and DD/FD cancellation before ED; the timing planner retains the underlying instruction internal cycles. Regression coverage verifies 2–4 prefix sequences.

## v0.96.73 — exhaustive repeated DD/FD prefix conformance

- Added an exhaustive 1–4 byte DD/FD prefix matrix covering all 2^1 through 2^4 combinations.
- Verified that every prefix contributes an M1/R increment while only the final DD/FD selects IX versus IY.
- Added the same exhaustive matrix for DDCB/FDCB, verifying that the DD/FD prefixes and CB prefix are the only refresh-counting fetches and that the final index prefix selects the effective address.

## v0.96.67 — invalid ED NONI interrupt-boundary conformance

- Corrected NMOS invalid ED opcode handling: ED holes are 8T `NONI` operations rather than ordinary NOPs, suppressing maskable interrupt acceptance at the immediately following instruction boundary.
- NMI remains independently eligible during the NONI suppression window.
- Corrected DD/FD immediately before ED so the ignored prefix consumes its own 4T M1 and preserves the ED instruction's HL-based decoding; the prefix also contributes the NONI interrupt-suppression edge.
- Added regressions for direct invalid ED, NMI during the suppression window, and DD/FD-ED invalid-opcode sequences.

## v0.96.66 — NMOS LD A,I / LD A,R interrupt-race conformance

- Modeled the documented NMOS Z80 behavior where a maskable interrupt arriving during `LD A,I` or `LD A,R` clears P/V even though IFF2 was enabled when the instruction began.
- The interrupt remains pending until the normal instruction-boundary acknowledge; the quirk affects the instruction's P/V result, not the interrupt scheduling model.
- Added regressions that assert INT during the second opcode fetch and verify both instructions produce cleared P/V before the subsequent interrupt acknowledge.

## v0.96.65 — ED I/O full-port-address conformance

- Corrected all ED `IN r,(C)` forms, including undocumented `ED70`, to issue the I/O read using the full BC 16-bit port address rather than C alone.
- Corrected all ED `OUT (C),r` forms, including undocumented `ED71`, to issue the I/O write using the full BC 16-bit port address.
- WZ/MEMPTR continues to use BC+1 after the ED I/O operation.
- Added regression coverage that verifies the complete 16-bit I/O address independently of the host bus's physical port-storage width.

## v0.96.64 — undocumented ED I/O conformance

- Implemented NMOS `ED70` (`IN (C)` / `IN F,(C)`) as a real 12T input operation: the byte is discarded, but S/Z/X/Y/P flags are updated and C is preserved.
- Implemented NMOS `ED71` (`OUT (C),0`) as a real 12T output operation.
- Both forms update WZ/MEMPTR to BC+1 consistently with the other ED I/O forms.
- Added dedicated functional regressions for flags, port data, WZ, and PC advancement.

## v0.96.63 — indexed H/L memory-operand substitution correction

- Corrected DD/FD indexed `LD` register/memory combinations so H and L remain the ordinary H/L registers when paired with `(IX+d)` or `(IY+d)`.
- `LD H,(IX+d)`, `LD L,(IX+d)`, `LD (IX+d),H`, and `LD (IX+d),L` (and IY equivalents) no longer incorrectly access IXH/IXL or IYH/IYL.
- Added regression coverage for both IX and IY in both transfer directions.

## v0.96.62 — functional/prefix regression-corpus restoration

- Restored the complete Z80 regression corpus after an accidental truncation of `tests/cpu/test_z80.py` in v0.96.61; no functional tests are intentionally removed by the packaging step.
- Added conformance coverage for IXH/IXL and IYH/IYL substitution, DD/FD cancellation before ED, last-prefix-wins behavior before DDCB/FDCB, and prefixed interrupt-path regressions.
- The DDCB/FDCB timing correction from v0.96.61 remains: DD/FD and CB are M1/INTA prefix cycles, while displacement and final opcode fetches are ordinary memory reads.

## v0.96.61 — IM 0 DDCB/FDCB operand-fetch correction

IM 0 now treats DDCB/FDCB correctly as a prefix sequence: DD/FD and CB are supplied through additional INTA M-cycles, while the displacement and final CB opcode are fetched through normal memory-read M-cycles. This also preserves the architectural rule that the interrupted PC is not advanced by IM 0 instruction fetches. Regression coverage and timing traces were updated accordingly.

## v0.96.60 — IM 2 vector-byte and pointer-wrap correction

IM 2 now consumes the interrupting device's supplied vector byte when one is provided, rather than unconditionally forcing the vector low byte to `FFh`. The two-byte vector-table read remains 16-bit address-wrapped, including the `FFFFh` to `0000h` boundary. Regression coverage exercises the supplied `FFh` vector byte and the wrapped high-byte fetch.

## v0.96.59 — interrupt/prefix conformance expansion

Expanded the Z80 interrupt conformance matrix with explicit coverage for NMI priority over the EI maskable-interrupt delay and IM 0 supplied-prefix execution. IM 0 prefixed instructions retain the pre-interrupt PC for operand fetches while allowing the supplied opcode to operate on IX/IY.

## v0.96.58 — NMI re-entry suppression

- Added the NMOS Z80 restriction that a second NMI cannot be accepted immediately after an NMI acknowledge; one ordinary instruction must execute between NMI responses.
- Added serialized `nmi_delay` state and regression coverage for a queued second NMI.


## v0.96.57 — RETN/RETI post-NMI interrupt window

- Added the NMOS Z80 post-NMI interrupt suppression window for `RETN`/`RETI`: when the return instruction begins with `IFF1 != IFF2`, restoring `IFF1` from `IFF2` does not permit a pending maskable interrupt to be accepted immediately.
- The following ordinary instruction executes before a pending maskable interrupt can be acknowledged.
- Added regression coverage for both the post-NMI mismatch case and the ordinary matching-IFF case.
## v0.96.56 — prefix cancellation/conformance audit

- Added regression coverage for DD/FD cancellation before ED, last-prefix-wins behavior for DD/FD sequences, and the distinct DD/FD-CB prefix path.
- Added Q/R validation for ED instructions reached through ignored DD/FD prefixes.
- Corrected immediate operand fetches so they do not increment the refresh register R; only M1/opcode fetches and interrupt acknowledge cycles advance R.

## v0.96.55 — IM 0 Q-factor completion

Corrected the IM 0 interrupt path so a flag-modifying opcode supplied by the interrupting device updates the NMOS Q factor from its resulting F register, matching ordinary instruction-boundary Q propagation. Added regression coverage for an IM 0 SCF vector.

## v0.96.54 — block-repeat Q/WZ flag fold-in

Corrected the NMOS Z80 repeat M-cycle behavior for `LDIR`/`LDDR`/`CPIR`/`CPDR` and block-I/O repeat instructions. During a repeating iteration, WZ/MEMPTR remains `PC+1` after the two-byte rewind, while undocumented X/Y flags are folded from PC bits 13/11. Repeating block-I/O operations also apply the reverse-engineered H/P adjustment for the repeat M-cycle. Added regressions for repeat-cycle X/Y and Q behavior.

## v0.96.44 — DD/FD IXH/IXL/IYH/IYL immediate loads

Corrected `DD/FD 26 nn` and `DD/FD 2E nn` so the prefixed immediate loads target IXH/IXL or IYH/IYL rather than the unprefixed H/L registers. Added regression coverage for both index registers. The remaining documented H/L register substitutions in the indexed register matrix continue to use the indexed register helpers.

## v0.96.43 — variant timing conversion validation

Validated the four NMOS speed grades against the Zilog product specification:
Z80 2.5 MHz, Z80A 4 MHz, Z80B 6 MHz, and Z80H 8 MHz. Added regression coverage
for exact nominal T-state periods, multi-T-state duration conversion, state
round-tripping of each rated clock, and rejection of negative timing durations.
No overclocking interface was added; the CPU variants remain fixed to their
documented rated clocks.

## v0.96.42 — IM 0 prefix/acknowledge conformance

Audited the IM 0 interrupt timing path against the Zilog Z80 User Manual. The first instruction byte is supplied during the interrupt-acknowledge M1 cycle; additional DD/FD/ED prefix bytes require additional acknowledge cycles, while instruction operands continue through normal memory-read cycles. Added regression coverage for ED-prefixed IM 0 execution, repeated DD/FD prefixes before ED, R-register increments for each acknowledge cycle, and external WAIT extension of each acknowledge cycle. No timing behavior was changed because the existing implementation already matched these rules.

## v0.96.41 — repeating block WZ/MEMPTR state

Repeating `LDIR`/`LDDR`/`CPIR`/`CPDR` and block-I/O repeat instructions now
update the internal NMOS Z80 WZ/MEMPTR state to the second byte of the
rewound instruction (`PC+1`). Added regression coverage for `LDIR` and `INIR`.
This state is observable through subsequent undocumented X/Y flag behavior.

## v0.96.40 — WZ/MEMPTR-dependent `BIT n,(HL)` X/Y flags

Added the internal WZ/MEMPTR state needed for the remaining documented
undocumented-flag cases around `BIT n,(HL)`. `BIT n,(HL)` now sources X/Y from
the high byte of WZ when a preceding instruction establishes it. The model
tracks the pre-add HL value for `ADD HL,ss`, the target of taken JR/DJNZ branches,
and the effective address of indexed memory transfers. Direct `BIT n,(HL)` with
no established WZ continues to use the effective HL address. WZ is serialized
with CPU state. Regression coverage verifies the pre-add address, taken-JR target,
and state restoration.

## v0.96.39 — Q-factor tracking for SCF/CCF undocumented X/Y flags

Added the undocumented Z80 Q factor needed to reproduce SCF/CCF X/Y flag
behavior. Flag-modifying instructions retain their resulting F value as Q;
flag-neutral instructions and interrupt/HALT boundaries clear Q. SCF/CCF now
source F3/F5 from A when Q is nonzero, and from `(A | F)` when Q is zero. Q is
serialized with CPU state. Regression coverage includes flag-modifying and
flag-neutral predecessors and state save/load.

## v0.96.38 — NMOS BIT (HL) undocumented X/Y flags

Corrected `BIT n,(HL)` so the undocumented X/Y flags are sourced from the high
byte of the effective HL address on the NMOS Z80 model, rather than from the
value read from memory. Added regression coverage using addresses whose high
bytes independently exercise both flags. Indexed `BIT n,(IX+d)/(IY+d)` behavior
remains separately covered.

## v0.96.37 — DD/FD CB timing and R-register correction

Corrected DDCB/FDCB timing to model the hardware sequence rather than treating the
final sub-opcode as an M1 fetch. After the DD/FD and CB M1 cycles, the displacement
and final sub-opcode are ordinary 3T memory reads; the indexed operand read follows
two internal clocks, with one additional internal clock before the write-back path.
The documented totals remain 20T for `BIT b,(IX+d)/(IY+d)` and 23T for indexed
rotate/RES/SET read-modify-write instructions.

Corrected the R-register behavior at the same time: the DDCB/FDCB displacement and
final sub-opcode do not increment R, so a normal DDCB/FDCB instruction increments R
twice. Repeated DD/FD prefixes before CB retain an M1 cycle for every prefix; the
last DD/FD still selects IX/IY, and the extra prefixes therefore add 4T and one R
increment each. Regression coverage now includes mixed repeated prefixes, timing
profiles, last-prefix selection, and R-register counts.

## v0.96.36 — DD/FD prefix cancellation before ED

DD/FD prefixes immediately followed by ED are now represented as consumed 4T M1 prefix cycles followed by the normal ED instruction timing. The ED prefix cancels the active IX/IY substitution, so sequences such as `DD ED 44` execute `NEG` rather than an indexed variant; repeated DD/FD prefixes are all retained in the timing trace. Regression coverage also verifies `DD ED 4B nn nn` remains the HL-independent ED absolute register-pair load path.

## v0.96.34 — ED decimal-rotate and absolute register-pair timing conformance

Audited the remaining ED-prefixed memory-transfer families against the Zilog
Z80 CPU User Manual. RRD/RLD are explicitly covered as 18T `(4,4,3,4,3)`
sequences, while `LD dd,(nn)` and `LD (nn),dd` are covered as 20T
`(4,4,3,3,3,3)` sequences. The implementation already matched these
profiles; this release adds regression tests so future timing changes cannot
collapse the distinct opcode fetch, operand/address reads, and memory-data
cycles.


## v0.96.46 — Q/WZ prefix-edge audit

## v0.96.47 — Remaining WZ producers
- ED absolute 16-bit load/store forms now update WZ/MEMPTR to operand address + 1.
- JP (IX)/(IY) now updates WZ/MEMPTR to the selected indexed target.
- Regression coverage added for both producer classes.

The NMOS Q-factor model now treats a DD or FD prefix immediately before SCF/CCF as a flag-neutral prefix edge, clearing the previous instruction's Q dependency before SCF/CCF computes undocumented X/Y flags. This covers the observed prefix-sensitive behavior without changing ordinary indexed decoding.

The WZ/MEMPTR model was extended for the observable producers used by the functional core: BC/DE indirect accumulator transfers, absolute accumulator/HL transfers, immediate IN/OUT, JP/CALL/RET/RST, conditional JP/CALL/RET, and indexed absolute HL transfers. Regression tests observe the resulting high byte through `BIT n,(HL)`.

# Z80 timing model — CPU-Z80-002

## v0.96.33 — ED block-I/O bus-cycle decomposition

Corrected the ED block-I/O profiles to the Zilog-documented 16T sequence
`(4,5,3,4)`. INI/IND and their repeating forms use a 5T I/O-read cycle, a 3T
memory-write cycle, and a final 4T internal cycle. OUTI/OUTD and their repeating
forms use a 5T memory-read cycle, a 3T internal cycle, and a final 4T I/O-write
cycle. Repeating forms append the documented 5T repeat cycle only when B remains
nonzero and the executor rewinds PC.

The previous trace incorrectly represented block-I/O as four 4T events and did
not expose the different bus-operation ordering of input versus output. The
corrected decomposition is corroborated by Zilog's Z80 CPU manual instruction
timing tables. citeturn1search0turn2search0

The implementation distinguishes the final non-repeat iteration from a true
repeat by the architectural PC rewind performed by the functional executor, so
CPIR/CPDR and the repeated block-I/O forms no longer lose or invent a repeat
cycle in the timing trace. The documented sequences are corroborated by Zilog's
Z80 CPU manual and instruction timing tables. citeturn0search12turn2search18


## v0.96.31 — maskable INT acknowledge control-line refinement

Refined the maskable interrupt acknowledge trace against Zilog Figure 9. The
7T acknowledge event now models the special M1 cycle as an initial M1-only
T-state, an IORQ-qualified acknowledge interval containing the two mandatory
wait states, and a final M1+MREQ refresh T-state with IORQ released. Additional
externally requested WAIT states extend the IORQ-qualified interval; the final
refresh T-state remains the last state of the acknowledge cycle rather than
being treated as another IORQ/WAIT interval. This preserves the existing 7T
machine-cycle length and IM 0/IM 1/IM 2 functional behavior while making the
phase-level control trace match the published waveform more closely.

The reference is Zilog's Z80 CPU User Manual, Figure 9, which identifies the
maskable interrupt response as a special M1 cycle, with IORQ replacing the
normal MREQ during interrupt acknowledge and two automatically inserted wait
states: https://www.zilog.com/docs/z80/UM0080.pdf

## v0.96.30 — NMI acknowledge T-state control-line refinement

Refined the five-T-state NMI dummy M1 cycle to match Zilog Figure 10. The
phase trace now begins with M1/MREQ in T1, adds RD in T2, drops M1 when the
refresh phase begins at T3, carries MREQ/RFSH through T4, and retains the
refresh-address interval in the final T state. The interrupt data bus remains
unmodeled as an input value because the NMI acknowledge ignores memory data.

Regression coverage now checks the complete five-T-state NMI phase sequence
in addition to the existing 11T NMI response and refresh-register behavior.
This is a digital control-line model derived from Zilog Figure 10; it does not
model analog propagation delays. citeturn7view0turn2view1

## v0.96.19 — Z80 speed-grade timing validation

The Z80 family timing model now distinguishes the nominal rated clock of the Z80, Z80A, Z80B, and Z80H variants from their instruction T-state counts. The variants retain the same architectural T-state/M-cycle decomposition; the nominal elapsed time of a trace is derived from the selected variant's clock frequency.

The core exposes `tstate_period_ns` and `timing_duration_ns(tstates)` for consumers that need to convert a timing trace into nominal wall-clock time. This is a clock-rate model, not an AC-electrical timing-limit model: setup/hold, rise/fall, and other datasheet limits remain separate validation work.

Validated rated clocks are 2.5 MHz (Z80), 4 MHz (Z80A), 6 MHz (Z80B), and 8 MHz (Z80H). The same instruction produces the same T-state trace across variants; only nominal elapsed time changes with the selected clock.

## v0.96.23 — BUSREQ machine-cycle sampling and HALT interaction

The former per-machine-cycle BUSREQ sampler was found to truncate traces after the functional executor had already performed later memory/I/O operations. The sampler is now explicitly constrained to one sample at the completed instruction boundary; complete bus traces and side effects are preserved, and BUSACK is appended after them. This is an honest approximation until execution can suspend and resume at an intermediate machine-cycle boundary. citeturn0search12turn0search13

## v0.96.20 — IM 0 returned timing and supplied-opcode accounting

IM 0 timing now treats the interrupt acknowledge cycle as the machine cycle that
provides the first opcode byte. The functional `step()` return value is derived
from the resulting acknowledge/operand bus events instead of adding an arbitrary
constant to the ordinary instruction timing. This corrects returned timing for
supplied `NOP`, immediate-load, `RST`, and `CALL` instructions while preserving
the existing 7T acknowledge cycle and normal memory reads for subsequent bytes.
The Zilog instruction documentation specifies that IM 0 obtains the first byte
during interrupt acknowledge and fetches later bytes with normal memory-read
cycles.

## v0.96.18 — interrupt acknowledge refresh sequencing

Corrected the functional interrupt paths so both NMI acknowledge and maskable INT acknowledge increment the refresh register `R` once, matching their M1-type acknowledge cycles. The increment preserves bit 7 and wraps the low seven bits exactly as ordinary M1 cycles do. Regression coverage now checks both NMI and IM 1 INT acknowledge, including `R=0x7F -> 0x00` and `R=0xFF -> 0x80`. The Zilog manual describes the interrupt acknowledge as an M1 cycle; BUSREQ is not accepted in place of an already accepted interrupt acknowledge. citeturn0search12turn1search20

## v0.96.17 — indexed stack/exchange timing correction

Corrected several indexed timing profiles against the Zilog Z80 CPU User Manual: `POP IX/IY` is 14T `(4,4,3,3)`, `LD SP,IX/IY` is 10T `(4,4,2)`, and `EX (SP),IX/IY` is 23T `(4,4,3,4,3,5)`. The unprefixed `EX (SP),HL` profile is also corrected to 19T `(4,3,4,3,5)`. These changes correct both aggregate timing and the externally visible M-cycle decomposition rather than merely padding the final cycle. citeturn3search17turn3search0turn3search4

## v0.96.16 continuation

Internal timing cycles are now explicitly marked in both `Z80TimingEvent.signals` and `Z80TState.signals` with `INTERNAL`. This does not invent external bus control lines: it identifies clocked CPU-internal T-states so consumers of the timing trace can distinguish them from an omitted or unknown phase. Existing instruction-specific internal M-cycle lengths are unchanged.


The timing layer supports external WAIT and BUSREQ samplers. Memory cycles sample WAIT at T2 and subsequent Tw boundaries. I/O cycles additionally contain a CPU-generated TWA state; WAIT is sampled at T2 and during TWA, and an asserted WAIT during TWA adds user Tw states. Interrupt acknowledge similarly contains two CPU-generated Tw* states; external WAIT extends the acknowledge only after that automatic sequence, with each added Tw sampled until release. This separates edge-driven WAIT behavior from the deterministic `set_wait_states()` test/harness control.

**BUSREQ is currently an instruction-boundary approximation, not a mid-instruction machine-cycle implementation.** The functional executor performs all instruction memory/I/O side effects before `step_timed()` assembles the trace. The external BUSREQ sampler is therefore called once after the complete instruction/interrupt/HALT operation, using the last external machine-cycle number and its final T-state count. If accepted, BUSACK is appended after the complete operation trace and before the next instruction. The trace is never truncated at an intermediate M-cycle, because doing so would omit bus cycles whose architectural side effects have already occurred. `request_bus()` has the same instruction-boundary behavior. Exact BUSREQ sampling at every machine-cycle boundary, suspension of the remaining instruction, and resumption after the external bus-available `Tx` interval require a resumable micro-operation executor and remain open CPU-Z80-002 work. The sampler callbacks are external and are not serialized.

## v0.96.06 continuation

WAIT insertion is now positioned at the Z80 machine-cycle boundary where WAIT is sampled: after T2 and before T3. Each deterministic Tw state holds the active memory/I/O read or write strobes, and the normal T3 phase follows the final Tw state. This replaces the previous simplified placement of WAIT states after the nominal T3 slot. The deterministic `set_wait_states()` API remains a fixed test/harness abstraction; external clock-edge WAIT input sampling remains a separate task.


BUSACK ownership is explicit at the CPU boundary: deasserting BUSREQ does not asynchronously clear BUSACK; the next CPU clock/step boundary returns bus ownership, after which pending interrupt requests may be recognized. This keeps the external bus-master interval distinct from the following instruction cycle.

The Z80 timing layer is built on the existing functional bus-access path rather than maintaining a second instruction executor. `Z80.step_timed()` executes one instruction and returns a tuple of `Z80TimingEvent` entries; `Z80.last_timing` retains the most recent trace.

Each event currently contains:

- machine-cycle number;
- cycle kind: `opcode_fetch`, `memory_read`, `memory_write`, `io_read`, `io_write`, or `internal`;
- nominal T-state count;
- address and data for external bus accesses;
- nominal active control signals.

`Z80.last_tstates` additionally exposes one `Z80TState` entry per T-state. Each entry records the machine-cycle number, T-state number, phase-level active signal set, bus address/data when applicable, and whether that T-state was inserted by WAIT. BUSACK entries explicitly mark the address/data/control buses as high impedance. `set_wait_states()` provides deterministic external WAIT insertion for memory and I/O cycles. `request_bus()` / `release_bus()` model instruction-boundary BUSREQ/BUSACK ownership without executing instructions while the bus is granted.

Prefix bytes are treated as M1 opcode-fetch cycles rather than ordinary operand reads. HALT refresh, NMI acknowledge, and maskable interrupt acknowledge are represented explicitly; IM 2 additionally exposes the two vector-table memory reads.

IM 0 now accepts an externally supplied interrupt opcode through `request_int(vector)`; that byte is carried by the 7T interrupt-acknowledge event, and any additional instruction bytes are fetched through the normal memory path from the interrupted PC. The current cycle lengths are 4 T-states for opcode fetch/HALT refresh, 3 for ordinary memory read/write, and 4 for I/O read/write. Interrupt response has explicit NMI acknowledge (5 T-states) and maskable interrupt acknowledge (7 T-states, including the two mandatory wait T-states). Any remaining instruction T-states are represented as an internal cycle. This matches the Zilog manual's basic distinction between T-states and M-cycles, but it intentionally does not claim phase-level pin accuracy yet.

## v0.96.12 — interrupt acknowledge phase timing

Interrupt control-cycle tracing now distinguishes the two documented cases. NMI uses a 5T dummy opcode-fetch-like M1 cycle with MREQ/RD/RFSH control outputs; the data bus value is ignored. Maskable INT uses the special 7T M1/IORQ acknowledge cycle, with M1 preceding IORQ so daisy-chain priority logic can settle and the mandatory wait interval represented explicitly. The interrupt input itself is no longer incorrectly exposed as an output control signal. NMI and INT acknowledge tests now validate the per-T-state control-line trace as well as total machine-cycle timing. The Zilog manual documents the NMI response as a normal-memory-read-like M1 sequence and the maskable acknowledge as a special M1+IORQ cycle with two automatically inserted wait states. citeturn2search2turn3search0

## v0.96.11 — HALT refresh and exit timing

HALT refresh is now represented as a real 4T M1 cycle with the HALT status signal exposed in the phase trace. The refresh cycle increments R exactly as an M1 cycle does. Pending NMI/eligible INT requests are sampled at the end of that HALT M1 cycle; HALT is exited there, and the corresponding interrupt acknowledge cycle begins on the following CPU boundary. This follows the Zilog description that interrupt inputs are sampled on the rising edge of T4 and that the following cycle is the interrupt acknowledge cycle. citeturn1search13turn1search1

## v0.96.13 — interrupt/BUSREQ interaction (historical per-cycle model superseded)

The former regression treated BUSREQ as accepted at the end of the interrupt-acknowledge M-cycle. The current implementation instead samples the callback after the complete interrupt-entry operation, including stack writes, because functional execution is atomic and cannot suspend between those bus cycles. See the current BUSREQ limitation above. The underlying rule that BUSREQ active at an instruction boundary prevents interrupt acceptance remains applicable. citeturn0search12turn0search14


### v0.96.20

- IM 0 now models supplied prefix bytes as additional interrupt-acknowledge M-cycles rather than ordinary opcode fetches.
- Each additional IM 0 prefix/final-opcode acknowledge cycle is 7 T-states, matching the normal M1 fetch plus the two mandatory interrupt-acknowledge wait states.
- IM 0 operand bytes are fetched with normal memory-read cycles from the pre-interrupt PC while the architectural PC remains unchanged until the supplied instruction itself changes it.
- Added coverage for prefixed IM 0 execution, `LD A,n`, `CALL nn`, and `DD CB d,op` timing.

## Remaining CPU-Z80-002 work

1. Replace remaining nominal cycle decomposition with the exact per-instruction M-cycle sequence from the Zilog timing tables; internal cycles are now explicitly tagged in the trace, while instruction-specific lengths remain under validation.
2. Refine remaining interrupt/control-cycle edge cases against the exact Zilog timing-table transitions.
3. Replace any remaining phase-level simplifications with the documented control-line transitions.
4. Validate exact BUSREQ/BUSACK release and reacquisition behavior, including the bus-available interval and interaction with HALT/interrupt requests. The model now keeps BUSACK asserted after BUSREQ is deasserted until the next CPU stepping boundary, and pending NMI/INT requests remain deferred while the CPU owns no bus.
5. Validate remaining HALT edge cases against the complete timing diagram. Direct BUSREQ during HALT refresh is now covered; remaining work is the full set of simultaneous HALT/NMI/INT/control-line combinations.
6. Validate remaining interrupt acknowledge edge cases, including additional WAIT/BUSREQ interactions.
7. Validate Z80, Z80A, Z80B, and Z80H timing limits separately from functional semantics.

Primary timing reference: Zilog, *Z80 CPU User's Manual*, UM008011. The manual states that instruction execution is expressed in machine cycles and T-states and provides the detailed instruction timing tables and basic fetch/read/write/I/O timing diagrams.



## v0.96.04 — opcode-family timing matrix

Expanded instruction-specific timing profiles to cover ordinary register/memory transfers, immediate ALU operations, 16-bit immediate/address transfers, CB `(HL)` bit/rotate/RES/SET groups, ED register/I/O and memory-transfer groups, and block-I/O transactions. Corrected two functional decoder issues found while validating the matrix: base `LD r,(HL)` no longer consumes the following byte as an erroneous displacement, and register/memory timing profiles now distinguish memory reads from writes.

Regression coverage now exercises these opcode families directly; the full suite passes with 1,527 tests passed and 4 skipped.

## v0.96.01

Word-sized operand loads now use the real memory-read bus path, so both bytes appear in timing traces. This covers direct and indexed word-load timing regressions.


## v0.96.02 — instruction-specific M-cycle decomposition

The timing planner now uses the documented Zilog/Mostek machine-cycle breakdown for major instruction groups instead of placing all residual T-states at the end of an instruction. Covered groups include `ADD HL,ss`, 16-bit `INC/DEC`, `PUSH`/`POP`, `CALL`/`CALL cc`, `RET`/`RET cc`, `RST`, `JR`/conditional `JR`, `DJNZ`, `EX (SP),HL`, indexed stack/exchange operations, and indexed memory read/write/modify operations. Special M1 lengths such as the 5T `PUSH`/`RST`/conditional-return cases and the 5T indexed address-calculation phases are represented explicitly.

The planner preserves deterministic and sampled WAIT states when applying instruction-specific timing profiles. Special 5T M1 cycles such as PUSH, RST, and taken DJNZ retain their extra internal T-state, while WAIT remains inserted after T2 and before refresh; refresh is not itself stretched.

The base decoder also had an unreachable `PUSH`/`POP` branch that returned 4T before executing the actual stack operation. That dead path was removed; stack instructions now reach the real memory-access implementation and consequently appear correctly in timing traces.

The Zilog manual documents, for example, `ADD HL,ss` as 3 M-cycles / 11T `(4,4,3)`, `CALL nn` as 5 M-cycles / 17T `(4,3,4,3,3)`, and `EX (SP),HL` as 5 M-cycles / 19T `(4,3,4,3,5)`. These are now represented directly rather than as a residual aggregate. citeturn2search0turn2search1turn3search0


### v0.96.16 control-flow conformance

The timing regression suite now exercises the complete conditional RET family,
CALL/JP/RET/RST, JR, and DJNZ taken/not-taken cases. These tests verify the
M-cycle decomposition rather than only aggregate instruction totals, including
the one-T-state conditional RET decision cycle and the internal timing of taken
relative branches.

## v0.96.29 — documented memory/M1 T-state control-line phases

Corrected the phase-level `Z80TState.signals` model for ordinary memory and
opcode-fetch cycles. The previous trace represented the first T-state as an
empty setup interval and consequently shifted `MREQ`/`RD` relative to the
documented waveforms. The trace now asserts `MREQ` during T1 of memory cycles,
asserts the appropriate read/write strobe during the transfer portion, and
models opcode-fetch refresh as the M1/MREQ/RD/RFSH sequence shown in Zilog
Figure 5. Machine-cycle lengths and WAIT insertion are unchanged.

Regression coverage now checks the exact four-T-state opcode-fetch phase shape
and the corresponding three-T-state memory read/write shapes, including WAIT
states retaining the active bus strobes. This is a digital control-line model
against the published timing diagrams, not an analog propagation-delay model.

## v0.96.28 — rated Z80 variant clock validation and HALT interrupt priority

The Z80-family timing model now treats the selected Z80/Z80A/Z80B/Z80H variant
as authoritative for nominal clock rate during state restoration. A serialized
state whose `clock_hz` does not match its variant is rejected instead of silently
creating an unrated timing variant. Regression coverage verifies the rated
2.5/4/6/8 MHz model and rejects an inconsistent restored clock.

HALT interrupt coverage also now explicitly verifies the documented priority
when NMI and a maskable INT are both pending at a HALT refresh boundary: the
HALT refresh completes, HALT exits, and the following acknowledge cycle services
NMI first while the maskable request remains pending. Zilog documents NMI as
higher priority than the normal interrupt during HALT exit. citeturn3search0turn3search1

The variant clock values represented here are the project's historical nominal
Z80/Z80A/Z80B/Z80H rates, not a claim that every later Z80-family ordering used
those same limits.

## v0.96.27 — interrupt acknowledge WAIT extension

Corrected the interrupt-acknowledge timing path so the documented two mandatory
wait states are represented explicitly and externally requested WAIT states can
extend the acknowledge cycle rather than replacing those mandatory waits.
`set_wait_states()` and the external WAIT sampler now apply to `int_ack` cycles.
The sampler is checked at T2 and subsequent wait boundaries, and the resulting
T-state trace distinguishes the mandatory/extended WAIT interval from the final
acknowledge portion. IM 0 additional acknowledge cycles use the same path.

This addresses an emulator timing-model gap; it does not claim pin-level analog
timing beyond the digital control-line model. The Z80 documentation states that
two wait states are automatically added to the interrupt acknowledge cycle and
that additional wait states may be added externally. citeturn5search0turn5search1

## v0.96.26 — BUSREQ during HALT refresh

Corrected direct BUSREQ handling while the CPU is HALTed. A BUSREQ asserted
before the next HALT refresh no longer skips that 4T M1 refresh cycle. BUSREQ is
sampled at the refresh cycle's final T-state; only then does BUSACK/high-impedance
bus ownership begin. If an interrupt is pending at the same boundary, BUSREQ takes
precedence and the interrupt remains pending until the external bus master releases
the bus. After release, the HALTed CPU performs its next refresh cycle and then
starts the interrupt acknowledge cycle on the following boundary. Regression tests
cover both the refresh-before-BUSACK sequence and deferred maskable INT.

This remains a CPU-boundary model: the externally controlled bus-master interval
continues to have no fabricated duration. citeturn0search13turn0search12

## v0.96.25 — EI interrupt-delay boundary

Corrected maskable-interrupt acceptance around `EI`. The instruction immediately
following `EI` now executes before a pending maskable interrupt can be
acknowledged. Consecutive `EI` instructions retain the second instruction's
interrupt-delay protection rather than prematurely consuming it. NMI remains
unaffected by the maskable-interrupt delay. Regression coverage includes
`EI; NOP`, `EI; HALT`, and consecutive `EI` sequences.

This is an instruction-boundary correction; it does not by itself claim that all
remaining HALT/interrupt control-line phases have been reduced to transistor- or
pin-level timing.

## v0.96.24 — BUSACK release/reacquisition boundary regression coverage (historical per-cycle acceptance superseded)

The BUSREQ/BUSACK model now has explicit regression coverage for the two CPU-side
edges of the bus-available interval. When BUSREQ is accepted at the final T-state
of a machine cycle, the trace records the subsequent BUSACK/high-impedance state
without assigning a fabricated duration to the externally controlled `Tx` interval.
After `release_bus()`, BUSACK remains asserted until the next CPU stepping boundary;
the following step returns to normal instruction execution. A later BUSREQ request
must then be asserted again before BUSACK can be reacquired.

This follows the Zilog timing description: BUSREQ is sampled at the rising edge of
the last clock of a machine cycle, and the CPU places its buses into high impedance
at the rising edge of the next clock. The bus may then remain under external control
for an arbitrary number of clock cycles. citeturn2search21turn2search3


## v0.96.52 — final block-I/O and absolute-store WZ corrections

- Corrected `LD (nn),A` WZ/MEMPTR to `(A << 8) | ((nn + 1) & 0xFF)`, preserving the low-byte increment and carry behavior.
- Corrected terminal `OUTI`/`OUTD` WZ/MEMPTR to use BC after B is decremented; `INI`/`IND` continue to use the pre-decrement BC value.
- Added regression coverage for the distinct input/output block-I/O MEMPTR producer rules.

## v0.96.51 — WZ/MEMPTR producer corrections

- Corrected `LD (nn),A` and the indirect `LD (BC/DE),A` producer model to use the accumulator high byte for WZ, while `LD A,(BC/DE/nn)` continues to use the source address plus one.
- Corrected `EX (SP),HL/IX/IY` to leave WZ equal to the newly loaded register value.
- Corrected base `RET` to copy the popped target into WZ.
- Corrected immediate `IN A,(n)` and `OUT (n),A` WZ generation to use the pre-instruction accumulator as the high address byte and to retain 16-bit carry behavior.
- Added regression coverage for these WZ/MEMPTR distinctions.

## v0.96.50 — Q-factor POP AF correction

- Corrected NMOS Z80 Q-factor handling for `POP AF`: loading F directly does not count as a flag-modifying instruction for subsequent SCF/CCF undocumented X/Y behavior.
- Added a regression proving `POP AF` clears the prior Q dependency while preserving the loaded F value.
- Z80 regression suite: 129 passed.

## v0.96.49 — WZ/MEMPTR correction and terminal block audit

- Corrected 16-bit `ADD HL,rr`, indexed `ADD IX/IY,rr`, and ED `ADC/SBC HL,rr` WZ/MEMPTR to the pre-operation destination plus one.
- Corrected `JP (HL)`, `JP (IX)`, and `JP (IY)` so they leave WZ/MEMPTR unchanged.
- Added terminal-iteration WZ/MEMPTR handling for `CPI`/`CPD`/`CPIR`/`CPDR` and non-repeating block I/O; repeating iterations continue to use the second opcode byte.
- Added regression coverage for these distinctions.

## v0.96.48 — broader WZ/MEMPTR producer audit

- Indexed `(IX+d)`/`(IY+d)` memory operations now establish WZ/MEMPTR at the effective address, including INC/DEC, LD, ALU, and DDCB/FDCB operations.
- ED `IN r,(C)` and `OUT (C),r` establish WZ at `BC+1`.
- ED `RRD`/`RLD` establish WZ at `HL+1`.
- `EX (SP),HL/IX/IY` establishes WZ from the original stack address.
- RETN/RETI aliases now preserve the popped return address in WZ.
- Block-I/O WZ updates now use the pre-decrement BC value, with repeat iterations retaining the existing PC+1 behavior.
- Regression coverage now exercises these producer classes.

## v0.96.79 — interrupt sampling at repeating block-instruction boundaries

Added bus-level regressions that request INT or NMI from the memory-write side
of an `LDIR` iteration. The request is not accepted in the middle of the
instruction: the repeat M-cycle completes, the PC remains rewound to the
`LDIR` opcode for the next iteration, and the pending interrupt is accepted at
the following instruction boundary. The interrupt therefore pushes the
rewound PC rather than the original post-opcode PC. This explicitly covers the
Z80 rule that interrupts are accepted only between instructions, while a
repeating block instruction re-executes from its two-byte opcode address after
each repeat iteration.


## v0.96.80 — interrupt-acknowledge bus address and refresh phase

The maskable interrupt-acknowledge trace now exposes the interrupted PC as the
acknowledge-cycle address. The final T-state of the special M1 acknowledge cycle
is modeled with MREQ and RFSH asserted for the refresh phase. IM 0 supplied-opcode
acknowledge cycles use the same pre-interrupt PC address. Regression coverage was
added for IM 1 and IM 0.


### v0.96.83
- Extended regression coverage from machine-cycle refresh addresses to individual RFSH T-states.
- Repeated DD/FD prefixes, DDCB/FDCB, HALT refresh, and interrupt acknowledge now verify that each RFSH T-state uses the refresh address captured for that specific M1 cycle.
- The interrupted PC remains the address for the acknowledge portion of INT/IM0; only the RFSH phase switches to the I:R address.
### BUSREQ at the final T-state (historical per-cycle sampler superseded)

The former sampler used the final T-state of each external machine cycle. That behavior has been removed because it truncated timing traces after later functional bus side effects had already occurred. The current sampler is explicitly instruction-boundary-only; see the current BUSREQ limitation above.



## v0.96.95 — special machine-cycle timing audit

Expanded instruction-specific timing coverage for the special machine-cycle
profiles that are easy to flatten into generic 4T fetch/read/write events.
The 5T M1 profiles for `PUSH`, `RST`, and taken `DJNZ` are now regression-tested
at the T-state signal level. ED block-I/O instructions are also regression-tested
as their documented 16T decompositions: input forms use `(4,5,3,4)` and output
forms use `(4,5,3,4)` with the 5T middle bus cycle represented by the correct
I/O or memory operation. This keeps the bus trace distinct from the functional
16T instruction total. The Zilog timing manual specifies that machine cycles
may have 3–6 T-states and that M1 fetches may be 4–6 T-states. citeturn0search12turn0search13


## v0.97.05 — block-instruction WAIT isolation

The ED block transfer/search and block-I/O timing profiles now have explicit regression coverage for externally inserted WAIT states.  The documented 5T machine-cycle portions remain ordinary bus cycles with their CPU-intrinsic clocks represented separately, while the additional 5T repeat interval of LDIR/LDDR, CPIR/CPDR, INIR/INDR, and OTIR/OTDR remains a CPU-internal event.  A fixed external WAIT therefore extends the opcode fetches and actual memory/I/O cycles only; it does not extend the intrinsic portion or repeat interval.  This follows the Zilog timing model in which WAIT lengthens external memory/I/O machine cycles, while the instruction tables distinguish the special 5T/extra timing used by block instructions. citeturn0search12turn0search13

## v0.97.06 — complete ED block timing matrix and repeat WAIT sampling

Expanded the ED block-instruction timing regression matrix to all transfer,
compare, input, and output directions, including both terminal and repeating
iterations. Terminal iterations remain 16T; repeating iterations remain 21T.
The additional 5T repeat interval is represented as a CPU-internal event and
is therefore excluded from WAIT sampling. The external opcode and operand
cycles remain independently stretchable by WAIT. This is consistent with the
Zilog instruction tables, which specify 21T repeating `LDIR`/`LDDR` iterations
and 16T terminal iterations. citeturn0search18

## v0.97.06 — ED block-I/O opcode-fetch/refresh distinction

The block-I/O audit now explicitly distinguishes the functional fetch stream
from the documented machine-cycle total. `INI/IND/INIR/INDR/OUTI/OUTD/OTIR/OTDR`
are documented as four machine cycles and 16T for a terminal iteration, with
`(4,5,3,4)` timing; repeating iterations add 5T. The functional decoder still
performs separate ED-prefix and block-opcode fetch operations, and the refresh
register advances for both. The timing planner therefore retains the documented
four-cycle/16T external timing rather than exposing a fifth machine cycle while
regression tests independently verify the two M1 fetches and the resulting R
increment. citeturn1search0turn3search0

## v0.97.07 — ED block-I/O M1/refresh timing

The ED block-I/O family (`INI`, `IND`, `INIR`, `INDR`, `OUTI`, `OUTD`,
`OTIR`, `OTDR`) now preserves the two physical M1 opcode fetches in the
timing trace.  The ED prefix and block opcode each perform a normal 4T M1
fetch and therefore each has its own refresh phase and WAIT sampling.

The 16T terminal iteration is represented as:

- 4T ED-prefix M1 fetch
- 4T block-opcode M1 fetch
- 1T CPU-internal interval
- 4T I/O cycle + 3T memory cycle for `INI`/`IND` (reversed bus order for `OUTI`/`OUTD`)

The 5T repeat interval remains a separate CPU-internal cycle, producing 21T
for a repeating iteration.  This representation preserves the documented
aggregate timing while retaining the physically significant M1 refresh and
WAIT behavior that was lost when the second opcode fetch was folded into a
5T bus cycle.
## v0.97.45 — DD/FD-prefixed conditional CALL timing

Added explicit per-machine-cycle timing profiles for `DD/FD + CALL cc,nn`. The
index prefix is functionally ignored but still consumes its own 4T M1 fetch.
Taken conditional CALL therefore traces as 4T prefix fetch + 4T opcode fetch +
3T/4T operand reads + 3T/3T stack writes (21T total), while a not-taken form
retains the two 3T operand reads (14T total including the prefix). Regression
coverage now exercises all eight condition codes in both taken and not-taken
forms.

