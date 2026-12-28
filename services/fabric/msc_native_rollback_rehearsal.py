"""PR37-120: isolated native world.observe transaction rollback rehearsal.

Uses the actual WorldModelStore schema and observe method on a disposable
in-memory SQLite database. Never opens a live write connection or dispatches
compensation for a committed effect.
"""
import json
import uuid
import sqlite3
import threading
from contextlib import closing,contextmanager
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_world_model import WorldModelStore,StateRevisionConflict
from services.fabric.msc_observation_freshness import ObservationFreshness

class IsolatedWorld(WorldModelStore):
    def __init__(self,con):
        if any(r[2] for r in con.execute("PRAGMA database_list")):
            raise PermissionError("isolated_world_memory_database_required")
        self.con=con
        self.fabric=None
        self.memory=None
        self._lock=threading.RLock()
        self._freshness=ObservationFreshness()
        self.rollback_on_exit=False
        self._init_db()
    @contextmanager
    def _connect(self):
        try:
            yield self.con
            if self.rollback_on_exit:
                self.con.rollback()
            else:
                self.con.commit()
        except BaseException:
            self.con.rollback()
            raise

def snapshot(con):
    return digest({table:[list(r) for r in con.execute("SELECT * FROM "+table+" ORDER BY 1")]
        for table in ("world_entities","world_events","world_subscription_feed","world_snapshot_revision","sqlite_sequence")})

def rehearse(source,revision,inputs,footprint):
    if footprint.get("effect")!="potential_mutation" or footprint.get("target_identity_sha256")!=digest(inputs["entity_id"]):
        raise ValueError("native_rollback_footprint_binding")
    row=source.execute("SELECT * FROM world_entities WHERE entity_id=?",(inputs["entity_id"],)).fetchone()
    if (row is None)!=(footprint["existing_target_count"]==0):
        raise ValueError("native_rollback_target_changed")
    with closing(sqlite3.connect(":memory:")) as con:
        con.row_factory=sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        world=IsolatedWorld(con)
        if row is not None:
            con.execute("INSERT INTO world_entities VALUES(?,?,?,?,?,?,?,?,?,?)",tuple(row))
        con.execute("UPDATE world_snapshot_revision SET revision=? WHERE singleton=1",(revision,))
        con.commit()
        before=snapshot(con)
        world.rollback_on_exit=True
        stale=False
        try:
            world.observe(**{**inputs,"expected_revision":revision+1})
        except StateRevisionConflict:
            stale=snapshot(con)==before
        result=world.observe(**inputs)
        state_matches=digest(result["entity"]["state"])==footprint["expected_state_sha256"]
        revision_matches=result["revision"]["after"]-result["revision"]["before"]==footprint["expected_revision_increment"]
        restored=snapshot(con)==before
        material={"schema":"MSC-NATIVE-WORLD-ROLLBACK-REHEARSAL-1.0","target_identity_sha256":footprint["target_identity_sha256"],
            "footprint_sha256":digest(footprint),"native_method_exercised_in_memory":True,
            "stale_revision_rejected":stale,"projected_state_matched":state_matches,
            "revision_increment_matched":revision_matches,"isolated_sqlite_rows_restored":restored,
            "isolated_transaction_rollback_passed":stale and state_matches and revision_matches and restored,
            "committed_effect_compensation_verified":False,"external_effects_reversed":False,
            "live_mutation_performed":False,"execution_allowed":False,"grants_authority":False}
        return {**material,"rehearsal_sha256":digest(material)}


def compensate_isolated(world,effect,expected_revision):
    """Exact committed-effect CAS on a disposable world only.

    This is intentionally not a production adapter. The caller cannot pass a
    live WorldModelStore, a public route or an arbitrary mutation callback.
    """
    if type(world) is not IsolatedWorld or world.rollback_on_exit or world.fabric is not None or world.memory is not None:
        raise PermissionError("isolated_compensation_only")
    if type(expected_revision) is not int or expected_revision!=effect["after_revision"]:
        raise ValueError("isolated_compensation_revision_binding")
    with world._lock,world._connect() as con:
        if any(r[2] for r in con.execute("PRAGMA database_list")):
            raise PermissionError("isolated_world_memory_database_required")
        before=world._begin_revision_write(con,expected_revision)
        eid=effect["entity_id"]
        current=con.execute("SELECT * FROM world_entities WHERE entity_id=?",(eid,)).fetchone()
        event=con.execute("SELECT * FROM world_events WHERE event_id=?",(effect["event_id"],)).fetchone()
        if (current is None or list(current)!=effect["after_row"] or event is None
            or list(event)!=effect["event_row"] or event["subject_ref"]!=eid or event["event_type"]!="OBSERVE"):
            raise ValueError("isolated_compensation_effect_changed")
        prior=effect["before_row"]
        if prior is None:
            changed=con.execute("DELETE FROM world_entities WHERE entity_id=?",(eid,)).rowcount
        else:
            if prior[0]!=eid or len(prior)!=10:
                raise ValueError("isolated_compensation_prior_binding")
            changed=con.execute("""UPDATE world_entities SET kind=?,name=?,state_json=?,confidence=?,salience=?,
                source_kind=?,source_ref=?,created_at=?,updated_at=? WHERE entity_id=?""",(*prior[1:],eid)).rowcount
        if changed!=1:
            raise ValueError("isolated_compensation_target_count")
        compensation_id=str(uuid.uuid4())
        con.execute("INSERT INTO world_events VALUES(?,?,?,?,?)",
            (compensation_id,"COMPENSATE_OBSERVE",eid,json.dumps({"original_event_id":effect["event_id"],
             "effect_sha256":digest(effect)},sort_keys=True),event["created_at"]))
        restored=con.execute("SELECT * FROM world_entities WHERE entity_id=?",(eid,)).fetchone()
        after=world._snapshot_revision(con)
        if (list(restored) if restored is not None else None)!=prior or after!=before+2:
            raise ValueError("isolated_compensation_postcondition")
    return compensation_id,after

