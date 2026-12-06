"""Line + character diff and per-line restore (extension point #2). No Qt."""

from difflib import SequenceMatcher

from .text import _clusters


def _offsets(lines):
    out, pos = [], 0
    for ln in lines:
        out.append(pos)
        pos += len(ln)
    out.append(pos)
    return out


MAX_CHAR_DIFF = 20000  # blocks larger than this are highlighted whole


def compute_diff(a_lines, b_lines):
    """
    Diff two lists of lines (extension point #2: swap the algorithm here).
    Returns (line_opcodes, left_char_ranges, right_char_ranges).
    Char ranges are (start, end) offsets into "".join(a_lines) / "".join(b_lines).
    """
    ops = SequenceMatcher(None, a_lines, b_lines, autojunk=False).get_opcodes()
    a_off, b_off = _offsets(a_lines), _offsets(b_lines)
    left, right = [], []

    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            continue
        a0, a1 = a_off[i1], a_off[i2]
        b0, b1 = b_off[j1], b_off[j2]

        if tag == "delete":
            left.append((a0, a1))
        elif tag == "insert":
            right.append((b0, b1))
        else:  # replace -> refine at character level
            a_blk = "".join(a_lines[i1:i2])
            b_blk = "".join(b_lines[j1:j2])
            if len(a_blk) > MAX_CHAR_DIFF or len(b_blk) > MAX_CHAR_DIFF:
                left.append((a0, a1))
                right.append((b0, b1))
                continue
            a_cl, b_cl = _clusters(a_blk), _clusters(b_blk)
            ao, bo = _offsets(a_cl), _offsets(b_cl)
            for t, x1, x2, y1, y2 in SequenceMatcher(None, a_cl, b_cl, autojunk=False).get_opcodes():
                if t == "equal":
                    continue
                if x2 > x1:
                    left.append((a0 + ao[x1], a0 + ao[x2]))
                if y2 > y1:
                    right.append((b0 + bo[y1], b0 + bo[y2]))
    return ops, left, right


def restore_line(a, b, L):
    """
    Restore original line a[L] inside edited lines b.
    Returns the new list of edited lines, or None if line L is not changed.
      - deleted line  -> re-inserted where it was removed
      - modified line -> replaced by the original text
      - if L is the last original line of a modified block, any extra lines the
        edit added to that block are dropped (they replaced the original lines).
    """
    ops = SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal" or not (i1 <= L < i2):
            continue
        b = list(b)
        if tag == "delete":
            b.insert(j1, a[L])
        else:  # replace
            k = L - i1
            if k < j2 - j1:
                b[j1 + k] = a[L]
            else:
                b.insert(j2, a[L])
            if L == i2 - 1:
                extra = (j2 - j1) - (i2 - i1)
                if extra > 0:
                    start = j1 + (i2 - i1)
                    del b[start:start + extra]
        return b
    return None
