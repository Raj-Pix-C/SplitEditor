"""Welcome screen: shown at launch for at most 5 seconds (AGENT.md §7).

A frameless, centred, always-on-top widget. It ends on click, any key, Esc, or after
WELCOME_MS, and emits `finished` exactly once.

The list of supported formats is derived from the format registry, never hard-coded.
"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..formats.registry import FORMATS
from .theme import (
    MUTED_TEXT_COLOR,
    WELCOME_BG_COLOR,
    WELCOME_BORDER_COLOR,
    WELCOME_TEXT_COLOR,
    font_families,
)

WELCOME_MS = 5000  # hard maximum on screen

# Formats announced before they exist. A line is added only while the format is NOT in the
# registry. When Markdown ships, delete its entry here (AGENT.md §7).
COMING_SOON = [("Markdown", ".md")]

# The welcome script lives in this one place so it can be translated later.
TITLE = "Welcome to Split File Editor"
TAGLINE = "Edit a file side by side and see every change."
LIST_HEADER = "You can open:"
THANKS = "Thank you for using Split File Editor!"
FOOTER = "Click or press any key to start"
COMING_SOON_TAG = "coming in the next update"
BULLET = "•"


def available_formats(formats=FORMATS):
    """[(name, primary_extension)], one entry per distinct format name, in registry order.

    Input : the registry mapping {extension: (name, ...)}.
    Output: for a format registered under several extensions (Markdown: .md, .markdown)
            the first extension wins. An empty registry gives [].
    """
    seen = {}
    for ext, spec in formats.items():
        seen.setdefault(spec[0], ext)  # spec[0] is the format name
    return list(seen.items())


def format_lines(formats=FORMATS, coming_soon=COMING_SOON):
    """Text of the bullet list, one string per line (without the bullet).

    Input : the registry and the COMING_SOON list.
    Output: "Name (.ext)" for every registry format, then "Name (.ext) — coming in the next
            update" for each COMING_SOON entry whose name is not already in the registry.
    """
    available = available_formats(formats)
    names = {name for name, _ in available}
    lines = [f"{name} ({ext})" for name, ext in available]
    lines += [f"{name} ({ext}) — {COMING_SOON_TAG}" for name, ext in coming_soon if name not in names]
    return lines


class WelcomeScreen(QWidget):
    """Frameless splash-style window. Emits `finished` once, however it is closed."""

    finished = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setObjectName("welcome")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(
            f"#welcome {{ background: {WELCOME_BG_COLOR}; border: 1px solid {WELCOME_BORDER_COLOR}; }}"
        )

        self._done = False  # guards `finished`: the timer and a click can race
        self._labels = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)  # the default coarse timer can be ~5% off
        self._timer.setInterval(WELCOME_MS)
        self._timer.timeout.connect(self.close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 32, 40, 24)
        layout.setSpacing(6)
        layout.addWidget(self._label(TITLE, 20, bold=True))
        layout.addSpacing(6)
        layout.addWidget(self._label(TAGLINE, 11))
        layout.addSpacing(14)
        layout.addWidget(self._label(LIST_HEADER, 11))
        for line in format_lines():
            layout.addWidget(self._label(f"  {BULLET}  {line}", 11))
        layout.addSpacing(14)
        layout.addWidget(self._label(THANKS, 11))
        layout.addSpacing(10)
        layout.addWidget(self._label(FOOTER, 9, muted=True))
        self.setMinimumWidth(460)
        self.adjustSize()

    def _label(self, text, point_size, bold=False, muted=False):
        label = QLabel(text)
        font = QFont()
        families = font_families()
        if families:
            font.setFamilies(families)
        font.setPointSize(point_size)
        font.setBold(bold)
        label.setFont(font)
        label.setStyleSheet(f"color: {MUTED_TEXT_COLOR if muted else WELCOME_TEXT_COLOR};")
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)  # clicks reach us
        self._labels.append(label)
        return label

    def text(self):
        """All the text shown, one line per label (used by tests)."""
        return "\n".join(label.text() for label in self._labels)

    # ---- lifetime ---------------------------------------------------------

    def showEvent(self, event):
        super().showEvent(event)
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            self.move(screen.availableGeometry().center() - self.rect().center())
        if not self._done and not self._timer.isActive():
            self._timer.start()
        self.raise_()
        self.activateWindow()  # so key presses reach us
        self.setFocus()

    def closeEvent(self, event):
        # Every way of ending (timer, click, key, window manager) passes through here.
        if not self._done:
            self._done = True
            self._timer.stop()
            self.finished.emit()
        super().closeEvent(event)

    def mousePressEvent(self, event):
        self.close()

    def keyPressEvent(self, event):
        self.close()