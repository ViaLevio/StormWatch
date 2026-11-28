"""Time normalization shared by provider adapters."""

from datetime import UTC, datetime

from stormwatch.providers.base import TimeWindow


def utc_window(window: TimeWindow) -> TimeWindow:
    if window.start.utcoffset() is None or window.end.utcoffset() is None:
        raise ValueError("Window timestamps must include an explicit offset")
    start, end = window.start.astimezone(UTC), window.end.astimezone(UTC)
    if end < start:
        raise ValueError("Window end must be on or after its start")
    return TimeWindow(start, end)


def parse_utc(value: str) -> datetime:
    """Parse an ISO-8601 timestamp that carries an explicit offset or a trailing Z."""
    text = value.strip()
    if text[-1:] in {"Z", "z"}:
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.utcoffset() is None:
        raise ValueError("Timestamp must include an explicit offset")
    return parsed.astimezone(UTC)
