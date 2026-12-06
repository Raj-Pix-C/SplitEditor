"""Colours and font stacks. No inline hex values in widgets (see AGENT.md §9)."""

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
