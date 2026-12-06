from split_editor.core import diff
from split_editor.core.diff import compute_diff, restore_line


def test_identical_has_no_changes():
    ops, left, right = compute_diff(["a\n", "b\n"], ["a\n", "b\n"])
    assert left == [] and right == []
    assert all(tag == "equal" for tag, *_ in ops)


def test_insert():
    _ops, left, right = compute_diff(["a\n"], ["a\n", "b\n"])
    assert left == []
    assert right == [(2, 4)]


def test_delete():
    _ops, left, right = compute_diff(["a\n", "b\n"], ["a\n"])
    assert left == [(2, 4)]
    assert right == []


def test_replace_refines_to_characters():
    ops, left, right = compute_diff(["hello\n"], ["hallo\n"])
    assert [t for t, *_ in ops] == ["replace"]
    assert left == [(1, 2)] and right == [(1, 2)]


def test_replace_never_cuts_inside_a_bengali_letter():
    # কি -> কা : the highlight must cover the whole 2-code-point letter, not half of it.
    _ops, left, right = compute_diff(["কি\n"], ["কা\n"])
    assert left == [(0, 2)] and right == [(0, 2)]


def test_huge_replaced_block_is_highlighted_whole(monkeypatch):
    monkeypatch.setattr(diff, "MAX_CHAR_DIFF", 3)
    _ops, left, right = compute_diff(["abcdef\n"], ["abcxyz\n"])
    assert left == [(0, 7)] and right == [(0, 7)]


A = ["a\n", "b\n", "c\n"]


def test_restore_deleted_line():
    assert restore_line(A, ["a\n", "c\n"], 1) == A


def test_restore_modified_line():
    assert restore_line(A, ["a\n", "X\n", "c\n"], 1) == A


def test_restore_unchanged_line_returns_none():
    assert restore_line(A, ["a\n", "X\n", "c\n"], 0) is None


def test_restore_last_line_of_a_block_that_grew_drops_the_extra_lines():
    assert restore_line(["a\n", "b\n"], ["a\n", "X\n", "Y\n"], 1) == ["a\n", "b\n"]


def test_restore_does_not_mutate_its_input():
    b = ["a\n", "X\n", "c\n"]
    restore_line(A, b, 1)
    assert b == ["a\n", "X\n", "c\n"]
