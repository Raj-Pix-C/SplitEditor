"""Find / replace / bulk-delete panel logic, mixed into SplitEditor.

The mixin keeps the original `self.` semantics: it relies on the host window for
loaded, page, edited_chunks, right, _timer, _sync_model, _refresh_diff, _range_selections,
_goto, _n_pages, _orig_chunk, _replace_right, _dirty, _bulk_history.
"""

import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ..core.search import apply_replace, build_pattern, scan
from ..core.text import ASTRAL_RE, split_lines
from .theme import FIND_COLOR


class FindReplaceMixin:
    def _build_find_panel(self, root):
        self.find_panel = QFrame()
        self.find_panel.setFrameShape(QFrame.StyledPanel)
        lay = QVBoxLayout(self.find_panel)
        lay.setContentsMargins(6, 4, 6, 4)

        def mk(text, slot, tip=""):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False: slot())
            if tip:
                b.setToolTip(tip)
            return b

        r1 = QHBoxLayout()
        r1.addWidget(QLabel("Find:"))
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("token to find / remove")
        r1.addWidget(self.find_edit, 2)
        r1.addWidget(QLabel("Replace with:"))
        self.repl_edit = QLineEdit()
        self.repl_edit.setPlaceholderText("(empty = delete)")
        r1.addWidget(self.repl_edit, 2)
        self.opt_case = QCheckBox("Match case")
        self.opt_word = QCheckBox("Whole word")
        self.opt_regex = QCheckBox("Regex")
        self.opt_safe = QCheckBox("Keep letters intact")
        self.opt_safe.setChecked(True)
        self.opt_safe.setToolTip(
            "Skip matches that would cut a Bengali/Arabic letter in half,\n"
            "e.g. removing 'ব' from 'বা', or 'ক' from 'কি' / 'ক্ষ'.\n"
            "Untick to remove such matches too (e.g. to strip ZWJ/ZWNJ).")
        for cb in (self.opt_case, self.opt_word, self.opt_regex, self.opt_safe):
            r1.addWidget(cb)
            cb.toggled.connect(self._on_find_changed)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Scope:"))
        self.scope_box = QComboBox()
        self.scope_box.addItems(["This page", "Group of pages", "Whole file"])
        r2.addWidget(self.scope_box)
        self.group_spin = QSpinBox()
        self.group_spin.setRange(2, 1_000_000)
        self.group_spin.setValue(10)
        self.group_spin.setPrefix("pages per group: ")
        self.group_spin.setToolTip("Pages are grouped 1–N, N+1–2N, … ; the scope is the group containing the current page.")
        r2.addWidget(self.group_spin)
        self.scope_label = QLabel("")
        r2.addWidget(self.scope_label)
        r2.addSpacing(12)
        r2.addWidget(mk("◀ Find", lambda: self._find_step(backward=True), "Previous match (Shift+F3)"))
        r2.addWidget(mk("Find ▶", self._find_step, "Next match (F3 / Enter)"))
        r2.addWidget(mk("Replace", self._replace_one, "Replace the selected match, then find the next"))
        r2.addWidget(mk("Replace All", self.replace_all, "Replace every match in the scope (empty 'Replace with' deletes)"))
        r2.addWidget(mk("Delete All", self.delete_all, "Delete every match in the scope (ignores 'Replace with')"))
        r2.addWidget(mk("Count", self.count_matches, "Count matches in the scope"))
        self.undo_bulk_btn = mk("Undo last bulk", self.undo_bulk, "Undo the last Replace All / Delete All")
        r2.addWidget(self.undo_bulk_btn)
        r2.addStretch(1)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        self.find_count = QLabel("")
        self.find_msg = QLabel("")
        r3.addWidget(self.find_count)
        r3.addWidget(self.find_msg, 1)
        lay.addLayout(r3)
        root.addWidget(self.find_panel)

        self.find_edit.textChanged.connect(self._on_find_changed)
        self.find_edit.returnPressed.connect(lambda: self._find_step())
        self.repl_edit.returnPressed.connect(self._replace_one)
        self.scope_box.currentIndexChanged.connect(self._update_scope_label)
        self.group_spin.valueChanged.connect(self._update_scope_label)
        self._update_bulk_ui()

    def toggle_find(self):
        if self.find_panel.isHidden():
            self.show_find()
        else:
            self.find_panel.hide()
            self._timer.start()

    def show_find(self):
        self.find_panel.show()
        self.find_edit.setFocus()
        self.find_edit.selectAll()
        self._timer.start()

    def _on_find_changed(self, *_):
        self.find_msg.setText("")
        self._timer.start()  # re-highlights matches on this page

    def _note(self, text, error=False):
        self.find_msg.setStyleSheet("color: #b00020;" if error else "color: #1b5e20;")
        self.find_msg.setText(text)

    def _update_bulk_ui(self):
        self.undo_bulk_btn.setEnabled(bool(self._bulk_history))

    def _scope_pages(self):
        i = self.scope_box.currentIndex()
        n = self._n_pages()
        if i == 0:
            return range(self.page, self.page + 1)
        if i == 1:
            size = self.group_spin.value()
            lo = (self.page // size) * size
            return range(lo, min(lo + size, n))
        return range(n)

    def _update_scope_label(self, *_):
        i = self.scope_box.currentIndex()
        self.group_spin.setEnabled(i == 1)
        if not self.loaded:
            self.scope_label.setText("")
            return
        pages = self._scope_pages()
        n = self._n_pages()
        if i == 0:
            text = f"page {self.page + 1}"
        elif i == 1:
            text = f"pages {pages.start + 1}–{pages.stop} of {n}"
        else:
            text = f"all {n} pages"
        self.scope_label.setText(f"({text})")

    def _pattern(self, quiet=False):
        find = self.find_edit.text()
        if not find:
            if not quiet:
                self._note("Type a token to find.", error=True)
            return None
        try:
            pat = build_pattern(find, self.opt_case.isChecked(), self.opt_word.isChecked(),
                                self.opt_regex.isChecked())
            if self.opt_regex.isChecked() and pat.search(""):
                raise re.error("pattern matches empty text")
        except re.error as exc:
            if not quiet:
                self._note(f"Invalid regex: {exc}", error=True)
            return None
        return pat

    def _check_repl(self, pat, repl):
        if not self.opt_regex.isChecked():
            return True
        try:
            pat.sub(repl, "")  # validates group references like \1
        except (re.error, IndexError) as exc:
            self._note(f"Bad replacement: {exc}", error=True)
            return False
        return True

    def _find_selections(self, text):
        """Yellow highlights for matches on the current page (+ live count)."""
        pat = None if self.find_panel.isHidden() else self._pattern(quiet=True)
        if pat is None:
            self.find_count.setText("")
            return []
        matches, skipped = scan(text, pat, self.opt_safe.isChecked())
        extra = f", {skipped} skipped inside letters" if skipped else ""
        self.find_count.setText(f"{len(matches)} match(es) on this page{extra}")
        return self._range_selections(self.right, text, matches[:2000], FIND_COLOR)

    def _run_pages(self, pages, work, label):
        """Call work(k) per page; progress + Cancel when there are many pages."""
        n = len(pages)
        dlg = None
        if n > 300:
            dlg = QProgressDialog(label, "Cancel", 0, n, self)
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumDuration(300)
        for i, k in enumerate(pages):
            if dlg is not None and i % 200 == 0:
                dlg.setValue(i)
                QApplication.processEvents()
                if dlg.wasCanceled():
                    return False
            work(k)
        if dlg is not None:
            dlg.setValue(n)
        return True

    # -- single match navigation / replace

    def _cp_to_pos(self, text, off):
        return off + sum(1 for _ in ASTRAL_RE.finditer(text, 0, off))

    def _pos_to_cp(self, text, pos16):
        k = 0
        for m in ASTRAL_RE.finditer(text):
            if m.start() + k + 2 <= pos16:
                k += 1
            else:
                break
        return pos16 - k

    def _select_range(self, s, e):
        text = self.right.toPlainText()
        cur = self.right.textCursor()
        cur.setPosition(self._cp_to_pos(text, s))
        cur.setPosition(self._cp_to_pos(text, e), QTextCursor.KeepAnchor)
        self.right.setTextCursor(cur)
        self.right.ensureCursorVisible()

    def _find_step(self, backward=False, keep_note=False):
        if not self.loaded:
            return False
        pat = self._pattern()
        if pat is None:
            return False
        if not keep_note:
            self._note("")
        safe = self.opt_safe.isChecked()
        self._sync_model()
        text = self.right.toPlainText()
        cur = self.right.textCursor()
        cp = self._pos_to_cp(text, cur.selectionStart() if backward else cur.selectionEnd())
        here, _ = scan(text, pat, safe)
        if backward:
            cand = [m for m in here if m[1] <= cp]
            hit = cand[-1] if cand else None
        else:
            cand = [m for m in here if m[0] >= cp]
            hit = cand[0] if cand else None
        if hit:
            self._select_range(*hit)
            return True

        pages = list(self._scope_pages())
        if backward:
            order = [k for k in reversed(pages) if k < self.page] + [k for k in reversed(pages) if k > self.page]
        else:
            order = [k for k in pages if k > self.page] + [k for k in pages if k < self.page]
        found = {}

        def work(k):
            if not found:
                ms, _ = scan("".join(self.edited_chunks[k]), pat, safe)
                if ms:
                    found["k"], found["m"] = k, (ms[-1] if backward else ms[0])

        # stop at the first page with a match; the progress dialog only matters on huge scopes
        for k in order:
            work(k)
            if found:
                break
        if found:
            self._goto(found["k"])
            self._select_range(*found["m"])
            return True
        if here:
            self._select_range(*(here[-1] if backward else here[0]))
            self._note("Wrapped around.")
            return True
        if keep_note:  # e.g. right after "Replaced 1 match."
            self.find_msg.setText(self.find_msg.text() + " No more matches in scope.")
        else:
            self._note("No matches in scope.", error=True)
        return False

    def _replace_one(self):
        if not self.loaded:
            return
        pat = self._pattern()
        if pat is None:
            return
        repl = self.repl_edit.text()
        if not self._check_repl(pat, repl):
            return
        cur = self.right.textCursor()
        if cur.hasSelection():
            m = pat.fullmatch(cur.selectedText().replace("\u2029", "\n"))
            if m:
                cur.insertText(m.expand(repl) if self.opt_regex.isChecked() else repl)
                self.right.setTextCursor(cur)
                self._note("Replaced 1 match.")
                self._find_step(keep_note=True)
                return
        self._find_step()

    # -- bulk operations

    def count_matches(self):
        if not self.loaded:
            return
        pat = self._pattern()
        if pat is None:
            return
        self._sync_model()
        safe = self.opt_safe.isChecked()
        tot = [0, 0, 0]  # matches, pages with matches, skipped

        def work(k):
            ms, sk = scan("".join(self.edited_chunks[k]), pat, safe)
            tot[0] += len(ms)
            tot[1] += 1 if ms else 0
            tot[2] += sk

        pages = self._scope_pages()
        if not self._run_pages(pages, work, "Counting matches…"):
            self._note("Cancelled.", error=True)
            return
        extra = f"; {tot[2]} skipped inside letters" if tot[2] else ""
        self._note(f"{tot[0]} match(es) in {tot[1]} of {len(pages)} page(s){extra}.")

    def replace_all(self):
        self._bulk_replace(self.repl_edit.text(), "Replaced")

    def delete_all(self):
        self._bulk_replace("", "Deleted")

    def _bulk_replace(self, repl, verb):
        if not self.loaded:
            return
        pat = self._pattern()
        if pat is None or not self._check_repl(pat, repl):
            return
        regex, safe = self.opt_regex.isChecked(), self.opt_safe.isChecked()
        self._sync_model()
        changes, stats = {}, [0, 0]  # page -> new chunk; [replaced, skipped]

        def work(k):
            new, n, sk = apply_replace("".join(self.edited_chunks[k]), pat, repl, regex, safe)
            stats[1] += sk
            if n:
                changes[k] = split_lines(new)
                stats[0] += n

        pages = self._scope_pages()
        if not self._run_pages(pages, work, f"{verb}…"):
            self._note("Cancelled — nothing was changed.", error=True)
            return
        hint = (f" ({stats[1]} skipped inside letters — untick 'Keep letters intact' to include them)"
                if stats[1] else "")
        if not changes:
            self._note("No matches to change." + hint, error=bool(stats[1]))
            return
        self._apply_bulk(changes)
        self._note(f"{verb} {stats[0]} match(es) in {len(changes)} page(s).{hint}")

    def _apply_bulk(self, changes):
        undo = {}
        for k, new in changes.items():
            undo[k] = (self.edited_chunks[k], new)
            self.edited_chunks[k] = new
            if new == self._orig_chunk(k):
                self._dirty.discard(k)
            else:
                self._dirty.add(k)
        self._bulk_history.append(undo)
        del self._bulk_history[:-5]  # keep the last 5 operations
        if self.page in changes:
            self._replace_right("".join(changes[self.page]))  # also one Ctrl+Z step
        self._refresh_diff()
        self._update_bulk_ui()

    def undo_bulk(self):
        if not self._bulk_history:
            return
        self._sync_model()
        op = self._bulk_history.pop()
        restored = skipped = 0
        for k, (old, new) in op.items():
            if self.edited_chunks[k] == new:  # untouched since the bulk op
                self.edited_chunks[k] = old
                if old == self._orig_chunk(k):
                    self._dirty.discard(k)
                else:
                    self._dirty.add(k)
                restored += 1
            else:
                skipped += 1
        if self.page in op and self.edited_chunks[self.page] == op[self.page][0]:
            self._replace_right("".join(self.edited_chunks[self.page]))
        self._refresh_diff()
        self._update_bulk_ui()
        extra = f" ({skipped} page(s) skipped: edited since)" if skipped else ""
        self._note(f"Undid last bulk operation on {restored} page(s).{extra}", error=bool(skipped))
