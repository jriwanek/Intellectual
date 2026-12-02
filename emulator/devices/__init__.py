# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from .apu8231 import Am9511A, Intel8231, Intel8231A
from .bus8216 import Intel8216
from .bus8218 import Intel8218, Intel8219
from .bus8226 import Intel8226
from .cassette import KCS_300, CassetteDrive, CassetteImage, CassetteProfile
from .clock8224 import Intel8224
from .crtc6845 import (
    HitachiHD68A45R,
    HitachiHD68A45S,
    HitachiHD68B45R,
    HitachiHD68B45S,
    HitachiHD6845R,
    HitachiHD6845S,
    HitachiHD46505,
    HitachiHD46505R,
    HitachiHD46505S,
    MotorolaMC6545,
    MotorolaMC6845,
    MotorolaMC6845_1,
)
from .dcp9518 import Am9518, AmZ8068
from .decoder8205 import Intel8205
from .deu8294 import Intel8294, Intel8294A
from .device import Device
from .fpu8232 import Am9512, Am9512_1, Intel8232, Intel8232_8
from .io8155 import (
    Intel8155,
    Intel8155H,
    Intel8155IOAdapter,
    Intel8155MemoryAdapter,
    Intel8156,
    Intel8156H,
    Intel8156IOAdapter,
    Intel8156MemoryAdapter,
)
from .io8212 import Intel8212
from .io8212_adapter import Intel8212PortAdapter
from .io8214 import Intel8214
from .io8355 import Intel8355, Intel8355IOAdapter, Intel8355MemoryAdapter
from .io8755 import Intel8755, Intel8755A, Intel8755IOAdapter, Intel8755MemoryAdapter
from .isbc544_decoder import IntelISBC544IODecoder
from .mcs4 import RAM4002, ROM4001, MCS4Bus
from .mcs8 import MCS8Bus, MCS8USARTAdapter
from .mcs40 import (
    Intel4008,
    Intel4009,
    Intel4101,
    Intel4201,
    Intel4201A,
    Intel4207,
    Intel4209,
    Intel4211,
    Intel4265,
    Intel4289,
    Intel4289TimingAdapter,
    Intel4308,
    Intel4316,
    Intel4702,
    MCS40Bus,
    MCS40BusCycleEvent,
)
from .mcs80 import MCS80Bus
from .mpsc8274 import Intel8274, Intel8274Channel, Intel8274IOAdapter
from .muart8256 import Intel8256, Intel8256IOAdapter
from .paper_tape import PaperTapeImage
from .pit8253 import Intel8253, Intel8253Adapter
from .printer8295 import Intel8295
from .prom import Intel8604, Intel8702A
from .ram import RAM
from .ram8185 import Intel8185, Intel8185MemoryAdapter
from .rom import ROM
from .serial import (
    TELETYPE_PROFILES,
    ASR33SerialConsole,
    MCS4SerialAdapter,
    TeletypeProfile,
    TeletypeTerminal,
    get_teletype_profile,
)
from .serial_endpoint import SerialEndpoint, SerialLogEndpoint, VirtualSerialEndpoint
from .serial_transport import HostSerialEndpoint, TCPSerialEndpoint
from .shift4003 import Intel4003
from .system_controller8228 import Intel8228, Intel8238
from .uart8250 import (
    Intel82C50A,
    Intel8250,
    Intel8250A,
    Intel8250B,
    Intel16450,
    Intel16550,
    Intel16550A,
    Intel16550D,
    IntelNS16C450,
    TexasInstrumentsTL16C550B,
    TexasInstrumentsTL16C550C,
)
from .uart8250_adapter import MCS80UART8250Adapter
from .usart8251 import Intel8251A
from .usart8251_adapter import MCS80USART8251Adapter
from .vdg6847 import MotorolaMC6847, MotorolaMC6847Y
from .wd2001 import WesternDigitalWD2001, WesternDigitalWD2002

