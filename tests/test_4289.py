# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.mcs40 import Intel4289


def test_4289_latches_12_bit_program_address_and_decodes_page():
    d = Intel4289()
    d.latch_address_nibble(0x3)
    d.latch_address_nibble(0xA)
    d.latch_address_nibble(0x5)
    assert d.address == 0x5A3
    assert d.address_lines() == {"a0_a7": 0xA3, "c0_c3": 0x5}


def test_4289_src_drives_16_io_channels_and_page_select():
    d = Intel4289()
    d.src(0xB7)
    d.set_io_input(7, 0xD)
    assert d.io_port == 7
    assert d.io_page == 0xB
    assert d.src_address_lines() == {"a0_a7": 0xB7, "c0_c3": 0xB}
    assert d.rdr() == 0xD
    d.wrr(0x6)
    assert d.peek(3, 7) == 0x6


def test_4289_rpm_toggles_first_last_and_selects_lower_then_upper_nibble():
    d = Intel4289()
    d.present_program_word(0xA5)
    assert d.peek(5) == 1
    assert d.execute_rpm() == 0x5
    assert d.peek(5) == 0
    assert d.execute_rpm() == 0xA
    assert d.peek(5) == 1


def test_4289_wpm_toggles_first_last_and_exposes_program_memory_control():
    d = Intel4289()
    assert d.execute_wpm(0xC) == 0xC
    assert d.first_half is False
    assert d.program_memory_strobe
    assert d.out_strobe
    assert d.last_operation == "WPM"


def test_4289_can_use_external_4k_program_memory():
    memory = bytearray(4096)
    memory[0x2A5] = 0x9E
    d = Intel4289(memory)
    assert d.read_program_word(0x2A5) == 0x9E
    assert d.execute_rpm() == 0xE
    assert d.execute_rpm() == 0x9


def test_4289_reset_and_state_roundtrip():
    d = Intel4289()
    d.latch_address(0xABC)
    d.src(0x52)
    d.set_io_input(2, 0x9)
    d.wrr(0x4)
    d.present_program_word(0x87)
    d.execute_rpm()
    state = d.save_state()
    restored = Intel4289()
    restored.load_state(state)
    assert restored.save_state() == state
    d.reset()
    assert d.address == 0
    assert d.src_register == 0
    assert d.first_half


def test_4289_exposes_documented_pin_level_address_and_control_outputs():
    d = Intel4289()
    d.latch_address(0xC37)
    d.set_cpu_pins(data=0x5, opr=0xA, opa=0x3, phi1=True, sync=True, cm=True)
    pins = d.pin_outputs()
    assert pins["a0_a7"] == 0x37
    assert pins["c0_c3"] == 0xC
    assert pins["io_data"] == 0x5
    assert not pins["in_asserted"]
    assert not pins["out_asserted"]
    assert not pins["pm_asserted"]
    assert pins["f_l"]


def test_4289_pin_input_state_round_trips():
    d = Intel4289()
    d.set_cpu_pins(data=0xD, opr=0xB, opa=0x4, phi1=True, phi2=True, sync=True, cm=True)
    state = d.save_state()
    restored = Intel4289()
    restored.load_state(state)
    assert restored.save_state() == state
    assert restored.pin_outputs()["io_data"] == 0xD


def test_4289_forces_program_memory_chip_select_during_rpm_and_wpm():
    d = Intel4289()
    d.latch_address(0x2A5)
    assert d.pin_outputs()["c0_c3"] == 0x2
    d.present_program_word(0xA5)
    d.execute_rpm()
    assert d.pin_outputs()["c0_c3"] == 0xF
    d.reset()
    d.latch_address(0x2A5)
    d.execute_wpm(0x6)
    assert d.pin_outputs()["c0_c3"] == 0xF


def test_4289_f_l_level_selects_lower_then_upper_half_byte():
    d = Intel4289()
    d.present_program_word(0xA5)
    assert d.pin_outputs()["f_l"]
    assert d.execute_rpm() == 0x5
    assert not d.pin_outputs()["f_l"]
    assert d.execute_rpm() == 0xA
    assert d.pin_outputs()["f_l"]


def test_4289_timing_adapter_exposes_all_4040_phases():
    from emulator.cpu.intel4040 import Intel4040, Intel4040Phase
    from emulator.devices.mcs40 import Intel4289TimingAdapter, MCS40Bus

    bus = MCS40Bus(bytes([0x00]))
    cpu = Intel4040(bus)
    interface = Intel4289()
    adapter = Intel4289TimingAdapter(interface)
    cpu.step()
    events = adapter.apply(bus, cpu.timing_events, 0x00, 0)
    assert len(events) == 8
    assert [event.phase for event in events] == [p.value for p in Intel4040Phase]
    assert all(event.operation == "FETCH" for event in events)


