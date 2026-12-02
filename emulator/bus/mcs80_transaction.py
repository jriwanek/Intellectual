# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

from __future__ import annotations

from typing import Protocol

from emulator.bus.io import IOTransaction
from emulator.bus.memory import MemoryTransaction

MCS80Transaction = MemoryTransaction | IOTransaction


class MCS80TransactionBus(Protocol):
    """Memory/I/O operations required by the MCS-80 transaction boundary."""

    def read_program(self, address: int) -> int: ...
    def peek_program(self, address: int) -> int: ...
    def write_program(self, address: int, value: int) -> None: ...
    def read_port(self, port: int) -> int: ...
    def peek_port(self, port: int) -> int: ...
    def write_port(self, port: int, value: int) -> None: ...


class MCS80TransactionPlan:
    """Planned MCS-80 memory/I/O operations awaiting bus commitment.

    Planning uses non-consuming peeks and records the operations that the
    architectural instruction would perform.  Commitment is deliberately
    separate so a timed executor can perform the real bus operation at its
    documented T-state and then replay the recorded values into architectural
    execution without performing the operation twice.
    """

    def __init__(self, transactions: list[MCS80Transaction] | None = None):
        self.transactions = list(transactions or ())

    def append(self, transaction: MCS80Transaction) -> None:
        self.transactions.append(transaction)

    def extend(self, transactions: list[MCS80Transaction]) -> None:
        self.transactions.extend(transactions)

    def __len__(self) -> int:
        return len(self.transactions)

    def __iter__(self):
        return iter(self.transactions)

    def replay_bus(self) -> MCS80ReplayBus:
        return MCS80ReplayBus(self.transactions)

    @staticmethod
    def commit(
        bus: MCS80TransactionBus, transaction: MemoryTransaction | IOTransaction
    ) -> int | None:
        """Commit one planned transaction and return the committed read value."""
        if isinstance(transaction, MemoryTransaction):
            if transaction.operation == "read":
                value = bus.read_program(transaction.address) & 0xFF
                if value != (transaction.value & 0xFF):
                    raise RuntimeError("MCS-80 timed memory read changed before commitment")
                return value
            if transaction.operation == "write":
                bus.write_program(transaction.address, transaction.value & 0xFF)
                return None
            raise RuntimeError(f"unsupported memory transaction operation: {transaction.operation}")

        if isinstance(transaction, IOTransaction):
            if transaction.operation == "read":
                value = bus.read_port(transaction.port) & 0xFF
                if value != (transaction.value & 0xFF):
                    raise RuntimeError("MCS-80 timed I/O read changed before commitment")
                return value
            if transaction.operation == "write":
                bus.write_port(transaction.port, transaction.value & 0xFF)
                return None
            raise RuntimeError(f"unsupported I/O transaction operation: {transaction.operation}")

        raise TypeError(f"unsupported MCS-80 transaction type: {type(transaction)!r}")

    def commit_all(self, bus: MCS80TransactionBus) -> None:
        """Commit every planned operation in order."""
        session = self.session(bus)
        for _ in self.transactions:
            session.commit_next()
        session.assert_complete()

    def session(self, bus: MCS80TransactionBus) -> "MCS80TransactionSession":
        """Create a stateful commitment session for this transaction plan."""
        return MCS80TransactionSession(self, bus)


class MCS80TransactionSession:
    """Commit a planned MCS-80 transaction sequence incrementally.

    A session is the machine-level boundary between planning and commitment.
    It deliberately owns the transaction cursor so timed CPU implementations
    do not each need their own subtly different commitment bookkeeping.
    """

    def __init__(self, plan: MCS80TransactionPlan, bus: MCS80TransactionBus):
        self.plan = plan
        self.bus = bus
        self.index = 0

    @property
    def remaining(self) -> int:
        return len(self.plan) - self.index

    @property
    def complete(self) -> bool:
        return self.index == len(self.plan)

    def commit_next(self) -> int | None:
        """Commit the next planned operation, returning a read value."""
        if self.complete:
            return None
        transaction = self.plan.transactions[self.index]
        result = self.plan.commit(self.bus, transaction)
        self.index += 1
        return result

    def assert_complete(self) -> None:
        """Require that every planned transaction has been committed."""
        if not self.complete:
            raise RuntimeError(
                f"MCS-80 transaction plan has {self.remaining} uncommitted transaction(s)"
            )


class MCS80PlanningBus:
    """Bus facade that plans operations using non-consuming inspection."""

    def __init__(self, bus: MCS80TransactionBus):
        self.bus = bus
        self.plan = MCS80TransactionPlan()

    @property
    def transactions(self):
        """Compatibility view of the planned transaction sequence."""
        return self.plan.transactions

    def read_program(self, address: int) -> int:
        value = self.bus.peek_program(address) & 0xFF
        self.plan.append(MemoryTransaction("read", address & 0xFFFF, value))
        return value

    def write_program(self, address: int, value: int) -> None:
        self.plan.append(MemoryTransaction("write", address & 0xFFFF, value & 0xFF))

    def read_port(self, port: int) -> int:
        value = self.bus.peek_port(port) & 0xFF
        self.plan.append(IOTransaction("read", port & 0xFF, value))
        return value

    def write_port(self, port: int, value: int) -> None:
        self.plan.append(IOTransaction("write", port & 0xFF, value & 0xFF))


class MCS80ReplayBus:
    """Bus facade that replays a committed transaction sequence."""

    def __init__(self, transactions):
        self.transactions = list(transactions)
        self.index = 0

    def _next(self, operation, kind, address, value=None):
        if self.index >= len(self.transactions):
            raise RuntimeError("MCS-80 replay exhausted")
        transaction = self.transactions[self.index]
        self.index += 1
        if not isinstance(transaction, kind) or transaction.operation != operation:
            raise RuntimeError("MCS-80 replay transaction mismatch")
        if isinstance(transaction, MemoryTransaction):
            if transaction.address != (address & 0xFFFF):
                raise RuntimeError("MCS-80 replay memory address mismatch")
        else:
            if transaction.port != (address & 0xFF):
                raise RuntimeError("MCS-80 replay I/O port mismatch")
        if value is not None and (transaction.value & 0xFF) != (value & 0xFF):
            raise RuntimeError("MCS-80 replay write value mismatch")
        return transaction.value

    def read_program(self, address: int) -> int:
        return self._next("read", MemoryTransaction, address)

    def write_program(self, address: int, value: int) -> None:
        self._next("write", MemoryTransaction, address, value)

    def read_port(self, port: int) -> int:
        return self._next("read", IOTransaction, port)

    def write_port(self, port: int, value: int) -> None:
        self._next("write", IOTransaction, port, value)
