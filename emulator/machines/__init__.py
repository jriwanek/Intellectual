# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from .generic import GenericMachine
from .intel4004 import Intel4004Machine
from .intel4040 import Intel4040Machine
from .intel8008 import Intel8008Machine
from .intel8080 import Intel8080Machine
from .intel8085 import Intel8085Machine
from .z80 import Z80CPMMachine

__all__ = [
    "GenericMachine",
    "Intel4004Machine",
    "Intel4040Machine",
    "Intel8008Machine",
    "Intel8080Machine",
    "Intel8085Machine",
    "Z80CPMMachine",
    "create_isbc_80_10b",
    "create_isbc_80_30",
    "Intel8080_8212PrioritySystem",
    "IntelISBC544Machine",
    "create_intel8080_8212_priority_system",
    "create_mcs80_8257_reference",
    "create_mcs80_dma_reference",
    "create_mcs80_peripheral_reference",
]

from .historical_early import Intel8080_8212PrioritySystem, create_intel8080_8212_priority_system
from .historical_peripherals import (
    create_mcs80_8257_reference,
    create_mcs80_dma_reference,
    create_mcs80_peripheral_reference,
)
from .historical_serial import create_isbc_80_10b, create_isbc_80_30
from .isbc544 import IntelISBC544Machine
