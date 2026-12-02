# Intel 4201 / 4201A clock generator

## Scope

This phase adds a standalone functional model for the Intel 4201 MCS-40 clock
generator and the later 4201A compatibility variant. The historical model is
kept at the externally useful digital boundary; it is not presented as an
analog/transistor-level recreation.

## Documented behavior used

Intel's MCS-40 User's Manual describes the 4201 as a CMOS clock generator with
an external crystal, two MOS/TTL phase-clock output paths, RESET IN/RESET OUT,
a MODE input selecting the clock-divider mode, and single-step logic connecting
the 4040 STOP and STOP ACK signals. The manual states that the divider mode
selects division by 8 or 7 and that the clock generator provides non-overlapping
two-phase clocks for the MCS-40. It also states that leaving GND floating leaves
the MOS clock path operative while disabling the TTL clock outputs.

The manual's functional description further identifies a programmable internal
shift register and a phase decoder. Those internal structures are represented
here by deterministic digital state rather than transistor-level simulation.

## Implementation

`emulator/devices/mcs40.py` now contains:

- `Intel4201`;
- `Intel4201A`, using the same externally visible digital contract.

The model provides:

- configurable external-crystal frequency;
- mode 1 (/8) and mode 2 (/7) logical divider selection;
- non-overlapping phase-1 and phase-2 MOS outputs;
- TTL output suppression when the modeled GND connection is absent;
- RESET IN and RESET OUT;
- STOP/STOP ACK single-step control;
- SPDT-style N.OPEN/N.CLOSED single-step request inputs;
- deterministic `clock_tick()` / `tick()` progression;
- `peek()` inspection;
- complete state save/load.

The project default crystal value is 5.185 MHz, matching the later MCS-40/4201A
reference crystal associated with the 4801 device. The crystal frequency remains
configurable and is not modeled as a separate physical component in this phase.

## Boundaries

This phase does not claim:

- analog crystal-startup behavior;
- voltage-level simulation;
- transistor-level dynamic shift-register behavior;
- exact propagation delays;
- exact internal phase-decoder equations;
- complete 4201-to-4040 X1/X2/X3 wiring.

Those remain machine/topology work.

## Validation

Dedicated coverage verifies divider configuration, non-overlap of phase outputs,
MOS-versus-TTL behavior, reset, single-step/STOP ACK sequencing, 4201A
compatibility, and state restoration.

Full regression result:

```text
1139 passed, 3 skipped
```

## Sources

- Intel MCS-40 User's Manual, November 1974:
  https://www.bitsavers.org/components/intel/MCS40/MCS-40_Users_Manual_Nov74.pdf
- Intel MCS-40 Microcomputer Set Advance Specifications, September 1974:
  https://www.bitsavers.org/components/intel/MCS40/MCS_40_Microcomputer_Set_Advance_Specifications_Sep74.pdf
- Intel 4201A product summary/datasheet:
  https://www.alldatasheet.com/datasheet-pdf/pdf/114831/INTEL/P4201A.html
- Intel 4801 / 4201A family reference:
  https://www.cpushack.com/wp-content/uploads/2018/06/VintageIntelMicrochipsRev4.pdf


## Phase 10-117 control-boundary extension

The 4201's documented single-step STOP/STOP-ACK connection is now exposed at
the 4040 machine boundary. `Intel4040Machine.attach_4201()` installs a control-only
connection, and `tick_4201()` advances the 4201 while synchronizing its STOP
output to the 4040 STOP input and the 4040 STOP ACK state back to the 4201.

The 4201 phase outputs are intentionally not used as a replacement for the
existing 4040 timing engine. Complete X1/X2 clock-topology reconstruction remains
deferred.

Validation: **1271 passed, 4 skipped**.
