"""PR37-144: bounded age-aware review nomination, never execution scheduling."""
import json
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_timing import instant
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric import msc_owner_objective_priority as owner_priority

SCHEMA="MSC-PLANNING-FAIRNESS-1.0"
MAX_BATCH=32
AGE_SECONDS=60
SAFETY=frozenset({"constraint","conflict","context_authority","plan_risk","plan_rollback","decision_scope","completion_aggregation"})
DDL="""CREATE TABLE IF NOT EXISTS cognitive_fair_review_nominations(
    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_id TEXT NOT NULL UNIQUE REFERENCES cognitive_cycles(cycle_id),
    revision_sha256 TEXT NOT NULL, project_sha256 TEXT NOT NULL,
    receipt_json TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_fair_review_project ON cognitive_fair_review_nominations(project_sha256,sequence);"""

def candidate(cycle,review,created_at,sequence,now,*,environ=None):
    rev=verify_cycle_plan_revision(cycle)
    if (not rev["declared"] or rev["scope_admitted"] is not True
        or review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=rev["revision_sha256"]
        or review["scope_sha256"]!=rev["scope_sha256"] or review["operator_review_attested"] is not True
        or review["execution_approval"] is not False):
        raise PermissionError("fair_review_binding_denied")
    start=instant(created_at)
    if start>now or type(sequence) is not int or sequence<1:
        raise ValueError("fair_review_creation_invalid")
    ev=cycle["evidence"]
    categories={r["category"] for r in ev["missing_information"]["checklist"]}
    # Safety work here means remediation review, never activation of risky work.
    tier=0 if categories & SAFETY else 2 if categories else 1
    return {"cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "project_sha256":digest(cycle["runtime_context"]["project"]),
        "scope_sha256":rev["scope_sha256"],"review_receipt_sha256":review["receipt_sha256"],
        "sequence":sequence,"base_tier":tier,
        "aged":(now-start).total_seconds()>=AGE_SECONDS,
        "owner_priority":owner_priority.classify(cycle,rev,review,now,environ=environ)}

CANDIDATE_FIELDS={"cycle_id","revision_sha256","project_sha256","scope_sha256","review_receipt_sha256","sequence","base_tier","aged"}

def validate_batch(rows):
    if type(rows) is not list or len(rows)>MAX_BATCH:
        raise ValueError("fair_review_batch_invalid")
    for r in rows:
        if (type(r) is not dict or set(r) not in (CANDIDATE_FIELDS,CANDIDATE_FIELDS|{"owner_priority"})
            or any(type(r[k]) is not str or not r[k] or len(r[k])>160 for k in ("cycle_id","revision_sha256","project_sha256","scope_sha256","review_receipt_sha256"))
            or type(r["sequence"]) is not int or r["sequence"]<1 or type(r["base_tier"]) is not int
            or r["base_tier"] not in (0,1,2,3) or type(r["aged"]) is not bool):
            raise ValueError("fair_review_candidate_invalid")
        if "owner_priority" in r:
            owner_priority.verify(r["owner_priority"])
    if len({"owner_priority" in r for r in rows})>1:
        raise ValueError("fair_review_priority_versions_mixed")
    if len({r["owner_priority"]["policy_sha256"] for r in rows if "owner_priority" in r})>1:
        raise ValueError("fair_review_priority_policy_snapshots_mixed")
    if len({r["cycle_id"] for r in rows})!=len(rows) or len({r["sequence"] for r in rows})!=len(rows):
        raise ValueError("fair_review_batch_invalid")

def choose(rows,last_served):
    """Tier zero is strict; native aged discretionary work competes in tier two.
    Within a tier, prefer the least recently nominated admitted project, then
    oldest native causal sequence. No ineligible or blocked execution is made eligible.
    """
    validate_batch(rows)
    if type(last_served) is not dict or any(type(k) is not str or not 1<=len(k)<=256 or type(v) is not int or v<0 for k,v in last_served.items()):
        raise ValueError("fair_review_service_history_invalid")
    if not rows:
        return None
    def rank(r):
        tier=r["base_tier"]
        if type(tier) is not int or tier not in (0,1,2,3) or type(r["aged"]) is not bool:
            raise ValueError("fair_review_tier_invalid")
        if "owner_priority" in r:
            tier=r["owner_priority"]["tier"]
            # Aging never displaces an authenticated owner objective or safety.
            effective=2 if tier==3 and r["aged"] else tier
        else:
            # Retain the historical comparator for old internal callers/tests.
            effective=1 if tier>1 and r["aged"] else tier
        return (effective,last_served.get(r["project_sha256"],0),r["sequence"],r["cycle_id"])
    return min(rows,key=rank)

