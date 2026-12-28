"""PR37-114: durable native candidate and review-denial status transitions.

Cannot attest execution or verification, and never treats HTTP status as success.
"""
import json
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_plan_approval import HEX,unique
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_decision_outcomes import verify_cycle_outcome,transition_requirement

SCHEMA="MSC-DECISION-OUTCOME-JOURNAL-1.0"
DDL="""CREATE TABLE IF NOT EXISTS cognitive_decision_outcome_journal(
 cycle_id TEXT NOT NULL REFERENCES cognitive_cycles(cycle_id),
 event_no INTEGER NOT NULL, outcome TEXT NOT NULL,
 previous_sha256 TEXT,receipt_json TEXT NOT NULL,
 PRIMARY KEY(cycle_id,event_no));"""
def seal(value):
    return {**value,"event_sha256":digest(value)}
def initial(cycle):
    outcome=verify_cycle_outcome(cycle)
    return seal({"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"event_no":0,
        "outcome":outcome["outcome"],"previous_sha256":None,
        "source_kind":"durable_native_candidate","source_sha256":outcome["receipt_sha256"],
        "native_effect_evidence_verified":False,"execution_allowed":False,"grants_authority":False})
FIELDS={"schema","cycle_id","event_no","outcome","previous_sha256","source_kind","source_sha256","native_effect_evidence_verified","execution_allowed","grants_authority","event_sha256"}

def read(con,cycle_id,cycle=None,*,_pending_denial=False):
    if any(r[1]=="result_json" for r in con.execute("PRAGMA table_info(cognitive_cycles)")):
        backing=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(cycle_id,)).fetchone()
        if backing is None:
            raise ValueError("decision_outcome_journal_cycle_missing")
        durable=json.loads(backing[0],object_pairs_hook=unique)
        if cycle is not None and initial(cycle)!=initial(durable):
            raise ValueError("decision_outcome_journal_durable_cycle_changed")
        cycle=durable
    if cycle is not None and cycle.get("cycle_id")!=cycle_id:
        raise ValueError("decision_outcome_journal_cycle_mismatch")
    rows=con.execute("SELECT event_no,outcome,previous_sha256,receipt_json FROM cognitive_decision_outcome_journal WHERE cycle_id=? ORDER BY event_no LIMIT 3",(cycle_id,)).fetchall()
    if not rows:
        if not _pending_denial and con.execute("SELECT 1 FROM cognitive_decision_rejections WHERE cycle_id=?",(cycle_id,)).fetchone():
            raise ValueError("decision_outcome_journal_denial_missing")
        return {"events":[],"historical_unjournaled":True,"execution_allowed":False}
    if len(rows)>2:
        raise ValueError("decision_outcome_journal_budget")
    previous=None;events=[]
    for i,(seq,status,pin,raw) in enumerate(rows):
        if type(raw) is not str or len(raw)>16384:
            raise ValueError("decision_outcome_journal_receipt_budget")
        value=json.loads(raw,object_pairs_hook=unique)
        if (seq!=i or status not in ("proposed","deferred","denied")
            or type(value) is not dict or set(value)!=FIELDS or value.get("schema")!=SCHEMA
            or type(value["event_no"]) is not int or type(value["source_sha256"]) is not str or not HEX.fullmatch(value["source_sha256"])
            or value.get("cycle_id")!=cycle_id or value.get("event_no")!=seq
            or value.get("outcome")!=status or value.get("previous_sha256")!=pin
            or pin!=previous or value.get("event_sha256")!=digest({k:v for k,v in value.items() if k!="event_sha256"})
            or value.get("execution_allowed") is not False or value.get("grants_authority") is not False
            or value.get("native_effect_evidence_verified") is not False):
            raise ValueError("decision_outcome_journal_integrity")
        if i==0:
            if status not in ("proposed","deferred") or value.get("source_kind")!="durable_native_candidate":
                raise ValueError("decision_outcome_journal_initial_invalid")
        else:
            if status!="denied" or value.get("source_kind")!="native_review_rejection":
                raise ValueError("decision_outcome_journal_transition_invalid")
            if transition_requirement(events[-1]["outcome"],status)["required_evidence_kind"]!="policy_denial":
                raise ValueError("decision_outcome_journal_transition_invalid")
            native=con.execute("SELECT receipt_json FROM cognitive_decision_rejections WHERE cycle_id=?",(cycle_id,)).fetchone()
            rejection=json.loads(native[0],object_pairs_hook=unique) if native is not None else {}
            if (type(rejection) is not dict or rejection.get("cycle_id")!=cycle_id
                or rejection.get("review_disposition")!="denied" or rejection.get("original_outcome_sha256")!=events[0]["source_sha256"] or rejection.get("execution_allowed") is not False
                or rejection.get("grants_authority") is not False
                or rejection.get("rejection_sha256")!=digest({k:v for k,v in rejection.items() if k!="rejection_sha256"})
                or digest(rejection)!=value["source_sha256"]):
                raise ValueError("decision_outcome_journal_native_evidence_missing")
        previous=value["event_sha256"];events.append(value)
    if len(events)==1 and not _pending_denial and con.execute("SELECT 1 FROM cognitive_decision_rejections WHERE cycle_id=?",(cycle_id,)).fetchone():
        raise ValueError("decision_outcome_journal_denial_missing")
    if cycle is not None and events[0]!=initial(cycle):
        raise ValueError("decision_outcome_journal_original_changed")
    return {"events":events,"historical_unjournaled":False,"current_review_outcome":events[-1]["outcome"],
        "last_event_sha256":previous,"external_execution_verified":False,"execution_allowed":False}
