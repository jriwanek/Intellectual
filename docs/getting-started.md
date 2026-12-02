# Getting Started

Intellectual is a Python emulator for early Intel microprocessor systems:
the 4004, 4040, 8008, 8080 and 8085, plus a Z80-family CPU core. The emulation
core is independent of Qt; the optional desktop workbench is built with PyQt6.

Every processor has a GUI, an assembler and a disassembler:

| CPU | Machine class | GUI | Assembler | Disassembler |
| --- | --- | --- | --- | --- |
| 4004 | `Intel4004Machine` | yes | yes | yes |
| 4040 | `Intel4040Machine` | yes | yes | yes |
| 8008 | `Intel8008Machine` | yes | yes | yes |
| 8080 | `Intel8080Machine` | yes | yes | yes |
| 8085 | `Intel8085Machine` | yes | yes | yes |
| Z80 family | none yet (`emulator.cpu.Z80`) | yes | yes | yes |

The Z80 has no machine class yet. The workbench runs the core in a generic
machine with 64 KiB of RAM; see below for using it from code.
`IntelISBC544Machine` is an 8085-based iSBC 544 composition, and
`GenericMachine` is a base for building other systems.

## Quick start

Requirements: Python 3.12 or newer.

```text
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
```

There is no separate long-running test suite: `python -m pytest` runs
everything, including the 4004 conformance tests, and normally finishes in well
under a minute. A few tests are skipped unless optional resources are present
(PyQt6 for the GUI tests, and the historical 8080/8085 software tests if
`cpu_tests/` is absent and `INTELLECTUAL_8080_TEST_DIR` /
`INTELLECTUAL_8085_TEST_DIR` are unset).

## Launch the GUI

Install the GUI extra, then launch:

```text
python -m pip install -e ".[gui]"
python -m emulator.gui          # or: intellectual-gui
```

For GUI tests, install the `test-gui` extra as well.

The GUI can create a machine for any of the six processors, assemble source,
inspect state, step/run, set breakpoints, inspect buses, and operate the
serial, paper-tape, and cassette devices.

## First program

Use the Source tab to enter assembly for the selected CPU. Set the load
address, assemble, then use Step or Run. The CPU tab shows registers and flags;
Memory and Debugger provide direct inspection.

## Headless use

The core is usable without Qt. Create a machine from `emulator.machines`, then
use `machine.step()`, `machine.tick()`, `machine.reset()`,
`machine.save_state()` and `machine.load_state()`.

This assembles a three-instruction 8008 program, runs it, and snapshots the
state:

```python
from emulator.assembler import Assembler
from emulator.devices.ram import RAM
from emulator.machines import Intel8008Machine

program = Assembler("Intel 8008").assemble("""
        ORG 0
START:  LAI 42H
        ADI 1
        HLT
""").program

machine = Intel8008Machine.create(clock_hz=500_000)
machine.memory.map(0x0000, 0x3FFF, RAM(0x4000))   # 16 KiB of RAM
machine.reset()                                    # reset clears RAM, so load afterwards
for address, byte in enumerate(program):
    machine.memory.write(address, byte)

for _ in range(3):             # LAI, ADI, HLT
    machine.step()

print(f"A = {machine.cpu.accumulator:#04x}")       # A = 0x43
state = machine.save_state()
machine.load_state(state)
```

The 8080 and 8085 machines come with 64 KiB of RAM already mapped and accept
the program image at creation:

```python
from emulator.assembler import Assembler
from emulator.machines import Intel8080Machine     # or Intel8085Machine

program = Assembler("Intel 8080").assemble("""
        MVI A,42H
        ADI 1
        HLT
""").program

machine = Intel8080Machine.create(program=program)
for _ in range(3):
    machine.step()
print(f"A = {machine.cpu.accumulator:#04x}, halted = {machine.cpu.halted}")
```

> **Note:** `machine.reset()` clears RAM. Either load your program after
> calling `reset()`, as in the 8008 example, or pass `program=` at creation and
> step without resetting, as in the 8080 example.

The Z80 family has no machine class yet, so from code you attach the core to a
bus yourself. `Z80MemoryIOBus` adapts the generic memory and I/O buses to the
`Z80Bus` protocol the core expects:

```python
from emulator.assembler import Assembler
from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.bus.z80 import Z80MemoryIOBus
from emulator.cpu.zilogz80 import Z80
from emulator.devices.ram import RAM

memory = MemoryBus(16)
memory.map(0x0000, 0xFFFF, RAM(0x10000))
cpu = Z80(Z80MemoryIOBus(memory, IOBus(8)))

program = Assembler("Zilog Z80").assemble("""
        LD A,42H
        ADD A,1
        HALT
""").program
for address, byte in enumerate(program):
    memory.write(address, byte)

for _ in range(3):
    cpu.step()                  # or cpu.step_timed() for the bus-cycle trace
print(f"A = {cpu.a:#04x}")
```

The core is also available as `Z80A`, `Z80B` and `Z80H`. See
[z80_cpu_family.md](z80_cpu_family.md) and [z80_timing.md](z80_timing.md).

## Where next

- [Installation](installation.md) and [Architecture](architecture.md)
- [CPU technical reference](cpu-technical-reference.md)
- [Peripherals](peripherals.md)
- [GUI manual](gui-manual.md) and
  [debugger and assembler manual](debugger-assembler-manual.md)
- [Scope and roadmap](intellectual-scope-and-roadmap.md)
