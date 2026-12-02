# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from .device import Device


class Intel8274Channel:
    """Functional byte-level model of one Intel 8274 MPSC channel."""

    RR0 = 0
    RR1 = 1
    RR2 = 2
    WR0 = 0
    WR1 = 1
    WR2 = 2
    WR3 = 3
    WR4 = 4
    WR5 = 5
    WR6 = 6
    WR7 = 7

    RR0_RX_AVAILABLE = 0x01
    RR0_INTERRUPT_PENDING = 0x02
    RR0_TX_EMPTY = 0x04
    RR0_DCD = 0x08
    RR0_SYNC_HUNT = 0x10
    RR0_CTS = 0x20
    RR0_TX_UNDERRUN = 0x40
    RR0_BREAK_ABORT = 0x80

    RR1_ALL_SENT = 0x01
    RR1_RESIDUE = 0x0E
    RR1_PARITY = 0x10
    RR1_RX_OVERRUN = 0x20
    RR1_CRC_FRAME = 0x40
    RR1_END_OF_FRAME = 0x80

    WR1_EXT_INT_ENABLE = 0x01
    WR1_TX_INT_ENABLE = 0x02
    WR1_STATUS_AFFECTS_VECTOR = 0x04
    WR1_RX_INT_MASK = 0x18
    WR1_WAIT_RX = 0x20
    WR1_WAIT_TX = 0x40
    WR1_WAIT_DMA = 0x80

    WR3_RX_BITS = 0xC0
    WR3_AUTO_ENABLE = 0x20
    WR3_ENTER_HUNT = 0x10
    WR3_RX_CRC = 0x08
    WR3_SYNC_LOAD_INHIBIT = 0x04
    WR3_RX_ENABLE = 0x01

    WR4_CLOCK = 0xC0
    WR4_SYNC_LENGTH = 0x30
    WR4_STOP = 0x0C
    WR4_PARITY_EVEN = 0x02
    WR4_PARITY_ENABLE = 0x01

    WR5_DTR = 0x80
    WR5_TX_BITS = 0x60
    WR5_SEND_BREAK = 0x10
    WR5_TX_ENABLE = 0x08
    WR5_CRC16 = 0x04
    WR5_RTS = 0x02
    WR5_TX_CRC = 0x01

    def __init__(self, *, clock_hz: int = 1_000_000) -> None:
        self.clock_hz = int(clock_hz)
        if self.clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.wr = [0] * 8
        self.rx = deque()
        self.tx = deque()
        self.tx_shift: int | None = None
        self.tx_cycles = 0
        self.status1 = 0
        self.sync1 = 0
        self.sync2 = 0
        self.dcd = False
        self.cts = True
        self.rts = False
        self.dtr = False
        self.send_break = False
        self.sync_hunt = False
        self.end_of_frame = False
        self._command_register = 0
        self._tx_observers: list[Callable[[int], None]] = []
        self._rx_observers: list[Callable[[int], None]] = []

    @property
    def async_mode(self) -> bool:
        return (self.wr[4] & 0x30) == 0x00

    @property
    def character_bits(self) -> int:
        rx = (self.wr[3] >> 6) & 3
        tx = (self.wr[5] >> 5) & 3
        return {0: 5, 1: 7, 2: 6, 3: 8}.get(tx if tx == 3 else rx, 8)

    @property
    def baud_factor(self) -> int:
        return {0: 1, 1: 16, 2: 32, 3: 64}[(self.wr[4] >> 6) & 3]

    @property
    def baud_rate(self) -> float:
        return self.clock_hz / self.baud_factor

    @property
    def parity_enabled(self) -> bool:
        return bool(self.wr[4] & self.WR4_PARITY_ENABLE)

    @property
    def even_parity(self) -> bool:
        return bool(self.wr[4] & self.WR4_PARITY_EVEN)

    @property
    def stop_bits(self) -> float:
        return {1: 1.0, 2: 1.5, 3: 2.0}.get((self.wr[4] >> 2) & 3, 1.0)

    @property
    def character_time_cycles(self) -> int:
        if not self.async_mode or not self.baud_rate:
            return 1
        bits = 1 + self.character_bits + int(self.parity_enabled) + self.stop_bits
        return max(1, round(self.clock_hz * bits / self.baud_rate))

    @property
    def tx_empty(self) -> bool:
        return self.tx_shift is None and not self.tx

    @property
    def rx_available(self) -> bool:
        return bool(self.rx)

    def add_tx_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._tx_observers:
            self._tx_observers.append(observer)

    def add_rx_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._rx_observers:
            self._rx_observers.append(observer)

    def reset(self) -> None:
        self.wr = [0] * 8
        self.rx.clear()
        self.tx.clear()
        self.tx_shift = None
        self.tx_cycles = 0
        self.status1 = 0
        self.sync1 = 0
        self.sync2 = 0
        self.dcd = False
        self.cts = True
        self.rts = False
        self.dtr = False
        self.send_break = False
        self.sync_hunt = False
        self.end_of_frame = False
        self._command_register = 0

    def write_register(self, register: int, value: int) -> None:
        register &= 7
        value &= 0xFF
        if register == self.WR0:
            self._command_register = value
            command = value & 0x38
            if command == 0x28:
                self.status1 &= ~(self.RR1_PARITY | self.RR1_RX_OVERRUN | self.RR1_CRC_FRAME)
            elif command == 0x18:
                self.status1 &= ~self.RR1_END_OF_FRAME
            elif command == 0x10:
                self.rx.clear()
            return
        self.wr[register] = value
        if register == self.WR5:
            self.dtr = bool(value & self.WR5_DTR)
            self.rts = bool(value & self.WR5_RTS)
            self.send_break = bool(value & self.WR5_SEND_BREAK)
            self._start_tx()
        elif register == self.WR3:
            self.sync_hunt = bool(value & self.WR3_ENTER_HUNT)
        elif register == self.WR6:
            self.sync1 = value
        elif register == self.WR7:
            self.sync2 = value

    def read_register(self, register: int) -> int:
        register &= 7
        if register == self.RR0:
            value = self.RR0_TX_EMPTY if self.tx_empty else 0
            if self.rx_available:
                value |= self.RR0_RX_AVAILABLE
            if self.dcd:
                value |= self.RR0_DCD
            if self.cts:
                value |= self.RR0_CTS
            if self.sync_hunt:
                value |= self.RR0_SYNC_HUNT
            return value
        if register == self.RR1:
            value = self.status1
            if self.tx_empty:
                value |= self.RR1_ALL_SENT
            if self.end_of_frame:
                value |= self.RR1_END_OF_FRAME
            return value
        if register == self.RR2:
            return 0
        return self.wr[register]

    def peek_register(self, register: int) -> int:
        return self.read_register(register)

    def write_data(self, value: int) -> None:
        if len(self.tx) >= 1:
            raise BufferError("8274 transmit buffer is full")
        self.tx.append(value & ((1 << self.character_bits) - 1))
        self._start_tx()

    def read_data(self) -> int:
        if not self.rx:
            return 0
        value = self.rx.popleft()
        if not self.rx:
            self.status1 &= ~self.RR1_RX_OVERRUN
        return value

    def peek_data(self) -> int:
        return self.rx[0] if self.rx else 0

    def receive_byte(
        self,
        value: int,
        *,
        parity_error: bool = False,
        framing_error: bool = False,
        crc_error: bool = False,
    ) -> None:
        if not (self.wr[3] & self.WR3_RX_ENABLE):
            return
        mask = (1 << self.character_bits) - 1
        if self.rx:
            self.status1 |= self.RR1_RX_OVERRUN
        if parity_error:
            self.status1 |= self.RR1_PARITY
        if framing_error or crc_error:
            self.status1 |= self.RR1_CRC_FRAME
        self.rx.append(value & mask)
        for observer in tuple(self._rx_observers):
            observer(value & mask)

    def _start_tx(self) -> None:
        if self.tx_shift is None and self.tx and (self.wr[5] & self.WR5_TX_ENABLE) and self.cts:
            self.tx_shift = self.tx.popleft()
            self.tx_cycles = self.character_time_cycles

    def tick(self, cycles: int) -> None:
        remaining = int(cycles)
        if remaining < 0:
            raise ValueError("cycles must not be negative")
        while remaining and self.tx_shift is not None:
            if remaining < self.tx_cycles:
                self.tx_cycles -= remaining
                return
            remaining -= self.tx_cycles
            value = self.tx_shift
            self.tx_shift = None
            self.tx_cycles = 0
            for observer in tuple(self._tx_observers):
                observer(value)
            self._start_tx()

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "wr": list(self.wr),
            "rx": list(self.rx),
            "tx": list(self.tx),
            "tx_shift": self.tx_shift,
            "tx_cycles": self.tx_cycles,
            "status1": self.status1,
            "sync1": self.sync1,
            "sync2": self.sync2,
            "dcd": self.dcd,
            "cts": self.cts,
            "rts": self.rts,
            "dtr": self.dtr,
            "send_break": self.send_break,
            "sync_hunt": self.sync_hunt,
            "end_of_frame": self.end_of_frame,
            "command_register": self._command_register,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state["clock_hz"])
        self.wr = [int(v) & 0xFF for v in state["wr"]]
        self.rx = deque(int(v) & 0xFF for v in state["rx"])
        self.tx = deque(int(v) & 0xFF for v in state["tx"])
        self.tx_shift = state["tx_shift"]
        self.tx_cycles = int(state["tx_cycles"])
        self.status1 = int(state["status1"])
        self.sync1 = int(state["sync1"])
        self.sync2 = int(state["sync2"])
        self.dcd = bool(state["dcd"])
        self.cts = bool(state["cts"])
        self.rts = bool(state["rts"])
        self.dtr = bool(state["dtr"])
        self.send_break = bool(state["send_break"])
        self.sync_hunt = bool(state["sync_hunt"])
        self.end_of_frame = bool(state["end_of_frame"])
        self._command_register = int(state["command_register"])


