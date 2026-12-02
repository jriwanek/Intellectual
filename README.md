# Intellectual

An emulator and laboratory for the early Intel microprocessor ecosystem: not
just CPU cores, but the memory, buses, I/O, interrupts, timing, peripherals
and historically plausible systems built around them.

Intellectual is written in pure Python (3.12+). The emulation core has no
third-party dependencies and is independent of any GUI toolkit; an optional
desktop workbench is built with PyQt6.

> **Status:** pre-1.0 (version 0.97.x). The APIs, save-state formats and
> device models are still evolving.
>
> **Development note:** Intellectual is developed with AI assistance. If
> AI-assisted software isn't your preference, you are completely welcome to
> pass on using or contributing to this project.

## What is included

**Processors**

- Intel 4004 and 4040 (MCS-4)
- Intel 8008 (MCS-8)
- Intel 8080 and 8085 (MCS-80/85), including cycle-level bus timing,
  HOLD/HLDA, interrupt acknowledge and reset behavior
- A Z80-family core (Z80, Z80A, Z80B, Z80H) with machine-cycle and per-T-state
  bus traces, WAIT insertion and BUSREQ/BUSACK. There is no Z80 machine class
  yet: the workbench runs the core in a generic machine with 64 KiB of RAM.

**Machines** (`emulator.machines`)

`Intel4004Machine`, `Intel4040Machine`, `Intel8008Machine`,
`Intel8080Machine`, `Intel8085Machine`, `IntelISBC544Machine` and a
`GenericMachine` composition root for building your own systems.

**Peripherals and devices** (`emulator.devices`)

Roughly one hundred logical models of period support chips and external
devices, including the MCS-4 family (4001, 4002, 4003, 4008, 4009, 4101, 4201,
4207/4209/4211, 4265, 4269, 4289, 4308, 4316, 4702A), 8155/8185/8355/8755
memory-and-I/O parts, the 8205/8212/8214/8216/
8218/8224/8226/8228/8282 glue logic, 8206/8207 ECC and 8107A/8210 dynamic
RAM, 8231/8232 arithmetic, 8250/8251/8253/8255-class serial, timer and
parallel parts, 8271/8272/8273/8274 controllers, 8275/8276 CRT controllers,
8279 keyboard/display, 8291/8292/8293 GPIB, the 8295 printer controller, and
teletype, paper-tape and cassette devices. See
[docs/peripherals.md](docs/peripherals.md) and
[docs/intel_early_cpu_peripherals.md](docs/intel_early_cpu_peripherals.md)
for the authoritative list and each model's documented scope.

These are *logical* models. Analog electrical behavior, board-level wiring and
mask-ROM contents that are not documented in primary sources are deliberately
out of scope, and each model's documentation says what is deferred.

**Tools**

- Assemblers for 4004, 4040, 8008, 8080, 8085 and Z80 source (`emulator.assembler`)
- Debugger support: breakpoints and disassemblers for all six processors
  (`emulator.debug`)
- Deterministic replay, state save/load and an event stream
  (`emulator.core`)
- PyQt6 workbench (`python -m emulator.gui`) for creating a 4004, 4040, 8008,
  8080, 8085 or Z80 machine, assembling source, inspecting state and buses,
  stepping and running, setting breakpoints, and operating the serial console,
  paper-tape and cassette devices

## Installation

Python 3.12 or newer is required.

```text
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e .
```

Optional extras:

```text
python -m pip install -e ".[gui]"        # PyQt6 desktop workbench
python -m pip install -e ".[dev]"        # pytest, ruff, pyright
python -m pip install -e ".[all]"        # everything, including GUI tests
```

See [docs/installation.md](docs/installation.md) for details.

## Quick start

### Desktop workbench

```text
python -m pip install -e ".[gui]"
python -m emulator.gui          # or: intellectual-gui
```

### Headless

