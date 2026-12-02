# Intellectual Work-Item System

The project formerly accumulated implementation work under numbered Phase 5/6/7/8/9/10 labels. Those labels are now historical. New work uses stable domain-oriented identifiers.

| Prefix | Scope | Examples |
| --- | --- | --- |
| `CPU-` | CPU core, instruction behavior, CPU-specific timing | `CPU-8085-001` |
| `BUS-` | Shared buses, transactions, timing traces, topology primitives | `BUS-MCS80-001` |
| `PER-` | Peripheral IC models and peripheral-specific behavior | `PER-8206-001`, `PER-8293-001` |
| `MEM-` | Memory ICs and memory-subsystem components | `MEM-PROM-001` |
| `SYS-` | Complete historical machines and board-level integration | `SYS-ISBC544-001` |
| `GUI-` | GUI, debugger, editor, visualization | `GUI-001` |
| `IO-` | Serial, paper tape, cassette, terminal and other external I/O | `IO-SERIAL-001` |
| `DOC-` | Documentation, source research, reference synchronization | `DOC-001` |
| `REL-` | Release packaging, metadata, repository hygiene | `REL-001` |

The numeric suffix is local to the workstream and remains stable once assigned.

Completed historical work is documented in the notes indexed by [implementation-notes.md](implementation-notes.md). Their former sequence numbers are kept only for traceability and must not be used as identifiers for newly started work. Do not name new files, tests or documents after development phases.
