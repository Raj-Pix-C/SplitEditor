"""Application bootstrap: QApplication, welcome screen, main window, command-line file."""

import faulthandler
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from .ui.main_window import SplitEditor
from .ui.welcome import WelcomeScreen


def launch(path=None):
    """Show the welcome screen; when it finishes, open the main window (exactly once).

    Input : `path`, an optional file to open on the command line.
    Output: (welcome, windows). `windows` is empty until the welcome screen has finished,
            then holds the one SplitEditor (the list also keeps the window alive).
    The file is loaded with a zero-delay timer AFTER the main window is shown: loading
    while the welcome screen is visible would block the event loop and its 5 s limit.
    """
    welcome = WelcomeScreen()
    windows = []

    def open_main_window():
        win = SplitEditor()
        windows.append(win)
        win.show()
        if path:
            QTimer.singleShot(0, lambda: win.load_path(path))

    welcome.finished.connect(open_main_window)
    welcome.show()
    return welcome, windows


def main():
    faulthandler.enable()  # a native crash now prints the Python stack
    app = QApplication(sys.argv)
    args = app.arguments()[1:]
    welcome, windows = launch(args[0] if args else None)  # noqa: F841  (kept alive until exit)
    sys.exit(app.exec())