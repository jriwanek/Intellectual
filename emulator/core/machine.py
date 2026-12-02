# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from emulator.bus.io import IOBus
from emulator.bus.memory import MemoryBus
from emulator.core.clock import Clock
from emulator.core.events import Event, EventBus
from emulator.core.state import StateManager
from emulator.core.timing import TimingAccumulator, TimingResult


@dataclass
class Machine:
    """
    Composition root for an emulated computer.

    CPU, memory, I/O, devices, and timing are assembled here. Individual CPU
    implementations should not know about concrete machines.
    """

    cpu: Any
    memory: MemoryBus
    io: IOBus
    clock: Clock
    devices: dict[str, Any] = field(default_factory=dict)
    events: EventBus = field(default_factory=EventBus)
    last_timing: TimingResult = field(default_factory=lambda: TimingResult(0, 0))

    def add_device(self, name: str, device: Any) -> None:
        if name in self.devices:
            raise ValueError(f"device already exists: {name}")
        self.devices[name] = device

    def close(self) -> None:
        """Release resources owned by attached devices."""
        for device in self.devices.values():
            close = getattr(device, "close", None)
            if close is not None:
                close()

    def reset(self) -> None:
        self.cpu.reset()
        self.memory.reset()
        self.io.reset()
        for device in self.devices.values():
            device.reset()
        self.clock.reset()
        self.last_timing = TimingResult(0, 0)
        self.events.publish(Event("machine_reset"))

    def step(self) -> int:
        """Execute one CPU instruction with unified CPU/bus timing."""
        memory, io = self.memory, self.io
        if hasattr(memory, "wait_state_total") and hasattr(io, "wait_state_total"):
            # Buses keep a running wait-state total, so no observer (and therefore no
            # per-access transaction object) is needed just to measure this instruction.
            waited = memory.wait_state_total + io.wait_state_total
            cpu_cycles = int(self.cpu.step())
            if cpu_cycles < 0:
                raise ValueError("cpu_cycles must not be negative")
            wait_states = memory.wait_state_total + io.wait_state_total - waited
            self.last_timing = TimingResult(cpu_cycles, wait_states)
        else:
            self.last_timing = self._step_observing()
        timing = self.last_timing
        cycles = timing.total_cycles
        for device in self.devices.values():
            device.tick(cycles)
        self.clock.advance(cycles)
        has_handlers = getattr(self.events, "has_handlers", None)
        if has_handlers is None or has_handlers("machine_timing"):
            self.events.publish(
                Event(
                    "machine_timing",
                    {
                        "cpu_cycles": timing.cpu_cycles,
                        "wait_states": timing.wait_states,
                        "total_cycles": timing.total_cycles,
                    },
                )
            )
        return cycles

    def _step_observing(self) -> TimingResult:
        """Measure wait states with an observer, for buses without a running total."""
        accumulator = TimingAccumulator()
        self.memory.subscribe(accumulator.observe)
        self.io.subscribe(accumulator.observe)
        try:
            cpu_cycles = int(self.cpu.step())
        finally:
            self.memory.unsubscribe(accumulator.observe)
            self.io.unsubscribe(accumulator.observe)
        return accumulator.result(cpu_cycles)

    def tick(self, cycles: int = 1) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        self.cpu.tick(cycles)
        for device in self.devices.values():
            device.tick(cycles)
        self.clock.advance(cycles)

    def save_state(self) -> dict[str, Any]:
        stateful = {
            "cpu": self.cpu,
            "memory": self.memory,
            "io": self.io,
            **self.devices,
        }
        return {
            "components": StateManager.capture(stateful),
            "clock_cycles": self.clock.total_cycles,
            "last_timing": {
                "cpu_cycles": self.last_timing.cpu_cycles,
                "wait_states": self.last_timing.wait_states,
            },
        }

    def load_state(self, state: dict[str, Any]) -> None:
        stateful = {
            "cpu": self.cpu,
            "memory": self.memory,
            "io": self.io,
            **self.devices,
        }
        StateManager.restore(stateful, state["components"])
        self.clock.total_cycles = int(state["clock_cycles"])
        saved_timing = state.get("last_timing", {})
        self.last_timing = TimingResult(
            int(saved_timing.get("cpu_cycles", 0)), int(saved_timing.get("wait_states", 0))
        )
        self.events.publish(Event("machine_state_loaded"))
