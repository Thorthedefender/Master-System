"""PR37-115: minimized, bounded native decision evidence journal.

Only fixed policy receipts, numeric factors and native identifiers are
journaled. Existing raw cycle/matrix stores are not retroactively redacted.
"""
import json
import re
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_decision_scoring import verify_row as verify_score
from services.fabric.msc_decision_outcomes import verify_review_row, verify_cycle_outcome
from services.fabric.msc_priority_policy import ordered

SCHEMA="MSC-DECISION-REGISTRY-1.0"
HEX=re.compile(r"[a-f0-9]{64}\Z")
UUID=re.compile(r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}\Z")
DDL="""CREATE TABLE IF NOT EXISTS decision_evidence_registry (
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    matrix_id TEXT NOT NULL UNIQUE REFERENCES decision_matrices(matrix_id),
    cycle_id TEXT NOT NULL,
    receipt_json TEXT NOT NULL,
    created_at TEXT NOT NULL)"""
INDEX="CREATE INDEX IF NOT EXISTS idx_decision_registry_cycle ON decision_evidence_registry(cycle_id,sequence)"
RECEIPTS=("decision_scoring","review_priority","decision_outcome")

def identifier(value):
    if type(value) is not str or not UUID.fullmatch(value):
        raise ValueError("invalid_decision_registry_identity")
    return value

def alternatives(rows):
    if type(rows) is not list or not 1<=len(rows)<=4:
        raise ValueError("decision_registry_candidate_budget")
    result=[]
    seen=set()
    for row in ordered(rows):
        cid=identifier(row["candidate_id"])
        if cid in seen:
            raise ValueError("duplicate_decision_registry_candidate")
        seen.add(cid)
        metrics=row["metrics"]
        if any(k not in metrics for k in RECEIPTS):
            raise ValueError("decision_registry_policy_receipt_missing")
        verify_score(row)
        verify_review_row(row)
        # All three receipts were rebuilt from fixed policy schemas by the
        # validators above; never copy titles, steps, claims or blocker text.
        result.append({"candidate_id":cid,"candidate_type":row["candidate_type"],
                       "review_state":row["review_state"],"review_score":row["review_score"],
                       **{k:metrics[k] for k in RECEIPTS}})
    return result

def build(cycle,matrix_id,rows):
    revision=verify_cycle_plan_revision(cycle)
    outcome=verify_cycle_outcome(cycle)
    receipt={"schema":SCHEMA,"matrix_id":identifier(matrix_id),
        "cycle_id":identifier(cycle["cycle_id"]),"revision_sha256":revision["revision_sha256"],
        "cycle_outcome_sha256":outcome["receipt_sha256"],
        "alternatives":alternatives(rows),"raw_inputs_included":False,
        "raw_goal_included":False,"raw_trace_included":False,"source_truth_verified":False,
        "execution_allowed":False,"grants_authority":False}
    return {**receipt,"registry_sha256":digest(receipt)}

def verify_record(receipt,rows,*,matrix_id,cycle_id,cycle=None):
    if type(receipt) is not dict or receipt.get("schema")!=SCHEMA:
        raise ValueError("invalid_decision_registry_receipt")
    material={k:v for k,v in receipt.items() if k!="registry_sha256"}
    if (receipt.get("registry_sha256")!=digest(material)
        or receipt.get("matrix_id")!=identifier(matrix_id)
        or receipt.get("cycle_id")!=identifier(cycle_id)
        or receipt.get("alternatives")!=alternatives(rows)):
        raise ValueError("decision_registry_receipt_mismatch")
    expected_keys={"schema","matrix_id","cycle_id","revision_sha256","cycle_outcome_sha256","alternatives",
                   "raw_inputs_included","raw_goal_included","raw_trace_included","source_truth_verified",
                   "execution_allowed","grants_authority","registry_sha256"}
    if set(receipt)!=expected_keys or any(receipt[k] is not False for k in (
        "raw_inputs_included","raw_goal_included","raw_trace_included","source_truth_verified","execution_allowed","grants_authority")):
        raise ValueError("invalid_decision_registry_receipt")
    if any(type(receipt[k]) is not str or not HEX.fullmatch(receipt[k]) for k in ("revision_sha256","cycle_outcome_sha256")):
        raise ValueError("invalid_decision_registry_digest")
    if cycle is not None and receipt!=build(cycle,matrix_id,rows):
        raise ValueError("decision_registry_cycle_mismatch")
    return receipt

def append(con,receipt,created_at):
    con.execute("INSERT INTO decision_evidence_registry(matrix_id,cycle_id,receipt_json,created_at) VALUES(?,?,?,?)",
                (receipt["matrix_id"],receipt["cycle_id"],json.dumps(receipt,sort_keys=True),created_at))

def matrix_rows(con,matrix_id):
    rows=con.execute("""SELECT candidate_id,candidate_type,review_state,review_score,metrics_json,blockers_json
                         FROM decision_candidates WHERE matrix_id=? LIMIT 5""",(matrix_id,)).fetchall()
    return [{"candidate_id":r[0],"candidate_type":r[1],"review_state":r[2],"review_score":r[3],
             "metrics":json.loads(r[4]),"blockers":json.loads(r[5])} for r in rows]

def page(con,cycle_id,after=0,limit=20):
    identifier(cycle_id)
    if type(after) is not int or not 0<=after<2**63 or type(limit) is not int or not 1<=limit<=50:
        raise ValueError("invalid_decision_registry_page")
    rows=con.execute("""SELECT sequence,matrix_id,cycle_id,receipt_json,created_at FROM decision_evidence_registry
                         WHERE cycle_id=? AND sequence>? ORDER BY sequence LIMIT ?""",(cycle_id,after,limit+1)).fetchall()
    items=[]
    for sequence,mid,cid,raw,created_at in rows[:limit]:
        receipt=verify_record(json.loads(raw),matrix_rows(con,mid),matrix_id=mid,cycle_id=cid)
        items.append({"sequence":sequence,"created_at":created_at,"receipt":receipt})
    return {"schema":SCHEMA,"items":items,"next_after":items[-1]["sequence"] if len(rows)>limit else None,
            "cross_store_cycle_revalidated":False,"project_isolation_verified":False,"grants_authority":False}
