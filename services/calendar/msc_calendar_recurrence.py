"""Bounded read-only preview of a deliberately small recurrence-rule subset."""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone
import re
from .msc_calendar_temporal import calendar_zone, _date, _instant

MAX_PREVIEW = 128
MAX_COUNT = 366
MAX_ATTEMPTS = 4096
SUPPORTED = {"FREQ", "INTERVAL", "COUNT", "UNTIL"}


def _rule(value: str) -> tuple[str, int, int | None, str | None]:
    if not isinstance(value, str) or not 0 < len(value) <= 500:
        raise ValueError("recurrence rule missing or oversized")
    text = value.removeprefix("RRULE:")
    fields = {}
    for part in text.split(";"):
        key, sep, raw = part.partition("=")
        if not sep or key not in SUPPORTED or key in fields or not raw:
            raise ValueError("unsupported or duplicate recurrence field")
        fields[key] = raw
    freq = fields.get("FREQ")
    if freq not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}:
        raise ValueError("unsupported recurrence frequency")
    if ("COUNT" in fields) == ("UNTIL" in fields):
        raise ValueError("recurrence preview requires exactly one finite COUNT or UNTIL")
    def positive(key, default, maximum):
        raw = fields.get(key, default)
        if raw is None:
            return None
        if not re.fullmatch(r"[1-9][0-9]{0,3}", raw) or int(raw) > maximum:
            raise ValueError("recurrence count or interval outside preview bounds")
        return int(raw)
    return freq, positive("INTERVAL", "1", 366), positive("COUNT", None, MAX_COUNT), fields.get("UNTIL")


def _period(base: date | datetime, freq: str, step: int):
    if freq in {"DAILY", "WEEKLY"}:
        return base + timedelta(days=step * (7 if freq == "WEEKLY" else 1))
    months = step * (12 if freq == "YEARLY" else 1)
    year, month0 = divmod(base.year * 12 + base.month - 1 + months, 12)
    month = month0 + 1
    if not 1 <= year <= 9999:
        raise ValueError("recurrence exceeds supported date range")
    # RFC-style invalid dates are skipped, never clamped to a different day.
    if base.day > calendar.monthrange(year, month)[1]:
        return None
    return base.replace(year=year, month=month)


def preview_recurrence(*, start: str, zone_name: str, all_day: bool, rule: str,
                       exclude_dates: list[str] | None = None, limit: int = MAX_PREVIEW) -> dict:
    if type(start) is not str or type(all_day) is not bool:
        raise ValueError("invalid recurrence interval metadata")
    if type(limit) is not int or not 1 <= limit <= MAX_PREVIEW:
        raise ValueError("recurrence limit outside preview bounds")
    freq, interval, count, until_text = _rule(rule)
    zone = calendar_zone(zone_name)
    date_precision = all_day or bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start))
    first_instant = None
    if date_precision:
        base = _date(start)
        if until_text is not None:
            if not re.fullmatch(r"[0-9]{8}", until_text):
                raise ValueError("date recurrence UNTIL must be a date")
            until = datetime.strptime(until_text, "%Y%m%d").date()
        else:
            until = None
    else:
        first_instant = _instant(start, zone)
        base = first_instant.astimezone(zone).replace(tzinfo=None)
        if until_text is not None:
            if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", until_text):
                raise ValueError("timed recurrence UNTIL must identify UTC")
            until = datetime.strptime(until_text, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        else:
            until = None
    if exclude_dates is None:
        exclude_dates = []
    if type(exclude_dates) is not list or len(exclude_dates) > MAX_PREVIEW or not all(isinstance(x, str) for x in exclude_dates):
        raise ValueError("invalid recurrence date-exception list")
    excluded = {_date(x) for x in exclude_dates}
    if until is not None and until < (base if date_precision else first_instant):
        raise ValueError("recurrence UNTIL precedes start")
    rows = []
    valid = 0
    status = "truncated"
    for attempt in range(MAX_ATTEMPTS):
        if count is not None and valid >= count:
            status = "complete"
            break
        try:
            local = _period(base, freq, interval * attempt)
        except (OverflowError, ValueError):
            raise ValueError("recurrence exceeds supported date range") from None
        if local is None:
            continue
        if date_precision:
            moment = local
            local_day = local
            display = local.isoformat()
        else:
            # Original explicit offset fixes the first occurrence. Subsequent
            # occurrences resolve in the named local zone, never choosing a fold.
            moment = first_instant if attempt == 0 else _instant(local.isoformat(), zone)
            local_day = local.date()
            display = moment.astimezone(zone).isoformat()
        if until is not None and moment > until:
            status = "complete"
            break
        valid += 1
        if local_day not in excluded:
            if len(rows) == limit:
                break
            rows.append({"start": display, "precision": "date" if date_precision else "time"})
    else:
        status = "held_scan_bound"
    return {"status": status, "occurrences": rows, "count_previewed": len(rows),
            "date_exceptions": sorted(x.isoformat() for x in excluded),
            "is_preview": True, "event_created": False, "external_action": False}
