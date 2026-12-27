"""PR37-088: opt-in completed native candidate reuse, not a new execution.

Called inside the existing native cognitive writer fence. Watch SQLite
commits on dedicated read-only connections, never cache current authority.
"""
from contextvars import ContextVar
from contextlib import closing
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_context_manifest import current_cache_grant,current_domain_scope,completed_reuse_requested,ContextHold
from services.fabric.msc_reasoning_request import validate_inputs
from services.fabric.msc_source_dependencies import verify_current_cycle
from services.fabric.msc_context_compression import verify_context
from services.fabric.msc_cognitive_lifecycle import read_receipts,verify_candidate,require_stage_binding
from services.system.msc_master_runtime_context import current_context

SCHEMA="MSC-COMPLETED-CANDIDATE-REUSE-1.0"
TTL=10
MAX_BYTES=4*1024*1024
MAX_WATCHES=12
_NESTED=ContextVar("msc_completed_reuse_nested",default=False)

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def file_identity(path):
    st=path.stat()
    if not path.is_file() or path.is_symlink() or st.st_nlink!=1:
        raise ValueError("candidate_reuse_store_identity_invalid")
    return (st.st_dev,st.st_ino)

class Watch:
    def __init__(self,paths):
        self.rows=[]
        try:
            if not paths or len(paths)>MAX_WATCHES:
                raise ValueError("candidate_reuse_store_capacity")
            for path in paths:
                identity=file_identity(path)
                con=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=0.25,check_same_thread=False)
                self.rows.append((path,identity,con))
                con.execute("PRAGMA query_only=ON")
                con.execute("PRAGMA data_version").fetchone()
        except BaseException:
            self.close()
            raise
    def version(self):
        versions=[]
        for path,identity,con in self.rows:
            if file_identity(path)!=identity:
                raise ValueError("candidate_reuse_store_replaced")
            versions.append(con.execute("PRAGMA data_version").fetchone()[0])
        return tuple(versions)
    def close(self):
        for _,_,con in self.rows:
            con.close()
        self.rows.clear()

def paths_for(owner,lane):
    engine=getattr(owner,"cycle_engine",owner)
    stores=[engine,engine.fabric,engine.logic,engine.memory,engine.world]
    if lane=="executive":
        stores.extend(getattr(owner,n,None) for n in ("attention_store","curiosity_store","conflict_store","decision_store","homeostasis_store","skill_store"))
    paths=set()
    for store in stores:
        if store is None:
            continue
        raw=getattr(store,"db_path",None)
        if not isinstance(raw,(str,Path)):
            raise ValueError("candidate_reuse_untracked_store")
        path=Path(raw).absolute()
        if path.resolve()!=path:
            raise ValueError("candidate_reuse_store_alias")
        paths.add(path)
    return sorted(paths)

def request_key(inputs,lane,grant):
    # Hash the full live configuration; raw environment never enters output.
    return digest([SCHEMA,lane,grant,current_domain_scope(),inputs,digest(dict(os.environ))])

def eligible(inputs):
    # Explicit retry of an existing candidate, not a fresh time-sensitive plan,
    # domain disclosure, or a multi-goal computation with separate evidence.
    from services.fabric.msc_multi_goal_context import RESERVED
    return not (set(inputs["observations"]) & RESERVED)

def validate_result(engine,result,lane):
    if lane not in ("core", "executive") or result.get("ok") is not True:
        raise ValueError("candidate_reuse_incomplete")
    cycle=result["cycle"];rid=cycle["runtime_context"]["run_id"];cid=cycle["cycle_id"]
    verify_candidate(cycle,rid)
    verify_context(cycle,cycle["context_compression"])
    with closing(engine._connect()) as con:
        con.execute("BEGIN")
        row=con.execute("SELECT result_json FROM cognitive_cycles WHERE cycle_id=?",(cid,)).fetchone()
        stages=read_receipts(con,rid)
        if row is None or stages.get("core",{}).get("status")!="candidate_complete":
            raise ValueError("candidate_reuse_lifecycle_missing")
        stored=json.loads(row[0])
        if any(k not in cycle or canonical(v)!=canonical(cycle[k]) for k,v in stored.items()):
            raise ValueError("candidate_reuse_core_changed")
        from services.fabric.msc_decision_rejections import require_candidate_admission
        require_candidate_admission(con,stored)
        from services.fabric.msc_decision_corrections import require_current_chain
        require_current_chain(con,cid)
        if lane=="executive" and stages.get("executive",{}).get("status")!="candidate_complete":
            raise ValueError("candidate_reuse_executive_incomplete")
        if lane=="core" and "executive" in stages:
            raise ValueError("candidate_reuse_lane_changed")
        # Recheck the original core record even for an executive result,
        # which also contains fields added after the core commit.
        from services.fabric.msc_cognitive_cycle import candidate_row, verify_candidate_store
        from services.fabric import msc_decision_outcome_journal as journal
        verify_candidate_store(con, stored, candidate_row(stored, result["created_at"]))
        if journal.read(con, cid, stored)["events"] != [journal.initial(stored)]:
            raise ValueError("candidate_reuse_journal_changed")
        if lane == "executive":
            require_stage_binding(con, rid, cid, "executive")
    verify_current_cycle(engine,cycle)

