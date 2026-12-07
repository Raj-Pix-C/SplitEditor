"""Welcome screen (AGENT.md §7), headless. Never waits the real 5 seconds."""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from split_editor.formats.registry import FORMATS  # noqa: E402
from split_editor.ui import welcome  # noqa: E402
from split_editor.ui.welcome import (  # noqa: E402
    COMING_SOON,
    WELCOME_MS,
    WelcomeScreen,
    available_formats,
    format_lines,
)

from .conftest import SAMPLE  # noqa: E402


@pytest.fixture
def screen(qapp):
    w = WelcomeScreen()
    emitted = []
    w.finished.connect(lambda: emitted.append(1))
    w.emitted = emitted
    yield w
    w.close()


# ---- the format list comes from the registry (pure functions) -----------------

def test_available_formats_follow_the_registry_in_order():
    assert available_formats() == [("Text", ".txt"), ("CSV", ".csv"), ("JSON", ".json"), ("XML", ".xml")]


def test_available_formats_one_line_per_name_first_extension_wins():
    registry = {".md": ("Markdown", None), ".markdown": ("Markdown", None), ".txt": ("Text", None)}
    assert available_formats(registry) == [("Markdown", ".md"), ("Text", ".txt")]
    assert available_formats({}) == []


def test_format_lines_list_every_registry_format_plus_markdown_coming_soon():
    lines = format_lines()
    assert lines[:4] == ["Text (.txt)", "CSV (.csv)", "JSON (.json)", "XML (.xml)"]
    assert lines[4] == "Markdown (.md) — coming in the next update"
    assert len(lines) == 5


def test_a_new_registry_entry_appears_with_no_welcome_change():
    registry = {**FORMATS, ".toml": ("TOML", None)}
    assert "TOML (.toml)" in format_lines(registry)


def test_coming_soon_line_disappears_once_the_format_is_registered():
    registry = {**FORMATS, ".md": ("Markdown", None), ".markdown": ("Markdown", None)}
    lines = format_lines(registry)
    assert "Markdown (.md)" in lines                      # listed plainly, first extension only
    assert not any("coming" in ln for ln in lines)
    assert not any(".markdown" in ln for ln in lines)


def test_coming_soon_constant():
    assert COMING_SOON == [("Markdown", ".md")]


# ---- the widget ------------------------------------------------------------

def test_script_text(screen):
    text = screen.text()
    for expected in (
        "Welcome to Split File Editor",
        "Edit a file side by side and see every change.",
        "You can open:",
        "Thank you for using Split File Editor!",
        "Click or press any key to start",
    ):
        assert expected in text
    for name, ext in available_formats():
        assert f"{name} ({ext})" in text
    assert "coming in the next update" in text


def test_window_flags_and_hard_maximum(screen):
    flags = screen.windowFlags()
    assert flags & Qt.WindowType.SplashScreen
    assert flags & Qt.WindowType.FramelessWindowHint
    assert flags & Qt.WindowType.WindowStaysOnTopHint
    assert 0 < screen._timer.interval() <= 5000
    assert WELCOME_MS <= 5000
    assert screen._timer.timerType() == Qt.TimerType.PreciseTimer  # coarse timers drift up to ~5%


def test_timer_starts_on_first_show_not_before(screen):
    assert not screen._timer.isActive()
    screen.show()
    assert screen._timer.isActive()


def test_timeout_finishes_once(screen):
    screen.show()
    screen._timer.timeout.emit()
    assert screen.emitted == [1]
    assert not screen.isVisible()
    assert not screen._timer.isActive()


def test_click_ends_early_and_stops_the_timer(screen):
    screen.show()
    QTest.mouseClick(screen, Qt.MouseButton.LeftButton)
    assert screen.emitted == [1]
    assert not screen._timer.isActive()


@pytest.mark.parametrize("key", [Qt.Key.Key_A, Qt.Key.Key_Escape, Qt.Key.Key_Space, Qt.Key.Key_Return])
def test_any_key_ends_early(screen, key):
    screen.show()
    QTest.keyClick(screen, key)
    assert screen.emitted == [1]


def test_timer_and_click_race_still_emits_once(screen):
    screen.show()
    screen._timer.timeout.emit()
    QTest.mouseClick(screen, Qt.MouseButton.LeftButton)
    QTest.keyClick(screen, Qt.Key.Key_A)
    screen.close()
    screen._timer.timeout.emit()
    assert screen.emitted == [1]


def test_close_event_is_idempotent(screen):
    # Qt does not re-send close events to a hidden window, so call the handler directly
    # to prove the guard itself (not Qt) is what keeps `finished` to a single emission.
    from PySide6.QtGui import QCloseEvent

    screen.show()
    screen.closeEvent(QCloseEvent())
    screen.closeEvent(QCloseEvent())
    screen.closeEvent(QCloseEvent())
    assert screen.emitted == [1]


def test_closing_via_window_manager_counts_as_finished(screen):
    screen.show()
    screen.close()
    assert screen.emitted == [1]


def test_finishes_by_itself_with_a_short_timer(qapp, monkeypatch):
    monkeypatch.setattr(welcome, "WELCOME_MS", 40)
    w = WelcomeScreen()
    emitted = []
    w.finished.connect(lambda: emitted.append(1))
    w.show()
    QTest.qWait(250)
    assert emitted == [1] and not w.isVisible()


def test_it_is_centred_on_the_screen(screen):
    screen.show()
    avail = screen.screen().availableGeometry()
    assert abs(screen.geometry().center().x() - avail.center().x()) <= 2
    assert abs(screen.geometry().center().y() - avail.center().y()) <= 2


# ---- app wiring: welcome first, then the main window exactly once ---------------

def test_launch_opens_main_window_once_after_welcome(qapp, tmp_path):
    from split_editor.app import launch

    f = tmp_path / "a.txt"
    f.write_text(SAMPLE, encoding="utf-8")
    w, windows = launch(str(f))
    try:
        assert w.isVisible() and windows == []          # nothing loaded while the splash is up
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton)  # a second click must not open a second window
        QTest.keyClick(w, Qt.Key.Key_A)
        assert len(windows) == 1 and windows[0].isVisible()
        assert not windows[0].loaded                    # file is loaded on the next event-loop turn
        QTest.qWait(50)
        assert windows[0].loaded and windows[0].left.toPlainText() == SAMPLE
    finally:
        for win in windows:
            win.close()


def test_launch_without_a_file_opens_an_empty_editor(qapp):
    from split_editor.app import launch

    w, windows = launch()
    try:
        w.close()
        QTest.qWait(30)
        assert len(windows) == 1 and not windows[0].loaded
    finally:
        for win in windows:
            win.close()