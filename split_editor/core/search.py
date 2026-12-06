"""Find / replace engine: pattern building, cluster-safe scanning and replacing. No Qt."""

import re
import unicodedata

from .text import _joins

_WORD_CLASS = None


def _word_class():
    """
    Regex class for "word" characters: letters, digits, underscore AND all combining
    marks. Python's own word class leaves out marks such as Bengali vowel signs
    (া ি ু) and Arabic harakat, which would break "whole word" matching.
    """
    global _WORD_CLASS
    if _WORD_CLASS is None:
        spans, start = [], None
        for cp in range(0x10000):
            is_mark = unicodedata.category(chr(cp)) in ("Mn", "Mc", "Me")
            if is_mark and start is None:
                start = cp
            elif not is_mark and start is not None:
                spans.append((start, cp - 1))
                start = None
        if start is not None:
            spans.append((start, 0xFFFF))
        marks = "".join(f"\\u{a:04x}-\\u{b:04x}" for a, b in spans)
        _WORD_CLASS = "[\\w" + marks + "\\u200c\\u200d]"
    return _WORD_CLASS


def build_pattern(find, match_case=False, whole_word=False, use_regex=False):
    """Compile the user's token. Plain tokens are escaped; regex is used as typed."""
    if not find:
        raise ValueError("nothing to find")
    pat = find if use_regex else re.escape(find)
    if whole_word:
        w = _word_class()
        pat = f"(?<!{w})(?:{pat})(?!{w})"
    flags = (0 if match_case else re.IGNORECASE) | (re.MULTILINE if use_regex else 0)
    return re.compile(pat, flags)


def cluster_safe(text, s, e):
    """True if text[s:e] starts and ends on letter boundaries (cuts no Bengali/Arabic cluster)."""
    if s > 0 and _joins(text[s - 1], text[s]):
        return False
    if e < len(text) and _joins(text[e - 1], text[e]):
        return False
    return True


def scan(text, pat, safe=True):
    """-> ([(start, end), ...], skipped). `skipped` counts matches that would cut a letter."""
    out, skipped = [], 0
    for m in pat.finditer(text):
        s, e = m.span()
        if e == s:
            continue
        if safe and not cluster_safe(text, s, e):
            skipped += 1
            continue
        out.append((s, e))
    return out, skipped


def apply_replace(text, pat, repl, use_regex=False, safe=True):
    """Replace every (safe) match. Empty `repl` deletes. -> (new_text, replaced, skipped)"""
    done = skipped = 0

    def fn(m):
        nonlocal done, skipped
        if m.end() == m.start():
            return ""
        if safe and not cluster_safe(text, m.start(), m.end()):
            skipped += 1
            return m.group(0)
        done += 1
        return m.expand(repl) if use_regex else repl

    return pat.sub(fn, text), done, skipped
