# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from .cpu import Intel4040, Intel4040Bus

__all__ = ["Intel4040", "Intel4040Bus"]

from .timing import Intel4040Phase, Intel4040TimingEvent

__all__ += ["Intel4040Phase", "Intel4040TimingEvent"]
