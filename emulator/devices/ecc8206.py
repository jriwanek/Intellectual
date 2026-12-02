# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .device import Device


@dataclass(frozen=True)
class ECCResult:
    data: int
    check_bits: int
    syndrome: int
    error: bool
    correctable: bool
    corrected: bool
    error_bit: int | None


class Intel8206(Device):
    """Functional Intel 8206 Error Detection and Correction Unit.

    The 8206 accepts an 8- or 16-bit data word and generates five or six
    check bits.  It uses a modified Hamming code, has separate memory-input
    and system-output data paths, supports byte marks, write-zero
    initialization, correction enable/disable, and read-modify-write state.

    The single-chip 8/16-bit codec follows Intel's September 1987 Table 5
    modified-Hamming matrix, including the master XNOR behavior of CB0/CB1.
    Multi-8206 partial-parity wiring remains deferred; documented external
    XOR timing levels are exposed through ``timing_parameters``.
    """

    name = "intel-8206"

    # Intel 8206/8206-1 maximum propagation figures from the September
    # 1987 data sheet.  External XOR levels used by cascaded devices are
    # accounted for separately by ``timing_parameters``.
    _TIMING_NS = {
        "8206": (42, 67),
        "8206-1": (35, 55),
    }

    def __init__(self, *, data_bits: int = 16, variant: str = "8206") -> None:
        if data_bits not in {8, 16}:
            raise ValueError("8206 data_bits must be 8 or 16")
        self.data_bits = int(data_bits)
        self.variant = str(variant)
        if self.variant not in self._TIMING_NS:
            raise ValueError("8206 variant must be 8206 or 8206-1")
        self.check_bit_count = 5 if self.data_bits == 8 else 6
        self.reset()

    @property
    def data_mask(self) -> int:
        return (1 << self.data_bits) - 1

    @property
    def check_mask(self) -> int:
        return (1 << self.check_bit_count) - 1

    @property
    def error(self) -> bool:
        return self._error

    @property
    def correctable_error(self) -> bool:
        return self._correctable

    @property
    def syndrome(self) -> int:
        return self._syndrome

    @property
    def corrected(self) -> bool:
        return self._corrected

    @property
    def corrected_data(self) -> int:
        return self._corrected_data

    @property
    def detection_delay_ns(self) -> int:
        return self._TIMING_NS[self.variant][0]

    @property
    def correction_delay_ns(self) -> int:
        return self._TIMING_NS[self.variant][1]

    def timing_parameters(self, *, chip_count: int = 1, xor_delay_ns: int = 0) -> dict[str, int]:
        """Return documented logical timing figures for a cascaded 8206 system.

        Intel specifies no external XOR level for one or two devices, one
        level for three devices, and two levels for four or five devices.
        ``xor_delay_ns`` is the delay of one external TTL XOR gate and is
        supplied by the surrounding system model.
        """
        chip_count = int(chip_count)
        if not 1 <= chip_count <= 5:
            raise ValueError("8206 chip_count must be between 1 and 5")
        xor_delay_ns = int(xor_delay_ns)
        if xor_delay_ns < 0:
            raise ValueError("xor_delay_ns must not be negative")
        xor_levels = 0 if chip_count <= 2 else 1 if chip_count == 3 else 2
        external_xor_ns = xor_levels * xor_delay_ns
        return {
            "detection_ns": self.detection_delay_ns + external_xor_ns,
            "correction_ns": self.correction_delay_ns + external_xor_ns,
            "xor_levels": xor_levels,
            "external_xor_ns": external_xor_ns,
        }

    def ac_timing_parameters(self) -> dict[str, int]:
        """Return September 1987 maximum AC timing limits, in ns.

        Intel lists the 8206-1 limit first and the 8206 limit second.  The
        emulator exposes the limits as metadata rather than inserting analog
        delays into the logical data path.
        """
        fast = self.variant == "8206-1"
        values = {
            "trhev_error_from_rw": (20, 25),
            "trhcv_ce_from_rw": (34, 44),
            "trhqv_corrected_data_from_rw": (44, 54),
            "trvsv_syndrome_or_check_from_rw": (32, 42),
            "tdvev_error_from_data_check": (35, 42),
            "tdvcv_ce_from_data_check": (50, 70),
            "tdvqv_corrected_data_from_data_check": (55, 67),
            "tdvsv_syndrome_from_data_check": (40, 55),
            "tbhqv_corrected_data_access": (35, 37),
            "tblqz_corrected_data_float": (25, 28),
            "tshiv_stb_high_to_input_valid": (30, 30),
            "tivsl_input_to_stb_setup": (5, 5),
            "tslix_input_hold_after_stb": (15, 25),
            "tpvev_error_from_partial_parity": (21, 30),
            "tpvqv_master_corrected_data_from_partial_parity": (46, 61),
            "tpvsv_master_syndrome_from_partial_parity": (32, 43),
            "tsvqv_slave_corrected_data_from_syndrome": (41, 51),
            "tsvcv_slave1_ce_from_syndrome": (43, 48),
            "tqvqv_check_or_partial_parity_from_write_data": (44, 64),
            "trhsx_check_or_partial_parity_hold_after_rw_wz": (0, 0),
            "trlsx_syndrome_hold_after_rw": (0, 0),
            "tqxqx_write_data_hold": (0, 0),
            "tsvrl_syndrome_to_rw_setup": (5, 17),
            "tdvrl_data_check_to_rw_setup": (24, 39),
            "tdvqu_uncorrected_data_from_data_in": (29, 32),
            "ttvqv_corrected_data_from_crct": (25, 30),
            "twlql_zero_output_from_wz": (25, 30),
            "twhqx_zero_output_hold_after_wz": (0, 0),
        }
        return {name: pair[0 if fast else 1] for name, pair in values.items()}

    @property
    def generated_check_bits(self) -> int:
        return self._generated_check_bits

    @property
    def last_result(self) -> ECCResult | None:
        return self._last_result

    @property
    def latched_syndrome(self) -> int:
        return self._latched_syndrome

    @property
    def latched_correctable_error(self) -> bool:
        return self._latched_correctable

    def partial_parity(self, data: int, check_bits: int = 0) -> int:
        """Return this device's partial-parity contribution for a cascaded system.

        Intel describes slave 8206 devices as computing partial parity in
        parallel and presenting it to the master through PPO.  The master
        combines slave contributions with its own parity contribution through
        PPI.  This method exposes that wiring boundary without inventing a
        global multi-chip syndrome matrix that is not present in the
        single-device Table 5 data.
        """
        data &= self.data_mask
        check_bits &= self.check_mask
        generated = self._generate_check_bits_exact(data)
        return (generated ^ check_bits) & self.check_mask

    @staticmethod
    def combine_partial_parity(*contributions: int) -> int:
        """XOR partial-parity contributions at the master boundary."""
        result = 0
        for contribution in contributions:
            result ^= int(contribution)
        return result

    def generate_check_bits(self, data: int) -> int:
        """Generate the check-bit word for a full write."""
        code = self._encode(data & self.data_mask)
        return (code >> self.data_bits) & self.check_mask

    def read(
        self,
        data: int,
        check_bits: int,
        *,
        correct: bool = True,
        byte_marks: tuple[bool, bool] = (True, True),
    ) -> ECCResult:
        """Check a RAM word and optionally correct a single-bit error.

        ``byte_marks`` models BM0/BM1.  Disabled bytes do not drive the DO
        path; the returned logical data still contains the internally checked
        word so callers can model the external bus separately.
        """
        if self.data_bits == 8:
            byte_marks = (bool(byte_marks[0]), False)
        if len(byte_marks) != 2:
            raise ValueError("byte_marks must contain two entries")
        result = self._check(data & self.data_mask, check_bits & self.check_mask, correct)
        self._record_result(result)
        return result

    def write(self, data: int, *, write_zero: bool = False) -> tuple[int, int]:
        """Return the RAM data and generated check bits for a write cycle."""
        if write_zero:
            data = 0
        data &= self.data_mask
        check_bits = self.generate_check_bits(data)
        self._generated_check_bits = check_bits
        return data, check_bits

    def read_modify_write(
        self,
        data: int,
        check_bits: int,
        new_data: int,
        *,
        byte_marks: tuple[bool, bool] = (False, False),
        correct: bool = True,
    ) -> tuple[int, int, ECCResult]:
        """Perform the logical 8206 read-modify-write operation.

        A low byte mark denotes the byte supplied by the new system-bus data;
        a high mark retains the corrected byte from memory.
        """
        result = self.read(data, check_bits, correct=correct, byte_marks=(True, True))
        old = result.data
        if self.data_bits == 8:
            merged = new_data & 0xFF
        else:
            low_new = not byte_marks[0]
            high_new = not byte_marks[1]
            merged = old
            if low_new:
                merged = (merged & 0xFF00) | (new_data & 0x00FF)
            if high_new:
                merged = (merged & 0x00FF) | (new_data & 0xFF00)
        written, generated = self.write(merged)
        self._latched_syndrome = result.syndrome
        self._latched_correctable = result.correctable
        return written, generated, result

    def set_controls(
        self,
        *,
        read_write: bool | None = None,
        correct: bool | None = None,
        write_zero: bool | None = None,
        byte_marks: tuple[bool, bool] | None = None,
        strobe: bool | None = None,
    ) -> None:
        """Update documented control inputs without forcing a memory cycle."""
        if read_write is not None:
            self.read_write = bool(read_write)
        if correct is not None:
            self.correct = bool(correct)
        if write_zero is not None:
            self.write_zero = bool(write_zero)
        if byte_marks is not None:
            if len(byte_marks) != 2:
                raise ValueError("byte_marks must contain two entries")
            self.byte_marks = (bool(byte_marks[0]), bool(byte_marks[1]))
        if strobe is not None:
            self.strobe = bool(strobe)

    def latch_read_inputs(self, data: int, check_bits: int) -> None:
        """Latch DI/CBI inputs as the STB input is released."""
        self._latched_data = data & self.data_mask
        self._latched_check_bits = check_bits & self.check_mask
        self.strobe = False

    def evaluate_latched_read(self) -> ECCResult:
        """Evaluate the most recently strobed DI/CBI values."""
        result = self.read(
            self._latched_data,
            self._latched_check_bits,
            correct=self.correct,
            byte_marks=self.byte_marks,
        )
        return result

    def peek(self, selector: int = 0) -> int:
        values = (
            self._generated_check_bits,
            self._syndrome,
            int(self._error),
            int(self._correctable),
            int(self._corrected),
            self._corrected_data,
            self._latched_syndrome,
            int(self._latched_correctable),
            self._latched_data,
            self._latched_check_bits,
        )
        if not 0 <= int(selector) < len(values):
            raise ValueError("8206 peek selector out of range")
        return int(values[int(selector)])

    def save_state(self) -> dict[str, Any]:
        return {
            "data_bits": self.data_bits,
            "variant": self.variant,
            "read_write": self.read_write,
            "correct": self.correct,
            "write_zero": self.write_zero,
            "byte_marks": self.byte_marks,
            "strobe": self.strobe,
            "latched_data": self._latched_data,
            "latched_check_bits": self._latched_check_bits,
            "generated_check_bits": self._generated_check_bits,
            "syndrome": self._syndrome,
            "error": self._error,
            "correctable": self._correctable,
            "corrected": self._corrected,
            "corrected_data": self._corrected_data,
            "latched_syndrome": self._latched_syndrome,
            "latched_correctable": self._latched_correctable,
            "last_result": None if self._last_result is None else self._last_result.__dict__.copy(),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        if (
            int(state["data_bits"]) != self.data_bits
            or str(state.get("variant", self.variant)) != self.variant
        ):
            raise ValueError("8206 geometry or variant does not match device")
        self.read_write = bool(state["read_write"])
        self.correct = bool(state["correct"])
        self.write_zero = bool(state["write_zero"])
        marks = state["byte_marks"]
        self.byte_marks = (bool(marks[0]), bool(marks[1]))
        self.strobe = bool(state["strobe"])
        for key in (
            "latched_data",
            "latched_check_bits",
            "generated_check_bits",
            "syndrome",
            "corrected_data",
            "latched_syndrome",
        ):
            setattr(self, f"_{key}", int(state[key]))
        for key in ("error", "correctable", "corrected", "latched_correctable"):
            setattr(self, f"_{key}", bool(state[key]))
        result = state.get("last_result")
        self._last_result = None if result is None else ECCResult(**result)

    def reset(self) -> None:
        self.read_write = True
        self.correct = True
        self.write_zero = False
        self.byte_marks = (True, True)
        self.strobe = False
        self._latched_data = 0
        self._latched_check_bits = 0
        self._generated_check_bits = 0
        self._syndrome = 0
        self._error = False
        self._correctable = False
        self._corrected = False
        self._corrected_data = 0
        self._latched_syndrome = 0
        self._latched_correctable = False
        self._last_result = None

    def _record_result(self, result: ECCResult) -> None:
        self._syndrome = result.syndrome
        self._error = result.error
        self._correctable = result.correctable
        self._corrected = result.corrected
        self._corrected_data = result.data
        self._last_result = result

    def _check(self, data: int, check_bits: int, correct: bool) -> ECCResult:
        generated = self._generate_check_bits_exact(data)
        syndrome = generated ^ check_bits
        if syndrome == 0:
            return ECCResult(data, check_bits, 0, False, False, False, None)

        # Table 5 defines the syndrome as the XOR of the check-bit
        # discrepancies.  Each data-bit column has a unique syndrome.
        error_bit = self._syndrome_to_data_bit(syndrome)
        if error_bit is not None and correct:
            corrected_data = data ^ (1 << error_bit)
            return ECCResult(corrected_data, check_bits, syndrome, True, True, True, error_bit)
        if error_bit is not None:
            return ECCResult(data, check_bits, syndrome, True, True, False, error_bit)

        # A non-zero syndrome that is not one of the data columns is either
        # a check-bit error or an uncorrectable multi-bit condition.  The
        # device exposes it as an error, but does not alter the data.
        return ECCResult(data, check_bits, syndrome, True, False, False, None)

    def _generate_check_bits_exact(self, data: int) -> int:
        if self.data_bits == 8:
            rows = self._CHECK_ROWS_8
            check_count = 5
        else:
            rows = self._CHECK_ROWS_16
            check_count = 6
        result = 0
        for check_index in range(check_count):
            parity = 0
            for bit in rows[check_index]:
                parity ^= (data >> bit) & 1
            if check_index < 2:
                parity ^= 1  # CB0/CB1 are XNOR in the master.
            result |= parity << check_index
        return result

    def _syndrome_to_data_bit(self, syndrome: int) -> int | None:
        if self.data_bits == 8:
            rows = self._CHECK_ROWS_8
            count = 5
        else:
            rows = self._CHECK_ROWS_16
            count = 6
        for bit in range(self.data_bits):
            column = 0
            for check_index in range(count):
                if bit in rows[check_index]:
                    column |= 1 << check_index
            if column == syndrome:
                return bit
        return None

    def _encode(self, data: int) -> int:
        data &= self.data_mask
        return data | (self._generate_check_bits_exact(data) << self.data_bits)

    def _build_code_word(self, data: int, check_bits: int) -> int:
        return (data & self.data_mask) | ((check_bits & self.check_mask) << self.data_bits)

    def _extract_data(self, code_word: int) -> int:
        return code_word & self.data_mask

    # Table 5, Operation 0 (8-bit EDCU) and Operation 1 (16-bit EDCU /
    # master).  Indices are Intel data-bit numbers D0..D15.  CB0 and CB1
    # are XNOR; all remaining check-bit rows are XOR.
    _CHECK_ROWS_8 = (
        (0, 1, 3, 5, 6),
        (0, 2, 5, 7),
        (1, 2, 4, 6, 7),
        (0, 1, 2, 3, 4),
        (3, 4, 5, 6, 7),
    )
    _CHECK_ROWS_16 = (
        (0, 1, 3, 5, 6, 8, 11, 13),
        (0, 2, 5, 7, 9, 11, 12, 14),
        (1, 2, 4, 6, 7, 10, 12, 15),
        (0, 1, 2, 3, 4, 8, 9, 10),
        (3, 4, 5, 6, 7, 13, 14, 15),
        (3, 8, 9, 10, 11, 12, 13, 14, 15),
    )
