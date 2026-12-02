# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class Intel8228(Device):
    """Functional pin-level model of the Intel 8228 system controller/bus driver.

    The 8228 latches the 8080 status word on STSTB and combines it with DBIN,
    WR and HLDA to generate the active-low system control signals.  The model
    represents logical bus direction/enable and control decoding; it does not
    model TTL propagation delay or electrical bus contention.
    """

    name = "8228"

    STATUS_INTA = 0x01
    STATUS_WRITE = 0x02
    STATUS_STACK = 0x04
    STATUS_HALT = 0x08
    STATUS_OUTPUT = 0x10
    STATUS_M1 = 0x20
    STATUS_INPUT = 0x40
    STATUS_MEMR = 0x80

    def __init__(self, *, rst7_vector: bool = False):
        self.rst7_vector = bool(rst7_vector)
        self.status_word = 0
        self.cpu_data = 0
        self.system_data = 0
        self.dbin = False
        self.wr = True
        self.hlda = False
        self.busen = False
        self.ststb = True
        self.reset()

    @property
    def system_bus_enabled(self) -> bool:
        return not self.busen

    @property
    def cpu_bus_drive(self) -> int | None:
        if not self.system_bus_enabled or self.hlda:
            return None
        if self.dbin:
            return None
        return self.cpu_data

    @property
    def system_bus_drive(self) -> int | None:
        if not self.system_bus_enabled or self.hlda:
            return None
        if self.dbin:
            return self.system_data
        return self.cpu_data

    @property
    def memr(self) -> bool:
        return not self._read_cycle or self.hlda or not self.system_bus_enabled

    @property
    def memw(self) -> bool:
        return not self._write_cycle or not self.system_bus_enabled

    @property
    def ior(self) -> bool:
        return not self._io_read_cycle or self.hlda or not self.system_bus_enabled

    @property
    def iow(self) -> bool:
        return not self._io_write_cycle or not self.system_bus_enabled

    @property
    def inta(self) -> bool:
        return not self._interrupt_cycle or self.hlda or not self.system_bus_enabled

    @property
    def _read_cycle(self) -> bool:
        return bool(self.status_word & self.STATUS_MEMR) and bool(self.dbin)

    @property
    def _write_cycle(self) -> bool:
        return bool(self.status_word & self.STATUS_WRITE) and not self.dbin and not self.wr

    @property
    def _io_read_cycle(self) -> bool:
        return bool(self.status_word & self.STATUS_INPUT) and bool(self.dbin)

    @property
    def _io_write_cycle(self) -> bool:
        return bool(self.status_word & self.STATUS_OUTPUT) and not self.dbin and not self.wr

    @property
    def _interrupt_cycle(self) -> bool:
        return bool(self.status_word & self.STATUS_INTA) and bool(self.dbin)

    @property
    def rst7_drive(self) -> int | None:
        if (
            not self.rst7_vector
            or not self._interrupt_cycle
            or self.hlda
            or not self.system_bus_enabled
        ):
            return None
        return 0xFF

    def latch_status(self, status: int) -> None:
        self.status_word = int(status) & 0xFF
        self.ststb = True

    def set_ststb(self, active: bool, status: int | None = None) -> None:
        """Set STSTB; a low assertion captures the supplied/current CPU status."""
        active = bool(active)
        if not active and self.ststb:
            if status is not None:
                self.latch_status(status)
            self.ststb = False
        elif active and not self.ststb:
            self.ststb = True

    def set_cpu_data(self, value: int) -> None:
        self.cpu_data = int(value) & 0xFF

    def set_system_data(self, value: int) -> None:
        self.system_data = int(value) & 0xFF

    def set_control_inputs(
        self,
        *,
        dbin: bool | None = None,
        wr: bool | None = None,
        hlda: bool | None = None,
        busen: bool | None = None,
    ) -> None:
        if dbin is not None:
            self.dbin = bool(dbin)
        if wr is not None:
            self.wr = bool(wr)
        if hlda is not None:
            self.hlda = bool(hlda)
        if busen is not None:
            self.busen = bool(busen)

    def outputs(self) -> dict[str, bool | int | None]:
        return {
            "memr": self.memr,
            "memw": self.memw,
            "ior": self.ior,
            "iow": self.iow,
            "inta": self.inta,
            "system_bus_enabled": self.system_bus_enabled,
            "cpu_bus_drive": self.cpu_bus_drive,
            "system_bus_drive": self.system_bus_drive,
            "rst7_drive": self.rst7_drive,
        }

    def peek(self, selector: int = 0) -> int:
        values = (
            self.status_word,
            self.cpu_data,
            self.system_data,
            int(self.memr),
            int(self.memw),
            int(self.ior),
            int(self.iow),
            int(self.inta),
            int(self.system_bus_enabled),
        )
        if not 0 <= int(selector) < len(values):
            raise ValueError("8228 peek selector must be 0..8")
        return values[int(selector)]

    def reset(self) -> None:
        self.status_word = 0
        self.cpu_data = 0
        self.system_data = 0
        self.dbin = False
        self.wr = True
        self.hlda = False
        self.busen = False
        self.ststb = True

    def save_state(self) -> dict[str, Any]:
        return {
            "rst7_vector": self.rst7_vector,
            "status_word": self.status_word,
            "cpu_data": self.cpu_data,
            "system_data": self.system_data,
            "dbin": self.dbin,
            "wr": self.wr,
            "hlda": self.hlda,
            "busen": self.busen,
            "ststb": self.ststb,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.rst7_vector = bool(state.get("rst7_vector", False))
        self.status_word = int(state.get("status_word", 0)) & 0xFF
        self.cpu_data = int(state.get("cpu_data", 0)) & 0xFF
        self.system_data = int(state.get("system_data", 0)) & 0xFF
        self.set_control_inputs(
            dbin=state.get("dbin", False),
            wr=state.get("wr", True),
            hlda=state.get("hlda", False),
            busen=state.get("busen", False),
        )
        self.ststb = bool(state.get("ststb", True))


class Intel8238(Intel8228):
    """Intel 8238 variant with advanced MEMW/IOW timing semantics."""

    name = "8238"
    advanced_writes = True

    @property
    def memw(self) -> bool:
        return (
            not (bool(self.status_word & self.STATUS_WRITE) and self.system_bus_enabled)
            or self.hlda
        )

    @property
    def iow(self) -> bool:
        return (
            not (bool(self.status_word & self.STATUS_OUTPUT) and self.system_bus_enabled)
            or self.hlda
        )
