# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.fdc8271 import Intel8271, Intel8271Drive, Intel8271IOAdapter


def issue(dev, command, parameters=()):
    dev.write_command(command)
    for value in parameters:
        dev.write_parameter(value)


def test_8271_status_register_flags_command_and_parameter_phase():
    dev = Intel8271()
    dev.write_command(0x1B)
    assert dev.read(dev.COMMAND) & dev.STATUS_COMMAND_BUSY
    assert dev.read(dev.COMMAND) & dev.STATUS_COMMAND_FULL
    dev.write_parameter(10)
    assert dev.read(dev.PARAMETER) == 0
    assert not dev.interrupt


def test_8271_seek_and_result_interrupt():
    dev = Intel8271()
    issue(dev, 0x1B, [17])
    assert dev.drives[0].current_track == 17
    assert dev.result_full
    assert dev.interrupt
    assert dev.read(dev.PARAMETER) == 0
    assert not dev.interrupt


def test_8271_read_sector_non_dma_transfer():
    drive = Intel8271Drive()
    drive.write_sector(2, 3, b"hello".ljust(128, b"!"))
    dev = Intel8271(drives=[drive, Intel8271Drive()])
    issue(dev, dev.READ_DATA, [2, 3, 0])
    assert dev.read(dev.COMMAND) & dev.STATUS_NON_DMA_REQUEST
    data = bytes(dev.read(dev.DATA) for _ in range(128))
    assert data[:5] == b"hello"
    assert dev.result_full
    assert dev.read(dev.PARAMETER) == 0


def test_8271_write_sector_non_dma_transfer():
    drive = Intel8271Drive()
    dev = Intel8271(drives=[drive, Intel8271Drive()])
    issue(dev, dev.WRITE_DATA, [1, 4, 0])
    for value in range(128):
        dev.write_data(value)
    assert drive.read_sector(1, 4) == bytes(range(128))
    assert dev.result_full
    assert dev.read(dev.PARAMETER) == 0


def test_8271_write_protect_reports_error():
    drive = Intel8271Drive(write_protected=True)
    dev = Intel8271(drives=[drive, Intel8271Drive()])
    issue(dev, dev.WRITE_DATA, [1, 1, 0])
    assert dev.result_full
    assert dev.read(dev.PARAMETER) == 0x20


def test_8271_drive_status_and_special_registers():
    drive = Intel8271Drive(current_track=7, write_protected=True)
    dev = Intel8271(drives=[drive, Intel8271Drive()])
    issue(dev, 0x2C)
    status = dev.read(dev.PARAMETER)
    assert status & 0x80
    assert status & 0x40
    assert status & 0x07 == 7
    issue(dev, 0x35, [5, 0x12, 0x34, 0x56, 0x78])
    assert dev.read(dev.PARAMETER) == 0
    issue(dev, 0x3A, [6])
    assert dev.read(dev.PARAMETER) == 0x34


def test_8271_state_round_trip_and_adapter():
    drive = Intel8271Drive()
    dev = Intel8271(drives=[drive, Intel8271Drive()])
    drive.write_sector(0, 1, b"x" * 128)
    issue(dev, dev.READ_DATA, [0, 1, 0])
    adapter = Intel8271IOAdapter(dev, 0x80)
    state = dev.save_state()
    restored = Intel8271()
    restored.load_state(state)
    assert restored.save_state() == state
    assert adapter.read(0x80) == dev.status


def test_8085_machine_can_attach_8271():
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
    dev = machine.attach_8271(base_port=0x80)
    assert dev is machine.devices["fdc8271"].device
    io.write(0x80, 0x1B)
    io.write(0x81, 12)
    assert dev.drives[0].current_track == 12
