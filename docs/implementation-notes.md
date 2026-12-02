# Implementation Notes

Detailed design and conformance notes for work that has been completed.
Each note records what a piece of the emulator implements, how it is tested,
and what is deliberately deferred. They are historical records: the current
behavior is described by the reference documents listed in [README.md](README.md),
and open work is tracked in [TODO.md](TODO.md) under the identifiers described in
[work-items.md](work-items.md).

Older notes were originally named after the order in which the work was done.
That sequence number is kept in the *ID* column so older references (commit
messages, `TODO.md` entries such as `H10-100`) can still be traced; it carries
no other meaning. New notes use their work-item ID from
[work-items.md](work-items.md) (for example `PER-8206-001`) instead.

The `8008-*.md` notes in this directory keep their own historical numbering.

## GUI and workbench

| ID | Note |
| --- | --- |
| GUI-001 | [Flat-CPU Hardware Controls and Bus Traces](gui-flat-cpu-hardware-controls.md) |
| GUI-002 | [Program Binary and Paper-Tape Export](gui-program-image-export.md) |
| 5 (audit) | [Debugger Feature Audit](gui-debugger-feature-audit.md) |
| 5-1 | [Usable PyQt6 GUI](gui-foundation.md) |
| 5-2 | [Emulator Workbench](gui-workbench.md) |
| 5-3 | [Multi-CPU GUI Support](gui-multi-cpu-support.md) |
| 5-4 | [Hardware-Oriented Workbench](gui-hardware-workbench.md) |
| 5-5 | [GUI Usability and Polish](gui-usability.md) |
| 5-6 | [Machine Configuration and Program Management](gui-machine-configuration.md) |
| 5-7 | [Project and Session Management](gui-project-session.md) |
| 5-8 | [Source/program workflow](gui-source-workflow.md) |
| 5-9 | [Source/Debugger Integration](gui-source-debugger.md) |
| 5-10 | [Source/Disassembly Experience](gui-source-disassembly.md) |
| 5-11 | [Source Editor Experience](gui-source-editor.md) |
| 5-13 | [Debugger Breakpoint Synchronization and Execution Controls](gui-debugger-execution-controls.md) |
| 10-104 | [GUI paper-tape hex/ASCII inspector](gui-paper-tape-inspector.md) |

## Serial, tape and I/O

| ID | Note |
| --- | --- |
| 5-15 | [Unified Trace and Serial Audit](io-trace-and-serial-audit.md) |
| 5-16 | [8008 Serial Console Completion](io-8008-serial-console.md) |
| 5-17 | [Intel 4004/4040 Serial Adapter](io-4004-4040-serial-adapter.md) |
| 5-20 | [Paper-Tape Format and ASR-33 Cleanup](io-paper-tape-format.md) |
| 5-22 | [Cassette waveform fidelity](io-cassette-waveform.md) |
| 7-1 | [Serial architecture and 8251A foundation](io-serial-architecture.md) |
| 7-4 | [Serial endpoints](io-serial-endpoints.md) |

## Timing, replay and architecture audits

| ID | Note |
| --- | --- |
| 5-23 | [Portability / Endianness](timing-portability-endianness.md) |
| 5-24 | [CPU Timing Audit](timing-cpu-audit.md) |
| 5-25 | [Memory / Device Timing](timing-memory-and-device.md) |
| 5-26 | [Unified timing](timing-unified.md) |
| 5-28 | [Deterministic Replay](deterministic-replay.md) |
| 5-29 | [Historical Compatibility Tests](historical-compatibility-tests.md) |
| 5-30 | [Final Architecture Audit](architecture-audit.md) |
| 6-3 | [Execution Control](execution-control.md) |

## MCS-4 and 4004/4040 CPUs

| ID | Note |
| --- | --- |
| 6-1 | [Intel 4004 Hardening and Cycle Accuracy](cpu-4004-cycle-accuracy.md) |
| 6-2 | [Intel 4040 hardening and cycle-accurate timing](cpu-4040-cycle-accuracy.md) |
| 10-113 | [Intel 4004 WPM programmable-memory bus extension](cpu-4004-wpm.md) |

## 8080 CPU

