# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.core.events import Event, EventBus


def test_event_bus_dispatch() -> None:
    events = EventBus()
    received = []

    def handler(event: Event) -> None:
        received.append(event.payload["value"])

    events.subscribe("test", handler)
    events.publish(Event("test", {"value": 42}))

    assert received == [42]

    events.unsubscribe("test", handler)
    events.publish(Event("test", {"value": 7}))

    assert received == [42]
