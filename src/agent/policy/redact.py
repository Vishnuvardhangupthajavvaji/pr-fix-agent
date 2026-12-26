"""Remove common secrets from tool output."""

import re

_PRIVATE = re.compile(
    r"-----BEGIN [^-\r\n]*PRIVATE KEY-----.*?-----END [^-\r\n]*PRIVATE KEY-----",
    re.DOTALL,
)
_ASSIGN = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|secret|password|token)\b(\s*[=:]\s*)([\"']?)[^\s\"',;]+\3"
)
_TOKEN = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{16,}|github_pat_[A-Za-z0-9_]{16,}|sk-[A-Za-z0-9_-]{16,}|AKIA[A-Z0-9]{16})\b"
)


def redact(text: str) -> str:
    """Replace recognizable credentials in text; no errors are suppressed."""
    text = _PRIVATE.sub("[REDACTED PRIVATE KEY]", text)
    text = _ASSIGN.sub(r"\1\2[REDACTED]", text)
    return _TOKEN.sub("[REDACTED]", text)
