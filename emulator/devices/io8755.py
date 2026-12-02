# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any, Callable

from emulator.devices.device import Device


class Intel8755(Device):
    """Intel 8755 2 KiB EPROM with two individually programmable I/O ports."""

    ROM_SIZE = 0x800
    VARIANT = "8755"
    ACCESS_TIME_NS = 400

    def __init__(self, rom: bytes | bytearray = b"") -> None:
        self.rom = bytearray([0xFF] * self.ROM_SIZE)
        if len(rom) > self.ROM_SIZE:
            raise ValueError(f"{self.VARIANT} ROM image must not exceed 2048 bytes")
        self.rom[: len(rom)] = rom
        self.port_a = 0
        self.port_b = 0
        self.input_a = 0
        self.input_b = 0
        self.ddr_a = 0
        self.ddr_b = 0
        self.ce1 = False
        self.ce2 = True
        self._observers: list[Callable[[str, int], None]] = []

    @property
    def chip_enabled(self) -> bool:
        return not self.ce1 and self.ce2

    @property
    def variant(self) -> str:
        return self.VARIANT

    def set_chip_enable(self, ce1: bool, ce2: bool) -> None:
        self.ce1 = bool(ce1)
        self.ce2 = bool(ce2)

    def set_inputs(self, *, a: int | None = None, b: int | None = None) -> None:
        if a is not None:
            self.input_a = a & 0xFF
        if b is not None:
            self.input_b = b & 0xFF

    def add_output_observer(self, observer: Callable[[str, int], None]) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def _notify(self, port: str, value: int) -> None:
        for observer in tuple(self._observers):
            observer(port, value & 0xFF)

    @staticmethod
    def _merge(latch: int, inputs: int, ddr: int) -> int:
        return ((latch & ddr) | (inputs & ~ddr)) & 0xFF

    def read_memory(self, address: int) -> int:
        if not 0 <= address < self.ROM_SIZE:
            raise IndexError(address)
        if not self.chip_enabled:
            return 0xFF
        return self.rom[address]

    def peek_memory(self, address: int) -> int:
        return self.read_memory(address)

    def write_memory(self, address: int, value: int) -> None:
        if not 0 <= address < self.ROM_SIZE:
            raise IndexError(address)
        # Normal processor-bus writes do not program the EPROM. Programming
        # requires the dedicated programming conditions handled by program_byte().

    def erase(self) -> None:
        """Simulate UV erasure of the EPROM die."""
        self.rom[:] = b"\xff" * self.ROM_SIZE

    def program_byte(self, address: int, value: int) -> None:
        """Program one EPROM byte through the model's programmer interface.

        EPROM programming can change a stored one to zero, but cannot restore a
        programmed zero to one without erasure. This method represents the
        external programming operation rather than a normal CPU-bus write.
        """
        if not 0 <= address < self.ROM_SIZE:
            raise IndexError(address)
        if not 0 <= value <= 0xFF:
            raise ValueError("EPROM byte value must be an 8-bit integer")
        current = self.rom[address]
        if value | current != current:
            raise ValueError("EPROM programming requires erase before changing 0 bits to 1")
        self.rom[address] = current & value

    def program(self, image: bytes | bytearray, *, offset: int = 0) -> None:
        if not 0 <= offset <= self.ROM_SIZE:
            raise ValueError("EPROM programming offset outside device")
        if len(image) > self.ROM_SIZE - offset:
            raise ValueError("EPROM image does not fit in device")
        for index, value in enumerate(image):
            self.program_byte(offset + index, value)

    def read_io(self, offset: int) -> int:
        if not self.chip_enabled:
            return 0xFF
        offset &= 3
        if offset == 0:
            return self._merge(self.port_a, self.input_a, self.ddr_a)
        if offset == 1:
            return self._merge(self.port_b, self.input_b, self.ddr_b)
        return 0xFF

    def peek_io(self, offset: int) -> int:
        return self.read_io(offset)

    def write_io(self, offset: int, value: int) -> None:
        if not self.chip_enabled:
            return
        value &= 0xFF
        offset &= 3
        if offset == 0:
            self.port_a = value
            self._notify("A", self._merge(self.port_a, self.input_a, self.ddr_a))
        elif offset == 1:
            self.port_b = value
            self._notify("B", self._merge(self.port_b, self.input_b, self.ddr_b))
        elif offset == 2:
            self.ddr_a = value
            self._notify("A", self._merge(self.port_a, self.input_a, self.ddr_a))
        else:
            self.ddr_b = value
            self._notify("B", self._merge(self.port_b, self.input_b, self.ddr_b))

    def read(self, port: int) -> int:
        return self.read_io(port)

    def peek(self, port: int = 0) -> int:
        return self.peek_io(port)

    def write(self, port: int, value: int) -> None:
        self.write_io(port, value)

    def reset(self) -> None:
        self.port_a = self.port_b = 0
        self.input_a = self.input_b = 0
        self.ddr_a = self.ddr_b = 0
        self.ce1 = False
        self.ce2 = True

    def save_state(self) -> dict[str, Any]:
        return {
            "rom": bytes(self.rom),
            "port_a": self.port_a,
            "port_b": self.port_b,
            "input_a": self.input_a,
            "input_b": self.input_b,
            "ddr_a": self.ddr_a,
            "ddr_b": self.ddr_b,
            "ce1": self.ce1,
            "ce2": self.ce2,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        rom = bytes(state["rom"])
        if len(rom) != self.ROM_SIZE:
            raise ValueError(f"{self.VARIANT} ROM size differs from saved state")
        self.rom[:] = rom
        for key in ("port_a", "port_b", "input_a", "input_b", "ddr_a", "ddr_b"):
            setattr(self, key, int(state[key]) & 0xFF)
        self.ce1 = bool(state.get("ce1", False))
        self.ce2 = bool(state.get("ce2", True))


class Intel8755A(Intel8755):
    """Intel 8755A-compatible EPROM/I/O device."""

    VARIANT = "8755A"
    ACCESS_TIME_NS = 450


class Intel8755IOAdapter(Device):
    """Expose the four 8755/8755A I/O registers through an I/O-bus window."""

    def __init__(self, device: Intel8755, base_port: int) -> None:
        if not 0 <= base_port <= 0xFD:
            raise ValueError("8755 I/O base must leave room for four ports")
        self.device = device
        self.base_port = base_port

    def _offset(self, port: int) -> int:
        offset = port - self.base_port
        if not 0 <= offset < 4:
            raise ValueError("8755 I/O access outside four-port window")
        return offset

    def read(self, port: int) -> int:
        return self.device.read_io(self._offset(port))

    def peek(self, port: int = 0) -> int:
        return self.device.peek_io(self._offset(port))

    def write(self, port: int, value: int) -> None:
        self.device.write_io(self._offset(port), value)

    def reset(self) -> None:
        self.device.reset()

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "device": self.device.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8755 I/O base differs from saved state")
        self.device.load_state(state["device"])


class Intel8755MemoryAdapter(Device):
    """Expose the 8755/8755A's 2 KiB EPROM through the memory bus."""

    def __init__(self, device: Intel8755) -> None:
        self.device = device

    def read(self, offset: int) -> int:
        return self.device.read_memory(offset)

    def peek(self, offset: int = 0) -> int:
        return self.device.peek_memory(offset)

    def write(self, offset: int, value: int) -> None:
        self.device.write_memory(offset, value)

    def reset(self) -> None:
        self.device.reset()

    def save_state(self) -> dict[str, Any]:
        return self.device.save_state()

    def load_state(self, state: dict[str, Any]) -> None:
        self.device.load_state(state)
