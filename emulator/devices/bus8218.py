# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class Intel8218(Device):
    """Functional model of the Intel 8218 MCS-80 Multibus controller.

    The 8218 arbitrates ownership of a shared Multibus for an 8080-family
    master, then generates the memory/I/O command outputs and local address/
    data enable and read-direction controls.  The model is deliberately a
    logical bus-boundary model: it does not model TTL propagation delays,
    electrical contention, or the analog RC delay-adjust network.

    The 8218 accepts four decoded transfer requests (MRDR, MWTR, IORR and
    IOWR) plus ANYR.  BCR1/BCR2 select whether the master requests the bus;
    BCR2 is active-low on the 8218.  RSTB latches the bus-control request.
    """

    name = "intel-8218"

    AC_TIMING_NS = {
        "bus_clock_cycle_min": 100,
        "bus_clock_pulse_width_min": 35,
        "rstb_to_bclk_setup_min": 25,
        "bcr_to_rstb_setup_min": 15,
        "bcr_to_rstb_hold_min": 15,
        "bclk_to_breq_max": 35,
        "bprn_to_bclk_setup_min": 23,
        "bprn_to_bpro_max": 30,
        "bclk_to_busy_max": 55,
        "request_to_anyr_max": 30,
        "xstr_to_xcv_max": 40,
        "xstr_to_control_min": 50,
        "xstr_to_control_max": 200,
        "xcp_to_control_min": 50,
        "xcp_to_control_max": 70,
        "xcp_to_rdd_min": 25,
        "xcp_to_rdd_max": 70,
        "xstr_pulse_width_min": 30,
        "xcp_pulse_width_min": 35,
        "rstb_negative_pulse_width_min": 30,
    }

    @property
    def timing_ns(self) -> dict[str, int]:
        return dict(self.AC_TIMING_NS)

    def __init__(self) -> None:
        self.reset()

    @property
    def bus_request_active(self) -> bool:
        return self._bcr1_active and self._bcr2_active

    @property
    def bus_owned(self) -> bool:
        return self._bus_owned

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def address_data_enable(self) -> bool:
        return self._bus_owned

    @property
    def read_data(self) -> bool:
        return self._transfer_kind in {"memory_read", "io_read"} and self._transfer_active

    @property
    def transfer_active(self) -> bool:
        return self._transfer_active

    @property
    def transfer_in_progress(self) -> bool:
        return self._transfer_active

    @property
    def memory_read(self) -> bool:
        return self._transfer_active and self._transfer_kind == "memory_read"

    @property
    def memory_write(self) -> bool:
        return self._transfer_active and self._transfer_kind == "memory_write"

    @property
    def io_read(self) -> bool:
        return self._transfer_active and self._transfer_kind == "io_read"

    @property
    def io_write(self) -> bool:
        return self._transfer_active and self._transfer_kind == "io_write"

    @property
    def bpro(self) -> bool:
        """Return the logical BPRO level (False is the asserted priority)."""
        return self._bpro

    @property
    def breq_output(self) -> bool:
        """Return the raw active-low BREQ output level."""
        return self._breq_output

    @property
    def xcv(self) -> bool:
        """Return the logical data-transfer indication."""
        return self._transfer_active

    def set_bus_inputs(
        self,
        *,
        bclk: bool | None = None,
        bprn: bool | None = None,
        breq: bool | None = None,
        busy: bool | None = None,
        init: bool | None = None,
        ovrd: bool | None = None,
    ) -> None:
        """Set raw active-low Multibus input levels.

        ``bprn``, ``breq`` and ``busy`` use their Multibus active-low levels;
        ``init`` and ``ovrd`` are active-low/active-low respectively.  BCLK is
        sampled by :meth:`clock_falling_edge` rather than continuously.
        """
        if bclk is not None:
            self.bclk = bool(bclk)
        if bprn is not None:
            self.bprn = bool(bprn)
        if breq is not None:
            self.breq = bool(breq)
        if busy is not None:
            self.external_busy = bool(busy)
        if init is not None:
            self.init = bool(init)
            if not self.init:
                self.reset()
        if ovrd is not None:
            self.ovrd = bool(ovrd)

    def set_bus_control_requests(
        self, *, bcr1: bool | None = None, bcr2: bool | None = None
    ) -> None:
        """Set raw BCR1/BCR2 input levels before the request strobe."""
        if bcr1 is not None:
            self.bcr1 = bool(bcr1)
        if bcr2 is not None:
            self.bcr2 = bool(bcr2)

    def request_strobe(self, active: bool = True) -> None:
        """Latch BCR1/BCR2 on an asserted request-strobe edge.

        The 8218 RSTB input is active-low.  Passing ``True`` performs the
        logical latch operation without requiring a separate pin-level pulse.
        """
        if not active:
            return
        self._bcr1_active = self.bcr1
        self._bcr2_active = not self.bcr2
        self._request_latched = True
        self._acquire_edges_remaining = 2
        self._breq_output = False
        self._bpro = False

    def set_transfer_requests(
        self,
        *,
        memory_read: bool = False,
        memory_write: bool = False,
        io_read: bool = False,
        io_write: bool = False,
    ) -> None:
        requests = [bool(memory_read), bool(memory_write), bool(io_read), bool(io_write)]
        if sum(requests) > 1:
            raise ValueError("8218 transfer requests are mutually exclusive")
        self._request_kind = (
            "memory_read"
            if memory_read
            else "memory_write"
            if memory_write
            else "io_read"
            if io_read
            else "io_write"
            if io_write
            else None
        )

    def clock_falling_edge(self) -> None:
        """Advance arbitration by one negative BCLK edge."""
        if not self._request_latched or not self.bus_request_active:
            return
        if self._bus_owned:
            if self._release_pending and not self.ovrd:
                self._release_bus()
            return
        if not self.external_busy or not self.breq or self.bprn:
            self._acquire_edges_remaining = 2
            return
        if self._acquire_edges_remaining > 1:
            self._acquire_edges_remaining -= 1
            return
        self._acquire_bus()

    def transfer_start(self, kind: str | None = None) -> None:
        """Start one bus transfer after bus ownership has been acquired."""
        if not self._bus_owned:
            raise RuntimeError("8218 cannot start a transfer without bus ownership")
        if kind is not None:
            if kind not in {"memory_read", "memory_write", "io_read", "io_write"}:
                raise ValueError("invalid 8218 transfer kind")
            self._request_kind = kind
        if self._request_kind is None:
            raise RuntimeError("8218 has no decoded transfer request")
        self.transfer_start_request()

    def transfer_complete(self) -> None:
        """Complete the current transfer and schedule bus release if required."""
        if not self._transfer_active:
            return
        self.transfer_complete_pulse()

    def force_release(self) -> None:
        """Release the bus at a logical boundary, as used by reset/HALT logic."""
        self._release_bus()

    def outputs(self) -> dict[str, bool]:
        return {
            "bpro": self.bpro,
            "breq": self.breq_output,
            "busy": self.busy,
            "aden": self.address_data_enable,
            "rdd": self.read_data,
            "xcv": self.xcv,
            "mrdc": self.memory_read,
            "mwtc": self.memory_write,
            "iorc": self.io_read,
            "iowc": self.io_write,
        }

    def peek(self, selector: int = 0) -> int:
        values = (
            int(self.bus_owned),
            int(self.bus_request_active),
            int(self._transfer_active),
            int(self.read_data),
            int(self.memory_read),
            int(self.memory_write),
            int(self.io_read),
            int(self.io_write),
            int(self.bpro),
            int(self.xcv),
        )
        if not 0 <= int(selector) < len(values):
            raise ValueError("8218 peek selector must be 0..9")
        return values[int(selector)]

    def reset(self) -> None:
        self.bclk = True
        self.bprn = True
        self.breq = True
        self.external_busy = True
        self.init = True
        self.ovrd = False
        self.bcr1 = False
        self.bcr2 = True
        self._bcr1_active = False
        self._bcr2_active = False
        self._request_latched = False
        self._request_kind: str | None = None
        self._transfer_kind: str | None = None
        self._transfer_active = False
        self._release_pending = False
        self._bus_owned = False
        self._busy = False
        self._bpro = True
        self._breq_output = True
        self._acquire_edges_remaining = 2
        self._xstr_active = False
        self._xcp_active = False

    def transfer_start_request(self, kind: str | None = None) -> None:
        """Assert the documented XSTR transfer-start boundary."""
        if kind is not None:
            if kind not in {"memory_read", "memory_write", "io_read", "io_write"}:
                raise ValueError("invalid 8218 transfer kind")
            self._request_kind = kind
        if not self._bus_owned:
            raise RuntimeError("8218 cannot start XSTR without bus ownership")
        if self._request_kind is None:
            raise RuntimeError("8218 has no decoded transfer request")
        self._xstr_active = True
        self._transfer_active = True
        self._transfer_kind = self._request_kind
        self._release_pending = False

    def transfer_complete_pulse(self) -> None:
        """Apply the documented negative-going XCP transfer-complete boundary."""
        if not self._transfer_active:
            return
        self._xcp_active = True
        self._transfer_active = False
        self._transfer_kind = None
        self._release_pending = not self.ovrd
        self._xcp_active = False
        self._xstr_active = False

    @property
    def xstr_active(self) -> bool:
        return self._xstr_active

    @property
    def xcp_active(self) -> bool:
        return self._xcp_active

    def _acquire_bus(self) -> None:
        self._bus_owned = True
        self._busy = True
        self._bpro = False
        self._breq_output = False

    def _release_bus(self) -> None:
        self._transfer_active = False
        self._transfer_kind = None
        self._release_pending = False
        self._bus_owned = False
        self._busy = False
        self._request_latched = False
        self._bcr1_active = False
        self._bcr2_active = False
        self._breq_output = True
        self._bpro = True

    def save_state(self) -> dict[str, Any]:
        return {
            "bclk": self.bclk,
            "bprn": self.bprn,
            "breq": self.breq,
            "external_busy": self.external_busy,
            "init": self.init,
            "ovrd": self.ovrd,
            "bcr1": self.bcr1,
            "bcr2": self.bcr2,
            "bcr1_active": self._bcr1_active,
            "bcr2_active": self._bcr2_active,
            "request_latched": self._request_latched,
            "request_kind": self._request_kind,
            "transfer_kind": self._transfer_kind,
            "transfer_active": self._transfer_active,
            "release_pending": self._release_pending,
            "bus_owned": self._bus_owned,
            "busy": self._busy,
            "bpro": self._bpro,
            "breq_output": self._breq_output,
            "acquire_edges_remaining": self._acquire_edges_remaining,
            "xstr_active": self._xstr_active,
            "xcp_active": self._xcp_active,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.bclk = bool(state.get("bclk", True))
        self.bprn = bool(state.get("bprn", True))
        self.breq = bool(state.get("breq", True))
        self.external_busy = bool(state.get("external_busy", True))
        self.init = bool(state.get("init", True))
        self.ovrd = bool(state.get("ovrd", False))
        self.bcr1 = bool(state.get("bcr1", False))
        self.bcr2 = bool(state.get("bcr2", True))
        self._bcr1_active = bool(state.get("bcr1_active", False))
        self._bcr2_active = bool(state.get("bcr2_active", False))
        self._request_latched = bool(state.get("request_latched", False))
        self._request_kind = state.get("request_kind")
        self._transfer_kind = state.get("transfer_kind")
        self._transfer_active = bool(state.get("transfer_active", False))
        self._release_pending = bool(state.get("release_pending", False))
        self._bus_owned = bool(state.get("bus_owned", False))
        self._busy = bool(state.get("busy", False))
        self._bpro = bool(state.get("bpro", True))
        self._breq_output = bool(state.get("breq_output", True))
        self._acquire_edges_remaining = int(state.get("acquire_edges_remaining", 2))
        self._xstr_active = bool(state.get("xstr_active", False))
        self._xcp_active = bool(state.get("xcp_active", False))


class Intel8219(Intel8218):
    """Functional model of the Intel 8219 MCS-85 Multibus controller.

    The 8219 replaces the 8218's four decoded request inputs with the 8085
    WR/RD/IO/M control inputs.  BCR2 is active-high on the 8219 and RSTB is a
    negative-edge request latch.  The logical arbitration and transfer model
    is shared with :class:`Intel8218`.
    """

    name = "intel-8219"

    def __init__(self) -> None:
        self.wr = True
        self.rd = True
        self.io_m = False
        super().__init__()

    def set_cpu_controls(
        self, *, wr: bool | None = None, rd: bool | None = None, io_m: bool | None = None
    ) -> None:
        if wr is not None:
            self.wr = bool(wr)
        if rd is not None:
            self.rd = bool(rd)
        if io_m is not None:
            self.io_m = bool(io_m)

    def set_bus_control_requests(
        self, *, bcr1: bool | None = None, bcr2: bool | None = None
    ) -> None:
        if bcr1 is not None:
            self.bcr1 = bool(bcr1)
        if bcr2 is not None:
            self.bcr2 = bool(bcr2)

    def request_strobe(self, active: bool = True) -> None:
        if not active:
            return
        self._bcr1_active = self.bcr1
        self._bcr2_active = self.bcr2
        self._request_latched = True
        self._acquire_edges_remaining = 2
        self._breq_output = False
        self._bpro = False

    def set_transfer_requests(
        self,
        *,
        memory_read: bool = False,
        memory_write: bool = False,
        io_read: bool = False,
        io_write: bool = False,
    ) -> None:
        if any((memory_read, memory_write, io_read, io_write)):
            raise ValueError("8219 transfer requests are derived from WR/RD/IO/M")
        self._request_kind = self._decode_transfer_kind()

    def transfer_start(self, kind: str | None = None) -> None:
        if kind is not None:
            if kind != self._decode_transfer_kind():
                raise ValueError("8219 transfer kind does not match WR/RD/IO/M")
        self._request_kind = self._decode_transfer_kind()
        super().transfer_start()

    def transfer_start_request(self, kind: str | None = None) -> None:
        decoded = self._decode_transfer_kind()
        if kind is not None and kind != decoded:
            raise ValueError("8219 transfer kind does not match WR/RD/IO/M")
        self._request_kind = decoded
        super().transfer_start_request()

    def _decode_transfer_kind(self) -> str | None:
        if not self.rd and self.wr:
            return "io_read" if self.io_m else "memory_read"
        if not self.wr and self.rd:
            return "io_write" if self.io_m else "memory_write"
        return None

    def reset(self) -> None:
        super().reset()
        self.wr = True
        self.rd = True
        self.io_m = False

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        state.update({"wr": self.wr, "rd": self.rd, "io_m": self.io_m})
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        self.wr = bool(state.get("wr", True))
        self.rd = bool(state.get("rd", True))
        self.io_m = bool(state.get("io_m", False))
