from __future__ import annotations

import socket
import threading

from motor_studio.protocol.motor_protocol import Frame, FrameCodec, FrameDecoder
from motor_studio.transport.base import TransportBase


class TcpTransport(TransportBase):
    def __init__(self, host: str = "192.168.4.1", port: int = 3333) -> None:
        super().__init__()
        self.host = host
        self.port = port
        self._socket: socket.socket | None = None
        self._reader_thread: threading.Thread | None = None
        self._decoder = FrameDecoder()
        self._codec = FrameCodec()
        self._stop_reader = threading.Event()

    def connect(self) -> None:
        self._socket = socket.create_connection((self.host, self.port), timeout=3.0)
        self._socket.settimeout(0.5)
        self._stop_reader.clear()
        self._reader_thread = threading.Thread(target=self._reader_loop, name="tcp-transport-rx", daemon=True)
        self._reader_thread.start()
        self._emit_log(f"TCP connected to {self.host}:{self.port}")

    def disconnect(self) -> None:
        self._stop_reader.set()
        if self._socket is not None:
            try:
                self._socket.close()
            finally:
                self._socket = None
        self._emit_log("TCP disconnected")

    def is_connected(self) -> bool:
        return self._socket is not None

    def send_frame(self, frame: Frame) -> None:
        if self._socket is None:
            self._emit_error("TCP transport is disconnected")
            return
        self._socket.sendall(self._codec.encode(frame))

    def _reader_loop(self) -> None:
        assert self._socket is not None
        while not self._stop_reader.is_set():
            try:
                data = self._socket.recv(256)
                if not data:
                    break
                for frame in self._decoder.feed(data):
                    self._emit_frame(frame)
            except socket.timeout:
                continue
            except OSError as exc:
                self._emit_error(f"TCP receive error: {exc}")
                break
