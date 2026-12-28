"""PR37-126: append-only correction chain for native candidate dispositions."""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_decision_rejections import identity
from services.fabric.msc_decision_outcomes import verify_cycle_outcome

SCHEMA="MSC-DECISION-CORRECTION-1.0"
REASONS=frozenset({"native_evidence_changed","plan_graph_changed","review_disposition_changed"})
MAX_DEPENDENTS=128
# Use the same safe expression for lookup and index. Malformed historical JSON
# is not interpreted as a valid wake binding.
WAKE_TARGET="CASE WHEN json_valid(wake_json) THEN json_extract(wake_json,'$.new_cycle_id') END"
DDL="""CREATE TABLE IF NOT EXISTS cognitive_decision_corrections(
    previous_cycle_id TEXT PRIMARY KEY REFERENCES cognitive_cycles(cycle_id),
    current_cycle_id TEXT NOT NULL UNIQUE REFERENCES cognitive_cycles(cycle_id),
    correction_sha256 TEXT NOT NULL UNIQUE, receipt_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_deferred_wake_target ON cognitive_deferred_decisions("""+WAKE_TARGET+""");"""

def require_not_corrected(con,cycle_id):
    if con.execute("SELECT 1 FROM cognitive_decision_corrections WHERE previous_cycle_id=?",(cycle_id,)).fetchone():
        raise PermissionError("decision_revision_corrected")

