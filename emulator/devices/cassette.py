# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

import json
import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from emulator.devices.device import Device
from emulator.devices.serial import TeletypeTerminal

MAGIC = b"RETCASS1"
VERSION = 1


@dataclass(frozen=True, slots=True)
class CassetteProfile:
    name: str = "KCS-300"
    baud: int = 300
    mark_hz: int = 1200
    space_hz: int = 2400
    data_bits: int = 8
    stop_bits: int = 2


KCS_300 = CassetteProfile()
KCS_1200 = CassetteProfile(
    name="KCS-1200", baud=1200, mark_hz=1200, space_hz=2400, data_bits=8, stop_bits=2
)
CUTS_300 = CassetteProfile(
    name="CUTS-300", baud=300, mark_hz=1200, space_hz=2400, data_bits=8, stop_bits=2
)
TARBELL_1500 = CassetteProfile(
    name="TARBELL-1500", baud=1500, mark_hz=1500, space_hz=3000, data_bits=8, stop_bits=1
)
CASSETTE_PROFILES: dict[str, CassetteProfile] = {
    "KCS-300": KCS_300,
    "KCS-1200": KCS_1200,
    "CUTS-300": CUTS_300,
    "TARBELL-1500": TARBELL_1500,
}


def get_cassette_profile(name: str) -> CassetteProfile:
    key = str(name).strip().upper()
    if key not in CASSETTE_PROFILES:
        raise ValueError(f"unsupported cassette profile: {name}")
    return CASSETTE_PROFILES[key]


class CassetteImage:
    """Portable logical cassette image.

    The canonical .cass representation stores the byte stream and its modem
    profile. It is deliberately independent of host byte order and audio
    sample format.
    """

    def __init__(self, data: bytes = b"", profile: CassetteProfile = KCS_300) -> None:
        self.data = bytes(data)
        self.profile = profile

    def save(self, path: str | Path) -> None:
        header = {
            "version": VERSION,
            "profile": {
                "name": self.profile.name,
                "baud": self.profile.baud,
                "mark_hz": self.profile.mark_hz,
                "space_hz": self.profile.space_hz,
                "data_bits": self.profile.data_bits,
                "stop_bits": self.profile.stop_bits,
            },
            "length": len(self.data),
        }
        encoded = json.dumps(header, sort_keys=True, separators=(",", ":")).encode("utf-8")
        if len(encoded) > 0xFFFF:
            raise ValueError("cassette header is too large")
        Path(path).write_bytes(MAGIC + struct.pack("<H", len(encoded)) + encoded + self.data)

    @classmethod
    def load(cls, path: str | Path) -> "CassetteImage":
        raw = Path(path).read_bytes()
        if raw.startswith(MAGIC):
            if len(raw) < len(MAGIC) + 2:
                raise ValueError("truncated cassette image")
            header_len = struct.unpack_from("<H", raw, len(MAGIC))[0]
            start = len(MAGIC) + 2
            end = start + header_len
            if end > len(raw):
                raise ValueError("truncated cassette header")
            header = json.loads(raw[start:end].decode("utf-8"))
            if int(header.get("version", 0)) != VERSION:
                raise ValueError(f"unsupported cassette version: {header.get('version')}")
            p = header.get("profile", {})
            profile = CassetteProfile(
                name=str(p.get("name", KCS_300.name)),
                baud=int(p.get("baud", KCS_300.baud)),
                mark_hz=int(p.get("mark_hz", KCS_300.mark_hz)),
                space_hz=int(p.get("space_hz", KCS_300.space_hz)),
                data_bits=int(p.get("data_bits", KCS_300.data_bits)),
                stop_bits=int(p.get("stop_bits", KCS_300.stop_bits)),
            )
            data = raw[end:]
            if len(data) != int(header.get("length", len(data))):
                raise ValueError("cassette image length mismatch")
            return cls(data, profile)
        # Raw binary is accepted as a convenience import.
        return cls(raw)


