# Intel 4702A Programming Timing

The emulator's 4702A model now exposes the programmer-level timing boundary documented for the Intel Intellec 4/MOD 40 PROM programmer.

| Parameter | Modeled value |
| --- | --- |
| Programming location | 8-bit address, 256 locations |
| Nominal programming cycle | 3.25 ms |
| Next-cycle interval | 15 ms from cycle start |
| Cycles per location | 32 |
| Programming duty-cycle selection | 20% for 4702A |

The implementation models timing phases (`program`, `intercycle`, `complete`) rather than the programmer's 47/59/12/-10 V analog waveforms. Those voltage transitions remain outside the logical device model.

Source: Intel 98-095A, Intellec 4 Hardware and Microcomputer Modules Reference Manual, PROM Programmer Module description.
