"""
Structured logging configuration with automatic secret redaction.

Ensures logs are consistent, readable, and never leak API keys or tokens.
"""

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any


_SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z\-_]{20,})"),
    re.compile(r"(gsk_[0-9A-Za-z]{20,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE),
    re.compile(r"((?:app_key|app_id|api_key|x-rapidapi-key)=[^&\s\"']+)", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    """Mask common API key and bearer token patterns in log messages."""
    redacted = text
    for pattern in _SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects for easy parsing."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }

        if hasattr(record, "extra_data") and isinstance(record.extra_data, dict):
            payload["context"] = record.extra_data

        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))

        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logging with the structured JSON formatter."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Replace existing handlers to avoid duplicate log lines under uvicorn
    root_logger.handlers.clear()
    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())
    root_logger.addHandler(handler)
