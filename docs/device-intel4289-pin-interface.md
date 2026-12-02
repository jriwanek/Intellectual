# Intel 4289 pin-level interface boundary

## Scope

This phase extends the existing standalone `Intel4289` model to expose the
logical external pin boundary documented for the MCS-40 Standard Memory
Interface. Intel documents D0-D3 as the bidirectional CPU data bus, OPR/OPA as
the two four-bit program-memory data paths, A0-A7 and C0-C3 as decoded address
and chip-select outputs, and IN/OUT/PM/F-L as operation-control outputs. The
part also has logical phi1/phi2, SYNC, CM and RESET inputs. citeturn2search25

## Implemented

`Intel4289.set_cpu_pins()` now retains the CPU-side logical pin levels.
`Intel4289.pin_outputs()` exposes:

- A0-A7 and C0-C3
- the logical I/O data bus
- IN, OUT and PM operation assertions
- F/L half-byte selection

The new state is serialized and restored. Reset continues to place the
FIRST/LAST state at its initial value.

## Deliberate boundary

This is still not a cycle-accurate 4289 implementation. The model does not
claim to derive RDR/WRR/RPM/WPM automatically from raw CM/SYNC/clock waveforms,
nor does it model analog voltage levels, propagation delays, bus contention,
or the complete 4040 X1/X2/X3 phase relationship. Those belong to the later
4040/4289 machine-topology reconstruction.

## Validation

Dedicated 4289 regression coverage: **8 passed**.

## References

- Intel Corporation, *MCS-40 User's Manual*, November 1974, 4289 Standard
  Memory Interface, pp. 4-20 through 4-27. citeturn2search25
- Intel Corporation, *MCS-40 Microcomputer Set Advance Specifications*,
  September 1974.


## Phase 10-114 follow-up — 4040 timing bridge

The standalone 4289 pin boundary is now reachable from the existing 4040 timing
event stream through `Intel4289TimingAdapter`. `Intel4040Machine.attach_4289()`
installs the adapter, and `step_timed()` returns one `MCS40BusCycleEvent` for
each A1-A3/M1-M2/X1-X3 phase. RPM/WPM and ordinary fetch/I/O operations are
classified at that logical boundary, and the 4289 address/control pins are
updated for each phase.

This is deliberately a digital phase bridge, not an analog simulation. The
Intel MCS-40 timing documentation supplies the phase relationships and the
4289 timing boundary, while exact negative-voltage waveform amplitudes,
propagation delays, and pin slew remain outside this model.
