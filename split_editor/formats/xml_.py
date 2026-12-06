"""XML validator."""

import re
import xml.etree.ElementTree as ET

from .errors import ValidationError


def _validate_xml(text):
    try:
        ET.fromstring(text)
    except ET.ParseError as exc:
        line, col = getattr(exc, "position", (None, 0))
        msg = re.sub(r":? line \d+, column \d+$", "", str(exc))
        raise ValidationError(msg, line, col + 1) from exc
    return "valid XML"
