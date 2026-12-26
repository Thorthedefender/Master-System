"""PR37-136: exact target divergence inspection; never claims an executed effect.

Compare a declared intended projection to an admitted native World Model
snapshot. The model is not an independent postcondition adapter. Missing,
stale and unauthorized targets are indistinguishable to the receipt reader.
"""
import json
import re
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_decision_scope import parse as target_contract
from services.fabric.msc_context_relevance import scope_allowed,overlap
from services.fabric.msc_plan_checkpoints import load,report_uncertain,initialize

SCHEMA="MSC-EFFECT-DIVERGENCE-1.0"
FIELD="plan_expected_effects"
HEX=re.compile(r"[0-9a-f]{64}\Z")
DDL="""CREATE TABLE IF NOT EXISTS cognitive_effect_divergences(
    cycle_id TEXT NOT NULL,step_id TEXT NOT NULL,revision_sha256 TEXT NOT NULL,
    observation_sha256 TEXT NOT NULL,receipt_json TEXT NOT NULL,created_at TEXT NOT NULL,
    PRIMARY KEY(cycle_id,step_id,observation_sha256),
    FOREIGN KEY(cycle_id,step_id) REFERENCES cognitive_plan_checkpoints(cycle_id,step_id));"""
MAX_REPORTS=128

def parse(observations,graph):
    if FIELD not in observations:
        return {}
    raw=observations[FIELD]
    targets=target_contract(observations,graph)
    if (not targets or type(raw) is not dict or set(raw)!={"schema","steps"} or raw["schema"]!=SCHEMA
        or type(raw["steps"]) is not list or not 1<=len(raw["steps"])<=32):
        raise ValueError("invalid_expected_effects")
    result={}
    for row in raw["steps"]:
        if type(row) is not dict or set(row)!={"step_id","targets"}:
            raise ValueError("invalid_expected_effect_step")
        key,items=row["step_id"],row["targets"]
        if (type(key) is not str or key in result or key not in targets["steps"]
            or type(items) is not list or not 1<=len(items)<=10):
            raise ValueError("invalid_expected_effect_step")
        expected={}
        for item in items:
            if type(item) is not dict or set(item)!={"entity_id","expected_projection_sha256"}:
                raise ValueError("invalid_expected_effect_target")
            eid,h=item["entity_id"],item["expected_projection_sha256"]
            if (type(eid) is not str or eid in expected or eid not in targets["steps"][key]
                or type(h) is not str or not HEX.fullmatch(h)):
                raise ValueError("invalid_expected_effect_target")
            expected[eid]=h
        if set(expected)!=set(targets["steps"][key]):
            raise ValueError("incomplete_expected_effect_targets")
        result[key]=expected
    if len({eid for row in result.values() for eid in row})>targets["maximum_records"]:
        raise ValueError("expected_effect_target_cap_exceeded")
    return result

def projection(row):
    return digest({k:v for k,v in row.items() if k not in ("freshness","temporal")})

def compare(expected,observed):
    if type(expected) is not dict or not 1<=len(expected)<=10 or type(observed) is not dict:
        raise ValueError("expected_effect_missing")
    if not set(observed)<=set(expected) or any(type(k) is not str or not k for k in expected):
        raise ValueError("effect_observation_target_mismatch")
    if any(type(h) is not str or not HEX.fullmatch(h) for h in [*expected.values(),*observed.values()]):
        raise ValueError("effect_projection_digest_invalid")
    rows=[]
    for key,h in sorted(expected.items()):
        actual=observed.get(key)
        status="unknown" if actual is None else "matched_projection" if actual==h else "diverged"
        rows.append({"target_sha256":digest(key),"expected_projection_sha256":h,
                     "observed_projection_sha256":actual,"status":status})
    statuses={r["status"] for r in rows}
    return {"targets":rows,"status":"diverged" if "diverged" in statuses else "unknown" if "unknown" in statuses else "matched_projection_only",
            "review_hold":True,"postcondition_verified":False,"execution_confirmed":False,
            "execution_allowed":False,"grants_authority":False}

