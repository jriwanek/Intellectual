# 8251/8251A integration with the 8008 bus

## Scope

The 8251/8251A USART is now available as an optional peripheral on the
generic Intel 8008 machine. The integration deliberately uses a configurable
two-port window rather than inventing a universal historical port assignment.

## 8008-era compatibility

The 8008/MCS-8 documentation describes systems with programmable I/O and a
universal asynchronous serial interface, but it does not establish one
universal 8251 I/O address that can be applied to every 8008-era machine. The
MCS-8 bus therefore exposes the USART as a machine-level peripheral whose port
assignment is selected by the machine configuration.

Later Intel systems clearly used the 8251 with Intel processor buses. Intel's
8251A documentation explicitly describes compatibility with the 8080/8085
family and a processor-visible data/control interface. The Intellec Series II
manual documents two 8251 channels driven by an 8253 baud-rate generator; its
channel 0 used a 1.76 kHz clock with the 16x USART factor for 110 baud, while
channel 1 used 38.4 kHz for 2400 baud.

This establishes the architectural model without claiming that those later
Intellec Series II addresses or clock frequencies were present on every 8008
machine.

## Implementation

`MCS8USARTAdapter` provides:

- configurable base port from `0x00` through `0x1E`
- base port = USART data register
- base port + 1 = USART status/control register
- generic `IOBus` integration
- normal machine-device ticking
- machine state serialization
- collision detection through `IOBus.map()`

`Intel8008Machine.create()` accepts optional `serial_8251_port` and
`serial_8251_clock_hz` parameters. `attach_8251()` also permits attaching a
preconfigured `Intel8251A` instance.

No default 8251 mapping is enabled, preserving existing 8008 configurations.

## Timing boundary

The USART clock is explicitly configurable and is not assumed to equal the
8008 CPU clock. The current machine integration advances the USART using machine
cycles, so a future multi-clock/timer phase should replace that direct cycle
relationship when historically exact 8253-derived baud clocks are modeled.

## Historical references

- Intel 8251A programmable communication interface documentation.
- Intel MCS-8/8008 User's Manual, November 1973.
- Intel Intellec Series II Hardware Interface Manual, Chapter 3, Serial I/O
  Interfaces.

## Validation

The full regression suite passes with the new integration tests covering:

- configurable 8008 two-port mapping
- processor-visible mode/control/status access through the 8008 I/O path
- machine state save/load of the attached USART
- preservation of existing non-serial 8008 configurations
