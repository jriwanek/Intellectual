# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.core.clock import Clock


def test_clock_advances_and_resets() -> None:
    clock = Clock(1_000_000)
    clock.advance(10)
    assert clock.total_cycles == 10

    clock.reset()
    assert clock.total_cycles == 0


def test_clock_rejects_negative_cycles() -> None:
    with pytest.raises(ValueError):
        Clock(1).advance(-1)
