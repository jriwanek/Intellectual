# AMD Am9512 reference behavior

The AMD Am9512 is the AMD reference member of the same 8-bit, stack-oriented
floating-point processor class as the Intel 8232. AMD documentation describes
the Am9512 as supporting 32-bit and 64-bit binary floating point, add/subtract/
multiply/divide, an 8-bit data bus, programmed I/O or DMA transfers, and END/
ERROR signaling.

## Implemented

- `Am9512` reference model derived from `Intel8232`.
- `Am9512_1` 3 MHz speed-grade variant.
- Base `Am9512` uses the documented 2 MHz AM9512DC speed grade.
- Shared binary32/binary64 format behavior.
- Shared 8232/Am9512 command encodings.
- Shared status register layout: BUSY bit 7, SIGN bit 6, ZERO bit 5,
  reserved bit 4, DIVIDE bit 3, UNDERFLOW bit 2, OVERFLOW bit 1,
  reserved bit 0.
- Shared stack and host-handshake behavior.
- Reference-format and arithmetic conformance tests.

## Historical distinction

The Am9512 is not treated as an alias for the Am9511A. AMD's manual describes
the Am9512 as the follow-up to the Am9511A and explicitly notes that the data
formats differ. The Am9512 uses 32-bit and 64-bit binary floating-point
formats and omits the Am9511A's derived transcendental functions.

The Intel 8232 is therefore modeled as the Intel implementation of this
Am9512-class behavior, while the AMD name is exposed explicitly for systems
that identify the original AMD part.

## Speed grades

AMD's documented ordering information lists AM9512DC at 2 MHz and
AM9512-1DC at 3 MHz. The emulator exposes those as `Am9512` and
`Am9512_1`, respectively.
