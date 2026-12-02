# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from emulator.devices.device import Device


@dataclass
class Intel8272Drive:
    """Logical sector media for the Intel 8272/8272A FDC model."""

    tracks: int = 80
    sectors_per_track: int = 9
    sector_size: int = 512
    sides: int = 2
    ready: bool = True
    write_protected: bool = False
    current_track: int = 0
    sectors: dict[tuple[int, int, int], bytearray] = field(default_factory=dict)

    def _check_address(self, track: int, sector: int, side: int) -> None:
        if not 0 <= track < self.tracks:
            raise ValueError("track outside drive geometry")
        if not 0 <= side < self.sides:
            raise ValueError("side outside drive geometry")
        if not 0 <= sector <= 0xFF:
            raise ValueError("sector must be an 8-bit value")

    def read_sector(
        self, track: int, sector: int, side: int = 0, length: int | None = None
    ) -> bytes:
        self._check_address(track, sector, side)
        length = self.sector_size if length is None else int(length)
        if length <= 0:
            raise ValueError("sector length must be positive")
        data = self.sectors.get((side, track, sector))
        if data is None:
            return bytes(length)
        return bytes(data[:length]).ljust(length, b"\x00")

    def write_sector(self, track: int, sector: int, data: bytes, side: int = 0) -> None:
        self._check_address(track, sector, side)
        if self.write_protected:
            raise PermissionError("8272 drive is write protected")
        self.sectors[(side, track, sector)] = bytearray(data)

    def format_track(self, track: int, side: int, sector_ids: list[int], length: int) -> None:
        self._check_address(track, sector_ids[0] if sector_ids else 0, side)
        if self.write_protected:
            raise PermissionError("8272 drive is write protected")
        for sector in sector_ids:
            self._check_address(track, sector, side)
            self.sectors[(side, track, sector)] = bytearray(length)

    def save_state(self) -> dict[str, Any]:
        return {
            "tracks": self.tracks,
            "sectors_per_track": self.sectors_per_track,
            "sector_size": self.sector_size,
            "sides": self.sides,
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
        self.sides = int(state.get("sides", 2))
        self.ready = bool(state["ready"])
        self.write_protected = bool(state["write_protected"])
        self.current_track = int(state["current_track"])
        self.sectors = {}
        for key, data in state.get("sectors", {}).items():
            side, track, sector = (int(part) for part in key.split(":"))
            self.sectors[(side, track, sector)] = bytearray(data)


class Intel8272(Device):
    """Logical Intel 8272/8272A single/double-density floppy controller.

    The model implements the documented two-register CPU interface, command,
    execution and result phases, four-drive selection, sector transfers,
    multi-sector/multi-track transfers, seek/recalibrate interrupt status,
    scan, format, specify and drive-status commands. Raw FM/MFM bit cells,
    PLL/data-separator waveforms, index timing and electrical DMA cycles are
    intentionally outside this model.
    """

    name = "intel-8272"
    vco_sync_inhibited_in_data_field = True
    vco_sync_timing_mode = "8272"

    STATUS = 0
    DATA = 1

    STATUS_RQM = 0x80
    STATUS_DIO = 0x40
    STATUS_EXM = 0x20
    STATUS_CB = 0x10

    READ_TRACK = 0x02
    SPECIFY = 0x03
    SENSE_DRIVE_STATUS = 0x04
    WRITE_DATA = 0x05
    READ_DATA = 0x06
    RECALIBRATE = 0x07
    SENSE_INTERRUPT_STATUS = 0x08
    WRITE_DELETED_DATA = 0x09
    READ_ID = 0x0A
    READ_DELETED_DATA = 0x0C
    FORMAT_TRACK = 0x0D
    SEEK = 0x0F
    SCAN_EQUAL = 0x11
    SCAN_LOW_OR_EQUAL = 0x19
    SCAN_HIGH_OR_EQUAL = 0x1D

    ST0_NORMAL = 0x00
    ST0_ABNORMAL = 0x40
    ST0_INVALID = 0x80
    ST0_READY_CHANGE = 0xC0
    ST0_SEEK_END = 0x20
    ST0_EQUIPMENT_CHECK = 0x10
    ST0_NOT_READY = 0x08

    ST1_END_OF_CYLINDER = 0x80
    ST1_DATA_ERROR = 0x20
    ST1_NO_DATA = 0x04
    ST1_NOT_WRITABLE = 0x02
    ST1_MISSING_ADDRESS_MARK = 0x01

    ST2_CONTROL_MARK = 0x40
    ST2_DATA_ERROR = 0x20
    ST2_WRONG_CYLINDER = 0x10
    ST2_SCAN_NOT_SATISFIED = 0x04
    ST2_BAD_CYLINDER = 0x02
    ST2_MISSING_ADDRESS_MARK = 0x01

    SPECIFY_REFERENCE_CLOCK_HZ = 8_000_000

    def __init__(
        self,
        *,
        drives: list[Intel8272Drive] | None = None,
        clock_hz: int = SPECIFY_REFERENCE_CLOCK_HZ,
    ) -> None:
        self.drives = drives if drives is not None else [Intel8272Drive() for _ in range(4)]
        if int(clock_hz) <= 0:
            raise ValueError("8272 clock_hz must be positive")
        self.clock_hz = int(clock_hz)
        if len(self.drives) != 4:
            raise ValueError("8272 requires exactly four logical drives")
        self.command = bytearray()
        self.expected_command_bytes = 0
        self.result = bytearray()
        self.transfer = bytearray()
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_kind = ""
        self.transfer_targets: list[tuple[int, int, int, int]] = []
        self.transfer_target_index = 0
        self.transfer_sector_offset = 0
        self.interrupt = False
        self.drq = False
        self.selected_drive = 0
        self.selected_head = 0
        self.pending_interrupts: list[tuple[int, int]] = []
        self.last_status = (0, 0, 0)
        self.specify_srt = 0
        self.specify_hut = 0
        self.specify_hlt = 0
        self.specify_nd = False
        self._interrupt_observers: list[Callable[[], None]] = []
        self._drq_observers: list[Callable[[bool], None]] = []

    @property
    def status(self) -> int:
        value = self.STATUS_RQM
        if self.result or (self.transfer and not self.transfer_write) or self.transfer_write:
            value |= self.STATUS_DIO if (self.result or not self.transfer_write) else 0
        if self.transfer:
            value |= self.STATUS_EXM
        if self.command or self.result or self.transfer:
            value |= self.STATUS_CB
        if self.transfer or self.result:
            value |= 1 << self.selected_drive
        return value & 0xFF

    @property
    def drive(self) -> Intel8272Drive:
        return self.drives[self.selected_drive]

    def add_interrupt_observer(self, observer: Callable[[], None]) -> None:
        if observer not in self._interrupt_observers:
            self._interrupt_observers.append(observer)

    def add_drq_observer(self, observer: Callable[[bool], None]) -> None:
        if observer not in self._drq_observers:
            self._drq_observers.append(observer)

    def _set_drq(self, asserted: bool) -> None:
        asserted = bool(asserted)
        if self.drq == asserted:
            return
        self.drq = asserted
        for observer in tuple(self._drq_observers):
            observer(asserted)

    def _raise_interrupt(self) -> None:
        self.interrupt = True
        for observer in tuple(self._interrupt_observers):
            observer()

    @staticmethod
    def sector_length(n: int, dtl: int = 0) -> int:
        n &= 0x07
        if n == 0:
            return 128 if dtl == 0 else dtl
        if n > 3:
            raise ValueError("8272 sector size code must be 0..3")
        return 128 << n

    @staticmethod
    def _command_length(opcode: int) -> int:
        return {
            Intel8272.READ_TRACK: 9,
            Intel8272.SPECIFY: 3,
            Intel8272.SENSE_DRIVE_STATUS: 2,
            Intel8272.WRITE_DATA: 9,
            Intel8272.READ_DATA: 9,
            Intel8272.RECALIBRATE: 2,
            Intel8272.SENSE_INTERRUPT_STATUS: 1,
            Intel8272.WRITE_DELETED_DATA: 9,
            Intel8272.READ_ID: 2,
            Intel8272.READ_DELETED_DATA: 9,
            Intel8272.FORMAT_TRACK: 6,
            Intel8272.SEEK: 3,
            Intel8272.SCAN_EQUAL: 9,
            Intel8272.SCAN_LOW_OR_EQUAL: 9,
            Intel8272.SCAN_HIGH_OR_EQUAL: 9,
        }.get(opcode, 1)

    def _clear_command_phase(self) -> None:
        self.command.clear()
        self.expected_command_bytes = 0

    def _finish_result(self, values: list[int], *, interrupt: bool = True) -> None:
        self.result = bytearray(value & 0xFF for value in values)
        self.transfer = bytearray()
        self.transfer_index = 0
        self.transfer_targets = []
        self.transfer_target_index = 0
        self._set_drq(False)
        self._clear_command_phase()
        if interrupt:
            self._raise_interrupt()

    def _fail(self, st0: int = ST0_ABNORMAL, st1: int = ST1_NO_DATA, st2: int = 0) -> None:
        self.last_status = (st0 & 0xFF, st1 & 0xFF, st2 & 0xFF)
        self._finish_result([st0, st1, st2, 0, 0, 0, 0], interrupt=True)

    def write(self, port: int, value: int) -> None:
        if port == self.STATUS:
            return
        if port == self.DATA:
            self.write_data(value)

    def read(self, port: int = 0) -> int:
        if port == self.STATUS:
            return self.status
        if port == self.DATA:
            return self.read_data()
        return 0xFF

    def peek(self, port: int = 0) -> int:
        if port == self.STATUS:
            return self.status
        if port == self.DATA:
            if self.result:
                return self.result[0]
            if (
                self.transfer
                and not self.transfer_write
                and self.transfer_index < len(self.transfer)
            ):
                return self.transfer[self.transfer_index]
            return 0xFF
        return 0xFF

    def write_data(self, value: int) -> None:
        value &= 0xFF
        if self.transfer and self.transfer_write:
            self._write_transfer_byte(value)
            return
        if self.result:
            return
        if not self.command:
            opcode = value & 0x1F
            self.expected_command_bytes = self._command_length(opcode)
            self.command.append(value)
            if self.expected_command_bytes == 1:
                self._execute_command()
            return
        self.command.append(value)
        if len(self.command) >= self.expected_command_bytes:
            self._execute_command()

    def read_data(self) -> int:
        if self.result:
            value = self.result.pop(0)
            if not self.result:
                self.interrupt = False
                self._clear_command_phase()
            return value
        if self.transfer and not self.transfer_write:
            value = self.transfer[self.transfer_index]
            self.transfer_index += 1
            if self.transfer_index >= len(self.transfer):
                self._complete_transfer()
            else:
                self._set_drq(True)
            return value
        return 0xFF

    def _execute_command(self) -> None:
        opcode = self.command[0] & 0x1F
        try:
            if opcode in {self.READ_DATA, self.READ_DELETED_DATA, self.READ_TRACK}:
                self._start_read(opcode)
            elif opcode in {self.WRITE_DATA, self.WRITE_DELETED_DATA}:
                self._start_write(opcode)
            elif opcode in {self.SCAN_EQUAL, self.SCAN_LOW_OR_EQUAL, self.SCAN_HIGH_OR_EQUAL}:
                self._start_scan(opcode)
            elif opcode == self.SPECIFY:
                self._specify()
            elif opcode == self.SENSE_DRIVE_STATUS:
                self._sense_drive_status()
            elif opcode == self.RECALIBRATE:
                self._recalibrate()
            elif opcode == self.SENSE_INTERRUPT_STATUS:
                self._sense_interrupt_status()
            elif opcode == self.READ_ID:
                self._read_id()
            elif opcode == self.FORMAT_TRACK:
                self._start_format()
            elif opcode == self.SEEK:
                self._seek()
            else:
                self._clear_command_phase()
                self._finish_result([self.ST0_INVALID], interrupt=True)
        except (IndexError, PermissionError, ValueError):
            self._fail()

    def _drive_from_command(self, byte: int) -> tuple[int, int]:
        return byte & 0x03, (byte >> 2) & 0x01

    def _rw_parameters(self) -> tuple[int, int, int, int, int, int, int, int]:
        if len(self.command) < 9:
            raise ValueError("incomplete 8272 read/write command")
        unit_head = self.command[1]
        drive, head = self._drive_from_command(unit_head)
        c, h, r, n, eot, gpl, dtl = self.command[2:9]
        return drive, head, c, h, r, n, eot, dtl

    def _build_targets(
        self, drive: int, head: int, c: int, h: int, r: int, n: int, eot: int, mt: bool
    ) -> list[tuple[int, int, int, int]]:
        length = self.sector_length(n, self.command[8])
        targets: list[tuple[int, int, int, int]] = []
        cur_c, cur_h, cur_r = c, h, r
        while True:
            targets.append((cur_c, cur_h, cur_r, length))
            if cur_r < eot:
                cur_r += 1
                continue
            if mt and cur_h == 0:
                cur_h = 1
                cur_r = 1
                continue
            break
        return targets

    def _start_read(self, opcode: int) -> None:
        drive, head, c, h, r, n, eot, _ = self._rw_parameters()
        media = self.drives[drive]
        if not media.ready:
            self._fail(self.ST0_ABNORMAL | drive | (head << 2), self.ST1_NO_DATA, 0)
            return
        self.selected_drive, self.selected_head = drive, head
        mt = bool(self.command[0] & 0x80)
        targets = self._build_targets(drive, head, c, h, r, n, eot, mt)
        payload = bytearray()
        for track, side, sector, length in targets:
            payload.extend(media.read_sector(track, sector, side, length))
        self.transfer = payload
        self.transfer_targets = targets
        self.transfer_target_index = 0
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_kind = "read"
        self._clear_command_phase()
        self._set_drq(True)

    def _start_write(self, opcode: int) -> None:
        drive, head, c, h, r, n, eot, _ = self._rw_parameters()
        media = self.drives[drive]
        if not media.ready:
            self._fail(self.ST0_ABNORMAL | drive | (head << 2), self.ST1_NO_DATA, 0)
            return
        if media.write_protected:
            self._fail(self.ST0_ABNORMAL | drive | (head << 2), self.ST1_NOT_WRITABLE, 0)
            return
        self.selected_drive, self.selected_head = drive, head
        mt = bool(self.command[0] & 0x80)
        self.transfer_targets = self._build_targets(drive, head, c, h, r, n, eot, mt)
        self.transfer = bytearray(sum(length for _, _, _, length in self.transfer_targets))
        self.transfer_index = 0
        self.transfer_write = True
        self.transfer_kind = "write-deleted" if opcode == self.WRITE_DELETED_DATA else "write"
        self._clear_command_phase()
        self._set_drq(True)

    def _write_transfer_byte(self, value: int) -> None:
        if self.transfer_index >= len(self.transfer):
            return
        self.transfer[self.transfer_index] = value
        self.transfer_index += 1
        if self.transfer_index >= len(self.transfer):
            if self.transfer_kind == "format":
                self._complete_format()
            else:
                self._complete_transfer()
        else:
            self._set_drq(True)

    def _complete_format(self) -> None:
        media = self.drives[self.selected_drive]
        ids = []
        for offset in range(0, len(self.transfer), 4):
            c, h, r, n = self.transfer[offset : offset + 4]
            if h != self.selected_head:
                self._fail(
                    self.ST0_ABNORMAL | self.selected_drive | (self.selected_head << 2),
                    self.ST1_DATA_ERROR,
                    0,
                )
                return
            ids.append((c, h, r, n))
        try:
            for c, h, r, n in ids:
                media.write_sector(c, r, bytes([self._format_fill]) * self._format_length, h)
        except PermissionError:
            self._fail(
                self.ST0_ABNORMAL | self.selected_drive | (self.selected_head << 2),
                self.ST1_NOT_WRITABLE,
                0,
            )
            return
        c = media.current_track
        st0 = self.ST0_NORMAL | self.selected_drive | (self.selected_head << 2)
        self.last_status = (st0, 0, 0)
        self._finish_result(
            [
                st0,
                0,
                0,
                c,
                self.selected_head,
                ids[-1][2] if ids else 0,
                self._size_code(self._format_length),
            ],
            interrupt=True,
        )

    def _complete_transfer(self) -> None:
        if self.transfer_write:
            offset = 0
            try:
                for track, side, sector, length in self.transfer_targets:
                    self.drives[self.selected_drive].write_sector(
                        track, sector, bytes(self.transfer[offset : offset + length]), side
                    )
                    offset += length
            except PermissionError:
                self._fail(
                    self.ST0_ABNORMAL | self.selected_drive | (self.selected_head << 2),
                    self.ST1_NOT_WRITABLE,
                    0,
                )
                return
        if self.transfer_targets:
            track, side, sector, length = self.transfer_targets[-1]
            st0 = self.ST0_NORMAL | self.selected_drive | (self.selected_head << 2)
            self.last_status = (st0, 0, 0)
            self._finish_result(
                [st0, 0, 0, track, side, sector, self._size_code(length)], interrupt=True
            )
        else:
            self._fail()

    @staticmethod
    def _size_code(length: int) -> int:
        if length == 128:
            return 0
        if length in (256, 512, 1024):
            return {256: 1, 512: 2, 1024: 3}[length]
        return 0

    def _start_scan(self, opcode: int) -> None:
        drive, head, c, h, r, n, eot, _ = self._rw_parameters()
        length = self.sector_length(n, self.command[8])
        media = self.drives[drive]
        if not media.ready:
            self._fail(self.ST0_ABNORMAL | drive | (head << 2), self.ST1_NO_DATA, 0)
            return
        compare = bytes(self.command[9:]) if len(self.command) > 9 else b""
        target = media.read_sector(c, r, head, length)
        if compare:
            left, right = target[: len(compare)], compare[: len(target)]
            if opcode == self.SCAN_EQUAL:
                satisfied = left == right
            elif opcode == self.SCAN_LOW_OR_EQUAL:
                satisfied = left <= right
            else:
                satisfied = left >= right
        else:
            satisfied = False
        st2 = 0 if satisfied else self.ST2_SCAN_NOT_SATISFIED
        st0 = self.ST0_NORMAL | drive | (head << 2)
        self._finish_result([st0, 0, st2, c, head, r, n], interrupt=True)

    @property
    def step_rate_ms(self) -> float:
        """Return the programmed interval between adjacent step pulses.

        Intel documents SRT as 1..16 ms, with F selecting 1 ms, E selecting
        2 ms, and so on. The documented intervals scale inversely with CLK;
        8 MHz is the reference used by the original timing table.
        """
        value = self.specify_srt & 0x0F
        if value == 0:
            return 0.0
        return float(16 - value) * self.SPECIFY_REFERENCE_CLOCK_HZ / self.clock_hz

    @property
    def head_unload_ms(self) -> float:
        """Return the programmed head-unload interval."""
        value = self.specify_hut & 0x0F
        return float(value * 16) * self.SPECIFY_REFERENCE_CLOCK_HZ / self.clock_hz

    @property
    def head_load_ms(self) -> float:
        """Return the programmed head-load interval."""
        value = self.specify_hlt & 0x7F
        return float(value * 2) * self.SPECIFY_REFERENCE_CLOCK_HZ / self.clock_hz

    def specify_timing_ms(self) -> dict[str, float]:
        """Return all three SPECIFY-command timer intervals in milliseconds."""
        return {
            "step_rate_ms": self.step_rate_ms,
            "head_unload_ms": self.head_unload_ms,
            "head_load_ms": self.head_load_ms,
        }

    def _specify(self) -> None:
        if len(self.command) != 3:
            raise ValueError("incomplete SPECIFY")
        first, second = self.command[1], self.command[2]
        self.specify_srt = (first >> 4) & 0x0F
        self.specify_hut = first & 0x0F
        self.specify_hlt = (second >> 1) & 0x7F
        self.specify_nd = bool(second & 1)
        self._clear_command_phase()

    def _sense_drive_status(self) -> None:
        if len(self.command) != 2:
            raise ValueError("incomplete SENSE DRIVE STATUS")
        drive, head = self._drive_from_command(self.command[1])
        media = self.drives[drive]
        value = drive | (head << 2)
        if media.write_protected:
            value |= 0x40
        if media.current_track == 0:
            value |= 0x10
        if media.ready:
            value |= 0x20
        self.selected_drive, self.selected_head = drive, head
        self._finish_result([value], interrupt=False)

    def _recalibrate(self) -> None:
        if len(self.command) != 2:
            raise ValueError("incomplete RECALIBRATE")
        drive = self.command[1] & 0x03
        media = self.drives[drive]
        media.current_track = 0
        self.selected_drive = drive
        self.pending_interrupts.append((self.ST0_SEEK_END | drive, 0))
        self._clear_command_phase()
        self._raise_interrupt()

    def _sense_interrupt_status(self) -> None:
        if self.pending_interrupts:
            st0, pcn = self.pending_interrupts.pop(0)
            self.interrupt = bool(self.pending_interrupts)
            self._finish_result([st0, pcn], interrupt=False)
            if self.pending_interrupts:
                self._raise_interrupt()
            return
        self._finish_result([self.ST0_INVALID, 0], interrupt=False)

    def _read_id(self) -> None:
        drive, head = self._drive_from_command(self.command[1])
        media = self.drives[drive]
        if not media.ready:
            self._fail(self.ST0_ABNORMAL | drive | (head << 2), self.ST1_NO_DATA, 0)
            return
        self.selected_drive, self.selected_head = drive, head
        c = media.current_track
        st0 = self.ST0_NORMAL | drive | (head << 2)
        self._finish_result(
            [st0, 0, 0, c, head, 1, self._size_code(media.sector_size)], interrupt=True
        )

    def _start_format(self) -> None:
        if len(self.command) != 6:
            raise ValueError("incomplete FORMAT TRACK")
        unit_head = self.command[1]
        drive, head = self._drive_from_command(unit_head)
        n, sc, fill = self.command[2], self.command[3], self.command[5]
        length = self.sector_length(n, 0)
        if not self.drives[drive].ready:
            self._fail(self.ST0_ABNORMAL | drive | (head << 2), self.ST1_NO_DATA, 0)
            return
        if self.drives[drive].write_protected:
            self._fail(self.ST0_ABNORMAL | drive | (head << 2), self.ST1_NOT_WRITABLE, 0)
            return
        self.selected_drive, self.selected_head = drive, head
        self.transfer = bytearray(sc * 4)
        self.transfer_index = 0
        self.transfer_write = True
        self.transfer_kind = "format"
        self.transfer_targets = []
        self._format_sector_count = sc
        self._format_length = length
        self._format_fill = fill
        self._clear_command_phase()
        self._set_drq(True)

    def _seek(self) -> None:
        if len(self.command) != 3:
            raise ValueError("incomplete SEEK")
        drive, head = self._drive_from_command(self.command[1])
        target = self.command[2]
        media = self.drives[drive]
        if not media.ready:
            self.pending_interrupts.append(
                (self.ST0_ABNORMAL | drive | (head << 2) | self.ST0_NOT_READY, media.current_track)
            )
        else:
            media.current_track = min(max(target, 0), media.tracks - 1)
            self.pending_interrupts.append(
                (self.ST0_SEEK_END | drive | (head << 2), media.current_track)
            )
        self.selected_drive, self.selected_head = drive, head
        self._clear_command_phase()
        self._raise_interrupt()

    def reset(self) -> None:
        self.command.clear()
        self.expected_command_bytes = 0
        self.result.clear()
        self.transfer.clear()
        self.transfer_index = 0
        self.transfer_write = False
        self.transfer_kind = ""
        self.transfer_targets = []
        self.transfer_target_index = 0
        self.interrupt = False
        self.pending_interrupts.clear()
        self.selected_drive = 0
        self.selected_head = 0
        self._set_drq(False)

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "drives": [drive.save_state() for drive in self.drives],
            "command": bytes(self.command),
            "expected_command_bytes": self.expected_command_bytes,
            "result": bytes(self.result),
            "transfer": bytes(self.transfer),
            "transfer_index": self.transfer_index,
            "transfer_write": self.transfer_write,
            "transfer_kind": self.transfer_kind,
            "transfer_targets": list(self.transfer_targets),
            "selected_drive": self.selected_drive,
            "selected_head": self.selected_head,
            "interrupt": self.interrupt,
            "drq": self.drq,
            "pending_interrupts": list(self.pending_interrupts),
            "last_status": self.last_status,
            "specify_srt": self.specify_srt,
            "specify_hut": self.specify_hut,
            "specify_hlt": self.specify_hlt,
            "specify_nd": self.specify_nd,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state.get("clock_hz", self.SPECIFY_REFERENCE_CLOCK_HZ))
        if self.clock_hz <= 0:
            raise ValueError("8272 clock_hz must be positive")
        drives = state.get("drives", [])
        if len(drives) != 4:
            raise ValueError("8272 state must contain four drives")
        for drive, drive_state in zip(self.drives, drives):
            drive.load_state(drive_state)
        self.command = bytearray(state.get("command", b""))
        self.expected_command_bytes = int(state.get("expected_command_bytes", 0))
        self.result = bytearray(state.get("result", b""))
        self.transfer = bytearray(state.get("transfer", b""))
        self.transfer_index = int(state.get("transfer_index", 0))
        self.transfer_write = bool(state.get("transfer_write", False))
        self.transfer_kind = str(state.get("transfer_kind", ""))
        self.transfer_targets = [tuple(target) for target in state.get("transfer_targets", [])]
        self.selected_drive = int(state.get("selected_drive", 0)) & 3
        self.selected_head = int(state.get("selected_head", 0)) & 1
        self.interrupt = bool(state.get("interrupt", False))
        self.drq = bool(state.get("drq", False))
        self.pending_interrupts = [tuple(item) for item in state.get("pending_interrupts", [])]
        self.last_status = tuple(state.get("last_status", (0, 0, 0)))
        self.specify_srt = int(state.get("specify_srt", 0))
        self.specify_hut = int(state.get("specify_hut", 0))
        self.specify_hlt = int(state.get("specify_hlt", 0))
        self.specify_nd = bool(state.get("specify_nd", False))


