"""Validation error type shared by all validators."""


class ValidationError(Exception):
    """A format error; line/col are 1-based positions in the full edited text (if known)."""

    def __init__(self, msg, line=None, col=None):
        super().__init__(msg)
        self.msg, self.line, self.col = msg, line, col

    def where(self):
        if self.line is None:
            return self.msg
        return f"line {self.line}, column {self.col}: {self.msg}"
