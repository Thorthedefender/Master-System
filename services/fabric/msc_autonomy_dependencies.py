"""PR37-172: immutable, scope-bound prerequisites for local review tasks.

A local acknowledgment can satisfy only a LOCAL_REVIEW_RECORDED dependency.
VERIFIED_OUTCOME remains held until an independent native verifier exists.
"""
import json
from services.fabric.msc_autonomy_atomic import atomic
from services.fabric import msc_autonomy_tasks as tasks
from services.fabric import msc_autonomy_attempts as attempts
from services.fabric import msc_autonomy_dispatch_uncertainty as uncertainty
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric import msc_autonomy_pause as admission
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,HEX,unique
from services.fabric.msc_goal_normalization import digest

SCHEMA="MSC-AUTONOMY-DEPENDENCIES-1.0"
KINDS=frozenset({"LOCAL_REVIEW_RECORDED","VERIFIED_OUTCOME"})
MAX_PARENTS=8
MAX_DEPTH=32

def normalize(specs):
    if type(specs) is not list or not 1<=len(specs)<=MAX_PARENTS:
        raise ValueError("autonomy_dependency_count_invalid")
    seen=set();out=[]
    for s in specs:
        if (type(s) is not dict or set(s)!={"parent_task_id","required_outcome"}
            or type(s["parent_task_id"]) is not str or not HEX.fullmatch(s["parent_task_id"])
            or type(s["required_outcome"]) is not str or s["required_outcome"] not in KINDS
            or s["parent_task_id"] in seen):
            raise ValueError("autonomy_dependency_spec_invalid")
        seen.add(s["parent_task_id"]);out.append(dict(s))
    return sorted(out,key=lambda s:s["parent_task_id"])

def bind_parent(con,child,tid):
    parent=tasks.load(con,tid)
    if (parent["project"],parent["owner"])!=(child["project"],child["owner"]):
        raise PermissionError("autonomy_dependency_scope_denied")
    # Strict immutable creation ordering makes cycles impossible, including
    # when two schedules nominate at the same timestamp.
    if (expiry(parent["created_at"]),tid)>=(expiry(child["created_at"]),child["task_id"]):
        raise PermissionError("autonomy_dependency_order_denied")
    return parent

def load(con,child):
    tid=child["task_id"]
    pin=child.get("dependency_sha256")
    row=con.execute("SELECT receipt_json FROM cognitive_autonomy_dependencies WHERE child_task_id=?",(tid,)).fetchone()
    if pin is None:
        if row is not None:
            raise ValueError("autonomy_dependency_unbound_manifest")
        return None
    if row is None:
        raise ValueError("autonomy_dependency_manifest_missing")
    if type(row[0]) is not str or len(row[0])>65536:
        raise ValueError("autonomy_dependency_manifest_limit")
    r=json.loads(row[0],object_pairs_hook=unique)
    if (type(r) is not dict or set(r)!={"schema","child_task_id","nomination_sha256","project","owner","parents","recorded_at","execution_allowed","grants_authority","dependency_sha256"} or r.get("schema")!=SCHEMA or r.get("child_task_id")!=tid
        or r.get("nomination_sha256")!=child["nomination_sha256"]
        or (r.get("project"),r.get("owner"))!=(child["project"],child["owner"])
        or r.get("dependency_sha256")!=pin
        or pin!=digest({k:v for k,v in r.items() if k!="dependency_sha256"})
        or r.get("execution_allowed") is not False or r.get("grants_authority") is not False):
        raise ValueError("autonomy_dependency_manifest_invalid")
    if type(r.get("parents")) is not list or not 1<=len(r["parents"])<=MAX_PARENTS or any(type(s) is not dict or set(s)!={"parent_task_id","required_outcome","nomination_sha256"} or type(s["nomination_sha256"]) is not str or not HEX.fullmatch(s["nomination_sha256"]) for s in r["parents"]):
        raise ValueError("autonomy_dependency_manifest_parents_invalid")
    specs=[{"parent_task_id":s["parent_task_id"],"required_outcome":s["required_outcome"]} for s in r["parents"]]
    if normalize(specs)!=specs:
        raise ValueError("autonomy_dependency_manifest_order")
    origin=con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? AND revision=2",(tid,)).fetchone()
    if origin is None:
        raise ValueError("autonomy_dependency_manifest_origin_missing")
    event=tasks.verify(origin[0],"event_sha256")
    if event["reason"]!="dependency_declared" or event.get("dependency_sha256")!=pin or event["changed_at"]!=r["recorded_at"]:
        raise ValueError("autonomy_dependency_manifest_origin_changed")
    if not expiry(child["created_at"])<=expiry(r["recorded_at"])<=expiry(child["changed_at"]):
        raise ValueError("autonomy_dependency_manifest_clock")
    return r

