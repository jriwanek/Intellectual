# Intel 4308 MCS-40 ROM/I/O

## Scope

This phase adds a standalone functional model of the Intel 4308, the MCS-40
1024 × 8 mask ROM with four-bit programmable I/O. Intel's MCS-40 User's Manual
describes the 4308 as a 1024 × 8 ROM whose address decoding uses the first ten
address bits, with package selection supplied by metal-mask options. The manual
also describes four I/O lines with mask-programmable input/output behavior,
optional input buffering, and the common CL/LD/strobe function. citeturn0search17

## Implemented

`emulator/devices/mcs40.py` now contains `Intel4308` with:

- 1024-byte read-only program storage;
- configurable package/chip selection value;
- four independently configured input/output lines;
- optional per-line input inversion;
- optional per-line output inversion;
- optional buffered input capture on the common strobe;
- optional per-line output clearing on the common strobe;
- reset, save/load, and non-consuming inspection.

The model keeps the mask-programmed configuration explicit. It does not infer
metal-mask options from a later machine configuration.

## MCS-4/40 bus attachment added later

The follow-on integration now connects `Intel4308` to `MCS4Bus`, which is also
inherited by the 4040 `MCS40Bus`:

- the 4308 two-bit package-select value selects one of four 1 KiB program
  windows;
- the 4308 ROM window is selected from the 12-bit MCS-4 program address,
  with the low ten bits addressing the 1024 × 8 array;
- the low four bits of the 8-bit SRC value select the 4308 package (upper two
  bits) and one of its four I/O ports (lower two bits), matching the documented
  4308 SRC behavior;
- 4004 WRR/RDR dispatch uses the full SRC value when an attached 4308 claims
  the selected package;
- both the 4004 and 4040 machine classes expose `attach_4308()` and preserve
  attached 4308 state through save/load.

This is still a logical bus integration. It does not claim to reconstruct the
analog CM-ROM, X2/X3, or propagation-delay behavior of the physical device.

## Regression coverage

`tests/test_4308.py` verifies:

1. 1024-byte ROM addressing;
2. read-only ROM behavior;
3. mixed input/output lines;
4. buffered input and strobe capture;
5. per-line input inversion;
6. per-line output clear on strobe;
7. per-line output inversion;
8. state round-trip including mask-option configuration;
9. 4308 program-window selection through `MCS4Bus`;
10. SRC-based package/port selection through the 4004 I/O path.

## Validation

Dedicated 4308 tests: **13 passed**.

The complete suite is run before release; the resulting count is recorded in
the release notes/TODO entry.
