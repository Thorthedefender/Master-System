"""PR37-125: immutable review rejection fingerprints, never execution authority."""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_decision_outcomes import verify_cycle_outcome
from services.fabric import msc_decision_outcome_journal as outcome_journal

SCHEMA="MSC-DECISION-REJECTION-1.0"
REASONS=frozenset({"insufficient_evidence","unsafe_scope","constraint_failure","incorrect_plan","owner_review_denial"})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_decision_rejections(
    rejection_sha256 TEXT PRIMARY KEY, cycle_id TEXT NOT NULL UNIQUE REFERENCES cognitive_cycles(cycle_id),
    proposal_sha256 TEXT NOT NULL, native_evidence_sha256 TEXT NOT NULL, receipt_json TEXT NOT NULL,
    created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_decision_rejection_fingerprint
    ON cognitive_decision_rejections(proposal_sha256,native_evidence_sha256);"""

def identity(cycle):
    revision=verify_cycle_plan_revision(cycle)
    if not revision["declared"] or revision["scope_admitted"] is not True:
        raise PermissionError("rejection_scope_denied")
    # Stable graph identity excludes per-run IDs, scores, caller-only facts,
    # expiry extensions and changed presentation of the same plan.
    proposal=digest({k:revision[k] for k in ("scope_sha256","objective_sha256","graph_sha256")})
    source=cycle["evidence"]["source_dependencies"]
    rows=source["dependencies"]
    if type(rows) is not list or len(rows)>30:
        raise ValueError("rejection_dependency_budget")
    native={}
    for r in rows:
        key=digest([r["lane"],r["reference"]])
        if key in native:
            raise ValueError("rejection_dependency_duplicate")
        native[key]=r["projection_sha256"]
    # A global world revision alone can change for an unrelated insertion.
    # Only retained individual projections and the rule projection count here.
    native["rule_revision"]=source["rule_revision"]
    return revision,proposal,digest(native)

def validate_row(row):
    receipt=json.loads(row[3])
    if (receipt.get("schema")!=SCHEMA or receipt.get("rejection_sha256")!=row[0]
        or receipt.get("proposal_sha256")!=row[1] or receipt.get("native_evidence_sha256")!=row[2]
        or receipt["rejection_sha256"]!=digest({k:v for k,v in receipt.items() if k!="rejection_sha256"})
        or receipt.get("execution_allowed") is not False or receipt.get("grants_authority") is not False
        or receipt.get("cycle_id")!=row[4] or receipt.get("review_disposition")!="denied"
        or receipt.get("changed_native_evidence_required") is not True):
        raise ValueError("decision_rejection_receipt_mismatch")
    return receipt

def matching(con,cycle):
    _,proposal,native=identity(cycle)
    row=con.execute("""SELECT rejection_sha256,proposal_sha256,native_evidence_sha256,receipt_json,cycle_id
        FROM cognitive_decision_rejections WHERE proposal_sha256=? AND native_evidence_sha256=?
        ORDER BY rejection_sha256 LIMIT 1""",(proposal,native)).fetchone()
    return validate_row(row) if row else None

def require_not_rejected(con,cycle):
    if matching(con,cycle) is not None:
        raise PermissionError("decision_rejected_unchanged_native_evidence")

def record(con,cycle,review,reason,now):
    if type(reason) is not str or reason not in REASONS:
        raise ValueError("invalid_decision_rejection_reason")
    revision,proposal,native=identity(cycle)
    outcome=verify_cycle_outcome(cycle)
    if (review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=revision["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False):
        raise PermissionError("decision_rejection_review_denied")
    receipt={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":revision["revision_sha256"],
        "proposal_sha256":proposal,"native_evidence_sha256":native,
        "original_outcome_sha256":outcome["receipt_sha256"],"review_receipt_sha256":review["receipt_sha256"],
        "reason":reason,"review_disposition":"denied","original_outcome_rewritten":False,
        "changed_native_evidence_required":True,"execution_allowed":False,"grants_authority":False}
    receipt["rejection_sha256"]=digest(receipt)
    row=con.execute("SELECT rejection_sha256,proposal_sha256,native_evidence_sha256,receipt_json,cycle_id FROM cognitive_decision_rejections WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
    if row:
        if validate_row(row)!=receipt:
            raise PermissionError("decision_rejection_already_recorded")
    else:
        con.execute("INSERT INTO cognitive_decision_rejections VALUES(?,?,?,?,?,?)",
            (receipt["rejection_sha256"],cycle["cycle_id"],proposal,native,json.dumps(receipt,sort_keys=True),now.isoformat()))
    outcome_journal.append_review_denial(con,cycle,receipt)
    con.execute("UPDATE cognitive_deferred_decisions SET status='superseded' WHERE status IN ('waiting','review_requested') AND (cycle_id=? OR (CASE WHEN json_valid(wake_json) THEN json_extract(wake_json,'$.new_cycle_id') END)=?)",(cycle["cycle_id"],cycle["cycle_id"]))
    return receipt
