"""Canonical per-message time. No session-time backfill or caller-supplied dates."""
from datetime import datetime, timezone


def message_created_now() -> str:
    """Server's actual history-admission instant, not a client/device clock."""
    return datetime.now(timezone.utc).isoformat()


def public_message_created_at(value) -> str | None:
    """Serialize an existing aware instant in UTC, never estimate absent data.

    Older real automation notices may carry an explicit non-UTC offset. Their
    instant is unchanged; malformed/naive legacy values remain unknown.
    This projection does not rewrite any historical records.
    """
    if not isinstance(value, str) or not value or len(value) > 64:
        return None
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo is None or instant.utcoffset() is None:
            return None
        return instant.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        return None
