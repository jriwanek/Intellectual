# Intel 8295 Printer Interface Timing

The Intellectual model uses the documented logical printer-interface timing boundary from Intel documentation. This is not a claim of complete transistor/electrical emulation.

| Parameter | Value |
| --- | --- |
| Internal crystal | 6 MHz |
| Print delay after HOME inactive | 1.8 ms typical |
| Solenoid data setup | 25 µs |
| Solenoid data hold | \>1 ms; model uses 1 ms minimum |
| Motor hold after HOME active | 3.2 ms |
| PFEED setup after PFM active | 58 ms |
| PFM hold after PFEED active | 9.75 ms |

## Model boundary

The model exposes deterministic timing phases and signal-transition events. Solenoid strobe width remains programmable at 200–480 µs in 40 µs steps. Exact electrical driver behavior, load dependence, and the fixed 64-character 7×7 ROM remain open.

## Source

Intel Peripheral Design Handbook / UPI-41A Users Manual, 8295 printer interface timing and waveforms.
