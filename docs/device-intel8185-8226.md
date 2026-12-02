# Intel 8185 and 8226

## Scope

This phase adds two medium-priority Intel peripheral models that are useful for historically plausible MCS-80/MCS-85 hardware: the 8185 1 KiB × 8 multiplexed static RAM and the 8226 inverting four-bit bidirectional bus driver.

## Intel 8185

The 8185 is modeled from the documented pin-level functional boundary. AD0-AD7, A8, A9 and CE1/CE2 are latched on the falling edge of ALE; CS remains live and active low. With CS* active, RD=0/WR=1 performs a read, RD=1/WR=0 performs a write, and RD=WR=1 leaves the data bus undriven. The model deliberately does not simulate analog power consumption, propagation delay, or electrical bus drive.

A conventional `Intel8185MemoryAdapter` is provided for address-decoded emulator memory maps. That adapter intentionally abstracts the multiplexed 8085 bus; the pin-level cycle methods remain available for tests and future board-specific timing integration.

## Intel 8226

The 8226 shares the 8216 active-low CS and DIEN direction boundary, but its driven data paths are inverted. CS high releases both sides; with CS low and DIEN low, DI drives inverted DB; with CS low and DIEN high, inverted DB drives DO.

Propagation delay, output-current limits, voltage levels and contention are outside the current logical model.

## Deferred integration

No generic 8085 machine plumbing is added for the 8185's multiplexed ALE boundary in this phase, because the existing `MemoryBus` presents already-decoded addresses. Likewise, the 8226 remains a standalone board-level device until a documented target establishes its exact placement and polarity.