def declare(con,tid,revision,task_sha,specs,now,*,environ=None):
    scheduler.tx(con);current=clock(now);admission.require_open(con)
    control=admission.load(con);child=tasks.load(con,tid);specs=normalize(specs)
    if (type(revision) is not int or (child["revision"],child["task_sha256"])!=(revision,task_sha)
        or child["state"]!="QUEUED" or child["revision"]!=1 or load(con,child) is not None):
        raise PermissionError("autonomy_dependency_declaration_stale")
    tasks.require_current(con,child,current,environ)
    parents=[]
    for s in specs:
        parent=bind_parent(con,child,s["parent_task_id"])
        if current<expiry(parent["changed_at"]):
            raise PermissionError("autonomy_dependency_clock_regressed")
        parents.append({**s,"nomination_sha256":parent["nomination_sha256"]})
    material={"schema":SCHEMA,"child_task_id":tid,"nomination_sha256":child["nomination_sha256"],
        "project":child["project"],"owner":child["owner"],"parents":parents,
        "recorded_at":scheduler.stamp(current),"execution_allowed":False,"grants_authority":False}
    r={**material,"dependency_sha256":digest(material)}
    con.execute("SAVEPOINT autonomy_dependency_unit")
    try:
        con.execute("INSERT INTO cognitive_autonomy_dependencies VALUES(?,?)",(tid,json.dumps(r,sort_keys=True)))
        held=tasks.transition(con,tid,revision,task_sha,"HELD","dependency_declared",current,
                              environ=environ,dependency_sha256=r["dependency_sha256"])
        if load(con,held)!=r or tasks.load(con,tid)!=held:
            raise ValueError("autonomy_dependency_declaration_readback")
        admission.require_open(con)
        if admission.load(con)!=control or any(bind_parent(con,held,s["parent_task_id"])["nomination_sha256"]!=s["nomination_sha256"] for s in parents):
            raise PermissionError("autonomy_dependency_declaration_context_changed")
    except BaseException:
        con.execute("ROLLBACK TO autonomy_dependency_unit")
        con.execute("RELEASE autonomy_dependency_unit")
        raise
    con.execute("RELEASE autonomy_dependency_unit")
    return {"task":held,"manifest":r,"execution_allowed":False}

def outcome(con,parent,kind,now):
    if parent["state"] in ("FAILED","CANCELLED","EXPIRED"):
        return "PARENT_TERMINAL_FAILURE",None
    if uncertainty.load(con,parent["task_id"]) is not None:
        return "PARENT_EFFECT_UNCERTAIN",None
    for (raw,) in con.execute("SELECT receipt_json FROM cognitive_autonomy_task_events WHERE task_id=? ORDER BY revision",(parent["task_id"],)):
        event=tasks.verify(raw,"event_sha256")
        if event["reason"]=="dispatch_uncertain":
            return "PARENT_EFFECT_UNCERTAIN",None
        if event["reason"]=="retry_classification_hold":
            return "PARENT_REVIEW_PENDING",None
    if kind=="VERIFIED_OUTCOME":
        return "INDEPENDENT_VERIFIER_UNAVAILABLE",None
    # No native success assertion. Only a validated, completed local review
    # acknowledgment counts, and only while the parent remains nonfailed.
    rows=con.execute("SELECT attempt_id FROM cognitive_autonomy_attempts WHERE task_id=? ORDER BY generation DESC LIMIT ?",
                     (parent["task_id"],attempts.MAX_ATTEMPTS+1)).fetchall()
    if len(rows)>attempts.MAX_ATTEMPTS:
        raise ValueError("autonomy_dependency_attempt_limit")
    if not rows:
        return "PARENT_REVIEW_PENDING",None
    pairs=[attempts.load(con,aid) for (aid,) in rows]
    for pair in pairs:
        ack=pair["ack"]
        if expiry(pair["start"]["recorded_at"])>now or (ack and expiry(ack["recorded_at"])>now):
            raise PermissionError("autonomy_dependency_clock_regressed")
    if any(pair["ack"] is None or pair["ack"]["reason"] in ("dispatch_uncertain","lease_expired") for pair in pairs):
        return "PARENT_EFFECT_UNCERTAIN",None
    ack=pairs[0]["ack"]
    if ack is not None and ack["reason"]=="review_recorded":
        return "LOCAL_REVIEW_RECORDED",ack["receipt_sha256"]
    return "PARENT_REVIEW_PENDING",None

