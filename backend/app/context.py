"""Per-request metadata shared by the audit service and the application log (ASVS V16.2.1)."""
from contextvars import ContextVar
from datetime import datetime, timezone

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; treat them as the UTC values they were stored as."""
    if value is None or value.tzinfo is not None: return value
    return value.replace(tzinfo=timezone.utc)
