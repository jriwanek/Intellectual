# AMD Am9511A reference behavior

The AMD Am9511A is modeled as the historical AMD reference name for the
8231A arithmetic processor rather than as a second, divergent arithmetic
implementation. AMD documentation identifies the 8231A as an AMD-invented
device commonly referred to as the Am9511A. The emulator therefore exposes
an `Am9511A` class sharing the 8231A command, stack, handshake, and arithmetic
implementation.

## Reference corrections

The reference model also closes two inaccuracies in the initial 8231A model:

- The status register now uses the documented bit positions: BUSY bit 7, SIGN
  bit 5, ZERO bit 4, ERROR bits 3-1, and CARRY bit 0.
- The floating-point representation now uses the documented 32-bit layout:
  mantissa sign bit 31, a 7-bit unbiased two's-complement exponent in bits
  30-24, and a 24-bit fractional mantissa in bits 23-0. Negative values use
  the two's complement of the complete positive representation.

The documented format requires normalized non-zero mantissas with bit 23 set;
zero is represented by all zero bits.

## AMD-facing API

`emulator.devices.apu8231.Am9511A` provides the historical AMD part name and
uses a 3 MHz default clock for the standalone model. A caller can select a
different supported clock explicitly without changing the arithmetic model.

No machine-specific I/O mapping is introduced in this phase. CPU interrupt
wiring and system-specific wait-state circuitry remain part of later machine
integration work.

## Validation

Added conformance coverage for:

- AMD class identity and inheritance from the 8231A implementation.
- Documented command-family decoding.
- Status-bit positions.
- 7-bit exponent / 24-bit mantissa floating-point encoding and decoding.
- Floating-point arithmetic using the corrected reference representation.

Full suite result: **886 passed, 1 skipped**.
