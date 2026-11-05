"""In-memory login throttling (D5 2.1, SR-02).

Per-IP limit on the login route, and per-email failure tracking for emails that have no account,
so an unknown email is locked exactly like a real one and lockout does not reveal which accounts exist.
A single API process is assumed; several workers would need a shared store such as Redis.
"""
import threading
import time
from collections import deque
from ..config import get_settings

_lock = threading.Lock()
_ip_hits: dict[str, deque[float]] = {}
_unknown_failures: dict[str, tuple[int, float]] = {}


def ip_allowed(ip: str) -> bool:
    limit = get_settings().login_ip_limit_per_minute; now = time.monotonic()
    with _lock:
        hits = _ip_hits.setdefault(ip, deque())
        while hits and now - hits[0] > 60: hits.popleft()
        if len(hits) >= limit: return False
        hits.append(now); return True


def unknown_email_locked(email: str) -> bool:
    with _lock:
        count, locked_until = _unknown_failures.get(email.lower(), (0, 0.0))
        return locked_until > time.monotonic()


def register_unknown_failure(email: str) -> bool:
    """Record a failure for an email with no account; return True when it is now locked."""
    s = get_settings(); now = time.monotonic()
    with _lock:
        count, locked_until = _unknown_failures.get(email.lower(), (0, 0.0))
        if locked_until and locked_until <= now: count = 0
        count += 1
        if count >= s.lockout_threshold:
            _unknown_failures[email.lower()] = (0, now + s.lockout_minutes * 60); return True
        _unknown_failures[email.lower()] = (count, 0.0); return False


def reset():
    with _lock: _ip_hits.clear(); _unknown_failures.clear()