| ID | Note |
| --- | --- |
| CPU-8080-002 | [8080 reference model and differential tests](validation-8080-reference-model.md) |
| CPU-8080-003 | [Historical program run tooling](validation-historical-run-tooling.md) |
| 10-2 | [Intel 8080 functional instruction coverage](cpu-8080-instruction-coverage.md) |
| CPU-8080-001 | [8080/8085 undocumented control-flow opcode behavior](cpu-8080-undocumented-opcodes.md) |
| 10-3 | [Intel 8080 functional interrupt acceptance](cpu-8080-interrupts.md) |
| 10-4 | [Intel 8080 timing foundation](cpu-8080-timing-foundation.md) |
| 10-5 | [Intel 8080 T-state timing foundation](cpu-8080-tstate-foundation.md) |
| 10-6 | [Intel 8080 stateful T-state execution bridge](cpu-8080-stateful-tstate-execution.md) |
| 10-7 | [Intel 8080 READY/TW persistence](cpu-8080-ready-wait-persistence.md) |
| 10-8 | [Native 8080 T-state execution slice](cpu-8080-native-tstates.md) |
| 10-10 | [Native 8080 data-path T-state expansion](cpu-8080-native-data-path.md) |
| 10-11 | [Native 8080 memory and register-pair timing](cpu-8080-native-memory-register-pairs.md) |
| 10-12 | [Intel 8080 native register/control timing](cpu-8080-native-register-control.md) |
| 10-13 | [Intel 8080 native stack timing](cpu-8080-native-stack.md) |
| 10-14 | [8080 native control-flow T-state execution](cpu-8080-native-control-flow.md) |
| 10-15 | [Native 8080 I/O and interrupt-control T-state execution](cpu-8080-native-io-interrupt-control.md) |
| 10-16 | [8080 native miscellaneous accumulator operations](cpu-8080-native-misc.md) |
| 10-17 | [8080 HLT and interrupt acknowledge timing](cpu-8080-halt-interrupt-acknowledge.md) |
| 10-18 | [Intel 8080 HOLD/HLDA bus ownership](cpu-8080-hold-hlda.md) |
| 10-19 | [8080 HOLD/HLDA cycle-boundary validation](cpu-8080-hold-cycle-boundaries.md) |
| 10-20 | [8080 HOLD internal completion](cpu-8080-hold-internal-completion.md) |
| 10-21 | [8080 HLDA and bus-floating trace semantics](cpu-8080-hlda-bus-floating.md) |
| 10-22 | [8080 native timing conformance](cpu-8080-native-timing-conformance.md) |
| 10-23 | [Intel 8080 RESET timing and state behavior](cpu-8080-reset.md) |
| 10-24 | [8080 RESET/HOLD/INT arbitration](cpu-8080-reset-hold-int-arbitration.md) |
| 10-25 | [Intel 8080 RESET during timed execution](cpu-8080-reset-mid-instruction.md) |
| 10-26 | [Intel 8080 status/control trace conformance](cpu-8080-status-control-trace.md) |
| 10-27 | [8080 Cross-Control Timing Validation](cpu-8080-cross-control-timing.md) |
| 10-28 | [8080 Machine-Cycle Trace Audit](cpu-8080-machine-cycle-trace-audit.md) |
| 10-29 | [Intel 8080 Control-Boundary Timing Audit](cpu-8080-control-boundary-audit.md) |
| 10-30 | [Intel 8080 Final Timing Conformance Audit](cpu-8080-final-timing-conformance.md) |

## Z80 functional conformance and timing

| ID | Note |
| --- | --- |
| CPU-Z80-004 | [Z80 historical validation: ZEXDOC and ZEXALL](validation-z80-historical-software.md) |
| CPU-Z80-001 | [Z80 opcode, prefix, Q and WZ conformance audit](cpu-z80-prefix-conformance.md) |
| CPU-Z80-002 | [Z80 strict timing-profile application](cpu-z80-strict-timing-profiles.md) |
| CPU-Z80-002 | [Z80 timing-profile dispatch table](cpu-z80-timing-profile-table.md) |
| CPU-Z80-002 | [Z80 BUSREQ instruction-boundary limitation](cpu-z80-busreq-boundary.md) |
| CPU-Z80-002 | [Z80 resumable BUSREQ execution](cpu-z80-resumable-busreq.md) |

