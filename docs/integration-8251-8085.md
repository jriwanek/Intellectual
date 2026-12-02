# 8251/8251A integration with Intel 8085

The 8251/8251A is now explicitly integrated with the Intel 8085 machine
composition.

## Bus mapping

The USART occupies a configurable two-port I/O window:

- `base`: data register
- `base + 1`: status/command register

No universal address is assigned because the 8085 itself does not prescribe a
commercial-system peripheral map.

## Interrupt routing

The 8251's board-level TXRDY/RXRDY outputs are routed to the 8085 **INTR**
input. `interrupt_source` selects RX, TX, both, or neither ready output.
The interrupt opcode is configurable, with `RST 7` (`0xFF`) as the default.

The CPU connection is deliberately explicit as `interrupt_input="intr"`.
Other 8085 interrupt inputs are not claimed for generic 8251 wiring; boards
that use them can be added as separate historically justified integrations.

## Timing and state

The USART continues to use its deterministic device clock and existing serial
endpoint implementation. Machine save/restore retains the adapter mapping,
interrupt selection/opcode, and USART state.

## Validation

The integration tests cover data/control mapping, RXRDY and TXRDY interrupt
routing, combined ready sources, INTR acceptance as an RST 7 request, and
rejection of unsupported generic routing.
