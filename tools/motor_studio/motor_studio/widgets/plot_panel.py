from __future__ import annotations

import time

from PySide6.QtWidgets import QCheckBox, QGroupBox, QHBoxLayout, QPushButton, QVBoxLayout, QWidget
import pyqtgraph as pg

from motor_studio.models.motor_state import MotorState
from motor_studio.utils.ring_buffer import RingBuffer


class PlotPanel(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Plot", parent)
        self.pause_button = QPushButton("Pause")
        self.clear_button = QPushButton("Clear")
        self.csv_log_check = QCheckBox("CSV log")
        self.csv_log_check.setEnabled(False)
        self.csv_log_check.setToolTip("CSV logging is reserved for a later integration phase.")

        self.plot = pg.PlotWidget()
        self.plot.setBackground("#111827")
        self.plot.addLegend()
        self.plot.setLabel("bottom", "Seconds")
        self.plot.setLabel("left", "Value")

        self._paused = False
        self._window_seconds = 60.0
        self._buffers = {
            "target_rpm": RingBuffer(1200),
            "current_rpm": RingBuffer(1200),
            "target_position": RingBuffer(1200),
            "current_position": RingBuffer(1200),
            "fault_flags": RingBuffer(1200),
            "link_state": RingBuffer(1200),
        }
        self._curves = {
            "target_rpm": self.plot.plot(pen=pg.mkPen("#60A5FA", width=2), name="target_rpm"),
            "current_rpm": self.plot.plot(pen=pg.mkPen("#34D399", width=2), name="current_rpm"),
            "target_position": self.plot.plot(pen=pg.mkPen("#FBBF24", width=1), name="target_position"),
            "current_position": self.plot.plot(pen=pg.mkPen("#F87171", width=1), name="current_position"),
            "fault_flags": self.plot.plot(pen=pg.mkPen("#FB7185", width=2), name="fault/link"),
        }

        controls = QHBoxLayout()
        controls.addWidget(self.pause_button)
        controls.addWidget(self.clear_button)
        controls.addWidget(self.csv_log_check)
        controls.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.plot)

        self.pause_button.clicked.connect(self.toggle_pause)
        self.clear_button.clicked.connect(self.clear)

    def append_state(self, state: MotorState) -> None:
        if self._paused:
            return

        now = time.time()
        self._buffers["target_rpm"].append(now, state.target_rpm)
        self._buffers["current_rpm"].append(now, state.current_rpm)
        self._buffers["target_position"].append(now, state.target_position)
        self._buffers["current_position"].append(now, state.current_position)
        self._buffers["fault_flags"].append(now, float(state.fault_flags))
        self._buffers["link_state"].append(now, 1.0 if state.link_alive else 0.0)
        self._refresh(now)

    def toggle_pause(self) -> None:
        self._paused = not self._paused
        self.pause_button.setText("Resume" if self._paused else "Pause")

    def clear(self) -> None:
        for buffer in self._buffers.values():
            buffer.clear()
        for curve in self._curves.values():
            curve.setData([], [])

    def _refresh(self, now: float) -> None:
        start = now - self._window_seconds
        for name, curve in self._curves.items():
            buffer_name = "fault_flags" if name == "fault_flags" else name
            xs, ys = self._buffers[buffer_name].values_since(start)
            curve.setData([x - now for x in xs], ys)
