# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.devices.device import Device


class Intel4003(Device):
    """Intel 4003 ten-bit serial-in/parallel-out/serial-out shift register."""

    name = "4003"

    def __init__(self):
        self.register = 0
        self.data_in = 0
        self.enable = 0
        self.serial_out = 0

    def clock(self, data_in=None):
        if data_in is not None:
            self.data_in = int(data_in) & 1
        self.register = ((self.register << 1) | self.data_in) & 0x3FF
        self.serial_out = (self.register >> 9) & 1
        return self.serial_out

    def set_data_in(self, value):
        self.data_in = int(value) & 1

    def set_enable(self, value):
        self.enable = int(value) & 1

    def read_parallel(self):
        return self.register if self.enable == 0 else 0

    def read_serial_out(self):
        return self.serial_out

    def reset(self):
        self.register = 0
        self.data_in = 0
        self.enable = 0
        self.serial_out = 0

    def peek(self, port=0):
        if port == 0:
            return self.read_parallel()
        if port == 1:
            return self.read_serial_out()
        if port == 2:
            return self.data_in
        if port == 3:
            return self.enable
        raise ValueError("4003 peek port must be 0..3")

    def save_state(self):
        return {
            "register": self.register,
            "data_in": self.data_in,
            "enable": self.enable,
            "serial_out": self.serial_out,
        }

    def load_state(self, state):
        self.register = int(state["register"]) & 0x3FF
        self.data_in = int(state["data_in"]) & 1
        self.enable = int(state["enable"]) & 1
        self.serial_out = int(state["serial_out"]) & 1