class CassetteDrive(Device):
    """Logical cassette transport plus deterministic KCS waveform support."""

    name = "cassette"

    def __init__(
        self, console: TeletypeTerminal, clock_hz: int = 500_000, profile: CassetteProfile = KCS_300
    ) -> None:
        if clock_hz <= 0:
            raise ValueError("clock_hz must be positive")
        self.console = console
        self.clock_hz = int(clock_hz)
        self.profile = profile
        self.tape = bytearray()
        self.position = 0
        self.mode = "stopped"
        self.motor_on = False
        self._cycle_accumulator = 0.0
        self._record_observer = self._observe_output
        self.console.add_output_observer(self._record_observer)

    @property
    def bits_per_frame(self) -> int:
        return 1 + self.profile.data_bits + self.profile.stop_bits

    @property
    def cycles_per_bit(self) -> float:
        return self.clock_hz / self.profile.baud

    @property
    def cycles_per_frame(self) -> float:
        return self.cycles_per_bit * self.bits_per_frame

    @property
    def duration_seconds(self) -> float:
        return len(self.tape) * self.bits_per_frame / self.profile.baud

    @property
    def eof(self) -> bool:
        return self.position >= len(self.tape)

    def close(self) -> None:
        self.console.remove_output_observer(self._record_observer)

    def reset(self) -> None:
        self.position = 0
        self.mode = "stopped"
        self.motor_on = False
        self._cycle_accumulator = 0.0

    def load_image(self, image: CassetteImage | bytes) -> None:
        if isinstance(image, CassetteImage):
            self.profile = image.profile
            data = image.data
        else:
            data = bytes(image)
        self.tape = bytearray(data)
        self.position = 0
        self.stop()

    def image(self) -> CassetteImage:
        return CassetteImage(bytes(self.tape), self.profile)

    def eject(self) -> None:
        self.stop()
        self.tape.clear()
        self.position = 0

    def rewind(self) -> None:
        self.position = 0
        self._cycle_accumulator = 0.0

    def play(self) -> None:
        if not self.eof:
            self.mode = "play"
            self.motor_on = True

    def record(self) -> None:
        self.mode = "record"
        self.motor_on = True
        if self.position > len(self.tape):
            self.position = len(self.tape)

    def stop(self) -> None:
        self.mode = "stopped"
        self.motor_on = False
        self._cycle_accumulator = 0.0

    def _observe_output(self, value: int) -> None:
        if self.mode != "record":
            return
        value &= 0xFF
        if self.position == len(self.tape):
            self.tape.append(value)
        elif self.position < len(self.tape):
            self.tape[self.position] = value
        else:
            self.tape.extend(b"\x00" * (self.position - len(self.tape)))
            self.tape.append(value)
        self.position += 1

    def tick(self, cycles: int) -> None:
        if cycles < 0:
            raise ValueError("cycles must not be negative")
        if self.mode != "play" or self.eof:
            if self.mode == "play" and self.eof:
                self.stop()
            return
        self._cycle_accumulator += int(cycles)
        frame_cycles = self.cycles_per_frame
        while self._cycle_accumulator >= frame_cycles and not self.eof:
            self._cycle_accumulator -= frame_cycles
            value = self.tape[self.position]
            self.position += 1
            self.console.receive_text(chr(value & 0x7F))
        if self.eof:
            self.stop()

    def save_state(self) -> dict[str, Any]:
        return {
            "clock_hz": self.clock_hz,
            "profile": self.profile.__dict__
            if hasattr(self.profile, "__dict__")
            else {
                "name": self.profile.name,
                "baud": self.profile.baud,
                "mark_hz": self.profile.mark_hz,
                "space_hz": self.profile.space_hz,
                "data_bits": self.profile.data_bits,
                "stop_bits": self.profile.stop_bits,
            },
            "tape": bytes(self.tape),
            "position": self.position,
            "mode": self.mode,
            "motor_on": self.motor_on,
            "cycle_accumulator": self._cycle_accumulator,
        }

    def load_state(self, state: dict[str, Any]) -> None:
        self.clock_hz = int(state.get("clock_hz", self.clock_hz))
        p = state.get("profile", {})
        self.profile = CassetteProfile(
            name=str(p.get("name", KCS_300.name)),
            baud=int(p.get("baud", KCS_300.baud)),
            mark_hz=int(p.get("mark_hz", KCS_300.mark_hz)),
            space_hz=int(p.get("space_hz", KCS_300.space_hz)),
            data_bits=int(p.get("data_bits", KCS_300.data_bits)),
            stop_bits=int(p.get("stop_bits", KCS_300.stop_bits)),
        )
        self.tape = bytearray(state.get("tape", b""))
        self.position = max(0, min(int(state.get("position", 0)), len(self.tape)))
        self.mode = str(state.get("mode", "stopped"))
        if self.mode not in {"stopped", "play", "record"}:
            self.mode = "stopped"
        self.motor_on = bool(state.get("motor_on", self.mode != "stopped"))
        self._cycle_accumulator = max(0.0, float(state.get("cycle_accumulator", 0.0)))

    def to_wav(
        self,
        path: str | Path,
        *,
        sample_rate: int = 44_100,
        amplitude: int = 12_000,
        leader_seconds: float = 0.5,
        trailer_seconds: float = 0.25,
    ) -> None:
        if sample_rate <= 0 or amplitude <= 0 or amplitude > 32767:
            raise ValueError("invalid WAV parameters")
        samples = []
        samples.extend([0] * int(sample_rate * leader_seconds))
        phase = 0.0
        for value in self.tape:
            bits = [0]
            bits.extend((value >> bit) & 1 for bit in range(self.profile.data_bits))
            bits.extend([1] * self.profile.stop_bits)
            for bit in bits:
                freq = self.profile.mark_hz if bit else self.profile.space_hz
                count = max(1, int(round(sample_rate / self.profile.baud)))
                step = 2.0 * math.pi * freq / sample_rate
                for _ in range(count):
                    samples.append(int(amplitude * math.sin(phase)))
                    phase += step
        samples.extend([0] * int(sample_rate * trailer_seconds))
        pcm = struct.pack("<" + "h" * len(samples), *samples)
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(pcm)

    @classmethod
    def from_wav(
        cls,
        console: TeletypeTerminal,
        path: str | Path,
        *,
        clock_hz: int = 500_000,
        profile: CassetteProfile = KCS_300,
    ) -> CassetteImage:
        with wave.open(str(path), "rb") as wav:
            if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                raise ValueError("cassette WAV must be mono 16-bit PCM")
            sample_rate = wav.getframerate()
            frames = wav.readframes(wav.getnframes())
        samples = struct.unpack("<" + "h" * (len(frames) // 2), frames)
        if not samples:
            return CassetteImage()
        threshold = max(100, max(abs(s) for s in samples) // 20)
        first = next((i for i, s in enumerate(samples) if abs(s) >= threshold), None)
        if first is None:
            return CassetteImage()
        bit_samples = sample_rate / profile.baud
        max_offset = max(1, int(math.ceil(bit_samples)))
        best_data: list[int] = []
        best_score = -1
        for offset in range(-max_offset, max_offset + 1):
            start = first + offset
            if start < 0:
                continue
            bits_total = int((len(samples) - start) / bit_samples)
            frames_count = bits_total // (1 + profile.data_bits + profile.stop_bits)
            data: list[int] = []
            score = 0
            for frame_index in range(frames_count):
                bit_values = []
                for bit_index in range(1 + profile.data_bits + profile.stop_bits):
                    a = int(
                        start
                        + (frame_index * (1 + profile.data_bits + profile.stop_bits) + bit_index)
                        * bit_samples
                    )
                    b = int(
                        start
                        + (
                            frame_index * (1 + profile.data_bits + profile.stop_bits)
                            + bit_index
                            + 1
                        )
                        * bit_samples
                    )
                    segment = samples[a : min(b, len(samples))]
                    if not segment:
                        break
                    crossings = sum(1 for x, y in zip(segment, segment[1:]) if (x < 0) != (y < 0))
                    bit_values.append(
                        profile.mark_hz
                        if crossings < (profile.mark_hz + profile.space_hz) / profile.baud
                        else profile.space_hz
                    )
                if len(bit_values) != 1 + profile.data_bits + profile.stop_bits:
                    break
                if bit_values[0] != profile.space_hz:
                    continue
                value = 0
                for bit in range(profile.data_bits):
                    freq = bit_values[1 + bit]
                    if freq == profile.mark_hz:
                        value |= 1 << bit
                if all(freq == profile.mark_hz for freq in bit_values[-profile.stop_bits :]):
                    data.append(value)
                    score += 1
            if score > best_score:
                best_score = score
                best_data = data
        return CassetteImage(bytes(best_data), profile)


__all__ = ["CassetteDrive", "CassetteImage", "CassetteProfile", "KCS_300"]
