# Intel 8008 Phase 4e-5 — Device Lifecycle and Final Validation

Phase 4e-5 closes the generic-framework integration work for the Intel 8008.

## Scope

- Registered generic devices participate in machine `tick()` lifecycle.
- Registered devices participate in machine `reset()` lifecycle.
- Registered device state is included in machine save/load snapshots.
- The 8008-specific `MCS8Bus` remains an adapter around generic memory and I/O buses rather than duplicating their mapped-device state.
- `machine_reset` is published after component reset, so observers see reset device state.
- Mapped memory and I/O devices retain their existing generic lifecycle contracts.

## Validation

The final Phase 4e regression suite covers:

- Intel 4004, 4040, and 8008 CPU behavior.
- 8008 timing, READY/WAIT, HALT, and interrupt behavior.
- Generic memory and I/O mapping.
- 8008 PCI/PCR/PCC/PCW and T-state event publication.
- Device transaction forwarding.
- Machine reset/save/load behavior.
- Registered-device tick/reset/save/load lifecycle.
- Preservation of the integrated-versus-standalone MCS8 bus distinction.

Final suite result: **427 tests passed**.

## Architectural boundary

The generic `Machine` owns lifecycle and state orchestration. The Intel 8008 CPU remains independent of the generic `EventBus` and concrete devices. `MCS8Bus` translates between the 8008-specific bus contract and the generic memory/I/O interfaces.

This matches the documented 8008 system model: processor timing and control are exposed through the external bus, while memory, I/O, READY, and INTERRUPT are system-level interfaces. The Intel documentation also specifies that STOPPED and WAIT can be indefinite and that interrupt acknowledgement uses T1I.
