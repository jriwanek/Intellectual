# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device
from emulator.devices.pit8253 import Intel8253, Intel8253Adapter


class Intel8254(Intel8253):
    """Intel 8254-compatible PIT, extending the 8253 with read-back/status."""

    def __init__(self, *, clock_hz: int = 1_000_000) -> None:
        super().__init__(clock_hz=clock_hz)
        self._readback_status: list[bool] = [False, False, False]
        self._latched_high: list[bool] = [False, False, False]

    def _control(self, value: int) -> None:
        if ((value >> 6) & 3) == 3:
            select = (value >> 1) & 7
            latch_count = not bool(value & 1)
            latch_status = False
            for counter in range(3):
                if not (select & (1 << counter)):
                    if latch_count:
                        self._latched[counter] = self.count[counter]
                        self._latched_high[counter] = False
                    if latch_status:
                        self._readback_status[counter] = True
            return
        super()._control(value)
        counter = (value >> 6) & 3
        self._readback_status[counter] = False

    def read(self, port: int) -> int:
        port &= 3
        if port == self.CONTROL:
            return 0
        counter = port
        if self._readback_status[counter]:
            self._readback_status[counter] = False
            status = (
                (int(self.output[counter]) << 7)
                | (self.rw_mode[counter] << 4)
                | (self.mode[counter] << 1)
                | int(self.bcd[counter])
            )
            return status & 0xFF
        latched = self._latched[counter]
        if latched is not None:
            value = int(latched)
            if self.rw_mode[counter] == 3 and not self._latched_high[counter]:
                self._latched_high[counter] = True
                return value & 0xFF
            self._latched[counter] = None
            self._latched_high[counter] = False
            return (value >> 8) & 0xFF
        return super().read(port)

    def peek(self, port: int) -> int:
        port &= 3
        if port == self.CONTROL:
            return 0
        counter = port
        if self._readback_status[counter]:
            status = (
                (int(self.output[counter]) << 7)
                | (self.rw_mode[counter] << 4)
                | (self.mode[counter] << 1)
                | int(self.bcd[counter])
            )
            return status & 0xFF
        latched = self._latched[counter]
        if latched is not None:
            value = int(latched)
            if self.rw_mode[counter] == 3 and not self._latched_high[counter]:
                return value & 0xFF
            return (value >> 8) & 0xFF
        return super().peek(port)

    def reset(self) -> None:
        super().reset()
        self._readback_status = [False, False, False]
        self._latched_high = [False, False, False]

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        state["readback_status"] = self._readback_status[:]
        state["latched_high"] = self._latched_high[:]
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        self._readback_status = [
            bool(v) for v in state.get("readback_status", [False, False, False])
        ]
        self._latched_high = [bool(v) for v in state.get("latched_high", [False, False, False])]


class Intel8254Adapter(Intel8253Adapter):
    """Expose an Intel 8254 through four consecutive I/O ports."""


