# Intel 8231/8231A arithmetic processing unit

Implemented the standalone Intel 8231/8231A arithmetic-processing peripheral.

## Interface model

`emulator/devices/apu8231.py` models the generic peripheral boundary without
inventing a machine-specific I/O address. It provides:

- 8-bit command/data transfers
- command/data selection through separate `write_data()` and `write_command()` operations
- status reads
- READY/busy behavior
- END completion indication and EACK clearing
- SVREQ service-request indication and SVACK clearing
- reset behavior
- deterministic clock-cycle execution scheduling
- state serialization

The 8231A documentation specifies CS/A0/RD/WR combinations for data entry,
data removal, command entry, and status reads, and specifies that RESET
terminates execution while preserving stack contents and command state.

## Stack and formats

The model implements the documented eight-level, 16-bit-wide stack:

- 16-bit fixed-point: eight operands
- 32-bit fixed-point: four operands
- 32-bit floating point: four operands
- data entry is least-significant byte first
- data removal is most-significant byte first
- result/data removal rotates removed bytes to the bottom of the stack

The 8231A floating-point representation is implemented separately from IEEE
single precision: an unbiased exponent and normalized fractional mantissa are
used, with the mantissa sign represented by the high-order sign bit. This is
the historical 8231A/Am9511A representation, not an IEEE-754 interchange
format.

## Command families

Implemented command decoding and reference behavior for:

- floating-point arithmetic and transcendental functions
- 16-bit fixed-point arithmetic
- 32-bit fixed-point arithmetic
- fixed/floating conversions
- sign changes
- stack push/pop/exchange operations
- the PUPI constant push operation
- service-request command bit

The command execution scheduler uses the documented minimum execution time
for commands whose published timing is data-dependent; the implementation
keeps the functional result deterministic rather than pretending to reproduce
the device's internal data-dependent microalgorithm cycle for cycle.

## Validation

Added `tests/test_8231.py` covering:

- floating-point addition and busy/READY timing
- 16-bit fixed-point addition and status
- stack byte ordering and rotation
- PUPI/service-request behavior
- RESET preservation of stack/command state
