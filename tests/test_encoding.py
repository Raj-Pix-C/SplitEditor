import codecs

from split_editor.core.encoding import ENCODINGS, detect_encoding


def test_boms():
    assert detect_encoding(codecs.BOM_UTF8 + b"hi") == "utf-8-sig"
    assert detect_encoding(codecs.BOM_UTF16_LE + "hi".encode("utf-16-le")) == "utf-16"
    assert detect_encoding(codecs.BOM_UTF16_BE + "hi".encode("utf-16-be")) == "utf-16"
    assert detect_encoding(codecs.BOM_UTF32_LE + "hi".encode("utf-32-le")) == "utf-32"
    assert detect_encoding(codecs.BOM_UTF32_BE + "hi".encode("utf-32-be")) == "utf-32"


def test_plain_utf8_and_empty():
    assert detect_encoding("কি مرحبا 😀".encode("utf-8")) == "utf-8"
    assert detect_encoding(b"") == "utf-8"


def test_invalid_utf8_falls_back_to_latin1():
    assert detect_encoding(b"caf\xe9") == "latin-1"


def test_offered_encodings_are_valid_codecs():
    for enc in ENCODINGS:
        codecs.lookup(enc)
