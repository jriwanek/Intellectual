# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.gpib829x import GPIBBus, Intel8291, Intel8292


def test_8291_talk_and_receive():
    bus = GPIBBus()
    d = Intel8291(bus=bus)
    d.addressed_talker = True
    assert d.talk(0x41)
    d.receive(0x42)
    assert d.read_register(0) == 0x42


def test_8291_addresses_and_state():
    d = Intel8291()
    d.write_register(6, 0x12)
    d.write_register(6, 0x80 | 0x17)
    d.write_register(7, 0x0A)
    s = d.save_state()
    e = Intel8291()
    e.load_state(s)
    assert (e.primary_address, e.secondary_address, e.eos) == (0x12, 0x17, 0x0A)


def test_8292_control_and_ifc():
    b = GPIBBus()
    d = Intel8292(bus=b)
    d.request_control()
    assert d.cic and d.task_complete
    d.send_ifc()
    assert b.ifc and d.special_event


def test_8292_ren_atn():
    b = GPIBBus()
    d = Intel8292(bus=b)
    d.write_command(0x14)
    assert d.ren and not b.ren and not b.atn
    d.write_command(0x20)
    assert not d.atn and b.atn


def test_8292_acknowledge():
    d = Intel8292()
    d.request_control()
    assert d.acknowledge() & 0x82 == 0x82
    assert not d.interrupt


def test_8291_interrupt_registers_and_serial_poll():
    d = Intel8291()
    d.write_register(1, 0x01)
    d.receive(0x55, eoi=True)
    assert d.read_register(1) & 0x11 == 0x11
    d.write_register(3, 0x40)
    assert not d.bus.srq
    assert d.read_register(3) & 0x40


def test_8291_parallel_poll_response():
    d = Intel8291()
    d.parallel_poll_enable = True
    d.parallel_poll_line = 3
    d.parallel_poll_sense = True
    d.parallel_poll_flag = True
    assert d.parallel_poll_response() == 0x08
    d.parallel_poll_flag = False
    assert d.parallel_poll_response() == 0


def test_8291_command_address_and_control_messages():
    d = Intel8291()
    d.primary_address = 5
    d.process_command(0x25)
    assert d.addressed_listener
    d.process_command(0x5F)
    assert not d.addressed_talker
    d.process_command(0x01)
    assert d.local_lockout


def test_8291_address_mode_2_primary_secondary():
    d = Intel8291()
    d.write_register(4, 0x02)
    d.write_register(6, 0x05)
    d.write_register(6, 0x80 | 0x12)
    d.process_command(0x25)
    assert d.secondary_pending and not d.addressed_listener
    d.process_command(0x32)
    assert d.addressed_listener and not d.secondary_pending


def test_8291_address_mode_3_secondary_validation():
    d = Intel8291()
    d.write_register(4, 0x03)
    d.write_register(6, 0x05)
    d.write_register(1, 0xFF)
    d.process_command(0x25)
    assert d.secondary_pending
    d.process_command(0x32)
    assert d.rfd_holdoff and d.command_pass_through == 0x32
    d.write_register(5, 0x0F)
    assert d.addressed_listener and not d.rfd_holdoff
    d.process_command(0x25)
    d.process_command(0x32)
    d.write_register(5, 0x07)
    assert not d.addressed_listener and not d.rfd_holdoff


def test_8291_auxiliary_registers_and_commands():
    d = Intel8291()
    d.write_register(5, 0x9A)
    assert d.auxiliary_a == 0x1A
    d.write_register(5, 0xB5)
    assert d.auxiliary_b == 0x15
    d.write_register(5, 0x09)
    assert d.parallel_poll_flag
    d.write_register(5, 0x01)
    assert not d.parallel_poll_flag
    d.write_register(5, 0x04)
    assert d.trigger


def test_8293_electrical_limits_and_schmitt_receiver():
    from emulator.devices.gpib829x import Intel8293

    d = Intel8293()
    assert d.electrical_limits["vil_max_v"] == 0.8
    assert d.electrical_limits["vih_min_v"] == 2.0
    assert d.electrical_limits["hysteresis_min_v"] == 0.4
    assert d.electrical_limits["hysteresis_max_v"] == 0.6
    assert d.sink_current_ma == 48
    assert not d.receiver_level(0.9)
    assert not d.receiver_level(1.3)
    assert d.receiver_level(1.7)
    assert d.receiver_level(1.3)


def test_8293_power_down_and_state_round_trip():
    from emulator.devices.gpib829x import Intel8293

    d = Intel8293()
    d.set_powered(False)
    assert not d.powered and not d.output_enable
    assert d.power_down_leakage_max_ua() == 10
    state = d.save_state()
    e = Intel8293()
    e.load_state(state)
    assert not e.powered and not e.output_enable


