# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

"""Historically documented MCS-80/85 serial-machine configurations."""

from emulator.machines.intel8080 import Intel8080Machine
from emulator.machines.intel8085 import Intel8085Machine

# Intel iSBC 80/10B: 8080A + 8251A, with EC/ED as the data/control pair.
ISBC_80_10B_8251_PORT = 0xEC
ISBC_80_10B_8251_CLOCK_HZ = 6_980

# Intel iSBC 80/30: 8085A + 8251A + 8253.  The board documents
# EC/ED for the USART and DC-DF for the PIT; counter 2 is the baud generator.
ISBC_80_30_8251_PORT = 0xEC
ISBC_80_30_8253_PORT = 0xDC
ISBC_80_30_PIT_CLOCK_HZ = 1_230_000
ISBC_80_30_8251_BAUD_CLOCK_COUNT = 16  # 4800 baud at 16X.


def create_isbc_80_10b(*, program: bytes = b"") -> Intel8080Machine:
    """Create the documented iSBC 80/10B serial configuration."""
    return Intel8080Machine.create(
        program=program,
        serial_8251_port=ISBC_80_10B_8251_PORT,
        serial_8251_clock_hz=ISBC_80_10B_8251_CLOCK_HZ,
        serial_8251_interrupt_source="none",
    )


def create_isbc_80_30(*, program: bytes = b"") -> Intel8085Machine:
    """Create the documented iSBC 80/30 serial/baud-generator configuration."""
    machine = Intel8085Machine.create(
        program=program,
        serial_8251_port=ISBC_80_30_8251_PORT,
        serial_8251_clock_hz=ISBC_80_30_PIT_CLOCK_HZ,
        serial_8251_interrupt_source="rx",
        timer_8253_port=ISBC_80_30_8253_PORT,
        timer_8253_clock_hz=ISBC_80_30_PIT_CLOCK_HZ,
    )
    machine.io.write(ISBC_80_30_8253_PORT + 3, 0xB6)
    machine.io.write(0xDE, ISBC_80_30_8251_BAUD_CLOCK_COUNT)
    machine.io.write(0xDE, 0x00)
    machine.connect_8251_clock(counter=2)
    return machine