def read_receipt(row):
    receipt=json.loads(row[3])
    if (type(receipt) is not dict or receipt.get("schema")!=SCHEMA or receipt.get("previous_cycle_id")!=row[0]
        or receipt.get("current_cycle_id")!=row[1] or receipt.get("correction_sha256")!=row[2]
        or receipt.get("correction_sha256")!=digest({k:v for k,v in receipt.items() if k!="correction_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("grants_authority") is not False
        or receipt.get("original_outcome_rewritten") is not False or receipt.get("original_rejection_erased") is not False
        or type(receipt.get("changed_material")) is not list
        or any(type(k) is not str or k not in REASONS for k in receipt["changed_material"])
        or receipt["changed_material"]!=sorted(set(receipt["changed_material"]))
        or receipt.get("reason") not in REASONS or receipt.get("reason") not in receipt["changed_material"]
        or receipt.get("fresh_review_required") is not True or receipt.get("previous_review_reusable") is not False
        or type(receipt.get("previous_sequence")) is not int or type(receipt.get("current_sequence")) is not int
        or not 0<receipt["previous_sequence"]<receipt["current_sequence"]):
        raise ValueError("decision_correction_receipt_mismatch")
    return receipt

def dependent_inventory(con,root,*,transitive=True):
    """Follow retained native wake edges backwards, including superseded bridges.

    Bound the entire closure, not each branch. Never rewrite wake receipts.
    """
    from services.fabric.msc_deferred_decisions import SCHEMA as WAKE_SCHEMA
    pending=[root];seen={root};active=set()
    while pending:
        target=pending.pop()
        rows=con.execute("""SELECT cycle_id,status,wake_json FROM cognitive_deferred_decisions
            WHERE cycle_id=? OR ("""+WAKE_TARGET+""")=? ORDER BY cycle_id LIMIT ?""",
            (target,target,MAX_DEPENDENTS+2)).fetchall()
        if len(rows)>MAX_DEPENDENTS+1:
            raise ValueError("decision_correction_dependency_budget")
        for cid,status,raw in rows:
            if cid==target and raw is not None:
                own=json.loads(raw)
                if type(own) is not dict or own.get("new_cycle_id")==cid:
                    raise ValueError("decision_correction_wake_cycle")
            if cid!=target:
                wake=json.loads(raw)
                if (type(wake) is not dict or wake.get("schema")!=WAKE_SCHEMA
                    or wake.get("old_cycle_id")!=cid or wake.get("new_cycle_id")!=target
                    or wake.get("status")!="review_requested"
                    or wake.get("wake_sha256")!=digest({k:v for k,v in wake.items() if k!="wake_sha256"})
                    or wake.get("execution_allowed") is not False or wake.get("grants_authority") is not False
                    or wake.get("automatic_retry_allowed") is not False or wake.get("fresh_review_required") is not True
                    or status not in ("review_requested","superseded")):
                    raise ValueError("decision_correction_wake_binding_invalid")
                if cid in seen:
                    raise ValueError("decision_correction_wake_cycle")
                seen.add(cid)
                if len(seen)>MAX_DEPENDENTS+1:
                    raise ValueError("decision_correction_dependency_budget")
                if transitive:
                    pending.append(cid)
            if status in ("waiting","review_requested"):
                active.add(cid)
                if len(active)>MAX_DEPENDENTS:
                    raise ValueError("decision_correction_dependency_budget")
    return sorted(active)

def verify_invalidations(con,receipt):
    ids=receipt["invalidated_deferred_cycle_ids"]
    if (type(ids) is not list or len(ids)>MAX_DEPENDENTS
        or any(type(cid) is not str or not 1<=len(cid)<=160 for cid in ids)
        or ids!=sorted(set(ids))):
        raise ValueError("decision_correction_invalidated_inventory")
    for cid in ids:
        row=con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id=?",(cid,)).fetchone()
        if row is None or row[0]!="superseded":
            raise ValueError("decision_correction_invalidation_missing")
    mode=receipt.get("invalidation_scope","direct_wake_v1")
    if mode not in ("direct_wake_v1","transitive_wake_v2"):
        raise ValueError("decision_correction_invalidation_scope")
    # Legacy direct-only receipts remain immutable. If a transitive stale
    # dependency survives, fail closed rather than certify the old chain.
    if dependent_inventory(con,receipt["previous_cycle_id"]):
        raise ValueError("decision_correction_new_stale_dependency")

MAX_CHAIN=32

def chain_root(con,cycle_id):
    seen={cycle_id};cursor=cycle_id
    while True:
        row=con.execute("""SELECT previous_cycle_id,current_cycle_id,correction_sha256,receipt_json
            FROM cognitive_decision_corrections WHERE current_cycle_id=?""",(cursor,)).fetchone()
        if row is None:
            return cursor
        receipt=read_receipt(row)
        cursor=receipt["previous_cycle_id"]
        if cursor in seen or len(seen)>MAX_CHAIN:
            raise ValueError("decision_correction_chain_budget_or_cycle")
        seen.add(cursor)

def verified_chain(con,cycle_id):
    """Verify each correction against immutable core rows and historical review.

    This is an audit projection; expired/revoked historical grants are not
    reactivated, and the terminal candidate is not certified current.
    """
    from services.fabric.msc_plan_revision import verify_registered
    from services.fabric.msc_decision_outcome_journal import read as read_outcome
    from services.fabric.msc_plan_approval import SCHEMA as REVIEW_SCHEMA
    chain=[];seen={cycle_id};cursor=cycle_id
    def native(cid):
        row=con.execute("""SELECT c.result_json,s.sequence FROM cognitive_cycles c
            JOIN cognitive_causal_sequence s ON s.operation_id=c.cycle_id AND s.operation='cycle'
            WHERE c.cycle_id=?""",(cid,)).fetchone()
        if row is None or type(row[0]) is not str or len(row[0])>8*1024*1024:
            raise ValueError("decision_correction_native_missing")
        cycle=json.loads(row[0])
        if cycle["cycle_id"]!=cid:
            raise ValueError("decision_correction_native_changed")
        revision=verify_registered(con,cycle)
        _,_,evidence=identity(cycle)
        outcome=verify_cycle_outcome(cycle)
        read_outcome(con,cid,cycle)
        return revision,evidence,outcome,row[1]
    while True:
        row=con.execute("""SELECT previous_cycle_id,current_cycle_id,correction_sha256,receipt_json
            FROM cognitive_decision_corrections WHERE previous_cycle_id=?""",(cursor,)).fetchone()
        if row is None:
            return chain
        if len(chain)>=MAX_CHAIN:
            raise ValueError("decision_correction_chain_budget")
        receipt=read_receipt(row)
        nxt=receipt["current_cycle_id"]
        if nxt in seen:
            raise ValueError("decision_correction_chain_cycle")
        a,ae,old,aseq=native(cursor)
        b,be,fresh,bseq=native(nxt)
        expected={"previous_revision_sha256":a["revision_sha256"],"current_revision_sha256":b["revision_sha256"],
            "previous_native_evidence_sha256":ae,"current_native_evidence_sha256":be,
            "previous_outcome_sha256":old["receipt_sha256"],"current_outcome_sha256":fresh["receipt_sha256"],
            "previous_sequence":aseq,"current_sequence":bseq,"scope_sha256":a["scope_sha256"],
            "objective_sha256":a["objective_sha256"]}
        changes=sorted(k for k,v in {"native_evidence_changed":ae!=be,
            "plan_graph_changed":a["graph_sha256"]!=b["graph_sha256"],
            "review_disposition_changed":old["outcome"]!=fresh["outcome"]}.items() if v)
        if (any(receipt.get(k)!=v for k,v in expected.items()) or receipt["changed_material"]!=changes
            or a["scope_sha256"]!=b["scope_sha256"] or a["objective_sha256"]!=b["objective_sha256"]):
            raise ValueError("decision_correction_native_binding_changed")
        reviews=con.execute("SELECT receipt_json FROM cognitive_plan_review_approvals WHERE cycle_id=? AND revision_sha256=? LIMIT 65",
            (nxt,b["revision_sha256"])).fetchall()
        if len(reviews)>64:
            raise ValueError("decision_correction_review_budget")
        matches=[]
        for (raw,) in reviews:
            review=json.loads(raw)
            if review.get("receipt_sha256")==receipt["review_receipt_sha256"]:
                if (review.get("schema")!=REVIEW_SCHEMA or review.get("cycle_id")!=nxt
                    or review.get("revision_sha256")!=b["revision_sha256"] or review.get("scope_sha256")!=b["scope_sha256"]
                    or review.get("receipt_sha256")!=digest({k:v for k,v in review.items() if k!="receipt_sha256"})
                    or review.get("operator_review_attested") is not True or review.get("execution_approval") is not False
                    or review.get("execution_allowed") is not False or review.get("grants_authority") is not False):
                    raise ValueError("decision_correction_review_changed")
                matches.append(review)
        if len(matches)!=1:
            raise ValueError("decision_correction_review_missing")
        verify_invalidations(con,receipt)
        chain.append(receipt);seen.add(nxt);cursor=nxt

def current_chain_status(con,cycle_id):
    root=chain_root(con,cycle_id)
    chain=verified_chain(con,root)
    if any(r["previous_cycle_id"]==cycle_id for r in chain):
        return "corrected"
    if root!=cycle_id and (not chain or chain[-1]["current_cycle_id"]!=cycle_id):
        raise ValueError("decision_correction_terminal_binding_changed")
    return "not_corrected"

def require_current_chain(con,cycle_id):
    require_not_corrected(con,cycle_id)
    if current_chain_status(con,cycle_id)!="not_corrected":
        raise PermissionError("decision_revision_corrected")

def record(con,previous,new,review,reason,*,previous_sequence,new_sequence,now):
    if not con.in_transaction:
        raise RuntimeError("decision_correction_transaction_required")
    con.execute("SAVEPOINT decision_correction")
    try:
        result=_record(con,previous,new,review,reason,previous_sequence=previous_sequence,new_sequence=new_sequence,now=now)
        verify_invalidations(con,result)
    except BaseException:
        con.execute("ROLLBACK TO decision_correction")
        con.execute("RELEASE decision_correction")
        raise
    con.execute("RELEASE decision_correction")
    return result

def _record(con,previous,new,review,reason,*,previous_sequence,new_sequence,now):
    if type(reason) is not str or reason not in REASONS:
        raise ValueError("invalid_decision_correction_reason")
    a,_,ae=identity(previous)
    b,_,be=identity(new)
    old=verify_cycle_outcome(previous)
    fresh=verify_cycle_outcome(new)
    if (type(previous_sequence) is not int or type(new_sequence) is not int
        or not 0<previous_sequence<new_sequence or a["cycle_id"]==b["cycle_id"]
        or a["scope_sha256"]!=b["scope_sha256"] or a["objective_sha256"]!=b["objective_sha256"]
        or review["cycle_id"]!=b["cycle_id"] or review["revision_sha256"]!=b["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False):
        raise PermissionError("decision_correction_binding_denied")
    changes={"native_evidence_changed":ae!=be,"plan_graph_changed":a["graph_sha256"]!=b["graph_sha256"],
             "review_disposition_changed":old["outcome"]!=fresh["outcome"]}
    if not changes[reason]:
        raise ValueError("decision_correction_reason_unsupported")
    incoming=con.execute("SELECT previous_cycle_id,current_cycle_id,correction_sha256,receipt_json FROM cognitive_decision_corrections WHERE current_cycle_id=?",(a["cycle_id"],)).fetchone()
    if incoming:
        parent=read_receipt(incoming)
        if (parent["current_sequence"]!=previous_sequence or parent.get("current_revision_sha256")!=a["revision_sha256"]
            or parent.get("current_native_evidence_sha256")!=ae or parent.get("current_outcome_sha256")!=old["receipt_sha256"]
            or parent.get("scope_sha256")!=a["scope_sha256"] or parent.get("objective_sha256")!=a["objective_sha256"]):
            raise ValueError("decision_correction_chain_binding_mismatch")
    prior=con.execute("SELECT previous_cycle_id,current_cycle_id,correction_sha256,receipt_json FROM cognitive_decision_corrections WHERE previous_cycle_id=? OR current_cycle_id=?",(a["cycle_id"],b["cycle_id"])).fetchall()
    binding={"previous_cycle_id":a["cycle_id"],"current_cycle_id":b["cycle_id"],
        "previous_revision_sha256":a["revision_sha256"],"current_revision_sha256":b["revision_sha256"],
        "previous_outcome_sha256":old["receipt_sha256"],"current_outcome_sha256":fresh["receipt_sha256"],
        "previous_native_evidence_sha256":ae,"current_native_evidence_sha256":be,
        "scope_sha256":a["scope_sha256"],"objective_sha256":a["objective_sha256"],
        "previous_sequence":previous_sequence,"current_sequence":new_sequence,
        "reason":reason,"review_receipt_sha256":review["receipt_sha256"]}
    if prior:
        if len(prior)!=1:
            raise PermissionError("decision_correction_fork")
        receipt=read_receipt(prior[0])
        if any(receipt.get(k)!=v for k,v in binding.items()):
            raise PermissionError("decision_correction_fork")
        return receipt
    require_not_corrected(con,b["cycle_id"])
    if con.execute("""SELECT 1 FROM cognitive_plan_supersessions
        WHERE previous_cycle_id IN (?,?) OR current_cycle_id=? LIMIT 1""",
        (a["cycle_id"],b["cycle_id"],b["cycle_id"])).fetchone():
        raise PermissionError("decision_correction_supersession_conflict")
    invalidated=dependent_inventory(con,a["cycle_id"])
    receipt={"schema":SCHEMA,**binding,"changed_material":sorted(k for k,v in changes.items() if v),
        "invalidated_deferred_cycle_ids":invalidated,"invalidation_scope":"transitive_wake_v2","original_outcome_rewritten":False,
        "original_rejection_erased":False,"previous_review_reusable":False,
        "fresh_review_required":True,"execution_allowed":False,"grants_authority":False}
    receipt["correction_sha256"]=digest(receipt)
    con.execute("INSERT INTO cognitive_decision_corrections VALUES(?,?,?,?,?)",
        (a["cycle_id"],b["cycle_id"],receipt["correction_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    for cid in invalidated:
        if con.execute("UPDATE cognitive_deferred_decisions SET status='superseded' WHERE cycle_id=? AND status IN ('waiting','review_requested')",(cid,)).rowcount!=1:
            raise ValueError("decision_correction_invalidation_conflict")
    return receipt
