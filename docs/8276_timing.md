# Intel 8276 Timing Model

This document records the timing behavior currently modeled by Intellectual. The 8276 uses an external character clock derived from the dot clock; its character, line, and row counters generate the raster timing and buffer service signals.

| Signal/state | Model | Notes |
| --- | --- | --- |
| Character clock | Configurable | `set_character_clock()`; default logical value is 1 MHz because the device itself accepts an external clock rather than containing a fixed oscillator. |
| Character counter | Programmed characters + horizontal retrace count | One character-clock step advances the horizontal position. |
| Line counter | Programmed lines per character row | Raster position resets at the end of the programmed character-row height. |
| Row counter | Programmed rows + vertical retrace rows | Frame position advances after each completed raster line. |
| HRTC | Asserted during horizontal retrace characters | Begins after the programmed displayed-character count. |
| VRTC | Asserted during vertical-retrace lines | Begins after the programmed displayed rows and raster lines. |
| BRDY | Asserted at the beginning of a row refresh | Signals that the inactive row buffer is ready to receive character data. The state is cleared when the selected row buffer contains data. |
| Row buffers | Two 80-character maximum buffers | One buffer can represent the displayed row while the other is loaded for the next row. |

## Evidence boundary

The Intel datasheet identifies the character counter, line counter, row counter, raster timing, two row buffers, and BRDY function. Independent documented hardware examples show BRDY being used to initiate loading of a row buffer and an externally divided character clock driving the 8276. Exact pin-level AC timing remains a separate task.

Sources: Intel 8276 Small System CRT Controller datasheet; Intel iAPX-era hardware documentation; documented terminal hardware implementations using the 8276.

## Implementation boundary

- Implemented: deterministic character-clock stepping, horizontal/vertical timing state, BRDY, row-buffer timing state, save/restore.
- Deferred: exact AC timing limits, analog video generation, external character-ROM timing, and machine-specific dot-clock/display wiring.