__all__ = [
    "Device",
    "Intel8224",
    "Intel8228",
    "Intel8238",
    "Intel8205",
    "IntelISBC544IODecoder",
    "Intel8216",
    "Intel8218",
    "Intel8219",
    "Intel8226",
    "Intel8202",
    "Intel8203",
    "Intel8207",
    "Intel8206",
    "Intel8206Cascade",
    "Intel8210",
    "Intel8107A",
    "Intel8282",
    "Intel8283",
    "Intel8185",
    "Intel8185MemoryAdapter",
    "MCS4Bus",
    "MCS40Bus",
    "MCS40BusCycleEvent",
    "Intel4289TimingAdapter",
    "Intel4008",
    "Intel4009",
    "Intel4101",
    "Intel4201",
    "Intel4308",
    "Intel4201A",
    "Intel4207",
    "Intel4209",
    "Intel4211",
    "Intel4265",
    "Intel4289",
    "MCS8Bus",
    "MCS8USARTAdapter",
    "MCS80Bus",
    "RAM4002",
    "ROM4001",
    "Intel4003",
    "RAM",
    "ROM",
    "Intel8604",
    "Intel8702A",
    "ASR33SerialConsole",
    "TeletypeTerminal",
    "TeletypeProfile",
    "TELETYPE_PROFILES",
    "get_teletype_profile",
    "MCS4SerialAdapter",
    "SerialEndpoint",
    "VirtualSerialEndpoint",
    "SerialLogEndpoint",
    "HostSerialEndpoint",
    "TCPSerialEndpoint",
    "Intel8250",
    "Intel8250A",
    "Intel8250B",
    "Intel82C50A",
    "IntelNS16C450",
    "Intel16450",
    "Intel16550",
    "Intel16550A",
    "Intel16550D",
    "MCS80UART8250Adapter",
    "Intel8256",
    "Intel8256IOAdapter",
    "Intel8274",
    "Intel8274Channel",
    "Intel8274IOAdapter",
    "Intel8251A",
    "MCS80USART8251Adapter",
    "Intel8253",
    "Intel8253Adapter",
    "Intel8155",
    "Intel8155H",
    "Intel8156",
    "Intel8156H",
    "Intel8155IOAdapter",
    "Intel8155MemoryAdapter",
    "Intel8156IOAdapter",
    "Intel8156MemoryAdapter",
    "Intel8355",
    "Intel8355IOAdapter",
    "Intel8355MemoryAdapter",
    "Intel8755",
    "Intel8755A",
    "Intel8755IOAdapter",
    "Intel8755MemoryAdapter",
    "Intel8212",
    "Intel8212PortAdapter",
    "Intel8214",
    "Intel8231",
    "Intel8231A",
    "Am9511A",
    "Intel8232",
    "Intel8232_8",
    "Am9512",
    "Am9512_1",
    "Intel8294",
    "Intel8294A",
    "WesternDigitalWD2001",
    "WesternDigitalWD2002",
    "Am9518",
    "AmZ8068",
    "MotorolaMC6545",
    "MotorolaMC6845",
    "MotorolaMC6845_1",
    "HitachiHD46505",
    "HitachiHD46505R",
    "HitachiHD46505S",
    "HitachiHD6845R",
    "HitachiHD6845S",
    "MotorolaMC6847",
    "MotorolaMC6847Y",
    "Intel8295",
    "GPIBBus",
    "Intel8291",
    "Intel8291IOAdapter",
    "Intel8292",
    "Intel8292IOAdapter",
    "Intel8293",
    "PaperTapeImage",
    "CassetteDrive",
    "CassetteImage",
    "CassetteProfile",
    "KCS_300",
    "Intel8254",
    "Intel8254Adapter",
    "Intel8255",
    "Intel8255Adapter",
    "Intel8259",
    "Intel8259Adapter",
    "Intel8237",
    "Intel8237Adapter",
    "Intel8257",
    "Intel8271",
    "Intel8271Drive",
    "Intel8271IOAdapter",
    "Intel8272",
    "Intel8272A",
    "NECuPD765A",
    "Intel8272Drive",
    "Intel8272IOAdapter",
    "Intel8273",
    "Intel8273IOAdapter",
    "Intel8275",
    "Intel8275IOAdapter",
    "Intel8276",
    "Intel8276IOAdapter",
    "Intel8278",
    "Intel8278IOAdapter",
    "Intel8279",
    "Intel8279IOAdapter",
    "HitachiHD68A45R",
    "HitachiHD68A45S",
    "HitachiHD68B45R",
    "HitachiHD68B45S",
    "Intel4316",
    "Intel4702",
    "TexasInstrumentsTL16C550B",
    "TexasInstrumentsTL16C550C",
]
from .crt8275 import Intel8275, Intel8275IOAdapter
from .crt8276 import Intel8276, Intel8276IOAdapter
from .dram820x import Intel8202, Intel8203, Intel8206Cascade, Intel8207
from .dram8107 import Intel8107A
from .driver8210 import Intel8210
from .ecc8206 import Intel8206
from .fdc8271 import Intel8271, Intel8271Drive, Intel8271IOAdapter
from .fdc8272 import Intel8272, Intel8272A, Intel8272Drive, Intel8272IOAdapter, NECuPD765A
from .gpib829x import (
    GPIBBus,
    Intel8291,
    Intel8291IOAdapter,
    Intel8292,
    Intel8292IOAdapter,
    Intel8293,
)
from .keyboard8278 import Intel8278, Intel8278IOAdapter
from .keyboard8279 import Intel8279, Intel8279IOAdapter
from .latch8282 import Intel8282, Intel8283
from .peripherals825x import (
    Intel8237,
    Intel8237Adapter,
    Intel8254,
    Intel8254Adapter,
    Intel8255,
    Intel8255Adapter,
    Intel8257,
    Intel8259,
    Intel8259Adapter,
)
from .sdlc8273 import Intel8273, Intel8273IOAdapter
