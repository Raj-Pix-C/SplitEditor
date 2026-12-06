from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QPlainTextEdit


class PaneEdit(QPlainTextEdit):
    """Plain-text pane that reports which line the mouse is over / clicked."""

    lineClicked = Signal(int, QPoint)  # local 0-based line, global position
    lineHovered = Signal(int)          # -1 when not over a line

    def __init__(self, read_only):
        super().__init__()
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setReadOnly(read_only)
        self.viewport().setMouseTracking(True)

    def line_at(self, pos):
        cur = self.cursorForPosition(pos)
        rect = self.cursorRect(cur)
        return cur.blockNumber() if rect.top() <= pos.y() <= rect.bottom() else -1

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.LeftButton:
            line = self.line_at(event.position().toPoint())
            if line >= 0:
                self.lineClicked.emit(line, event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.lineHovered.emit(self.line_at(event.position().toPoint()))
