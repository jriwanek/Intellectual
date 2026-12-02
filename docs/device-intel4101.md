# Intel 4101 Static RAM

## Scope

This phase adds a standalone functional model of the Intel 4101 MCS-40
static RAM. Intel documents the device as a 1024-bit, 256-word × 4-bit
static RAM with separate data input and output paths. It requires no clock or
refresh, provides two chip-enable inputs, read/write control, and output
disable for common-bus configurations. citeturn6search17turn3view2

## Implementation

`emulator/devices/mcs40.py` now contains `Intel4101`.

The model provides:

- 256 four-bit storage locations.
- Separate `write()` and `data_output()` paths corresponding to the separate
  data input/output arrangement.
- CE1/CE2 selection semantics: CE1 low and CE2 high select the device.
- Active-high read / active-low write `R/W` behavior.
- Output-disable state producing a non-driving (`None`) output.
- Non-consuming `peek()` access for debugger/inspection use.
- Reset and state save/load.
- Explicit last-address and last-input state for deterministic inspection.

The selection polarity and R/W convention follow the 2101/5101-compatible
control scheme documented for this family: CE1 low, CE2 high selects the RAM,
and R/W high selects read while low selects write. citeturn6search18turn6search19

## Deliberate boundary

This is a standalone IC model. It does not yet wire the 4101 into `MCS40Bus`
or invent a 4289 address/control topology. Intel's MCS-40 manual explicitly
identifies the 4101 as compatible with the 4289, while the 4289 provides the
standard-memory interface and addresses 4 KiB of program memory. citeturn6search17turn2view1

Machine-specific wiring is therefore deferred until the documented standard
memory configuration is reconstructed. This follows the project's rule that
standalone peripheral cores may precede historical machine integration when
the interface can be modeled without inventing a board mapping.

## Tests

Dedicated tests cover:

1. 256 × 4 storage and nondestructive reads.
2. CE1/CE2 selection.
3. Output-disable/high-impedance behavior.
4. Write rejection when deselected or in read mode.
5. State round-trip.

Dedicated Phase 10-86 plus existing 4008/4009 tests: **9 passed**.
