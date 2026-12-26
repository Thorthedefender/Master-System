"""PR37-122: fail-closed, non-dispatching native execution preflight."""
from contextlib import closing
import sqlite3
import stat
import time
from pathlib import Path
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_revision import require_pinned_revision
from services.fabric.msc_decision_scope import verify_cycle_scope
from services.fabric.msc_source_dependencies import verify_current_cycle
from services.fabric.msc_context_manifest import ContextHold
from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_cross_store_snapshot import store_available

SCHEMA="MSC-EXECUTION-PRECONDITIONS-1.0"
CORE=(("brain",None),("memory_v2","memory"),("world_model","world"),("logic","logic"),("fabric","fabric"))
CORE_TABLES={
    "brain":(("cognitive_cycles","cycle_id,result_json"),("cognitive_feedback","feedback_id,cycle_id")),
    "memory_v2":(("memories","memory_id,content,status"),("memory_links","source_id")),
    "world_model":(("world_entities","entity_id,state_json"),("world_snapshot_revision","singleton,revision"),("world_events","event_id,event_type")),
    "logic":(("logic_rules","rule_id,when_json,then_json"),("logic_evaluations","evaluation_id")),
    "fabric":(("fabric_nodes","fabric_id"),("fabric_edges","source,target"),("fabric_memories","memory_id,content"))}
HOLDS=("constraint_verification","plan_feasibility","plan_impact","plan_risk","plan_rollback",
       "decision_scope","evidence_sufficiency","plan_resources","plan_optimization","plan_timing","goal_arbitration","plan_branches","parallel_plan","deadline_feasibility","planning_horizon","completion_aggregation")

def core_health(engine):
    """Read-only bounded connectivity probes, not a claim of full host health."""
    result={}
    for name,attr in CORE:
        obj=engine if attr is None else getattr(engine,attr,None)
        path=getattr(obj,"db_path",None)
        try:
            if not store_available(name) or path is None:
                raise OSError("store unavailable")
            path=Path(path)
            before=path.stat()
            if path.is_symlink() or not stat.S_ISREG(before.st_mode) or before.st_nlink!=1:
                raise OSError("store path aliased")
            uri=path.resolve().as_uri()+"?mode=ro"
            deadline=time.monotonic()+.5
            with closing(sqlite3.connect(uri,uri=True,timeout=.25)) as con:
                con.execute("PRAGMA query_only=ON")
                con.set_progress_handler(lambda:int(time.monotonic()>=deadline),1000)
                con.execute("BEGIN")
                for table,columns in CORE_TABLES[name]:
                    schema=con.execute("SELECT type FROM sqlite_master WHERE name=?",(table,)).fetchone()
                    if schema is None or schema[0]!="table":
                        raise ValueError("native probe table unavailable")
                    # Validate schema and bounded row access, without retaining contents.
                    con.execute("SELECT "+",".join("typeof("+c+")" for c in columns.split(","))+" FROM "+table+" LIMIT 1").fetchone()
                after=path.stat()
                if (before.st_dev,before.st_ino)!=(after.st_dev,after.st_ino) or time.monotonic()>=deadline:
                    raise ValueError("native probe path or budget changed")
            result[name]=True
        except (OSError,sqlite3.Error,ValueError):
            result[name]=False
    return result

def assess(engine,cycle,expected_revision,review,*,superseded):
    # This entrypoint has no executor, token issuance, or operation callback.
    pin=require_pinned_revision(cycle,expected_revision)
    ev=cycle["evidence"]
    blockers={"execution_grant_missing","atomic_native_dispatch_adapter_missing"}
    if superseded is not False:
        blockers.add("revision_superseded_or_unknown")
    if (type(review) is not dict or review.get("cycle_id")!=cycle["cycle_id"]
        or review.get("revision_sha256")!=expected_revision
        or review.get("operator_review_attested") is not True
        or review.get("execution_approval") is not False):
        blockers.add("current_review_attestation_missing")
    for name in HOLDS:
        value=ev.get(name)
        if type(value) is not dict or value.get("review_hold") is not False:
            blockers.add(name+"_held")
    if ev.get("missing_information",{}).get("prerequisites_unresolved") is not False:
        blockers.add("prerequisites_unresolved")
    if ev.get("abstention",{}).get("candidate_review_permitted") is not True:
        blockers.add("abstention_held")
    health=core_health(engine)
    if set(health)!={name for name,_ in CORE} or not all(v is True for v in health.values()):
        blockers.add("core_store_probe_failed")
    source_current=False
    try:
        verify_current_cycle(engine,cycle)
        source_current=True
    except (ContextHold,ValueError,KeyError,TypeError,OSError,sqlite3.Error):
        blockers.add("retained_source_revalidation_failed")
    scope=verify_cycle_scope(cycle) if "decision_scope" in ev else None
    if scope is None or scope.get("complete_inventory_verified") is not True:
        blockers.add("affected_set_not_verified")
    graph=ev["plan_graph"]
    capabilities=[]
    for step in graph["steps"]:
        cap=REGISTRY.by_id.get(step["capability_id"])
        matched=cap is not None and cap.lifecycle=="active" and cap.revision==step["capability_revision"]
        capabilities.append({"step_id":step["id"],"catalog_revision_matched":matched})
        if not matched:
            blockers.add("capability_binding_changed_or_unknown")
    if not graph["declared"]:
        blockers.add("explicit_plan_missing")
    result={"schema":SCHEMA,"cycle_id":cycle["cycle_id"],"revision_sha256":pin["revision_sha256"],
        "review_receipt_sha256":review.get("receipt_sha256") if type(review) is dict else None,
        "superseded":superseded,"retained_sources_current_at_check":source_current,
        "core_read_probes":health,"capability_checks":capabilities,"blockers":sorted(blockers),
        "disposition":"held","actual_execution_grant_verified":False,
        "cross_store_atomic":False,"host_health_verified":False,"dispatch_performed":False,
        "execution_allowed":False,"grants_authority":False}
    return {**result,"precondition_sha256":digest(result)}

