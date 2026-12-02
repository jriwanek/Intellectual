# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from emulator.bus.io import IOTransaction
from emulator.bus.mcs80_transaction import MCS80PlanningBus, MCS80ReplayBus, MCS80TransactionPlan
from emulator.bus.memory import MemoryTransaction


class FakeBus:
    def __init__(self):
        self.memory = {0x1000: 0x42}
        self.ports = {0x10: 0xA5}
        self.committed = []

    def read_program(self, address):
        value = self.memory[address]
        self.committed.append(("memory_read", address, value))
        return value

    def peek_program(self, address):
        return self.memory[address]

    def write_program(self, address, value):
        self.memory[address] = value
        self.committed.append(("memory_write", address, value))

    def read_port(self, port):
        value = self.ports[port]
        self.committed.append(("io_read", port, value))
        return value

    def peek_port(self, port):
        return self.ports[port]

    def write_port(self, port, value):
        self.ports[port] = value
        self.committed.append(("io_write", port, value))


def test_shared_planning_bus_records_without_committing():
    bus = FakeBus()
    planner = MCS80PlanningBus(bus)
    assert planner.read_program(0x1000) == 0x42
    planner.write_program(0x1001, 0x33)
    assert planner.read_port(0x10) == 0xA5
    planner.write_port(0x11, 0x77)
    assert bus.committed == []
    assert planner.plan.transactions == [
        MemoryTransaction("read", 0x1000, 0x42),
        MemoryTransaction("write", 0x1001, 0x33),
        IOTransaction("read", 0x10, 0xA5),
        IOTransaction("write", 0x11, 0x77),
    ]


def test_transaction_plan_commits_in_order():
    bus = FakeBus()
    plan = MCS80TransactionPlan(
        [
            MemoryTransaction("read", 0x1000, 0x42),
            MemoryTransaction("write", 0x1001, 0x33),
            IOTransaction("read", 0x10, 0xA5),
            IOTransaction("write", 0x11, 0x77),
        ]
    )
    plan.commit_all(bus)
    assert bus.committed == [
        ("memory_read", 0x1000, 0x42),
        ("memory_write", 0x1001, 0x33),
        ("io_read", 0x10, 0xA5),
        ("io_write", 0x11, 0x77),
    ]


def test_replay_bus_validates_address_and_write_value():
    replay = MCS80ReplayBus([MemoryTransaction("write", 0x1000, 0x55)])
    try:
        replay.write_program(0x1001, 0x55)
    except RuntimeError as exc:
        assert "address mismatch" in str(exc)
    else:
        raise AssertionError("replay accepted the wrong memory address")

    replay = MCS80ReplayBus([IOTransaction("write", 0x10, 0x55)])
    try:
        replay.write_port(0x10, 0x56)
    except RuntimeError as exc:
        assert "value mismatch" in str(exc)
    else:
        raise AssertionError("replay accepted the wrong I/O write value")


def test_transaction_session_commits_incrementally_and_tracks_cursor():
    from emulator.bus.mcs80_transaction import MCS80TransactionPlan

    bus = FakeBus()
    plan = MCS80TransactionPlan(
        [
            MemoryTransaction("read", 0x1000, 0x42),
            MemoryTransaction("write", 0x1001, 0x33),
        ]
    )
    session = plan.session(bus)

    assert session.remaining == 2
    assert not session.complete
    assert session.commit_next() == 0x42
    assert session.remaining == 1
    assert session.commit_next() is None
    assert session.complete
    session.assert_complete()
    assert bus.committed == [("memory_read", 0x1000, 0x42), ("memory_write", 0x1001, 0x33)]


def test_transaction_session_rejects_incomplete_plan():
    from emulator.bus.mcs80_transaction import MCS80TransactionPlan

    bus = FakeBus()
    plan = MCS80TransactionPlan(
        [
            MemoryTransaction("write", 0x1000, 0x55),
        ]
    )
    session = plan.session(bus)

    import pytest

    with pytest.raises(RuntimeError, match="1 uncommitted transaction"):
        session.assert_complete()
