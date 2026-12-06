import pytest

from split_editor.formats.registry import FORMATS, QT_FILTER, ValidationError


def validate(ext, text):
    return FORMATS[ext][1](text)


def test_registry_shape():
    assert list(FORMATS) == [".txt", ".csv", ".json", ".xml"]
    assert [name for name, _ in FORMATS.values()] == ["Text", "CSV", "JSON", "XML"]
    assert QT_FILTER == "Supported files (*.txt *.csv *.json *.xml);;All files (*)"


def test_validation_error_where():
    assert ValidationError("boom").where() == "boom"
    assert ValidationError("boom", 3, 8).where() == "line 3, column 8: boom"


def test_text():
    assert validate(".txt", "a\nb\n") == "2 lines"
    assert validate(".txt", "") == "0 lines"


def test_csv():
    assert validate(".csv", "a,b\n1,2,3\n") == "2 rows, up to 3 columns"
    assert validate(".csv", "") == "0 rows, up to 0 columns"
    assert validate(".csv", "নাম,বয়স\nرقم,1\n") == "2 rows, up to 2 columns"


def test_json_valid_and_bengali():
    assert validate(".json", '{"নাম": "ক্ষমা", "n": [1, 2]}') == "valid JSON"


def test_json_error_position_is_one_based_and_multiline():
    with pytest.raises(ValidationError) as exc:
        validate(".json", '{\n  "a": 1,\n  "b": }')
    assert (exc.value.line, exc.value.col) == (3, 8)


def test_xml_valid_and_bengali():
    assert validate(".xml", "<a>ক্ষ مَرْحَبًا</a>") == "valid XML"


def test_xml_error_position_is_one_based_and_multiline():
    with pytest.raises(ValidationError) as exc:
        validate(".xml", "<a>\n<b></a>")
    assert (exc.value.line, exc.value.col) == (2, 6)
    assert "line" not in exc.value.msg  # the parser's own "line N, column M" suffix is stripped


@pytest.mark.parametrize("ext", list(FORMATS))
def test_validators_tolerate_empty_text(ext):
    try:
        validate(ext, "")
    except ValidationError:
        pass  # a clean ValidationError is fine; any other exception is a bug