This assembles a three-instruction 8008 program, runs it on a machine with
16 KiB of RAM, and saves and restores the machine state:

```python
from emulator.assembler import Assembler
from emulator.devices.ram import RAM
from emulator.machines import Intel8008Machine

program = (
    Assembler("Intel 8008")
    .assemble("""
        ORG 0
START:  LAI 42H
        ADI 1
        HLT
""")
    .program
)

machine = Intel8008Machine.create(clock_hz=500_000)
machine.memory.map(0x0000, 0x3FFF, RAM(0x4000))  # 16 KiB of RAM
machine.reset()  # reset clears RAM, so load afterwards
for address, byte in enumerate(program):
    machine.memory.write(address, byte)

for _ in range(3):  # LAI, ADI, HLT
    machine.step()

print(f"A = {machine.cpu.accumulator:#04x}")  # A = 0x43
state = machine.save_state()  # deterministic snapshot
machine.load_state(state)
```

## Testing

```text
python -m pip install -e ".[dev]"
python -m pytest
```

GUI tests require PyQt6 and pytest-qt and are skipped otherwise; on a headless
machine run them with `QT_QPA_PLATFORM=offscreen`. Two tests run historical 8080 and 8085 CPU-exerciser programs from
`cpu_tests/` by default (or from `INTELLECTUAL_8080_TEST_DIR` /
`INTELLECTUAL_8085_TEST_DIR` when set) and are skipped if those binaries are
absent.

## Project layout

```text
emulator/
  core/        machine, clock, events, state, deterministic replay
  cpu/         4004, 4040, 8008, 8080, 8085 and Z80-family cores
  bus/         memory, I/O and MCS-80 bus-cycle/transaction infrastructure
  devices/     memory, peripherals, serial endpoints, tape, cassette
  machines/    machine composition roots (including iSBC 544)
  assembler/   assemblers for all six processors
  debug/       breakpoints and disassemblers for all six processors
  gui/         optional PyQt6 workbench
docs/          user guides, architecture, per-component references, roadmap
tests/         unit, integration, timing-conformance and GUI tests
scripts/       release packaging
```

## Documentation

Start with [docs/README.md](docs/README.md). Useful entry points:

- [Getting started](docs/getting-started.md) and
  [installation](docs/installation.md)
- [Architecture](docs/architecture.md)
- [CPU technical reference](docs/cpu-technical-reference.md)
- [Peripherals](docs/peripherals.md)
- [GUI manual](docs/gui-manual.md) and
  [debugger and assembler manual](docs/debugger-assembler-manual.md)
- [Scope and roadmap](docs/intellectual-scope-and-roadmap.md) and
  [TODO](docs/TODO.md)
- [CHANGELOG](CHANGELOG.md)

## Credits

The historical 8080/8085 CP/M CPU validation programs in `cpu_tests/` come from
[Altair Clone CPU Tests](https://altairclone.com/downloads/cpu_tests/):

- `TST8080.COM`: 8080/8085 CPU Diagnostic v1.0 (1980) by Microcosm Associates
  (Kelly Smith)
- `8080PRE.COM`, `8080EXER.COM`, `8080EXM.COM`: 8080/8085 CPU Exerciser by
  Ian Bartholomew and Frank Cringle
  (`http://www.idb.me.uk/sunhillow/8080.html`)
- `CPUTEST.COM`: Diagnostics II v1.2 CPU Test (1981) by Supersoft Associates

## License

Copyright (C) 2026 Jasmine Iwanek

Intellectual is free software; you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation; either version 2 of the License, or (at your option) any later
version.

Intellectual is distributed in the hope that it will be useful, but WITHOUT
ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.

The full text of version 2 of the license is in [LICENSE.md](LICENSE.md).

Intel, MCS and the names of other products and companies are trademarks of
their respective owners and are used here only to identify the historical
hardware being emulated. This project is not affiliated with or endorsed by
any of them.
