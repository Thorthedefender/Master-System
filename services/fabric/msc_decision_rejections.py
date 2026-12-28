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
    ON cognitive_decision_rejections(proposal_sha256,native_evidence_sha256);
CREATE INDEX IF NOT EXISTS idx_decision_rejection_native_evidence ON cognitive_decision_rejections(native_evidence_sha256,cycle_id);"""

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

def structural_identity(cycle):
    """Exact labeled DAG equivalence under step-ID renaming only.
    Ambiguous duplicate labels cannot establish equivalence.
    """
    graph=cycle["evidence"].get("plan_graph")
    if type(graph) is not dict or graph.get("declared") is not True:
        return None
    steps=graph["steps"]
    if type(steps) is not list or not 1<=len(steps)<=32:
        raise ValueError("rejection_structural_graph_budget")
    labels={r["id"]:digest({k:v for k,v in r.items() if k not in ("id","depends_on")}) for r in steps}
    if len(labels)!=len(steps) or len(set(labels.values()))!=len(steps):
        return None
    return digest({"entries":sorted(labels[k] for k in graph["entry_steps"]),
        "nodes":sorted([[labels[r["id"]],sorted(labels[k] for k in r["depends_on"])] for r in steps])})

MAX_EQUIVALENCE_SEARCH=4096

def graph_signature(cycle):
    graph=cycle["evidence"].get("plan_graph")
    if type(graph) is not dict or graph.get("declared") is not True:
        return None
    rows=graph["steps"]
    if type(rows) is not list or not 1<=len(rows)<=32:
        raise ValueError("rejection_structural_graph_budget")
    labels={r["id"]:digest({k:v for k,v in r.items() if k not in ("id","depends_on")}) for r in rows}
    parents={r["id"]:set(r["depends_on"]) for r in rows}
    entries=set(graph["entry_steps"])
    if (len(labels)!=len(rows) or not entries<=labels.keys()
        or any(not ds<=labels.keys() for ds in parents.values())):
        raise ValueError("rejection_structural_graph_invalid")
    children={k:set() for k in labels}
    for k,ds in parents.items():
        for d in ds:
            children[d].add(k)
    signatures={k:(labels[k],k in entries,tuple(sorted(labels[d] for d in parents[k])),
        tuple(sorted(labels[d] for d in children[k]))) for k in labels}
    return signatures,parents

def equivalent_graph(left,right,budget):
    """Exact labeled DAG isomorphism, including repeated labels.

    Search is bounded across the entire lookup. Exhaustion is a review hold,
    never a declaration that the denied graph is different.
    """
    a=graph_signature(left);b=graph_signature(right)
    if a is None or b is None:
        return False
    sa,pa=a;sb,pb=b
    if sorted(sa.values())!=sorted(sb.values()):
        return False
    options={k:sorted(j for j in sb if sb[j]==sig) for k,sig in sa.items()}
    order=sorted(sa,key=lambda k:(len(options[k]),k))
    mapping={};used=set()
    def visit(index):
        if index==len(order):
            return True
        k=order[index]
        for j in options[k]:
            budget[0]-=1
            if budget[0]<0:
                raise PermissionError("decision_rejection_equivalence_search_exhausted")
            if j in used or any((old in pa[k])!=(new in pb[j]) or (k in pa[old])!=(j in pb[new])
                                for old,new in mapping.items()):
                continue
            mapping[k]=j;used.add(j)
            if visit(index+1):
                return True
            del mapping[k];used.remove(j)
        return False
    return visit(0)

def verified_original(con,row):
    """Revalidate the retained denial and its original immutable native candidate."""
    from services.fabric.msc_plan_revision import verify_registered
    receipt=validate_row(row)
    core=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(row[4],)).fetchone()
    if core is None or type(core[0]) is not str or len(core[0])>8*1024*1024:
        raise ValueError("decision_rejection_original_missing_or_oversized")
    original=json.loads(core[0])
    old=verify_registered(con,original)
    _,old_proposal,old_native=identity(original)
    if (original["cycle_id"]!=row[4] or old_proposal!=row[1] or old_native!=row[2]
        or old["revision_sha256"]!=receipt["revision_sha256"]
        or verify_cycle_outcome(original)["receipt_sha256"]!=receipt["original_outcome_sha256"]):
        raise ValueError("decision_rejection_original_changed")
    history=outcome_journal.read(con,row[4],original)
    if history.get("current_review_outcome")!="denied":
        raise ValueError("decision_rejection_denial_missing")
    return receipt,original,old

def stable_native_identity(cycle):
    """Compare native evidence without treating elapsed sampling age as new evidence.
    Keep the original stored fingerprints intact for historic receipt verification.
    """
    source=cycle["evidence"]["source_dependencies"]
    world=cycle.get("world_context",{}).get("relevant_entities",[])
    rows={r["entity_id"]:r for r in world}
    if len(rows)!=len(world):
        raise ValueError("rejection_duplicate_world_projection")
    native={}
    for dep in source["dependencies"]:
        key=digest([dep["lane"],dep["reference"]])
        if key in native:
            raise ValueError("rejection_dependency_duplicate")
        value=dep["projection_sha256"]
        if dep["lane"]=="world" and dep["reference"] in rows:
            row=rows[dep["reference"]]
            if digest(row)!=value:
                raise ValueError("rejection_world_projection_mismatch")
            freshness=row.get("freshness")
            if type(freshness) is dict:
                value=digest({**row,"freshness":{k:v for k,v in freshness.items() if k!="age_seconds"}})
        native[key]=value
    native["rule_revision"]=source["rule_revision"]
    return digest(native)

def matching(con,cycle):
    revision,proposal,native=identity(cycle)
    row=con.execute("""SELECT rejection_sha256,proposal_sha256,native_evidence_sha256,receipt_json,cycle_id
        FROM cognitive_decision_rejections WHERE proposal_sha256=? AND native_evidence_sha256=?
        ORDER BY rejection_sha256 LIMIT 1""",(proposal,native)).fetchone()
    if row:
        return verified_original(con,row)[0]
    if graph_signature(cycle) is None:
        return None
    shape=structural_identity(cycle)
    budget=[MAX_EQUIVALENCE_SEARCH]
    # Bounded lookup of unchanged native evidence, followed by immutable
    # original-cycle verification. Do not claim general semantic equivalence.
    if cycle.get("world_context",{}).get("relevant_entities"):
        # Age-dependent historic fingerprints cannot be looked up by the current
        # native hash alone. Bound the fallback to the same admitted objective/scope.
        rows=con.execute("""SELECT r.rejection_sha256,r.proposal_sha256,r.native_evidence_sha256,r.receipt_json,r.cycle_id
            FROM cognitive_decision_rejections r LEFT JOIN cognitive_cycles c ON c.cycle_id=r.cycle_id
            WHERE r.native_evidence_sha256=? OR r.proposal_sha256=? OR
            (json_extract(c.result_json,'$.evidence.plan_revision.scope_sha256')=? AND
             json_extract(c.result_json,'$.evidence.plan_revision.objective_sha256')=?)
            ORDER BY r.cycle_id LIMIT 65""",(native,proposal,revision["scope_sha256"],revision["objective_sha256"])).fetchall()
    else:
        rows=con.execute("""SELECT rejection_sha256,proposal_sha256,native_evidence_sha256,receipt_json,cycle_id
            FROM cognitive_decision_rejections WHERE native_evidence_sha256=? ORDER BY cycle_id LIMIT 65""",(native,)).fetchall()
    stable=stable_native_identity(cycle)
    if len(rows)>64:
        raise PermissionError("decision_rejection_equivalence_budget_exceeded")
    for prior in rows:
        receipt,original,old=verified_original(con,prior)
        if (old["scope_sha256"],old["objective_sha256"])!=(revision["scope_sha256"],revision["objective_sha256"]):
            continue
        if prior[2]!=native and stable_native_identity(original)!=stable:
            continue
        if prior[1]==proposal:
            return receipt
        old_shape=structural_identity(original)
        if (shape is not None and old_shape is not None and shape==old_shape) or (
            (shape is None or old_shape is None) and equivalent_graph(cycle,original,budget)):
            return receipt
    return None

def require_candidate_admission(con,cycle):
    """Fence candidate publication, not merely subsequent review operations.

    Only explicitly scoped declared plans have rejection identities. Ordinary
    reasoning and legacy unscoped diagnostics remain outside that contract.
    The caller holds the native disposition write transaction or a read snapshot
    when validating a retained result for reuse.
    """
    if not con.in_transaction:
        raise RuntimeError("decision_rejection_transaction_required")
    revision=verify_cycle_plan_revision(cycle)
    if revision["declared"] and revision["scope_admitted"] is True:
        require_not_rejected(con,cycle)

def require_not_rejected(con,cycle):
    if matching(con,cycle) is not None:
        raise PermissionError("decision_rejected_unchanged_native_evidence")

def record(con,cycle,review,reason,now):
    if not con.in_transaction:
        raise RuntimeError("decision_rejection_transaction_required")
    con.execute("SAVEPOINT decision_rejection")
    try:
        receipt=_record(con,cycle,review,reason,now)
    except BaseException:
        con.execute("ROLLBACK TO decision_rejection")
        con.execute("RELEASE decision_rejection")
        raise
    con.execute("RELEASE decision_rejection")
    return receipt

def _record(con,cycle,review,reason,now):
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
