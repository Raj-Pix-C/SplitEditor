"""JSON validator."""

import json

from .errors import ValidationError


def _validate_json(text):
    try:
        json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValidationError(exc.msg, exc.lineno, exc.colno) from exc
    return "valid JSON"
