# Architecture

The emulator is divided into layers so CPU implementations do not depend on
GUI classes or concrete peripheral implementations.

## Layers

- `emulator.cpu` — common CPU contract and the CPU-family implementations:
  Intel 4004, 4040, 8008, 8080, 8085 and the Z80 family (Z80, Z80A, Z80B,
  Z80H).
- `emulator.bus` — generic memory and I/O transaction boundaries, plus the
  shared MCS-80/85 machine-cycle and transaction layers used by the 8080 and
  8085.
- `emulator.devices` — RAM, ROM, the MCS-4/MCS-8/MCS-80 buses, support-chip and
  peripheral models, serial endpoints, paper tape, cassette, and device
  lifecycle interfaces.
- `emulator.core` — machine composition, clock, events, state, serialization,
  unified timing and deterministic replay.
- `emulator.debug` — breakpoints and the table-driven disassemblers for the
  4004, 4040, 8008, 8080, 8085 and Z80.
- `emulator.assembler` — the assemblers for the 4004, 4040, 8008, 8080, 8085 and
  Z80, and source mappings. The 8080, 8085 and Z80 assemblers share a two-pass
  driver and expression evaluator (`emulator/assembler/common.py`).
- `emulator.machines` — machine composition roots: `Intel4004Machine`,
  `Intel4040Machine`, `Intel8008Machine`, `Intel8080Machine`,
  `Intel8085Machine`, `IntelISBC544Machine` and `GenericMachine`, plus
  historical-configuration helpers. There is no Z80 machine class yet.
- `emulator.testing` — optional harnesses for running historical 8080 and 8085
  software.
- `emulator.gui` — Qt controller, session/project handling, and widgets. The
  GUI drives all six processors; the Z80 runs in a `GenericMachine` with 64 KiB of
  RAM and an I/O bus, reached through the `Z80MemoryIOBus` adapter in
  `emulator.bus`.

## Machine execution

`Machine.step()` executes one CPU operation, observes memory/I/O transaction
wait states, computes a `TimingResult`, advances attached devices, advances the
machine clock, and publishes `machine_timing`.

`Machine.tick()` is the lower-level explicit clock advance path. It does not
execute an instruction.

## Event flow

The event bus is used to expose notifications and traces:

- the core publishes `machine_reset`, `machine_state_loaded` and
  `machine_timing`;
- the 8008 machine additionally publishes detailed bus, state and transaction
  events;
- the GUI controller publishes a unified `cpu.trace` event after each
  instruction it steps.

The GUI subscribes to these events rather than embedding CPU logic in widgets.
The 8080, 8085 and Z80 expose their timing traces through their own timing
interfaces; see [timing-fidelity.md](timing-fidelity.md).

## State

Machine state is captured from CPU, generic buses, and named devices. The
project container stores a JSON manifest, deterministic JSON state, and an
optional raw program image.