def verify_saved(row):
    seq,cid,revision,project,raw=row
    r=json.loads(raw)
    if (type(seq) is not int or seq<1 or type(r) is not dict or r.get("schema")!=SCHEMA or (r.get("cycle_id"),r.get("revision_sha256"),r.get("project_sha256"))!=(cid,revision,project)
        or r.get("nomination_sha256")!=digest({k:v for k,v in r.items() if k!="nomination_sha256"})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
        or r.get("status")!="review_nominated" or r.get("actual_service_verified") is not False
        or r.get("safety_priority_preserved") is not True or r.get("age_threshold_seconds")!=AGE_SECONDS
        or type(r.get("eligible_batch_count")) is not int or not 1<=r["eligible_batch_count"]<=MAX_BATCH):
        raise ValueError("fair_review_receipt_mismatch")
    fields=CANDIDATE_FIELDS|({"owner_priority"} if "owner_priority" in r else set())
    validate_batch([{k:r[k] for k in fields}])
    return seq,r

def nominate(con,rows,now):
    if not con.in_transaction:
        raise RuntimeError("fair_review_transaction_required")
    validate_batch(rows)
    # Native nomination timestamps are server-owned. A regressed clock
    # must not make an older candidate appear newly aged or newly served.
    instant(now.isoformat())
    history=con.execute("SELECT sequence,cycle_id,revision_sha256,project_sha256,receipt_json,created_at FROM cognitive_fair_review_nominations ORDER BY sequence LIMIT 4097").fetchall()
    if len(history)>4096:
        raise PermissionError("fair_review_history_capacity")
    seen_sequences=set()
    last_at=None
    for row in history:
        _,receipt=verify_saved(row[:5])
        at=instant(row[5])
        if at>now or (last_at is not None and at<last_at):
            raise PermissionError("fair_review_clock_regressed")
        if receipt["sequence"] in seen_sequences:
            raise ValueError("fair_review_causal_sequence_reused")
        seen_sequences.add(receipt["sequence"])
        last_at=at
    eligible=[]
    last={}
    # Native causal sequences identify exactly one cycle across batches.
    for candidate_row in rows:
        matches=con.execute("""SELECT sequence,cycle_id,revision_sha256,project_sha256,receipt_json
            FROM cognitive_fair_review_nominations WHERE CASE WHEN json_valid(receipt_json)
            THEN json_extract(receipt_json,'$.sequence') END=? LIMIT 2""",(candidate_row["sequence"],)).fetchall()
        if len(matches)>1 or (matches and verify_saved(matches[0])[1]["cycle_id"]!=candidate_row["cycle_id"]):
            raise ValueError("fair_review_causal_sequence_reused")
    for r in rows:
        saved=con.execute("SELECT sequence,cycle_id,revision_sha256,project_sha256,receipt_json FROM cognitive_fair_review_nominations WHERE cycle_id=?",(r["cycle_id"],)).fetchone()
        if saved:
            _,receipt=verify_saved(saved)
            if any(receipt[k]!=r[k] for k in ("revision_sha256","scope_sha256","project_sha256","sequence","base_tier")):
                raise PermissionError("fair_review_revision_changed")
            continue
        project=r["project_sha256"]
        if project not in last:
            previous=con.execute("SELECT sequence,cycle_id,revision_sha256,project_sha256,receipt_json FROM cognitive_fair_review_nominations WHERE project_sha256=? ORDER BY sequence DESC LIMIT 1",(project,)).fetchone()
            last[project]=verify_saved(previous)[0] if previous else 0
        eligible.append(r)
    selected=choose(eligible,last)
    if selected is None:
        return {"schema":SCHEMA,"status":"no_new_review_nomination","execution_allowed":False,"grants_authority":False,"actual_service_verified":False}
    receipt={"schema":SCHEMA,**selected,"status":"review_nominated",
        "eligible_batch_count":len(eligible),"age_threshold_seconds":AGE_SECONDS,
        "safety_priority_preserved":True,"actual_service_verified":False,
        "execution_allowed":False,"grants_authority":False}
    receipt["nomination_sha256"]=digest(receipt)
    con.execute("SAVEPOINT fair_review_nomination")
    try:
        con.execute("INSERT INTO cognitive_fair_review_nominations(cycle_id,revision_sha256,project_sha256,receipt_json,created_at) VALUES(?,?,?,?,?)",
            (receipt["cycle_id"],receipt["revision_sha256"],receipt["project_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
        saved=con.execute("SELECT sequence,cycle_id,revision_sha256,project_sha256,receipt_json FROM cognitive_fair_review_nominations WHERE cycle_id=?",(receipt["cycle_id"],)).fetchone()
        created=con.execute("SELECT created_at FROM cognitive_fair_review_nominations WHERE cycle_id=?",(receipt["cycle_id"],)).fetchone()
        post=con.execute("SELECT sequence,cycle_id,revision_sha256,project_sha256,receipt_json,created_at FROM cognitive_fair_review_nominations ORDER BY sequence LIMIT 4098").fetchall()
        if [tuple(r) for r in post if r[1]!=receipt["cycle_id"]]!=[tuple(r) for r in history] or len(post)!=len(history)+1:
            raise ValueError("fair_review_history_changed_during_nomination")
        if saved is None or verify_saved(saved)[1]!=receipt or created is None or instant(created[0])!=instant(now.isoformat()):
            raise ValueError("fair_review_nomination_postcondition")
    except BaseException:
        con.execute("ROLLBACK TO fair_review_nomination")
        con.execute("RELEASE fair_review_nomination")
        raise
    con.execute("RELEASE fair_review_nomination")
    return receipt
