"""Read-only selection of an explicitly timed balance observation."""
import datetime
import re

MAX_BALANCE_OBSERVATIONS = 500
EXPLICIT_INSTANT = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}"
    r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)

def select_observation(rows, currency):
    """Return (status, snapshot ID); never choose a conflicting fact."""
    if not rows:
        return "not_observed", None
    if len(rows)>MAX_BALANCE_OBSERVATIONS:
        return "held_observation_limit", None
    latest=None
    selected=[]
    for row in rows:
        stamp=row["observed_at"]
        if type(stamp) is not str or not EXPLICIT_INSTANT.fullmatch(stamp):
            return "held_observation_time",None
        try:
            instant=datetime.datetime.fromisoformat(stamp.replace("Z","+00:00")).astimezone(datetime.timezone.utc)
        except (ValueError,OverflowError):
            return "held_observation_time",None
        if (row["currency"]!=currency or type(row["balance_minor"]) is not int
                or (row["available_minor"] is not None and type(row["available_minor"]) is not int)
                or not isinstance(row["source_kind"],str) or not row["source_kind"].strip()
                or not isinstance(row["source_ref"],str) or not row["source_ref"].strip()):
            return "held_invalid_observation",None
        if latest is None or instant>latest:
            latest=instant
            selected=[row]
        elif instant==latest:
            selected.append(row)
    if len({(r["balance_minor"],r["available_minor"]) for r in selected})!=1:
        return "held_conflicting_observation",None
    return "recorded_observation", min(r["snapshot_id"] for r in selected)
