import itertools

from split_editor.core.paging import DEFAULT_PAGE_SIZE, PAGE_SIZES, rechunk

ORIG = [f"l{i}\n" for i in range(10)]


def chunks(lines, size):
    return [lines[i:i + size] for i in range(0, len(lines), size)] or [[]]


def flat(cs):
    return [ln for c in cs for ln in c]


def test_constants():
    assert PAGE_SIZES[-1] == "All"
    assert str(DEFAULT_PAGE_SIZE) in PAGE_SIZES


def test_roundtrip_unedited_all_size_pairs():
    sizes = [1, 3, 4, 5, 10, 100]
    for old, new in itertools.permutations(sizes, 2):
        out = rechunk(ORIG, chunks(ORIG, old), old, new)
        assert flat(out) == ORIG, (old, new)


def test_roundtrip_with_edits_keeps_text_identical():
    edited = chunks(ORIG, 4)
    edited[0] = edited[0][:2] + ["new\n"] + edited[0][2:]  # added a line on page 1
    edited[1] = edited[1][1:]                              # removed a line on page 2
    before = flat(edited)
    for new in (1, 2, 3, 5, 7, 10):
        assert flat(rechunk(ORIG, edited, 4, new)) == before, new


def test_boundaries_stay_anchored_to_original_line_numbers():
    edited = chunks(ORIG, 4)
    edited[0] = edited[0][:2] + ["new\n"] + edited[0][2:]
    out = rechunk(ORIG, edited, 4, 5)
    # new page 1 must still end at original line l4, even though an extra line was added before it
    assert out[0] == ["l0\n", "l1\n", "new\n", "l2\n", "l3\n", "l4\n"]
    assert out[1][0] == "l5\n"


def test_size_larger_than_file_and_all():
    edited = chunks(ORIG, 4)
    assert rechunk(ORIG, edited, 4, 100) == [ORIG]
    assert rechunk(ORIG, edited, 4, len(ORIG)) == [ORIG]


def test_all_to_paged():
    out = rechunk(ORIG, [list(ORIG)], len(ORIG), 4)
    assert out == chunks(ORIG, 4)


def test_empty_file():
    assert rechunk([], [[]], 1, 100) == [[]]
