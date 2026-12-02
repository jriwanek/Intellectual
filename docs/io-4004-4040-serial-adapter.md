# Intel 4004/4040 Serial Adapter

## Scope

Add an explicit external serial-peripheral adapter for the Intel 4004 and 4040 without changing either CPU core's architecture.

## Hardware model

The MCS-4 family exposes peripheral I/O through 4-bit ROM/RAM I/O interfaces. The adapter therefore uses three configurable ROM-I/O chip endpoints:

- input endpoint: terminal receive data
- output endpoint: terminal transmit data
- reader-control endpoint: reader enable

A terminal byte is transferred as two 4-bit operations, low nibble first and high nibble second. Input and output endpoints are separate to reflect the direction-configurable nature of 4001 I/O hardware.

## Software changes

- `MCS4Bus.attach_rom_io_device()` / `detach_rom_io_device()` hooks.
- 4040 inherits the same ROM-I/O peripheral interface through `MCS40Bus`.
- `MCS4SerialAdapter` added to `devices.serial`.
- Controller serial configuration now supports all three CPU families.
- 4004/4040 serial endpoints default to ROM-I/O chips 0, 2, and 3.
- Serial state includes adapter nibble phase and is saved with projects/states.
- GUI Serial Console is enabled for 4004, 4040, and 8008.
- GUI endpoint controls automatically use 0..15 for 4004/4040 and 0..31 for 8008.

## Validation

220 tests pass with the long-running 4004 exhaustive test excluded from the quick packaging gate.
