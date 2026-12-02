# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Any

from emulator.devices.decoder8205 import Intel8205
from emulator.devices.device import Device


class IntelISBC544IODecoder(Device):
    """iSBC 544 I/O chip-select boundary using the board's 8205 decoder.

    Intel's iSBC 544 hardware reference describes PROM A50 as producing a
    four-bit encoded chip-select value.  The low three bits feed the A0-A2
    inputs of 8205 A32 and bit 3 gates the decoder enable.  The resulting
    active-low 8205 output selects one of the board's on-board devices.

    This models the documented logical decode boundary only.  It does not
    claim to reproduce PROM propagation delay, PCB wiring delays, or the
    remainder of the iSBC 544 bus controller.
    """

    name = "isbc-544-io-decoder"

    CHIP_SELECT_NAMES = {
        0x0: "eprom-0",
        0x1: "eprom-1",
        0x4: "usart-0",
        0x5: "usart-1",
        0x6: "usart-2",
        0x7: "usart-3",
        0x8: "pit-0",
        0x9: "pit-1",
        0xA: "ppi-ram",
        0xB: "master-mode",
        0xC: "master-mode-reset",
        0xD: "pic",
        0xE: "dynamic-ram",
        0xF: None,
    }

    # The programmed I/O decode PROM entries documented in Table C-2 of the
    # iSBC 544 Hardware Reference Manual, for the standard board I/O map.
    IO_CHIP_SELECT_CODES = {
        0xD0: 0x4,
        0xD1: 0x4,
        0xD2: 0x5,
        0xD3: 0x5,
        0xD4: 0x6,
        0xD5: 0x6,
        0xD6: 0x7,
        0xD7: 0x7,
        0xD8: 0x8,
        0xD9: 0x8,
        0xDA: 0x8,
        0xDB: 0x8,
        0xDC: 0x9,
        0xDD: 0x9,
        0xDE: 0x9,
        0xDF: 0x9,
        0xE4: 0xB,
        0xE5: 0xC,
        0xE6: 0xD,
        0xE7: 0xD,
        0xE8: 0xA,
        0xE9: 0xA,
        0xEA: 0xA,
        0xEB: 0xA,
        0xEC: 0xA,
        0xED: 0xA,
        0xEE: 0xA,
        0xEF: 0xA,
    }

    def __init__(self) -> None:
        self.decoder = Intel8205()
        self.port = 0
        self.chip_select_code = 0xF
        self.selected_output = None
        self.selected_device = None
        self.decode_port(self.port)

    def decode_code(self, code: int) -> None:
        code = int(code)
        if not 0 <= code <= 0xF:
            raise ValueError("iSBC 544 chip-select code must be 0..15")
        self.chip_select_code = code
        self.decoder.set_address(code & 0x07)
        enabled = code != 0xF
        self.decoder.set_enable(not enabled, not enabled, enabled)
        if self.decoder.enabled:
            self.selected_output = self.decoder.address
            self.selected_device = self.CHIP_SELECT_NAMES.get(code)
        else:
            self.selected_output = None
            self.selected_device = None

    def decode_port(self, port: int) -> None:
        port = int(port)
        if not 0 <= port <= 0xFF:
            raise ValueError("iSBC 544 I/O port must be 0..255")
        self.port = port
        self.decode_code(self.IO_CHIP_SELECT_CODES.get(port, 0xF))

    def output(self, index: int) -> int:
        return self.decoder.output(index)

    def peek(self, port: int = 0) -> int:
        if not 0 <= port < 8:
            raise ValueError("decoder output must be 0..7")
        return self.decoder.output(port)

    def reset(self) -> None:
        self.decoder.reset()
        self.port = 0
        self.chip_select_code = 0xF
        self.selected_output = None
        self.selected_device = None

    def save_state(self) -> dict[str, Any]:
        return {
            "port": self.port,
            "chip_select_code": self.chip_select_code,
            "decoder": self.decoder.save_state(),
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.port = int(state.get("port", 0))
        self.decode_code(int(state.get("chip_select_code", 0xF)))
        self.decoder.load_state(state.get("decoder", self.decoder.save_state()))
        self.selected_output = self.decoder.address if self.decoder.enabled else None
        self.selected_device = (
            self.CHIP_SELECT_NAMES.get(self.chip_select_code) if self.decoder.enabled else None
        )
