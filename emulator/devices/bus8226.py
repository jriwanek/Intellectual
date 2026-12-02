# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from emulator.devices.bus8216 import Intel8216


class Intel8226(Intel8216):
    """Intel 8226 four-bit inverting bidirectional bus driver.

    The 8226 has the same active-low CS and DIEN direction boundary as the
    8216, but both driven directions invert their four-bit data values.
    """

    name = "intel-8226"

    @property
    def db_output(self) -> int | None:
        value = super().db_output
        return None if value is None else value ^ 0x0F

    @property
    def do_output(self) -> int | None:
        value = super().do_output
        return None if value is None else value ^ 0x0F
