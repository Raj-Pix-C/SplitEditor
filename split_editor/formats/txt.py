"""Plain-text format."""


def _validate_text(text):
    return f"{len(text.splitlines())} lines"
