# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from abc import ABC
from typing import Any


class Device(ABC):
    """Base contract for stateful machine devices."""

    name: str = "device"

    def reset(self) -> None:
        pass

    def tick(self, cycles: int) -> None:
        pass

    def peek(self, port: int = 0) -> int:
        """Return a non-consuming read value for bus inspection.

        Stateful devices must override this method when their normal read
        operation has side effects.
        """
        raise NotImplementedError(f"{type(self).__name__} does not provide non-consuming peek")

    def access_wait_states(self, operation: str, offset: int = 0) -> int:
        """Return deterministic wait states for one device access.

        Devices default to zero additional wait states. Bus implementations
        use this hook without requiring every device to implement timing.
        """
        if operation not in {"read", "write"}:
            raise ValueError(f"unsupported device access operation: {operation}")
        if offset < 0:
            raise ValueError("offset must not be negative")
        return 0

    def save_state(self) -> dict[str, Any]:
        return {}

    def load_state(self, state: dict[str, Any]) -> None:
        if state:
            raise ValueError(f"{type(self).__name__} does not accept state")
