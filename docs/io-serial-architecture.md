# Serial architecture and 8251A foundation

## Scope

Phase 7 begins by separating byte-oriented serial endpoints from serial
controllers and by adding an Intel 8251/8251A-compatible processor interface.

### Implemented

- `SerialEndpoint` byte-oriented endpoint contract.
- `VirtualSerialEndpoint` deterministic endpoint for loopback tests.
- `SerialLogEndpoint` deterministic transmit logger.
- `Intel8251A` USART model with:
  - mode-word initialization
  - asynchronous 1x/16x/64x baud factors
  - 5/6/7/8-bit character lengths
  - parity enable and odd/even selection metadata
  - 1/1.5/2 stop-bit selection
  - TXRDY, RXRDY, TXEMPTY, PE, OE, FE, SYNDET, DSR status
  - TX/RX enable
  - DTR/RTS command outputs
  - CTS/DSR inputs
  - send-break state
  - error reset
  - internal reset back to mode-word initialization
  - deterministic character-time transmission
  - state serialization
  - interchangeable byte endpoint attachment

Synchronous 8251 mode is deliberately rejected for now. It requires sync
character detection and synchronous receive/transmit state that is not yet
implemented; silently treating it as asynchronous would reduce historical
fidelity.

## Historical basis

The Intel peripheral documentation defines the 8251A `C/D` input as the
processor-visible distinction between data and control/status accesses. The
mode word selects synchronous/asynchronous operation, character length,
parity, and stop-bit configuration. The command word controls transmitter and
receiver enables, error reset, DTR, RTS, and internal reset. The status register
provides transmitter/receiver readiness and error indications.

The Intellec Series II documentation provides a useful historical integration
reference: its serial channels used 8251 USARTs with an 8253 clock source,
including 110-baud and 2400-baud channels using a 16x USART clock factor.

## Architectural boundary

The 8251 model is intentionally independent of Qt, sockets, host serial APIs,
and the ASR-33 GUI. Those are endpoint implementations. A controller can
attach any endpoint implementing the byte-oriented contract.

This keeps the eventual Qt terminal, host serial, TCP, replay, and logging
endpoints interchangeable without making the USART depend on a particular
front end.
