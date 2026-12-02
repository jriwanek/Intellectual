# MCS-80/85 peripheral peek audit

Phase 10-70 established an explicit non-consuming `peek()` contract for
integrated I/O inspection. Phase 10-71 audits the remaining early-Intel
peripheral adapters that can participate in the generic I/O bus.

## Implemented

- Intel 8254: non-consuming inspection of counter, latched-count, and
  read-back/status values.
- Intel 8255 and its adapter: explicit non-consuming peek.
- Intel 8259 and its adapter: explicit non-consuming peek.
- Intel 8237/8257 and its adapter: explicit non-consuming peek; unlike a
  normal DMA read, inspection does not toggle the address/count flip-flop or
  clear status.
- Intel 8212 port adapter: explicit non-consuming peek.
- 8008 8251 adapter: forwards the USART's non-consuming peek.

The 8254 implementation is deliberately separate from its 8253 base class
because the 8254 adds read-back/status state and destructive read sequencing.

## Scope boundary

This phase audits devices currently represented as generic I/O-bus devices.
The legacy MCS-4 RAM/ROM interface uses a different pin/register API and is
not silently converted to the generic byte-port `Device.peek()` contract.

No historical machine mapping is added by this phase.

## Validation

Regression tests verify that inspection leaves device state unchanged for the
stateful 8254 and 8237 paths and that all audited adapters expose the explicit
peek contract.
