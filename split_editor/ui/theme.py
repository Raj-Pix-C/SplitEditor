"""Colours and font stacks. No inline hex values in widgets (see AGENT.md §9)."""

from PySide6.QtGui import QFontDatabase

# First installed family wins (all cover Bengali; Qt falls back per-character
# for anything missing, e.g. Arabic). Changeable from the toolbar.
FONT_CANDIDATES = [
    "Hind Siliguri", "Noto Sans Bengali", "Nirmala UI", "Kalpurush", "SolaimanLipi",
    "Lohit Bengali", "Kohinoor Bangla", "Segoe UI", "Noto Sans", "DejaVu Sans",
]
# Appended after the chosen font so Arabic etc. fall back to a sensible font
# instead of whatever Qt happens to find first (only installed ones are used).
FALLBACK_FONTS = ["Noto Sans Bengali", "Noto Naskh Arabic", "Noto Sans Arabic", "Amiri",
                  "Segoe UI", "Nirmala UI", "DejaVu Sans", "Arial"]

LEFT_CHAR_COLOR = "#ffb3b3"   # exact changed characters (original side)
LEFT_LINE_COLOR = "#ffe9e9"   # whole changed line (original side)
RIGHT_CHAR_COLOR = "#c8f0c8"  # added / changed characters (editable side)
FIND_COLOR = "#fff2a8"        # find matches on the current page
ERROR_LINE_COLOR = "#ffc9c9"  # line with a validation error (editable side)


# Welcome screen. Colours are set explicitly (text included) so it stays readable
# on a dark system theme.
WELCOME_BG_COLOR = "#fafafa"
WELCOME_BORDER_COLOR = "#c8c8c8"
WELCOME_TEXT_COLOR = "#222222"
MUTED_TEXT_COLOR = "#8a8a8a"


def font_families(primary=None):
    """Font stack shared by every text widget (AGENT.md §5).

    Input : `primary`, a family name, or None to use the first installed FONT_CANDIDATES entry.
    Output: [primary] followed by the installed FALLBACK_FONTS (so Arabic etc. fall back to a
            sensible font); [] when nothing suitable is installed (Qt then uses its default).
    Same rule as SplitEditor._apply_font. Needs a QGuiApplication to exist.
    """
    installed = set(QFontDatabase.families())
    primary = primary or next((f for f in FONT_CANDIDATES if f in installed), None)
    if not primary:
        return []
    return [primary] + [f for f in FALLBACK_FONTS if f in installed and f != primary]