# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import Any


class MCS80MachineCycleKind(str, Enum):
    """Common semantic machine-cycle classes shared by 8080/8085 timing."""

    FETCH = "FETCH"
    MEMORY_READ = "MEMORY_READ"
    MEMORY_WRITE = "MEMORY_WRITE"
    STACK_READ = "STACK_READ"
    STACK_WRITE = "STACK_WRITE"
    INPUT = "INPUT"
    OUTPUT = "OUTPUT"
    INTERRUPT_ACKNOWLEDGE = "INTERRUPT_ACKNOWLEDGE"
    HALT = "HALT"
    HOLD = "HOLD"
    RESET = "RESET"
    INTERNAL = "INTERNAL"


class MCS80TimingState(str, Enum):
    """Common semantic T-state classes before CPU-specific electrical mapping."""

    T1 = "T1"
    T2 = "T2"
    WAIT = "TW"
    T3 = "T3"
    T4 = "T4"
    T5 = "T5"
    T6 = "T6"
    HOLD = "TWH"


@dataclass(frozen=True, slots=True)
class MCS80MachineCycleDescriptor:
    """Semantic description of one MCS-80/85 machine-cycle class.

    This layer deliberately stops at CPU-independent meaning.  The 8080
    status word/control pins and the 8085 IO/M, S1/S0, ALE, AD-bus and INTA
    behavior remain in their respective CPU timing adapters.
    """

    kind: MCS80MachineCycleKind
    external: bool = False
    read: bool = False
    write: bool = False
    interrupt_acknowledge: bool = False


@dataclass(frozen=True, slots=True)
class MCS80TimingEvent:
    """CPU-independent projection of one externally visible timing state.

    CPU-specific timing events may carry additional electrical signals.  This
    projection intentionally retains only the common semantic fields needed by
    transaction/debug/replay tooling.
    """

    cycle: MCS80MachineCycleKind
    state: MCS80TimingState
    address: int | None = None
    data: int | None = None
    read: bool = False
    write: bool = False
    wait: bool = False
    ready: bool = True
    interrupt_acknowledge: bool = False
    hold: bool = False
    bus_floating: bool = False


def timing_event(
    kind: MCS80MachineCycleKind,
    state: MCS80TimingState,
    *,
    address: int | None = None,
    data: int | None = None,
    read: bool = False,
    write: bool = False,
    wait: bool = False,
    ready: bool = True,
    hold: bool = False,
    bus_floating: bool = False,
) -> MCS80TimingEvent:
    """Construct a common semantic timing event with validated cycle flags."""
    descriptor = machine_cycle_descriptor(kind)
    if read and not descriptor.read:
        raise ValueError(f"{kind.value} cannot be a read cycle")
    if write and not descriptor.write:
        raise ValueError(f"{kind.value} cannot be a write cycle")
    return MCS80TimingEvent(
        kind,
        state,
        address,
        data,
        read,
        write,
        wait,
        ready,
        descriptor.interrupt_acknowledge,
        hold,
        bus_floating,
    )


_DESCRIPTORS = {
    MCS80MachineCycleKind.FETCH: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.FETCH, external=True, read=True
    ),
    MCS80MachineCycleKind.MEMORY_READ: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.MEMORY_READ, external=True, read=True
    ),
    MCS80MachineCycleKind.MEMORY_WRITE: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.MEMORY_WRITE, external=True, write=True
    ),
    MCS80MachineCycleKind.STACK_READ: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.STACK_READ, external=True, read=True
    ),
    MCS80MachineCycleKind.STACK_WRITE: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.STACK_WRITE, external=True, write=True
    ),
    MCS80MachineCycleKind.INPUT: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.INPUT, external=True, read=True
    ),
    MCS80MachineCycleKind.OUTPUT: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.OUTPUT, external=True, write=True
    ),
    MCS80MachineCycleKind.INTERRUPT_ACKNOWLEDGE: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.INTERRUPT_ACKNOWLEDGE,
        external=True,
        read=True,
        interrupt_acknowledge=True,
    ),
    MCS80MachineCycleKind.HALT: MCS80MachineCycleDescriptor(
        MCS80MachineCycleKind.HALT, external=True, read=True
    ),
    MCS80MachineCycleKind.HOLD: MCS80MachineCycleDescriptor(MCS80MachineCycleKind.HOLD),
    MCS80MachineCycleKind.RESET: MCS80MachineCycleDescriptor(MCS80MachineCycleKind.RESET),
    MCS80MachineCycleKind.INTERNAL: MCS80MachineCycleDescriptor(MCS80MachineCycleKind.INTERNAL),
}