class Intel8272A(Intel8272):
    """Explicit Intel 8272A identity.

    Shares the 15-command logical interface while recording the primary
    Intel 8272A datasheet VCO Sync timing correction: VCO SYNC is not
    held low during the data field when Gap 4A is 00 without an IAM.
    """

    name = "intel-8272a"
    vco_sync_inhibited_in_data_field = False
    vco_sync_timing_mode = "8272a"


class NECuPD765A(Intel8272A):
    """Logical NEC µPD765A compatibility model.

    Contemporary component catalogs identify the µPD765A as a functional
    equivalent/replacement associated with the Intel 8272 family.  This class
    deliberately shares the documented command/result model without asserting
    electrical or undocumented silicon identity.
    """

    name = "nec-upd765a"


class Intel8272IOAdapter(Device):
    """Map the 8272 into its two-register CPU I/O interface."""

    def __init__(self, device: Intel8272, base_port: int) -> None:
        if not 0 <= base_port <= 0xFE:
            raise ValueError("8272 I/O base must leave room for two ports")
        self.device = device
        self.base_port = base_port

    def read(self, port: int) -> int:
        return self.device.read(port - self.base_port)

    def peek(self, port: int = 0) -> int:
        return self.device.peek(port - self.base_port)

    def write(self, port: int, value: int) -> None:
        self.device.write(port - self.base_port, value)

    def reset(self) -> None:
        self.device.reset()

    def save_state(self) -> dict[str, Any]:
        return {"base_port": self.base_port, "device": self.device.save_state()}

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state.get("base_port", self.base_port)) != self.base_port:
            raise ValueError("8272 I/O base differs from saved state")
        self.device.load_state(state["device"])
