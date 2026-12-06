"""Main window: split panes, paging, live diff, validation and file handling.

Data model
----------
orig_lines     : original file as a list of lines (never changes)
edited_chunks  : one list of lines per page, in original-page coordinates.
                 Editing page k only touches edited_chunks[k], so a page's
                 left/right panes always line up regardless of other pages.
"""

import bisect
import codecs

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QKeySequence,
    QShortcut,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..core.diff import compute_diff, restore_line
from ..core.encoding import ENCODINGS, detect_encoding
from ..core.paging import DEFAULT_PAGE_SIZE, PAGE_SIZES, rechunk
from ..core.text import ASTRAL_RE, normalize_newlines, split_lines
from ..formats.registry import FORMATS, QT_FILTER, ValidationError
from ..formats.txt import _validate_text
from .find_panel import FindReplaceMixin
from .pane import PaneEdit
from .theme import (
    ERROR_LINE_COLOR,
    FALLBACK_FONTS,
    FONT_CANDIDATES,
    LEFT_CHAR_COLOR,
    LEFT_LINE_COLOR,
    RIGHT_CHAR_COLOR,
)


class SplitEditor(FindReplaceMixin, QMainWindow):
    DEBOUNCE_MS = 150
    VALIDATE_AUTO_BYTES = 2_000_000  # larger files: validate on demand (Validate button)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Split File Editor")
        self.resize(1400, 820)

        self.path = None
        self.loaded = False
        self.raw = b""
        self.encoding = "utf-8"
        self.newline = "\n"
        self.orig_lines = []
        self.edited_chunks = [[]]
        self.page = 0
        self.page_size = DEFAULT_PAGE_SIZE  # int, or None for "All"

        self._dirty = set()         # page numbers whose edited text differs from the original
        self._left_changed = set()  # local 0-based line numbers highlighted on the left
        self._syncing = False
        self._error_line = None     # (page, 1-based local line) of the last validation error
        self._bulk_history = []     # last few replace-all operations, for "Undo last bulk"

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.DEBOUNCE_MS)
        self._timer.timeout.connect(self._refresh_diff)

        self._build_ui()
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self.open_file)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self.save_file)
        for key in ("Ctrl+F", "Ctrl+H"):
            QShortcut(QKeySequence(key), self).activated.connect(self.show_find)
        QShortcut(QKeySequence("F3"), self).activated.connect(lambda: self._find_step())
        QShortcut(QKeySequence("Shift+F3"), self).activated.connect(lambda: self._find_step(backward=True))

    # ---- layout -----------------------------------------------------------

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(6, 4, 6, 2)

        def button(text, slot):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False: slot())
            return b

        # row 1: file + paging
        row1 = QHBoxLayout()
        row1.addWidget(button("Open…", self.open_file))
        row1.addWidget(button("Save As…", self.save_file))
        row1.addWidget(button("Revert all", self.revert))
        row1.addWidget(button("Validate", self.validate))
        row1.addSpacing(14)
        row1.addWidget(QLabel("Lines per page:"))
        self.size_box = QComboBox()
        self.size_box.setEditable(True)
        self.size_box.addItems(PAGE_SIZES)
        self.size_box.setCurrentText(str(DEFAULT_PAGE_SIZE))
        self.size_box.setFixedWidth(80)
        self.size_box.activated.connect(self._on_size_change)
        self.size_box.lineEdit().returnPressed.connect(self._on_size_change)
        row1.addWidget(self.size_box)
        self.prev_btn = button("◀ Prev", lambda: self._goto(self.page - 1))
        self.next_btn = button("Next ▶", lambda: self._goto(self.page + 1))
        row1.addWidget(self.prev_btn)
        row1.addWidget(self.next_btn)
        self.page_label = QLabel("")
        row1.addWidget(self.page_label)
        self.file_label = QLabel("No file loaded")
        self.file_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        row1.addWidget(self.file_label, 1)
        root.addLayout(row1)

        # row 2: encoding + font
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Encoding:"))
        self.enc_box = QComboBox()
        self.enc_box.setEditable(True)
        self.enc_box.addItems(ENCODINGS)
        self.enc_box.setCurrentText(self.encoding)
        self.enc_box.setFixedWidth(110)
        self.enc_box.activated.connect(self._on_encoding_change)
        self.enc_box.lineEdit().returnPressed.connect(self._on_encoding_change)
        row2.addWidget(self.enc_box)
        row2.addSpacing(14)
        row2.addWidget(QLabel("Font:"))
        # Plain list of Bengali-capable families (a QFontComboBox would load a
        # preview of EVERY installed font, which can crash on broken fonts).
        self.font_box = QComboBox()
        bn = sorted(set(QFontDatabase.families(QFontDatabase.WritingSystem.Bengali)))
        self.font_box.addItems(bn or sorted(set(QFontDatabase.families())))
        self.font_box.setFixedWidth(240)
        row2.addWidget(self.font_box)
        self.fsize = QSpinBox()
        self.fsize.setRange(6, 48)
        self.fsize.setValue(13)
        row2.addWidget(self.fsize)
        row2.addSpacing(14)
        row2.addWidget(button("Find / Replace (Ctrl+F)", self.toggle_find))
        row2.addStretch(1)
        root.addLayout(row2)
        self._build_find_panel(root)

        # panes: two equal columns -> window is always split exactly in half
        self.left = PaneEdit(read_only=True)
        self.right = PaneEdit(read_only=False)
        self.left.setStyleSheet("QPlainTextEdit { background: #f6f6f6; }")
        self.right.setUndoRedoEnabled(True)
        panes = QHBoxLayout()
        for title, edit in (("ORIGINAL (read-only) — click a highlighted line to undo it", self.left),
                            ("EDITABLE", self.right)):
            col = QVBoxLayout()
            lbl = QLabel(title)
            lbl.setAlignment(Qt.AlignCenter)
            col.addWidget(lbl)
            col.addWidget(edit)
            panes.addLayout(col, 1)
        root.addLayout(panes, 1)

        self.status = QLabel("Open a file to begin.")
        self.statusBar().addWidget(self.status, 1)

        # fonts
        fams = set(QFontDatabase.families())
        fam = next((f for f in FONT_CANDIDATES if f in fams), None)
        if fam:
            if self.font_box.findText(fam) < 0:
                self.font_box.addItem(fam)
            self.font_box.setCurrentText(fam)
        self._apply_font()
        self.font_box.currentTextChanged.connect(self._apply_font)
        self.fsize.valueChanged.connect(self._apply_font)

        # behaviour
        self.right.document().contentsChanged.connect(self._on_modified)
        self.left.lineClicked.connect(self._on_left_click)
        self.left.lineHovered.connect(self._on_left_hover)
        for a, b in ((self.left, self.right), (self.right, self.left)):
            a.verticalScrollBar().valueChanged.connect(self._make_scroll_sync(b))

    def _make_scroll_sync(self, dst):
        """Both panes show the same top line (scrollbar units are lines)."""
        def sync(value):
            if self._syncing:
                return
            self._syncing = True
            dst.verticalScrollBar().setValue(value)
            self._syncing = False
        return sync

    def _apply_font(self, *_):
        primary = self.font_box.currentText()
        installed = set(QFontDatabase.families())
        font = QFont()
        if primary:
            font.setFamilies([primary] + [f for f in FALLBACK_FONTS if f in installed and f != primary])
        font.setPointSize(self.fsize.value())
        self.left.setFont(font)
        self.right.setFont(font)

    # ---- paging helpers ---------------------------------------------------

    def _eff(self, size="current"):
        """Effective lines-per-page (a number even when 'All' = None)."""
        size = self.page_size if size == "current" else size
        return size or max(len(self.orig_lines), 1)

    def _n_pages(self, size="current"):
        return max(1, -(-len(self.orig_lines) // self._eff(size)))

    def _orig_chunk(self, k):
        eff = self._eff()
        return self.orig_lines[k * eff:(k + 1) * eff]

    def _page_start(self):
        return self.page * self._eff()

    def _goto(self, page):
        if not self.loaded:
            return
        self._sync_model()
        page = max(0, min(page, self._n_pages() - 1))
        if page != self.page:
            self.page = page
            self._render_page()

    def _on_size_change(self, *_):
        txt = self.size_box.currentText().strip()
        try:
            new = None if txt.lower() == "all" else int(txt)
            if new is not None and new < 1:
                raise ValueError
        except ValueError:
            QMessageBox.warning(self, "Lines per page", "Enter a positive number or 'All'.")
            self.size_box.setCurrentText("All" if self.page_size is None else str(self.page_size))
            return

        if new == self.page_size:
            return
        if not self.loaded:
            self.page_size = new
            return

        self._sync_model()
        old_eff = self._eff()
        first_line = self.page * old_eff
        new_eff = self._eff(new)

        self.edited_chunks = rechunk(self.orig_lines, self.edited_chunks, old_eff, new_eff)
        self.page_size = new
        self.page = min(first_line // new_eff, self._n_pages() - 1)
        self._dirty = {k for k, c in enumerate(self.edited_chunks) if c != self._orig_chunk(k)}
        self._bulk_history = []
        self._render_page()

    # ---- encoding ---------------------------------------------------------

    def _on_encoding_change(self, *_):
        enc = self.enc_box.currentText().strip()
        try:
            codecs.lookup(enc)
        except LookupError:
            QMessageBox.warning(self, "Encoding", f"Unknown encoding: {enc}")
            self.enc_box.setCurrentText(self.encoding)
            return
        if enc == self.encoding:
            return
        if not self.loaded:
            self.encoding = enc
            return
        self._sync_model()
        if self._dirty and QMessageBox.question(
            self, "Change encoding",
            "Re-reading the file with another encoding discards your edits. Continue?",
        ) != QMessageBox.Yes:
            self.enc_box.setCurrentText(self.encoding)
            return
        self._decode_and_load(enc)

    # ---- file handling ----------------------------------------------------

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open file", "", QT_FILTER)
        if path:
            self.load_path(path)

    def load_path(self, path):
        try:
            with open(path, "rb") as f:
                data = f.read()
        except Exception as exc:
            QMessageBox.critical(self, "Open failed", str(exc))
            return
        self.path, self.raw = path, data
        self.file_label.setText(path)
        self._decode_and_load(detect_encoding(data))

    def _decode_and_load(self, enc):
        try:
            text = self.raw.decode(enc)
        except (UnicodeError, LookupError) as exc:
            QMessageBox.critical(self, "Decode failed", f"Cannot read this file as {enc}:\n{exc}")
            self.enc_box.setCurrentText(self.encoding)
            return
        text, self.newline = normalize_newlines(text)
        if "\u2028" in text or "\u2029" in text:
            QMessageBox.warning(
                self, "Special line separators",
                "This file contains Unicode line/paragraph separators (U+2028/U+2029).\n"
                "The editor shows them as normal line breaks, so edited pages will save them as '\\n'.",
            )
        self.encoding = enc
        self.enc_box.setCurrentText(enc)
        self.orig_lines = split_lines(text)
        self.loaded = True
        self.page = 0
        self.edited_chunks = [list(self._orig_chunk(k)) for k in range(self._n_pages())]
        self._dirty = set()
        self._bulk_history = []
        self._render_page()

    def revert(self):
        if not self.loaded:
            return
        self._sync_model()
        if self._dirty and QMessageBox.question(
            self, "Revert all", "Discard all edits on every page and restore the original?"
        ) != QMessageBox.Yes:
            return
        self.edited_chunks = [list(self._orig_chunk(k)) for k in range(self._n_pages())]
        self._dirty = set()
        self._bulk_history = []
        self._render_page()

    def save_file(self):
        if not self.loaded:
            return
        fmt, _info, err = self._run_validation()  # also syncs the right pane into the model
        if err is not None:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("Validation failed")
            box.setText(f"The edited {fmt} is not valid:\n{err.where()}")
            go = box.addButton("Go to error", QMessageBox.AcceptRole)
            anyway = box.addButton("Save anyway", QMessageBox.DestructiveRole)
            box.addButton(QMessageBox.Cancel)
            box.setDefaultButton(go)
            box.exec()
            if box.clickedButton() is go:
                self._goto_error(err)
                return
            if box.clickedButton() is not anyway:
                return
        name = self.path.replace("\\", "/").rsplit("/", 1)[-1]
        out, _ = QFileDialog.getSaveFileName(self, "Save As", name, QT_FILTER)
        if not out:
            return
        text = self._full_edited_text().replace("\n", self.newline)
        enc = self.encoding
        try:
            data = text.encode(enc)
        except UnicodeEncodeError:
            if QMessageBox.question(
                self, "Encoding", f"Some characters can't be stored as {enc}.\nSave as UTF-8 instead?"
            ) != QMessageBox.Yes:
                return
            enc, data = "utf-8", text.encode("utf-8")
        try:
            with open(out, "wb") as f:
                f.write(data)
        except Exception as exc:
            QMessageBox.critical(self, "Save failed", str(exc))
            return
        self._set_status(f"Saved to {out} ({enc})")

    def _format_info(self):
        ext = "." + self.path.rsplit(".", 1)[-1].lower() if "." in self.path else ""
        return FORMATS.get(ext, ("Text", _validate_text))

    def _set_status(self, text, error=False):
        self.status.setStyleSheet("color: #b00020;" if error else "")
        self.status.setText(text)

    def _run_validation(self):
        """Validate the WHOLE edited file. -> (format name, info, error or None)."""
        self._sync_model()
        name, validator = self._format_info()
        text = self._full_edited_text()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return name, validator(text), None
        except ValidationError as exc:
            return name, None, exc
        except Exception as exc:  # e.g. RecursionError on absurdly nested JSON
            return name, None, ValidationError(str(exc) or type(exc).__name__)
        finally:
            QApplication.restoreOverrideCursor()

    def _goto_error(self, err):
        """Show the error: right page, cursor on the line/column, tinted line, focus."""
        self._sync_model()
        if err.line is None:
            self._set_status(f"✖ {err.msg}", error=True)
            return
        acc, past_end = 0, True
        for k, c in enumerate(self.edited_chunks):
            if err.line <= acc + len(c):
                past_end = False
                break
            acc += len(c)
        if k != self.page:
            self.page = k
            self._render_page()
        doc = self.right.document()
        blk = doc.lastBlock() if past_end else doc.findBlockByNumber(err.line - acc - 1)
        if not blk.isValid():
            blk = doc.lastBlock()
        text = blk.text()
        col = len(text) if past_end else max(0, min((err.col or 1) - 1, len(text)))
        pos = blk.position() + col + sum(1 for _ in ASTRAL_RE.finditer(text, 0, col))
        cur = QTextCursor(doc)
        cur.setPosition(pos)
        self.right.setTextCursor(cur)
        self._error_line = (self.page, blk.blockNumber() + 1)
        self._refresh_diff()
        self.right.centerCursor()
        self.right.setFocus()
        self._set_status(f"✖ {err.where()}", error=True)

    def validate(self):
        if not self.loaded:
            return
        name, info, err = self._run_validation()
        if err is None:
            self._set_status(f"✔ {name}: {info}")
            QMessageBox.information(self, "Validate", f"{name}: {info}")
        else:
            self._goto_error(err)

    # ---- text helpers -----------------------------------------------------

    def _full_edited_text(self):
        return "".join(ln for c in self.edited_chunks for ln in c)

    def _sync_model(self):
        """Pull what is currently in the right pane into the model."""
        self._timer.stop()
        if not self.loaded:
            return
        chunk = split_lines(self.right.toPlainText())
        self.edited_chunks[self.page] = chunk
        if chunk == self._orig_chunk(self.page):
            self._dirty.discard(self.page)
        else:
            self._dirty.add(self.page)

    def _render_page(self):
        """Load the current page into both panes (resets typing-undo history)."""
        self._error_line = None
        a = self._orig_chunk(self.page)
        b = self.edited_chunks[self.page]

        self.right.document().contentsChanged.disconnect(self._on_modified)
        self.left.setPlainText("".join(a))
        self.right.setPlainText("".join(b))
        self.right.document().clearUndoRedoStacks()
        self.right.document().contentsChanged.connect(self._on_modified)
        self.left.verticalScrollBar().setValue(0)
        self.right.verticalScrollBar().setValue(0)

        n, eff = len(self.orig_lines), self._eff()
        pages = self._n_pages()
        if n:
            lo, hi = self.page * eff + 1, min((self.page + 1) * eff, n)
            self.page_label.setText(f"Page {self.page + 1}/{pages}  (lines {lo}–{hi} of {n})")
        else:
            self.page_label.setText("Page 1/1  (empty file)")
        self.prev_btn.setEnabled(self.page > 0)
        self.next_btn.setEnabled(self.page < pages - 1)

        self._update_scope_label()
        self._update_bulk_ui()
        self._refresh_diff()

    def _replace_right(self, text):
        """Swap the right pane's content as ONE undoable step (Ctrl+Z works)."""
        scroll = self.right.verticalScrollBar().value()
        cur = QTextCursor(self.right.document())
        cur.beginEditBlock()
        cur.select(QTextCursor.Document)
        cur.insertText(text)
        cur.endEditBlock()
        self.right.verticalScrollBar().setValue(scroll)

    # ---- live diff --------------------------------------------------------

    def _on_modified(self):
        self._timer.start()

    @staticmethod
    def _selection(doc, start, end, color, full_width=False):
        cur = QTextCursor(doc)
        cur.setPosition(start)
        if end > start:
            cur.setPosition(end, QTextCursor.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(color))
        if full_width:
            fmt.setProperty(QTextFormat.FullWidthSelection, True)
        sel = QTextEdit.ExtraSelection()
        sel.cursor = cur
        sel.format = fmt
        return sel

    def _range_selections(self, edit, text, ranges, color):
        """Char ranges (code points) -> selections (Qt counts UTF-16 units)."""
        astral = [m.start() for m in ASTRAL_RE.finditer(text)]

        def pos(off):
            return off + bisect.bisect_left(astral, off)

        doc = edit.document()
        return [self._selection(doc, pos(s), pos(e), color) for s, e in ranges]

    def _refresh_diff(self):
        if not self.loaded:
            return
        self._sync_model()
        a = self._orig_chunk(self.page)
        b = self.edited_chunks[self.page]
        ops, left_r, right_r = compute_diff(a, b)

        ldoc = self.left.document()
        left_sel = []
        self._left_changed = set()
        for tag, i1, i2, _j1, _j2 in ops:
            if tag != "equal" and i2 > i1:
                for ln in range(i1, i2):
                    blk = ldoc.findBlockByNumber(ln)
                    if blk.isValid():
                        left_sel.append(self._selection(ldoc, blk.position(), blk.position(),
                                                        LEFT_LINE_COLOR, full_width=True))
                    self._left_changed.add(ln)
        left_sel += self._range_selections(self.left, "".join(a), left_r, LEFT_CHAR_COLOR)
        b_text = "".join(b)
        right_sel = []
        if self._error_line and self._error_line[0] == self.page:
            rdoc = self.right.document()
            blk = rdoc.findBlockByNumber(self._error_line[1] - 1)
            if blk.isValid():
                right_sel.append(self._selection(rdoc, blk.position(), blk.position(),
                                                 ERROR_LINE_COLOR, full_width=True))
        right_sel += self._range_selections(self.right, b_text, right_r, RIGHT_CHAR_COLOR)
        right_sel += self._find_selections(b_text)

        self.left.setExtraSelections(left_sel)
        self.right.setExtraSelections(right_sel)
        self._update_status(len(left_r) + len(right_r))

    def _update_status(self, page_regions):
        name, validator = self._format_info()
        bad = False
        if len(self.raw) <= self.VALIDATE_AUTO_BYTES:
            try:
                info = validator(self._full_edited_text())
            except ValidationError as exc:
                info, bad = f"INVALID — {exc.where()}", True
            except Exception as exc:
                info, bad = f"INVALID — {exc}", True
        else:
            info = "not validated (large file — click Validate)"
        hint = "  [not UTF-8: if text looks garbled, pick another Encoding]" if self.encoding in (
            "latin-1", "cp1252") else ""
        self._set_status(
            f"{name} ({self.encoding}) | {info} | this page: {page_regions} changed region(s) | "
            f"pages modified: {len(self._dirty)}/{self._n_pages()}{hint}",
            error=bad,
        )

    # ---- click-to-undo on the left pane ----------------------------------

    def _on_left_hover(self, line):
        cursor = Qt.PointingHandCursor if line in self._left_changed else Qt.IBeamCursor
        self.left.viewport().setCursor(cursor)

    def _on_left_click(self, line, global_pos):
        if line in self._left_changed:
            QTimer.singleShot(0, lambda: self._popup(line, global_pos))

    def _popup(self, line, global_pos):
        menu = QMenu(self)
        act = menu.addAction(f"Undo change on line {self._page_start() + line + 1}")
        if menu.exec(global_pos) is act:
            self._undo_line(line)

    def _undo_line(self, line):
        self._sync_model()
        new_b = restore_line(self._orig_chunk(self.page), self.edited_chunks[self.page], line)
        if new_b is None:
            return
        self.edited_chunks[self.page] = new_b
        self._replace_right("".join(new_b))
        self._refresh_diff()