def committed_rehearse(source,revision,inputs,footprint):
    """Commit a real native observation in memory, then compensate that exact effect.

    Retain the original event, verify the restored target in a fresh read, and
    prove stale revision, wrong effect and replay rejection. No live writes.
    """
    if (footprint.get("effect")!="potential_mutation" or footprint.get("target_identity_sha256")!=digest(inputs["entity_id"])
        or inputs["expected_revision"]!=revision):
        raise ValueError("committed_rehearsal_footprint_binding")
    eid=inputs["entity_id"]
    row=source.execute("SELECT * FROM world_entities WHERE entity_id=?",(eid,)).fetchone()
    prior=list(row) if row is not None else None
    if row is not None and digest(json.loads(row["state_json"]))!=footprint["before_state_sha256"]:
        raise ValueError("committed_rehearsal_before_state_changed")
    if (row is None)!=(footprint["existing_target_count"]==0):
        raise ValueError("committed_rehearsal_target_changed")
    with closing(sqlite3.connect(":memory:")) as con:
        con.row_factory=sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        world=IsolatedWorld(con)
        if prior is not None:
            con.execute("INSERT INTO world_entities VALUES(?,?,?,?,?,?,?,?,?,?)",prior)
        con.execute("UPDATE world_snapshot_revision SET revision=? WHERE singleton=1",(revision,))
        con.commit()
        result=world.observe(**inputs)
        # Read the committed rows, not just the method's return value.
        actual=con.execute("SELECT * FROM world_entities WHERE entity_id=?",(eid,)).fetchone()
        events=con.execute("SELECT * FROM world_events WHERE subject_ref=? AND event_type='OBSERVE'",(eid,)).fetchall()
        if (actual is None or len(events)!=1 or con.in_transaction
            or digest(world._entity(actual)["state"])!=footprint["expected_state_sha256"]
            or result["revision"]["before"]!=revision or result["revision"]["after"]!=revision+footprint["expected_revision_increment"]
            or world._snapshot_revision(con)!=result["revision"]["after"]):
            raise ValueError("committed_rehearsal_forward_unverified")
        event=events[0]
        effect={"entity_id":eid,"event_id":event["event_id"],"event_row":list(event),
            "before_row":prior,"after_row":list(actual),"after_revision":result["revision"]["after"]}
        committed=snapshot(con)
        stale=False;wrong=False;replay=False
        try:
            compensate_isolated(world,{**effect,"after_revision":revision},revision)
        except StateRevisionConflict:
            stale=snapshot(con)==committed
        try:
            compensate_isolated(world,{**effect,"event_id":"unrelated"},effect["after_revision"])
        except ValueError:
            wrong=snapshot(con)==committed
        compensation_id,after=compensate_isolated(world,effect,effect["after_revision"])
        restored=con.execute("SELECT * FROM world_entities WHERE entity_id=?",(eid,)).fetchone()
        original=con.execute("SELECT * FROM world_events WHERE event_id=?",(effect["event_id"],)).fetchone()
        compensation=con.execute("SELECT * FROM world_events WHERE event_id=?",(compensation_id,)).fetchone()
        restored_ok=(list(restored) if restored is not None else None)==prior
        history_ok=(original is not None and list(original)==effect["event_row"] and compensation is not None
            and compensation["event_type"]=="COMPENSATE_OBSERVE" and compensation["subject_ref"]==eid
            and json.loads(compensation["payload_json"])=={"original_event_id":effect["event_id"],"effect_sha256":digest(effect)})
        from services.fabric.msc_world_subscription import position
        feed=[tuple(r) for r in con.execute("SELECT sequence,event_id,event_type FROM world_subscription_feed ORDER BY sequence")]
        feed_ok=(feed==[(1,effect["event_id"],"OBSERVE"),(2,compensation_id,"COMPENSATE_OBSERVE")]
                 and position(con)==(0,2) and con.execute("SELECT COUNT(*) FROM world_subscription_receipt").fetchone()[0]==0)
        compensated=snapshot(con)
        try:
            compensate_isolated(world,effect,effect["after_revision"])
        except StateRevisionConflict:
            replay=snapshot(con)==compensated
        material={"schema":"MSC-ISOLATED-COMMITTED-COMPENSATION-1.0",
            "footprint_sha256":digest(footprint),"target_identity_sha256":digest(eid),
            "forward_revision":effect["after_revision"],"compensation_revision":after,
            "isolated_forward_commit_verified":True,"isolated_target_restored":restored_ok,
            "isolated_original_event_preserved":history_ok,"isolated_subscription_history_preserved":feed_ok,"stale_revision_rejected":stale,
            "unrelated_effect_rejected":wrong,"replay_rejected":replay,
            "isolated_committed_compensation_passed":all((restored_ok,history_ok,feed_ok,stale,wrong,replay)),
            "live_committed_effect_compensation_verified":False,"external_effects_reversed":False,
            "live_mutation_performed":False,"execution_allowed":False,"grants_authority":False}
        return {**material,"rehearsal_sha256":digest(material)}
