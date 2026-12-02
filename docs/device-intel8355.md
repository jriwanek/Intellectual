# Intel 8355 ROM/I/O

Phase 10-95 adds a standalone Intel 8355 model and configurable 8085 machine
attachment.

## Implemented

- 2 KiB (2048 × 8) immutable mask ROM.
- Two 8-bit general-purpose ports.
- Per-bit DDRA and DDRB direction registers.
- `1` in a DDR bit selects output; `0` selects input.
- DDR registers are write-only; reads return `0xFF`.
- Mixed input/output port reads combine the output latch and external input bits.
- CE1 active-low and CE2 active-high chip-enable boundary.
- Deselected memory/I/O reads return `0xFF`; deselected writes have no effect.
- Non-consuming memory and I/O inspection.
- State save/load including ROM image and chip-enable state.
- Four-register I/O adapter and 2 KiB memory adapter.
- Configurable `Intel8085Machine.attach_8355()` support.

## Scope boundary

This is a logical device/bus model, not a transistor-level model. The internal
multiplexed AD0-AD7 address latch, ALE edge timing, READY timing, and electrical
three-state behavior are represented at the emulator bus boundary rather than
as pin-by-pin cycle simulation. Those details should be added only when a
specific reconstructed machine requires them.

## Historical basis

Intel documentation describes the 8355 as a 2048 × 8 ROM with two individually
programmable 8-bit I/O ports. AD1/AD0 select Port A, Port B, DDRA, or DDRB;
the DDRs are write-only. CE1 is active low and CE2 active high. The ROM uses
A10-A0 with IO/M low for memory access.

## Validation

Dedicated 8355 tests: 8 passed.

Full regression suite: **1170 passed, 3 skipped**.
