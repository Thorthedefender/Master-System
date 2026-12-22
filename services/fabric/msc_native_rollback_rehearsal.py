"""PR37-120: isolated native world.observe transaction rollback rehearsal.

Uses the actual WorldModelStore schema and observe method on a disposable
in-memory SQLite database. Never opens a live write connection or dispatches
compensation for a committed effect.
"""
import sqlite3
import threading
from contextlib import closing,contextmanager
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_world_model import WorldModelStore,StateRevisionConflict
from services.fabric.msc_observation_freshness import ObservationFreshness

class IsolatedWorld(WorldModelStore):
    def __init__(self,con):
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
