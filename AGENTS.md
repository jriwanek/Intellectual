# AGENTS.md

Guidance for coding agents (and humans) working on Intellectual, so changes stay
consistent. Read this first, then [docs/README.md](docs/README.md).

## What this project is

An emulator and laboratory for the early Intel microprocessor ecosystem: the
4004, 4040, 8008, 8080 and 8085, with a bounded Z80-family core, plus the
memory, buses, I/O, timing, peripherals and historically plausible systems
around them. Python 3.12+. The emulation core has no third-party dependencies;
only `emulator/gui` uses PyQt6.

Scope rule (from [docs/intellectual-scope-and-roadmap.md](docs/intellectual-scope-and-roadmap.md)):
before adding a CPU, device or machine, ask whether it helps reproduce the early
Intel/MCS/Intellec ecosystem or a historically relevant system around it. If
not, leave it out. Prefer depth, fidelity and debugging usefulness over breadth.
Do not add 8086-and-later CPUs or unrelated Z80 machines.

## Commands

```text
python -m pip install -e ".[dev,gui]"
python -m pytest                          # whole suite, normally well under a minute
ruff format emulator tests scripts
ruff check emulator tests                 # rules E, F, W, I; line length 100
pyright                                   # basic mode, emulator/
python scripts/add_license_headers.py --check
```

- GUI tests need PyQt6 and pytest-qt; on a headless machine set
  `QT_QPA_PLATFORM=offscreen`. They skip if PyQt6 is missing.
- The historical 8080/8085 software tests are skipped unless
  `INTELLECTUAL_8080_TEST_DIR` / `INTELLECTUAL_8085_TEST_DIR` are set. Those
  binaries are not redistributed. Do not commit third-party ROMs, test media or
  other material whose redistribution rights are unclear.
- The Help -> About dialog reads the version from `pyproject.toml` in a source
  checkout (`emulator/about.py`), so bump the version only there.
- Release archive: `python scripts/package_release.py . ../intellectual_v<version>.zip --version <version>`
  (put the archive outside the source tree; the script also rewrites `version`
  in `pyproject.toml`).

CI (`.github/workflows/ci.yml`) runs `ruff check`, `pyright` and `pytest`. Keep
all three green.

## Layout

```text
emulator/core      machine, clock, events, state, replay
emulator/cpu       4004, 4040, 8008, 8080, 8085 and Z80-family cores
emulator/bus       memory/I-O buses and the MCS-80/85 cycle and transaction layers
emulator/devices   RAM/ROM and peripheral models
emulator/machines  machine composition roots
emulator/assembler assemblers (4004, 4040, 8008, 8080, 8085, Z80)
emulator/debug     breakpoints and disassemblers (same six processors)
emulator/testing   optional historical-software harnesses
emulator/gui       PyQt6 workbench (the only Qt-dependent package)
tests/             unit and integration tests; tests/cpu for CPUs; tests/gui for the GUI
docs/              guides, references and per-component notes
```

## Rules for the code

- **License header.** Every `.py` file starts with the three-line copyright and
  `SPDX-License-Identifier: GPL-2.0-or-later` header (after any shebang or
  encoding line). `python scripts/add_license_headers.py` adds it to new files.
- **Style.** `ruff format`, line length 100, imports sorted. One statement per
  line: no `if x: a; b` one-liners or semicolons. Add type annotations to public
  APIs; most modules use `from __future__ import annotations`.
- **Qt stays in the GUI.** `emulator.core`, `cpu`, `bus`, `devices`, `machines`,
  `assembler` and `debug` must not import PyQt.
- **Determinism.** Emulation must not depend on wall-clock time, randomness,
  host byte order or iteration order of unordered data. Results must be
  reproducible, and replay must stay exact (`emulator/core/replay.py`).
