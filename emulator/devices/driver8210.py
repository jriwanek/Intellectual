# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from .device import Device


class Intel8210(Device):
    """Logical Intel 8210 TTL-to-MOS level shifter and clock driver.

    The 8210 contains four low-voltage drivers and one high-voltage driver.
    EA enables O1/O2, while EB enables O3/O4.  D5-D7 form the three-input
    high-voltage clock-driver function.  The model represents logical levels;
    it does not model the external PNP transistor, analog rise/fall behavior,
    output current, clamp-diode behavior, or the 5 V/12 V power rails.
    """

    name = "intel-8210"

    # Intel 8210 data-sheet switching limits at TA = 0..70 C, VCC = 5 V +/- 5%,
    # VDD = 12 V +/- 5%. These are propagation-plus-rise/fall values measured
    # with 200 pF low-voltage and 350 pF high-voltage loads.
    LOW_DELAY_NS = {"min": 5, "typ": 13, "max": 20}
    HIGH_DELAY_NS = {"min": 10, "typ": 30, "max": 40}
    LOW_TEST_LOAD_PF = 200
    HIGH_TEST_LOAD_PF = 350
    INPUT_CAPACITANCE_PF = {"typ": 6, "max": 12}
    VCC_NOMINAL_V = 5.0
    VCC_TOLERANCE_V = 0.05
    VDD_NOMINAL_V = 12.0
    VDD_TOLERANCE_V = 0.05
    HIGH_VOLTAGE_EXTERNAL_PNP = "2N5057 or equivalent"
    INPUT_LOW_MAX_V = 0.8
    INPUT_HIGH_MIN_V = 2.0
    DATA_INPUT_LOAD_CURRENT_MAX_MA = -0.25
    ENABLE_INPUT_LOAD_CURRENT_MAX_MA = -0.50
    DATA_INPUT_LEAKAGE_MAX_UA = 10
    ENABLE_INPUT_LEAKAGE_MAX_UA = 20
    OUTPUT_LOW_MAX_V = 0.45
    LOW_OUTPUT_HIGH_MIN_VCC_FRACTION = 1.0
    HIGH_OUTPUT_HIGH_MIN_VDD_V = -0.75
    LOW_OUTPUT_SINK_CURRENT_MA = 75
    HIGH_OUTPUT_SINK_CURRENT_MA = 100
    LOW_OUTPUT_SOURCE_CURRENT_MA = -75
    HIGH_OUTPUT_SOURCE_CURRENT_MA = -100
    OUTPUT_CLAMP_DIODES = True
    ABSOLUTE_MAX_VCC_V = 7.0
    ABSOLUTE_MAX_VDD_V = 13.0
    ABSOLUTE_MAX_INPUT_V = 5.5
    ABSOLUTE_MAX_LOW_OUTPUT_V = 7.0
    ABSOLUTE_MAX_HIGH_OUTPUT_V = 13.0

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.d1 = False
        self.d2 = False
        self.d3 = False
        self.d4 = False
        self.d5 = False
        self.d6 = False
        self.d7 = False
        self.ea = False
        self.eb = False
        self._outputs = (False, False, False, False, False)
        self.update()

    def set_inputs(
        self,
        *,
        d1: bool | None = None,
        d2: bool | None = None,
        d3: bool | None = None,
        d4: bool | None = None,
        d5: bool | None = None,
        d6: bool | None = None,
        d7: bool | None = None,
        ea: bool | None = None,
        eb: bool | None = None,
    ) -> tuple[bool, bool, bool, bool, bool]:
        for name, value in (
            ("d1", d1),
            ("d2", d2),
            ("d3", d3),
            ("d4", d4),
            ("d5", d5),
            ("d6", d6),
            ("d7", d7),
            ("ea", ea),
            ("eb", eb),
        ):
            if value is not None:
                setattr(self, name, bool(value))
        return self.update()

    def update(self) -> tuple[bool, bool, bool, bool, bool]:
        """Propagate inputs to O1-O5 at the logical level."""
        self._outputs = (
            self.d1 and self.ea,
            self.d2 and self.ea,
            self.d3 and self.eb,
            self.d4 and self.eb,
            self.d5 and self.d6 and self.d7,
        )
        return self._outputs

    @property
    def timing_ns(self) -> dict[str, dict[str, int]]:
        """Return documented switching limits without inventing a cycle model."""
        return {
            "low_voltage_rise": dict(self.LOW_DELAY_NS),
            "low_voltage_fall": dict(self.LOW_DELAY_NS),
            "high_voltage_rise": dict(self.HIGH_DELAY_NS),
            "high_voltage_fall": dict(self.HIGH_DELAY_NS),
        }

    @property
    def electrical_metadata(self) -> dict[str, object]:
        """Return documented supply, load, and external-driver requirements."""
        return {
            "vcc_nominal_v": self.VCC_NOMINAL_V,
            "vcc_tolerance_percent": self.VCC_TOLERANCE_V * 100,
            "vdd_nominal_v": self.VDD_NOMINAL_V,
            "vdd_tolerance_percent": self.VDD_TOLERANCE_V * 100,
            "low_voltage_test_load_pf": self.LOW_TEST_LOAD_PF,
            "high_voltage_test_load_pf": self.HIGH_TEST_LOAD_PF,
            "input_capacitance_pf": dict(self.INPUT_CAPACITANCE_PF),
            "high_voltage_external_pnp": self.HIGH_VOLTAGE_EXTERNAL_PNP,
            "input_low_max_v": self.INPUT_LOW_MAX_V,
            "input_high_min_v": self.INPUT_HIGH_MIN_V,
            "data_input_load_current_max_ma": self.DATA_INPUT_LOAD_CURRENT_MAX_MA,
            "enable_input_load_current_max_ma": self.ENABLE_INPUT_LOAD_CURRENT_MAX_MA,
            "data_input_leakage_max_ua": self.DATA_INPUT_LEAKAGE_MAX_UA,
            "enable_input_leakage_max_ua": self.ENABLE_INPUT_LEAKAGE_MAX_UA,
            "output_low_max_v": self.OUTPUT_LOW_MAX_V,
            "low_output_source_current_ma": self.LOW_OUTPUT_SOURCE_CURRENT_MA,
            "low_output_sink_current_ma": self.LOW_OUTPUT_SINK_CURRENT_MA,
            "high_output_source_current_ma": self.HIGH_OUTPUT_SOURCE_CURRENT_MA,
            "high_output_sink_current_ma": self.HIGH_OUTPUT_SINK_CURRENT_MA,
            "output_clamp_diodes": self.OUTPUT_CLAMP_DIODES,
            "absolute_max_vcc_v": self.ABSOLUTE_MAX_VCC_V,
            "absolute_max_vdd_v": self.ABSOLUTE_MAX_VDD_V,
            "absolute_max_input_v": self.ABSOLUTE_MAX_INPUT_V,
            "absolute_max_low_output_v": self.ABSOLUTE_MAX_LOW_OUTPUT_V,
            "absolute_max_high_output_v": self.ABSOLUTE_MAX_HIGH_OUTPUT_V,
        }

    def propagation_delay_ns(self, output: int, edge: str = "rise", corner: str = "max") -> int:
        """Return the data-sheet delay-plus-rise/fall value for an output.

        ``output`` 0..3 selects a low-voltage driver and 4 selects the
        high-voltage driver. ``corner`` is min, typ, or max. This is timing
        metadata only; the device still propagates logic immediately.
        """
        output = int(output)
        if not 0 <= output < 5:
            raise ValueError("8210 output must be 0..4")
        if edge not in {"rise", "fall"}:
            raise ValueError("8210 edge must be 'rise' or 'fall'")
        if corner not in {"min", "typ", "max"}:
            raise ValueError("8210 corner must be 'min', 'typ', or 'max'")
        limits = self.HIGH_DELAY_NS if output == 4 else self.LOW_DELAY_NS
        return limits[corner]

    @property
    def outputs(self) -> tuple[bool, bool, bool, bool, bool]:
        return self._outputs

    @property
    def low_voltage_outputs(self) -> tuple[bool, bool, bool, bool]:
        return self._outputs[:4]

    @property
    def high_voltage_output(self) -> bool:
        return self._outputs[4]

    def drive(self, data: int, *, ea: bool = False, eb: bool = False) -> int:
        """Drive D1-D4 from a four-bit value and return O1-O4 as a nibble."""
        data = int(data)
        if not 0 <= data <= 0x0F:
            raise ValueError("8210 low-driver data must be 0..15")
        self.set_inputs(
            d1=bool(data & 0x01),
            d2=bool(data & 0x02),
            d3=bool(data & 0x04),
            d4=bool(data & 0x08),
            ea=ea,
            eb=eb,
        )
        return sum(bit << index for index, bit in enumerate(self.low_voltage_outputs))

    def clock_enable(self, d5: bool, d6: bool, d7: bool) -> bool:
        """Drive O5 from its three documented data inputs."""
        self.set_inputs(d5=d5, d6=d6, d7=d7)
        return self.high_voltage_output

    def peek(self, selector: int = 0) -> int:
        values = self._outputs + (self.ea, self.eb)
        if not 0 <= int(selector) < len(values):
            raise ValueError("8210 peek selector out of range")
        return int(values[int(selector)])

    def save_state(self) -> dict[str, Any]:
        return {
            "d1": self.d1,
            "d2": self.d2,
            "d3": self.d3,
            "d4": self.d4,
            "d5": self.d5,
            "d6": self.d6,
            "d7": self.d7,
            "ea": self.ea,
            "eb": self.eb,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        for name in ("d1", "d2", "d3", "d4", "d5", "d6", "d7", "ea", "eb"):
            setattr(self, name, bool(state[name]))
        self.update()
