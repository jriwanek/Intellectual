# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8273(Device):
    """Logical Intel 8273 HDLC/SDLC protocol controller.

    The model preserves the CPU-visible command/parameter/result interface and
    frame-level behavior.  It deliberately does not model the electrical
    NRZI/DPLL/bit-stuffing path or modem clock waveforms.
    """

    name = "intel-8273"

    COMMAND = 0
    PARAMETER = 1
    RESET = 2
    DATA = 3

    STATUS_TX_RESULT_AVAILABLE = 0x01
    STATUS_RX_RESULT_AVAILABLE = 0x02
    STATUS_RX_INTERRUPT = 0x04
    STATUS_TX_INTERRUPT = 0x08
    STATUS_COMMAND_RESULT_FULL = 0x10
    STATUS_COMMAND_PARAMETER_FULL = 0x20
    STATUS_COMMAND_BUFFER_FULL = 0x40
    STATUS_COMMAND_BUSY = 0x80

    SET_ONE_BIT_DELAY = 0xA4
    RESET_ONE_BIT_DELAY = 0x64
    SET_DATA_TRANSFER_MODE = 0x97
    RESET_DATA_TRANSFER_MODE = 0x57
    SET_OPERATING_MODE = 0x91
    RESET_OPERATING_MODE = 0x51
    SET_SERIAL_IO_MODE = 0xA0
    RESET_SERIAL_IO_MODE = 0x60
    GENERAL_RECEIVE = 0xC0
    SELECTIVE_RECEIVE = 0xC1
    SELECTIVE_LOOP_RECEIVE = 0xC2
    RECEIVE_DISABLE = 0xC5
    TRANSMIT_FRAME = 0xC8
    TRANSMIT_TRANSPARENT = 0xC9
    LOOP_TRANSMIT = 0xCA
    ABORT_TRANSMIT_FRAME = 0xCC
    ABORT_TRANSMIT_TRANSPARENT = 0xCD
    ABORT_LOOP_TRANSMIT = 0xCE
    READ_PORT_A = 0x22
    READ_PORT_B = 0x23
    SET_PORT_B_BITS = 0xA3
    RESET_PORT_B_BITS = 0x63

    TX_EARLY_INTERRUPT = 0x0C
    TX_FRAME_COMPLETE = 0x0D
    TX_DMA_UNDERRUN = 0x0E
    TX_CTS_ERROR = 0x0F
    TX_ABORT_COMPLETE = 0x10

    RX_A1_MATCH = 0x00
    RX_A2_MATCH = 0x01
    RX_CRC_ERROR = 0x03
    RX_ABORT = 0x04
    RX_IDLE = 0x05
    RX_EOP = 0x06
    RX_SHORT_FRAME = 0x07
    RX_DMA_OVERRUN = 0x08
    RX_BUFFER_OVERFLOW = 0x09
    RX_CARRIER_FAILURE = 0x0A
    RX_INTERRUPT_OVERRUN = 0x0B

    def __init__(self) -> None:
        self.command = 0
        self.parameters: list[int] = []
        self.expected_parameters = 0
        self.command_busy = False
        self.result = 0
        self.result_full = False
        self.tx_interrupt = False
        self.rx_interrupt = False
        self.tx_result = 0
        self.rx_result = 0
        self.tx_result_available = False
        self.rx_result_available = False
        self.tx_result_queue: deque[int] = deque()
        self.rx_result_queue: deque[int] = deque()
        self.tx_buffer = bytearray()
        self.rx_buffer = bytearray()
        self.rx_frames: deque[bytes] = deque()
        self.transfer_index = 0
        self.transfer_direction: str | None = None
        self._tx_length = 0
        self._rx_length = 0
        self.receive_enabled = False
        self.operating_mode = 0
        self.serial_io_mode = 0
        self.data_transfer_mode = 0
        self.one_bit_delay = 0
        self.port_a = 0
        self.port_b = 0
        self.address_1 = 0
        self.address_2 = 0
        self._interrupt_observers: list[Callable[[], None]] = []

    @property
    def status(self) -> int:
        value = 0
        if self.tx_result_available:
            value |= self.STATUS_TX_RESULT_AVAILABLE
        if self.rx_result_available:
            value |= self.STATUS_RX_RESULT_AVAILABLE
        if self.rx_interrupt:
            value |= self.STATUS_RX_INTERRUPT
        if self.tx_interrupt:
            value |= self.STATUS_TX_INTERRUPT
        if self.result_full:
            value |= self.STATUS_COMMAND_RESULT_FULL
        if self.parameters:
            value |= self.STATUS_COMMAND_PARAMETER_FULL
        if self.command:
            value |= self.STATUS_COMMAND_BUFFER_FULL
        if self.command_busy:
            value |= self.STATUS_COMMAND_BUSY
        return value

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def _raise_interrupt(self) -> None:
        for observer in tuple(self._interrupt_observers):
            observer()

    def _complete_command(self, result: int = 0) -> None:
        self.result = result & 0xFF
        self.result_full = True
        self.command = 0
        self.parameters.clear()
        self.expected_parameters = 0
        self.command_busy = False

    def _complete_tx(self, code: int = TX_FRAME_COMPLETE) -> None:
        self.tx_result = code & 0xFF
        self.tx_result_available = True
        self.tx_result_queue.append(self.tx_result)
        self.tx_interrupt = True
        self.transfer_direction = None
        self.transfer_index = 0
        self._raise_interrupt()

    def _complete_rx(
        self, code: int = RX_A1_MATCH, *, address: int | None = None, control: int | None = None
    ) -> None:
        self.rx_result = code & 0xFF
        self.rx_result_available = True
        self.rx_result_queue.append(self.rx_result)
        self.rx_interrupt = True
        self.transfer_direction = "rx" if self.rx_buffer else None
        self.transfer_index = 0
        self._raise_interrupt()

    def write_command(self, value: int) -> None:
        value &= 0xFF
        if self.command_busy:
            self._complete_command(0xFF)
            return
        self.command = value
        self.parameters.clear()
        self.command_busy = True
        self.expected_parameters = {
            self.SET_ONE_BIT_DELAY: 1,
            self.RESET_ONE_BIT_DELAY: 1,
            self.SET_DATA_TRANSFER_MODE: 1,
            self.RESET_DATA_TRANSFER_MODE: 1,
            self.SET_OPERATING_MODE: 1,
            self.RESET_OPERATING_MODE: 1,
            self.SET_SERIAL_IO_MODE: 1,
            self.RESET_SERIAL_IO_MODE: 1,
            self.GENERAL_RECEIVE: 2,
            self.SELECTIVE_RECEIVE: 4,
            self.SELECTIVE_LOOP_RECEIVE: 4,
            self.TRANSMIT_FRAME: 4,
            self.TRANSMIT_TRANSPARENT: 2,
            self.LOOP_TRANSMIT: 4,
            self.SET_PORT_B_BITS: 1,
            self.RESET_PORT_B_BITS: 1,
        }.get(value, 0)
        if self.expected_parameters == 0:
            self._execute_command()

    def write_parameter(self, value: int) -> None:
        if not self.command_busy:
            return
        self.parameters.append(value & 0xFF)
        if len(self.parameters) >= self.expected_parameters:
            self._execute_command()

    def _execute_command(self) -> None:
        cmd = self.command
        if cmd == self.SET_ONE_BIT_DELAY:
            self.one_bit_delay |= self.parameters[0]
        elif cmd == self.RESET_ONE_BIT_DELAY:
            self.one_bit_delay &= ~self.parameters[0] & 0xFF
        elif cmd == self.SET_DATA_TRANSFER_MODE:
            self.data_transfer_mode |= self.parameters[0]
        elif cmd == self.RESET_DATA_TRANSFER_MODE:
            self.data_transfer_mode &= ~self.parameters[0] & 0xFF
        elif cmd == self.SET_OPERATING_MODE:
            self.operating_mode |= self.parameters[0]
        elif cmd == self.RESET_OPERATING_MODE:
            self.operating_mode &= ~self.parameters[0] & 0xFF
        elif cmd == self.SET_SERIAL_IO_MODE:
            self.serial_io_mode |= self.parameters[0]
        elif cmd == self.RESET_SERIAL_IO_MODE:
            self.serial_io_mode &= ~self.parameters[0] & 0xFF
        elif cmd == self.GENERAL_RECEIVE:
            self._start_receive(self.parameters[0] | (self.parameters[1] << 8), None, None)
            return
        elif cmd in (self.SELECTIVE_RECEIVE, self.SELECTIVE_LOOP_RECEIVE):
            self.address_1, self.address_2 = self.parameters[2], self.parameters[3]
            self._start_receive(
                self.parameters[0] | (self.parameters[1] << 8), self.address_1, self.address_2
            )
            return
        elif cmd == self.RECEIVE_DISABLE:
            self.receive_enabled = False
        elif cmd in (self.TRANSMIT_FRAME, self.TRANSMIT_TRANSPARENT, self.LOOP_TRANSMIT):
            self._start_transmit(self.parameters[0] | (self.parameters[1] << 8), cmd)
            return
        elif cmd in (
            self.ABORT_TRANSMIT_FRAME,
            self.ABORT_TRANSMIT_TRANSPARENT,
            self.ABORT_LOOP_TRANSMIT,
        ):
            self.tx_buffer.clear()
            self._complete_tx(self.TX_ABORT_COMPLETE)
        elif cmd == self.READ_PORT_A:
            self._complete_command(self.port_a)
        elif cmd == self.READ_PORT_B:
            self._complete_command(self.port_b)
        elif cmd == self.SET_PORT_B_BITS:
            self.port_b |= self.parameters[0]
        elif cmd == self.RESET_PORT_B_BITS:
            self.port_b &= ~self.parameters[0] & 0xFF
        else:
            self._complete_command(0xFF)
            return
        self._complete_command(0)

    def _start_transmit(self, length: int, command: int) -> None:
        self.tx_buffer = bytearray()
        self.transfer_index = 0
        self.transfer_direction = "tx"
        self._tx_length = max(0, length)
        if self._tx_length == 0:
            self._complete_tx()
        self._complete_command(0)

    def _start_receive(self, length: int, address_1: int | None, address_2: int | None) -> None:
        self.receive_enabled = True
        self.transfer_index = 0
        self.transfer_direction = "rx"
        self._rx_length = max(0, length)
        if self.rx_frames:
            self._load_next_rx_frame(address_1, address_2)
        self._complete_command(0)

    def _load_next_rx_frame(
        self, address_1: int | None = None, address_2: int | None = None
    ) -> None:
        if not self.rx_frames or not self.receive_enabled:
            return
        frame = self.rx_frames.popleft()
        if address_1 is not None and frame and frame[0] not in (address_1, address_2):
            return
        self.rx_buffer = bytearray(frame[: self._rx_length])
        self.transfer_index = 0
        self._complete_rx(
            self.RX_A1_MATCH if address_1 is not None else self.RX_A1_MATCH,
            address=frame[0] if frame else None,
            control=frame[1] if len(frame) > 1 else None,
        )

    def receive_frame(self, frame: bytes) -> None:
        """Inject one already-decoded HDLC/SDLC frame from an external link."""
        self.rx_frames.append(bytes(frame))
        if self.receive_enabled and not self.rx_buffer:
            self._load_next_rx_frame(self.address_1 or None, self.address_2 or None)

    def write_data(self, value: int) -> None:
        if self.transfer_direction != "tx":
            return
        self.tx_buffer.append(value & 0xFF)
        if len(self.tx_buffer) >= self._tx_length:
            self._complete_tx()

    def read_data(self) -> int:
        if self.transfer_direction != "rx" or self.transfer_index >= len(self.rx_buffer):
            return 0xFF
        value = self.rx_buffer[self.transfer_index]
        self.transfer_index += 1
        if self.transfer_index >= len(self.rx_buffer):
            self.transfer_direction = None
            self.rx_buffer.clear()
            self.transfer_index = 0
        return value

    def read_result(self) -> int:
        value = self.result
        self.result_full = False
        return value

    def read_tx_result(self) -> int:
        value = self.tx_result_queue.popleft() if self.tx_result_queue else self.tx_result
        self.tx_result_available = bool(self.tx_result_queue)
        self.tx_interrupt = False
        return value

    def read_rx_result(self) -> int:
        value = self.rx_result_queue.popleft() if self.rx_result_queue else self.rx_result
        self.rx_result_available = bool(self.rx_result_queue)
        self.rx_interrupt = False
        return value

    def reset(self) -> None:
        self.__init__()

    def read(self, offset: int) -> int:
        if offset == self.COMMAND:
            return self.status
        if offset == self.PARAMETER:
            return self.read_result()
        if offset == self.RESET:
            return self.tx_result
        if offset == self.DATA:
            return self.read_data()
        return 0xFF

    def write(self, offset: int, value: int) -> None:
        if offset == self.COMMAND:
            self.write_command(value)
        elif offset == self.PARAMETER:
            self.write_parameter(value)
        elif offset == self.RESET:
            self.reset()
        elif offset == self.DATA:
            self.write_data(value)

    def peek(self, offset: int = 0) -> int:
        if offset == self.COMMAND:
            return self.status
        if offset == self.PARAMETER:
            return self.result
        if offset == self.RESET:
            return self.tx_result
        if offset == self.DATA:
            if self.transfer_direction == "rx" and self.transfer_index < len(self.rx_buffer):
                return self.rx_buffer[self.transfer_index]
            return 0xFF
        return 0xFF

    def save_state(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "parameters": list(self.parameters),
            "expected_parameters": self.expected_parameters,
            "command_busy": self.command_busy,
            "result": self.result,
            "result_full": self.result_full,
            "tx_interrupt": self.tx_interrupt,
            "rx_interrupt": self.rx_interrupt,
            "tx_result": self.tx_result,
            "rx_result": self.rx_result,
            "tx_result_available": self.tx_result_available,
            "rx_result_available": self.rx_result_available,
            "tx_result_queue": list(self.tx_result_queue),
            "rx_result_queue": list(self.rx_result_queue),
            "tx_buffer": bytes(self.tx_buffer),
            "rx_buffer": bytes(self.rx_buffer),
            "rx_frames": [bytes(frame) for frame in self.rx_frames],
            "transfer_index": self.transfer_index,
            "transfer_direction": self.transfer_direction,
            "receive_enabled": self.receive_enabled,
            "operating_mode": self.operating_mode,
            "serial_io_mode": self.serial_io_mode,
            "data_transfer_mode": self.data_transfer_mode,
            "one_bit_delay": self.one_bit_delay,
            "port_a": self.port_a,
            "port_b": self.port_b,
            "address_1": self.address_1,
            "address_2": self.address_2,
            "_tx_length": getattr(self, "_tx_length", 0),
            "_rx_length": getattr(self, "_rx_length", 0),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.__init__()
        for key, value in state.items():
            if key in {"tx_result_queue", "rx_result_queue", "rx_frames"}:
                continue
            if hasattr(self, key):
                setattr(self, key, value)
        self.tx_buffer = bytearray(state.get("tx_buffer", b""))
        self.rx_buffer = bytearray(state.get("rx_buffer", b""))
        self.parameters = [int(value) & 0xFF for value in state.get("parameters", [])]
        self.tx_result_queue = deque(
            int(value) & 0xFF for value in state.get("tx_result_queue", [])
        )
        self.rx_result_queue = deque(
            int(value) & 0xFF for value in state.get("rx_result_queue", [])
        )
        self.rx_frames = deque(bytes(frame) for frame in state.get("rx_frames", []))
        self.transfer_index = int(state.get("transfer_index", 0))


class Intel8273IOAdapter:
    """Four-port CPU adapter plus the two interrupt-result/status ports."""

    def __init__(self, device: Intel8273, base_port: int) -> None:
        self.device = device
        self.base_port = base_port

    def read(self, port: int) -> int:
        offset = port - self.base_port
        if offset == 0:
            return self.device.status
        if offset == 1:
            return self.device.read_result()
        if offset == 2:
            return self.device.read_tx_result()
        if offset == 3:
            return self.device.read_rx_result()
        if offset == 4:
            return self.device.read_data()
        return 0xFF

    def write(self, port: int, value: int) -> None:
        offset = port - self.base_port
        if offset == 0:
            self.device.write_command(value)
        elif offset == 1:
            self.device.write_parameter(value)
        elif offset == 2:
            self.device.reset()
        elif offset == 4:
            self.device.write_data(value)

    def peek(self, port: int) -> int:
        offset = port - self.base_port
        if offset == 0:
            return self.device.status
        if offset == 1:
            return self.device.result
        if offset == 2:
            return self.device.tx_result
        if offset == 3:
            return self.device.rx_result
        if offset == 4:
            return self.device.peek(Intel8273.DATA)
        return 0xFF
