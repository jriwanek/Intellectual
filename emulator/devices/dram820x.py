# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .device import Device
from .ecc8206 import ECCResult, Intel8206


@dataclass
class DRAMCycle:
    kind: str
    address: int
    data: int = 0
    port: str = "A"
    row: int = 0
    column: int = 0


class Intel8202(Device):
    """Functional Intel 8202A-family dynamic RAM controller.

    This is a logical controller boundary model.  It models address
    multiplexing, RAS/CAS/WE sequencing, refresh arbitration, READY/ACK and
    a byte-addressable backing store.  It deliberately does not claim exact
    transistor-level DRAM timing or the electrical behavior of individual
    1-bit DRAMs.
    """

    name = "intel-8202"

    # Intel 1979 Data Catalog, 8202 A.C. Characteristics (11-20/11-21).
    # Values containing tp or tpH are kept as formulas because tp is the
    # selected internal/external clock period and tpH is the external-clock
    # high time; neither should be silently replaced with an assumed value.
    AC_TIMING_FORMULAS = {
        "tp": "40..54",
        "tRC": "10*tp-30..12*tp",
        "tRAH": "tp-10",
        "tASR": "tpH",
        "tCAH": "5*tp",
        "tASC": "tp-35",
        "tRCO": "2*tp-10..2*tp+30",
        "tWCS": "tp-40",
        "tRSH": "5*tp-30",
        "tCAS": "5*tp",
        "tRP": "4*tp-30",
        "tWCH": "5*tp-20",
        "tREF_64": "548*tp..576*tp",
        "tREF_128": "264*tp..288*tp",
        "tCR": "tpH+30..tpH+tp+75",
        "tCC": "tpH+2*tp+25..tpH+3*tp+85",
        "tRFR": "1.5*tp+30..2.5*tp+100",
        "tAS": "0",
        "tCA": "tp+40",
        "tCK": "30",
        "tKCH": "10",
        "tSC": "15",
        "tCX": "5*tp-25..5*tp+20",
        "tACK": "10",
        "tXW": "2*tp-25",
        "tLL": "20",
        "tCHS": "0",
        "tWW": "8..50",
        "tAL": "40",
        "tLA": "2*tp+40",
        "tpL": "15",
        "tpH": "20",
        "tpH_5V": "17",
    }

    def __init__(
        self,
        *,
        memory_size: int = 128 * 1024,
        row_bits: int = 8,
        clock_hz: int = 20_000_000,
        refresh_period_us: float = 15.625,
        refresh_rows: int = 128,
    ) -> None:
        if memory_size <= 0 or memory_size & (memory_size - 1):
            raise ValueError("memory_size must be a positive power of two")
        if not 1 <= row_bits <= 16:
            raise ValueError("row_bits must be between 1 and 16")
        if int(clock_hz) <= 0:
            raise ValueError("clock_hz must be positive")
        if float(refresh_period_us) <= 0:
            raise ValueError("refresh_period_us must be positive")
        if int(refresh_rows) not in {64, 128, 256}:
            raise ValueError("refresh_rows must be 64, 128 or 256")
        self.memory_size = memory_size
        self.row_bits = row_bits
        self.clock_hz = int(clock_hz)
        self.refresh_period_us = float(refresh_period_us)
        self.refresh_rows = int(refresh_rows)
        self.advanced_read_mode = False
        self.column_bits = max(1, (memory_size.bit_length() - 1) - row_bits)
        self.reset()

    @property
    def timing_ns(self) -> dict[str, int | float | tuple[float, float] | str]:
        """Return the documented 8202 A.C. timing at the configured clock.

        The catalog defines several limits in terms of tp and tpH.  The
        configured clock determines tp; external-clock high time is not
        guessed, so entries depending on tpH remain formula strings.
        """
        tp = 1_000_000_000.0 / self.clock_hz
        if not 40.0 <= tp <= 54.0:
            raise ValueError(
                "8202 configured clock period is outside the documented 40..54 ns tp range"
            )
        return {
            "tp": tp,
            "tRC": (10 * tp - 30, 12 * tp),
            "tRAH": tp - 10,
            "tASR": "tpH",
            "tCAH": 5 * tp,
            "tASC": tp - 35,
            "tRCO": (2 * tp - 10, 2 * tp + 30),
            "tWCS": tp - 40,
            "tRSH": 5 * tp - 30,
            "tCAS": 5 * tp,
            "tRP": 4 * tp - 30,
            "tWCH": 5 * tp - 20,
            "tREF_64": (548 * tp, 576 * tp),
            "tREF_128": (264 * tp, 288 * tp),
            "tCR": "tpH+30..tpH+tp+75",
            "tCC": "tpH+2*tp+25..tpH+3*tp+85",
            "tRFR": (1.5 * tp + 30, 2.5 * tp + 100),
            "tAS": 0,
            "tCA": tp + 40,
            "tCK": 30,
            "tKCH": 10,
            "tSC": 15,
            "tCX": (5 * tp - 25, 5 * tp + 20),
            "tACK": 10,
            "tXW": 2 * tp - 25,
            "tLL": 20,
            "tCHS": 0,
            "tWW": (8, 50),
            "tAL": 40,
            "tLA": 2 * tp + 40,
            "tpL": 15,
            "tpH": 20,
            "tpH_5V": 17,
        }

    @property
    def row_address(self) -> int:
        return self._row_address

    @property
    def column_address(self) -> int:
        return self._column_address

    @property
    def address_bus(self) -> int:
        return self._multiplexed_address

    @property
    def ras(self) -> bool:
        return self._ras

    @property
    def cas(self) -> bool:
        return self._cas

    @property
    def write_enable(self) -> bool:
        return self._we

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def acknowledge(self) -> bool:
        return self._ack

    @property
    def refresh_pending(self) -> bool:
        return self._refresh_pending

    @property
    def refresh_count(self) -> int:
        return self._refresh_count

    @property
    def cycle(self) -> DRAMCycle | None:
        return self._cycle

    def set_address(self, address: int) -> None:
        self._address = int(address) % self.memory_size

    def request_read(self, address: int) -> None:
        self._request("read", address)

    def request_write(self, address: int, data: int) -> None:
        self._request("write", address, data)

    def request_refresh(self, *, external: bool = True) -> None:
        """Request a refresh cycle through REFRQ/ALE.

        Intel documents a special Advanced Read mode in which REFRQ/ALE is
        repurposed as ALE and transparent/hidden refresh is unavailable.
        """
        if self.advanced_read_mode and external:
            return
        self._refresh_pending = True
        self._external_refresh = bool(external)

    def set_advanced_read_mode(self, enabled: bool) -> None:
        """Select the documented 8202 Advanced Read interface mode."""
        self.advanced_read_mode = bool(enabled)

    def sample_advanced_read_ale(self, s1: bool) -> bool:
        """Sample 8085 S1 at the falling edge of ALE in Advanced Read mode.

        Intel documents REFRQ/ALE as the 8085 ALE input in this mode and
        states that a read cycle is requested when S1 is high at the falling
        edge of ALE.  This models that logical interface boundary; it does
        not attempt to reproduce the electrical ALE waveform.
        """
        if not self.advanced_read_mode:
            raise RuntimeError("8202 Advanced Read ALE sampling requires Advanced Read mode")
        if bool(s1):
            if self._cycle is not None:
                raise RuntimeError("8202 cycle already active")
            self.request_read(self._address)
            return True
        return False

    def cycle_timing(
        self, *, external_clock_high_ns: float | None = None
    ) -> dict[str, float | tuple[float, float]]:
        """Return the timing boundaries needed to reconstruct one access cycle.

        This is a logical timing reconstruction from Intel's 8202 timing
        diagram and A.C. table.  It does not synthesize analog voltage
        waveforms.  ``tpH``-dependent values require the actual external
        clock high time when one is used.
        """
        timing: dict[str, Any] = self.timing_ns
        tp = float(timing["tp"])
        if external_clock_high_ns is None:
            if self.clock_hz and timing["tp"]:
                tp_h = tp / 2.0
            else:
                tp_h = 0.0
        else:
            tp_h = float(external_clock_high_ns)
            if tp_h <= 0 or tp_h > tp:
                raise ValueError(
                    "8202 external clock high time must be greater than 0 and no greater than tp"
                )
        return {
            "tp": tp,
            "row_address_setup": max(0.0, tp_h),
            "row_address_hold": float(timing["tRAH"]),
            "ras_to_cas": float(timing["tRCO"][0]),
            "column_address_setup": float(timing["tASC"]),
            "cas_width": float(timing["tCAS"]),
            "cas_to_ack": float(timing["tACK"]),
            "ras_precharge": float(timing["tRP"]),
            "read_write_to_ras": (tp_h + 30.0, tp_h + tp + 75.0),
            "read_write_to_cas": (tp_h + 2.0 * tp + 25.0, tp_h + 3.0 * tp + 85.0),
            "xack_width": float(timing["tXW"]),
        }

    @property
    def cycle_edge_order(self) -> tuple[str, ...]:
        """Return the documented normal-cycle signal-edge ordering.

        Intel's timing diagram establishes the ordering of the RAS trailing
        edge but the tabulated tRP value is a minimum precharge interval, not
        an edge-to-edge delay.  The ordering is therefore exposed separately
        from the numerically timestamped subset returned by cycle_waveform().
        """
        return (
            "row_address_valid",
            "RAS_asserted",
            "column_address_valid",
            "CAS_asserted",
            "XACK_asserted",
            "CAS_deasserted",
            "XACK_deasserted",
            "RAS_deasserted",
        )

    def cycle_waveform(
        self, *, external_clock_high_ns: float | None = None
    ) -> tuple[tuple[str, float], ...]:
        """Return the documented logical edge order for a normal memory cycle.

        The catalog's tXW value is the XACK pulse width.  It therefore places
        XACK deassertion after, rather than coincident with, CAS deassertion.
        RAS precharge is a minimum inter-cycle requirement, not a delay from
        CAS deassertion to the RAS trailing edge, so it is reported separately
        by :meth:`cycle_timing` rather than being misrepresented as an edge time.
        """
        t: dict[str, Any] = self.cycle_timing(external_clock_high_ns=external_clock_high_ns)
        cas_asserted = float(t["row_address_setup"]) + float(t["ras_to_cas"])
        cas_deasserted = cas_asserted + float(t["cas_width"])
        xack_asserted = cas_deasserted - float(t["xack_width"])
        return (
            ("row_address_valid", 0.0),
            ("RAS_asserted", float(t["row_address_setup"])),
            ("column_address_valid", float(t["row_address_setup"])),
            ("CAS_asserted", cas_asserted),
            ("XACK_asserted", xack_asserted),
            ("CAS_deasserted", cas_deasserted),
            ("XACK_deasserted", xack_asserted + float(t["xack_width"])),
        )

    def clock(self, cycles: int = 1) -> None:
        for _ in range(max(0, int(cycles))):
            self._clock_once()

    def read_data(self) -> int:
        if self._last_data is None:
            raise RuntimeError("8202 has no completed read data")
        return self._last_data

    def write_data(self, data: int) -> None:
        if self._cycle is None or self._cycle.kind != "write":
            raise RuntimeError("8202 has no active write cycle")
        self._cycle.data = int(data) & 0xFF

    def peek(self, selector: int = 0) -> int:
        values = (
            self._address,
            self._row_address,
            self._column_address,
            int(self._ras),
            int(self._cas),
            int(self._we),
            int(self._ready),
            int(self._ack),
            self._refresh_count,
            int(self._refresh_pending),
            self._last_data if self._last_data is not None else 0,
        )
        if not 0 <= int(selector) < len(values):
            raise ValueError("8202 peek selector out of range")
        return int(values[int(selector)])

    def save_state(self) -> dict[str, Any]:
        return {
            "memory_size": self.memory_size,
            "row_bits": self.row_bits,
            "clock_hz": self.clock_hz,
            "refresh_period_us": self.refresh_period_us,
            "refresh_rows": self.refresh_rows,
            "advanced_read_mode": self.advanced_read_mode,
            "refresh_timer_ns": self._refresh_timer_ns,
            "memory": bytes(self._memory),
            "address": self._address,
            "row_address": self._row_address,
            "column_address": self._column_address,
            "multiplexed_address": self._multiplexed_address,
            "ras": self._ras,
            "cas": self._cas,
            "we": self._we,
            "ready": self._ready,
            "ack": self._ack,
            "refresh_pending": self._refresh_pending,
            "external_refresh": self._external_refresh,
            "refresh_count": self._refresh_count,
            "cycle": None if self._cycle is None else self._cycle.__dict__.copy(),
            "last_data": self._last_data,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        if (
            int(state["memory_size"]) != self.memory_size
            or int(state["row_bits"]) != self.row_bits
            or int(state.get("clock_hz", self.clock_hz)) != self.clock_hz
            or int(state.get("refresh_rows", self.refresh_rows)) != self.refresh_rows
            or abs(
                float(state.get("refresh_period_us", self.refresh_period_us))
                - self.refresh_period_us
            )
            > 1e-12
        ):
            raise ValueError("8202 state geometry does not match controller")
        self._memory[:] = state["memory"]
        self.advanced_read_mode = bool(state.get("advanced_read_mode", False))
        for key in (
            "address",
            "row_address",
            "column_address",
            "multiplexed_address",
            "refresh_count",
        ):
            setattr(self, f"_{key}", int(state[key]))
        for key in ("ras", "cas", "we", "ready", "ack", "refresh_pending", "external_refresh"):
            setattr(self, f"_{key}", bool(state[key]))
        cycle = state.get("cycle")
        self._cycle = None if cycle is None else DRAMCycle(**cycle)
        self._last_data = state.get("last_data")

    def reset(self) -> None:
        self._memory = bytearray(self.memory_size)
        self._address = 0
        self._row_address = 0
        self._column_address = 0
        self._multiplexed_address = 0
        self._ras = True
        self._cas = True
        self._we = True
        self._ready = True
        self._ack = False
        self._refresh_pending = False
        self._external_refresh = False
        self._refresh_timer_ns = 0.0
        self.advanced_read_mode = False
        self._refresh_count = 0
        self._refresh_timer_ns = 0.0
        self._cycle = None
        self._last_data = None

    def _request(self, kind: str, address: int, data: int = 0) -> None:
        if kind not in {"read", "write"}:
            raise ValueError("invalid 8202 cycle")
        if self._cycle is not None:
            raise RuntimeError("8202 cycle already active")
        address = int(address) % self.memory_size
        self._cycle = DRAMCycle(kind, address, int(data) & 0xFF)
        self._ready = False
        self._ack = False
        self._begin_cycle()

    def _begin_cycle(self) -> None:
        assert self._cycle is not None
        self._row_address = self._cycle.address >> self.column_bits
        self._column_address = self._cycle.address & ((1 << self.column_bits) - 1)
        self._multiplexed_address = self._row_address
        self._ras = False

    @property
    def refresh_timer_ns(self) -> float:
        return self._refresh_timer_ns

    @property
    def refresh_period_ns(self) -> float:
        return self.refresh_period_us * 1000.0

    def _clock_once(self) -> None:
        if self._refresh_pending and self._cycle is None:
            self._do_refresh()
            return
        if self._cycle is None:
            self._refresh_timer_ns += 1_000_000_000.0 / self.clock_hz
            if self._refresh_timer_ns >= self.refresh_period_ns:
                self._refresh_pending = True
                self._refresh_timer_ns -= self.refresh_period_ns
            return
        if not self._cas:
            return
        self._multiplexed_address = self._column_address
        self._cas = False
        self._we = self._cycle.kind != "write"
        address = self._cycle.address
        if self._cycle.kind == "write":
            self._memory[address] = self._cycle.data
            self._last_data = None
        else:
            self._last_data = self._memory[address]
        self._cas = True
        self._ras = True
        self._we = True
        self._ready = True
        self._ack = True
        self._cycle = None

    def _do_refresh(self) -> None:
        self._refresh_pending = False
        self._external_refresh = False
        self._ras = False
        self._cas = False
        self._multiplexed_address = self._refresh_count & ((1 << self.row_bits) - 1)
        self._refresh_count = (self._refresh_count + 1) & 0xFFFF
        self._cas = True
        self._ras = True
        self._ready = True
        self._ack = False


class Intel8203(Intel8202):
    """Functional Intel 8203 64K DRAM controller.

    The 8203 adds the 16K/64K DRAM organization used by 2117/2118 and 2164A
    families while retaining the logical multiplexed-address/refresh model.
    """

    name = "intel-8203"

    def __init__(
        self,
        *,
        memory_size: int = 256 * 1024,
        sixteen_kbit: bool = False,
        clock_hz: int = 20_000_000,
        refresh_period_us: float = 15.625,
        refresh_rows: int = 128,
    ) -> None:
        if sixteen_kbit:
            memory_size = min(memory_size, 64 * 1024)
        super().__init__(
            memory_size=memory_size,
            row_bits=8,
            clock_hz=clock_hz,
            refresh_period_us=refresh_period_us,
            refresh_rows=refresh_rows,
        )
        self.sixteen_kbit = bool(sixteen_kbit)

    def reset(self) -> None:
        super().reset()
        self.bank_select = 0

    def set_bank(self, bank: int) -> None:
        self.bank_select = int(bank) & 0xFF

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        state["sixteen_kbit"] = self.sixteen_kbit
        state["bank_select"] = self.bank_select
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        if bool(state.get("sixteen_kbit", self.sixteen_kbit)) != self.sixteen_kbit:
            raise ValueError("8203 density mode does not match controller")
        super().load_state(state)
        self.bank_select = int(state.get("bank_select", 0)) & 0xFF


class Intel8206Cascade(Device):
    """Logical master/slave wiring boundary for cascaded Intel 8206 EDCUs.

    Intel documents one master with one or more slaves.  Each device computes
    its partial parity in parallel; slave PPO outputs feed the master's PPI
    inputs, and the master returns the resulting syndrome to the slaves.
    External XOR levels are required for three, four, or five devices.

    This class intentionally models the documented wiring and signal flow,
    not an invented global parity matrix.  Exact multi-chip syndrome decoding
    remains a separate reconstruction task because Intel's single-chip Table 5
    does not by itself define the complete 32/48/64/80-bit code matrix.
    """

    name = "intel-8206-cascade"

    def __init__(self, *, data_bits: int = 16, chip_count: int = 2, variant: str = "8206") -> None:
        if data_bits not in {8, 16}:
            raise ValueError("cascade data_bits must be 8 or 16")
        if not 2 <= int(chip_count) <= 5:
            raise ValueError("cascade chip_count must be between 2 and 5")
        self.data_bits = int(data_bits)
        self.chip_count = int(chip_count)
        self.variant = str(variant)
        self.chips = [
            Intel8206(data_bits=self.data_bits, variant=self.variant)
            for _ in range(self.chip_count)
        ]
        self.reset()

    @property
    def xor_levels(self) -> int:
        return 0 if self.chip_count <= 2 else 1 if self.chip_count == 3 else 2

    @property
    def slave_count(self) -> int:
        """Return the documented number of slave 8206 devices."""
        return self.chip_count - 1

    def slave_position(self, chip_index: int) -> int:
        """Return the 1-based POS value for a slave device.

        Intel assigns POS0/POS1 values to slave devices 1 through 4. The
        master has no position value.
        """
        self._validate_chip_index(chip_index)
        if chip_index == 0:
            raise ValueError("the master 8206 has no slave position")
        return chip_index

    @property
    def slave_number_inputs(self) -> int:
        """Return the NSL value required by slave number 1.

        Intel routes the total number of slaves to NSL0/NSL1 on slave 1;
        those inputs are unused on the other slaves and on the master.
        """
        return self.slave_count

    def topology(self) -> dict[str, object]:
        """Describe the documented master/slave PPI configuration."""
        return {
            "master_index": 0,
            "slave_count": self.slave_count,
            "slave_positions": tuple(range(1, self.slave_count + 1)),
            "slave_number_inputs": self.slave_number_inputs,
            "external_xor_levels": self.xor_levels,
        }

    @property
    def system_data_bits(self) -> int:
        """Return the documented 16-bit-per-8206 system word width."""
        if self.data_bits != 16:
            raise ValueError("documented multi-chip system widths use 16-bit 8206 devices")
        return self.chip_count * self.data_bits

    @property
    def system_check_bits(self) -> int:
        """Return the documented aggregate check-bit width for this topology."""
        if self.data_bits != 16:
            raise ValueError("documented multi-chip system widths use 16-bit 8206 devices")
        return 7 if self.chip_count == 2 else 8

    def compute_partial_parity(self, chip_index: int, data: int, check_bits: int = 0) -> int:
        self._validate_chip_index(chip_index)
        return self.chips[chip_index].partial_parity(data, check_bits)

    def combine_partial_parity(self, contributions: list[int] | tuple[int, ...]) -> int:
        """Combine the master contribution with externally XORed slave parity."""
        if len(contributions) != self.chip_count:
            raise ValueError("partial-parity contribution count does not match cascade")
        return self.combine_slave_partial_parity(contributions[1:]) ^ int(contributions[0])

    def combine_slave_partial_parity(self, contributions: list[int] | tuple[int, ...]) -> int:
        """Model the external XOR tree fed only by slave PPO outputs."""
        if len(contributions) != self.chip_count - 1:
            raise ValueError("slave partial-parity contribution count does not match cascade")
        return Intel8206.combine_partial_parity(*contributions)

    def read_partial_parity(
        self, data_words: list[int] | tuple[int, ...], check_words: list[int] | tuple[int, ...]
    ) -> int:
        if len(data_words) != self.chip_count or len(check_words) != self.chip_count:
            raise ValueError("data/check word count does not match cascade")
        contributions = [
            self.compute_partial_parity(i, data_words[i], check_words[i])
            for i in range(self.chip_count)
        ]
        return self.combine_partial_parity(contributions)

    def generate_system_check_bits(self, data_words: list[int] | tuple[int, ...]) -> int:
        """Generate the aggregate check word from Intel's Table 5/6 code.

        Intel's Table 5 is the check-bit generation matrix; Table 6 gives the
        same matrix as syndrome columns.  Using the documented syndrome
        columns here avoids reconstructing the matrix from an OCR rendering
        and makes the 32/48/64/80-bit aggregate code directly testable.
        CB0 and CB1 retain the master's XNOR convention, represented by the
        zero-data check word of ``0b11``.
        """
        if self.data_bits != 16:
            raise ValueError("aggregate ECC requires 16-bit 8206 devices")
        if len(data_words) != self.chip_count:
            raise ValueError("data word count does not match cascade")
        check_bits = 0x03
        for chip_index, word in enumerate(data_words):
            word = int(word) & 0xFFFF
            for bit in range(16):
                if word & (1 << bit):
                    check_bits ^= self.data_bit_syndrome(chip_index * 16 + bit)
        return check_bits & ((1 << self.system_check_bits) - 1)

    def aggregate_syndrome(self, data_words: list[int] | tuple[int, ...], check_bits: int) -> int:
        """Return the aggregate syndrome for a cascaded memory word."""
        generated = self.generate_system_check_bits(data_words)
        return generated ^ (int(check_bits) & ((1 << self.system_check_bits) - 1))

    # Intel 8206 September 1987 Table 6 syndrome decoder.  The table
    # covers the 80-bit maximum system; each 8206 contributes a 16-bit
    # data slice while the aggregate syndrome is eight bits.  Entries are
    # the global data-bit number, CBn for a check-bit error, D for an
    # identified double-bit error, U for an uncorrectable multi-bit error,
    # and N for no error.
    _SYNDROME_TABLE = (
        ("N", "CB0", "CB1", "D", "CB2", "D", "D", 18, "CB3", "D", "D", 0, "D", 1, 2, "D"),
        ("CB4", "D", "D", 5, "D", 6, 7, "D", "D", "D", 16, "D", 4, "D", "D", 17),
        ("CB5", "D", "D", 11, "D", 19, 12, "D", "D", 8, 9, "D", 10, "D", "D", 67),
        ("D", 13, 14, "D", 15, "D", "D", 21, 20, 3, "D", 66, "D", 22, 23, "D"),
        ("CB6", "D", "D", 25, "D", 26, 49, "D", "D", 48, 24, "D", 27, "D", "D", 50),
        ("D", 52, 55, "D", 51, "D", "D", 70, 28, "D", "D", 65, "D", 53, 54, "D"),
        ("D", 29, 31, "D", 64, "D", "D", 69, 68, "D", "D", 32, "D", 33, 34, "D"),
        (30, "D", "D", 37, "D", 38, 39, "D", "D", 35, 71, "D", 36, "D", "D", "U"),
        ("CB7", "D", "D", 43, "D", 77, 44, "D", "D", 40, 41, "D", 42, "D", "D", "U"),
        ("D", 45, 46, "D", 47, "D", "D", 74, 72, "D", "D", "U", "D", 73, "U", "D"),
        ("D", 59, 75, "D", 79, "D", "D", 58, 60, "D", "D", 56, "D", "U", 57, "D"),
        (63, "D", "D", 62, "D", "U", "U", "D", "D", "U", "U", "D", 61, "D", "D", "U"),
        ("D", "U", "U", "D", "U", "D", "D", "U", 76, "D", "D", "U", "D", "U", "U", "D"),
        (78, "D", "D", "U", "D", "U", "U", "D", "D", "U", "U", "D", "U", "D", "D", "U"),
        ("U", "D", "D", "U", "D", "U", "U", "D", "D", "U", "U", "D", "U", "D", "D", "U"),
        ("D", "U", "U", "D", "U", "D", "D", "U", "U", "D", "D", "U", "U", "D", "U", "U"),
    )

    @classmethod
    def decode_syndrome(cls, syndrome: int) -> str | int:
        """Decode an Intel Table 6 aggregate syndrome.

        The syndrome is interpreted with bit 0 as the least-significant
        syndrome bit, matching Intel's Table 6 ordering.  Integer results
        identify the global data bit to correct; string results identify
        no-error, check-bit, double-bit, or uncorrectable conditions.
        """
        syndrome = int(syndrome) & 0xFF
        return cls._SYNDROME_TABLE[syndrome >> 4][syndrome & 0x0F]

    @classmethod
    def data_bit_syndrome(cls, data_bit: int) -> int:
        """Return the documented aggregate syndrome for a global data bit."""
        data_bit = int(data_bit)
        if not 0 <= data_bit < 80:
            raise ValueError("global 8206 data bit must be between 0 and 79")
        for high, row in enumerate(cls._SYNDROME_TABLE):
            for low, entry in enumerate(row):
                if entry == data_bit:
                    return (high << 4) | low
        raise ValueError("global data bit has no documented syndrome")

    def correct_global_data(
        self, data_words: list[int] | tuple[int, ...], syndrome: int
    ) -> tuple[tuple[int, ...], str | int]:
        """Correct one documented single-data-bit error in a cascaded word.

        This applies Intel's Table 6 decoder to the aggregate syndrome and
        flips the identified global data bit in its corresponding 16-bit
        8206 word.  Non-correctable classifications leave the data unchanged.
        """
        if self.data_bits != 16:
            raise ValueError("global syndrome correction requires 16-bit 8206 devices")
        if len(data_words) != self.chip_count:
            raise ValueError("data word count does not match cascade")
        decoded = self.decode_syndrome(syndrome)
        words = [int(word) & 0xFFFF for word in data_words]
        if isinstance(decoded, int):
            chip_index, bit = divmod(decoded, 16)
            if chip_index >= self.chip_count:
                raise ValueError("syndrome identifies a data bit outside this cascade")
            words[chip_index] ^= 1 << bit
        return tuple(words), decoded

    def return_syndrome(self, syndrome: int) -> int:
        """Latch the master's returned syndrome for slave correction logic."""
        self._syndrome = int(syndrome) & self.chips[0].check_mask
        return self._syndrome

    def master_partial_parity_inputs(
        self, data_words: list[int] | tuple[int, ...], check_words: list[int] | tuple[int, ...]
    ) -> int:
        """Return the parity vector presented to the master's PPI inputs."""
        return self.combine_slave_partial_parity(
            [
                self.compute_partial_parity(i, data_words[i], check_words[i])
                for i in range(1, self.chip_count)
            ]
        )

    @property
    def syndrome(self) -> int:
        return self._syndrome

    def _validate_chip_index(self, chip_index: int) -> None:
        if not 0 <= int(chip_index) < self.chip_count:
            raise IndexError("8206 cascade chip index out of range")

    def reset(self) -> None:
        self._syndrome = 0

    def save_state(self) -> dict[str, Any]:
        return {
            "data_bits": self.data_bits,
            "chip_count": self.chip_count,
            "variant": self.variant,
            "syndrome": self._syndrome,
            "chips": [chip.save_state() for chip in self.chips],
        }

    def load_state(self, state: dict[str, Any]) -> None:
        if int(state["data_bits"]) != self.data_bits or int(state["chip_count"]) != self.chip_count:
            raise ValueError("8206 cascade geometry does not match")
        if str(state.get("variant", self.variant)) != self.variant:
            raise ValueError("8206 cascade variant does not match")
        self._syndrome = int(state.get("syndrome", 0))
        chip_states = state.get("chips", [])
        if len(chip_states) != self.chip_count:
            raise ValueError("8206 cascade chip state count does not match")
        for chip, chip_state in zip(self.chips, chip_states):
            chip.load_state(chip_state)


class Intel8207(Intel8203):
    """Functional Intel 8207 Advanced Dynamic RAM Controller.

    Models the controller's two external ports plus an internal refresh port,
    programmable refresh, arbitration, byte-mark state, and logical DRAM
    command generation.  ECC and exact synchronous 80286 timing are exposed
    as state boundaries rather than simulated at transistor/timing level.
    """

    name = "intel-8207"

    # Intel 80286 Hardware Reference Manual Fig. 4-14 documents four
    # fast-cycle processor interface arrangements.  These are interface
    # topology boundaries, not synthesized bus waveforms.
    # Intel 8207 September 1987 datasheet, A.C. Characteristics.  These
    # values describe the synchronous processor-port boundary and the
    # controller-to-DRAM acknowledge path; they are metadata, not an
    # attempt to synthesize electrical waveforms.
    AC_TIMING_NS = {
        "pe_to_clk_falling_setup": 27,
        "rd_wr_pe_pctl_to_clk_falling_setup": 20,
        "rd_wr_pe_pctl_to_clk_falling_hold": 0,
        "rd_wr_pctl_to_clk_rising_setup": 20,
        "address_to_clk_falling_setup_base": 35,
        "address_to_clk_falling_setup_tasr": "35+tASR",
        "clk_falling_to_ras": 35,
        "ras_to_cas_fast_cycle": "TCLCL-25",
        "ras_to_cas_slow_cycle": "TCLCL/2-25",
        "clk_falling_to_cas": 35,
        "clk_falling_to_xack": 35,
        "xack_falling_from_rd_wr": 50,
        "clk_falling_to_aack": 35,
        "aack_falling_from_clk": 50,
        "clk_falling_to_dbm": 35,
        "address_hold_from_clk_falling": 0,
        "mux_from_clk_falling_max": 45,
        "psen_from_clk_falling_min": "TCL",
        "psen_from_clk_falling_max": "TCL+35",
        "psel_from_clk_falling_max": 35,
        "lock_to_clk_falling_setup_min": 30,
        "lock_to_clk_falling_hold_min": 10,
        "lock_from_rd_wr_delay_max": "2*TCLCL-30",
        "lock_to_rd_wr_hold_max": "3*TCLCL+30",
    }

    INTERFACE_MODES = {
        "synchronous_status": {
            "processor": "80286",
            "status": True,
            "command": False,
            "address_latch_required_single_port": False,
        },
        "asynchronous_status": {
            "processor": "80286",
            "status": True,
            "command": False,
            "address_latch_required_single_port": True,
        },
        "synchronous_command": {
            "processor": "80286",
            "status": False,
            "command": True,
            "address_latch_required_single_port": True,
        },
        "asynchronous_command": {
            "processor": "80286",
            "status": False,
            "command": True,
            "address_latch_required_single_port": True,
        },
    }

    def __init__(self, *, memory_size: int = 2 * 1024 * 1024) -> None:
        super().__init__(memory_size=memory_size)
        self.refresh_interval = 256
        self._programmable_refresh_counter = 0
        self.port_priority = ("A", "B", "R")
        self.priority_mode = "most_recent"
        self.selected_port: str | None = "A"
        self._psen = False
        self.dual_port = False
        self.locked_port: str | None = None
        self.ecc_enabled = False
        self.ecc_controller: Intel8206 | None = None
        self.ecc_scrub = True
        self.ecc_propagation_delay_ns = 67
        self.interface_mode = "synchronous_status"
        self.ram_bank_count = 4
        self._last_bank: int | None = None
        self._bank_wait_pending = 0
        self._bank_wait_released = False
        self._ecc_checks = bytearray()
        self._ecc_last_result: ECCResult | None = None
        self._programmable_refresh_counter = 0

    def port_switching_timing(self, clock_hz: int) -> dict[str, float | int]:
        """Return the documented 8207 port-switching and LOCK timing limits.

        Intel specifies MUX/PSEL/PSEN delays from the falling CLK edge and
        LOCK setup/hold relative to that edge.  The LOCK-to-RD/WR limits are
        expressed in terms of the clock period and are evaluated here.
        This is timing metadata; it does not synthesize analog switching
        transients during MUX changes.
        """
        clock_hz = int(clock_hz)
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        tclcl = 1_000_000_000.0 / clock_hz
        return {
            "clock_period_ns": tclcl,
            "mux_from_clk_falling_max_ns": 45,
            "psen_from_clk_falling_min_ns": tclcl,
            "psen_from_clk_falling_max_ns": tclcl + 35,
            "psel_from_clk_falling_max_ns": 35,
            "lock_to_clk_falling_setup_min_ns": 30,
            "lock_to_clk_falling_hold_min_ns": 10,
            "lock_from_rd_wr_delay_max_ns": 2 * tclcl - 30,
            "lock_to_rd_wr_hold_max_ns": 3 * tclcl + 30,
        }

    def processor_interface_timing(
        self, clock_hz: int, *, fast_cycle: bool = True, synchronous: bool = True
    ) -> dict[str, float | int]:
        """Return documented 8207 processor-interface timing boundaries.

        The 8207 AC table gives absolute setup/hold and output-delay values.
        The synchronous fast-cycle 80286 interface also documents a three-clock
        AACK strobe; the two-clock value is for the CFS=0 configuration.  This
        method reports those boundaries without selecting or emulating an
        80286 CPU.
        """
        clock_hz = int(clock_hz)
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        if not synchronous:
            raise ValueError("processor_interface_timing models synchronous operation only")
        period = 1_000_000_000.0 / clock_hz
        aack_clocks = 3 if fast_cycle else 2
        return {
            "clock_period_ns": period,
            "pe_to_clk_falling_setup_ns": 27,
            "rd_wr_pe_pctl_to_clk_falling_setup_ns": 20,
            "rd_wr_pe_pctl_to_clk_falling_hold_ns": 0,
            "rd_wr_pctl_to_clk_rising_setup_ns": 20,
            "clk_falling_to_ras_max_ns": 35,
            "clk_falling_to_cas_max_ns": 35,
            "clk_falling_to_xack_max_ns": 35,
            "rd_wr_to_xack_deassert_max_ns": 50,
            "clk_falling_to_aack_max_ns": 35,
            "aack_deassert_from_clk_falling_max_ns": 50,
            "aack_strobe_clocks": aack_clocks,
            "aack_strobe_duration_ns": aack_clocks * period,
            "ram_address_setup_min_ns": 35,
            "ram_address_hold_min_ns": 0,
        }

    @property
    def psel(self) -> bool:
        """Return the documented dual-port select output.

        Intel specifies PSEL high for Port A and low for Port B.  The output
        remains associated with the selected port while PSEN is inactive.
        """
        return self.selected_port != "B"

    @property
    def psen(self) -> bool:
        """Return the logical PSEN enable state for the selected port.

        ``True`` means the selected processor-port data path is enabled.
        Intel specifies that PSEN enables the selected port and that the two
        ports must never be enabled simultaneously.
        """
        return self._psen

    @property
    def enabled_port(self) -> str | None:
        """Return the processor port currently enabled by PSEN."""
        if not self._psen or self.selected_port not in {"A", "B"}:
            return None
        return self.selected_port

    @property
    def port_switch_state(self) -> dict[str, object]:
        """Return the logical PSEL/PSEN dual-port switching state."""
        return {
            "psel": self.psel,
            "psen": self.psen,
            "enabled_port": self.enabled_port,
            "port_a_enabled": self._psen and self.selected_port == "A",
            "port_b_enabled": self._psen and self.selected_port == "B",
        }

    def configure_interface(self, mode: str) -> None:
        """Select one of Intel's documented fast-cycle 80286 interfaces."""
        mode = str(mode)
        if mode not in self.INTERFACE_MODES:
            raise ValueError(f"unsupported 8207 interface mode: {mode}")
        self.interface_mode = mode

    @property
    def interface_configuration(self) -> dict[str, object]:
        """Return the documented processor-interface topology."""
        config = self.INTERFACE_MODES[self.interface_mode]
        return {
            "mode": self.interface_mode,
            "processor": config["processor"],
            "status_interface": config["status"],
            "command_interface": config["command"],
            "address_latch_required": (
                config["address_latch_required_single_port"] or self.dual_port
            ),
        }

    def configure_ecc(self, *, enabled: bool | None = None, scrub: bool | None = None) -> None:
        """Configure the documented 8207/8206 ECC boundary.

        ECC storage is represented separately from the byte-addressable DRAM
        backing store.  The controller uses a 16-bit 8206 configuration, matching
        the documented 16-bit data + 6 check-bit memory organization.  Exact
        processor-cycle timing and multi-8206 partial-parity wiring remain
        separate system-level concerns.
        """
        if enabled is not None:
            enabled = bool(enabled)
            if enabled and self.ecc_controller is None:
                self.ecc_controller = Intel8206(data_bits=16)
                self._ecc_checks = bytearray((self.memory_size + 1) // 2 * 2)
            self.ecc_enabled = enabled
        if scrub is not None:
            self.ecc_scrub = bool(scrub)

    @property
    def ecc_error(self) -> bool:
        return bool(self._ecc_last_result and self._ecc_last_result.error)

    @property
    def ecc_correctable_error(self) -> bool:
        return bool(self._ecc_last_result and self._ecc_last_result.correctable)

    @property
    def ecc_syndrome(self) -> int:
        return 0 if self._ecc_last_result is None else self._ecc_last_result.syndrome

    @property
    def ecc_last_result(self) -> ECCResult | None:
        return self._ecc_last_result

    @property
    def ecc_wait_state_required(self) -> bool:
        """Whether ECC-protected bus cycles require the documented extra wait state."""
        return self.ecc_enabled

    @property
    def ecc_wait_states(self) -> int:
        """Additional bus wait states required by the documented 8206 ECC path."""
        return 1 if self.ecc_enabled else 0

    def ecc_wait_states_for_clock(self, clock_hz: int) -> int:
        """Return whole processor-clock periods needed to cover the ECC delay.

        The 8206 maximum propagation boundary is 67 ns.  Intel's 8207/80286
        interface documentation specifies a one-wait-state implementation for
        the documented synchronous ECC path; this helper exposes the underlying
        nanosecond boundary for other processor clocks without changing the
        established ``access_wait_states()`` contract.
        """
        if int(clock_hz) <= 0:
            raise ValueError("clock_hz must be positive")
        if not self.ecc_enabled:
            return 0
        period_ns = 1_000_000_000.0 / int(clock_hz)
        return max(1, int((self.ecc_propagation_delay_ns + period_ns - 1e-12) // period_ns))

    @property
    def ecc_delay_ns(self) -> int:
        """Return the configured maximum 8206 ECC propagation boundary."""
        return int(self.ecc_propagation_delay_ns)

    def access_wait_states(self, operation: str, offset: int = 0) -> int:
        """Return the 8207 ECC bus-cycle wait-state contribution.

        Intel's 80286 hardware documentation states that the 8206 adds a
        maximum 67 ns propagation delay and that the 8207/ADRC compensates by
        inserting one additional wait state for all bus cycles to
        ECC-protected memory. This models that controller-level boundary; the
        actual CPU clock period remains the responsibility of the bus/CPU.
        """
        super().access_wait_states(operation, offset)
        return self.ecc_wait_states

    def _ecc_word_address(self, address: int) -> int:
        address = int(address) % self.memory_size
        return address & ~1

    def ecc_write_word(
        self, address: int, data: int, *, write_zero: bool = False
    ) -> tuple[int, int]:
        if not self.ecc_enabled or self.ecc_controller is None:
            raise RuntimeError("8207 ECC mode is not enabled")
        word_address = self._ecc_word_address(address)
        data, check = self.ecc_controller.write(data, write_zero=write_zero)
        self._memory[word_address] = data & 0xFF
        if word_address + 1 < self.memory_size:
            self._memory[word_address + 1] = (data >> 8) & 0xFF
        index = word_address // 2
        self._ecc_checks[index * 2 : index * 2 + 2] = bytes((check & 0xFF, 0))
        self._ecc_last_result = None
        return data, check

    def ecc_read_word(self, address: int, *, correct: bool = True) -> tuple[int, ECCResult]:
        if not self.ecc_enabled or self.ecc_controller is None:
            raise RuntimeError("8207 ECC mode is not enabled")
        word_address = self._ecc_word_address(address)
        data = self._memory[word_address]
        if word_address + 1 < self.memory_size:
            data |= self._memory[word_address + 1] << 8
        index = word_address // 2
        check = self._ecc_checks[index * 2]
        result = self.ecc_controller.read(data, check, correct=correct)
        self._ecc_last_result = result
        if result.corrected and self.ecc_scrub:
            corrected, corrected_check = self.ecc_controller.write(result.data)
            self._memory[word_address] = corrected & 0xFF
            if word_address + 1 < self.memory_size:
                self._memory[word_address + 1] = (corrected >> 8) & 0xFF
            self._ecc_checks[index * 2] = corrected_check & 0xFF
        return result.data, result

    def ecc_inject_data_error(self, address: int, bit: int) -> None:
        if not self.ecc_enabled:
            raise RuntimeError("8207 ECC mode is not enabled")
        if not 0 <= int(bit) < 16:
            raise ValueError("8207 ECC data bit must be between 0 and 15")
        word_address = self._ecc_word_address(address)
        value = self._memory[word_address] | (
            (self._memory[word_address + 1] if word_address + 1 < self.memory_size else 0) << 8
        )
        value ^= 1 << int(bit)
        self._memory[word_address] = value & 0xFF
        if word_address + 1 < self.memory_size:
            self._memory[word_address + 1] = (value >> 8) & 0xFF

    def ecc_initialize(self) -> None:
        if not self.ecc_enabled or self.ecc_controller is None:
            raise RuntimeError("8207 ECC mode is not enabled")
        for address in range(0, self.memory_size, 2):
            self.ecc_write_word(address, 0, write_zero=True)

    @property
    def selected_bank(self) -> int | None:
        """Return the 8207 bank selected by A1/A2, or None when idle."""
        if self._cycle is None:
            return None
        return self.bank_select_for_address(self._cycle.address)

    @staticmethod
    def bank_select_for_address(address: int) -> int:
        """Decode the documented 8207 BS0/BS1 inputs from A1/A2."""
        return (int(address) >> 1) & 0x03

    def bank_is_valid(self, address: int) -> bool:
        """Return whether the selected bank exists under the RB1/RB0 setting."""
        return self.bank_select_for_address(address) < self.ram_bank_count

    def interleave_wait_states(self, previous_address: int | None, address: int) -> int:
        """Return the documented same-bank interleave penalty.

        Intel's 8207 documentation states that different-bank back-to-back
        cycles can overlap RAS precharge, while a back-to-back access to the
        same bank requires one additional wait state.
        """
        if previous_address is None:
            return 0
        return int(
            self.bank_select_for_address(previous_address) == self.bank_select_for_address(address)
        )

    def set_configuration(
        self,
        *,
        refresh_interval: int | None = None,
        port_priority: tuple[str, str, str] | None = None,
        priority_mode: str | None = None,
        dual_port: bool | None = None,
        ram_banks: int | None = None,
    ) -> None:
        if refresh_interval is not None:
            if int(refresh_interval) <= 0:
                raise ValueError("8207 refresh interval must be positive")
            self.refresh_interval = int(refresh_interval)
        if port_priority is not None:
            if set(port_priority) != {"A", "B", "R"}:
                raise ValueError("8207 priority must contain A, B and R")
            self.port_priority = tuple(port_priority)
        if priority_mode is not None:
            priority_mode = str(priority_mode)
            if priority_mode not in {"most_recent", "port_a"}:
                raise ValueError("8207 priority mode must be most_recent or port_a")
            self.priority_mode = priority_mode
        if dual_port is not None:
            self.dual_port = bool(dual_port)
        if ram_banks is not None:
            if int(ram_banks) not in {1, 2, 3, 4}:
                raise ValueError("8207 RAM bank count must be between 1 and 4")
            self.ram_bank_count = int(ram_banks)

    def request_port_read(self, port: str, address: int) -> None:
        self._request_port(port, "read", address)

    def request_port_write(self, port: str, address: int, data: int) -> None:
        self._request_port(port, "write", address, data)

    @property
    def pending_port(self) -> str | None:
        """Return one pending processor port, if any, without consuming it."""
        for port in ("A", "B"):
            if self._pending_ports[port]:
                return port
        return None

    @property
    def pending_ports(self) -> tuple[str, ...]:
        """Return all processor ports with queued requests."""
        return tuple(port for port in ("A", "B") if self._pending_ports[port])

    def set_lock(self, port: str | None) -> None:
        if port is not None and port not in {"A", "B"}:
            raise ValueError("8207 lock port must be A, B or None")
        self.locked_port = port

    def assert_lock(self) -> str | None:
        """Latch LOCK to the currently selected processor port.

        The physical 8207 LOCK input is multiplexed: when issued, it locks
        whichever processor port is selected by MUX.  Refresh remains eligible
        while the processor-port lock is active.
        """
        if self.selected_port in {"A", "B"}:
            self.locked_port = self.selected_port
        return self.locked_port

    def _request_port(self, port: str, kind: str, address: int, data: int = 0) -> None:
        if port not in {"A", "B"}:
            raise ValueError("8207 port must be A or B")
        if not self.dual_port and port != "A":
            raise RuntimeError("8207 port B is disabled in single-port mode")
        address = int(address) % self.memory_size
        if not self.bank_is_valid(address):
            raise RuntimeError("8207 address selects an unpopulated RAM bank")
        self._pending_ports[port].append((kind, address, int(data) & 0xFF))
        self._arbitrate()

    def _choose_pending_port(self) -> str | None:
        pending = {port for port in ("A", "B") if self._pending_ports[port]}
        if not pending:
            return None
        if self.locked_port in pending:
            return self.locked_port
        if self.selected_port in pending:
            return self.selected_port
        if self.priority_mode == "port_a" and "A" in pending:
            return "A"
        for port in self.port_priority:
            if port in pending:
                return port
        return next(iter(pending))

    def _arbitrate(self) -> None:
        if self._cycle is not None:
            return
        wait_consumed = self._bank_wait_released
        self._bank_wait_released = False
        if self._bank_wait_pending:
            self._bank_wait_pending -= 1
            if self._bank_wait_pending:
                return
            self._bank_wait_released = True
            return
        port = self._choose_pending_port()
        if port is None:
            return
        # Intel's arbitration rule gives the refresh port access when refresh
        # and a non-selected processor port request coincide. If the currently
        # selected processor port is requesting, that request wins instead.
        if (
            self._refresh_pending
            and self.selected_port not in self._pending_ports
            or self._refresh_pending
            and self.locked_port is not None
            and self.locked_port not in self._pending_ports
        ):
            return
        if self.locked_port is not None and port != self.locked_port:
            return
        kind, address, data = self._pending_ports[port][0]
        if (
            not wait_consumed
            and self._last_bank is not None
            and self.bank_select_for_address(address) == self._last_bank
        ):
            self._bank_wait_pending = 1
            self._ready = False
            self._ack = False
            return
        self._pending_ports[port].pop(0)
        self.selected_port = port
        self._psen = True
        self._cycle = DRAMCycle(kind, address, data, port=port)
        self._ready = False
        self._ack = False
        self._begin_cycle()

    def _refresh_preempts_after_cycle(self) -> bool:
        """Return whether Port C must follow the current processor cycle.

        Intel's arbitration table specifies that when another processor port
        requests service before or simultaneously with the refresh request
        during a processor cycle, the refresh port is selected after the
        currently active port is deactivated.  LOCK does not mask refresh.
        """
        if not self._refresh_pending or self.selected_port not in {"A", "B"}:
            return False
        other = "B" if self.selected_port == "A" else "A"
        return bool(self._pending_ports[other])

    def clock(self, cycles: int = 1) -> None:
        for _ in range(max(0, int(cycles))):
            if self._cycle is None:
                selected_request_pending = self.selected_port in {"A", "B"} and bool(
                    self._pending_ports[self.selected_port]
                )
                locked_request_pending = self.locked_port in {"A", "B"} and bool(
                    self._pending_ports[self.locked_port]
                )
                # Port C is selected whenever refresh is pending and the
                # currently selected processor port has no request.  LOCK does
                # not suppress refresh.  If the opposite processor port is
                # also waiting after the previous processor cycle, Intel's
                # arbitration rule explicitly gives Port C the next cycle.
                refresh_precedes = self._refresh_preempts_after_cycle()
                if self._refresh_pending and (
                    refresh_precedes
                    or (not selected_request_pending and not locked_request_pending)
                ):
                    super().clock(1)
                elif self.pending_ports:
                    self._arbitrate()
                    active_bank = self.selected_bank
                    super().clock(1)
                    if active_bank is not None and self._cycle is None:
                        self._last_bank = active_bank
                        self._psen = False
                else:
                    super().clock(1)
            else:
                active_bank = self.selected_bank
                super().clock(1)
                if active_bank is not None and self._cycle is None:
                    self._last_bank = active_bank
                    self._psen = False
            self._programmable_refresh_counter += 1
            if self._programmable_refresh_counter >= self.refresh_interval:
                self._programmable_refresh_counter = 0
                self._refresh_pending = True

    def save_state(self) -> dict[str, Any]:
        state = super().save_state()
        state.update(
            {
                "refresh_interval": self.refresh_interval,
                "programmable_refresh_counter": self._programmable_refresh_counter,
                "port_priority": self.port_priority,
                "priority_mode": self.priority_mode,
                "selected_port": self.selected_port,
                "psen": self._psen,
                "pending_ports": {port: list(queue) for port, queue in self._pending_ports.items()},
                "dual_port": self.dual_port,
                "locked_port": self.locked_port,
                "interface_mode": self.interface_mode,
                "ram_bank_count": self.ram_bank_count,
                "last_bank": self._last_bank,
                "bank_wait_pending": self._bank_wait_pending,
                "bank_wait_released": self._bank_wait_released,
                "ecc_enabled": self.ecc_enabled,
                "ecc_scrub": self.ecc_scrub,
                "ecc_propagation_delay_ns": self.ecc_propagation_delay_ns,
                "ecc_checks": bytes(self._ecc_checks),
                "ecc_controller": None
                if self.ecc_controller is None
                else self.ecc_controller.save_state(),
                "ecc_last_result": None
                if self._ecc_last_result is None
                else self._ecc_last_result.__dict__.copy(),
            }
        )
        return state

    def load_state(self, state: dict[str, Any]) -> None:
        super().load_state(state)
        self.refresh_interval = int(state.get("refresh_interval", 256))
        self._programmable_refresh_counter = int(state.get("programmable_refresh_counter", 0))
        self.port_priority = tuple(state.get("port_priority", ("A", "B", "R")))
        self.priority_mode = str(state.get("priority_mode", "most_recent"))
        if self.priority_mode not in {"most_recent", "port_a"}:
            raise ValueError("invalid 8207 priority mode in state")
        self.selected_port = state.get("selected_port", "A")
        if self.selected_port not in {"A", "B", None}:
            raise ValueError("invalid 8207 selected port in state")
        self._psen = bool(state.get("psen", self._cycle is not None))
        pending_ports = state.get("pending_ports")
        if pending_ports is None:
            pending = state.get("pending_port")
            self._pending_ports = {"A": [], "B": []}
            if pending is not None:
                port, kind, address, data = tuple(pending)
                self._pending_ports[str(port)].append((str(kind), int(address), int(data)))
        else:
            self._pending_ports = {
                "A": [tuple(item) for item in pending_ports.get("A", [])],
                "B": [tuple(item) for item in pending_ports.get("B", [])],
            }
        self.dual_port = bool(state.get("dual_port", False))
        self.locked_port = state.get("locked_port")
        self.interface_mode = str(state.get("interface_mode", "synchronous_status"))
        self.ram_bank_count = int(state.get("ram_bank_count", 4))
        if self.ram_bank_count not in {1, 2, 3, 4}:
            raise ValueError("invalid 8207 RAM bank count in state")
        last_bank = state.get("last_bank")
        self._last_bank = None if last_bank is None else int(last_bank)
        self._bank_wait_pending = int(state.get("bank_wait_pending", 0))
        self._bank_wait_released = bool(state.get("bank_wait_released", False))
        if self._bank_wait_pending < 0:
            raise ValueError("invalid 8207 bank wait state")
        if self.interface_mode not in self.INTERFACE_MODES:
            raise ValueError("invalid 8207 interface mode in state")
        self.ecc_enabled = bool(state.get("ecc_enabled", False))
        self.ecc_scrub = bool(state.get("ecc_scrub", True))
        self.ecc_propagation_delay_ns = int(state.get("ecc_propagation_delay_ns", 67))
        if self.ecc_propagation_delay_ns < 0:
            raise ValueError("8207 ECC propagation delay must not be negative")
        self._ecc_checks = bytearray(state.get("ecc_checks", b""))
        ecc_state = state.get("ecc_controller")
        if ecc_state is None:
            self.ecc_controller = None
        else:
            self.ecc_controller = Intel8206(
                data_bits=16, variant=str(ecc_state.get("variant", "8206"))
            )
            self.ecc_controller.load_state(ecc_state)
        result = state.get("ecc_last_result")
        self._ecc_last_result = None if result is None else ECCResult(**result)

    def reset(self) -> None:
        super().reset()
        self._pending_ports = {"A": [], "B": []}
        self.refresh_interval = 256
        self.port_priority = ("A", "B", "R")
        self.priority_mode = "most_recent"
        self.selected_port = "A"
        self._psen = False
        self.dual_port = False
        self.locked_port = None
        self.interface_mode = "synchronous_status"
        self.ram_bank_count = 4
        self._last_bank = None
        self._bank_wait_pending = 0
        self._bank_wait_released = False
        self.ecc_enabled = False
        self.ecc_controller = None
        self.ecc_scrub = True
        self.ecc_propagation_delay_ns = 67
        self.interface_mode = "synchronous_status"
        self._ecc_checks = bytearray()
        self._ecc_last_result = None