def check_same_store_fence(con,engine,cycle,review,now):
    """Same-transaction native review preflight, no external operation callback.

    The outer caller owns a SQLite BEGIN IMMEDIATE and authenticates the
    current operator grant. Cross-store sources are read freshly but not
    atomically locked, and cannot confer dispatch authority.
    """
    from services.fabric import msc_plan_revision as ledger
    from services.fabric.msc_plan_approval import store_or_check
    from services.fabric import msc_plan_cancellation as cancellations
    from services.fabric import msc_plan_pause as pauses
    from services.fabric import msc_decision_rejections as rejections
    from services.fabric import msc_decision_corrections as corrections
    from services.fabric.msc_decision_validity import require_current
    from services.fabric.msc_decision_scope import recheck_live
    if not con.in_transaction:
        raise RuntimeError("execution_preflight_transaction_required")
    stored=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",
        (cycle["cycle_id"],)).fetchone()
    if stored is None or __import__("json").loads(stored[0])!=cycle:
        raise ValueError("execution_preflight_original_cycle_changed")
    rev=ledger.verify_registered(con,cycle)
    if (review.get("cycle_id")!=cycle["cycle_id"]
        or review.get("revision_sha256")!=rev["revision_sha256"]
        or review.get("execution_approval") is not False):
        raise PermissionError("execution_preflight_review_binding_changed")
    store_or_check(con,review,record=False,now=now)
    cancellations.require_active(con,cycle["cycle_id"])
    pauses.require_unpaused(con,cycle["cycle_id"])
    corrections.require_not_corrected(con,cycle["cycle_id"])
    rejections.require_not_rejected(con,cycle)
    require_current(cycle,now)
    if con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",
        (cycle["cycle_id"],)).fetchone():
        raise PermissionError("execution_preflight_revision_superseded")
    verify_current_cycle(engine,cycle)
    scope=recheck_live(engine,cycle)
    report=assess(engine,cycle,rev["revision_sha256"],review,superseded=False)
    # Recheck the same-store lifecycle and native scope after potentially
    # slow health probes. The caller still owns the transaction and must
    # reauthenticate at its final wall clock.
    ledger.verify_registered(con,cycle)
    cancellations.require_active(con,cycle["cycle_id"])
    pauses.require_unpaused(con,cycle["cycle_id"])
    corrections.require_not_corrected(con,cycle["cycle_id"])
    rejections.require_not_rejected(con,cycle)
    store_or_check(con,review,record=False,now=now)
    verify_current_cycle(engine,cycle)
    if recheck_live(engine,cycle)!=scope:
        raise PermissionError("execution_preflight_live_scope_changed")
    verify_current_cycle(engine,cycle)
    ledger.verify_registered(con,cycle)
    cancellations.require_active(con,cycle["cycle_id"])
    pauses.require_unpaused(con,cycle["cycle_id"])
    corrections.require_not_corrected(con,cycle["cycle_id"])
    rejections.require_not_rejected(con,cycle)
    require_current(cycle,now)
    store_or_check(con,review,record=False,now=now)
    final=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
    if final!=stored or con.execute("SELECT 1 FROM cognitive_plan_supersessions WHERE previous_cycle_id=?",(cycle["cycle_id"],)).fetchone():
        raise PermissionError("execution_preflight_cycle_fence_changed")
    receipt={"schema":"MSC-NATIVE-EXECUTION-PREFLIGHT-1.0",
        "cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "review_receipt_sha256":review["receipt_sha256"],
        "preconditions_sha256":report["precondition_sha256"],
        "live_scope_recheck_sha256":digest(scope),
        "local_immediate_transaction_checked":True,
        "external_sources_atomically_locked":False,
        "execution_grant_authenticated":False,
        "dispatch_callback_available":False,
        "decision":"held","execution_allowed":False,"grants_authority":False}
    return {**receipt,"fence_sha256":digest(receipt),"preflight":report,"live_scope":scope}
