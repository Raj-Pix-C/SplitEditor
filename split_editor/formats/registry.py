"""Format registry (extension point #1: add a new file type here).

Each validator takes the full text and returns a short status string,
or raises ValidationError if the content is invalid for that format.
"""

from .csv_ import _validate_csv
from .errors import ValidationError  # noqa: F401  (re-exported)
from .json_ import _validate_json
from .txt import _validate_text
from .xml_ import _validate_xml

FORMATS = {
    ".txt": ("Text", _validate_text),
    ".csv": ("CSV", _validate_csv),
    ".json": ("JSON", _validate_json),
    ".xml": ("XML", _validate_xml),
}

QT_FILTER = "Supported files (" + " ".join(f"*{e}" for e in FORMATS) + ");;All files (*)"
