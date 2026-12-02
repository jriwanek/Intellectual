# Intel 8250 UART Core

Phase 7-5 adds a standalone Intel 8250-compatible asynchronous UART core.

## Scope

Implemented:

- Processor-visible 8-register interface: RBR/THR/DLL, IER/DLM, IIR/FCR,
  LCR, MCR, LSR, MSR, and SCR.
- Divisor-latch access through DLAB.
- 5/6/7/8-bit character formats.
- One or two stop bits, including the 5-bit/1.5-stop-bit case.
- Parity metadata and framing/error status.
- Transmit holding register and transmit shift timing.
- Receive data and overrun/error status.
- THRE, receiver-data, receiver-line-status, and modem-status interrupt
  identification.
- Modem-control/status registers and basic loopback behavior.
- Byte-oriented serial endpoint attachment.
- Deterministic state serialization.

## Deliberate non-scope

The 8250 is not connected to the Intel 8008 machine. That would create a
historically arbitrary 8008 configuration and would couple a later UART to the
wrong system family. The 8250 was used in later 8-bit systems, including systems
using the 8080 lineage, and its integration becomes materially more useful once
Intellectual has its 8080 and 8085 system buses. citeturn0search20turn0search19

Accordingly, Phase 7-5 validates the UART as a reusable device only. Machine
mapping, interrupt routing, and end-to-end 8080/8085 testing are deferred to the
post-Phase-10 integration work.

## Historical basis

The 8250 is distinct from the 8251 USART: it is an asynchronous UART with its
own baud-rate divisor and the register structure used by later PC-compatible
serial interfaces. The 8251/8251A remains a separate device model rather than
being generalized into the 8250 implementation. citeturn0search20turn0search19

The Intel 8080 peripheral documentation identifies the 8251 as the serial
controller for 8080 systems, while later Intel material lists the 8251A across
8080/8085 and later processors. This supports keeping 8251 integration broad
and configurable while avoiding an invented 8250 mapping at the 8008 level.
citeturn0search16turn0search19

## Validation

The Phase 7-5 unit tests cover divisor/format programming, transmit timing,
receive and interrupt identification, error reporting, loopback, endpoint
attachment, and state serialization. No 8080/8085 plumbing is tested in this
phase.