def inspect(con,child,now,*,_cache=None,_depth=0):
    scheduler.tx(con);current=clock(now)
    if _depth>MAX_DEPTH:
        raise PermissionError("autonomy_dependency_depth_limit")
    cache={} if _cache is None else _cache
    if tasks.load(con,child["task_id"])!=child or current<expiry(child["changed_at"]):
        raise PermissionError("autonomy_dependency_child_stale")
    # A shallow cached traversal cannot bypass the depth limit on a deeper path.
    cache_key=(child["task_id"],_depth)
    if cache_key in cache:
        return cache[cache_key]
    r=load(con,child);results=[]
    if r:
        for s in r["parents"]:
            parent=bind_parent(con,child,s["parent_task_id"])
            if parent["nomination_sha256"]!=s["nomination_sha256"]:
                raise ValueError("autonomy_dependency_parent_binding")
            if current<expiry(parent["changed_at"]):
                raise PermissionError("autonomy_dependency_clock_regressed")
            state,proof=outcome(con,parent,s["required_outcome"],current)
            if state=="LOCAL_REVIEW_RECORDED" and not inspect(con,parent,current,_cache=cache,_depth=_depth+1)["all_satisfied"]:
                state,proof="PARENT_DEPENDENCY_UNRESOLVED",None
            results.append({"parent_task_id":parent["task_id"],"required_outcome":s["required_outcome"],
                "parent_state":parent["state"],"status":state,"evidence_sha256":proof,
                "satisfied":state=="LOCAL_REVIEW_RECORDED"})
    result={"task_id":child["task_id"],"dependency_sha256":child.get("dependency_sha256"),
        "prerequisites":results,"all_satisfied":all(r["satisfied"] for r in results),
        "external_outcome_verified":False,"execution_allowed":False,"grants_authority":False}
    cache[cache_key]=result
    return result

@atomic
def progress(con,now,*,after="",limit=8,environ=None):
    """Bounded native local dependency progression; never claims or executes a task."""
    scheduler.tx(con);current=clock(now);admission.require_open(con)
    if type(after) is not str or (after and not HEX.fullmatch(after)) or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("autonomy_dependency_progress_page_invalid")
    rows=con.execute("""SELECT task_id FROM cognitive_autonomy_tasks WHERE state='HELD'
        AND task_id>?
        ORDER BY task_id LIMIT ?""",(after,limit+1)).fetchall()
    progressed=[];held=[]
    for (tid,) in rows[:limit]:
        child=tasks.load(con,tid)
        if child["reason"]!="dependency_declared":
            continue
        if not inspect(con,child,current)["all_satisfied"]:
            held.append({"task_id":tid,"reason":"dependency_unresolved"});continue
        try:
            queued=tasks.transition(con,tid,child["revision"],child["task_sha256"],"QUEUED","review_revalidated",current,environ=environ)
        except PermissionError as exc:
            held.append({"task_id":tid,"reason":str(exc)});continue
        progressed.append({"task_id":tid,"task_sha256":queued["task_sha256"],"revision":queued["revision"]})
    return {"progressed":progressed,"held":held,"next_after":rows[limit-1][0] if len(rows)>limit else None,
            "worker_claimed":False,"execution_allowed":False,"grants_authority":False}

def require_satisfied(con,child,now):
    if not inspect(con,child,now)["all_satisfied"]:
        raise PermissionError("autonomy_dependency_unresolved")
