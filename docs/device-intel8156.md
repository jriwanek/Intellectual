# Intel 8156 / 8156H

## Scope

Phase 10-94 adds the Intel 8156 family as a standalone MCS-85 integrated
RAM/I/O/timer component. Intel documentation describes the 8156 as an 8155
with active-high chip enable; the functional device otherwise provides 256 ×
8 static RAM, two programmable 8-bit ports, a programmable 6-bit Port C, and a
14-bit timer/counter. citeturn309781search27turn309781search28

## Implementation

`emulator/devices/io8155.py` now provides:

- `Intel8156` as an `Intel8155` logical-family subclass.
- `Intel8156H` as the HMOS-compatible variant.
- Explicit active-high CE state through `set_chip_enable()`.
- Deselected RAM and I/O reads return the common inactive bus value `0xFF`.
- Deselected writes are ignored without altering device state.
- Non-consuming `peek_memory()` and `peek_io()` remain non-destructive.
- CE state participates in save/load serialization.
- `Intel8156IOAdapter` and `Intel8156MemoryAdapter` reuse the existing 8155
  bus adapter contracts.

`Intel8085Machine.attach_8156()` provides the same configurable memory and I/O
window mapping style already used for the 8155. The external CE signal remains
a board-level control rather than an assumed address-decoder topology.

## Historical boundary

Intel's MCS-80/85 documentation identifies the 8156 as CE-active-high and shows
it in 8085 minimum-system configurations alongside 8355/8755 devices. citeturn944612search19turn309781search28

The emulator does not claim transistor-level HMOS equivalence, analog bus
contention, propagation-delay modeling, or automatic reconstruction of a
particular board's CE decoder. The existing 8155 model's simplified handshake
status behavior also remains the shared functional abstraction.

## Tests

`tests/test_8156.py` covers:

1. Shared RAM/PPI behavior.
2. Active-high CE semantics.
3. Deselected access behavior.
4. Non-consuming timer-status inspection while deselected.
5. CE state serialization.
6. 8156H compatibility.
7. Adapter behavior.
8. 8085 machine attachment.

Focused MCS-80/85 regression: **34 passed**.
Full regression: **1162 passed, 3 skipped**.

## Deferred work

- board-specific 8156 CE/address-decoder wiring
- exact electrical bus high-impedance behavior
- full handshake-line transition modeling for Port C alternate modes
- transistor/silicon-revision equivalence