def test_8291_gpiB_three_wire_data_handshake():
    bus = GPIBBus()
    talker = Intel8291(bus=bus)
    listener = Intel8291(bus=bus)
    talker.addressed_talker = True
    listener.addressed_listener = True
    assert talker.talk(0xA5, eoi=True)
    assert bus.transfer_pending and not bus.dav and not bus.eoi
    listener.receive()
    assert listener.read_register(0) == 0xA5
    assert not bus.transfer_pending and bus.dav and bus.ndac and bus.nrfd


def test_gpib_bus_reset_preserves_observers_and_clears_handshake():
    bus = GPIBBus()
    events = []
    bus.listeners.append(lambda value: events.append(value.data))
    bus.begin_transfer(0x55)
    bus.reset()
    bus.drive(data=0xAA)
    assert events == [0x55, 0xAA]
    assert bus.transfer_pending is False and bus.dav and bus.nrfd and bus.ndac


def test_8291_handshake_state_boundaries():
    bus = GPIBBus()
    talker = Intel8291(bus=bus)
    listener = Intel8291(bus=bus)
    talker.addressed_talker = True
    listener.addressed_listener = True
    assert talker.talk(0x66)
    assert bus.transfer_phase == "source_valid"
    assert talker.source_handshake_state == "STRS"
    listener.receive()
    assert bus.transfer_phase == "complete"
    assert listener.acceptor_handshake_state == "ACDS"
    assert listener.listener_state == "LACS"


def test_8292_take_control_synchronously_waits_for_atn():
    bus = GPIBBus()
    d = Intel8292(bus=bus)
    bus.drive(atn=False)
    assert not d.take_control_synchronously()
    assert d.control_pending and d.controller_state == "CSWS"
    bus.drive(atn=True)
    d.tick()
    assert d.cic and not bus.atn and d.controller_state == "CACS"


def test_8292_release_control_releases_atn():
    bus = GPIBBus()
    d = Intel8292(bus=bus)
    d.request_control()
    assert d.cic and not bus.atn
    d.release_control()
    assert not d.cic and bus.atn and d.controller_state == "CIDS"


def test_8291_interrupt_bit_positions_and_dma_masks():
    d = Intel8291()
    d.write_register(2, 0x30)  # DMAI + DMAO
    d.receive(0x44)
    assert d.read_register(1) & 0x01 == 0x01
    assert d.dma_request
    assert d.read_register(0) == 0x44
    assert not d.dma_request
    d.addressed_talker = True
    assert d.talk(0x55)
    assert d.read_register(1) & 0x02 == 0x02
    assert d.dma_request


def test_8291_interrupt_status_read_clears_bi_but_dma_pending_until_data_read():
    d = Intel8291()
    d.write_register(2, 0x10)
    d.receive(0x66)
    assert d.dma_request
    assert d.read_register(1) & 0x01
    assert d.dma_request
    assert d.read_register(0) == 0x66
    assert not d.dma_request


def test_8291_documented_register_map_and_address01_selection():
    d = Intel8291()
    d.write_register(1, 0xA5)
    d.write_register(2, 0x30)
    d.write_register(3, 0x40)
    d.write_register(4, 0x02)
    d.write_register(6, 0x05)
    d.write_register(6, 0x80 | 0x12)
    d.write_register(7, 0x7E)
    assert d.interrupt_enable1 == 0xA5
    assert d.interrupt_enable2 == 0x30
    assert d.serial_poll_mode == 0x40
    assert d.address_mode == 0x02
    assert (d.address0, d.address1, d.eos) == (5, 0x12, 0x7E)
    assert d.read_register(6) == 5
    assert d.read_register(7) == 0x12


def test_8291_address01_disable_bits():
    d = Intel8291()
    d.addressed_talker = True
    d.addressed_listener = True
    d.write_register(6, 0x40 | 0x05)
    assert not d.addressed_talker
    assert d.addressed_listener
    d.addressed_talker = True
    d.write_register(6, 0x20 | 0x05)
    assert not d.addressed_listener


def test_8291_8293_documented_tr1_tr2_wiring():
    from emulator.devices.gpib829x import GPIBBus, Intel8291, Intel8293

    bus = GPIBBus()
    d = Intel8293(bus=bus, mode=1)
    c = Intel8293(bus=bus, mode=0)
    u = Intel8291(bus=bus)
    u.attach_8293(d, c)
    assert u.data_transceiver is d and u.control_transceiver is c
    assert not d.t_r1 and not d.t_r2 and not c.t_r1 and not c.t_r2
    u.addressed_talker = True
    assert u.talk(0x5A)
    assert d.t_r1 and d.t_r2
    assert c.t_r1 and c.t_r2
    assert d.bus_lines["DIO1"] == bool(bus.data & 1)


def test_8291_8293_requires_documented_modes_and_shared_bus():
    from emulator.devices.gpib829x import GPIBBus, Intel8291, Intel8293

    b1 = GPIBBus()
    b2 = GPIBBus()
    u = Intel8291(bus=b1)
    try:
        u.attach_8293(Intel8293(bus=b2, mode=1), Intel8293(bus=b1, mode=0))
    except ValueError:
        pass
    else:
        raise AssertionError("cross-bus 8293 attachment must fail")
