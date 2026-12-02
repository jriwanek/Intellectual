# Intel 8755 / 8755A EPROM/I/O

Phase 10-96 adds standalone Intel 8755 and 8755A models and configurable 8085
machine attachment.

## Implemented

- 2 KiB (2048 × 8) EPROM storage, initially erased to `0xFF` when no image is supplied.
- Two 8-bit general-purpose I/O ports.
- Per-bit DDRA and DDRB direction control, with `1` selecting output and `0` selecting input.
- DDR reads return `0xFF` because the hardware DDRs are write-only.
- CE1 active-low and CE2 active-high selection.
- Deselected memory/I/O reads return `0xFF`; deselected writes are ignored.
- Normal CPU-bus memory writes do not program the EPROM.
- Explicit programmer-facing `erase()`, `program_byte()` and `program()` operations.
- EPROM programming only changes bits from `1` to `0`; restoring a `0` to `1` requires erasure.
- Separate `Intel8755` and `Intel8755A` classes with variant/access-time metadata.
- Four-register I/O adapter and 2 KiB memory adapter.
- Configurable `Intel8085Machine.attach_8755()` support, defaulting to `Intel8755A`.
- State save/load and non-consuming inspection.

## Scope boundary

This is a logical device/programmer model, not a pin-accurate programming or
transistor-level model. The documented multiplexed AD0-AD7 address latch,
ALE/READY timing, and exact PROG pulse waveform are intentionally left at the
bus/programmer boundary until a reconstructed target machine requires them.

## Historical basis

Intel documentation describes the 8755A as a 2048 × 8 EPROM with two
individually programmable 8-bit I/O ports, an internal address latch, and
PROG/CE1 plus CE2 chip-enable/programming control. The I/O register selection
matches the 8355 family: Port A, Port B, DDRA and DDRB are selected by AD1/AD0,
and the DDRs cannot be read. The documented 8755A programming characteristics
include a dedicated programming pulse rather than an ordinary processor-bus
write.

Sources: Intel MCS-51 User's Manual, 8755A/8755A-2 section; Intel Universal
PROM Programmer Reference Manual, 8755/8755A adapter sections.

## Validation

Dedicated 8755/8755A tests: 7 passed.

Full regression suite: **1177 passed, 3 skipped**.
