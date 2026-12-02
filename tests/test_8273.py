# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.sdlc8273 import Intel8273, Intel8273IOAdapter


def issue(dev, command, parameters=()):
    dev.write_command(command)
    for value in parameters:
        dev.write_parameter(value)


def test_8273_status_and_register_commands():
    dev = Intel8273()
    dev.write_command(dev.SET_OPERATING_MODE)
    assert dev.status & dev.STATUS_COMMAND_BUSY
    dev.write_parameter(0x05)
    assert dev.operating_mode == 0x05
    assert dev.result_full
    assert dev.read_result() == 0
    issue(dev, dev.READ_PORT_B)
    assert dev.read_result() == 0


def test_8273_port_b_set_and_reset_masks():
    dev = Intel8273()
    issue(dev, dev.SET_PORT_B_BITS, [0x05])
    assert dev.port_b == 0x05
    issue(dev, dev.RESET_PORT_B_BITS, [0x01])
    assert dev.port_b == 0x04


def test_8273_transmit_frame_non_dma():
    dev = Intel8273()
    issue(dev, dev.TRANSMIT_FRAME, [4, 0, 0x01, 0x03])
    assert dev.transfer_direction == "tx"
    for value in b"ABCD":
        dev.write_data(value)
    assert dev.tx_buffer == b"ABCD"
    assert dev.tx_result_available
    assert dev.tx_interrupt
    assert dev.read_tx_result() == dev.TX_FRAME_COMPLETE
    assert not dev.tx_interrupt


def test_8273_receive_frame_non_dma():
    dev = Intel8273()
    issue(dev, dev.GENERAL_RECEIVE, [8, 0])
    dev.receive_frame(b"HELLO")
    assert dev.rx_result_available
    assert dev.rx_interrupt
    assert bytes(dev.read_data() for _ in range(5)) == b"HELLO"
    assert dev.read_rx_result() == dev.RX_A1_MATCH


def test_8273_selective_receive_address_match():
    dev = Intel8273()
    issue(dev, dev.SELECTIVE_RECEIVE, [8, 0, 0x12, 0x34])
    dev.receive_frame(bytes([0x56, 0x03]) + b"DATA")
    assert not dev.rx_result_available
    dev.receive_frame(bytes([0x12, 0x03]) + b"DATA")
    assert dev.rx_result_available
    assert dev.read_data() == 0x12


def test_8273_mode_register_masks():
    dev = Intel8273()
    issue(dev, dev.SET_SERIAL_IO_MODE, [0x07])
    assert dev.serial_io_mode == 0x07
    issue(dev, dev.RESET_SERIAL_IO_MODE, [0x02])
    assert dev.serial_io_mode == 0x05
    issue(dev, dev.SET_DATA_TRANSFER_MODE, [1])
    assert dev.data_transfer_mode == 1
    issue(dev, dev.SET_ONE_BIT_DELAY, [0x80])
    assert dev.one_bit_delay == 0x80


def test_8273_state_round_trip_and_adapter():
    dev = Intel8273()
    issue(dev, dev.GENERAL_RECEIVE, [16, 0])
    dev.receive_frame(b"state")
    state = dev.save_state()
    restored = Intel8273()
    restored.load_state(state)
    assert restored.save_state() == state
    adapter = Intel8273IOAdapter(restored, 0x388)
    assert adapter.read(0x388) == restored.status
    assert adapter.read(0x389) == restored.result


def test_8085_machine_can_attach_8273():
    from emulator.bus.io import IOBus
    from emulator.bus.memory import MemoryBus
    from emulator.core.clock import Clock
    from emulator.devices.mcs80 import MCS80Bus
    from emulator.machines.intel8085 import Intel8085Machine

    memory = MemoryBus(16)
    io = IOBus(16)
    machine = Intel8085Machine(
        memory=memory, io=io, clock=Clock(3_072_000), bus=MCS80Bus(memory=memory, io=io)
    )
    dev = machine.attach_8273(base_port=0x388)
    assert dev is machine.devices["sdlc8273"].device
    io.write(0x388, dev.READ_PORT_B)
    assert io.read(0x389) == 0
