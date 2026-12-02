# Intel 8085 cycle/bus-model closure

## Scope

This checkpoint closes the Phase 10 Intel 8085 cycle-accurate timing and bus-state model after the shared 8080 native T-state engine was completed. The 8085 continues to reuse the 8080 architectural data path, but its externally visible timing is represented through the 8085 bus model: IO/M, S1/S0, ALE, RD, WR, INTA, READY/TW, HLDA, and the multiplexed AD0-AD7 address/data bus.

The implementation is now advertised as cycle-accurate through `CPUCapabilities.cycle_accurate`. This is an API declaration backed by the existing exhaustive timing and bus-phase validation, not a claim that the 8085 is implemented independently of the 8080 data path.

## Closure corrections

- The 8085 CPU capability declaration now reports `cycle_accurate=True`.
- The 8085 timing-session documentation now explicitly describes the shared 8080 data path and 8085-specific external bus translation.
- RESET timing events now expose the external buses as floating, matching the documented reset bus condition.
- HALT timing events now expose the bus as floating rather than treating HALT as an ordinary active external bus cycle.
- Existing INTA handling was audited: the six-state acknowledge sequence is preserved, with INTA asserted only during its active acknowledge phase rather than being confused with RD/WR.
- READY/TW sequencing was revalidated at individual T-state boundaries, including multiple wait states before the T3 data phase.

## Validation

Dedicated closure tests cover:

1. Cycle-accurate capability declaration.
2. Three-state RESET timing and floating external bus.
3. HALT bus floating behavior.
4. Six-state INTA sequencing and multiplexed interrupt opcode data.
5. READY/TW preservation of the multiplexed address/data phases.
6. Existing exhaustive opcode timing and bus-control invariants.

The historical 8085 documentation describes T1 address presentation through ALE, multiplexed AD0-AD7 use, READY wait states, and separate interrupt/HOLD timing. The machine-state chart also identifies HALT/HOLD/RESET bus lines as high impedance. citeturn0search19turn0search20turn0search21

## Result

**Phase 10-55: PASS**

Dedicated closure and existing 8085 timing validation:

```text
30 passed
```

The complete project regression is required before packaging this checkpoint.
