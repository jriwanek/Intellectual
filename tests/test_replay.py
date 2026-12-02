# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.core.replay import ReplayMismatch, ReplayPlayer, ReplayRecorder
from emulator.gui.controller import EmulatorController


def test_replay_records_serial_input_and_reproduces_state(tmp_path):
    controller = EmulatorController("Intel 8008")
    recorder = ReplayRecorder()
    recorder.start(controller.machine)
    controller.serial.receive_text("A")
    recorder.record("serial_input", {"text": "A"})
    controller.machine.step()
    recorder.stop()

    path = tmp_path / "run.replay"
    recorder.save(str(path))
    player = ReplayPlayer.load(str(path))

    replay_controller = EmulatorController("Intel 8008")
    player.reset(replay_controller.machine)
    player.apply_due(replay_controller.machine)
    replay_controller.machine.step()
    player.verify_checkpoint(replay_controller.machine)
    assert player.finished()
    assert replay_controller.serial.pending_input() == 1


def test_replay_records_ready_and_interrupt():
    controller = EmulatorController("Intel 8008")
    recorder = ReplayRecorder()
    recorder.start(controller.machine)
    controller.machine.mcs8_bus.ready = False
    recorder.record("ready", {"value": False})
    controller.cpu.request_interrupt()
    recorder.record("interrupt")
    controller.machine.step()
    recorder.stop()
    assert [event.kind for event in recorder.events] == ["ready", "interrupt"]
    assert recorder.checkpoints[-1].cycle == controller.machine.clock.total_cycles


def test_replay_detects_state_divergence():
    controller = EmulatorController("Intel 8008")
    recorder = ReplayRecorder()
    recorder.start(controller.machine)
    controller.machine.step()
    recorder.stop()
    player = ReplayPlayer(recorder.to_dict())
    replay_controller = EmulatorController("Intel 8008")
    player.reset(replay_controller.machine)
    replay_controller.machine.step()
    replay_controller.cpu.pc = 2
    try:
        player.verify_checkpoint(replay_controller.machine)
    except ReplayMismatch:
        pass
    else:
        raise AssertionError("expected replay mismatch")


def test_controller_replay_api_records_external_events():
    controller = EmulatorController("Intel 8008")
    controller.start_replay_recording()
    controller.serial_receive("HELLO")
    controller.set_ready(False)
    controller.request_interrupt()
    controller.clear_interrupt()
    recorder = controller.stop_replay_recording()
    assert [event.kind for event in recorder.events] == [
        "serial_input",
        "ready",
        "interrupt",
        "clear_interrupt",
    ]


def test_controller_replay_records_paper_tape_control(tmp_path):
    controller = EmulatorController("Intel 4004")
    source = tmp_path / "input.tap"
    source.write_bytes(b"ABC")
    controller.start_replay_recording()
    controller.load_paper_tape(source)
    controller.start_paper_tape_reader()
    recorder = controller.stop_replay_recording()
    assert [event.kind for event in recorder.events] == ["paper_tape_load", "paper_tape_start"]