def test_4289_timing_adapter_marks_rpm_as_program_memory():
    from emulator.cpu.intel4040 import Intel4040
    from emulator.devices.mcs40 import Intel4289TimingAdapter, MCS40Bus

    bus = MCS40Bus(bytes([0x0E]))
    cpu = Intel4040(bus)
    interface = Intel4289()
    adapter = Intel4289TimingAdapter(interface)
    cpu.state.src = 0x21
    cpu.step()
    events = adapter.apply(bus, cpu.timing_events, 0x0E, 0)
    assert len(events) == 8
    assert all(event.operation == "RPM" for event in events)
    assert all(event.program_memory for event in events)
    assert interface.pin_outputs()["pm_asserted"]


def test_4040_machine_step_timed_connects_optional_4289():
    from emulator.machines.intel4040 import Intel4040Machine

    machine = Intel4040Machine.create(program=b"\x00")
    interface = machine.attach_4289()
    cycles, events = machine.step_timed()
    assert cycles == 8
    assert len(events) == 8
    assert interface.pin_outputs()["a0_a7"] == 0


def test_4289_timing_adapter_distinguishes_wpm_from_io_write():
    from emulator.cpu.intel4040 import Intel4040
    from emulator.devices.mcs40 import Intel4289TimingAdapter, MCS40Bus

    bus = MCS40Bus(bytes([0xE3]))
    cpu = Intel4040(bus)
    interface = Intel4289()
    adapter = Intel4289TimingAdapter(interface)
    cpu.state.src = 0x21
    cpu.step()
    events = adapter.apply(bus, cpu.timing_events, 0xE3, 0)
    assert all(event.operation == "WPM" for event in events)
    assert all(event.program_memory for event in events)
    assert all(event.io_write for event in events)


def test_4040_machine_state_preserves_external_program_write_state():
    from emulator.machines.intel4040 import Intel4040Machine

    machine = Intel4040Machine.create(program=b"\x00")
    machine.mcs40_bus.set_program_write_page(0x12)
    machine.mcs40_bus.write_program_memory_nibble(0x34, 0x5)
    machine.mcs40_bus.write_program_memory_nibble(0x34, 0xA)
    machine.mcs40_bus.rpm_first_half = False
    state = machine.save_state()
    restored = Intel4040Machine.create(program=b"\x00")
    restored.load_state(state)
    assert restored.mcs40_bus.program_write_page == 0x12
    assert restored.mcs40_bus.read_program_write_memory(0x34) == 0xA5
    assert restored.mcs40_bus.program_write_half is True
    assert restored.mcs40_bus.rpm_first_half is False


def test_4289_timing_adapter_uses_4040_rom_bank_for_program_address():
    from emulator.cpu.intel4040 import Intel4040
    from emulator.devices.mcs40 import Intel4289TimingAdapter, MCS40Bus

    bus = MCS40Bus(bytes([0x00]) + bytes(0xFFF))
    bus.program[0x1000] = 0x00
    cpu = Intel4040(bus)
    cpu._rom_bank = 1
    interface = Intel4289()
    adapter = Intel4289TimingAdapter(interface)
    cpu.step()
    events = adapter.apply(bus, cpu.timing_events, 0x00, 0, program_address=0x1000)
    assert all(event.program_address == 0x1000 for event in events)
    assert interface.address == 0x0000


def test_4289_timing_adapter_tracks_src_register():
    from emulator.cpu.intel4040 import Intel4040
    from emulator.devices.mcs40 import Intel4289TimingAdapter, MCS40Bus

    bus = MCS40Bus(bytes([0x00]))
    cpu = Intel4040(bus)
    cpu.state.src = 0xA5
    interface = Intel4289()
    adapter = Intel4289TimingAdapter(interface)
    cpu.step()
    adapter.apply(bus, cpu.timing_events, 0x00, 0, src=cpu.state.src)
    assert interface.src_register == 0xA5


def test_4289_standard_memory_devices_can_be_attached_to_4040_machine():
    from emulator.devices.mcs40 import Intel4316, Intel4702
    from emulator.machines.intel4040 import Intel4040Machine

    machine = Intel4040Machine.create()
    machine.attach_4289()
    rom = machine.attach_4316(Intel4316(program=bytes([0xA5])), base=0x000)
    prom = machine.attach_4702(Intel4702(program=bytes([0x5A])), base=0x800)
    assert machine.mcs40_bus.read_program(0x000) == 0xA5
    assert machine.mcs40_bus.read_program(0x800) == 0x5A
    assert rom.selected
    assert prom.selected
