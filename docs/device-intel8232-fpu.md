# Intel 8232 FPU

The Intel 8232 is the 8231/Am9511-class device's 64-bit floating-point
counterpart.  It implements binary32 and binary64 floating-point arithmetic
using an 8-bit host data bus and an internal stack capable of four 32-bit or
two 64-bit quantities.

## Implemented

- `Intel8232` standalone peripheral model.
- `Intel8232_8` 2 MHz speed-grade variant.
- LSB-first operand entry and MSB-first result reads.
- Single-precision commands:
  - SADD, SSUB, SMUL, SDIV
  - CHSS, PTOS, POPS, XCHS
- Double-precision commands:
  - DADD, DSUB, DMUL, DDIV
  - CHSD, PTOD, POPD, XCHD
- CLR status command.
- IEEE-compatible binary32/binary64 encoding and decoding.
- Status bits for BUSY, SIGN, ZERO, divide exception, exponent underflow,
  and exponent overflow.
- READY/busy state.
- END, SVREQ/SVACK, and ERROR behavior.
- Representative Intel execution-cycle timings.  Arithmetic timings are
  operand-dependent on the real device; the published representative values
  are used as deterministic emulator scheduling values.
- Reset and state serialization.

## Reference points

Intel's peripheral documentation describes the 8232 as a stack-oriented FPU
with 32-bit and 64-bit floating-point formats, four basic arithmetic
operations, programmed-I/O or DMA transfers, and END/ERROR signaling.
The published command table assigns opcodes 01-08 to the single-precision
family and 29-2F to the double-precision family.  The same documentation
specifies LSB-first operand entry and MSB-first result removal.

The implementation deliberately does not add transcendental functions or
fixed-point commands from the 8231A: those belong to the separate 8231/9511
architecture.

## Timing note

The Intel 8232 command execution times are data-dependent.  The model uses
the representative clock periods published with the command examples rather
than claiming that one fixed count is the complete hardware timing range.
Future conformance work can replace those values with an operand-dependent
timing model if execution-trace evidence is required.
