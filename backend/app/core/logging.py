import json
import logging
import re
from contextvars import ContextVar
from datetime import UTC, datetime

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")

_BEARER_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_KEY_RE = re.compile(r"\b(sk-[A-Za-z0-9\-_]{8,}|AIza[0-9A-Za-z\-_]{16,})\b")
_SECRET_KV_RE = re.compile(
    r"((?:password|secret|api_key|token)\s*[:=]\s*['\"]?)([^'\"\s,}]+)",
    re.IGNORECASE,
)


def redact_sensitive(text: str) -> str:
    """Redact bearer tokens, API keys, and password/secret values from log text."""
    text = _BEARER_RE.sub(r"\1[REDACTED]", text)
    text = _KEY_RE.sub("[REDACTED_KEY]", text)
    text = _SECRET_KV_RE.sub(r"\1[REDACTED]", text)
    return text


class JsonLogFormatter(logging.Formatter):
    """Structured JSON formatter with correlation ID and secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "correlation_id": correlation_id_var.get(),
            "message": redact_sensitive(record.getMessage()),
        }
        return json.dumps(payload)


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root/app loggers with structured JSON output."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    twiggy_logger = logging.getLogger("twiggy")
    twiggy_logger.handlers.clear()
    twiggy_logger.addHandler(handler)
    twiggy_logger.setLevel(level)
    twiggy_logger.propagate = False
