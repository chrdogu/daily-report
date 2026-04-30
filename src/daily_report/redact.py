from __future__ import annotations

import re
from typing import Final

_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("aws_secret_key", re.compile(r"\b[A-Za-z0-9/+=]{40}\b")),
    ("atlassian_token", re.compile(r"\bATATT[A-Za-z0-9_\-=]{20,}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("bearer", re.compile(r"(?i)Bearer\s+([A-Za-z0-9._\-]{8,})")),
    ("kv_password", re.compile(r"(?i)(--?password|passwd|pwd)[=\s]+(\S+)")),
    ("kv_api_key", re.compile(r"(?i)(--?api[_\-]?key|apikey|secret)[=\s]+(\S+)")),
)


def redact(text: str) -> str:
    """알려진 시크릿 패턴을 [REDACTED:type]으로 치환."""
    out = text
    for label, pattern in _PATTERNS:
        if label in {"bearer"}:
            out = pattern.sub(f"Bearer [REDACTED:{label}]", out)
        elif label in {"kv_password", "kv_api_key"}:
            out = pattern.sub(rf"\1=[REDACTED:{label}]", out)
        else:
            out = pattern.sub(f"[REDACTED:{label}]", out)
    return out
