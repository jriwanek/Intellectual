# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class Intel8253(Device):
    """Intel 8253-compatible programmable interval timer.

    The model implements the counter programming needed for historical baud
    generation, including binary 16-bit counts and Mode 3 square-wave output.
    Modes 0 and 2 are also implemented for general early-Intel use.  Counter
    outputs can notify listeners on rising edges, which allows an 8251 USART
    to use the PIT as its external baud clock.
    """

    COUNTER0 = 0
    COUNTER1 = 1
    COUNTER2 = 2
    CONTROL = 3

    def __init__(self, *, clock_hz: int = 1_000_000) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.clock_hz = int(clock_hz)
        self.count = [0, 0, 0]
        self.reload = [0, 0, 0]
        self.mode = [0, 0, 0]
        self.rw_mode = [3, 3, 3]
        self.bcd = [False, False, False]
        self.output = [False, False, False]
        self.gate = [True, True, True]
        self._write_low = [True, True, True]
        self._latched: list[int | None] = [None, None, None]
        self._phase_remaining = [0, 0, 0]
        self._observers: list[list[Callable[[], None]]] = [[], [], []]

    def add_rising_edge_observer(self, counter: int, observer: Callable[[], None]) -> None:
        counter &= 3
        if counter > 2:
            raise ValueError("8253 counter must be 0..2")
        if observer not in self._observers[counter]:
            self._observers[counter].append(observer)

    def remove_rising_edge_observer(self, counter: int, observer: Callable[[], None]) -> None:
        counter &= 3
        if counter > 2:
            return
        if observer in self._observers[counter]:
            self._observers[counter].remove(observer)

    def _write_count(self, counter: int, value: int) -> None:
        rw = self.rw_mode[counter]
        value &= 0xFF
        if rw == 1:
            self._load(counter, value)
        elif rw == 2:
            self._load(counter, value << 8)
        elif rw == 3:
            if self._write_low[counter]:
                self.reload[counter] = value
                self._write_low[counter] = False
            else:
                self._load(counter, self.reload[counter] | (value << 8))
                self._write_low[counter] = True

    def _load(self, counter: int, value: int) -> None:
        value &= 0xFFFF
        if value == 0:
            value = 0x10000
        self.reload[counter] = value
        self.count[counter] = value
        mode = self.mode[counter]
        if mode == 3:
            self.output[counter] = True
            self._phase_remaining[counter] = (value + 1) // 2
        elif mode == 2:
            self.output[counter] = True
            self._phase_remaining[counter] = value
        elif mode == 0:
            self.output[counter] = False
            self._phase_remaining[counter] = value
        else:
            self.output[counter] = True
            self._phase_remaining[counter] = value

    def _notify_rising(self, counter: int) -> None:
        for observer in tuple(self._observers[counter]):
            observer()

    def _control(self, value: int) -> None:
        counter = (value >> 6) & 3
        if counter == 3:
            return  # read-back command is not required by the baud-clock path
        rw = (value >> 4) & 3
        mode = (value >> 1) & 7
        if mode in (6, 7):
            mode -= 4
        self.rw_mode[counter] = rw
        self.mode[counter] = mode
        self.bcd[counter] = bool(value & 1)
        self._write_low[counter] = True
        if rw == 0:
            self._latched[counter] = self.count[counter]

    def read(self, port: int) -> int:
        port &= 3
        if port == self.CONTROL:
            return 0
        counter = port
        latched = self._latched[counter]
        if latched is not None:
            value = int(latched)
        else:
            value = self.count[counter]
        if self.rw_mode[counter] == 2:
            return (value >> 8) & 0xFF
        return value & 0xFF

    def peek(self, port: int) -> int:
        port &= 3
        if port == self.CONTROL:
            return 0
        counter = port
        latched = self._latched[counter]
        value = int(latched) if latched is not None else self.count[counter]
        if self.rw_mode[counter] == 2:
            return (value >> 8) & 0xFF
        return value & 0xFF

    def write(self, port: int, value: int) -> None:
        port &= 3
        value &= 0xFF
        if port == self.CONTROL:
            self._control(value)
        else:
            self._write_count(port, value)

    def set_gate(self, counter: int, enabled: bool) -> None:
        counter &= 3
        if counter > 2:
            raise ValueError("8253 counter must be 0..2")
        self.gate[counter] = bool(enabled)

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        for counter in range(3):
            if not self.gate[counter] or self.reload[counter] == 0:
                continue
            remaining = cycles
            while remaining > 0:
                if self._phase_remaining[counter] <= 0:
                    self._phase_remaining[counter] = 1
                step = min(remaining, self._phase_remaining[counter])
                self._phase_remaining[counter] -= step
                self.count[counter] = max(0, self.count[counter] - step)
                remaining -= step
                if self._phase_remaining[counter] != 0:
                    continue
                mode = self.mode[counter]
                if mode == 3:
                    self.output[counter] = not self.output[counter]
                    if self.output[counter]:
                        self._phase_remaining[counter] = (self.reload[counter] + 1) // 2
                        self.count[counter] = self.reload[counter]
                        self._notify_rising(counter)
                    else:
                        self._phase_remaining[counter] = self.reload[counter] // 2
                elif mode == 2:
                    self.output[counter] = False
                    self._phase_remaining[counter] = 1
                    self.count[counter] = 1
                elif mode == 0:
                    self.output[counter] = True
                    self._phase_remaining[counter] = 0
                else:
                    self.output[counter] = not self.output[counter]
                    self._phase_remaining[counter] = self.reload[counter]

    def reset(self) -> None:
        self.count = [0, 0, 0]
        self.reload = [0, 0, 0]
        self.mode = [0, 0, 0]
        self.rw_mode = [3, 3, 3]
        self.bcd = [False, False, False]
        self.output = [False, False, False]
        self._write_low = [True, True, True]
        self._latched = [None, None, None]
        self._phase_remaining = [0, 0, 0]

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "count": self.count[:],
            "reload": self.reload[:],
            "mode": self.mode[:],
            "rw_mode": self.rw_mode[:],
            "bcd": self.bcd[:],
            "output": self.output[:],
            "gate": self.gate[:],
            "write_low": self._write_low[:],
            "latched": self._latched[:],
            "phase_remaining": self._phase_remaining[:],
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state.get("clock_hz", self.clock_hz))
        self.count = [int(v) for v in state["count"]]
        self.reload = [int(v) for v in state["reload"]]
        self.mode = [int(v) for v in state["mode"]]
        self.rw_mode = [int(v) for v in state["rw_mode"]]
        self.bcd = [bool(v) for v in state["bcd"]]
        self.output = [bool(v) for v in state["output"]]
        self.gate = [bool(v) for v in state.get("gate", [True, True, True])]
        self._write_low = [bool(v) for v in state["write_low"]]
        self._latched = [None if v is None else int(v) for v in state["latched"]]
        self._phase_remaining = [int(v) for v in state["phase_remaining"]]


