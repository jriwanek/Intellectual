# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, DefaultDict


@dataclass(frozen=True, slots=True)
class Event:
    """A lightweight emulator-core event."""

    name: str
    payload: dict[str, Any] = field(default_factory=dict)


EventHandler = Callable[[Event], None]


class EventBus:
    """
    Framework event bus.

    This intentionally uses plain Python callbacks instead of Qt signals.
    The future GUI adapter can bridge these events into Qt signals.
    """

    def __init__(self) -> None:
        self._handlers: DefaultDict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, name: str, handler: EventHandler) -> None:
        if handler not in self._handlers[name]:
            self._handlers[name].append(handler)

    def unsubscribe(self, name: str, handler: EventHandler) -> None:
        handlers = self._handlers.get(name)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def has_handlers(self, name: str) -> bool:
        """Return whether anything is subscribed to ``name`` (so a publisher can skip the work)."""
        return bool(self._handlers.get(name))

    def publish(self, event: Event) -> None:
        for handler in tuple(self._handlers.get(event.name, ())):
            handler(event)

    def clear(self) -> None:
        self._handlers.clear()
