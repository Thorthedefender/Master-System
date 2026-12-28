"""Deterministic validation of Calendar date and local-time inputs.

This is a write-boundary validator, not a recurrence expander or a migration.
Existing stored text is retained. Explicit offsets describe absolute instants;
unqualified wall-clock times need exactly one valid instant in the named zone.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?\Z"
)


def calendar_zone(name: str) -> ZoneInfo:
    if not isinstance(name, str) or not name or len(name) > 120:
        raise ValueError("calendar timezone must be a valid named zone")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError("calendar timezone must be a valid named zone") from None


def _date(text: str) -> date:
    if type(text) is not str or not _DATE.fullmatch(text):
        raise ValueError("all-day calendar boundaries must be ISO dates")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError("invalid all-day calendar date") from None


def _instant(text: str, zone: ZoneInfo) -> datetime:
    if type(text) is not str or not _TIME.fullmatch(text):
        raise ValueError("timed calendar boundary requires date and time")
    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is not None:
            return parsed.astimezone(timezone.utc)
        # Round-trip both folds, keeping only valid wall-clock instants. A
        # normal local time has one unique UTC instant, a gap has zero, and
        # an ambiguous fold has two. No default fold is selected.
        alternatives = set()
        for fold in (0, 1):
            instant = parsed.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
            if instant.astimezone(zone).replace(tzinfo=None) == parsed:
                alternatives.add(instant)
        if len(alternatives) == 1:
            return next(iter(alternatives))
    except (ValueError, OverflowError):
        raise ValueError("invalid timed calendar boundary") from None
    raise ValueError("local calendar time is ambiguous or nonexistent; review required")


def validate_interval(start: str, end: str | None, zone_name: str, all_day: bool) -> None:
    if type(start) is not str or (end is not None and type(end) is not str) or type(all_day) is not bool:
        raise ValueError("invalid calendar interval metadata")
    zone = calendar_zone(zone_name)
    if all_day or _DATE.fullmatch(start):
        # Older callers intentionally store date-precision events without
        # asserting all-day. Preserve that precision; do not invent midnight
        # or a full-day commitment. Mixed date/time boundaries require review.
        first = _date(start)
        last = _date(end) if end is not None else None
        if last is not None and (last < first or (all_day and last == first)):
            raise ValueError("calendar date interval is reversed or empty")
        return
    first = _instant(start, zone)
    last = _instant(end, zone) if end is not None else None
    if last is not None and last < first:
        raise ValueError("calendar end precedes start")
