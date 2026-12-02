# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class BreakpointKind(str, Enum):
    EXECUTION = "execution"
    MEMORY_READ = "memory_read"
    MEMORY_WRITE = "memory_write"
    IO_READ = "io_read"
    IO_WRITE = "io_write"


@dataclass(slots=True)
class Breakpoint:
    address: int
    enabled: bool = True
    hits: int = 0
    condition: str | None = None
    kind: BreakpointKind = BreakpointKind.EXECUTION
    temporary: bool = False
    size: int = 1
    ignore_count: int = 0


class BreakpointManager:
    """CPU-independent execution-breakpoint and watchpoint collection."""

    def __init__(self, address_width: int) -> None:
        self.address_mask = (1 << address_width) - 1
        self._points: dict[tuple[BreakpointKind, int], Breakpoint] = {}

    def add(
        self,
        address: int,
        *,
        kind: BreakpointKind = BreakpointKind.EXECUTION,
        temporary: bool = False,
        size: int = 1,
    ) -> Breakpoint:
        address &= self.address_mask
        key = (BreakpointKind(kind), address)
        point = self._points.setdefault(key, Breakpoint(address, kind=BreakpointKind(kind)))
        point.enabled = True
        point.temporary = bool(temporary)
        point.size = max(1, int(size))
        return point

    def remove(self, address: int, *, kind: BreakpointKind = BreakpointKind.EXECUTION) -> None:
        self._points.pop((BreakpointKind(kind), address & self.address_mask), None)

    def toggle(self, address: int) -> Breakpoint:
        key = (BreakpointKind.EXECUTION, address & self.address_mask)
        point = self._points.get(key)
        if point is None:
            return self.add(address)
        point.enabled = not point.enabled
        return point

    def clear(self) -> None:
        self._points.clear()

    def contains(self, address: int, *, kind: BreakpointKind = BreakpointKind.EXECUTION) -> bool:
        point = self._points.get((BreakpointKind(kind), address & self.address_mask))
        return point is not None and point.enabled

    def check(
        self,
        address: int,
        context: dict[str, int] | None = None,
        *,
        kind: BreakpointKind = BreakpointKind.EXECUTION,
    ) -> bool:
        key = (BreakpointKind(kind), address & self.address_mask)
        point = self._points.get(key)
        if point is None or not point.enabled:
            return False
        if point.condition:
            env = dict(context or {})
            env["PC"] = address & self.address_mask
            try:
                if not bool(eval(point.condition, {"__builtins__": {}}, env)):
                    return False
            except Exception:
                return False
        if point.ignore_count:
            point.ignore_count -= 1
            return False
        point.hits += 1
        return True

    def set_condition(self, address: int, condition: str | None) -> None:
        point = self.add(address)
        point.condition = condition.strip() or None if condition is not None else None

    def add_watchpoint(
        self, address: int, kind: BreakpointKind, *, size: int = 1, condition: str | None = None
    ) -> Breakpoint:
        if kind == BreakpointKind.EXECUTION:
            raise ValueError("execution breakpoints use add()")
        point = self.add(address, kind=kind, size=size)
        point.condition = condition.strip() or None if condition is not None else None
        return point

    def remove_temporary(self) -> None:
        for key in tuple(self._points):
            if self._points[key].temporary:
                del self._points[key]

    def values(self) -> tuple[Breakpoint, ...]:
        return tuple(sorted(self._points.values(), key=lambda p: (p.address, p.kind.value)))
