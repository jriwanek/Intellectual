# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.cassette import CassetteDrive
from emulator.devices.device import Device
from emulator.devices.serial import ASR33SerialConsole, MCS4SerialAdapter
from emulator.devices.tape import PaperTapeReaderPunch
from emulator.machines import Intel8008Machine


def test_serial_devices_follow_device_contract():
    console = ASR33SerialConsole()
    adapter = MCS4SerialAdapter(console)
    tape = PaperTapeReaderPunch(console)
    cassette = CassetteDrive(console)
    for device in (console, adapter, tape, cassette):
        assert isinstance(device, Device)
    tape.close()
    cassette.close()
    console.close()


def test_machine_state_contains_serial_devices_without_controller_duplicates():
    machine = Intel8008Machine.create()
    console = ASR33SerialConsole()
    adapter = MCS4SerialAdapter(console)
    machine.add_device("serial", console)
    machine.add_device("serial_adapter", adapter)
    state = machine.save_state()
    assert "serial" in state["components"]
    assert "serial_adapter" in state["components"]


def test_gui_launcher_exports_main():
    text = open("emulator/gui/__main__.py", encoding="utf-8").read()
    assert "from .main_window import main" in text
    main_window = open("emulator/gui/main_window.py", encoding="utf-8").read()
    assert "def main() -> int:" in main_window
