# Debugger Feature Audit

## Requested debugger features

| Feature | Status | Notes |
|---|---|---|
| Breakpoints | Complete | Address and source-line breakpoints; conditional expressions; hit counts; shared 4004/4040/8008 model. |
| Single-step | Complete | Instruction-level stepping for all three CPUs; 8008 also has T-state trace generation. |
| Register inspection | Complete | Live register/flag panel; editable architectural registers for all three CPUs. |
| Memory inspection | Complete | Editable hexadecimal program-memory viewer with CPU-width-aware addressing. |
| Disassembly | Complete | 4004/4040/8008 disassembly; 8008 is table-driven and supports symbols. |
| Trace | Complete | 8008 PCI/PCR/PCC/PCW/T-state bus trace plus unified instruction trace events for 4004/4040/8008. |
| Save/load state | Complete | Standalone state files and project/session state are supported for all three CPUs. |

## Requested PyQt GUI shell

| Feature | Status | Notes |
|---|---|---|
| MainWindow | Complete | Shared multi-CPU PyQt6 workbench shell. |
| CPU panel | Complete | Registers, flags, editing, CPU selection, run/step/reset controls. |
| Memory viewer | Complete | 16x16 hexadecimal editor with navigation. |
| Disassembler | Complete | Integrated debugger/disassembly view and mixed source/disassembly view. |
| Debugger | Complete | Breakpoints, conditional breakpoints, source mapping, navigation, run-to-cursor, state control. |
| Serial console | Complete | ASR-33/Intellec-style terminal endpoint at 110 baud for 8008 and external 4004/4040 ROM-I/O adapters; configurable mapping/settings, RX/TX queues, reader-control state, and state/project persistence. |

## Remaining TODO

1. Add a GUI-level PyQt6 test harness; the current CI/package environment does not include PyQt6, so widget instantiation cannot currently be exercised by the automated suite.

### Phase 5-18 update

Paper-tape reader/punch emulation is now implemented as a machine device shared by the 4004, 4040, and 8008 serial endpoints. The reader runs at the historical ASR-33 rate of approximately 10 characters/second, reader-control software can start/stop transport, and the punch captures transmitted 7-bit data when enabled.
