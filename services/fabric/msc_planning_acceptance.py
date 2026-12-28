"""PR37-150: offline native planning-policy and SQLite lifecycle acceptance.

No production database, worker, network, credential or external effect is used.
A successful local gate is not a deployment or native execution certificate.
"""
import argparse
import hashlib
import json
import sqlite3
import tempfile
from datetime import datetime,timezone,timedelta
from pathlib import Path
from services.fabric import msc_plan_graph as graph, msc_goal_normalization as goal_policy
from services.fabric import msc_goal_decomposition as decomposition
from services.fabric import msc_plan_alternatives as alternatives, msc_plan_feasibility as feasibility
from services.fabric import msc_plan_impact as impact, msc_plan_revision as revisions
from services.fabric import msc_plan_approval as approval, msc_decision_validity as validity
from services.fabric import msc_plan_checkpoints as checkpoints, msc_plan_pause as pause
from services.fabric import msc_plan_cancellation as cancellation, msc_deferred_decisions as deferred
from services.fabric import msc_resource_reservations as reservations, msc_selective_replanning as replan
from services.fabric import msc_completion_aggregation as completion, msc_decision_outcomes as outcomes
from services.fabric import msc_decision_idempotency as operations, msc_local_postconditions as postconditions
from services.fabric import msc_decision_rejections as rejections, msc_decision_corrections as corrections
from services.fabric import msc_decision_timeline as timeline
from services.fabric import msc_decision_outcome_journal as outcome_journal
from services.fabric import msc_source_withdrawal as withdrawal
from services.fabric import msc_decision_feedback as feedback
from services.fabric.msc_world_model import WorldModelStore
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-PLANNING-ACCEPTANCE-1.0"
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
TOKEN="synthetic-local-test-only-"+"x"*32
CASES=("graph_and_candidate_hold","grant_and_local_postcondition","pause_resume_and_stale_pin",
       "selective_replan","deferred_review_wake","restart_uncertainty_and_no_retry",
       "cancel_fences_and_queue_cleanup","synthetic_completion_boundary","rollback_atomicity",
       "redacted_timeline_hold","revoked_grant_denial","database_integrity",
       "native_world_target_snapshot","withdrawal_timeline_fence","feedback_quarantine_inventory","atomic_pause_write_failure",
       "native_rejection_publication_fence","native_correction_chain_and_transitive_invalidation",
       "transitive_cancellation_restart","atomic_finalizer_failure")

def require(condition):
    if condition is not True:
        raise AssertionError("planning_acceptance_assertion_failed")

def denies(fn,expected=PermissionError):
    try:
        fn()
    except expected:
        return True
    raise AssertionError("planning_acceptance_expected_denial_missing")

def fixture(cid,changed=False):
    goal="Assess evidence"
    def step(key,deps,required):
        return {"id":key,"goal_ref":"root","required":required,"depends_on":deps,
            "capability_id":None,"capability_revision":None,"cost_ref":key+"_cost","risk_ref":key+"_risk"}
    o={"goal_contract":{"schema":goal_policy.SCHEMA,"outcome":goal,"scope":"legacy-shared",
        "effect":"read_only","permission":"review_only","completion_checks":[{"fact":"ready","op":"eq","value":True}]},
        "ready":True,"plan_graph":{"schema":graph.SCHEMA,"entry_steps":["a","c"] if changed else ["a"],
        "steps":[step("a",[],True),step("b",["a"],True),step("c",[] if changed else ["b"],False)]}}
    for k in ("a","b","c"):
        o[k+"_cost"]={"value":"1","unit":"USD"}
        o[k+"_risk"]="low"
    facts={k:v for k,v in o.items() if k not in ("goal_contract","plan_graph")}
    args=(goal,o,[],True)
    source={"dependencies":[{"lane":"world","reference":"synthetic-source","projection_sha256":digest("new" if changed else "old")}],
            "world_revision":2 if changed else 1,"rule_revision":"synthetic"}
    ev={"plan_graph":graph.validate(*args),"plan_alternatives":alternatives.generate(*args,facts),
        "plan_feasibility":feasibility.assess(*args,facts),"plan_impact":impact.preview(*args,facts),
        "normalized_goal":goal_policy.assess(*args,facts),"goal_decomposition":decomposition.assess(*args,facts),
        "source_dependencies":source,"decision_validity":validity.assess(*args,NOW.isoformat(),source),
        "missing_information":{"prerequisites_unresolved":True},"abstention":{"candidate_review_permitted":False},
        "evidence_sufficiency":{"review_hold":True}}
    c={"cycle_id":cid,"goal":goal,"observations":o,"constraints":[],"candidate_plan":["Review evidence"],
        "runtime_context":{"project":"legacy-shared","principal":"unattributed-local","policy_revision":"synthetic","run_id":"run-"+cid},
        "context_manifest":{"scope_admission_checked":True},"contradiction_graph":{"count":0},
        "action":{"status":"candidate_only","requires_human_approval":True,"may_execute":False,"external_execution_performed":False},
        "evidence":ev}
    ev["decision_outcome"]=outcomes.cycle_outcome(c)
    ev["completion_aggregation"]=completion.from_evidence(ev)
    ev["plan_revision"]=revisions.snapshot(c)
    return c

