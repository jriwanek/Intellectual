# GUI Manual

Install the GUI extra and launch with:

```text
python -m pip install -e ".[gui]"
python -m emulator.gui          # or: intellectual-gui
```

The GUI can create a machine for the 4004, 4040, 8008, 8080, 8085 or Z80
(Machine Configuration, or the CPU selector). The 8080 and 8085 use their
64 KiB machines. The Z80 has no machine class yet, so the workbench runs it in a
generic machine with 64 KiB of RAM and an I/O bus.

On the 8080, 8085 and Z80 the teletype console is mapped onto three I/O ports
(default: input 0, output 2, reader control 3), so programs read and write it
with `IN` and `OUT`; the ports can be changed on the Serial Console tab. Paper
tape and cassette work through the same console. The RAM-bank choice applies to
the 4004 and 4040 only. The READY/WAIT and interrupt-opcode controls are
8008-only; an interrupt request is available for the 8080 and 8085 (it injects
`RST 7`).

## Tabs

- **Source** — edit assembly, assemble, inspect source mappings, and use source
  line breakpoints.
- **CPU** — inspect and edit supported architectural state and control
  execution.
- **Memory** — inspect/edit addressable memory where the selected machine
  exposes generic memory.
- **Debugger** — manage address/conditional breakpoints and execution control.
- **Bus Trace** — inspect detailed 8008 bus/T-state activity (8008 machines
  only).
- **Hardware** — configure CPU-specific machine resources.
- **Serial Console** — interact with the ASR-33-style endpoint and paper tape.
- **Cassette** — load/save/play/record/rewind/eject logical cassettes and
  import/export WAV.

## Help menu

**Help → About Intellectual** shows the version, copyright, license notice,
the processors this workbench can create, and the Python and Qt versions in
use. **Help → About Qt** shows the standard Qt information. The version is read
from `pyproject.toml` in a source checkout, or from the installed package
metadata otherwise.

## Navigation

Hexadecimal addresses, symbols, and source mappings share a common navigation
layer. `Ctrl+G` opens Go To. Disassembly/source selections move the debugger
location and preserve address breakpoint identity.

## Projects

Project files contain machine configuration, serialized machine state, and an
optional program image. Recent-project handling is Qt-independent and keeps a
deterministic most-recent-first list.
