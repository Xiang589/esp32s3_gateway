from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from motor_studio.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Motor Studio")
    window = MainWindow()
    window.resize(1440, 900)
    if "--smoke-test" in sys.argv:
        window.close()
        return 0
    window.show()
    return app.exec()
