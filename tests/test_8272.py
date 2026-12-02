# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.fdc8272 import (
    Intel8272,
    Intel8272A,
    Intel8272Drive,
    Intel8272IOAdapter,
    NECuPD765A,
)


def command(dev, values):
    for value in values:
        dev.write_data(value)


def read_result(dev):
    return [dev.read_data() for _ in range(7) if dev.result]


def test_8272_main_status_command_and_data_direction():
    dev = Intel8272()
    assert dev.read(dev.STATUS) & dev.STATUS_RQM
    command(dev, [dev.SPECIFY, 0xDF, 0x02])
    assert dev.specify_srt == 0x0D
    assert not dev.result
    command(dev, [dev.SENSE_DRIVE_STATUS, 0x00])
    assert dev.read_data() & 0x30 == 0x30
    assert not dev.result


def test_8272_read_and_write_sector():
    drive = Intel8272Drive()
    drive.write_sector(3, 1, b"hello".ljust(512, b"!"))
    dev = Intel8272(drives=[drive] + [Intel8272Drive() for _ in range(3)])
    command(dev, [dev.READ_DATA, 0x00, 3, 0, 1, 2, 1, 0x1B, 0xFF])
    data = bytes(dev.read_data() for _ in range(512))
    assert data[:5] == b"hello"
    assert dev.result
    assert dev.result[:3] == bytes((0, 0, 0))
    result = read_result(dev)
    assert result[3:6] == [3, 0, 1]

    command(dev, [dev.WRITE_DATA, 0x00, 4, 0, 2, 2, 2, 0x1B, 0xFF])
    for value in range(256):
        dev.write_data(value)
    for value in range(256):
        dev.write_data(value ^ 0xFF)
    assert drive.read_sector(4, 2) == bytes(range(256)) + bytes(
        value ^ 0xFF for value in range(256)
    )


def test_8272_seek_recalibrate_and_sense_interrupt_status():
    dev = Intel8272()
    command(dev, [dev.SEEK, 2, 17])
    assert dev.interrupt
    command(dev, [dev.SENSE_INTERRUPT_STATUS])
    assert dev.read_data() == dev.ST0_SEEK_END | 2
    assert dev.read_data() == 17
    assert not dev.interrupt

    command(dev, [dev.RECALIBRATE, 2])
    command(dev, [dev.SENSE_INTERRUPT_STATUS])
    assert dev.read_data() == dev.ST0_SEEK_END | 2
    assert dev.read_data() == 0


def test_8272_format_track_consumes_id_fields():
    dev = Intel8272()
    command(dev, [dev.FORMAT_TRACK, 0x00, 2, 2, 0x1B, 0xE5])
    for sector in (1, 2):
        for value in (0, 0, sector, 2):
            dev.write_data(value)
    assert dev.drives[0].read_sector(0, 1) == bytes([0xE5]) * 512
    assert dev.drives[0].read_sector(0, 2) == bytes([0xE5]) * 512
    assert dev.result


def test_8272_state_and_io_adapter_round_trip():
    dev = Intel8272()
    adapter = Intel8272IOAdapter(dev, 0xF4)
    command(dev, [dev.SEEK, 1, 9])
    state = dev.save_state()
    restored = Intel8272()
    restored.load_state(state)
    assert restored.save_state() == state
    assert adapter.read(0xF4) & dev.STATUS_RQM


def test_8085_machine_can_attach_8272():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    memory = MemoryBus(16)
    io = IOBus(8)
    machine = Intel8085Machine(
        memory=memory, io=io, clock=Clock(3_072_000), bus=MCS80Bus(memory=memory, io=io)
    )
    dev = machine.attach_8272(base_port=0xF4)
    assert dev is machine.devices["fdc8272"].device
    io.write(0xF5, dev.SENSE_DRIVE_STATUS)
    io.write(0xF5, 0x00)
    assert io.read(0xF4) & dev.STATUS_RQM


def test_8272_family_explicit_identities_share_documented_core():
    base = Intel8272()
    a = Intel8272A()
    nec = NECuPD765A()
    assert base.name == "intel-8272"
    assert a.name == "intel-8272a"
    assert nec.name == "nec-upd765a"
    assert isinstance(a, Intel8272)
    assert isinstance(nec, Intel8272A)
    assert a._command_length(a.READ_DATA) == base._command_length(base.READ_DATA)


def test_8272_specify_timer_conversions_and_clock_scaling():
    dev = Intel8272(clock_hz=8_000_000)
    command(dev, [dev.SPECIFY, 0xFF, 0xFE])
    assert dev.step_rate_ms == 1.0
    assert dev.head_unload_ms == 240.0
    assert dev.head_load_ms == 254.0
    assert dev.specify_timing_ms() == {
        "step_rate_ms": 1.0,
        "head_unload_ms": 240.0,
        "head_load_ms": 254.0,
    }

    slower = Intel8272(clock_hz=4_000_000)
    command(slower, [slower.SPECIFY, 0xFF, 0xFE])
    assert slower.step_rate_ms == 2.0
    assert slower.head_unload_ms == 480.0
    assert slower.head_load_ms == 508.0


def test_8272_specify_timer_state_round_trip_preserves_clock():
    dev = Intel8272(clock_hz=4_000_000)
    command(dev, [dev.SPECIFY, 0xD3, 0x41])
    state = dev.save_state()
    restored = Intel8272()
    restored.load_state(state)
    assert restored.clock_hz == 4_000_000
    assert restored.specify_timing_ms() == dev.specify_timing_ms()
    assert restored.save_state() == state


def test_8272a_records_documented_vco_sync_difference():
    base = Intel8272()
    a = Intel8272A()
    nec = NECuPD765A()
    assert base.vco_sync_inhibited_in_data_field is True
    assert base.vco_sync_timing_mode == "8272"
    assert a.vco_sync_inhibited_in_data_field is False
    assert a.vco_sync_timing_mode == "8272a"
    assert nec.vco_sync_inhibited_in_data_field is False