def discard(owner):
    entry=getattr(owner,"_completed_candidate_reuse",None)
    if entry:
        owner._completed_candidate_reuse=None
        entry["watch"].close()

def reuse_completed(lane):
    def decorate(fn):
        @wraps(fn)
        def wrapped(owner,*,goal,observations=None,constraints=None):
            if _NESTED.get():
                return fn(owner,goal=goal,observations=observations,constraints=constraints)
            inputs,_=validate_inputs(goal,observations,constraints)
            grant=current_cache_grant()
            requested=completed_reuse_requested()
            if requested and not grant:
                discard(owner)
                raise PermissionError("candidate_reuse_current_grant_required")
            if not requested or not eligible(inputs):
                discard(owner)
                return fn(owner,**inputs)
            engine=getattr(owner,"cycle_engine",owner)
            key=request_key(inputs,lane,grant)
            entry=getattr(owner,"_completed_candidate_reuse",None)
            if entry:
                try:
                    if (entry["key"]==key and time.monotonic()-entry["at"]<TTL
                        and entry["watch"].version()==entry["version"]):
                        result=json.loads(entry["raw"])
                        validate_result(engine,result,lane)
                        if current_cache_grant()!=grant:
                            raise PermissionError("candidate_reuse_grant_changed")
                        if (entry["watch"].version()==entry["version"] and time.monotonic()-entry["at"]<TTL
                            and request_key(inputs,lane,grant)==key):
                            cycle=result["cycle"]
                            material={"schema":SCHEMA,"reused":True,"lane":lane,"original_cycle_id":cycle["cycle_id"],
                                "original_run_id":cycle["runtime_context"]["run_id"],"request_run_id":current_context().run_id,
                                "original_result_sha256":digest(result),"new_cycle_created":False,
                                "native_effects_repeated":False,"telemetry_is_original_snapshot":True,
                                "external_execution_allowed":False,"grants_authority":False}
                            return {**result,"completed_candidate_reuse":{**material,"receipt_sha256":digest(material)}}
                except PermissionError:
                    discard(owner)
                    raise
                except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,AttributeError):
                    pass
                discard(owner)
            if current_cache_grant()!=grant:
                raise PermissionError("candidate_reuse_grant_changed")
            watch=None
            readonly_before=None
            try:
                watch=Watch(paths_for(owner,lane))
                # Memory and World Model are read-only in a native cycle.
                # Do not publish if either changed during its computation.
                readonly_paths={Path(s.db_path).absolute() for s in (engine.memory,engine.world) if s is not None}
                readonly_before={i:v for i,v in enumerate(watch.version()) if watch.rows[i][0] in readonly_paths}
            except (OSError,sqlite3.Error,ValueError,TypeError,AttributeError):
                pass
            token=_NESTED.set(True)
            try:
                result=fn(owner,**inputs)
                if current_cache_grant()!=grant:
                    raise PermissionError("candidate_reuse_grant_changed")
                if watch is not None and readonly_before is not None:
                    try:
                        version=watch.version()
                        validate_result(engine,result,lane)
                        raw=canonical(result)
                        if (len(raw)<=MAX_BYTES and all(version[i]==v for i,v in readonly_before.items())
                            and watch.version()==version
                            and current_cache_grant()==grant and request_key(inputs,lane,grant)==key):
                            owner._completed_candidate_reuse={"key":key,"raw":raw,"watch":watch,
                                "version":version,"at":time.monotonic()}
                            watch=None
                    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,PermissionError):
                        pass
                return result
            finally:
                _NESTED.reset(token)
                if watch is not None:
                    watch.close()
        return wrapped
    return decorate
