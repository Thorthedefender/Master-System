"""PR37-030: durable local annotation lineage and scoped retry receipts.

Every successful annotation and its lineage commit in one SQLite transaction.
No external dispatch, failed-attempt audit guarantee or global trace authority.
"""
import hashlib
import json
from uuid import UUID, uuid5
from types import SimpleNamespace

SCHEMA = "MSC-PROJECT-OPERATION-LINEAGE-1.0"


class RetryConflict(RuntimeError):
    pass


def install(con):
    con.execute("""CREATE TABLE IF NOT EXISTS project_annotation_lineage (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id TEXT NOT NULL, component_id TEXT NOT NULL, principal TEXT NOT NULL,
        request_key TEXT, request_digest TEXT NOT NULL, correlation_id TEXT NOT NULL UNIQUE,
        revision INTEGER NOT NULL, receipt_json TEXT NOT NULL,
        UNIQUE(project_id,component_id,principal,request_key),
        FOREIGN KEY(project_id,component_id)
          REFERENCES project_component_bindings(project_id,component_id) ON DELETE CASCADE)""")
    con.execute("""CREATE INDEX IF NOT EXISTS idx_annotation_lineage_scope
        ON project_annotation_lineage(project_id,component_id,principal,sequence)""")


def request_digest(expected, note):
    return hashlib.sha256(json.dumps([expected,note], ensure_ascii=True,
                                     separators=(",",":")).encode()).hexdigest()


def _validate_receipt(context,component,correlation,revision,receipt):
    """Verify stored scope and local lineage before returning any receipt."""
    try:
        if type(revision) is not int or revision<=0 or type(correlation) is not str:
            raise ValueError()
        parsed=UUID(correlation)
        if str(parsed)!=correlation or parsed.version!=4:
            raise ValueError()
        metadata=SimpleNamespace(project=context.project,correlation_id=correlation)
        expected={"schema":"MSC-PROJECT-NAMESPACE-1.0","project_id":context.project,
                  "component_id":component,"revision":revision,"annotation_recorded":True,
                  "principal_context":{**context.receipt(),"correlation_id":correlation},
                  "lineage":lineage_receipt(metadata,component,revision),"replayed":False,
                  "activation_performed":False,"grants_authority":False}
        # Canonical comparison distinguishes boolean and integer values and
        # denies unexpected receipt payload instead of forwarding it.
        if json.dumps(receipt,sort_keys=True,separators=(",",":"),allow_nan=False)!=json.dumps(
            expected,sort_keys=True,separators=(",",":"),allow_nan=False):
            raise ValueError()
    except (TypeError,ValueError,AttributeError,OverflowError):
        raise RetryConflict("annotation_receipt_integrity_held") from None
    return expected


def _stored_receipt(context,component,correlation,revision,raw):
    def pairs(items):
        value={}
        for key,entry in items:
            if key in value:
                raise ValueError()
            value[key]=entry
        return value
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        receipt=json.loads(raw,object_pairs_hook=pairs)
    except (ValueError,TypeError,RecursionError):
        raise RetryConflict("annotation_receipt_integrity_held") from None
    return _validate_receipt(context,component,correlation,revision,receipt)


def find_retry(con, context, component, key, digest):
    if key is None:
        return None
    row = con.execute("""SELECT request_digest,receipt_json,correlation_id,revision FROM project_annotation_lineage
        WHERE project_id=? AND component_id=? AND principal=? AND request_key=?""",
        (context.project,component,context.principal,key)).fetchone()
    if row is None:
        return None
    if row[0] != digest:
        raise RetryConflict("annotation_idempotency_conflict")
    receipt=_stored_receipt(context,component,row[2],row[3],row[1])
    return {**receipt,"replayed":True,"attempt_correlation_id":context.correlation_id}


def lineage_receipt(context, component, revision):
    correlation = context.correlation_id
    stages = []
    parent = None
    for kind in ("scope_authorized","revision_checked","local_annotation_write","result_committed"):
        effect = str(uuid5(UUID(correlation),kind))
        stages.append({"kind":kind,"effect_id":effect,"parent_effect_id":parent,
                       "correlation_id":correlation})
        parent = effect
    return {"schema":SCHEMA,"correlation_id":correlation,
            "project_id":context.project,"component_id":component,"revision":revision,
            "stages":stages,"external_dispatch_performed":False,"grants_authority":False}


def record(con, context, component, key, digest, revision, receipt):
    _validate_receipt(context,component,context.correlation_id,revision,receipt)
    con.execute("""INSERT INTO project_annotation_lineage
        (project_id,component_id,principal,request_key,request_digest,correlation_id,revision,receipt_json)
        VALUES(?,?,?,?,?,?,?,?)""",
        (context.project,component,context.principal,key,digest,context.correlation_id,
         revision,json.dumps(receipt,sort_keys=True,separators=(",",":"))))


def page(con, context, component, *, after=0, limit=50):
    if type(after) is not int or not 0<=after<=9223372036854775807 or type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_lineage_page")
    rows = con.execute("""SELECT sequence,receipt_json,correlation_id,revision FROM project_annotation_lineage
        WHERE project_id=? AND component_id=? AND principal=? AND sequence>?
        ORDER BY sequence LIMIT ?""",
        (context.project,component,context.principal,after,limit+1)).fetchall()
    more = len(rows)>limit
    rows = rows[:limit]
    return {"schema":SCHEMA,"items":[{"sequence":row[0],**_stored_receipt(context,component,row[2],row[3],row[1])["lineage"]} for row in rows],
            "next_after":rows[-1][0] if more else None,
            "scope":"authenticated_principal_component","complete_project_lineage":False,
            "grants_authority":False}
