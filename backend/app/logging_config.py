"""JSON application log on stdout with secret redaction (D5 2.6, SR-04, ASVS V16.2.5, V16.4.1)."""
import json
import logging
import re
import sys
from datetime import datetime, timezone
from .context import client_ip, request_id

REDACTIONS = [
    (re.compile(r"(?i)bearer\s+[a-z0-9._~+/=-]+"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)(password|passwd|token|secret|otp|cookie|authorization)([\"']?\s*[:=]\s*[\"']?)[^\s\"',&}]+"), r"\1\2[REDACTED]"),
    (re.compile(r"eyJ[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+"), "[REDACTED_JWT]"),
]


def redact(text: str) -> str:
    for pattern, replacement in REDACTIONS: text = pattern.sub(replacement, text)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
            "request_id": request_id.get(),
            "client_ip": client_ip.get(),
        }
        for key in ("method", "path", "status", "duration_ms", "user_id"):
            if hasattr(record, key): entry[key] = getattr(record, key)
        if record.exc_info: entry["exception"] = redact(self.formatException(record.exc_info))
        # json.dumps escapes control characters, so user input cannot forge new log lines.
        return json.dumps(entry, ensure_ascii=True)


def configure_logging():
    handler = logging.StreamHandler(sys.stdout); handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("oralcare"); logger.handlers = [handler]; logger.setLevel(logging.INFO); logger.propagate = False
    return logger
