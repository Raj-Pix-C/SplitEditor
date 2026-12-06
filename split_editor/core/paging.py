"""Paging constants and re-chunking edited text for a new page size. No Qt."""

from difflib import SequenceMatcher

PAGE_SIZES = ["25", "50", "100", "250", "500", "1000", "All"]
DEFAULT_PAGE_SIZE = 100


def _map_boundary(ops, p, n_b):
    """Map a boundary index p in list A to the matching boundary in list B."""
    for _tag, i1, _i2, j1, _j2 in ops:
        if i1 == p:
            return j1
    for _tag, i1, i2, j1, j2 in ops:
        if i1 < p < i2:
            return j1 + min(p - i1, j2 - j1)
    return n_b


def rechunk(orig_lines, edited_chunks, old_size, new_size):
    """
    Re-split the edited text for a new page size, keeping page boundaries
    anchored to original line numbers. Only chunks that contain a new boundary
    are diffed (cheap).
    """
    n = len(orig_lines)
    flat = [ln for c in edited_chunks for ln in c]
    total = len(flat)

    starts, pos = [], 0
    for c in edited_chunks:
        starts.append(pos)
        pos += len(c)

    ops_cache = {}

    def edited_boundary(p):
        if p <= 0:
            return 0
        if p >= n:
            return total
        k, q = divmod(p, old_size)
        if q == 0:
            return starts[k]
        if k not in ops_cache:
            a = orig_lines[k * old_size:(k + 1) * old_size]
            ops_cache[k] = SequenceMatcher(None, a, edited_chunks[k], autojunk=False).get_opcodes()
        return starts[k] + _map_boundary(ops_cache[k], q, len(edited_chunks[k]))

    bounds = [0]
    for p in range(new_size, n, new_size):
        bounds.append(max(bounds[-1], edited_boundary(p)))
    bounds.append(total)
    return [flat[bounds[i]:bounds[i + 1]] for i in range(len(bounds) - 1)]
