# Unified Trace and Serial Audit

## Unified debugger trace

The GUI controller now publishes a CPU-family-neutral `cpu.trace` event after
`trace_instruction()` for Intel 4004, 4040, and 8008.

The common record contains CPU family, instruction address, opcode, PC after
execution, and instruction cycle count when available. The 8008 retains its
more detailed PCI/PCR/PCC/PCW and T-state trace.

## ASR-33 / Intellec serial console

The existing serial console is intentionally associated with the 8008/Intellec
I/O model. It provides a 110-baud, 7-bit ASCII terminal endpoint with receive,
transmit, and status queues.

The Intel 4004 and 4040 do not have an equivalent native byte-wide serial I/O
port in the current machine model. A fake serial port was therefore not added
merely for GUI symmetry. A future 4004/4040 serial peripheral should be an
explicit external device/protocol adapter rather than a CPU modification.

## Validation

`PYTHONPATH=. pytest -q tests --ignore=tests/cpu/test_4004_exhaustive.py`

Result: **209 passed**.
