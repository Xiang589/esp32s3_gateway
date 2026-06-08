from __future__ import annotations

from collections.abc import Callable

from motor_studio.protocol.motor_protocol import Frame

FrameCallback = Callable[[Frame], None]
TextCallback = Callable[[str], None]


class TransportBase:
    def __init__(self) -> None:
        self.on_frame_received: FrameCallback | None = None
        self.on_error: TextCallback | None = None
        self.on_log: TextCallback | None = None
        self.on_disconnected: TextCallback | None = None

    def connect(self) -> None:
        raise NotImplementedError

    def disconnect(self) -> None:
        raise NotImplementedError

    def is_connected(self) -> bool:
        raise NotImplementedError

    def send_frame(self, frame: Frame) -> None:
        raise NotImplementedError

    def _emit_frame(self, frame: Frame) -> None:
        if self.on_frame_received is not None:
            self.on_frame_received(frame)

    def _emit_error(self, message: str) -> None:
        if self.on_error is not None:
            self.on_error(message)

    def _emit_log(self, message: str) -> None:
        if self.on_log is not None:
            self.on_log(message)

    def _emit_disconnected(self, message: str) -> None:
        if self.on_disconnected is not None:
            self.on_disconnected(message)
