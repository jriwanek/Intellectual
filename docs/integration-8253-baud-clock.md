# 8253 Baud-Clock Integration

Phase 7-3 adds an Intel 8253-compatible programmable interval timer and an
external clock path from an 8253 counter output into the 8251 USART.

## Implemented

- `Intel8253` device model.
- Four-port `Intel8253Adapter`.
- Binary 16-bit counters.
- Counter programming with low/high byte loading.
- Modes 0, 2, and 3.
- Mode 3 square-wave output with deterministic rising-edge callbacks.
- Gate state and serialized counter phase state.
- `Intel8251A.clock_edge()` for externally generated USART clock edges.
- `Intel8008Machine.attach_8253()`.
- `Intel8008Machine.connect_8251_clock()`.
- Optional PIT/USART construction through `Intel8008Machine.create()`.

## Historical configuration

The Intellec Series II hardware manual documents two 8251 USARTs clocked from
an 8253. Both USARTs use asynchronous mode with a 16X baud factor. Counter 0
is documented for channel 0 with a count of 698, producing approximately
1.74 kHz and therefore approximately 110 baud after the USART's divide-by-16
factor. Counter 1 supplies the second serial channel at approximately 38.4 kHz,
which becomes 2400 baud at 16X.

The emulator deliberately keeps the PIT and USART as separate devices and
connects them through a clock-edge callback. This avoids treating a PIT output
as merely another CPU clock frequency and permits different peripherals to
consume different counter outputs.

## Scope

Read-back command handling, full BCD behavior, and all six timer modes are not
yet required by the historical baud-clock path. They remain candidates for a
later general-purpose 8253 conformance pass.
