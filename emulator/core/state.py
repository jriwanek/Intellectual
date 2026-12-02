# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from copy import deepcopy
from typing import Any, Protocol


class Stateful(Protocol):
    def save_state(self) -> dict[str, Any]: ...

    def load_state(self, state: dict[str, Any]) -> None: ...


class StateManager:
    """Collects and restores explicit machine state."""

    @staticmethod
    def capture(objects: dict[str, Stateful]) -> dict[str, Any]:
        return {name: deepcopy(obj.save_state()) for name, obj in objects.items()}

    @staticmethod
    def restore(objects: dict[str, Stateful], state: dict[str, Any]) -> None:
        for name, object_state in state.items():
            if name not in objects:
                raise KeyError(f"unknown state object: {name}")
            objects[name].load_state(deepcopy(object_state))
