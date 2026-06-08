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
        self._serial_lock = threading.Lock()

    def connect(self) -> None:
        import serial

        with self._serial_lock:
            self._serial = serial.Serial(self.port, self.baudrate, timeout=0.2)
        self._stop_reader.clear()
        self._reader_thread = threading.Thread(target=self._reader_loop, name="serial-transport-rx", daemon=True)
        self._reader_thread.start()
        self._emit_log(f"Serial connected to {self.port} at {self.baudrate}")

    def disconnect(self) -> None:
        self._stop_reader.set()
        with self._serial_lock:
            serial_port = self._serial
            self._serial = None
        if serial_port is not None:
            try:
                serial_port.close()
            except Exception as exc:  # noqa: BLE001 - serial driver exceptions vary by backend.
                self._emit_error(f"Serial close error: {exc}")
        if self._reader_thread is not None and self._reader_thread is not threading.current_thread():
            self._reader_thread.join(timeout=1.0)
        self._emit_log("Serial disconnected")
        self._emit_disconnected("Serial disconnected")

    def is_connected(self) -> bool:
        with self._serial_lock:
            return self._serial is not None and bool(self._serial.is_open)

    def send_frame(self, frame: Frame) -> None:
        with self._serial_lock:
            serial_port = self._serial
        if serial_port is None:
            self._emit_error("Serial transport is disconnected")
            return
        try:
            serial_port.write(self._codec.encode(frame))
        except Exception as exc:  # noqa: BLE001 - serial driver exceptions vary by backend.
            self._mark_disconnected(f"Serial write error: {exc}", is_error=True)

    def _reader_loop(self) -> None:
        while not self._stop_reader.is_set():
            with self._serial_lock:
                serial_port = self._serial
            if serial_port is None or not bool(serial_port.is_open):
                if not self._stop_reader.is_set():
                    self._mark_disconnected("Serial disconnected")
                break
            try:
                data = serial_port.read(256)
                if data:
                    for frame in self._decoder.feed(data):
                        self._emit_frame(frame)
            except Exception as exc:  # noqa: BLE001 - serial driver exceptions vary by backend.
                if not self._stop_reader.is_set():
                    self._mark_disconnected(f"Serial read error: {exc}", is_error=True)
                break

    def _mark_disconnected(self, message: str, is_error: bool = False) -> None:
        with self._serial_lock:
            serial_port = self._serial
            self._serial = None
        if serial_port is not None:
            try:
                serial_port.close()
            except Exception:
                pass
        if is_error:
            self._emit_error(message)
        else:
            self._emit_log(message)
        self._emit_disconnected(message)
