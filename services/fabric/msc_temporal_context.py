"""PR37-055: declared bitemporal history for full World Model observations.

Effective time and source observation time are caller declarations. Local receipt
time and native revision are separate. No historical read confers current truth.
"""
from datetime import datetime, timezone
import hashlib
import json
import re

from services.system.msc_clock_integrity import utc_timestamp
from services.fabric.msc_observation_freshness import TTL

SCHEMA="MSC-WORLD-TEMPORAL-1.0"
MAX_HISTORY=256
MAX_PROJECTION=262144
_TIME=re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})\Z")
DDL="""
CREATE TABLE IF NOT EXISTS world_temporal_observations (
    entity_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    effective_at TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    received_at TEXT NOT NULL,
    projection_json TEXT NOT NULL,
    projection_sha256 TEXT NOT NULL,
    PRIMARY KEY(entity_id,revision)
);
CREATE INDEX IF NOT EXISTS idx_world_temporal_effective
    ON world_temporal_observations(entity_id,effective_at,revision);
"""


class TemporalHold(ValueError):
    def __init__(self,reason):
        self.reason=reason
        super().__init__("world_temporal_hold:"+reason)

    def receipt(self):
        return {"ok":False,"error":"world_temporal_hold","reason":self.reason,
                "mutation_held":True,"source_time_verified":False,"grants_authority":False}


def timestamp(value):
    if type(value) is not str or len(value)>40 or not _TIME.fullmatch(value):
        raise TemporalHold("invalid_timestamp")
    try:
        return utc_timestamp(value).isoformat(timespec="microseconds")
    except (ValueError,TypeError,OverflowError):
        raise TemporalHold("invalid_timestamp") from None


def validate_times(temporal,received_at):
    if type(temporal) is not dict or set(temporal)!={"effective_at","observed_at"}:
        raise TemporalHold("invalid_temporal_contract")
    effective=timestamp(temporal["effective_at"])
    observed=timestamp(temporal["observed_at"])
    received=timestamp(received_at)
    if not effective<=observed<=received:
        raise TemporalHold("invalid_chronology")
    return effective,observed,received


def projection(entity):
    try:
        raw=json.dumps(entity,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
        if len(raw)>MAX_PROJECTION:
            raise ValueError()
        return raw,hashlib.sha256(raw.encode("ascii")).hexdigest()
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        raise TemporalHold("projection_invalid_or_oversized") from None


def _validated_history_row(row,entity_id):
    """Check the exact canonical stored projection before it can support review."""
    if type(row["revision"]) is not int or row["revision"]<0:
        raise TemporalHold("history_projection_invalid")
    times=validate_times({"effective_at":row["effective_at"],"observed_at":row["observed_at"]},row["received_at"])
    if times!=(row["effective_at"],row["observed_at"],row["received_at"]):
        raise TemporalHold("history_chronology_invalid")
    try:
        stored=row["projection_json"]
        if type(stored) is not str or len(stored)>MAX_PROJECTION:
            raise ValueError()
        entity=json.loads(stored)
        raw,sha=projection(entity)
        if raw!=stored or sha!=row["projection_sha256"] or type(entity) is not dict or entity.get("entity_id")!=entity_id:
            raise ValueError()
    except (ValueError,TypeError,AttributeError,RecursionError):
        raise TemporalHold("history_projection_invalid") from None
    return times,entity


def latest(con,entity_id):
    return con.execute("SELECT * FROM world_temporal_observations WHERE entity_id=? ORDER BY revision DESC LIMIT 1",(entity_id,)).fetchone()


def check_write(con,entity_id,times,current):
    prior=latest(con,entity_id)
    if times is None:
        if prior is not None:
            raise TemporalHold("temporal_metadata_required")
        return
    if prior is None:
        return
    _validated_history_row(prior,entity_id)
    if current is None or projection(current)[1]!=prior["projection_sha256"]:
        raise TemporalHold("untracked_current_projection")
    if times[0]<=prior["effective_at"] or times[1]<prior["observed_at"] or times[2]<prior["received_at"]:
        raise TemporalHold("out_of_order_or_conflicting_observation")
    count=con.execute("SELECT COUNT(*) FROM world_temporal_observations WHERE entity_id=?",(entity_id,)).fetchone()[0]
    if count>=MAX_HISTORY:
        raise TemporalHold("history_capacity_reached")


def append(con,entity,revision,times):
    raw,sha=projection(entity)
    con.execute("INSERT INTO world_temporal_observations VALUES(?,?,?,?,?,?,?)",
                (entity["entity_id"],revision,*times,raw,sha))


def current_receipt(con,entity,as_of):
    row=latest(con,entity["entity_id"])
    if row is None:
        return {"schema":SCHEMA,"status":"legacy_time_unknown","current_context_eligible":True,
                "effective_at":None,"observed_at":None,"received_at":None,"source_time_verified":False}
    now=timestamp(as_of)
    valid=True
    try:
        _validated_history_row(row,entity["entity_id"])
        valid=(projection(entity)[1]==row["projection_sha256"] and row["received_at"]<=now)
    except TemporalHold:
        valid=False
    ttl=TTL.get(entity.get("kind"),TTL["default"])
    age=(utc_timestamp(now)-utc_timestamp(row["observed_at"])).total_seconds() if valid else None
    eligible=valid and 0<=age<ttl
    status="declared_current" if eligible else ("declared_observation_expired" if valid else "temporal_integrity_hold")
    return {"schema":SCHEMA,"status":status,
            "effective_at":row["effective_at"] if valid else None,"observed_at":row["observed_at"] if valid else None,
            "received_at":row["received_at"] if valid else None,"observation_revision":row["revision"] if valid else None,
            "current_context_eligible":eligible,"declared_observation_age_seconds":age,
            "ttl_seconds":ttl,"source_time_verified":False}


def resolve_as_of(con,entity_id,effective_as_of,known_revision):
    cutoff=timestamp(effective_as_of)
    if type(known_revision) is not int or known_revision<0:
        raise TemporalHold("invalid_known_revision")
    rows=con.execute("SELECT * FROM world_temporal_observations WHERE entity_id=? AND revision<=? ORDER BY revision LIMIT ?",
                     (entity_id,known_revision,MAX_HISTORY+1))
    previous=None
    chosen=None
    superseded_at=None
    for index,row in enumerate(rows):
        if index>=MAX_HISTORY:
            raise TemporalHold("history_capacity_or_projection_budget")
        times,entity=_validated_history_row(row,entity_id)
        if previous and (times[0]<=previous[0] or times[1]<previous[1] or times[2]<previous[2]):
            raise TemporalHold("history_chronology_invalid")
        if times[0]<=cutoff:
            chosen=(row,entity)
        elif chosen is not None and superseded_at is None:
            superseded_at=times[0]
        previous=times
    result={"schema":SCHEMA,"status":"historical_projection" if chosen else "no_tracked_evidence",
            "effective_as_of":cutoff,"known_revision":known_revision,"current_context_eligible":False,
            "source_time_verified":False,"complete_history_verified":False,"grants_authority":False}
    if chosen:
        row,entity=chosen
        result.update(entity=entity,observation_revision=row["revision"],effective_at=row["effective_at"],
                      observed_at=row["observed_at"],received_at=row["received_at"],superseded_at=superseded_at)
    return result