def connect(path):
    from services.storage.msc_sqlite import durable_connect
    return durable_connect(path)

def init(path,cycles):
    with connect(path) as con:
        con.executescript("""CREATE TABLE cognitive_cycles(cycle_id TEXT PRIMARY KEY,result_json TEXT NOT NULL);
        CREATE TABLE cognitive_causal_sequence(sequence INTEGER PRIMARY KEY AUTOINCREMENT,operation_id TEXT UNIQUE,operation TEXT,parent_cycle_id TEXT);
        CREATE TABLE cognitive_plan_supersessions(previous_cycle_id TEXT PRIMARY KEY,current_cycle_id TEXT UNIQUE,
            supersession_sha256 TEXT UNIQUE,receipt_json TEXT,created_at TEXT);""")
        for ddl in (approval.DDL,approval.REVOCATIONS_DDL,deferred.DDL,rejections.DDL,corrections.DDL,checkpoints.DDL,
                    reservations.DDL,operations.DDL,postconditions.DDL,cancellation.DDL,pause.DDL,withdrawal.DDL,feedback.DDL,
                    revisions.DDL,outcome_journal.DDL):
            con.executescript(ddl)
        con.executemany("INSERT INTO cognitive_cycles VALUES(?,?)",[(c["cycle_id"],json.dumps(c,sort_keys=True)) for c in cycles])
        for c in cycles:
            con.execute("INSERT INTO cognitive_causal_sequence(operation_id,operation) VALUES(?,'cycle')",(c["cycle_id"],))
            withdrawal.register(con,c["cycle_id"],withdrawal.manifest(c["evidence"]["source_dependencies"]))
            revisions.register(con,c)
            outcome_journal.append_original(con,c)
    con.close()

