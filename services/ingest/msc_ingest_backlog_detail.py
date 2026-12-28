"""Aggregate backlog detail; journal membership changes atomically with artifacts."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from math import ceil

LANES = ("REVIEW_REQUIRED", "QUARANTINE")
DOMAINS = frozenset("archive calibration calendar financial growth knowledge medical multimodal person relational timeline unclassified".split())
UTC = timezone.utc


def install_transition_journal(conn):
    """Additive, repeatable schema; existing rows are not retroactively counted."""
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS ingest_queue_coverage (
            singleton INTEGER PRIMARY KEY CHECK(singleton=1), started_at TEXT NOT NULL
        );
        INSERT OR IGNORE INTO ingest_queue_coverage VALUES(1,strftime('%Y-%m-%dT%H:%M:%fZ','now'));
        CREATE TABLE IF NOT EXISTS ingest_queue_transitions (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, artifact_id TEXT NOT NULL,
            from_lane TEXT NOT NULL, to_lane TEXT NOT NULL,
            change_kind TEXT NOT NULL, occurred_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_ingest_queue_transition_time
            ON ingest_queue_transitions(occurred_at);
        CREATE INDEX IF NOT EXISTS idx_ingest_queue_transition_artifact
            ON ingest_queue_transitions(artifact_id,seq DESC);
        CREATE TRIGGER IF NOT EXISTS ingest_queue_arrival AFTER INSERT ON artifacts
        WHEN NEW.status='STAGED' AND NEW.disposition IN ('REVIEW_REQUIRED','QUARANTINE')
        BEGIN
            INSERT INTO ingest_queue_transitions(artifact_id,from_lane,to_lane,change_kind,occurred_at)
            VALUES(NEW.id,'',NEW.disposition,'insert',strftime('%Y-%m-%dT%H:%M:%fZ','now'));
        END;
        CREATE TRIGGER IF NOT EXISTS ingest_queue_change AFTER UPDATE OF status,disposition ON artifacts
        WHEN (CASE WHEN OLD.status='STAGED' AND OLD.disposition IN ('REVIEW_REQUIRED','QUARANTINE') THEN OLD.disposition ELSE '' END)
          <> (CASE WHEN NEW.status='STAGED' AND NEW.disposition IN ('REVIEW_REQUIRED','QUARANTINE') THEN NEW.disposition ELSE '' END)
        BEGIN
            INSERT INTO ingest_queue_transitions(artifact_id,from_lane,to_lane,change_kind,occurred_at)
            VALUES(NEW.id,
                CASE WHEN OLD.status='STAGED' AND OLD.disposition IN ('REVIEW_REQUIRED','QUARANTINE') THEN OLD.disposition ELSE '' END,
                CASE WHEN NEW.status='STAGED' AND NEW.disposition IN ('REVIEW_REQUIRED','QUARANTINE') THEN NEW.disposition ELSE '' END,
                'update',strftime('%Y-%m-%dT%H:%M:%fZ','now'));
        END;
        CREATE TRIGGER IF NOT EXISTS ingest_queue_removal AFTER DELETE ON artifacts
        WHEN OLD.status='STAGED' AND OLD.disposition IN ('REVIEW_REQUIRED','QUARANTINE')
        BEGIN
            INSERT INTO ingest_queue_transitions(artifact_id,from_lane,to_lane,change_kind,occurred_at)
            VALUES(OLD.id,OLD.disposition,'','delete',strftime('%Y-%m-%dT%H:%M:%fZ','now'));
        END;
        COMMIT;
    """)


def _parse(value):
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return dt.astimezone(UTC) if dt.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def _iso(dt):
    return dt.isoformat(timespec='milliseconds').replace('+00:00','Z')


def _has_journal(conn):
    names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    triggers = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
    return {'ingest_queue_coverage','ingest_queue_transitions'} <= names and {'ingest_queue_arrival','ingest_queue_change','ingest_queue_removal'} <= triggers


def _stats(values):
    values.sort()
    return {'samples': len(values), 'oldest_seconds': values[-1] if values else None,
            'p50_seconds': values[ceil(len(values)*.5)-1] if values else None,
            'p95_seconds': values[ceil(len(values)*.95)-1] if values else None}