def machine_cycle_descriptor(kind: MCS80MachineCycleKind) -> MCS80MachineCycleDescriptor:
    """Return the common semantic descriptor for a machine-cycle class."""
    return _DESCRIPTORS[kind]


class MCS80TimingTraceObserver:
    """Observer interface for common MCS-80/85 timing events."""

    def timing_event(self, event: MCS80TimingEvent) -> None:
        """Receive one common semantic timing event."""
        raise NotImplementedError


class MCS80TimingTrace:
    """Reusable ordered trace of common MCS-80/85 timing events.

    The trace stores semantic timing events after CPU-specific electrical
    events have been projected through ``to_mcs80_timing_event``.  Observers
    are notified when an event is appended.  Stored events are immutable, so
    callers can safely retain snapshots for comparison or replay tooling.
    """

    def __init__(self, *, max_events: int | None = None) -> None:
        if max_events is not None and max_events < 0:
            raise ValueError("max_events must be non-negative or None")
        self.max_events = max_events
        self.truncated = False
        self._events: list[MCS80TimingEvent] = []
        self._observers: list[MCS80TimingTraceObserver | Callable[[MCS80TimingEvent], None]] = []

    @property
    def events(self) -> tuple[MCS80TimingEvent, ...]:
        """Return an immutable snapshot of all recorded events."""
        return tuple(self._events)

    def __len__(self) -> int:
        return len(self._events)

    def __iter__(self):
        return iter(self._events)

    def add_observer(
        self, observer: MCS80TimingTraceObserver | Callable[[MCS80TimingEvent], None]
    ) -> None:
        """Register an observer that receives subsequently appended events."""
        if observer not in self._observers:
            self._observers.append(observer)

    def remove_observer(
        self, observer: MCS80TimingTraceObserver | Callable[[MCS80TimingEvent], None]
    ) -> None:
        """Remove a previously registered observer."""
        if observer in self._observers:
            self._observers.remove(observer)

    def append(self, event: MCS80TimingEvent) -> None:
        """Record one event and notify observers in registration order."""
        if not isinstance(event, MCS80TimingEvent):
            raise TypeError("event must be an MCS80TimingEvent")
        if self.max_events is not None and len(self._events) >= self.max_events:
            self.truncated = True
            return
        self._events.append(event)
        for observer in tuple(self._observers):
            callback = getattr(observer, "timing_event", None)
            if callable(callback):
                callback(event)
            elif callable(observer):
                observer(event)

    def extend(self, events: Iterable[MCS80TimingEvent]) -> None:
        """Record an iterable of events in order."""
        for event in events:
            self.append(event)

    def snapshot(self) -> tuple[MCS80TimingEvent, ...]:
        """Return an immutable snapshot suitable for comparison/replay."""
        return self.events

    def clear(self) -> None:
        """Discard recorded events without changing registered observers."""
        self._events.clear()
        self.truncated = False

    def to_dict(self) -> dict[str, Any]:
        """Return a portable, versioned representation of the semantic trace."""
        return {
            "format": "mcs80-timing-trace",
            "version": 1,
            "max_events": self.max_events,
            "truncated": self.truncated,
            "events": [
                {
                    "cycle": event.cycle.value,
                    "state": event.state.value,
                    "address": event.address,
                    "data": event.data,
                    "read": event.read,
                    "write": event.write,
                    "wait": event.wait,
                    "ready": event.ready,
                    "interrupt_acknowledge": event.interrupt_acknowledge,
                    "hold": event.hold,
                    "bus_floating": event.bus_floating,
                }
                for event in self._events
            ],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MCS80TimingTrace":
        """Reconstruct a trace from its portable dictionary representation."""
        if data.get("format") != "mcs80-timing-trace":
            raise ValueError("not an MCS-80 timing trace")
        if int(data.get("version", 0)) != 1:
            raise ValueError(f"unsupported MCS-80 timing trace version: {data.get('version')}")
        max_events = data.get("max_events")
        if max_events is not None:
            max_events = int(max_events)
        trace = cls(max_events=max_events)
        events = data.get("events", [])
        if not isinstance(events, list):
            raise ValueError("timing trace events must be a list")
        if trace.max_events is not None and len(events) > trace.max_events:
            raise ValueError("timing trace contains more events than max_events")
        for item in events:
            if not isinstance(item, dict):
                raise ValueError("timing trace event must be an object")
            trace._events.append(
                MCS80TimingEvent(
                    MCS80MachineCycleKind(str(item["cycle"])),
                    MCS80TimingState(str(item["state"])),
                    item.get("address"),
                    item.get("data"),
                    bool(item.get("read", False)),
                    bool(item.get("write", False)),
                    bool(item.get("wait", False)),
                    bool(item.get("ready", True)),
                    bool(item.get("interrupt_acknowledge", False)),
                    bool(item.get("hold", False)),
                    bool(item.get("bus_floating", False)),
                )
            )
        trace.truncated = bool(data.get("truncated", False))
        return trace

    def dumps(self) -> str:
        """Serialize the trace as deterministic JSON."""
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)

    @classmethod
    def loads(cls, payload: str | bytes) -> "MCS80TimingTrace":
        """Deserialize a trace from JSON produced by :meth:`dumps`."""
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("timing trace JSON must contain an object")
        return cls.from_dict(data)


