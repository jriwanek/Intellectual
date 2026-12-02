# Intel 8214 Priority Interrupt Control Unit

The standalone Intel 8214 model provides the historically documented priority
interrupt logic without inventing a CPU-specific bus or interrupt mapping.

## Implemented

- Eight active-low request inputs, R0-R7
- R7 as highest priority and R0 as lowest
- Request latch behavior
- Four-bit current-status latch (B0-B2 plus SGS)
- Priority comparison against current status
- SGS comparison bypass
- INTE interrupt enable
- CLK-driven one-clock INT output
- Interrupt-disable behavior after an interrupt is issued
- ECS current-status load and interrupt re-enable
- ELR-gated complemented A0-A2 vector outputs
- ETLG/ENLG cascade signals
- Request clearing
- State serialization

The 8214 documentation describes exactly this architecture: eight active-low
requests, a request latch, a software-loaded current-status register, SGS
comparison bypass, an interrupt-disable flip-flop, complemented vector outputs,
and cascade controls. The device was explicitly used in 8080 and 8008 systems.

## Deliberate non-goals

No 8008, 8080, or 8085 machine integration is included here. The 8214's actual
system connection determines how INTE, CLK, ECS, INTA, the vector bus, and any
8212/bus-driver logic are wired. Those connections will be implemented only
when a historically documented target machine exists.

## Sources

- Intel 8214 Priority Interrupt Control Unit data sheet.
- Intel 8080 Microcomputer System User's Manual, 8214 functional description
  and 8-level controller application.