def age_distribution(conn, *, as_of):
    columns = {r[1] for r in conn.execute('PRAGMA table_info(artifacts)')}
    if not {'id','created_at'} <= columns:
        return {'available': False, 'reason': 'legacy_columns_missing'}
    known = _has_journal(conn)
    entry = ('(SELECT t.occurred_at FROM ingest_queue_transitions t WHERE t.artifact_id=a.id '
             'AND t.to_lane=a.disposition ORDER BY t.seq DESC LIMIT 1)') if known else 'NULL'
    samples = {lane: {'observed': [], 'creation_proxy': [], 'invalid_or_missing': 0} for lane in LANES}
    for lane, created, entered in conn.execute(f"SELECT a.disposition,a.created_at,{entry} FROM artifacts a WHERE a.status='STAGED' AND a.disposition IN ('REVIEW_REQUIRED','QUARANTINE')"):
        timestamp = _parse(entered if entered is not None else created)
        if timestamp is None or timestamp > as_of:
            samples[lane]['invalid_or_missing'] += 1
        else:
            samples[lane]['observed' if entered is not None else 'creation_proxy'].append(int((as_of-timestamp).total_seconds()))
    return {'available': True, 'as_of_utc': _iso(as_of), 'percentile_method': 'nearest_rank',
            'creation_proxy_note': 'Artifact age only; original queue-entry time is unknown.',
            'lanes': {lane: {'observed_queue_age': _stats(s['observed']), 'legacy_artifact_age_proxy': _stats(s['creation_proxy']), 'invalid_or_missing': s['invalid_or_missing']} for lane,s in samples.items()}}


def hourly_flow(conn, *, as_of, hours=24):
    if not 1 <= hours <= 168:
        raise ValueError('hours must be between 1 and 168')
    if not _has_journal(conn):
        return {'available': False, 'reason': 'transition_journal_unavailable'}
    row = conn.execute('SELECT started_at FROM ingest_queue_coverage WHERE singleton=1').fetchone()
    started = _parse(row[0]) if row else None
    if started is None or started > as_of:
        return {'available': False, 'reason': 'coverage_unavailable'}
    end = as_of.replace(minute=0,second=0,microsecond=0)
    start = end-timedelta(hours=hours)
    bins = {start+timedelta(hours=i): Counter() for i in range(hours)}
    invalid = 0
    for old,new,kind,stamp in conn.execute('SELECT from_lane,to_lane,change_kind,occurred_at FROM ingest_queue_transitions WHERE occurred_at>=? AND occurred_at<?', (_iso(start),_iso(end))):
        dt = _parse(stamp)
        if dt is None or old == new or old not in ('',*LANES) or new not in ('',*LANES) or kind not in ('insert','update','delete'):
            invalid += 1
            continue
        bucket = bins.get(dt.replace(minute=0,second=0,microsecond=0))
        if bucket is None or dt < started:
            invalid += 1
            continue
        if not old:
            bucket['arrivals'] += 1
        elif not new:
            bucket['removals' if kind=='delete' else 'clearances'] += 1
        else:
            bucket['lane_transfers'] += 1
    fields = ('arrivals','clearances','removals','lane_transfers')
    return {'available': True, 'coverage_started_at_utc': _iso(started), 'invalid_receipts_in_window': invalid,
            'window_end_exclusive_utc': _iso(end), 'buckets': [
                {'hour_utc': _iso(hour), 'coverage': 'complete' if hour>=started else 'partial' if hour+timedelta(hours=1)>started else 'unavailable',
                 **{key: counts[key] if hour+timedelta(hours=1)>started else None for key in fields}}
                for hour,counts in bins.items()]}


def domain_breakdown(conn):
    columns = {r[1] for r in conn.execute('PRAGMA table_info(artifacts)')}
    if 'domain' not in columns:
        return {'available': False, 'reason': 'legacy_domain_column_missing'}
    buckets = Counter()
    for lane,domain,n in conn.execute("SELECT disposition,domain,COUNT(*) FROM artifacts WHERE status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE') GROUP BY disposition,domain"):
        key = str(domain or '').strip().lower()
        buckets[(lane,key if key in DOMAINS else 'unknown')] += n
    return {'available': True, 'basis': 'stored_classification_domain_not_effective_reroute',
            'counts': [{'disposition': lane,'domain': domain,'artifacts': n} for (lane,domain),n in sorted(buckets.items())]}