## 8008 CPU and assembler

| ID | Note |
| --- | --- |
| CPU-8008-001 | [Intel 8008 assembler/disassembler round-trip conformance](cpu-8008-assembler-roundtrip.md) |

## 8085 CPU

| ID | Note |
| --- | --- |
| 10-31 | [Intel 8085 functional core](cpu-8085-functional-core.md) |
| 10-32 | [Intel 8085 timing foundation](cpu-8085-timing-foundation.md) |
| 10-33 | [Intel 8085 instruction timing differences](cpu-8085-instruction-timing-differences.md) |
| 10-34 | [Intel 8085 multiplexed bus and ordinary machine cycles](cpu-8085-multiplexed-bus.md) |
| 10-36 | [8085 interrupt acknowledge and RESET timing](cpu-8085-interrupt-reset-timing.md) |
| 10-37 | [Intel 8085 final timing and bus conformance](cpu-8085-final-timing-conformance.md) |
| 10-55 | [Intel 8085 cycle/bus-model closure](cpu-8085-cycle-bus-closure.md) |
| 10-58 | [Intel 8085-specific conformance](cpu-8085-specific-conformance.md) |
| 10-59 | [Intel 8085 HOLD/HLDA boundary validation](cpu-8085-hold-hlda-boundary-validation.md) |

## MCS-80/85 bus and transaction layer

| ID | Note |
| --- | --- |
| BUS-MCS80-002 | [Unobserved bus fast path](bus-mcs80-unobserved-fast-path.md) |
| 10-47 | [MCS-80/MCS-85 timer, bus, I/O, and interrupt plumbing](bus-mcs80-timer-io-interrupt-plumbing.md) |
| 10-67 | [MCS-80/85 Bus-State Persistence Boundary](bus-mcs80-bus-state-boundary.md) |
| 10-68 | [MCS-80 platform control-line API](bus-mcs80-platform-control-lines.md) |
| 10-69 | [MCS-80 I/O transaction boundary](bus-mcs80-io-transaction-boundary.md) |
| 10-70 | [MCS-80/85 non-consuming bus inspection](bus-mcs80-nonconsuming-peek.md) |
| 10-71 | [MCS-80/85 peripheral peek audit](bus-peripheral-peek-audit.md) |
| 10-72 | [Common memory inspection contract](bus-common-memory-inspection-contract.md) |
| 10-73 | [MCS-80/85 Machine Transaction Model](bus-mcs80-machine-transaction-model.md) |
| 10-74 | [MCS-80/85 transaction commitment session](bus-mcs80-transaction-session.md) |
| 10-75 | [Common MCS-80/85 Machine-Cycle Abstraction](bus-common-mcs80-85-machine-cycle.md) |
| 10-76 | [Common MCS-80/85 Timing-Event Projection](bus-common-timing-event-projection.md) |
| 10-77 | [Reusable MCS-80/85 timing trace interface](bus-mcs80-timing-trace-interface.md) |
| 10-78 | [MCS-80/85 Timing Trace Comparison and Bounded Capture](bus-mcs80-timing-trace-comparison.md) |
| 10-79 | [Direct MCS-80/85 Timing Trace Attachment](bus-direct-timing-trace-attachment.md) |
| 10-80 | [MCS-80/85 Timing Trace Interchange](bus-timing-trace-interchange.md) |

## Devices and peripherals

