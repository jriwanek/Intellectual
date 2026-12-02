# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4308


def test_4308_has_1024_byte_mask_rom():
    d = Intel4308(program=bytes([0x12, 0x34]), chip=2)
    assert d.read_program(0) == 0x12
    assert d.read_program(1) == 0x34
    assert d.read_program(0x3FF) == 0
    assert d.chip == 2


def test_4308_rom_is_read_only():
    d = Intel4308()
    try:
        d.write_program(0, 0xAA)
    except TypeError:
        pass
    else:
        raise AssertionError("4308 ROM write unexpectedly succeeded")


def test_4308_direct_input_and_output_lines():
    d = Intel4308(io_modes=["input", "output", "input", "output"])
    d.set_input(0x5)
    d.write_io(0xA)
    assert d.read_io() == 0xF
    assert d.peek(1) == 0x5
    assert d.peek(3) == 0xA


def test_4308_buffered_input_requires_strobe():
    d = Intel4308(io_modes=["input"] * 4, buffered_inputs=[True, False, False, False])
    d.set_input(0x1)
    assert d.read_io() == 0x0
    d.set_strobe(True)
    assert d.read_io() == 0x1
    d.set_input(0x0)
    assert d.read_io() == 0x1
    d.set_strobe(False)
    d.set_strobe(True)
    assert d.read_io() == 0x0


def test_4308_input_inversion_is_per_line():
    d = Intel4308(io_modes=["input"] * 4, input_invert=[True, False, False, False])
    d.set_input(0x1)
    assert d.read_io() & 0x1 == 0
    d.set_input(0x0)
    assert d.read_io() & 0x1 == 1


def test_4308_output_clear_can_be_selected_per_line():
    d = Intel4308(io_modes=["output"] * 4, clear_on_strobe=[True, False, True, False])
    d.write_io(0xF)
    d.set_strobe(True)
    assert d.peek(3) == 0xA


def test_4308_output_inversion_is_per_line():
    d = Intel4308(io_modes=["output"] * 4, output_invert=[True, False, False, False])
    d.write_io(0x1)
    assert d.peek(3) == 0x1
    assert d.read_io() & 0x1 == 0


def test_4308_state_round_trip_preserves_options_and_io():
    d = Intel4308(
        program=bytes([0xA5]),
        chip=3,
        io_modes=["input", "output", "input", "output"],
        input_invert=[True, False, False, False],
        output_invert=[False, True, False, False],
        buffered_inputs=[True, False, False, False],
        clear_on_strobe=[False, True, False, False],
    )
    d.set_input(0x5)
    d.set_strobe(True)
    d.write_io(0xA)
    state = d.save_state()
    d.reset()
    d.load_state(state)
    assert d.save_state() == state
    assert d.read_program(0) == 0xA5
    assert d.read_io() == 0xC


def test_4308_replaces_four_4001_program_windows_on_mcs4_bus():
    from emulator.devices.mcs4 import MCS4Bus

    b = MCS4Bus()
    d = Intel4308(program=bytes([0xA5, 0x5A]), chip=2)
    b.attach_4308(d)
    assert b.read_program(0x800) == 0xA5
    assert b.read_program(0x801) == 0x5A
    assert b.read_program(0xBFF) == 0
    assert b.read_program(0x400) == 0


def test_4308_src_low_nibble_selects_device_and_port():
    from emulator.devices.mcs4 import MCS4Bus

    b = MCS4Bus()
    d = Intel4308(io_modes=["output"] * 4, chip=2)
    b.attach_4308(d)
    assert b.write_4308_io(0x09, 0xA)
    assert d.io_output == 0xA
    assert b.read_4308_io(0x09) == 0xA
    assert b.write_4308_io(0x05, 0x5) is False


def test_4308_cpu_wrr_uses_full_src_port_selection():
    from emulator.cpu.intel4004 import Intel4004
    from emulator.devices.mcs4 import MCS4Bus

    b = MCS4Bus()
    d = Intel4308(io_modes=["output"] * 4, chip=2)
    b.attach_4308(d)
    cpu = Intel4004(b)
    cpu.state.src = 0x19
    cpu.accumulator = 0x7
    cpu._io(2)
    assert d.io_output == 0x7


def test_4308_routes_through_4040_mcs40_program_bus():
    from emulator.devices.mcs40 import MCS40Bus

    b = MCS40Bus()
    d = Intel4308(program=bytes([0x3C]), chip=1)
    b.attach_4308(d)
    assert b.read_program(0x0400) == 0x3C
    assert b.read_program(0x1400) == 0x3C
    assert b.read_program(0x0800) == 0


def test_4004_machine_preserves_attached_4308_state():
    from emulator.machines.intel4004 import Intel4004Machine

    machine = Intel4004Machine.create()
    d = machine.attach_4308(Intel4308(chip=3, io_modes=["output"] * 4))
    d.write_io(0xA)
    state = machine.save_state()
    machine.reset()
    machine.load_state(state)
    restored = machine.mcs4_bus.rom_4308[3]
    assert restored.io_output == 0xA
    assert restored.chip == 3