class Intel8253Adapter(Device):
    """Expose an 8253 on four consecutive I/O ports."""

    def __init__(
        self,
        pit: Intel8253,
        base_port: int,
        *,
        interrupt_counter: int | None = None,
        interrupt_opcode: int = 0xFF,
        interrupt_callback: Callable[[], None] | None = None,
    ) -> None:
        if not 0 <= base_port <= 0xFC:
            raise ValueError("8253 base port must leave room for four ports")
        if interrupt_counter is not None and not 0 <= interrupt_counter <= 2:
            raise ValueError("8253 interrupt counter must be 0..2")
        self.pit = pit
        self.base_port = base_port
        self.interrupt_counter = interrupt_counter
        self.interrupt_opcode = interrupt_opcode & 0xFF
        self._interrupt_callback = interrupt_callback
        if interrupt_counter is not None and interrupt_callback is not None:
            pit.add_rising_edge_observer(interrupt_counter, interrupt_callback)

    def _register(self, port: int) -> int:
        offset = (port - self.base_port) & 0x1F
        if offset not in (0, 1, 2, 3):
            raise ValueError("8253 adapter accessed outside its four-port window")
        return offset

    def read(self, port: int) -> int:
        return self.pit.read(self._register(port))

    def peek(self, port: int) -> int:
        return self.pit.peek(self._register(port))

    def write(self, port: int, value: int) -> None:
        self.pit.write(self._register(port), value)

    def reset(self) -> None:
        self.pit.reset()

    def tick(self, cycles: int) -> None:
        self.pit.tick(cycles)

    def save_state(self) -> dict[str, Any]:
        return {
            "base_port": self.base_port,
            "interrupt_counter": self.interrupt_counter,
            "interrupt_opcode": self.interrupt_opcode,
            "pit": self.pit.save_state(),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8253 base port differs from saved state")
        saved_counter = state.get("interrupt_counter", self.interrupt_counter)
        if saved_counter != self.interrupt_counter:
            raise ValueError("8253 interrupt counter differs from saved state")
        self.interrupt_opcode = int(state.get("interrupt_opcode", self.interrupt_opcode)) & 0xFF
        self.pit.load_state(state["pit"])
