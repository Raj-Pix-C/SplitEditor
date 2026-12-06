"""UI smoke tests, headless (QT_QPA_PLATFORM=offscreen is set in conftest.py)."""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from split_editor.ui.main_window import SplitEditor  # noqa: E402

from .conftest import SAMPLE  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(qapp):
    w = SplitEditor()
    yield w
    w._timer.stop()
    w.close()


def write(tmp_path, name, text, newline="\n"):
    p = tmp_path / name
    p.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return str(p)


def numbered(n):
    return "".join(f"line {i}\n" for i in range(n))


def test_import_package_entry_points():
    from split_editor import __main__  # noqa: F401
    from split_editor.app import main  # noqa: F401


def test_load_unicode_sample_roundtrips(win, tmp_path):
    win.load_path(write(tmp_path, "s.txt", SAMPLE))
    assert win.loaded and win.encoding == "utf-8"
    assert win.left.toPlainText() == SAMPLE
    assert win.right.toPlainText() == SAMPLE
    assert win._full_edited_text() == SAMPLE
    assert win._dirty == set()


def test_edit_marks_page_dirty_and_highlights_after_an_emoji(win, tmp_path):
    win.load_path(write(tmp_path, "s.txt", SAMPLE))
    # "world" -> "WORLD" sits after an astral emoji: exercises the UTF-16 <-> code point conversion
    win.right.setPlainText(SAMPLE.replace("world", "WORLD"))
    win._sync_model()
    win._refresh_diff()
    assert win._dirty == {0}
    selected = [s.cursor.selectedText() for s in win.right.extraSelections()]
    assert "WORLD" in selected
    assert 2 in win._left_changed  # third line is changed on the left


def test_crlf_is_preserved_on_the_model_boundary(win, tmp_path):
    win.load_path(write(tmp_path, "w.txt", "a\nb\n", newline="\r\n"))
    assert win.newline == "\r\n"
    assert "\r" not in win._full_edited_text()  # invariant 3


def test_paging_and_rechunk_keep_edits(win, tmp_path):
    win.load_path(write(tmp_path, "n.txt", numbered(250)))
    assert win._n_pages() == 3
    win._goto(1)
    assert win.page == 1 and win.left.toPlainText().startswith("line 100\n")
    win.right.setPlainText("EDIT\n" + win.right.toPlainText())
    win._sync_model()
    before = win._full_edited_text()
    for size in ("50", "All", "100"):
        win.size_box.setCurrentText(size)
        win._on_size_change()
        assert win._full_edited_text() == before
    assert win._dirty == {1}


def test_click_to_undo_a_single_line(win, tmp_path):
    original = numbered(5)
    win.load_path(write(tmp_path, "u.txt", original))
    win.right.setPlainText(original.replace("line 2", "CHANGED"))
    win._sync_model()
    win._refresh_diff()
    assert 2 in win._left_changed
    win._undo_line(2)
    assert win._full_edited_text() == original
    assert win._dirty == set()


def test_bulk_replace_and_undo(win, tmp_path):
    original = numbered(250)
    win.load_path(write(tmp_path, "b.txt", original))
    win.find_edit.setText("line")
    win.repl_edit.setText("row")
    win.scope_box.setCurrentIndex(2)  # whole file
    win.replace_all()
    assert win._full_edited_text() == original.replace("line", "row")
    assert win._dirty == {0, 1, 2}
    win.undo_bulk()
    assert win._full_edited_text() == original
    assert win._dirty == set()


def test_validation_status_and_error_navigation(win, tmp_path):
    win.load_path(write(tmp_path, "d.json", '{\n  "a": 1\n}\n'))
    assert "valid JSON" in win.status.text()
    win.right.setPlainText('{\n  "a": 1,\n  "b": }\n')
    win._sync_model()
    name, info, err = win._run_validation()
    assert name == "JSON" and info is None and (err.line, err.col) == (3, 8)
    win._goto_error(err)
    assert win._error_line == (0, 3)
    assert "INVALID" in win.status.text() or "line 3, column 8" in win.status.text()


def test_unknown_extension_falls_back_to_text(win, tmp_path):
    win.load_path(write(tmp_path, "notes.log", "a\nb\n"))
    assert win._format_info()[0] == "Text"
