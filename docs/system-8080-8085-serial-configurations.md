# Historical 8080/8085 serial machine configurations

Phase 8 selects two concrete Intel single-board configurations rather than
inventing a generic port map:

- **Intel iSBC 80/10B** — Intel 8080A + 8251A serial I/O. The board documents
  the USART at `ECh/ECh+1` (data/control-status), polling as the factory
  configuration, and a factory 110-baud TTY configuration using the 8251's
  x64 baud-rate factor.
- **Intel iSBC 80/30** — Intel 8085A + 8251A + 8253 + 8259A. The board
  documents the 8251 at `ECh/EDh`, the 8253 at `DCh..DFh`, and Counter 2 as
  the baud-rate generator. The documented 1.23 MHz timer input and count 16
  produce approximately 4800 baud with the 8251's x16 asynchronous factor.

The emulator exposes these as `create_isbc_80_10b()` and
`create_isbc_80_30()` in `emulator.machines.historical_serial`.

## Clocking correction

The 8251's serial clock is independent of the CPU instruction clock. The
USART now supports an explicit machine-clock conversion for ordinary device
`ticks`, and an external-clock mode for PIT-generated edges. This prevents a
6.98 kHz or 76.875 kHz serial clock from being incorrectly interpreted as
CPU-cycle time, while preserving the existing deterministic timing model.

For the iSBC 80/30 configuration, PIT Counter 2 is connected directly to the
8251 clock input. The emulator therefore models the documented architecture
as a PIT output feeding the USART rather than merely assigning the CPU clock
as the serial clock.

## Historical software validation

`tests/test_historical_serial_configurations.py` exercises the documented 8251
programming style: mode initialization, command initialization, RXRDY polling,
character input, and character output. The 8085 configuration additionally
validates the documented 8253 Counter 2 baud-generator setup.

The same test module exercises deterministic replay of external serial input
on both selected machines.