class Intel8255(Device):
    """Intel 8255/8255A programmable peripheral interface."""

    def __init__(self) -> None:
        self.port_a = 0
        self.port_b = 0
        self.port_c = 0
        self.input_a = 0
        self.input_b = 0
        self.input_c = 0
        self.control = 0x9B
        self._observers: list[Callable[[str, int], None]] = []

    def add_output_observer(self, observer: Callable[[str, int], None]) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def _notify(self, port: str, value: int) -> None:
        for observer in tuple(self._observers):
            observer(port, value & 0xFF)

    @property
    def mode_a(self) -> int:
        return (self.control >> 5) & 3

    @property
    def mode_b(self) -> int:
        return (self.control >> 2) & 1

    def _port_a_input(self) -> bool:
        return bool(self.control & 0x10)

    def _port_b_input(self) -> bool:
        return bool(self.control & 0x02)

    def _port_c_upper_input(self) -> bool:
        return bool(self.control & 0x08)

    def _port_c_lower_input(self) -> bool:
        return bool(self.control & 0x01)

    def read(self, port: int) -> int:
        port &= 3
        if port == 0:
            return self.input_a if self._port_a_input() else self.port_a
        if port == 1:
            return self.input_b if self._port_b_input() else self.port_b
        if port == 2:
            value = self.port_c
            if self._port_c_upper_input():
                value = (value & 0x0F) | (self.input_c & 0xF0)
            if self._port_c_lower_input():
                value = (value & 0xF0) | (self.input_c & 0x0F)
            return value & 0xFF
        return self.control

    def peek(self, port: int) -> int:
        return self.read(port)

    def write(self, port: int, value: int) -> None:
        port &= 3
        value &= 0xFF
        if port == 3:
            if value & 0x80:
                self.control = value
            else:
                bit = (value >> 1) & 7
                mask = 1 << bit
                if value & 1:
                    self.port_c |= mask
                else:
                    self.port_c &= ~mask
                self._notify("C", self.port_c)
            return
        if port == 0:
            self.port_a = value
            self._notify("A", value)
        elif port == 1:
            self.port_b = value
            self._notify("B", value)
        else:
            self.port_c = value
            self._notify("C", value)

    def set_inputs(
        self, *, a: int | None = None, b: int | None = None, c: int | None = None
    ) -> None:
        if a is not None:
            self.input_a = a & 0xFF
        if b is not None:
            self.input_b = b & 0xFF
        if c is not None:
            self.input_c = c & 0xFF

    def reset(self) -> None:
        self.port_a = self.port_b = self.port_c = 0
        self.input_a = self.input_b = self.input_c = 0
        self.control = 0x9B

    def save_state(self) -> dict[str, Any]:
        return {
            "port_a": self.port_a,
            "port_b": self.port_b,
            "port_c": self.port_c,
            "input_a": self.input_a,
            "input_b": self.input_b,
            "input_c": self.input_c,
            "control": self.control,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        for key in ("port_a", "port_b", "port_c", "input_a", "input_b", "input_c", "control"):
            setattr(self, key, int(state[key]) & 0xFF)


class Intel8255Adapter(Device):
    def __init__(self, ppi: Intel8255, base_port: int) -> None:
        if not 0 <= base_port <= 0xFC:
            raise ValueError("8255 base port must leave room for four ports")
        self.ppi = ppi
        self.base_port = base_port

    def _register(self, port: int) -> int:
        offset = port - self.base_port
        if offset not in range(4):
            raise ValueError("8255 adapter accessed outside its four-port window")
        return offset

    def read(self, port: int) -> int:
        return self.ppi.read(self._register(port))

    def peek(self, port: int) -> int:
        return self.ppi.peek(self._register(port))

    def write(self, port: int, value: int) -> None:
        self.ppi.write(self._register(port), value)

    def reset(self) -> None:
        self.ppi.reset()

    def tick(self, cycles: int) -> None:
        return None

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "ppi": self.ppi.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8255 base port differs from saved state")
        self.ppi.load_state(state["ppi"])


class Intel8259(Device):
    """Intel 8259/8259A-compatible programmable interrupt controller."""

    def __init__(self) -> None:
        self.imr = 0
        self.irr = 0
        self.isr = 0
        self.vector_base = 0x08
        self.auto_eoi = False
        self.read_isr = False
        self.priority_add = 0
        self._init_step = 0
        self._expect_icw4 = False
        self._edge_state = 0
        self._interrupt_observers: list[Callable[[bool], None]] = []

    @property
    def pending(self) -> int | None:
        active = self.irr & ~self.imr
        if not active:
            return None
        for i in range(8):
            level = (i + self.priority_add) & 7
            if active & (1 << level) and not (self.isr & (1 << level)):
                return level
        return None

    @property
    def interrupt(self) -> bool:
        return self.pending is not None

    def add_interrupt_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def _notify(self, previous: bool) -> None:
        current = self.interrupt
        if current == previous:
            return
        for observer in tuple(self._interrupt_observers):
            observer(current)

    def set_irq(self, line: int, asserted: bool) -> None:
        if not 0 <= line < 8:
            raise ValueError("8259 IRQ line must be 0..7")
        previous = self.interrupt
        mask = 1 << line
        if asserted:
            self.irr |= mask
        else:
            self.irr &= ~mask
        self._notify(previous)

    def acknowledge(self) -> int | None:
        level = self.pending
        if level is None:
            return None
        self.irr &= ~(1 << level)
        self.isr |= 1 << level
        if self.auto_eoi:
            self.isr &= ~(1 << level)
        opcode = 0xC7 | ((self.vector_base + level) & 7) * 8
        self._notify(True)
        return opcode & 0xFF

    def _write_icw(self, value: int) -> None:
        if self._init_step == 1:
            self.vector_base = value & 0xF8
            self._init_step = 2
        elif self._init_step == 2:
            self._init_step = 3 if self._expect_icw4 else 0
        elif self._init_step == 3:
            self.auto_eoi = bool(value & 0x02)
            self._init_step = 0

    def read(self, port: int) -> int:
        if port & 1:
            return self.imr
        return self.isr if self.read_isr else self.irr

    def peek(self, port: int) -> int:
        return self.read(port)

    def write(self, port: int, value: int) -> None:
        value &= 0xFF
        if port & 1:
            self.imr = value
            return
        if value & 0x10:
            self._init_step = 1
            self._expect_icw4 = bool(value & 1)
            self.irr = self.isr = 0
            self.imr = 0
        elif value & 0x20:
            for i in range(8):
                level = (i + self.priority_add) & 7
                if self.isr & (1 << level):
                    self.isr &= ~(1 << level)
                    break
        elif value & 0x40:
            self.priority_add = value & 7
        elif value & 0x08:
            self.read_isr = bool(value & 2)

    def reset(self) -> None:
        self.imr = self.irr = self.isr = 0
        self.vector_base = 0x08
        self.auto_eoi = False
        self.read_isr = False
        self.priority_add = 0
        self._init_step = 0
        self._expect_icw4 = False

    def save_state(self) -> dict[str, Any]:
        return {
            k: getattr(self, k)
            for k in (
                "imr",
                "irr",
                "isr",
                "vector_base",
                "auto_eoi",
                "read_isr",
                "priority_add",
                "_init_step",
                "_expect_icw4",
            )
        }

    def load_state(self, state: dict[str, Any]) -> None:
        for key in ("imr", "irr", "isr", "vector_base", "priority_add", "_init_step"):
            setattr(self, key, int(state[key]))
        self.auto_eoi = bool(state["auto_eoi"])
        self.read_isr = bool(state["read_isr"])
        self._expect_icw4 = bool(state["_expect_icw4"])


class Intel8259Adapter(Device):
    def __init__(self, pic: Intel8259, base_port: int = 0x20) -> None:
        self.pic = pic
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.pic.read(port - self.base_port)

    def peek(self, port: int) -> int:
        return self.pic.peek(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.pic.write(port - self.base_port, value)

    def reset(self) -> None:
        self.pic.reset()

    def tick(self, cycles: int) -> None:
        return None

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "pic": self.pic.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8259 base port differs from saved state")
        self.pic.load_state(state["pic"])


class _DMAChannel:
    def __init__(self) -> None:
        self.address = 0
        self.count = 0
        self.page = 0
        self.masked = True
        self.request = False


class Intel8237(Device):
    """Intel 8237/8237A four-channel programmable DMA controller."""

    def __init__(self) -> None:
        self.channels = [_DMAChannel() for _ in range(4)]
        self.command = 0
        self.status = 0
        self.flip_flop = False
        self._observers: list[Callable[[int, int], None]] = []

    def add_transfer_observer(self, observer: Callable[[int, int], None]) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def _pair_write(self, channel: _DMAChannel, attr: str, value: int) -> None:
        current = getattr(channel, attr)
        if not self.flip_flop:
            current = (current & 0xFF00) | value
        else:
            current = (current & 0x00FF) | (value << 8)
        setattr(channel, attr, current & 0xFFFF)
        self.flip_flop = not self.flip_flop

    def read(self, port: int) -> int:
        port &= 0x0F
        if port == 8:
            value = self.status
            self.status = 0
            return value
        if port == 0x0D:
            return 0
        if port == 0x0C:
            return 0
        if port < 8:
            channel = self.channels[port // 2]
            attr = "address" if port % 2 == 0 else "count"
            value = getattr(channel, attr)
            result = (value >> (8 if self.flip_flop else 0)) & 0xFF
            self.flip_flop = not self.flip_flop
            return result
        return 0

    def peek(self, port: int) -> int:
        port &= 0x0F
        if port == 8:
            return self.status
        if port in (0x0C, 0x0D):
            return 0
        if port < 8:
            channel = self.channels[port // 2]
            attr = "address" if port % 2 == 0 else "count"
            value = getattr(channel, attr)
            return (value >> (8 if self.flip_flop else 0)) & 0xFF
        return 0

    def write(self, port: int, value: int) -> None:
        port &= 0x0F
        value &= 0xFF
        if port == 8:
            self.command = value
        elif port == 9:
            self.channels[value & 3].request = bool(value & 4)
        elif port == 0x0A:
            channel = self.channels[value & 3]
            channel.masked = bool(value & 4)
        elif port == 0x0B:
            channel = self.channels[(value >> 4) & 3]
            channel.request = bool(value & 4)
        elif port == 0x0C:
            self.flip_flop = False
        elif port == 0x0D:
            self.reset()
        elif port == 0x0E:
            for channel in self.channels:
                channel.masked = False
        elif port == 0x0F:
            for index, channel in enumerate(self.channels):
                channel.masked = bool(value & (1 << index))
        elif port < 8:
            channel = self.channels[port // 2]
            self._pair_write(channel, "address" if port % 2 == 0 else "count", value)

    def reset(self) -> None:
        for channel in self.channels:
            channel.__init__()
        self.command = self.status = 0
        self.flip_flop = False

    def tick(self, cycles: int) -> None:
        if self.command & 4:
            return
        for index, channel in enumerate(self.channels):
            if channel.request and not channel.masked:
                for observer in tuple(self._observers):
                    observer(index, channel.address)
                channel.address = (channel.address + 1) & 0xFFFF
                if channel.count == 0:
                    channel.request = False
                    self.status |= 1 << index
                else:
                    channel.count = (channel.count - 1) & 0xFFFF

    def save_state(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "status": self.status,
            "flip_flop": self.flip_flop,
            "channels": [vars(c).copy() for c in self.channels],
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.command = int(state["command"])
        self.status = int(state["status"])
        self.flip_flop = bool(state["flip_flop"])
        for channel, saved in zip(self.channels, state["channels"]):
            for key, value in saved.items():
                setattr(channel, key, value)


class Intel8257(Intel8237):
    """Intel 8257 four-channel programmable DMA controller."""


class Intel8237Adapter(Device):
    def __init__(self, dma: Intel8237 | Intel8257, base_port: int = 0x00) -> None:
        if not 0 <= base_port <= 0xF0:
            raise ValueError("DMA base port out of range")
        self.dma = dma
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.dma.read(port - self.base_port)

    def peek(self, port: int) -> int:
        return self.dma.peek(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.dma.write(port - self.base_port, value)

    def reset(self) -> None:
        self.dma.reset()

    def tick(self, cycles: int) -> None:
        self.dma.tick(cycles)

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "dma": self.dma.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("DMA base port differs from saved state")
        self.dma.load_state(state["dma"])
