import re

import pytest

from split_editor.core.search import _word_class, apply_replace, build_pattern, cluster_safe, scan


def test_build_pattern_rejects_empty():
    with pytest.raises(ValueError):
        build_pattern("")


def test_plain_tokens_are_escaped_and_case_insensitive_by_default():
    assert scan("a.b AxB", build_pattern("a.b"))[0] == [(0, 3)]
    assert scan("Hello hello", build_pattern("hello"))[0] == [(0, 5), (6, 11)]
    assert scan("Hello hello", build_pattern("hello", match_case=True))[0] == [(6, 11)]


def test_cluster_safe_skips_matches_that_cut_a_letter():
    text = "কি ক্ষ ক"
    matches, skipped = scan(text, build_pattern("ক"), safe=True)
    assert matches == [(7, 8)]       # only the standalone ক
    assert skipped == 2              # the ক in কি and in ক্ষ
    matches, skipped = scan(text, build_pattern("ক"), safe=False)
    assert len(matches) == 3 and skipped == 0


def test_cluster_safe_direct():
    assert not cluster_safe("কি", 0, 1)
    assert cluster_safe("কি", 0, 2)


def test_whole_word_understands_bengali_marks():
    text = "বা বাবা"
    matches, _ = scan(text, build_pattern("বা", whole_word=True))
    assert matches == [(0, 2)]       # not the বা inside বাবা


def test_word_class_includes_combining_marks():
    w = _word_class()
    assert re.fullmatch(w, "া")  # Bengali vowel sign AA
    assert re.fullmatch(w, "َ")  # Arabic fatha
    assert re.fullmatch(w, "‍")  # ZWJ
    assert re.fullmatch(w, "a")
    assert not re.fullmatch(w, " ")


def test_scan_offsets_are_code_points_not_utf16_units():
    assert scan("😀a", build_pattern("a"))[0] == [(1, 2)]


def test_regex_group_references_and_multiline():
    pat = build_pattern(r"(\w)-(\w)", use_regex=True)
    assert apply_replace("a-b c-d", pat, r"\2-\1", use_regex=True) == ("b-a d-c", 2, 0)
    assert len(scan("a\na", build_pattern("^a", use_regex=True))[0]) == 2


def test_zero_width_matches_are_ignored():
    pat = build_pattern("x*", use_regex=True)
    assert scan("abc", pat)[0] == []
    assert apply_replace("abc", pat, "Y", use_regex=True) == ("abc", 0, 0)


def test_empty_replacement_deletes():
    assert apply_replace("a--b", build_pattern("-"), "") == ("ab", 2, 0)


def test_apply_replace_reports_skipped_clusters():
    new, done, skipped = apply_replace("কি ক", build_pattern("ক"), "X")
    assert (new, done, skipped) == ("কি X", 1, 1)
    new, done, skipped = apply_replace("কি ক", build_pattern("ক"), "X", safe=False)
    assert done == 2 and skipped == 0