def append_original(con,cycle,*,_pending_denial=False):
    if not con.in_transaction:
        raise ValueError("decision_outcome_journal_transaction_required")
    expected=initial(cycle)
    old=read(con,cycle["cycle_id"],cycle,_pending_denial=_pending_denial)
    if old["events"]:
        return old["events"][0]
    con.execute("SAVEPOINT decision_outcome_initial")
    try:
        con.execute("INSERT INTO cognitive_decision_outcome_journal VALUES(?,?,?,?,?)",
            (cycle["cycle_id"],0,expected["outcome"],None,json.dumps(expected,sort_keys=True)))
        if read(con,cycle["cycle_id"],cycle,_pending_denial=_pending_denial)["events"]!=[expected]:
            raise ValueError("decision_outcome_journal_original_postcondition")
    except BaseException:
        con.execute("ROLLBACK TO decision_outcome_initial")
        con.execute("RELEASE decision_outcome_initial")
        raise
    con.execute("RELEASE decision_outcome_initial")
    return expected
def append_review_denial(con,cycle,rejection):
    if not con.in_transaction:
        raise ValueError("decision_outcome_journal_transaction_required")
    con.execute("SAVEPOINT decision_outcome_denial")
    try:
        result=_append_review_denial(con,cycle,rejection)
    except BaseException:
        con.execute("ROLLBACK TO decision_outcome_denial")
        con.execute("RELEASE decision_outcome_denial")
        raise
    con.execute("RELEASE decision_outcome_denial")
    return result

def _append_review_denial(con,cycle,rejection):
    if not con.in_transaction:
        raise ValueError("decision_outcome_journal_transaction_required")
    original=append_original(con,cycle,_pending_denial=True)
    if (rejection.get("cycle_id")!=cycle["cycle_id"] or rejection.get("review_disposition")!="denied"
        or rejection.get("original_outcome_sha256")!=verify_cycle_outcome(cycle)["receipt_sha256"]
        or rejection.get("execution_allowed") is not False or rejection.get("grants_authority") is not False
        or rejection.get("rejection_sha256")!=digest({k:v for k,v in rejection.items() if k!="rejection_sha256"})):
        raise ValueError("decision_outcome_journal_rejection_invalid")
    row=con.execute("SELECT receipt_json FROM cognitive_decision_rejections WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
    if row is None or json.loads(row[0])!=rejection:
        raise ValueError("decision_outcome_journal_native_rejection_missing")
    value=seal({"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"event_no":1,"outcome":"denied",
        "previous_sha256":original["event_sha256"],"source_kind":"native_review_rejection",
        "source_sha256":digest(rejection),"native_effect_evidence_verified":False,
        "execution_allowed":False,"grants_authority":False})
    old=read(con,cycle["cycle_id"],cycle,_pending_denial=True)
    if len(old["events"])==2:
        if old["events"][1]!=value:
            raise ValueError("decision_outcome_journal_conflicting_denial")
        return value
    con.execute("INSERT INTO cognitive_decision_outcome_journal VALUES(?,?,?,?,?)",
        (cycle["cycle_id"],1,"denied",original["event_sha256"],json.dumps(value,sort_keys=True)))
    if read(con,cycle["cycle_id"],cycle)["events"][-1]!=value:
        raise ValueError("decision_outcome_journal_denial_postcondition")
    return value