def authorize(c,now=NOW):
    r=c["evidence"]["plan_revision"]
    body={"cycle_id":c["cycle_id"],"project":"legacy-shared","scope_sha256":r["scope_sha256"],
          "revision_sha256":r["revision_sha256"],"action":approval.ACTION}
    grant={**body,"grant_id":"grant-"+c["cycle_id"],"reviewer":"synthetic-operator",
        "token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),"expires_at":(NOW+timedelta(minutes=5)).isoformat()}
    env={approval.ENV:json.dumps([grant])}
    headers={"Authorization":"Bearer "+TOKEN}
    receipt=approval.review_receipt(c,approval.authorize(headers,body,environ=env,now=now))
    return receipt,headers,body,env

def run():
    old,new=fixture("old"),fixture("new",True)
    rev,headers,body,env=authorize(old)
    fresh,_,_,_=authorize(new)
    results=[]
    def stage(name,fn):
        try:
            fn()
        except Exception as exc:
            # Fixed exception category only, not raw receipt, token, SQL or input.
            results.append({"case":name,"passed":False,"failure_type":type(exc).__name__})
        else:
            results.append({"case":name,"passed":True,"failure_type":None})
    with tempfile.TemporaryDirectory(prefix="msc-planning-acceptance-") as tmp:
        path=Path(tmp)/"local.sqlite3"
        init(path,[old,new])
        con=connect(path)
        def transaction(fn):
            with con:
                con.execute("BEGIN IMMEDIATE")
                fn()
        def graph_case():
            require(old["evidence"]["plan_graph"]["required_closure"]==["a","b"])
            require(old["evidence"]["plan_feasibility"]["review_hold"] is True)
            require(outcomes.verify_cycle_outcome(old)["success_verified"] is False)
        stage(CASES[0],graph_case)
        def grant_case():
            require(denies(lambda:approval.authorize(headers,body,environ={},now=NOW)))
            require(denies(lambda:approval.authorize(headers,body,environ=env,now=NOW+timedelta(minutes=5))))
            binding=operations.bind("synthetic-review-operation","record_plan_review",rev,{})
            def work():
                approval.store_or_check(con,rev,record=True,now=NOW)
                approval.store_or_check(con,fresh,record=True,now=NOW)
                op=operations.record(con,binding,rev,NOW)
                check=postconditions.require_verified(con,binding,old,rev,NOW)
                require(check["local_postcondition_verified"] is True)
                require(check["external_effect_verified"] is False)
                require(operations.lookup(con,binding)==op)
            transaction(work)
        stage(CASES[1],grant_case)
        def pause_case():
            def work():
                p=pause.pause(con,old,rev,NOW)
                require(denies(lambda:pause.require_unpaused(con,"old")))
                require(denies(lambda:pause.resume(con,old,rev,"wrong",NOW)))
                require(pause.resume(con,old,rev,p["pause_sha256"],NOW)["external_execution_resumed"] is False)
                pause.require_unpaused(con,"old")
            transaction(work)
        stage(CASES[2],pause_case)
        def replan_case():
            def work():
                r=replan.checked(con,old,new)
                require(r["changed_steps"]==["c"])
                require(r["fresh_review_required"] is True)
                require(r["automatic_retry_allowed"] is False)
            transaction(work)
        stage(CASES[3],replan_case)
        def deferred_case():
            def work():
                require(deferred.enqueue(con,old,rev,NOW)["status"]=="waiting")
                r=deferred.wake(con,"old",new,fresh,NOW)
                require(r["status"]=="review_requested")
                require(r["execution_allowed"] is False)
                require(deferred.wake(con,"old",new,fresh,NOW)["duplicate"] is True)
            transaction(work)
        stage(CASES[4],deferred_case)
        def restart_case():
            nonlocal con
            def work():
                checkpoints.initialize(con,old,NOW)
                checkpoints.report_uncertain(con,old,"a",NOW)
            transaction(work)
            con.close()
            con=connect(path)
            r=checkpoints.recovery(con,old)
            require(r["reconciliation_held_steps"]==["a","b","c"])
            require(r["verified_completed_steps"]==[])
            require(r["automatic_retry_allowed"] is False)
            def paused_work():
                require(denies(lambda:replan.checked(con,old,new)))
                p=pause.pause(con,old,rev,NOW)
                require(denies(lambda:pause.resume(con,old,rev,p["pause_sha256"],NOW)))
            transaction(paused_work)
        stage(CASES[5],restart_case)
        def cancel_case():
            def work():
                r=cancellation.cancel(con,old,rev,"operator_cancelled",NOW)
                require(r["reported_uncertain_steps"]==["a"])
                require(r["external_effects_reversed"] is False)
                require(con.execute("SELECT status FROM cognitive_deferred_decisions WHERE cycle_id='old'").fetchone()[0]=="superseded")
                require(denies(lambda:cancellation.require_active(con,"old")))
                require(denies(lambda:pause.pause(con,old,rev,NOW)))
            transaction(work)
        stage(CASES[6],cancel_case)
        def completion_case():
            ev=new["evidence"]
            a=(ev["plan_graph"],ev["goal_decomposition"],ev["normalized_goal"],{})
            partial=completion.aggregate(*a,isolated_model=True,model_completed=["a"])
            require(partial["model_parent_complete"] is False)
            require(partial["model_partial_completion"] is True)
            full=completion.aggregate(*a,isolated_model=True,model_completed=["a","b"])
            require(full["model_parent_complete"] is True)
            require(full["parent_completion_verified"] is False)
            require(denies(lambda:completion.aggregate(*a,model_completed=["a","b"])))
            require(outcomes.transport_observation(acknowledged=True)["success_verified"] is False)
        stage(CASES[7],completion_case)
        def rollback_case():
            bind=operations.bind("synthetic-rollback-operation","plan_checkpoint_review",fresh,{"uncertain_step_id":None})
            con.execute("BEGIN IMMEDIATE")
            try:
                operations.atomic_local(con,bind,lambda:checkpoints.initialize(con,new,NOW),
                    lambda result:operations.reconcile_checkpoints(con,new,result),NOW)
            finally:
                con.rollback()
            require(operations.lookup(con,bind) is None)
            require(checkpoints.load(con,new) is None)
        stage(CASES[8],rollback_case)
        def timeline_case():
            p=timeline.project(con,old,NOW,environ=env)
            require(p["status"]=="cancelled")
            require(p["actual_outcome_verified"] is False)
            require(p["native_verified_completed_count"]==0)
            require(TOKEN not in json.dumps(p))
        stage(CASES[9],timeline_case)
        def revoked_case():
            def work():
                require(approval.revoke(con,fresh,NOW)['review_grant_active'] is False)
                require(denies(lambda:approval.store_or_check(con,fresh,record=False,now=NOW)))
                require(denies(lambda:approval.store_or_check(con,fresh,record=True,now=NOW)))
            transaction(work)
        stage(CASES[10],revoked_case)
        def integrity_case():
            require([tuple(row) for row in con.execute('PRAGMA integrity_check')]==[('ok',)])
            require(con.execute('PRAGMA foreign_key_check').fetchall()==[])
            require(con.execute("PRAGMA foreign_keys").fetchone()[0]==1)
            require(con.execute("PRAGMA journal_mode").fetchone()[0].lower()=="wal")
            require(con.execute("PRAGMA synchronous").fetchone()[0]>=2)
            require(con.execute("PRAGMA busy_timeout").fetchone()[0]>0)
            require(not con.in_transaction)
            # A new connection must see the committed outcome and cancellation,
            # not merely the connection-local scenario state.
            with connect(path) as peer:
                require(peer.execute("PRAGMA foreign_keys").fetchone()[0]==1)
                require(peer.execute("PRAGMA foreign_key_check").fetchall()==[])
                require(cancellation.get(peer,"old")==cancellation.get(con,"old"))
                require(operations.lookup(peer,operations.bind("synthetic-rollback-operation","plan_checkpoint_review",fresh,{"uncertain_step_id":None})) is None)
            require(not con.in_transaction)
        stage(CASES[11],integrity_case)
        def world_case():
            world=WorldModelStore(Path(tmp)/"world.sqlite3")
            world.observe(kind="sensor",name="Target",entity_id="target",state={"ready":True},salience=0.1)
            world.observe(kind="sensor",name="Other",entity_id="other",state={"ready":True},salience=0.9)
            require(world.state(limit=1)["entities"][0]["entity_id"]=="other")
            with sqlite3.connect(world.db_path) as w:
                before=list(w.iterdump())
            snapshot=world.targeted_entities(["target","missing"])
            require([e["entity_id"] for e in snapshot["entities"]]==["target"])
            require(snapshot["snapshot"]["atomic_within_world_store"] is True)
            with sqlite3.connect(world.db_path) as w:
                require(before==list(w.iterdump()))
        stage(CASES[12],world_case)
        def withdrawal_case():
            source="synthetic-source"
            grant={"grant_id":"fixture-withdrawal","operator":"synthetic-operator",
                "source_key":withdrawal.key("world",source),"token_sha256":hashlib.sha256(TOKEN.encode()).hexdigest(),
                "expires_at":(NOW+timedelta(minutes=5)).isoformat()}
            require(timeline.local_source_status(con,new)=="no_local_withdrawal_detected")
            transaction(lambda:withdrawal.withdraw(con,"world",source,TOKEN,NOW,environ={withdrawal.ENV:json.dumps([grant])}))
            require(timeline.project(con,new,NOW,environ=env)["status"]=="source_withdrawn")
            require(timeline.project(con,new,NOW,environ=env)["current_source_revalidated"] is False)
        stage(CASES[13],withdrawal_case)
        def feedback_case():
            transaction(lambda:feedback.reported(con,new,"fixture-negative",-1,NOW.isoformat()))
            r=feedback.review_inventory(con,new)
            require(r["caller_reports"]==1 and r["review_adjustment_proposals"]==1)
            require(r["native_outcome_verified"] is False and r["policy_changed"] is False)
        stage(CASES[14],feedback_case)
        def pause_failure_case():
            # The isolated fixture's grant is not a live credential; the
            # lower-level pause helper is exercised under a caller transaction.
            def work():
                con.execute("CREATE TRIGGER fail_pause BEFORE INSERT ON cognitive_plan_pauses WHEN NEW.cycle_id='new' BEGIN SELECT RAISE(ABORT,'fixture failure'); END")
                require(denies(lambda:pause.pause(con,new,fresh,NOW),sqlite3.IntegrityError))
                require(checkpoints.load(con,new) is None)
                require(pause.latest(con,"new")== (None,None))
                con.execute("DROP TRIGGER fail_pause")
            transaction(work)
        stage(CASES[15],pause_failure_case)
        def rejection_case():
            denied=fixture("denied")
            retry=fixture("retry")
            changed=fixture("changed",True)
            rejection_path=Path(tmp)/"rejection.sqlite3"
            init(rejection_path,[denied])
            review,*_=authorize(denied)
            from contextlib import closing
            with closing(connect(rejection_path)) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    approval.store_or_check(db,review,record=True,now=NOW)
                    rejections.record(db,denied,review,"owner_review_denial",NOW)
            with closing(connect(rejection_path)) as db:
                db.execute("BEGIN IMMEDIATE")
                require(denies(lambda:rejections.require_candidate_admission(db,retry)))
                rejections.require_candidate_admission(db,changed)
                require(outcome_journal.read(db,"denied",denied)["current_review_outcome"]=="denied")
                require(db.execute("SELECT COUNT(*) FROM cognitive_cycles").fetchone()[0]==1)
                db.rollback()
        stage(CASES[16],rejection_case)
        def correction_case():
            a,b,c,d,e=[fixture(cid,i%2==1) for i,cid in enumerate(("a","b","c","d","e"))]
            correction_path=Path(tmp)/"correction.sqlite3"
            init(correction_path,[a,b,c,d,e])
            from contextlib import closing
            reviews=[authorize(cycle)[0] for cycle in (a,b,c,d,e)]
            with closing(connect(correction_path)) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    for cycle,review in zip((a,b,c,d,e),reviews):
                        approval.store_or_check(db,review,record=True,now=NOW)
                    for cycle,review in zip((a,b,c),reviews):
                        deferred.enqueue(db,cycle,review,NOW)
                    require(deferred.wake(db,"a",b,reviews[1],NOW)["status"]=="review_requested")
                    require(deferred.wake(db,"b",c,reviews[2],NOW)["status"]=="review_requested")
                    r=corrections.record(db,c,d,reviews[3],"native_evidence_changed",previous_sequence=3,new_sequence=4,now=NOW)
                    require(r["invalidated_deferred_cycle_ids"]==["a","b","c"])
                    corrections.record(db,d,e,reviews[4],"native_evidence_changed",previous_sequence=4,new_sequence=5,now=NOW)
            with closing(connect(correction_path)) as db:
                db.execute("BEGIN")
                chain=corrections.verified_chain(db,"c")
                require([r["current_cycle_id"] for r in chain]==["d","e"])
                require(corrections.chain_root(db,"e")=="c")
                require(denies(lambda:corrections.require_not_corrected(db,"c")))
                require(denies(lambda:corrections.require_not_corrected(db,"d")))
                corrections.require_not_corrected(db,"e")
                require(outcome_journal.read(db,"c",c)["current_review_outcome"]==c["evidence"]["decision_outcome"]["outcome"])
                require(timeline.project(db,c,NOW,environ={})["status"]=="corrected")
                require(timeline.project(db,c,NOW,environ={})["verified_correction_link_count"]==2)
                db.rollback()
                with db:
                    db.execute("DELETE FROM cognitive_plan_review_approvals WHERE cycle_id='d'")
                    require(denies(lambda:corrections.verified_chain(db,"c"),ValueError))
        stage(CASES[17],correction_case)
        def transitive_cancel_case():
            a,b,c=[fixture(cid,i%2==1) for i,cid in enumerate(("a","b","c"))]
            path=Path(tmp)/"cancel-chain.sqlite3"
            init(path,[a,b,c])
            from contextlib import closing
            reviews=[authorize(cycle)[0] for cycle in (a,b,c)]
            with closing(connect(path)) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    for cycle,review in zip((a,b,c),reviews):
                        approval.store_or_check(db,review,record=True,now=NOW)
                        deferred.enqueue(db,cycle,review,NOW)
                    deferred.wake(db,"a",b,reviews[1],NOW)
                    deferred.wake(db,"b",c,reviews[2],NOW)
                    receipt=cancellation.cancel(db,c,reviews[2],"operator_cancelled",NOW)
                    require(receipt["invalidated_deferred_cycle_ids"]==["a","b","c"])
            with closing(connect(path)) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    require(cancellation.cancel(db,c,reviews[2],"operator_cancelled",NOW)==receipt)
                    require(denies(lambda:cancellation.require_active(db,"c")))
                    require(db.execute("SELECT COUNT(*) FROM cognitive_deferred_decisions WHERE status='superseded'").fetchone()[0]==3)
        stage(CASES[18],transitive_cancel_case)
        def finalizer_failure_case():
            candidate=fixture("finalizer")
            path=Path(tmp)/"finalizer.sqlite3"
            init(path,[candidate])
            review=authorize(candidate)[0]
            binding=operations.bind("synthetic-finalizer-operation","record_plan_review",review,{})
            from contextlib import closing
            with closing(connect(path)) as db:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    def fail(_):
                        postconditions.require_verified(db,binding,candidate,review,NOW)
                        raise ValueError("fixture finalizer failure")
                    require(denies(lambda:operations.atomic_local(db,binding,
                        lambda:approval.store_or_check(db,review,record=True,now=NOW),
                        lambda r:require(r==review),NOW,finalize=fail),ValueError))
                    require(operations.lookup(db,binding) is None)
                    require(db.execute("SELECT COUNT(*) FROM cognitive_plan_review_approvals").fetchone()[0]==0)
                    require(db.execute("SELECT COUNT(*) FROM cognitive_local_postconditions").fetchone()[0]==0)
            with closing(connect(path)) as db:
                require(operations.lookup(db,binding) is None)
        stage(CASES[19],finalizer_failure_case)
        con.close()
    passed=len(results)==len(CASES) and all(r["passed"] for r in results)
    return {"schema":SCHEMA,"cases":results,"local_synthetic_gate_passed":passed,
        "actual_external_execution_verified":False,"independent_native_effect_verified":False,
        "live_runtime_acceptance_granted":False,"deployment_authorized":False,"grants_authority":False}

if __name__=="__main__":
    argparse.ArgumentParser(description="Run isolated planning acceptance matrix").parse_args()
    report=run()
    print(json.dumps(report,indent=2,sort_keys=True))
    raise SystemExit(0 if report["local_synthetic_gate_passed"] else 1)