- **Devices** subclass `Device` (`emulator/devices/device.py`):
  - implement `reset()`, and `save_state()` / `load_state()` returning and
    accepting plain JSON-serializable dicts; `load_state` should reject state it
    does not understand;
  - if a normal read has side effects, override `peek()` with a non-consuming
    read;
  - report deterministic wait states through `access_wait_states()`;
  - keep the model logical and digital. Analog behavior and target-specific
    board wiring are out of scope unless a documented target needs them, and each
    device note says what is deferred.
- **One instruction table per CPU.** The assembler and disassembler for a processor
  both read its table (`emulator/cpu/*/instructions.py`).
  Change the table, not the consumers, and keep its cross-checks against the core
  (instruction lengths, and the encodings by execution) passing. A disassembler's
  output must assemble back to the same instruction.
- **Machines** are composed in `emulator/machines`; do not hard-wire a peripheral
  into a CPU core.
- **CPU timing has several views that must agree.** For the Z80, `step()`, the sum
  of the `step_timed()` events, and the per-T-state trace must be identical for
  every opcode form. A timing profile that does not match its bus events falls
  back silently to an empty trace, so after changing timing run
  `tests/cpu/test_z80_bus_trace_regressions.py`, whose sweep covers every form.
  Apply the same discipline to the 8080/8085/8008 timing paths.
- **Known pitfalls.** `EmulatorController.assemble_source()` loads the image at the
  controller's load address and puts the PC there; a source `ORG` only positions code
  within the image. `machine.reset()` clears RAM. Load programs after
  resetting, or pass `program=` at creation and step without resetting.

## Rules for tests

- Add or extend a test with every behavior change; a fix needs a regression test
  that fails without it.
- Name test modules after what they cover (`tests/test_8224.py`,
  `tests/test_historical_serial_configurations.py`), and CPU tests
  `tests/cpu/test_<cpu>_<topic>.py`. Test names describe behavior.
- **Never name files, tests, functions or documents after development phases or
  sequence numbers** (no `phase9`, `10_47`, `4c`). Describe the subject.
- Tests must be deterministic, need no network, and finish quickly.
- Passing tests are evidence of agreement with the documentation, not hardware
  validation. Do not describe the emulator or a device as hardware-validated
  unless physical-hardware evidence exists; keep documentation-derived tests,
  emulator comparisons, historical-software runs and hardware comparison distinct.

## Rules for documentation and tracking

- Update the docs in the same change as the code. If a reference doc, the GUI
  manual or the README says something your change makes untrue, fix it.
  Verify claims against the code rather than memory; this project has had
  confident doc statements that were wrong.
- Record user-visible changes in `CHANGELOG.md` under the in-progress version.
- Track work in `docs/TODO.md` using the domain identifiers in
  [docs/work-items.md](docs/work-items.md) (`CPU-`, `BUS-`, `PER-`, `MEM-`,
  `SYS-`, `GUI-`, `IO-`, `DOC-`, `REL-`). Do not reuse the old phase numbers.
- Design and conformance notes for completed work go in `docs/`, named by area
  (`cpu-8085-...`, `device-intel8279.md`, `bus-...`, `io-...`, `gui-...`,
  `integration-...`, `system-...`, `validation-...`). Add each new note to the
  matching table in [docs/implementation-notes.md](docs/implementation-notes.md),
  using its work-item ID in the first column.
- A device or CPU note states what is implemented, how it is tested, and what is
  deliberately deferred.

## Working with the maintainer

- Base work on the tree the maintainer actually provides, not on an earlier copy.
  Preserve each file's existing line endings (Python and Markdown are LF; a few
  repository files such as `.gitignore` and the CI workflow use CRLF).
- Deliver changes as an ordered series of small patches that apply to that tree
  (`git format-patch`). Never replace or silently alter a patch you already
  delivered: if it needs changes, deliver a new incremental patch against the
  maintainer's stated tree and say exactly what changed.
- Apply your patches to a clean copy and run the tests before handing them over.
  Say plainly what you could not run (for example pytest, ruff or pyright when
  the network is unavailable) and never report such checks as passing.
- If you discover that something you stated or delivered earlier was wrong, say
  so promptly and correct it in its own change.
