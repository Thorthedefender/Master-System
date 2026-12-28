"""Conservative, finite availability preview over supplied local event summaries."""
from __future__ import annotations

from datetime import datetime, timedelta
import re
from .msc_calendar_temporal import _instant, _date, calendar_zone, validate_interval

MAX_EVENTS = 200
MAX_WINDOW = timedelta(days=7)
MAX_BUFFER_MINUTES = 240
_DATE_ONLY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def preview_window(*, start: str, end: str, zone_name: str,
                   event_rows: list[dict], travel_buffer_minutes: int = 0) -> dict:
    zone = calendar_zone(zone_name)
    first, last = _instant(start, zone), _instant(end, zone)
    if last <= first or last-first > MAX_WINDOW:
        raise ValueError("availability window must be positive and no more than seven days")
    if type(travel_buffer_minutes) is not int or not 0 <= travel_buffer_minutes <= MAX_BUFFER_MINUTES:
        raise ValueError("travel buffer outside supported preview bounds")
    if type(event_rows) is not list:
        raise ValueError("availability source rows unavailable")
    result = {"status":"available_in_observed_rows","conflicts":0,
              "held_rows":0,"observed_rows":len(event_rows),
              "travel_buffer_minutes":travel_buffer_minutes,
              "is_preview":True,"event_created":False,"external_action":False}
    if len(event_rows) > MAX_EVENTS:
        return {**result,"status":"held_source_limit","observed_rows":MAX_EVENTS}
    buffer = timedelta(minutes=travel_buffer_minutes)
    try:
        low, high = first-buffer, last+buffer
    except OverflowError:
        raise ValueError("availability buffer exceeds date range") from None
    for row in event_rows:
        try:
            s, e = row["start_at"], row.get("end_at")
            event_zone = calendar_zone(row["timezone"])
            date_precision = bool(_DATE_ONLY.fullmatch(s))
            if row.get("recurrence_rule"):
                # The caller must not infer free slots from the first
                # occurrence of a recurrence not fully evaluated here.
                result["held_rows"] += 1
                continue
            validate_interval(s,e,row["timezone"],bool(row["all_day"]))
            if date_precision:
                start_date = _date(s)
                end_date = _date(e) if e else start_date+timedelta(days=int(bool(row["all_day"])))
                if not row["all_day"]:
                    # Date precision without all-day is uncertainty, not a
                    # midnight commitment. Only hold if dates overlap.
                    last_date = max(end_date, start_date)
                    if low.astimezone(event_zone).date() <= last_date and high.astimezone(event_zone).date() >= start_date:
                        result["held_rows"] += 1
                    continue
                begin = _instant(start_date.isoformat()+"T00:00",event_zone)
                finish = _instant(end_date.isoformat()+"T00:00",event_zone)
            else:
                begin = _instant(s,event_zone)
                if not e:
                    if begin < high:
                        result["held_rows"] += 1
                    continue
                finish = _instant(e,event_zone)
            if begin < high and finish > low:
                result["conflicts"] += 1
        except (ValueError, TypeError, KeyError, OverflowError):
            result["held_rows"] += 1
    if result["held_rows"]:
        result["status"] = "held_uncertain_events"
    elif result["conflicts"]:
        result["status"] = "conflict"
    return result
