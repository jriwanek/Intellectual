# Peripheral Documentation

## ASR-33-style serial console

`ASR33SerialConsole` models a historical 110-baud teletype-style endpoint.
The default 8008-oriented mapping is input port 0, output port 2, reader
control output port 3, with port 1 retained as a compatibility status port.

The console supports uppercase conversion, CR/CRLF/raw input modes, output
newline modes, and observers for attached devices.

4004/4040 use `MCS4SerialAdapter`, which converts byte-oriented console traffic
to the separate 4-bit MCS-4 ROM/I/O transfers.

## Paper tape

`PaperTapeReaderPunch` models the ASR-33 reader/punch transport at roughly
10 characters per second. It supports load, start, stop, rewind, free, punch
enable, punch clearing, and raw tape saving.

`.tap` is a raw byte-oriented image format: each file byte represents one tape
character/frame. Text import/export is separate from raw storage.

## Cassette

`CassetteDrive` is an external logical peripheral connected to the serial
console. The default profile is KCS-300: 300 baud, 1200/2400 Hz signaling,
8 data bits, and 2 stop bits.

`.cass` stores profile metadata and raw logical data. WAV import/export provides
a deterministic mono 16-bit PCM representation of the configured profile.
The audio model is intentionally not an analog-perfect recorder: wow/flutter,
noise, and automatic adaptive decoding are outside the current scope.

## Intel 8251/8251A USART

`Intel8251A` provides the processor-visible asynchronous USART interface. It
uses separate data and control/status registers, implements the documented
mode and command words, models transmitter/receiver readiness and error flags,
and can attach to any byte-oriented `SerialEndpoint`. Synchronous mode is
reserved for a later phase because it requires a separate synchronization
state machine.
## Generic Teletype family

The terminal implementation is no longer ASR-33-specific. `TeletypeTerminal`
provides the shared software-visible endpoint, while `TeletypeProfile` contains
model-specific characteristics. Built-in ASR profiles currently cover
ASR-32, ASR-33, ASR-35, ASR-37, ASR-38, ASR-42, and ASR-43.

The Model 32 and Model 42 profiles use a stateful five-level ITA2/Baudot
codec; the ASCII-family profiles use seven-bit ASCII with an optional eighth
parity level represented at the terminal boundary. Paper-tape transport uses
the selected model's character rate and can therefore operate against either
ASCII or Baudot tape frames without GUI involvement.

The GUI's Serial Console selects the model and supported baud rate, but the
same `TeletypeTerminal`, profiles, codec, and paper-tape device are available
to headless machine configurations, tests, replay, and other front ends.

### Baud-rate profiles

The selectable rates are model-specific; fractional rates are retained without
integer truncation. The terminal's displayed character interval uses the
11-unit ASCII or 7.5-unit Baudot frame, rather than counting only data bits.
The current profiles are:

| Profile | Selectable baud rates | Default | Notes |
| --- | --- | ---: | --- |
| ASR-32 | 45, 49.5, 75 | 75 | Five-level Baudot. |
| ASR-33 | 66, 74, 82.5, 110 | 110 | Lower rates are documented for special assemblies; ordinary computer-console use is 110. |
| ASR-35 | 66, 74, 82.5, 110 | 110 | Lower rates are documented for special assemblies; ordinary computer-console use is 110. |
| ASR-37 | 110, 150 | 150 | 150 baud standard; 110 baud is the optional 100-wpm configuration. |
| ASR-38 | 110 | 110 | Standard 10-character/s configuration. |
| ASR-42 | 45, 50, 56, 75, 100, 200, 225 | 50 | Five-level Baudot; default from the installer option table. |
| ASR-43 | 110, 300 | 110 | Basic unbuffered model. |
| Model 43 BSR | 110, 200, 300, 600, 1200, 1800, 2400 | 110 | Buffered model; paper-tape reader/punch is not fitted. |

The basic Model 43 ASR and buffered Model 43 BSR profiles are intentionally
distinct: the basic ASR is not offered buffered-only rates. The buffered 43 profile
represents the BSR family and does not expose ASR paper-tape controls.

Historical references used for these option sets:

- [Canadian Department of Communications, Teletypewriter Service (1976)](https://publications.gc.ca/collections/collection_2024/isde-ised/co22/Co22-604-1976-eng.pdf) — Models 32, 33, and special-assembly 33/35 line speeds.
- [Teletype Model 37 operating manual](https://www.navy-radio.com/manuals/tty/m37/574-301-100-iss1-7106.pdf) — 150-wpm standard and optional 100-wpm configuration.
- [Teletype Model 38 data-terminal catalog](https://www.navy-radio.com/manuals/tty/sales/38-cat-term-7304.pdf) — 110 baud / 10 characters per second.
- [Teletype Model 42 installer option table](https://www.navy-radio.com/manuals/tty/516M-iss1-8203.pdf) — selectable speeds 45, 50, 56, 75, 100, 200, and 225 baud.
- [Datapro C25-830-101, Models 42 and 43](https://www.bitsavers.org/pdf/datapro/alphanumeric_terminals/Datapro_C25_Teletype.pdf) — Model 42 and Model 43 basic/buffered transmission specifications.
