"""Errors for the ST runtime."""


class ParseError(Exception):
    """Raised for any ST syntax/semantic violation, with a line number."""
