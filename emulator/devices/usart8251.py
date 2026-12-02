# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import deque
from typing import Any, Callable

from emulator.devices.device import Device


class Intel8251A(Device):
    """Intel 8251/8251A-compatible byte-level USART model.

    This models the processor-visible programming interface and deterministic
    asynchronous framing. External serial endpoints are byte-oriented; the
    clock/timing input is represented by ``tick()`` and the configured baud
    rate. Synchronous mode is intentionally rejected until a sync detector is
    implemented rather than silently approximated.
    """

    DATA = 0
    STATUS_CONTROL = 1

    # Status register bits.
    TXRDY = 0x01
    RXRDY = 0x02
    TXEMPTY = 0x04
    PE = 0x08
    OE = 0x10
    FE = 0x20
    SYNDET = 0x40
    DSR = 0x80

    # Command register bits.
    CMD_TXEN = 0x01
    CMD_DTR = 0x02
    CMD_RXEN = 0x04
    CMD_SBRK = 0x08
    CMD_ER = 0x10
    CMD_RTS = 0x20
    CMD_IR = 0x40
    CMD_EH = 0x80

    def __init__(self, *, clock_hz: int = 1_000_000) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = int(clock_hz)
        self.mode = 0
        self.command = 0
        self.status_errors = 0
        self.rx = deque()
        self.tx = deque()
        self._tx_shift: int | None = None
        self._tx_cycles = 0
        self._rx_cycles = 0
        self._mode_written = False
        self._output_observers: list[Callable[[int], None]] = []
        self._input_observers: list[Callable[[int], None]] = []
        self.cts = True
        self.dsr = False
        self.rts = True
        self.dtr = True
        self.send_break = False
        self._rx_enabled = False
        self._tx_enabled = False
        self._endpoint = None
        self._external_clock = False
        self._machine_clock_hz: int | None = None
        self._tick_remainder = 0

    @property
    def asynchronous(self) -> bool:
        return (self.mode & 0x03) != 0

    @property
    def baud_factor(self) -> int:
        return {1: 1, 2: 16, 3: 64}.get(self.mode & 0x03, 0)

    @property
    def character_bits(self) -> int:
        return 5 + ((self.mode >> 2) & 0x03)

    @property
    def parity_enabled(self) -> bool:
        return bool(self.mode & 0x10)

    @property
    def even_parity(self) -> bool:
        return bool(self.mode & 0x20)

    @property
    def stop_bits(self) -> float:
        return {1: 1.0, 2: 1.5, 3: 2.0}.get((self.mode >> 6) & 0x03, 0.0)

    @property
    def baud_rate(self) -> float:
        factor = self.baud_factor
        return self.clock_hz / factor if factor else 0.0

    @property
    def character_time_cycles(self) -> int:
        if not self.baud_rate:
            return 0
        bits = 1 + self.character_bits + (1 if self.parity_enabled else 0) + self.stop_bits
        return max(1, round(self.clock_hz * bits / self.baud_rate))

    def add_output_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._output_observers:
            self._output_observers.append(observer)

    def remove_output_observer(self, observer: Callable[[int], None]) -> None:
        if observer in self._output_observers:
            self._output_observers.remove(observer)

    def add_input_observer(self, observer: Callable[[int], None]) -> None:
        if observer not in self._input_observers:
            self._input_observers.append(observer)

    def remove_input_observer(self, observer: Callable[[int], None]) -> None:
        if observer in self._input_observers:
            self._input_observers.remove(observer)

    def set_machine_clock_hz(self, clock_hz: int | None) -> None:
        if clock_hz is not None and int(clock_hz) <= 0:
            raise ValueError("clock_hz must be positive")
        self._machine_clock_hz = None if clock_hz is None else int(clock_hz)
        self._tick_remainder = 0

    def use_external_clock(self, enabled: bool = True) -> None:
        """Use explicit ``clock_edge()`` calls instead of machine-clock ticks."""
        self._external_clock = bool(enabled)

    def attach_endpoint(self, endpoint) -> None:
        """Attach a byte-oriented SerialEndpoint without requiring a concrete type."""
        if self._endpoint is endpoint:
            return
        if self._endpoint is not None:
            self._endpoint.remove_receive_observer(self._endpoint_receive)
        self._endpoint = endpoint
        endpoint.add_receive_observer(self._endpoint_receive)
        self.add_output_observer(endpoint.send)

    def detach_endpoint(self) -> None:
        if self._endpoint is None:
            return
        self._endpoint.remove_receive_observer(self._endpoint_receive)
        try:
            self.remove_output_observer(self._endpoint.send)
        except AttributeError:
            pass
        self._endpoint = None

    def _endpoint_receive(self, value: int) -> None:
        if self._rx_enabled:
            self.receive_byte(value)

    def reset(self) -> None:
        self.mode = 0
        self.command = 0
        self.status_errors = 0
        self.rx.clear()
        self.tx.clear()
        self._tx_shift = None
        self._tx_cycles = 0
        self._rx_cycles = 0
        self._mode_written = False
        self._rx_enabled = False
        self._tx_enabled = False
        self.cts = True
        self.dsr = False
        self.rts = True
        self.dtr = True
        self.send_break = False

    def read(self, register: int) -> int:
        register &= 1
        if register == self.DATA:
            if not self.rx:
                return 0
            value = self.rx.popleft()
            if not self.rx:
                self.status_errors &= ~(self.RXRDY)
            return value
        status = self._status()
        return status

    def peek(self, register: int) -> int:
        register &= 1
        if register == self.DATA:
            return self.rx[0] if self.rx else 0
        return self._status()

    def write(self, register: int, value: int) -> None:
        register &= 1
        value &= 0xFF
        if register == self.DATA:
            self._write_data(value)
            return
        self._write_control(value)

    def _write_control(self, value: int) -> None:
        if not self._mode_written:
            if (value & 0x03) == 0:
                raise ValueError("8251 synchronous mode is not implemented")
            if (value & 0xC0) == 0:
                raise ValueError("8251 asynchronous mode requires a stop-bit selection")
            self.mode = value
            self._mode_written = True
            self.command = 0
            self.status_errors = 0
            self._rx_enabled = False
            self._tx_enabled = False
            return

        if value & self.CMD_IR:
            self._mode_written = False
            self.mode = 0
            self.command = 0
            self.status_errors = 0
            self.rx.clear()
            self.tx.clear()
            self._tx_shift = None
            self._rx_enabled = False
            self._tx_enabled = False
            return

        if value & self.CMD_ER:
            self.status_errors &= ~(self.PE | self.OE | self.FE)
        self.command = value
        self._tx_enabled = bool(value & self.CMD_TXEN)
        self._rx_enabled = bool(value & self.CMD_RXEN)
        self.send_break = bool(value & self.CMD_SBRK)
        self.dtr = not bool(value & self.CMD_DTR)
        self.rts = not bool(value & self.CMD_RTS)

    def _write_data(self, value: int) -> None:
        if not self._mode_written:
            raise RuntimeError("8251 must be initialized with a mode word")
        if len(self.tx) >= 1:
            # The 8251 has a one-byte holding register in addition to the
            # transmit shift register. Software should obey TXRDY; retaining
            # the newest byte would hide an actual overrun.
            raise BufferError("8251 transmit holding register is full")
        self.tx.append(value & ((1 << self.character_bits) - 1))
        self._start_transmit_if_possible()

    def _start_transmit_if_possible(self) -> None:
        if self._tx_shift is not None or not self.tx or not self._tx_enabled or not self.cts:
            return
        self._tx_shift = self.tx.popleft()
        self._tx_cycles = self.character_time_cycles

    def receive_byte(
        self, value: int, *, parity_error: bool = False, framing_error: bool = False
    ) -> None:
        if not self._rx_enabled:
            return
        mask = (1 << self.character_bits) - 1
        value &= mask
        if self.rx:
            self.status_errors |= self.OE
        if parity_error:
            self.status_errors |= self.PE
        if framing_error:
            self.status_errors |= self.FE
        self.rx.append(value)
        for observer in tuple(self._input_observers):
            observer(value)

    def _status(self) -> int:
        status = self.status_errors
        if self._mode_written and self._tx_enabled and not self.tx:
            status |= self.TXRDY
        if self._tx_shift is None and not self.tx:
            status |= self.TXEMPTY
        if self.rx:
            status |= self.RXRDY
        if self.dsr:
            status |= self.DSR
        return status & 0xFF

    def clock_edge(self) -> None:
        """Advance the transmitter by one external USART clock edge."""
        if self._tx_shift is None:
            self._start_transmit_if_possible()
        if self._tx_shift is None:
            return
        self._tx_cycles -= 1
        if self._tx_cycles > 0:
            return
        value = self._tx_shift
        self._tx_shift = None
        self._tx_cycles = 0
        if not self.send_break:
            for observer in tuple(self._output_observers):
                observer(value)
        self._start_transmit_if_possible()

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        if self._external_clock:
            return
        if self._machine_clock_hz is not None and self.clock_hz != self._machine_clock_hz:
            scaled = cycles * self.clock_hz + self._tick_remainder
            cycles = scaled // self._machine_clock_hz
            self._tick_remainder = scaled % self._machine_clock_hz
        if self._tx_shift is None:
            self._start_transmit_if_possible()
        if self._tx_shift is not None and self._tx_cycles > 0:
            self._tx_cycles -= cycles
            if self._tx_cycles <= 0:
                value = self._tx_shift
                self._tx_shift = None
                self._tx_cycles = 0
                if not self.send_break:
                    for observer in tuple(self._output_observers):
                        observer(value)
                self._start_transmit_if_possible()

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "mode": self.mode,
            "command": self.command,
            "status_errors": self.status_errors,
            "rx": bytes(self.rx),
            "tx": bytes(self.tx),
            "tx_shift": self._tx_shift,
            "tx_cycles": self._tx_cycles,
            "mode_written": self._mode_written,
            "cts": self.cts,
            "dsr": self.dsr,
            "rts": self.rts,
            "dtr": self.dtr,
            "send_break": self.send_break,
            "rx_enabled": self._rx_enabled,
            "tx_enabled": self._tx_enabled,
            "external_clock": self._external_clock,
            "machine_clock_hz": self._machine_clock_hz,
            "tick_remainder": self._tick_remainder,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state.get("clock_hz", self.clock_hz))
        if self.clock_hz <= 0:
            raise ValueError("invalid 8251 clock frequency")
        self.mode = int(state.get("mode", 0)) & 0xFF
        self.command = int(state.get("command", 0)) & 0xFF
        self.status_errors = int(state.get("status_errors", 0)) & 0xFF
        self.rx.clear()
        self.rx.extend(bytes(state.get("rx", b"")))
        self.tx.clear()
        self.tx.extend(bytes(state.get("tx", b"")))
        self._tx_shift = state.get("tx_shift")
        if self._tx_shift is not None:
            self._tx_shift = int(self._tx_shift) & 0xFF
        self._tx_cycles = max(0, int(state.get("tx_cycles", 0)))
        self._mode_written = bool(state.get("mode_written", False))
        self.cts = bool(state.get("cts", True))
        self.dsr = bool(state.get("dsr", False))
        self.rts = bool(state.get("rts", True))
        self.dtr = bool(state.get("dtr", True))
        self.send_break = bool(state.get("send_break", False))
        self._rx_enabled = bool(state.get("rx_enabled", False))
        self._tx_enabled = bool(state.get("tx_enabled", False))
        saved_machine_clock = state.get("machine_clock_hz", self._machine_clock_hz)
        self._machine_clock_hz = None if saved_machine_clock is None else int(saved_machine_clock)
        self._tick_remainder = int(state.get("tick_remainder", 0))
        self._external_clock = bool(state.get("external_clock", False))
