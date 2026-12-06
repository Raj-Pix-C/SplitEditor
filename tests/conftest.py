import os
import sys
from pathlib import Path

# Qt must never need a display in tests / CI (see AGENT.md §2).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Allow `pytest` from a fresh checkout without `pip install -e .`
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# One sample that exercises every script the app must get right (AGENT.md §5):
# Bengali conjunct + vowel signs, Arabic with harakat, mixed RTL/LTR, ZWJ/ZWNJ, emoji.
SAMPLE = "কিক্ষ বা\nمَرْحَبًا بالعالم\nHello 😀 world\nra‍ma ka‌r\n"
