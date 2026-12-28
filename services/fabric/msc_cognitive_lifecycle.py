"""PR37-052: durable cognitive stages, not factual certification."""
from contextlib import closing
from datetime import datetime, timezone
import sqlite3

SCHEMA="MSC-COGNITIVE-LIFECYCLE-1.0"
STAGES=("context","inference","verification","disposition")
DDL="""
CREATE TABLE IF NOT EXISTS cognitive_stage_receipts(
    run_id TEXT NOT NULL, lane TEXT NOT NULL, stage_no INTEGER NOT NULL,
    stage TEXT NOT NULL, cycle_id TEXT, created_at TEXT NOT NULL,
    PRIMARY KEY(run_id,lane,stage_no)
);
CREATE INDEX IF NOT EXISTS idx_cognitive_stage_recent
    ON cognitive_stage_receipts(created_at DESC,run_id,lane);
"""

def _complete_binding(rows,lane):
    if len(rows)!=len(STAGES):
        return False
    cycle=rows[-1][2]
    if type(cycle) is not str or not cycle.strip() or len(cycle)>128:
        return False
    return [tuple(row) for row in rows]==[
        (i,stage,None if lane=="executive" and i==0 else cycle)
        for i,stage in enumerate(STAGES)]


class StageJournal:
    def __init__(self,connect,run_id,lane):
        if lane not in {"core","executive"}:
            raise ValueError("invalid_cognitive_lane")
        self.connect,self.run_id,self.lane=connect,run_id,lane

    def advance(self,stage,cycle_id=None,*,con=None):
        if con is None:
            with closing(self.connect()) as conn,conn:
                conn.execute("BEGIN IMMEDIATE")
                return self.advance(stage,cycle_id,con=conn)
        rows=con.execute("SELECT stage_no,stage,cycle_id FROM cognitive_stage_receipts WHERE run_id=? AND lane=? ORDER BY stage_no",
                         (self.run_id,self.lane)).fetchall()
        n=len(rows)
        if n>=len(STAGES) or any(r[0]!=i or r[1]!=STAGES[i] for i,r in enumerate(rows)):
            raise ValueError("cognitive_stage_terminal_or_invalid")
        if stage!="failed" and stage!=STAGES[n]:
            raise ValueError("invalid_cognitive_stage_transition")
        prior={r[2] for r in rows if r[2] is not None}
        if len(prior)>1 or (cycle_id is not None and prior and cycle_id not in prior):
            raise ValueError("cognitive_stage_identity_conflict")
        cycle_id=cycle_id or next(iter(prior),None)
        if stage=="disposition" and not _complete_binding([*rows,(n,stage,cycle_id)],self.lane):
            raise ValueError("cognitive_candidate_stage_mismatch")
        con.execute("INSERT INTO cognitive_stage_receipts VALUES(?,?,?,?,?,?)",
                    (self.run_id,self.lane,n,stage,cycle_id,datetime.now(timezone.utc).isoformat()))
        return {"schema":SCHEMA,"run_id":self.run_id,"lane":self.lane,"cycle_id":cycle_id,
                "stage":stage,"status":"candidate_complete" if stage=="disposition" else "incomplete",
                "structural_verification_passed":stage=="disposition","final_conclusion_verified":False,
                "external_execution_allowed":False,"grants_authority":False,"automatic_resume_allowed":False}

    def fail(self):
        try:
            self.advance("failed")
        except (sqlite3.Error,ValueError,OSError):
            pass # last committed nonterminal receipt remains incomplete


def verify_candidate(result,run_id):
    action=result.get("action")
    confidence=result.get("confidence")
    if (type(action) is not dict or action.get("status")!="candidate_only"
            or action.get("requires_human_approval") is not True
            or action.get("may_execute") is not False or action.get("external_execution_performed") is not False
            or result.get("world_state_mutated") is not False
            or result.get("runtime_context",{}).get("run_id")!=run_id
            or result.get("lineage",{}).get("external_dispatch_performed") is not False
            or type(confidence) not in (int,float) or not 0<=confidence<=1
            or type(result.get("candidate_plan")) is not list or not result["candidate_plan"]
            or any(type(x) is not str or not x.strip() for x in result["candidate_plan"])):
        raise ValueError("cognitive_candidate_verification_failed")


def require_stage_binding(con, run_id, cycle_id, lane):
    """Verify the exact completed sequence, including the pre-core context."""
    if lane not in {"core", "executive"} or not run_id or not cycle_id:
        raise ValueError("cognitive_candidate_stage_mismatch")
    rows = con.execute(
        "SELECT stage_no,stage,cycle_id FROM cognitive_stage_receipts "
        "WHERE run_id=? AND lane=? ORDER BY stage_no LIMIT ?",
        (run_id, lane, len(STAGES) + 1),
    )
    # The executive enters context before the core assigns a cycle ID.
    # No other stage may have an absent or different binding.
    expected = [(i, stage, None if lane == "executive" and i == 0 else cycle_id)
                for i, stage in enumerate(STAGES)]
    if [tuple(row) for row in rows] != expected:
        raise ValueError("cognitive_candidate_stage_mismatch")


def read_receipts(con,run_id):
    result={}
    for lane in ("core","executive"):
        rows=con.execute("SELECT stage_no,stage,cycle_id FROM cognitive_stage_receipts WHERE run_id=? AND lane=? ORDER BY stage_no LIMIT 6",(run_id,lane)).fetchall()
        if not rows:
            continue
        stages=tuple(r[1] for r in rows)
        valid=(all(r[0]==i for i,r in enumerate(rows)) and len(stages)<=len(STAGES)
               and len({r[2] for r in rows if r[2] is not None})<=1
               and (stages==STAGES[:len(stages)] or
                    (stages[-1]=="failed" and stages[:-1]==STAGES[:len(stages)-1])))
        complete=valid and _complete_binding(rows,lane)
        if stages==STAGES and not complete:
            valid=False
        result[lane]={"stage":stages[-1] if valid else "invalid_receipts",
                      "status":"candidate_complete" if complete else "incomplete",
                      "final_conclusion_verified":False,"automatic_resume_allowed":False}
    return result


def recent_receipts(con,limit=20):
    rows=con.execute("SELECT run_id,lane,cycle_id FROM cognitive_stage_receipts AS a WHERE stage_no=(SELECT MAX(stage_no) FROM cognitive_stage_receipts AS b WHERE b.run_id=a.run_id AND b.lane=a.lane) ORDER BY created_at DESC,run_id,lane LIMIT ?",(limit,)).fetchall()
    return [{"run_id":r[0],"lane":r[1],"cycle_id":r[2],**read_receipts(con,r[0]).get(r[1],{"status":"incomplete"})} for r in rows]
