# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from emulator.devices.device import Device


@dataclass
class Intel8271Drive:
    """Logical drive media for the Intel 8271 model.

    The model stores sector payloads rather than raw flux/encoded bit cells.
    This deliberately leaves the data-separator and exact disk-surface timing
    outside the device model while retaining the 8271 command/data interface.
    """

    tracks: int = 80
    sectors_per_track: int = 16
    sector_size: int = 128
    ready: bool = True
    write_protected: bool = False
    current_track: int = 0
    sectors: dict[tuple[int, int, int], bytearray] = field(default_factory=dict)

    def read_sector(
        self, track: int, sector: int, side: int = 0, length: int | None = None
    ) -> bytes:
        self._check_address(track, sector, side)
        length = self.sector_size if length is None else int(length)
        if length <= 0:
            raise ValueError("sector length must be positive")
        data = self.sectors.get((side, track, sector))
        if data is None:
            return bytes([0x00] * length)
        return bytes(data[:length]).ljust(length, b"\x00")

    def write_sector(self, track: int, sector: int, data: bytes, side: int = 0) -> None:
        self._check_address(track, sector, side)
        if self.write_protected:
            raise PermissionError("8271 drive is write protected")
        self.sectors[(side, track, sector)] = bytearray(data)

    def format_track(self, track: int, sector_ids: list[int], length: int, side: int = 0) -> None:
        if not 0 <= track < self.tracks or not 0 <= side <= 1:
            raise ValueError("track or side outside drive geometry")
        if self.write_protected:
            raise PermissionError("8271 drive is write protected")
        for sector in sector_ids:
            if not 0 <= sector <= 0xFF:
                raise ValueError("sector ID must be an 8-bit value")
            self.sectors[(side, track, sector)] = bytearray([0x00] * length)

    def _check_address(self, track: int, sector: int, side: int) -> None:
        if not 0 <= track < self.tracks:
            raise ValueError("track outside drive geometry")
        if not 0 <= side <= 1:
            raise ValueError("side must be 0 or 1")
        if not 0 <= sector <= 0xFF:
            raise ValueError("sector must be an 8-bit value")

    def save_state(self) -> dict[str, Any]:
        return {
            "tracks": self.tracks,
            "sectors_per_track": self.sectors_per_track,
            "sector_size": self.sector_size,
            "ready": self.ready,
            "write_protected": self.write_protected,
            "current_track": self.current_track,
            "sectors": {
                f"{side}:{track}:{sector}": bytes(data)
                for (side, track, sector), data in self.sectors.items()
            },
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.tracks = int(state["tracks"])
        self.sectors_per_track = int(state["sectors_per_track"])
        self.sector_size = int(state["sector_size"])
        self.ready = bool(state["ready"])
        self.write_protected = bool(state["write_protected"])
        self.current_track = int(state["current_track"])
        self.sectors = {}
        for key, data in state.get("sectors", {}).items():
            side, track, sector = (int(part) for part in key.split(":"))
            self.sectors[(side, track, sector)] = bytearray(data)


class Intel8271(Device):
    """Intel 8271 programmable floppy-disk controller.

    This is a logical command/data model of the 8271/8271-6/8271-8 CPU
    interface. It implements the five externally useful register functions,
    command/parameter/result sequencing, non-DMA data requests, drive state,
    sector reads/writes, seek, reset, and interrupt signalling. Raw FM/MFM
    bit-cell separation, exact head/step pulse timing, and electrical DMA
    waveforms remain outside this model.
    """

    name = "intel-8271"

    COMMAND = 0
    PARAMETER = 1
    RESET = 2
    DATA = 4

    STATUS_COMMAND_BUSY = 0x01
    STATUS_COMMAND_FULL = 0x02
    STATUS_PARAMETER_FULL = 0x04
    STATUS_RESULT_FULL = 0x08
    STATUS_INTERRUPT = 0x10
    STATUS_NON_DMA_REQUEST = 0x20

    READ_DATA = 0x12
    READ_DATA_DELETED = 0x16
    WRITE_DATA = 0x0A
    WRITE_DATA_DELETED = 0x0E
    VERIFY_DATA_DELETED = 0x1E
    SCAN_DATA = 0x00
    SCAN_DATA_DELETED = 0x04

    def __init__(self, *, drives: list[Intel8271Drive] | None = None) -> None:
        self.drives = drives if drives is not None else [Intel8271Drive(), Intel8271Drive()]
        if len(self.drives) != 2:
            raise ValueError("8271 requires exactly two logical drives")
        self.command = 0
        self.parameters: list[int] = []
        self.expected_parameters = 0
        self.result = 0
        self.result_full = False
        self.interrupt = False
        self.non_dma_request = False
        self.transfer = bytearray()
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_compare = False
        self.selected_drive = 0
        self.selected_side = 0
        self.last_error = 0
        self.special_registers: dict[int, int] = {}
        self._interrupt_observers: list[Callable[[], None]] = []

    @property
    def status(self) -> int:
        value = 0
        if self.command:
            value |= self.STATUS_COMMAND_BUSY
        if self.command:
            value |= self.STATUS_COMMAND_FULL
        if self.parameters:
            value |= self.STATUS_PARAMETER_FULL
        if self.result_full:
            value |= self.STATUS_RESULT_FULL
        if self.interrupt:
            value |= self.STATUS_INTERRUPT
        if self.non_dma_request:
            value |= self.STATUS_NON_DMA_REQUEST
        return value

    @property
    def drive(self) -> Intel8271Drive:
        return self.drives[self.selected_drive]

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def _raise_interrupt(self) -> None:
        self.interrupt = True
        for observer in tuple(self._interrupt_observers):
            observer()

    @staticmethod
    def sector_length(code: int) -> int:
        code = (int(code) >> 5) & 0x07
        return 128 << code

    def _complete(self, result: int = 0) -> None:
        self.result = result & 0xFF
        self.result_full = True
        self.command = 0
        self.expected_parameters = 0
        self.parameters.clear()
        self.non_dma_request = False
        self._raise_interrupt()

    def _fail(self, code: int = 0x40) -> None:
        self.last_error = code & 0xFF
        self.transfer = bytearray()
        self.transfer_index = 0
        self._complete(self.last_error)

    def write_command(self, value: int) -> None:
        value &= 0xFF
        if self.command:
            self._fail(0x20)
            return
        self.command = value
        self.selected_drive = (value >> 6) & 0x01
        self.selected_side = 1 if value & 0x20 else 0
        opcode = value & 0x3F
        self.expected_parameters = {
            self.READ_DATA: 3,
            self.READ_DATA_DELETED: 3,
            self.WRITE_DATA: 3,
            self.WRITE_DATA_DELETED: 3,
            self.VERIFY_DATA_DELETED: 3,
            self.SCAN_DATA: 5,
            self.SCAN_DATA_DELETED: 5,
            0x1B: 1,
            0x3D: 4,
            0x2C: 0,
            0x35: 4,
            0x3A: 1,
            0x3E: 1,
        }.get(opcode, 0)
        if self.expected_parameters == 0:
            self._execute_command()

    def write_parameter(self, value: int) -> None:
        if not self.command:
            return
        self.parameters.append(value & 0xFF)
        if len(self.parameters) >= self.expected_parameters:
            self._execute_command()

    def _execute_command(self) -> None:
        opcode = self.command & 0x3F
        try:
            if opcode in {self.READ_DATA, self.READ_DATA_DELETED}:
                self._start_data_read()
            elif opcode in {self.WRITE_DATA, self.WRITE_DATA_DELETED}:
                self._start_data_write()
            elif opcode == self.VERIFY_DATA_DELETED:
                self._start_verify()
            elif opcode in {self.SCAN_DATA, self.SCAN_DATA_DELETED}:
                self._start_scan()
            elif opcode == 0x1B:
                self._seek()
            elif opcode == 0x2C:
                self._read_drive_status()
            elif opcode == 0x35:
                self._specify()
            elif opcode == 0x3A:
                self._read_special_register()
            elif opcode == 0x3E:
                self._write_special_register()
            elif opcode == 0x3D:
                self._format_track()
            else:
                self._fail(0x10)
        except (IndexError, PermissionError, ValueError):
            self._fail(0x40)

    def _target(self) -> tuple[int, int, int, int]:
        if len(self.parameters) < 2:
            raise ValueError("8271 command requires track and sector")
        track, sector = self.parameters[0], self.parameters[1]
        length = (
            self.sector_length(self.parameters[2])
            if len(self.parameters) >= 3
            else self.drive.sector_size
        )
        return track, sector, self.selected_side, length

    def _start_data_read(self) -> None:
        track, sector, side, length = self._target()
        self.drive.current_track = track
        self.transfer = bytearray(self.drive.read_sector(track, sector, side, length))
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_compare = False
        self.non_dma_request = bool(self.transfer)
        if not self.transfer:
            self._complete(0)

    def _start_data_write(self) -> None:
        track, sector, side, length = self._target()
        self.drive.current_track = track
        if self.drive.write_protected:
            self._fail(0x20)
            return
        self.transfer = bytearray(length)
        self.transfer_index = 0
        self.transfer_write = True
        self.transfer_compare = False
        self.non_dma_request = True

    def _start_verify(self) -> None:
        track, sector, side, length = self._target()
        self.drive.current_track = track
        self.transfer = bytearray(self.drive.read_sector(track, sector, side, length))
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_compare = True
        self.non_dma_request = True

    def _start_scan(self) -> None:
        if len(self.parameters) < 5:
            raise ValueError("scan command requires five parameters")
        track, sector, side, length = (
            self.parameters[0],
            self.parameters[1],
            self.selected_side,
            self.sector_length(self.parameters[2]),
        )
        self.drive.current_track = track
        self.transfer = bytearray(self.drive.read_sector(track, sector, side, length))
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_compare = True
        self.non_dma_request = True

    def _seek(self) -> None:
        track = self.parameters[0]
        if not 0 <= track < self.drive.tracks:
            self._fail(0x40)
            return
        self.drive.current_track = track
        self._complete(0)

    def _read_drive_status(self) -> None:
        status = 0
        if self.drive.ready:
            status |= 0x80
        if self.drive.write_protected:
            status |= 0x40
        status |= self.drive.current_track & 0x3F
        self._complete(status)

    def _specify(self) -> None:
        start = self.parameters[0]
        for index, value in enumerate(self.parameters[1:]):
            self.special_registers[(start + index) & 0xFF] = value
        self._complete(0)

    def _read_special_register(self) -> None:
        self._complete(self.special_registers.get(self.parameters[0], 0))

    def _write_special_register(self) -> None:
        if len(self.parameters) < 2:
            raise ValueError("write special register requires register and value")
        self.special_registers[self.parameters[0]] = self.parameters[1]
        self._complete(0)

    def _format_track(self) -> None:
        if len(self.parameters) < 4:
            raise ValueError("format command requires four parameters")
        track = self.parameters[0]
        length = self.sector_length(self.parameters[1])
        count = self.parameters[2]
        first_sector = self.parameters[3]
        ids = [(first_sector + index) & 0xFF for index in range(count)]
        self.drive.format_track(track, ids, length, self.selected_side)
        self.drive.current_track = track
        self._complete(0)

    def read_data(self) -> int:
        if not self.non_dma_request or self.transfer_write:
            return 0xFF
        if self.transfer_index >= len(self.transfer):
            return 0xFF
        value = self.transfer[self.transfer_index]
        self.transfer_index += 1
        if self.transfer_index >= len(self.transfer):
            self._complete(0)
        return value

    def write_data(self, value: int) -> None:
        if not self.non_dma_request or not self.transfer_write:
            return
        if self.transfer_index >= len(self.transfer):
            return
        self.transfer[self.transfer_index] = value & 0xFF
        self.transfer_index += 1
        if self.transfer_index >= len(self.transfer):
            track, sector, side, _ = self._target()
            try:
                self.drive.write_sector(track, sector, bytes(self.transfer), side)
            except PermissionError:
                self._fail(0x20)
                return
            self._complete(0)

    def read(self, port: int = 0) -> int:
        port &= 0xFF
        if port == self.COMMAND:
            return self.status
        if port == self.PARAMETER:
            value = self.result if self.result_full else 0xFF
            if self.result_full:
                self.result_full = False
                self.interrupt = False
            return value
        if port == self.DATA:
            return self.read_data()
        return 0xFF

    def peek(self, port: int = 0) -> int:
        if port == self.COMMAND:
            return self.status
        if port == self.PARAMETER:
            return self.result if self.result_full else 0xFF
        if port == self.DATA:
            if (
                self.non_dma_request
                and not self.transfer_write
                and self.transfer_index < len(self.transfer)
            ):
                return self.transfer[self.transfer_index]
            return 0xFF
        return 0xFF

    def write(self, port: int, value: int) -> None:
        port &= 0xFF
        if port == self.COMMAND:
            self.write_command(value)
        elif port == self.PARAMETER:
            self.write_parameter(value)
        elif port == self.RESET:
            self.reset()
        elif port == self.DATA:
            self.write_data(value)

    def reset(self) -> None:
        self.command = 0
        self.parameters.clear()
        self.expected_parameters = 0
        self.result = 0
        self.result_full = False
        self.interrupt = False
        self.non_dma_request = False
        self.transfer = bytearray()
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_compare = False
        self.selected_drive = 0
        self.selected_side = 0
        self.last_error = 0

    def save_state(self) -> dict[str, Any]:
        return {
            "drives": [drive.save_state() for drive in self.drives],
            "command": self.command,
            "parameters": list(self.parameters),
            "expected_parameters": self.expected_parameters,
            "result": self.result,
            "result_full": self.result_full,
            "interrupt": self.interrupt,
            "non_dma_request": self.non_dma_request,
            "transfer": bytes(self.transfer),
            "transfer_index": self.transfer_index,
            "transfer_write": self.transfer_write,
            "transfer_compare": self.transfer_compare,
            "selected_drive": self.selected_drive,
            "selected_side": self.selected_side,
            "last_error": self.last_error,
            "special_registers": dict(self.special_registers),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        drives = state.get("drives", [])
        if len(drives) != 2:
            raise ValueError("8271 state must contain two drives")
        for drive, drive_state in zip(self.drives, drives):
            drive.load_state(drive_state)
        self.command = int(state.get("command", 0)) & 0xFF
        self.parameters = [int(value) & 0xFF for value in state.get("parameters", [])]
        self.expected_parameters = int(state.get("expected_parameters", 0))
        self.result = int(state.get("result", 0)) & 0xFF
        self.result_full = bool(state.get("result_full", False))
        self.interrupt = bool(state.get("interrupt", False))
        self.non_dma_request = bool(state.get("non_dma_request", False))
        self.transfer = bytearray(state.get("transfer", b""))
        self.transfer_index = int(state.get("transfer_index", 0))
        self.transfer_write = bool(state.get("transfer_write", False))
        self.transfer_compare = bool(state.get("transfer_compare", False))
        self.selected_drive = int(state.get("selected_drive", 0)) & 1
        self.selected_side = int(state.get("selected_side", 0)) & 1
        self.last_error = int(state.get("last_error", 0)) & 0xFF
        self.special_registers = {
            int(key): int(value) & 0xFF for key, value in state.get("special_registers", {}).items()
        }


class Intel8271IOAdapter(Device):
    """Map the 8271 CPU interface into a five-byte I/O window."""

    def __init__(self, device: Intel8271, base_port: int) -> None:
        if not 0 <= base_port <= 0xFB:
            raise ValueError("8271 I/O base must leave room for five ports")
        self.device = device
        self.base_port = base_port

    def _offset(self, port: int) -> int:
        offset = port - self.base_port
        if offset not in (0, 1, 2, 3, 4):
            raise ValueError("8271 access outside five-port window")
        return offset

    def read(self, port: int) -> int:
        return self.device.read(self._offset(port))

    def peek(self, port: int = 0) -> int:
        return self.device.peek(self._offset(port))

    def write(self, port: int, value: int) -> None:
        self.device.write(self._offset(port), value)

    def reset(self) -> None:
        self.device.reset()

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "device": self.device.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8271 I/O base differs from saved state")
        self.device.load_state(state["device"])