class Intel8274(Device):
    """Functional Intel 8274 two-channel multi-protocol serial controller.

    The model exposes the four CPU-visible addresses, the WR0-WR7/RR0-RR2
    programming interface, asynchronous byte transport, and logical
    monosync/bisync/SDLC state. Pin-level serial waveforms and exact DMA
    arbitration are deliberately outside this byte-level model.
    """

    name = "intel-8274"

    # Intel 8274A AC characteristics.  These are timing metadata rather than
    # fabricated CPU-cycle counts; the actual bus-cycle duration depends on
    # the processor and target interface.
    AC_TIMING_NS = {
        "clock_period_max": 4000,
        "clock_period_min": 250,
        "clock_low_min": 105,
        "clock_high_min": 105,
        "address_setup_to_rd_min": 0,
        "address_to_data_max": 200,
        "address_hold_after_rd_min": 0,
        "rd_to_data_max": 200,
        "rd_pulse_min": 250,
        "data_float_max": 120,
        "address_setup_to_wr_min": 0,
        "address_hold_after_wr_min": 0,
        "wr_pulse_min": 250,
        "data_setup_to_wr_min": 150,
        "data_hold_after_wr_min": 0,
        "ipi_setup_to_inta_min": 0,
        "ipi_hold_after_inta_max": 10,
        "inta_pulse_min": 250,
        "ipi_to_ipo_max": 100,
        "inta_to_data_max": 200,
        "rd_wr_to_drq_max": 150,
        "control_recovery_max": 300,
        "cs_address_to_rdy_max": 140,
        "data_clock_cycle_max": 4.5,
        "data_clock_low_min": 180,
        "data_clock_high_min": 180,
        "txc_to_txd_max": 300,
        "rxd_setup_to_rxc_min": 0,
        "rxd_hold_after_rxc_max": 140,
        "txc_to_int_cycles": (4, 6),
        "rxc_to_int_cycles": (7, 10),
        "modem_input_low_min": 200,
        "modem_input_high_min": 200,
        "external_int_from_modem_max": 500,
    }

    DATA_A = 0
    CONTROL_A = 1
    DATA_B = 2
    CONTROL_B = 3

    def __init__(self, *, clock_hz: int = 1_000_000) -> None:
        self.clock_hz = int(clock_hz)
        self.channels = [
            Intel8274Channel(clock_hz=self.clock_hz),
            Intel8274Channel(clock_hz=self.clock_hz),
        ]
        self._register_pointer = [0, 0]
        self.interrupt_vector = 0
        self.interrupt_pending = [False, False]
        self.in_service = [False, False]
        self._int_observers: list[Callable[[int], None]] = []

        for index, channel in enumerate(self.channels):
            channel.add_rx_observer(lambda _value, i=index: self._set_interrupt(i))
            channel.add_tx_observer(lambda _value, i=index: self._set_interrupt(i))

    def _set_interrupt(self, channel: int) -> None:
        self.interrupt_pending[channel] = True
        if channel == 0 or not self.interrupt_pending[0]:
            for observer in tuple(self._int_observers):
                observer(self.interrupt_vector)

    def add_interrupt_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._int_observers:
            self._int_observers.append(observer)

    @property
    def interrupt_pending_any(self) -> bool:
        return any(self.interrupt_pending)

    @property
    def timing_ns(self) -> dict[str, int | float | tuple[int, int]]:
        """Return the documented 8274 AC timing limits in nanoseconds.

        The values describe the device boundary and are intentionally not
        converted into a universal CPU-cycle count.
        """
        return dict(self.AC_TIMING_NS)

    def reset(self) -> None:
        for channel in self.channels:
            channel.reset()
        self._register_pointer = [0, 0]
        self.interrupt_vector = 0
        self.interrupt_pending = [False, False]
        self.in_service = [False, False]

    @property
    def dma_mode(self) -> tuple[str, str]:
        """Return the WR2-selected interrupt/DMA mode for channels A and B."""
        mode = self.channels[0].wr[2] & 0x07
        modes = {
            0b000: ("interrupt", "interrupt"),
            0b001: ("dma", "interrupt"),
            0b010: ("dma", "dma"),
            0b100: ("interrupt", "interrupt"),
            0b101: ("dma", "interrupt"),
            0b110: ("dma", "dma"),
        }
        return modes.get(mode, ("interrupt", "interrupt"))

    @property
    def rx_dma_request(self) -> tuple[bool, bool]:
        modes = self.dma_mode
        return (
            modes[0] == "dma" and self.channels[0].rx_available,
            modes[1] == "dma" and self.channels[1].rx_available,
        )

    @property
    def tx_dma_request(self) -> tuple[bool, bool]:
        modes = self.dma_mode
        return (
            modes[0] == "dma"
            and self.channels[0].tx_shift is None
            and not self.channels[0].tx
            and bool(self.channels[0].wr[5] & self.channels[0].WR5_TX_ENABLE)
            and self.channels[0].cts,
            modes[1] == "dma"
            and self.channels[1].tx_shift is None
            and not self.channels[1].tx
            and bool(self.channels[1].wr[5] & self.channels[1].WR5_TX_ENABLE)
            and self.channels[1].cts,
        )

    def interrupt_acknowledge(
        self, *, ipi: bool = False, cpu_mode: int = 85, acknowledge: int = 1
    ) -> int | None:
        """Model the documented vectored interrupt-acknowledge sequence."""
        if not self.interrupt_pending_any or not ipi:
            return None
        if cpu_mode == 86:
            if acknowledge == 1:
                return None
            if acknowledge != 2:
                raise ValueError("8086 mode uses two acknowledge cycles")
            self.in_service = list(self.interrupt_pending)
            return self.interrupt_vector & 0xFF
        if cpu_mode != 85 or acknowledge not in (1, 2, 3):
            raise ValueError("cpu_mode must be 85 or 86 and acknowledge must be valid")
        if acknowledge == 1:
            return 0xDD
        if acknowledge == 2:
            return self.interrupt_vector & 0xFF
        self.in_service = list(self.interrupt_pending)
        self.interrupt_pending = [False, False]
        return 0

    def end_of_interrupt(self) -> None:
        self.in_service = [False, False]

    def _channel_for_data(self, register: int) -> int:
        return 0 if (register & 2) == 0 else 1

    def read(self, register: int) -> int:
        register &= 3
        channel = self._channel_for_data(register)
        if register & 1:
            selected = self._register_pointer[channel]
            value = self.channels[channel].read_register(selected)
            if selected == 0 and (value & Intel8274Channel.RR0_INTERRUPT_PENDING):
                self.interrupt_pending[channel] = False
            return value
        return self.channels[channel].read_data()

    def peek(self, register: int = 0) -> int:
        register &= 3
        channel = self._channel_for_data(register)
        if register & 1:
            return self.channels[channel].peek_register(self._register_pointer[channel])
        return self.channels[channel].peek_data()

    def write(self, register: int, value: int) -> None:
        register &= 3
        value &= 0xFF
        channel = self._channel_for_data(register)
        if not (register & 1):
            self.channels[channel].write_data(value)
            return
        if self._register_pointer[channel] != 0:
            selected = self._register_pointer[channel]
            self._register_pointer[channel] = 0
            if selected == 2 and channel == 0:
                self.interrupt_vector = value
            self.channels[channel].write_register(selected, value)
            return
        selected = value & 7
        self._register_pointer[channel] = selected
        if selected == 0:
            self.channels[channel].write_register(0, value)

    def write_command(self, channel: int, register: int, value: int) -> None:
        channel &= 1
        register &= 7
        value &= 0xFF
        self._register_pointer[channel] = register
        if register == 2 and channel == 0:
            self.interrupt_vector = value
        self.channels[channel].write_register(register, value)

    def receive_byte(self, channel: int, value: int, **kwargs: Any) -> None:
        self.channels[channel & 1].receive_byte(value, **kwargs)

    def tick(self, cycles: int) -> None:
        for channel in self.channels:
            channel.tick(cycles)

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "channels": [channel.save_state() for channel in self.channels],
            "register_pointer": list(self._register_pointer),
            "interrupt_vector": self.interrupt_vector,
            "interrupt_pending": list(self.interrupt_pending),
            "in_service": list(self.in_service),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state["clock_hz"])
        for channel, saved in zip(self.channels, state["channels"]):
            channel.load_state(saved)
        self._register_pointer = [int(v) & 7 for v in state["register_pointer"]]
        self.interrupt_vector = int(state["interrupt_vector"]) & 0xFF
        self.interrupt_pending = [bool(v) for v in state["interrupt_pending"]]
        self.in_service = [bool(v) for v in state.get("in_service", (False, False))]


class Intel8274IOAdapter:
    def __init__(self, device: Intel8274, *, base_port: int = 0) -> None:
        if base_port < 0:
            raise ValueError("base_port must not be negative")
        self.device = device
        self.base_port = int(base_port)

    def read(self, port: int) -> int:
        return self.device.read(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.device.write(port - self.base_port, value)

    def peek(self, port: int) -> int:
        return self.device.peek(port - self.base_port)

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "device": self.device.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        self.base_port = int(state["base_port"])
        self.device.load_state(state["device"])