def native_observations(engine,cycle,expected):
    # Exact bounded native snapshot; do not read unrelated record fields.
    # Only originally retained admitted target IDs may be compared.
    retained={r["entity_id"] for r in cycle["world_context"]["relevant_entities"]
        if scope_allowed(r) and overlap(cycle["goal"],r)
        and r.get("freshness",{}).get("current_evidence_eligible") is True
        and r.get("temporal",{}).get("current_context_eligible") is not False}
    if engine.world is None:
        return {},None
    targets=sorted(set(expected)&retained)
    if not targets:
        return {},None
    world=engine.world.targeted_entities(targets)
    revision=world["snapshot"]["revision"]
    if type(revision) is not int or revision<0:
        return {},None
    records={}
    seen=set()
    rows=world["entities"]
    if type(rows) is not list or len(rows)>len(targets):
        raise ValueError("effect_observation_target_inventory")
    for row in rows:
        key=row["entity_id"]
        if key not in targets or key in seen:
            raise ValueError("effect_observation_target_inventory")
        seen.add(key)
        if key in expected and key in retained and scope_allowed(row) and overlap(cycle["goal"],row) and row.get("freshness",{}).get("current_evidence_eligible") is True and row.get("temporal",{}).get("current_context_eligible") is not False:
            if key in records:
                raise ValueError("duplicate_effect_observation")
            records[key]=projection(row)
    return records,revision

def verify_observation(cycle,base,receipt):
    """Recompute the discrepancy from the immutable intended target set.
    Used on restart, not just when a new observation is written.
    """
    expected=parse(cycle["observations"],cycle["evidence"]["plan_graph"]).get(base["step_id"])
    if not expected or type(receipt) is not dict:
        raise ValueError("effect_observation_expected_missing")
    targets=receipt.get("targets")
    if type(targets) is not list or len(targets)!=len(expected):
        raise ValueError("effect_observation_inventory_invalid")
    keys={digest(k):k for k in expected}
    observed={};seen=set()
    for row in targets:
        if type(row) is not dict or row.get("target_sha256") not in keys or row["target_sha256"] in seen:
            raise ValueError("effect_observation_target_invalid")
        seen.add(row["target_sha256"])
        if row.get("observed_projection_sha256") is not None:
            observed[keys[row["target_sha256"]]]=row["observed_projection_sha256"]
    revision=receipt.get("world_revision")
    if (receipt.get("schema")!=SCHEMA or receipt.get("cycle_id")!=cycle["cycle_id"]
        or receipt.get("step_id")!=base["step_id"] or receipt.get("revision_sha256")!=base["revision_sha256"]
        or receipt.get("checkpoint_sha256")!=base["checkpoint_sha256"]
        or receipt.get("observation_sha256")!=digest({k:v for k,v in receipt.items() if k!="observation_sha256"})
        or (revision is not None and (type(revision) is not int or revision<0))
        or receipt.get("native_snapshot_available") is not (revision is not None)
        or (revision is None and observed)
        or receipt.get("independent_effect_adapter_available") is not False
        or receipt.get("automatic_progression_allowed") is not False
        or any(receipt.get(k)!=v or (type(v) is bool and receipt.get(k) is not v) for k,v in compare(expected,observed).items())):
        raise ValueError("effect_observation_receipt_invalid")
    if "source_revalidation_passed" in receipt:
        if type(receipt["source_revalidation_passed"]) is not bool or (not receipt["source_revalidation_passed"] and (observed or revision is not None)):
            raise ValueError("effect_observation_source_fence_invalid")
    return receipt

def inspect(con,engine,cycle,step_id,review,now,*,source_current=True):
    if not con.in_transaction:
        raise RuntimeError("effect_divergence_transaction_required")
    con.execute("SAVEPOINT effect_divergence_inspection")
    try:
        receipt=_inspect(con,engine,cycle,step_id,review,now,source_current=source_current)
        saved=con.execute("SELECT revision_sha256,receipt_json,created_at FROM cognitive_effect_divergences WHERE cycle_id=? AND step_id=? AND observation_sha256=?",(cycle["cycle_id"],step_id,receipt["observation_sha256"])).fetchone()
        from services.fabric.msc_plan_timing import instant
        if saved is None or saved[0]!=receipt["revision_sha256"] or json.loads(saved[1])!=receipt or instant(saved[2])>instant(now.isoformat()):
            raise ValueError("effect_divergence_postcondition")
    except BaseException:
        con.execute("ROLLBACK TO effect_divergence_inspection")
        con.execute("RELEASE effect_divergence_inspection")
        raise
    con.execute("RELEASE effect_divergence_inspection")
    return receipt

