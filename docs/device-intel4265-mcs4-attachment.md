# Intel 4265 MCS-4 mode-12 attachment

## Scope

This phase connects the existing standalone `Intel4265` model to the 4004/4040
MCS-4 instruction path for the documented mode-12 memory configuration. It does
not claim to reconstruct the remaining 4265 mode equations or analog CM/X2
waveforms.

## Implemented

- `MCS4Bus.attach_4265()` and `detach_4265()`.
- 4004 and 4040 machine `attach_4265()` helpers.
- WMP selects the 4265 operating mode when a 4265 is attached.
- In mode 12, WRM writes the nibble at the current SRC address.
- In mode 12, RDM reads the nibble at the current SRC address.
- In mode 12, SBM and ADM operate on the 4265 memory nibble.
- WR0 through WR3 select the external page and write at SRC.
- RD0 through RD3 select the external page and read at SRC.
- 4004 uses the 256-nibble/single-page configuration by default when a device is
  created through `Intel4004Machine.attach_4265()`.
- 4040 uses the 1024-nibble/four-page configuration by default through
  `Intel4040Machine.attach_4265()`.
- 4265 attachment state is included in machine save/load state.
- Dedicated 4004/4040 integration regression tests.

The instruction mapping follows the documented MCS-4 operation: WMP selects the
4265 mode, while mode 12 uses RDM/ADM/SBM and the RD0-RD3/WR0-WR3 page-select
operations for the external RAM window. Independent contemporary MCS-4
research also describes mode 12 as a 256 x 4 RAM interface with two additional
chip-select/page bits, permitting four 256-nibble pages. citeturn2search0

## Deliberately deferred

- Exact electrical/control equations for the other thirteen 4265 modes.
- Complete CM/X2/X3 analog waveform modeling.
- Board-specific external page-decoder logic beyond the explicit four-page
  logical interface.
