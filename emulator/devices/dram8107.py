# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class Intel8107A(Device):
    """Logical Intel 8107A 4096 x 1-bit dynamic RAM.

    The model covers the externally visible memory behavior needed when
    reconstructing an early Intel 8210/8107A memory boundary.  It models the
    12-bit address space, DIN/DOUT, WE, CS, the high-voltage CE input as a
    logical enable, and the documented 64-row / 2 ms refresh requirement.
    It does not model the analog +12 V CE waveform, internal transistor
    physics, or an undocumented exact cycle-time limit.
    """

    name = "intel-8107a"
    WORDS = 4096
    ADDRESS_BITS = 12
    ROW_BITS = 6
    ROWS = 64
    ACCESS_TIME_NS_MAX = 420
    REFRESH_PERIOD_NS = 2_000_000

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._memory = bytearray(self.WORDS)
        self.address = 0
        self.data_in = False
        self.data_out = False
        self.write_enable = False
        self.chip_select = False
        self.chip_enable = False
        self._refresh_rows = set()
        self._refresh_elapsed_ns = 0
        self._refresh_row_last_ns = [0] * self.ROWS

    def set_address(self, address: int) -> None:
        self.address = int(address) & (self.WORDS - 1)

    def set_controls(
        self,
        *,
        chip_select: bool | None = None,
        chip_enable: bool | None = None,
        write_enable: bool | None = None,
        data_in: bool | None = None,
    ) -> None:
        if chip_select is not None:
            self.chip_select = bool(chip_select)
        if chip_enable is not None:
            self.chip_enable = bool(chip_enable)
        if write_enable is not None:
            self.write_enable = bool(write_enable)
        if data_in is not None:
            self.data_in = bool(data_in)

    @property
    def selected(self) -> bool:
        return self.chip_select and self.chip_enable

    @property
    def refresh_complete(self) -> bool:
        return len(self._refresh_rows) == self.ROWS

    @property
    def refresh_rows(self) -> tuple[int, ...]:
        return tuple(sorted(self._refresh_rows))

    def read(self, address: int | None = None) -> int:
        if address is not None:
            self.set_address(address)
        if not self.selected or self.write_enable:
            self.data_out = False
            raise RuntimeError("8107A read requires selected read controls")
        self.data_out = bool(self._memory[self.address])
        self._refresh_row(self.address & (self.ROWS - 1))
        return int(self.data_out)

    def write(self, value: bool | int, address: int | None = None) -> None:
        if address is not None:
            self.set_address(address)
        if not self.selected or not self.write_enable:
            raise RuntimeError("8107A write requires selected write controls")
        self.data_in = bool(value)
        self._memory[self.address] = int(self.data_in)
        self.data_out = False
        self._refresh_row(self.address & (self.ROWS - 1))

    def refresh_address(self, address: int) -> None:
        """Perform a row-refresh cycle using the 8107A refresh address.

        Intel documents A0-A5 as the refresh-address inputs; the remaining
        address bits do not select a refresh row.
        """
        self.refresh(int(address) & (self.ROWS - 1))

    @property
    def expired_refresh_rows(self) -> tuple[int, ...]:
        """Rows whose two-millisecond refresh interval has elapsed."""
        return tuple(
            row
            for row, last in enumerate(self._refresh_row_last_ns)
            if self._refresh_elapsed_ns - last >= self.REFRESH_PERIOD_NS
        )

    def refresh(self, row: int) -> None:
        row = int(row)
        if not 0 <= row < self.ROWS:
            raise ValueError("8107A refresh row must be 0..63")
        self._refresh_row(row)

    def tick(self, nanoseconds: int | float) -> None:
        elapsed = int(nanoseconds)
        if elapsed < 0:
            raise ValueError("8107A tick interval must not be negative")
        self._refresh_elapsed_ns += elapsed
        self._refresh_rows = {
            row
            for row, last in enumerate(self._refresh_row_last_ns)
            if self._refresh_elapsed_ns - last < self.REFRESH_PERIOD_NS
        }

    def peek(self, address: int) -> int:
        return self._memory[int(address) & (self.WORDS - 1)]

    def timing_metadata(self) -> dict[str, int]:
        return {
            "access_time_ns_max": self.ACCESS_TIME_NS_MAX,
            "refresh_period_ns": self.REFRESH_PERIOD_NS,
            "refresh_rows": self.ROWS,
        }

    def _refresh_row(self, row: int) -> None:
        row = int(row)
        self._refresh_rows.add(row)
        self._refresh_row_last_ns[row] = self._refresh_elapsed_ns

    def save_state(self) -> dict[str, Any]:
        return {
            "memory": bytes(self._memory),
            "address": self.address,
            "data_in": self.data_in,
            "data_out": self.data_out,
            "write_enable": self.write_enable,
            "chip_select": self.chip_select,
            "chip_enable": self.chip_enable,
            "refresh_rows": tuple(self._refresh_rows),
            "refresh_elapsed_ns": self._refresh_elapsed_ns,
            "refresh_row_last_ns": tuple(self._refresh_row_last_ns),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        memory = bytes(state["memory"])
        if len(memory) != self.WORDS:
            raise ValueError("8107A state memory size does not match device")
        self._memory[:] = memory
        self.address = int(state["address"]) & (self.WORDS - 1)
        self.data_in = bool(state["data_in"])
        self.data_out = bool(state["data_out"])
        self.write_enable = bool(state["write_enable"])
        self.chip_select = bool(state["chip_select"])
        self.chip_enable = bool(state["chip_enable"])
        rows = {int(row) for row in state.get("refresh_rows", ())}
        if not rows.issubset(set(range(self.ROWS))):
            raise ValueError("8107A state contains an invalid refresh row")
        self._refresh_rows = rows
        self._refresh_elapsed_ns = int(state.get("refresh_elapsed_ns", 0))
        last = [int(value) for value in state.get("refresh_row_last_ns", ())]
        if last and len(last) != self.ROWS:
            raise ValueError("8107A state refresh timestamp count does not match device")
        self._refresh_row_last_ns = last if last else [0] * self.ROWS
