# Intel 8293 GPIB Electrical Boundary

The emulator models the 8293 as a logical IEEE-488 transceiver. Intel documents GPIB bus inputs as TTL-compatible Schmitt-trigger receivers and GPIB outputs as capable of sinking 48 mA.

| Parameter | Documented boundary | Model |
| --- | --- | --- |
| Input low | ≤ 0.8 V | Metadata |
| Input high | ≥ 2.0 V | Metadata |
| Receiver hysteresis | 400–600 mV | Metadata |
| Nominal receiver transitions | 1.0 V falling / 1.6 V rising | Schmitt helper |
| Bus output low | ≤ 0.5 V at 48 mA sink | Metadata |
| Bus output high | ≥ 2.4 V | Metadata |
| Bus-pin power-down leakage | ≤ 10 µA | Metadata |
| IEEE-488 termination | Required by the bus implementation | External system property |

## Scope

No internal termination resistor network or analog transistor model is invented. Target-specific termination, cabling, power sequencing, and detailed analog loading remain deferred until a documented 8291/8292 system is selected.

## Source

Intel MCS-51 User's Manual, 8293 electrical characteristics and pin descriptions.