@dataclass(frozen=True, slots=True)
class MCS80TimingDifference:
    """One semantic difference between two timing traces."""

    index: int
    expected: MCS80TimingEvent | None
    actual: MCS80TimingEvent | None
    fields: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MCS80TimingComparison:
    """Result of comparing two common semantic timing traces."""

    equal: bool
    differences: tuple[MCS80TimingDifference, ...]
    expected_length: int
    actual_length: int


def compare_mcs80_timing_traces(
    expected: Iterable[MCS80TimingEvent],
    actual: Iterable[MCS80TimingEvent],
    *,
    max_differences: int | None = None,
) -> MCS80TimingComparison:
    """Compare semantic timing events without considering CPU-specific signals.

    Differences are reported by event index and by common semantic field.
    Native 8080 status/SYNC/DBIN or 8085 IO/M/S1/S0/ALE/RD/WR/INTA signals are
    intentionally outside this comparison.
    """
    if max_differences is not None and max_differences < 0:
        raise ValueError("max_differences must be non-negative or None")
    left = tuple(expected)
    right = tuple(actual)
    fields = (
        "cycle",
        "state",
        "address",
        "data",
        "read",
        "write",
        "wait",
        "ready",
        "interrupt_acknowledge",
        "hold",
        "bus_floating",
    )
    differences: list[MCS80TimingDifference] = []
    for index in range(max(len(left), len(right))):
        lhs = left[index] if index < len(left) else None
        rhs = right[index] if index < len(right) else None
        if lhs is None or rhs is None:
            differences.append(MCS80TimingDifference(index, lhs, rhs, ("length",)))
        else:
            mismatches = tuple(name for name in fields if getattr(lhs, name) != getattr(rhs, name))
            if mismatches:
                differences.append(MCS80TimingDifference(index, lhs, rhs, mismatches))
        if max_differences is not None and len(differences) >= max_differences:
            break
    return MCS80TimingComparison(
        not differences and len(left) == len(right),
        tuple(differences),
        len(left),
        len(right),
    )


def capture_mcs80_timing_trace(
    events: Iterable[object],
    projector: Callable[[object], MCS80TimingEvent],
    *,
    max_events: int | None = None,
) -> MCS80TimingTrace:
    """Capture projected native timing events into an optionally bounded trace."""
    trace = MCS80TimingTrace(max_events=max_events)
    trace.extend(projector(event) for event in events)
    return trace
