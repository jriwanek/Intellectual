# 8251/8251A integration with Intel 8080 systems

The 8251/8251A is an historically appropriate USART for MCS-80 systems. Intel
specifically documents the device for the MCS-80/MCS-85 family, and its TXRDY
and RXRDY outputs can be used as processor interrupt requests.

## Integration

`MCS80USART8251Adapter` maps the USART's two processor-visible registers onto a
configurable two-port I/O window:

- base: data register
- base + 1: status/control register

No universal port address is claimed for generic 8080 systems. Board-level
interrupt wiring is selectable as `none`, `rx`, `tx`, or `both`. The default is
`rx`, which avoids generating an immediate interrupt merely because TXRDY is
high after initialization.

The selected request is converted to the 8080 external interrupt interface;
the interrupt opcode is configurable and defaults to `RST 7` (`0xFF`).

The existing byte-oriented serial endpoint interface is reused, and the USART
continues to use its configured clock for deterministic transmit timing.

## Evidence

Intel describes the 8251A as compatible with the MCS-80 and MCS-85 families and
states that it signals the CPU when it can accept a transmit character or when
a received character is ready. The historical iSBC 80/20 documentation also
shows RXRDY, TXRDY, and transmitter-empty interrupt use with an 8251.

## Deliberate scope

This phase does not invent a commercial 8080 board's port map, interrupt
controller, DMA wiring, or synchronous-mode clocking. Those belong to selected
machine integrations after concrete hardware evidence is established.
