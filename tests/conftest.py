import os
import sys
from pathlib import Path
import pytest  # noqa: E402


# Qt must never need a display in tests / CI (see AGENT.md §2).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Allow `pytest` from a fresh checkout without `pip install -e .`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(scope="session")
def qapp():
    """The one QApplication for all UI tests (skips them when PySide6 is missing)."""
    QApplication = pytest.importorskip("PySide6.QtWidgets").QApplication
    return QApplication.instance() or QApplication([])

# One sample that exercises every script the app must get right (AGENT.md §5):
# Bengali conjunct + vowel signs, Arabic with harakat, mixed RTL/LTR, ZWJ/ZWNJ, emoji.
SAMPLE = "কিক্ষ বা\nمَرْحَبًا بالعالم\nHello 😀 world\nra‍ma ka‌r\n"
