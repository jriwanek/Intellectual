# Intel 4008/4009

## Scope

This phase adds standalone functional models for the Intel 4008 address-latching unit and 4009 memory/I/O converter used by the MCS-4 standard-memory interface.

Intel documentation describes the 4008 as accepting the twelve-bit address in three time periods and retaining the I/O-port selection code. The 4009 performs the memory/data and four-bit I/O interface functions, permitting standard ROM/RAM and external I/O ports to be used with the 4004. citeturn0search18

## Implemented

- `Intel4008`
  - three-nibble address latch
  - 12-bit address state
  - 16-way I/O-port selection latch
  - selected-page inspection
  - reset and state save/load
  - non-consuming inspection
- `Intel4009`
  - 4-KiB byte-addressable standard-memory interface
  - sixteen four-bit input ports
  - sixteen four-bit output ports
  - input/output latches
  - reset and state save/load
  - non-consuming inspection
- Public exports from `emulator.devices`.

## Boundary

This is a functional IC-boundary model. It does not yet reproduce the complete MCS-4 phase-level electrical handshake between 4004, 4008 and 4009, nor does it replace the existing MCS4/MCS40 CPU timing models.

Machine-specific 4008/4009 wiring and complete WPM/RAM-program-memory timing remain deferred until a documented standard-memory topology is reconstructed. This avoids inventing a universal connection scheme.

## Validation

Dedicated tests: **4 passed**.

Full suite: **1102 passed, 3 skipped**.

No physical-hardware validation is claimed.
