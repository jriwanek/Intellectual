# Serial endpoints

Phase 7-4 completes the transport side of the serial architecture without
coupling the 8251 USART to a particular host interface.

## Endpoints

- `VirtualSerialEndpoint` — deterministic in-process connection.
- `SerialLogEndpoint` — deterministic transmit capture.
- `HostSerialEndpoint` — optional `pyserial` transport; dependency is loaded
  only when the endpoint is opened.
- `TCPSerialEndpoint` — non-blocking TCP client/server transport using the
  standard Python socket library.

All endpoints use the same byte-oriented `SerialEndpoint` contract and can be
attached to an 8251. Transport polling occurs from `Device.tick()`, so host
I/O does not execute inside CPU instruction handlers.

## Historical fit

The Intellec Series II used 8251 USARTs with an 8253 timer for serial clocks.
The hardware manual documents channel 0 at 110 baud and channel 1 at 2400 baud,
using 16X USART clocking. The emulator therefore keeps physical transport
selection separate from USART programming and clock generation.

## Determinism

Virtual and logging endpoints remain deterministic and are suitable for replay.
Host and TCP endpoints are explicitly external/non-deterministic inputs; their
received bytes enter the machine only at device tick boundaries and can be
captured by the existing replay layer.
