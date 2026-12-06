"""Application bootstrap: QApplication, main window, command-line file."""

import faulthandler
import sys

from PySide6.QtWidgets import QApplication

from .ui.main_window import SplitEditor


def main():
    faulthandler.enable()  # a native crash now prints the Python stack
    app = QApplication(sys.argv)
    win = SplitEditor()
    win.show()
    args = app.arguments()[1:]
    if args:
        win.load_path(args[0])
    sys.exit(app.exec())
