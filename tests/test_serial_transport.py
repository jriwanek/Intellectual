# Intellectual - early Intel microprocessor emulator
# Copyright (C) 2026 Jasmine Iwanek
# SPDX-License-Identifier: GPL-2.0-or-later

import socket

from emulator.devices.serial_transport import TCPSerialEndpoint


def test_tcp_serial_server_accepts_and_receives_bytes():
    server = TCPSerialEndpoint(port=0, server=True)
    server.open()
    client = socket.create_connection((server.host, server.port), timeout=1)
    client.sendall(b"ABC")
    for _ in range(3):
        server.tick(1)
    assert server.read_received() == ord("A")
    assert server.read_received() == ord("B")
    assert server.read_received() == ord("C")
    client.close()
    server.close()


def test_tcp_serial_server_sends_bytes():
    server = TCPSerialEndpoint(port=0, server=True)
    server.open()
    client = socket.create_connection((server.host, server.port), timeout=1)
    server.tick(1)
    server.send(ord("Z"))
    assert client.recv(1) == b"Z"
    client.close()
    server.close()


def test_tcp_serial_state_round_trip():
    endpoint = TCPSerialEndpoint("localhost", 1234, server=True)
    endpoint.receive_bytes(b"XY")
    state = endpoint.save_state()
    restored = TCPSerialEndpoint()
    restored.load_state(state)
    assert restored.host == "localhost"
    assert restored.port == 1234
    assert restored.server is True
    assert restored.read_received() == ord("X")
    assert restored.read_received() == ord("Y")
