# Intel 8008 Phase 4c-6 — Final Timing Validation

## Scope

Final validation of the Phase 4c timing model after implementation of:

- T-state definitions and state codes
- PCI/PCR/PCC/PCW cycle classification
- multiplexed T1/T2/T3 bus transfers
- READY/WAIT insertion
- interrupt T1I acknowledgement
- interrupt bus-cycle reconstruction
- multi-cycle operand fetch reconstruction

Phase 4c models the external machine-cycle interface. It does not attempt to replace the functional CPU execution model with a transistor-level implementation.

## Validation

Targeted regression suite:

```text
PYTHONPATH=. pytest -q tests/cpu/test_8008.py tests/cpu/test_4004.py tests/cpu/test_4040.py tests/test_ram.py tests/test_clock.py tests/test_events.py tests/test_memory.py
```

Result:

```text
112 passed in 7.92s
```

## Verified timing behavior

- All documented state-code values used by the model are covered by tests.
- Instruction fetches use PCI.
- Immediate and address-byte reads use PCR.
- I/O instructions use PCC.
- Memory writes use PCW.
- Memory operands generate a separate external bus cycle.
- Three-byte control instructions fetch both operand bytes even when a conditional branch is not taken.
- READY-low operation inserts WAIT states before T3.
- Multiple configured WAIT states are preserved for each applicable bus cycle.
- Interrupt acknowledgement uses T1I rather than T1.
- Restart interrupts expose the externally supplied opcode at T3.
- CALL interrupts preserve the interrupted PC while fetching the externally supplied call target.
- Existing 4004/4040 functional behavior remains regression-clean.

## Boundary

Phase 4c is now complete. Exact device-specific electrical behavior, propagation delays, DMA-style bus ownership, and higher-level READY/interrupt hardware integration remain outside this phase and can be addressed by later hardware-model work if required.
