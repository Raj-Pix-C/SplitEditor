from split_editor.core.text import ASTRAL_RE, _clusters, _joins, normalize_newlines, split_lines


def test_split_lines_empty_and_edges():
    assert split_lines("") == []
    assert split_lines("a\nb") == ["a\n", "b"]
    assert split_lines("a\n") == ["a\n"]
    assert split_lines("\n\n") == ["\n", "\n"]


def test_split_lines_splits_on_newline_only():
    # str.splitlines() would also split on U+2028 / U+0085 and break Qt block numbering.
    assert split_lines("a b\x85c\n") == ["a b\x85c\n"]


def test_split_lines_roundtrip():
    text = "x\n\nथ\ny"
    assert "".join(split_lines(text)) == text


def test_normalize_newlines():
    assert normalize_newlines("a\r\nb\r\n") == ("a\nb\n", "\r\n")
    assert normalize_newlines("a\nb") == ("a\nb", "\n")
    assert normalize_newlines("a\rb") == ("a\nb", "\n")
    assert normalize_newlines("") == ("", "\n")
    # mixed: dominant ending wins
    assert normalize_newlines("a\r\nb\nc\n")[1] == "\n"
    assert normalize_newlines("a\r\nb\r\nc\n")[1] == "\r\n"


def test_trailing_whitespace_is_preserved():
    # Invariant 12: two trailing spaces are meaningful (Markdown hard break, CSV fields).
    text, _ = normalize_newlines("line  \r\nnext\t\r\n")
    assert split_lines(text) == ["line  \n", "next\t\n"]


def test_clusters_keep_letters_whole():
    assert _clusters("ক্ষ") == ["ক্ষ"]          # conjunct
    assert _clusters("কি") == ["কি"]            # vowel sign
    assert _clusters("بَ") == ["بَ"]             # Arabic harakat
    assert _clusters("a‍b") == ["a‍b"]  # ZWJ
    assert _clusters("ab") == ["a", "b"]
    assert _clusters("") == []


def test_joins_is_the_single_definition():
    assert _joins("ক", "ি")
    assert _joins("ক", "্")
    assert not _joins("a", "b")


def test_astral_regex_matches_emoji_only():
    assert ASTRAL_RE.search("a😀b")
    assert not ASTRAL_RE.search("কি abc مرحبا")
