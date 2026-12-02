# MCS-80 I/O transaction boundary

## Scope

This phase closes the integrated MCS-80/85 I/O inspection boundary used by the
cycle-accurate 8080 timing planner.

The timing planner must be able to inspect an I/O value before the actual T3
bus transaction is committed. `MCS80Bus.peek_port()` therefore now has a
corresponding `IOBus.peek()` operation.

## Implementation

`IOBus.peek(port)`:

- decodes the mapped I/O port;
- obtains the current device value through the device's normal read interface;
- does not calculate or publish an `IOTransaction`;
- leaves transaction observation exclusively to the real `read()` operation.

`MCS80Bus.peek_port()` now directly delegates to the integrated `IOBus.peek()`
rather than dynamically probing for a method at runtime.

This makes the integrated and raw MCS-80 bus paths expose the same inspection
boundary required by the 8080/8085 timing planner.

## Important limitation

`peek()` is non-observing at the **bus transaction** level. It is not a promise
that an arbitrary device's `read()` implementation is free of internal side
effects. Devices that require side-effect-free inspection can provide a
separate inspection implementation as the device architecture is strengthened.

This distinction is intentional: the current phase fixes the missing bus
contract without inventing undocumented behavior for existing peripherals.

## Validation

Dedicated tests verify:

1. `IOBus.peek()` returns the mapped value without publishing a transaction.
2. `MCS80Bus.peek_port()` works with an integrated `IOBus`.
3. A timed 8080 `IN` instruction can use an integrated mapped I/O device during
   planning and subsequently commit the actual I/O read transaction.
4. Existing 8080 timing and integrated peripheral timing tests continue to pass.

This is emulator architecture validation, not physical hardware validation.
