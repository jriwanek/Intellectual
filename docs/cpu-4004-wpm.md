# Intel 4004 WPM programmable-memory bus extension

The Intel MCS-4 documentation treats WPM as a programmable-memory interface operation rather than native 4001 ROM behavior. The standard-memory interface forces the 4289 C0-C3 outputs high during WPM/RPM, so external logic can select a RAM/PROM page; the SRC register supplies the eight-bit word address. WPM transfers the accumulator nibble and alternates the FIRST/LAST state for successive writes.

This phase adds a functional bus-level WPM extension without claiming phase-accurate X1/X2/X3 timing. A default page is provided for the simple one-page configuration, while callers can select the external page explicitly. The ROM/program image remains untouched.

The 4040 bus receives the same extension with a 5-bit external page selector, matching the documented possibility of up to 32 pages / 8 KiB through external page decoding.

Exact electrical write strobes, external decoder propagation, and machine-level 4040/4289 wiring remain deferred.
