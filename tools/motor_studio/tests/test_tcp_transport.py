from pathlib import Path
import socket
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from motor_studio.protocol.motor_protocol import CommandType, Frame
from motor_studio.transport.tcp_transport import TcpTransport


def test_tcp_transport_marks_disconnected_when_remote_closes():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    host, port = server.getsockname()

    def accept_and_close() -> None:
        conn, _ = server.accept()
        conn.close()
        server.close()

    thread = threading.Thread(target=accept_and_close, daemon=True)
    thread.start()

    transport = TcpTransport(host, port)
    logs = []
    errors = []
    transport.on_log = logs.append
    transport.on_error = errors.append

    transport.connect()
    for _ in range(20):
        messages = logs + errors
        if not transport.is_connected() and any("disconnect" in message.lower() for message in messages):
            break
        time.sleep(0.05)

    assert not transport.is_connected()
    assert any("disconnect" in message.lower() for message in logs + errors)


def test_tcp_transport_send_error_marks_disconnected():
    transport = TcpTransport()
    errors = []
    transport.on_error = errors.append

    transport.send_frame(Frame(version=1, command=CommandType.PING, sequence=1, payload=b""))

    assert not transport.is_connected()
    assert errors
