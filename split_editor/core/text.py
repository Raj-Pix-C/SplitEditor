"""Text model helpers: line splitting, letter clusters, newline normalisation. No Qt."""

import re
import unicodedata

ASTRAL_RE = re.compile("[\U00010000-\U0010ffff]")  # Qt positions count UTF-16 units


def split_lines(text):
    """Split on '\\n' only (keeps line endings), so it matches the editor's line numbering."""
    if not text:
        return []
    parts = text.split("\n")
    lines = [p + "\n" for p in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def _joins(prev, ch):
    """Does `ch` continue the letter (grapheme cluster) that ends with `prev`?"""
    return (
        unicodedata.category(ch) in ("Mn", "Mc", "Me")
        or ch in "\u200c\u200d"
        or prev == "\u200d"
        or unicodedata.combining(prev) == 9  # virama: joins the next consonant
    )


def _clusters(text):
    """
    Split text into user-perceived characters (simplified grapheme clusters), so
    highlights never cut inside a letter: Bengali conjuncts (ক্ষ), vowel signs
    (কি), anusvara/chandrabindu, Arabic harakat, ZWJ/ZWNJ sequences, etc.
    """
    out = []
    for ch in text:
        if out and _joins(out[-1][-1], ch):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def normalize_newlines(text):
    """Edit with '\\n' internally; remember the file's dominant line ending for saving."""
    crlf = text.count("\r\n")
    nl = "\r\n" if crlf and crlf >= text.count("\n") - crlf else "\n"
    return text.replace("\r\n", "\n").replace("\r", "\n"), nl
