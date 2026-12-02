# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import pytest

from emulator.devices import Intel8604, Intel8702A


def test_8604_geometry_and_programming() -> None:
    prom = Intel8604()
    assert prom.size == 512
    assert prom.read_program(0) == 0
    prom.set_programming_enabled(True)
    prom.program_byte(0x123, 0xA5)
    assert prom.read_program(0x123) == 0xA5
    with pytest.raises(ValueError):
        prom.program_byte(0x123, 0x05)
    with pytest.raises(PermissionError):
        prom.erase()


def test_8604_program_image_and_state() -> None:
    prom = Intel8604(b"ABC")
    prom.set_programming_enabled(True)
    prom.program(b"\x10\x20", offset=10)
    state = prom.save_state()
    restored = Intel8604()
    restored.load_state(state)
    assert restored.read_program(0) == ord("A")
    assert restored.read_program(10) == 0x10
    assert restored.read_program(11) == 0x20


def test_8702a_program_and_uv_erase() -> None:
    prom = Intel8702A()
    assert prom.size == 256
    assert prom.read_program(0xFF) == 0
    prom.set_programming_enabled(True)
    prom.program_byte(0xFF, 0x81)
    assert prom.read_program(0xFF) == 0x81
    prom.erase()
    assert prom.read_program(0xFF) == 0


def test_prom_cpu_write_is_not_programming_operation() -> None:
    prom = Intel8702A()
    with pytest.raises(PermissionError):
        prom.write(0, 0xFF)


def test_selected_read_boundary() -> None:
    prom = Intel8604(b"X", selected=False)
    assert prom.read_data(0) is None
    assert prom.peek(0) == ord("X")
    prom.set_selected(True)
    assert prom.read(0) == ord("X")
