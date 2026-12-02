# Native 8080 I/O and interrupt-control T-state execution

This increment extends the native per-T-state Intel 8080 executor to the
instruction families that directly exercise the I/O and interrupt-enable
control paths.

## Native instructions

- `IN port` (`DB`)
- `OUT port` (`D3`)
- `DI` (`F3`)
- `EI` (`FB`)

`IN` and `OUT` now perform the port transaction during the T3 state of their
`INPUT`/`OUTPUT` machine cycle. The port number is fetched as the instruction's
second byte during a normal memory-read cycle. `IN` places the returned byte in
A; `OUT` presents A to the selected port. Neither instruction changes the
condition flags.

`DI` clears the interrupt-enable state at its internal T4 boundary and also
cancels a pending delayed enable. `EI` establishes the existing delayed-enable
state at its internal T4 boundary; the normal instruction-completion machinery
continues to make the enable effective after the following instruction, as
required by the functional 8080 model.

## Timing

The native sessions emit the documented 10-state timing for `IN` and `OUT`,
and the four-state timing for `DI` and `EI`. The `INPUT` and `OUTPUT` machine
cycles use the corresponding 8080 status/control vocabulary and execute their
real MCS-80 bus transactions at T3.

The historical Intel documentation describes `IN`/`OUT` as 3-cycle, 10-state
instructions and `DI`/`EI` as 1-cycle, 4-state instructions. It also specifies
that EI enables interrupts following execution of the next instruction rather
than immediately. See the Intel 8080 Microcomputer Manual and 8080 Programming
Manual.

## Still deferred

- Native HLT/HLTA sequencing and indefinite halt-state operation.
- Native interrupt-acknowledge machine cycles.
- Remaining miscellaneous accumulator/rotate instructions.
- HOLD/HLDA bus ownership behavior.

Those remain separate timing work rather than being represented as ordinary
memory/I/O instruction cycles.
