"""CSV validator."""

import csv
import io

from .errors import ValidationError


def _validate_csv(text):
    reader = csv.reader(io.StringIO(text))
    rows = cols = 0
    try:
        for row in reader:
            rows += 1
            cols = max(cols, len(row))
    except csv.Error as exc:
        raise ValidationError(str(exc), reader.line_num, 1) from exc
    return f"{rows} rows, up to {cols} columns"