| ID | Note |
| --- | --- |
| 7-5 | [Intel 8250 UART Core](device-intel8250-uart.md) |
| 7-6 | [Intel 8212 Parallel I/O Port Core](device-intel8212.md) |
| 7-7 | [Intel 8214 Priority Interrupt Control Unit](device-intel8214.md) |
| 9 | [Early Intel Peripheral Expansion](device-early-intel-peripheral-expansion.md) |
| 10-38 | [Intel 8231/8231A arithmetic processing unit](device-intel8231-apu.md) |
| 10-39 | [AMD Am9511A reference behavior](device-am9511a-reference-behavior.md) |
| 10-40 | [Intel 8232 FPU](device-intel8232-fpu.md) |
| 10-41 | [AMD Am9512 reference behavior](device-am9512-reference-behavior.md) |
| 10-42 | [Intel 8294 / 8294A Data Encryption/Decryption Unit](device-intel8294.md) |
| 10-82 | [Intel 8155 / 8155H RAM, PPI and timer](device-intel8155.md) |
| 10-84 | [Intel 4003 MCS-4/MCS-40 shift register](device-intel4003.md) |
| 10-85 | [Intel 4008/4009](device-intel4008-4009.md) |
| 10-86 | [Intel 4101 Static RAM](device-intel4101.md) |
| 10-87 | [Intel 4207 / 4209 / 4211 MCS-40 GPI/O](device-intel4207-4209-4211.md) |
| 10-88 | [Intel 4265 programmable general-purpose I/O](device-intel4265.md) |
| 10-89 | [Intel 4269 programmable keyboard/display](device-intel4269.md) |
| 10-90 | [Intel 4289 standard memory interface](device-intel4289.md) |
| 10-91 | [Intel 4201 / 4201A clock generator](device-intel4201.md) |
| 10-92 | [Intel 8205 decoder](device-intel8205.md) |
| 10-93 | [Intel 8216 bidirectional bus driver](device-intel8216.md) |
| 10-94 | [Intel 8156 / 8156H](device-intel8156.md) |
| 10-95 | [Intel 8355 ROM/I/O](device-intel8355.md) |
| 10-96 | [Intel 8755 / 8755A EPROM/I/O](device-intel8755.md) |
| 10-97 | [Intel 8271 Floppy Disk Controller](device-intel8271.md) |
| 10-98 | [Intel 8273 HDLC/SDLC Protocol Controller](device-intel8273.md) |
| 10-99 | [Intel 8275 programmable CRT controller](device-intel8275.md) |
| 10-100 | [Intel 8279 programmable keyboard/display interface](device-intel8279.md) |
| 10-101 | [Intel 8224 clock generator and driver](device-intel8224.md) |
| 10-102 | [Intel 8228 / 8238](device-intel8228-8238.md) |
| 10-103 | [Intel 8155 / 8155H Port A/B handshake signaling](device-intel8155-handshake.md) |
| 10-106 | [Intel 4308 MCS-40 ROM/I/O](device-intel4308.md) |
| 10-110 | [Intel 4289 pin-level interface boundary](device-intel4289-pin-interface.md) |
| 10-118 | [Intel 4265 MCS-4 mode-12 attachment](device-intel4265-mcs4-attachment.md) |
| 10-121 | [Intel 8185 and 8226](device-intel8185-8226.md) |

## Integration and system configurations

| ID | Note |
| --- | --- |
| 7-2 | [8251/8251A integration with the 8008 bus](integration-8251-8008.md) |
| 7-3 | [8253 Baud-Clock Integration](integration-8253-baud-clock.md) |
| 8 | [Historical 8080/8085 serial machine configurations](system-8080-8085-serial-configurations.md) |
| 9-8212 | [Intel 8212/8214 historical 8080 integration](integration-8212-8214-8080.md) |
| 10-43 | [Intel 8250 integration with an 8080 system](integration-8250-8080.md) |
| 10-44 | [Intel 8250 integration with an 8085 system](integration-8250-8085.md) |
| 10-45 | [8251/8251A integration with Intel 8080 systems](integration-8251-8080.md) |
| 10-46 | [8251/8251A integration with Intel 8085](integration-8251-8085.md) |
| 10-119 | [Intel iSBC 544 8085 machine composition](system-isbc544.md) |

## Validation and conformance

| ID | Note |
| --- | --- |
| 10-48 | [Intel 8250 integration validation with the 8085](validation-8250-8085.md) |
| 10-51 | [Intel 8080 cycle/bus timing validation](validation-8080-cycle-bus.md) |
| 10-52 | [Arithmetic-processor reference/conformance tests](validation-arithmetic-reference.md) |
| 10-53 | [Integrated CPU/peripheral timing and compatibility validation](validation-integrated-cpu-peripheral.md) |
| 10-56 | [8080 historical software validation harness](validation-8080-historical-software.md) |
| 10-57 | [8085 historical software validation harness](validation-8085-historical-software.md) |
