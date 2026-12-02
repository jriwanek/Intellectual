# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.core.replay import ReplayPlayer, ReplayRecorder
from emulator.devices.serial_endpoint import SerialLogEndpoint
from emulator.machines.historical_serial import (
    ISBC_80_10B_8251_PORT,
    ISBC_80_30_8251_BAUD_CLOCK_COUNT,
    ISBC_80_30_8251_PORT,
    ISBC_80_30_8253_PORT,
    create_isbc_80_10b,
    create_isbc_80_30,
)


def _run_until(machine, predicate, limit=100_000):
    for _ in range(limit):
        if predicate():
            return
        machine.step()
    raise AssertionError("machine did not reach expected serial state")


def test_isbc_80_10b_historical_8251_mapping_and_polled_echo():
    # iSBC 80/10B documents EC/EE as data and ED/EF as control/status.
    machine = create_isbc_80_10b()
    endpoint = SerialLogEndpoint()
    machine.devices["serial8251"].attach_endpoint(endpoint)
    usart = machine.devices["serial8251"].usart

    # Historical 8251 async setup: x64, 8 data bits, no parity, 2 stop bits.
    machine.io.write(ISBC_80_10B_8251_PORT + 1, 0xCF)
    machine.io.write(ISBC_80_10B_8251_PORT + 1, 0x37)
    usart.receive_byte(ord("A"))

    # IN status; ANI RXRDY; JZ loop; IN data; OUT data; JMP loop.
    machine.cpu.pc = 0
    program = bytes(
        [
            0xDB,
            ISBC_80_10B_8251_PORT + 1,
            0xE6,
            0x02,
            0xCA,
            0x00,
            0x00,
            0xDB,
            ISBC_80_10B_8251_PORT,
            0xD3,
            ISBC_80_10B_8251_PORT,
            0xC3,
            0x00,
            0x00,
        ]
    )
    machine.memory.regions[0].device.data[: len(program)] = program
    _run_until(machine, lambda: usart._tx_shift is not None)
    machine.tick(400_000)
    assert bytes(endpoint.log) == b"A"


def test_isbc_80_30_historical_8251_and_8253_mapping():
    machine = create_isbc_80_30()
    usart = machine.devices["serial8251"].usart
    pit = machine.devices["pit8253"].pit

    assert machine.devices["serial8251"].base_port == ISBC_80_30_8251_PORT
    assert machine.devices["pit8253"].base_port == ISBC_80_30_8253_PORT
    assert pit.reload[2] == ISBC_80_30_8251_BAUD_CLOCK_COUNT
    assert usart._external_clock
    machine.io.write(ISBC_80_30_8251_PORT + 1, 0x4E)
    machine.io.write(ISBC_80_30_8251_PORT + 1, 0x37)
    assert abs(usart.baud_rate - 4800) < 5


def test_serial_replay_is_deterministic_on_8085_machine():
    machine = create_isbc_80_30()
    machine.io.write(ISBC_80_30_8251_PORT + 1, 0x4E)
    machine.io.write(ISBC_80_30_8251_PORT + 1, 0x37)
    recorder = ReplayRecorder()
    recorder.start(machine)
    recorder.record("serial8251_bytes", {"data": b"R"})
    machine.devices["serial8251"].usart.receive_byte(ord("R"))
    machine.step()
    recorder.stop()

    replay = ReplayPlayer(recorder.to_dict())
    restored = create_isbc_80_30()
    replay.reset(restored)
    assert replay.apply_due(restored) == 1
    assert restored.devices["serial8251"].usart.rx[0] == ord("R")
    restored.step()
    replay.verify_checkpoint(restored)
    assert replay.finished()


def test_serial_replay_is_deterministic_on_8080_machine():
    machine = create_isbc_80_10b()
    machine.io.write(ISBC_80_10B_8251_PORT + 1, 0xCF)
    machine.io.write(ISBC_80_10B_8251_PORT + 1, 0x37)
    recorder = ReplayRecorder()
    recorder.start(machine)
    recorder.record("serial8251_bytes", {"data": b"S"})
    machine.devices["serial8251"].usart.receive_byte(ord("S"))
    machine.step()
    recorder.stop()

    replay = ReplayPlayer(recorder.to_dict())
    restored = create_isbc_80_10b()
    replay.reset(restored)
    assert replay.apply_due(restored) == 1
    assert restored.devices["serial8251"].usart.rx[0] == ord("S")
    restored.step()
    replay.verify_checkpoint(restored)
    assert replay.finished()
