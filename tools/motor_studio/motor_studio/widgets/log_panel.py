from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QGroupBox, QTextEdit, QVBoxLayout, QWidget


class LogPanel(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Log / Terminal", parent)
        self.raw_frame_view = QCheckBox("Raw frame view")
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self.raw_frame_view)
        layout.addWidget(self.text)

    def append_log(self, message: str) -> None:
        self.text.append(message)
