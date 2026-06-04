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
        self._socket_lock = threading.Lock()

    def connect(self) -> None:
        sock = socket.create_connection((self.host, self.port), timeout=3.0)
        sock.settimeout(0.5)
        with self._socket_lock:
            self._socket = sock
        self._stop_reader.clear()
        self._reader_thread = threading.Thread(target=self._reader_loop, name="tcp-transport-rx", daemon=True)
        self._reader_thread.start()
        self._emit_log(f"TCP connected to {self.host}:{self.port}")

    def disconnect(self) -> None:
        self._stop_reader.set()
        sock = self._detach_socket()
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        if self._reader_thread is not None and self._reader_thread is not threading.current_thread():
            self._reader_thread.join(timeout=1.0)
        self._emit_log("TCP disconnected")
        self._emit_disconnected("TCP disconnected")

    def is_connected(self) -> bool:
        with self._socket_lock:
            return self._socket is not None

    def send_frame(self, frame: Frame) -> None:
        with self._socket_lock:
            sock = self._socket
        if sock is None:
            self._emit_error("TCP transport is disconnected")
            return
        try:
            sock.sendall(self._codec.encode(frame))
        except OSError as exc:
            self._mark_disconnected(f"TCP send error: {exc}", is_error=True)

    def _reader_loop(self) -> None:
        while not self._stop_reader.is_set():
            with self._socket_lock:
                sock = self._socket
            if sock is None:
                break
            try:
                data = sock.recv(256)
                if not data:
                    self._mark_disconnected("TCP remote disconnected")
                    break
                for frame in self._decoder.feed(data):
                    self._emit_frame(frame)
            except socket.timeout:
                continue
            except OSError as exc:
                if not self._stop_reader.is_set():
                    self._mark_disconnected(f"TCP receive error: {exc}", is_error=True)
                break

    def _detach_socket(self) -> socket.socket | None:
        with self._socket_lock:
            sock = self._socket
            self._socket = None
        return sock

    def _mark_disconnected(self, message: str, is_error: bool = False) -> None:
        sock = self._detach_socket()
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        if is_error:
            self._emit_error(message)
            self._emit_log("TCP disconnected")
        else:
            self._emit_log(message)
        self._emit_disconnected(message)
