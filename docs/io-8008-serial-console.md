# 8008 Serial Console Completion

Phase 5-16 completes the first serial-terminal pass for the Intel 8008 workbench.

## Historical mapping

The default ASR-33/SIM8-01 mapping is now:

- Input port 0: DATA IN
- Output port 2: DATA OUT
- Output port 3: tape-reader control

The endpoint remains a terminal-facing model rather than a physical 20 mA current-loop simulation. Intel documentation assigns the SIM8-01 TTY interface to these ports and describes approximately 110 ms for an eight-data-bit character frame with control bits. citeturn0search0turn0search1

## Serial behavior

- 110 baud timing metadata
- 100 ms nominal character time (11 bits / 110 baud)
- 7-bit ASCII terminal data
- optional uppercase conversion for ASR-33-style keyboard behavior
- configurable CR/CRLF/raw input handling
- configurable raw/CRLF/LF output handling
- tape-reader control state
- optional pacing flag for front-end timing policy
- RX/TX queue state serialization
- configurable 8008 I/O port mapping

## GUI

The Serial Console tab now exposes:

- input/output/reader-control port numbers
- uppercase mode
- input and output newline modes
- local echo
- live RX/TX queue counts
- nominal character timing

## State and project handling

Controller standalone state and project state include the serial endpoint state. Loading an older state/project without serial data retains normal defaults.

## Validation

The phase package passes the non-exhaustive test suite:

- 215 passed
- `tests/cpu/test_4004_exhaustive.py` remains excluded from the quick packaging gate because it is intentionally long-running.
- PyQt6 widget instantiation remains untested in this environment because PyQt6 is not installed.
