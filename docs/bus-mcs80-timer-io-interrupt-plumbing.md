# MCS-80/MCS-85 timer, bus, I/O, and interrupt plumbing

This step integrates the existing Intel 8253 into the Intel 8080 and 8085
machine compositions.

## Implemented

- Four-port 8253 I/O mapping through the existing 8-bit MCS-80 I/O bus.
- Configurable PIT clock source.
- Optional counter output interrupt routing.
- 8080 routing through its external interrupt-request interface.
- 8085 routing through INTR.
- Configurable interrupt opcode.
- Timer adapter state serialization, including interrupt routing configuration.
- Machine factory options for attaching the PIT at construction time.
- Regression coverage for I/O mapping, timer progression, interrupt delivery,
  disabled interrupt routing, and state restoration.

The interrupt path is deliberately optional. Historical MCS-80 boards did not
have one universal PIT-to-CPU connection; systems such as the Intel iSBC 80/20
used an 8259 interrupt controller between board interrupt sources and the 8080.
This implementation therefore provides the timer/device-to-machine boundary
without pretending to be an 8259 implementation.

## Historical basis

Intel's iSBC 80/20 Hardware Reference Manual documents the board's 8080 CPU,
system bus, serial I/O, parallel I/O, 8253 interval timer, and 8259 interrupt
controller as separate board subsystems. The manual also documents the board's
interrupt configuration. This supports treating timer, I/O, bus, and interrupt
routing as distinct machine-level plumbing rather than inventing a universal
8253 address or direct CPU wiring.

Reference: Intel, *iSBC 80/20 Hardware Reference Manual*, February 1979.
