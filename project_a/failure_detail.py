"""Credential-safe durable details for capture failures."""
from __future__ import annotations

import re
from typing import Any

from contracts import canonical_json


_SECRET = re.compile(
    r"(?is)(?:bearer\s+|(?:authorization|token|secret|password|api[_-]?key)\s*[:=]\s*)(?:bearer\s+)?\S+"
)
_DATA_IMAGE = re.compile(r"(?is)data:image/[^\s]+")
_URL_SECRET = re.compile(r"(?is)(https?://[^\s/?#]+)(?:\?[^\s#]*|#[^\s]*)")


def _safe_text(value: Any, limit: int = 400) -> str:
    text = str(value)[:limit]
    text = _DATA_IMAGE.sub("[REDACTED_IMAGE_DATA]", text)
    text = _SECRET.sub("[REDACTED]", text)
    text = _URL_SECRET.sub(r"\1[REDACTED_QUERY]", text)
    return text


def safe_failure_detail(*, code: str, message: Any, error_type: str | None = None) -> dict[str, str]:
    """Return an allowlisted, bounded, secret-safe failure record."""
    return {
        "error_code": _safe_text(code, 120),
        "error_message": _safe_text(message),
        "error_type": _safe_text(error_type or "CaptureFailure", 120),
    }


def safe_failure_json(*, code: str, message: Any, error_type: str | None = None) -> str:
    return canonical_json(safe_failure_detail(code=code, message=message, error_type=error_type))