def _inspect(con,engine,cycle,step_id,review,now,*,source_current=True):
    if type(source_current) is not bool:
        raise ValueError("effect_observation_source_fence_invalid")
    rev=verify_cycle_plan_revision(cycle)
    if (review["cycle_id"]!=cycle["cycle_id"] or review["revision_sha256"]!=rev["revision_sha256"]
        or review["operator_review_attested"] is not True or review["execution_approval"] is not False
        or rev["scope_admitted"] is not True):
        raise PermissionError("effect_divergence_review_denied")
    graph=cycle["evidence"]["plan_graph"]
    expected=parse(cycle["observations"],graph).get(step_id)
    base=[r for r in load(con,cycle) or [] if r["step_id"]==step_id]
    if not expected or len(base)!=1:
        raise ValueError("effect_divergence_checkpoint_missing")
    # A stale or withdrawn source may still be recorded as uncertainty, but
    # must never be read again or disclosed through this diagnostic path.
    observed,world_revision=native_observations(engine,cycle,expected) if source_current else ({},None)
    if world_revision is None and observed:
        raise ValueError("effect_observation_revision_missing")
    if world_revision is not None and (type(world_revision) is not int or world_revision<0):
        raise ValueError("effect_observation_revision_invalid")
    comparison=compare(expected,observed)
    receipt={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"step_id":step_id,
        "revision_sha256":rev["revision_sha256"],"checkpoint_sha256":base[0]["checkpoint_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],"world_revision":world_revision,
        "native_snapshot_available":world_revision is not None,
        **comparison,"independent_effect_adapter_available":False,"automatic_progression_allowed":False}
    if not source_current:
        receipt["source_revalidation_passed"]=False
    receipt["observation_sha256"]=digest(receipt)
    verify_observation(cycle,base[0],receipt)
    # Adopt any historical checkpoint baseline before inserting a new divergence.
    # Otherwise adoption would see a new divergence without its uncertainty fence.
    initialize(con,cycle,now)
    prior=con.execute("SELECT revision_sha256,receipt_json,created_at FROM cognitive_effect_divergences WHERE cycle_id=? AND step_id=? AND observation_sha256=?",
        (cycle["cycle_id"],step_id,receipt["observation_sha256"])).fetchone()
    if prior:
        if prior[0]!=rev["revision_sha256"] or json.loads(prior[1])!=receipt:
            raise ValueError("effect_divergence_receipt_mismatch")
    else:
        if con.execute("SELECT COUNT(*) FROM cognitive_effect_divergences WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()[0]>=MAX_REPORTS:
            raise ValueError("effect_divergence_report_budget")
        con.execute("INSERT INTO cognitive_effect_divergences VALUES(?,?,?,?,?,?)",
            (cycle["cycle_id"],step_id,rev["revision_sha256"],receipt["observation_sha256"],json.dumps(receipt,sort_keys=True),now.isoformat()))
    # Even a match is not proof the step caused the observed state. Divergence
    # or missing observations explicitly mark the checkpoint uncertain.
    if comparison["status"]!="matched_projection_only":
        report_uncertain(con,cycle,step_id,now)
    from services.fabric.msc_plan_timing import instant
    saved=con.execute("SELECT created_at FROM cognitive_effect_divergences WHERE cycle_id=? AND step_id=? AND observation_sha256=?",(cycle["cycle_id"],step_id,receipt["observation_sha256"])).fetchone()
    if saved is None or instant(saved[0])!=instant(prior[2] if prior else now.isoformat()) or [r for r in load(con,cycle) or [] if r["step_id"]==step_id]!=base:
        raise ValueError("effect_divergence_timestamp_changed")
    return receipt
