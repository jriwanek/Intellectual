# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from emulator.core.events import Event
from emulator.core.serialization import dumps_state, loads_state

REPLAY_FORMAT = "retro-emulator-replay"
REPLAY_VERSION = 1


@dataclass(frozen=True, slots=True)
class ReplayEvent:
    cycle: int
    sequence: int
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ReplayCheckpoint:
    cycle: int
    sequence: int
    state_hash: str


def state_hash(state: dict[str, Any]) -> str:
    return hashlib.sha256(dumps_state(state)).hexdigest()


class ReplayRecorder:
    """Records deterministic external inputs and machine checkpoints."""

    def __init__(self) -> None:
        self.machine = None
        self.initial_state: dict[str, Any] | None = None
        self.events: list[ReplayEvent] = []
        self.checkpoints: list[ReplayCheckpoint] = []
        self._sequence = 0
        self._attached = False

    def start(self, machine) -> None:
        if self._attached:
            raise RuntimeError("replay recorder is already attached")
        self.machine = machine
        self.initial_state = machine.save_state()
        self.events.clear()
        self.checkpoints.clear()
        self._sequence = 0
        machine.events.subscribe("machine_timing", self._on_timing)
        self._attached = True

    def stop(self) -> None:
        if self.machine is not None and self._attached:
            self.machine.events.unsubscribe("machine_timing", self._on_timing)
        self._attached = False
        self.machine = None

    def record(self, kind: str, payload: dict[str, Any] | None = None) -> None:
        if not self._attached or self.machine is None:
            raise RuntimeError("replay recorder is not active")
        event = ReplayEvent(
            cycle=int(self.machine.clock.total_cycles),
            sequence=self._sequence,
            kind=str(kind),
            payload=dict(payload or {}),
        )
        self._sequence += 1
        self.events.append(event)

    def _on_timing(self, _event: Event) -> None:
        if self.machine is None:
            return
        self.checkpoints.append(
            ReplayCheckpoint(
                cycle=int(self.machine.clock.total_cycles),
                sequence=len(self.checkpoints),
                state_hash=state_hash(self.machine.save_state()),
            )
        )

    def to_dict(self) -> dict[str, Any]:
        if self.initial_state is None:
            raise RuntimeError("replay recorder has not been started")
        encoded_initial_state = json.loads(dumps_state(self.initial_state))
        return {
            "format": REPLAY_FORMAT,
            "version": REPLAY_VERSION,
            "initial_state": encoded_initial_state,
            "events": [
                {"cycle": e.cycle, "sequence": e.sequence, "kind": e.kind, "payload": e.payload}
                for e in self.events
            ],
            "checkpoints": [
                {"cycle": c.cycle, "sequence": c.sequence, "state_hash": c.state_hash}
                for c in self.checkpoints
            ],
        }

    def save(self, path: str) -> None:
        data = json.dumps(
            self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
        with open(path, "wb") as handle:
            handle.write(data)


class ReplayMismatch(AssertionError):
    """Raised when replay state diverges from a recorded checkpoint."""


class ReplayPlayer:
    """Replays recorded external events and validates machine checkpoints."""

    def __init__(self, replay: dict[str, Any]) -> None:
        if replay.get("format") != REPLAY_FORMAT:
            raise ValueError("not a retro-emulator replay")
        if int(replay.get("version", 0)) != REPLAY_VERSION:
            raise ValueError(f"unsupported replay version: {replay.get('version')}")
        self.initial_state = loads_state(
            json.dumps(replay["initial_state"], sort_keys=True, separators=(",", ":")).encode(
                "utf-8"
            )
        )
        self.events = [
            ReplayEvent(
                int(item["cycle"]),
                int(item["sequence"]),
                str(item["kind"]),
                dict(item.get("payload", {})),
            )
            for item in replay.get("events", [])
        ]
        self.checkpoints = [
            ReplayCheckpoint(int(item["cycle"]), int(item["sequence"]), str(item["state_hash"]))
            for item in replay.get("checkpoints", [])
        ]
        self.events.sort(key=lambda item: (item.cycle, item.sequence))
        self._event_index = 0
        self._checkpoint_index = 0

    @classmethod
    def load(cls, path: str) -> "ReplayPlayer":
        with open(path, "rb") as handle:
            return cls(json.loads(handle.read().decode("utf-8")))

    def reset(self, machine) -> None:
        machine.load_state(self.initial_state)
        self._event_index = 0
        self._checkpoint_index = 0

    def apply_due(self, machine) -> int:
        """Apply all external events scheduled for the machine's current cycle."""
        applied = 0
        cycle = int(machine.clock.total_cycles)
        while (
            self._event_index < len(self.events) and self.events[self._event_index].cycle <= cycle
        ):
            event = self.events[self._event_index]
            if event.cycle != cycle:
                raise ReplayMismatch(
                    f"replay event at cycle {event.cycle} was missed; machine is at cycle {cycle}"
                )
            self._apply_event(machine, event)
            self._event_index += 1
            applied += 1
        return applied

    def verify_checkpoint(self, machine) -> None:
        cycle = int(machine.clock.total_cycles)
        while (
            self._checkpoint_index < len(self.checkpoints)
            and self.checkpoints[self._checkpoint_index].cycle < cycle
        ):
            checkpoint = self.checkpoints[self._checkpoint_index]
            raise ReplayMismatch(f"missing checkpoint at cycle {checkpoint.cycle}")
        if (
            self._checkpoint_index < len(self.checkpoints)
            and self.checkpoints[self._checkpoint_index].cycle == cycle
        ):
            checkpoint = self.checkpoints[self._checkpoint_index]
            actual = state_hash(machine.save_state())
            if actual != checkpoint.state_hash:
                raise ReplayMismatch(
                    f"state mismatch at cycle {cycle}: "
                    f"expected {checkpoint.state_hash}, got {actual}"
                )
            self._checkpoint_index += 1

    @staticmethod
    def _apply_event(machine, event: ReplayEvent) -> None:
        kind = event.kind
        payload = event.payload
        if kind == "serial_input":
            console = machine.devices.get("serial")
            if console is None:
                raise ReplayMismatch("serial_input event requires a serial device")
            console.receive_text(str(payload["text"]))
        elif kind == "serial_bytes":
            console = machine.devices.get("serial")
            if console is None:
                raise ReplayMismatch("serial_bytes event requires a serial device")
            for value in bytes(payload["data"]):
                console.rx.append(value & 0xFF)
        elif kind == "serial8250_bytes":
            adapter = machine.devices.get("serial8250")
            if adapter is None:
                raise ReplayMismatch("serial8250_bytes requires an 8250 device")
            for value in bytes(payload["data"]):
                adapter.uart.receive_byte(value & 0xFF)
            adapter._update_interrupt()
        elif kind == "serial8251_bytes":
            adapter = machine.devices.get("serial8251")
            if adapter is None:
                raise ReplayMismatch("serial8251_bytes requires an 8251 device")
            for value in bytes(payload["data"]):
                adapter.usart.receive_byte(value & 0xFF)
            adapter._update_interrupt()
        elif kind == "paper_tape_load":
            tape = machine.devices.get("paper_tape")
            if tape is None:
                raise ReplayMismatch("paper_tape_load requires a paper tape device")
            tape.load_reader(base64.b64decode(str(payload["data"]), validate=True))
        elif kind == "paper_tape_start":
            machine.devices["paper_tape"].start_reader()
        elif kind == "paper_tape_stop":
            machine.devices["paper_tape"].stop_reader()
        elif kind == "paper_tape_rewind":
            machine.devices["paper_tape"].rewind_reader()
        elif kind == "paper_tape_free":
            machine.devices["paper_tape"].free_reader()
        elif kind == "paper_tape_punch":
            machine.devices["paper_tape"].set_punch_enabled(bool(payload["enabled"]))
        elif kind == "paper_tape_clear_punch":
            machine.devices["paper_tape"].clear_punch()
        elif kind == "cassette_load":
            cassette = machine.devices.get("cassette")
            if cassette is None:
                raise ReplayMismatch("cassette_load requires a cassette device")
            cassette.load_image(base64.b64decode(str(payload["data"]), validate=True))
        elif kind == "cassette_play":
            machine.devices["cassette"].play()
        elif kind == "cassette_record":
            machine.devices["cassette"].record()
        elif kind == "cassette_stop":
            machine.devices["cassette"].stop()
        elif kind == "cassette_rewind":
            machine.devices["cassette"].rewind()
        elif kind == "cassette_eject":
            machine.devices["cassette"].eject()
        elif kind == "ready":
            bus = getattr(machine, "mcs8_bus", None)
            if bus is None:
                raise ReplayMismatch("READY event requires an MCS-8 machine")
            bus.ready = bool(payload["value"])
        elif kind == "interrupt":
            requester = getattr(machine.cpu, "request_interrupt", None)
            if requester is None:
                raise ReplayMismatch("interrupt event is unsupported by this CPU")
            requester()
        elif kind == "clear_interrupt":
            clearer = getattr(machine.cpu, "clear_interrupt", None)
            if clearer is None:
                raise ReplayMismatch("clear_interrupt event is unsupported by this CPU")
            clearer()
        else:
            raise ReplayMismatch(f"unsupported replay event: {kind}")

    def finished(self) -> bool:
        return self._event_index == len(self.events) and self._checkpoint_index == len(
            self.checkpoints
        )
