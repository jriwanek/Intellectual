# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.deu8294 import Intel8294, Intel8294A


def feed(device, data):
    for value in data:
        device.write_data(value)


def drain(device, count=8):
    return bytes(device.read_data() for _ in range(count))


def test_8294_identity_and_speed_grade():
    assert Intel8294().name == "intel-8294"
    assert Intel8294A().name == "intel-8294a"
    assert Intel8294().clock_hz == 1_000_000.0
    assert Intel8294A.CONVERSION_CYCLES == 16
    assert Intel8294.CONVERSION_CYCLES == 80


def test_8294_des_known_answer_vector():
    de = Intel8294()
    de.write_command(de.COMMAND_ENTER_KEY)
    feed(de, bytes.fromhex("133457799BBCDFF1"))
    assert not (de.read_status() & de.STATUS_KPE)

    de.write_command(de.COMMAND_ENCRYPT)
    feed(de, bytes.fromhex("0123456789ABCDEF"))
    assert de.read_status() & de.STATUS_OBF
    assert drain(de) == bytes.fromhex("85E813540F0AB405")


def test_8294_decrypt_round_trip():
    de = Intel8294()
    de.write_command(de.COMMAND_ENTER_KEY)
    feed(de, bytes.fromhex("133457799BBCDFF1"))
    de.write_command(de.COMMAND_DECRYPT)
    feed(de, bytes.fromhex("85E813540F0AB405"))
    assert drain(de) == bytes.fromhex("0123456789ABCDEF")
    assert de.read_status() & de.STATUS_DEC


def test_8294_key_parity_error_sets_kpe_and_completion():
    de = Intel8294()
    de.write_command(de.COMMAND_ENTER_KEY)
    feed(de, bytes.fromhex("123457799BBCDFF1"))
    status = de.read_status()
    assert status & de.STATUS_KPE
    assert status & de.STATUS_CF


def test_8294_set_mode_and_user_port():
    de = Intel8294()
    de.write_command(0x0D)
    assert de.mode == 0x0D
    de.set_user_port(0xFF)
    assert de.user_port == 0x7F


def test_8294_busy_and_state_serialization():
    de = Intel8294()
    de.write_command(de.COMMAND_ENTER_KEY)
    feed(de, bytes.fromhex("133457799BBCDFF1"))
    de.write_command(de.COMMAND_ENCRYPT)
    feed(de, bytes.fromhex("0123456789ABCDEF"))
    assert de.busy
    state = de.save_state()
    restored = Intel8294()
    restored.load_state(state)
    assert restored.save_state() == state
    restored.tick(80)
    assert not restored.busy


def test_8294a_is_8294_compatible():
    de = Intel8294A()
    de.write_command(de.COMMAND_ENTER_KEY)
    feed(de, bytes.fromhex("133457799BBCDFF1"))
    de.write_command(de.COMMAND_ENCRYPT)
    feed(de, bytes.fromhex("0123456789ABCDEF"))
    assert drain(de) == bytes.fromhex("85E813540F0AB405")
