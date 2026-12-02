# Intel 4289 standard memory interface

## Scope

This phase adds a standalone functional model of the Intel 4289 Standard
Memory Interface for the MCS-4/MCS-40 ecosystem.

The 4289 is documented as a single-chip replacement for the 4008/4009 set. It
interfaces a 4004 or 4040 with standard memory and external I/O, provides a
12-bit program-memory address, stores the eight-bit value supplied by `SRC`,
and supports `RDR`, `WRR`, `RPM`, and `WPM`. Intel documents sixteen
four-bit I/O channels and standard program-memory configurations through the
4289. See the Intel MCS-40 User's Manual, Chapter 4, pp. 4-20 through 4-27.

## Implemented

`Intel4289` provides:

- sequential latching of the three four-bit address nibbles;
- decoded `A0-A7` and `C0-C3` address outputs;
- an eight-bit `SRC` register;
- sixteen logical four-bit I/O channels;
- `RDR`/`WRR` input/output paths;
- `IN` and `OUT` control state;
- externally presented eight-bit program-memory data;
- `RPM` and `WPM` operations;
- `PM` control state;
- `FIRST/LAST` half-byte selection with reset and per-operation toggling;
- optional external 4-KiB program-memory backing for functional tests;
- reset, save/load, and non-consuming `peek()` inspection.

The model follows the documented address mapping: the first address nibble is
presented on `A0-A3`, the second on `A4-A7`, and the third on `C0-C3`. The SRC
register similarly provides the eight-bit address used for I/O and
read/write-program-memory operations. The manual also documents the
FIRST/LAST flip-flop and its automatic toggle after each RPM or WPM operation.

## Deliberate boundary

This phase does not claim phase-level electrical emulation of the 4289. The
CPU's X1/X2/X3 sequencing, clock-phase interaction, actual bus contention,
external chip-select decoding, and a complete 4040 + 4289 + 4101/4702A/4316
machine topology remain later integration work.

The optional `program_memory` argument is a functional test convenience. The
4289 itself is still treated as an interface device rather than as the owner
of a historically fixed memory array.

## Validation

Dedicated regression coverage verifies:

1. twelve-bit address latching and A0-A7/C0-C3 decoding;
2. SRC selection of the sixteen logical I/O channels;
3. RDR and WRR data paths;
4. RPM lower/upper nibble selection and FIRST/LAST toggling;
5. WPM control state;
6. optional external 4-KiB program-memory access;
7. state save/load and reset behavior.

Full regression result:

```text
1131 passed, 3 skipped
```

## References

- Intel Corporation, *MCS-40 User's Manual*, November 1974, Chapter 4,
  "4289 Standard Memory Interface", pp. 4-20 through 4-27.
- Intel Corporation, *MCS-40 Microcomputer Set Advance Specifications*,
  September 1974, 4289 Standard Memory Interface section.


## Phase 10-111 follow-up — RPM F/L sequencing

The 4040/MCS-40 bus now models the documented 4289 F/L half-byte state for
RPM. After reset, the F/L state is low, so the first RPM returns the last
four bits of the selected program byte; each RPM toggles the state, making the
next RPM return the first four bits. This remains a logical bus model; exact
X1/X2/X3 pulse timing and electrical waveform behavior remain deferred.


## Phase 10-112 follow-up — program-memory chip-select boundary

Intel documents that during RPM and WPM the 4289 does not transfer the high
four SRC bits to C0-C3; instead those outputs are forced to `1111`, allowing
external decoding to select the read/write program-memory subsystem. The
standalone model now exposes that distinction through `pin_outputs()`: normal
address presentation retains the decoded page, while an active RPM/WPM
program-memory strobe forces C0-C3 to `0xF`. The model also documents the
F/L polarity explicitly: high selects the first/lower half-byte and low
selects the last/upper half-byte. Exact X1/X2/X3 timing and external page
decoding remain deferred.

Validation: **2 dedicated Phase 10-112 assertions; full suite 1258 passed,
4 skipped**.

## Phase 10-115 follow-up — WPM timing classification and machine-state persistence

The 4040 timing adapter now distinguishes the `WPM` opcode (`E3`) from the
ordinary MCS-40 I/O-write opcode range. This matters because WPM is both a
program-memory operation and a write transaction; it must expose `PM` while
retaining the write indication.

The 4040 machine save-state now also preserves the external programmable-memory
state introduced by the WPM extension:

- the complete 8 KiB external program-write backing store;
- the selected 256-byte page;
- the lower/upper nibble phase of the next WPM;
- the RPM F/L half-byte phase.

Older saved states remain loadable by supplying the documented default values
when these fields are absent.

Validation: **18 dedicated 4289/WPM tests passed; full suite 1266 passed,
4 skipped.**
