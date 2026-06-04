from __future__ import annotations

import threading

from motor_studio.protocol.motor_protocol import Frame, FrameCodec, FrameDecoder
from motor_studio.transport.base import TransportBase


class SerialTransport(TransportBase):
    def __init__(self, port: str = "COM1", baudrate: int = 115200) -> None:
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self._serial = None
        self._reader_thread: threading.Thread | None = None
        self._decoder = FrameDecoder()
        self._codec = FrameCodec()
        self._stop_reader = threading.Event()

    def connect(self) -> None:
        import serial

        self._serial = serial.Serial(self.port, self.baudrate, timeout=0.2)
        self._stop_reader.clear()
        self._reader_thread = threading.Thread(target=self._reader_loop, name="serial-transport-rx", daemon=True)
        self._reader_thread.start()
        self._emit_log(f"Serial connected to {self.port} at {self.baudrate}")

    def disconnect(self) -> None:
        self._stop_reader.set()
        if self._serial is not None:
            try:
                self._serial.close()
            finally:
                self._serial = None
        self._emit_log("Serial disconnected")

    def is_connected(self) -> bool:
        return self._serial is not None and bool(self._serial.is_open)

    def send_frame(self, frame: Frame) -> None:
        if self._serial is None:
            self._emit_error("Serial transport is disconnected")
            return
        self._serial.write(self._codec.encode(frame))

    def _reader_loop(self) -> None:
        while not self._stop_reader.is_set() and self._serial is not None:
            data = self._serial.read(256)
            if data:
                for frame in self._decoder.feed(data):
                    self._emit_frame(frame)
