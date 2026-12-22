"""PR37-117: bounded, request-scoped soft preference precedence.

Only explicit structured reports are compared. The legacy scope token does
not authenticate an owner, and historical reports are not a learned store.
"""
from services.fabric.msc_context_budget import canonical
import hashlib
import hmac
import json
import os
from datetime import datetime,timezone
from services.fabric.msc_plan_approval import expiry,unique,ID,HEX
from services.fabric.msc_goal_normalization import digest
from services.fabric.msc_plan_graph import validate

SCHEMA="MSC-PLAN-PREFERENCES-1.0"
FIELD="plan_preferences"
MAX_WEIGHT=100

def parse(observations,graph):
    if FIELD not in observations:
        return None
    raw=observations[FIELD]
    if (not graph["declared"] or type(raw) is not dict or set(raw)!={"schema","current","historical"}
        or raw["schema"]!=SCHEMA):
        raise ValueError("invalid_plan_preferences")
    valid={r["id"] for r in graph["steps"]}
    def lane(rows):
        if type(rows) is not list or len(rows)>32:
            raise ValueError("invalid_plan_preference_count")
        result={}
        for row in rows:
            if type(row) is not dict or set(row)!={"step_id","prefer","weight","revision"}:
                raise ValueError("invalid_plan_preference")
            key=row["step_id"]
            if (type(key) is not str or key not in valid or key in result
                or type(row["prefer"]) is not bool or type(row["weight"]) is not int
                or not 1<=row["weight"]<=MAX_WEIGHT or type(row["revision"]) is not int
                or not 1<=row["revision"]<2**63):
                raise ValueError("invalid_plan_preference")
            result[key]=dict(row)
        return result
    return lane(raw["current"]),lane(raw["historical"])

def assess(goal,observations,constraints,scoped):
    graph=validate(goal,observations,constraints,scoped)
    parsed=parse(observations,graph)
    receipt={"schema":SCHEMA,"declared":parsed is not None,
        "graph_sha256":graph.get("graph_sha256"),"constraints_sha256":digest(constraints),
        "scope_admitted":scoped is True,"effective":[],"overrides":[],"held":[],
        "review_hold":False,"owner_identity_verified":False,"historical_store_authenticated":False,
        "hard_constraints_changed":False,"durable_preferences_mutated":False,
        "execution_allowed":False,"grants_authority":False}
    if parsed is not None:
        current,history=parsed
        mandatory=set(graph["required_closure"])
        for key in sorted(set(current)|set(history)):
            now,old=current.get(key),history.get(key)
            selected=now if now is not None else old
            if now is not None and old is not None:
                receipt["overrides"].append({"step_id":key,"current_sha256":digest(now),
                    "historical_sha256":digest(old),"current_revision":now["revision"],
                    "historical_revision":old["revision"],"changed":(now["prefer"],now["weight"])!=(old["prefer"],old["weight"]),
                    "reason":"current_explicit_report_precedence"})
            # No historical fallback into the optimizer without provenance.
            if scoped is not True or now is None or (key in mandatory and not selected["prefer"]):
                receipt["held"].append({"step_id":key,"reason":"scope_not_admitted" if scoped is not True
                    else "historical_preference_unverified" if now is None else "mandatory_step_cannot_be_excluded"})
                continue
            receipt["effective"].append({**selected,"source":"current_explicit_report","review_only":True})
        receipt["review_hold"]=bool(receipt["held"])
    return {**receipt,"preference_sha256":digest(receipt)}

def verify_cycle_preferences(cycle):
    expected=assess(cycle["goal"],cycle["observations"],cycle["constraints"],
                    cycle["context_manifest"]["scope_admission_checked"])
    if canonical(expected)!=canonical(cycle["evidence"]["plan_preferences"]):
        raise ValueError("plan_preference_receipt_mismatch")
    return expected

OWNER_ENV="MSC_MASTER_PLAN_PREFERENCE_GRANTS"
OWNER_ACTION="attest_current_preferences"
OWNER_SCHEMA="MSC-PLAN-PREFERENCE-ATTESTATION-1.0"
DDL="""CREATE TABLE IF NOT EXISTS cognitive_owner_preference_attestations(
 cycle_id TEXT PRIMARY KEY REFERENCES cognitive_cycles(cycle_id),
 revision_sha256 TEXT NOT NULL,pref_sha256 TEXT NOT NULL,
 receipt_json TEXT NOT NULL,created_at TEXT NOT NULL);"""
GRANT_FIELDS={"grant_id","owner","cycle_id","revision_sha256","pref_sha256","token_sha256","expires_at"}

def owner_policy(environ=None):
    raw=(os.environ if environ is None else environ).get(OWNER_ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        values=json.loads(raw,object_pairs_hook=unique)
        if type(values) is not list or len(values)>64:
            raise ValueError()
        seen=set();tokens=set()
        for row in values:
            if (type(row) is not dict or set(row)!=GRANT_FIELDS
                or any(type(row[k]) is not str or not ID.fullmatch(row[k]) for k in ("grant_id","owner","cycle_id"))
                or any(type(row[k]) is not str or not HEX.fullmatch(row[k]) for k in ("revision_sha256","pref_sha256","token_sha256"))
                or row["grant_id"] in seen or row["token_sha256"] in tokens):
                raise ValueError()
            expiry(row["expires_at"])
            seen.add(row["grant_id"]);tokens.add(row["token_sha256"])
        return values
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("owner_preference_policy_invalid") from None

def owner_authorize(headers,body,*,environ=None,now=None):
    if (type(body) is not dict or set(body)!={"cycle_id","revision_sha256","pref_sha256","action"}
        or type(body["cycle_id"]) is not str or not ID.fullmatch(body["cycle_id"])
        or any(type(body[k]) is not str or not HEX.fullmatch(body[k]) for k in ("revision_sha256","pref_sha256"))
        or body["action"]!=OWNER_ACTION):
        raise ValueError("owner_preference_attestation_request_invalid")
    values=headers.get_all("Authorization",[]) if hasattr(headers,"get_all") else [
        value for name,value in headers.items() if type(name) is str and name.lower()=="authorization"]
    if len(values)!=1 or type(values[0]) is not str or not values[0].startswith("Bearer "):
        raise PermissionError("owner_preference_grant_required")
    token=values[0][7:]
    if not 32<=len(token)<=512 or any(not 33<=ord(x)<=126 for x in token):
        raise PermissionError("owner_preference_grant_required")
    now=datetime.now(timezone.utc) if now is None else now
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise PermissionError("owner_preference_clock_invalid")
    key=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[r for r in owner_policy(environ) if (
        r["cycle_id"],r["revision_sha256"],r["pref_sha256"])==(
        body["cycle_id"],body["revision_sha256"],body["pref_sha256"])
        and hmac.compare_digest(key,r["token_sha256"]) and expiry(r["expires_at"])>now]
    if len(matches)!=1:
        raise PermissionError("owner_preference_grant_denied")
    return matches[0]

def attest(con,cycle,grant,now):
    if not con.in_transaction:
        raise ValueError("owner_preference_transaction_required")
    con.execute("SAVEPOINT owner_preference_attest")
    try:
        result=_attest(con,cycle,grant,now)
    except BaseException:
        con.execute("ROLLBACK TO owner_preference_attest")
        con.execute("RELEASE owner_preference_attest")
        raise
    con.execute("RELEASE owner_preference_attest")
    return result

def _attest(con,cycle,grant,now):
    """Immutable current-owner provenance, never a new optimizer override."""
    from services.fabric.msc_plan_revision import verify_cycle_plan_revision
    if not con.in_transaction or not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("owner_preference_transaction_required")
    rev=verify_cycle_plan_revision(cycle)
    preference=verify_cycle_preferences(cycle)
    current=cycle["observations"].get(FIELD,{})
    if (not preference["declared"] or not preference["scope_admitted"]
        or type(current) is not dict or not current.get("current")
        or rev["scope_admitted"] is not True or not rev["declared"]
        or grant["cycle_id"]!=cycle["cycle_id"] or grant["revision_sha256"]!=rev["revision_sha256"]
        or grant["pref_sha256"]!=preference["preference_sha256"]
        or expiry(grant["expires_at"])<=now):
        raise PermissionError("owner_preference_attestation_denied")
    material={"schema":OWNER_SCHEMA,"cycle_id":cycle["cycle_id"],
        "revision_sha256":rev["revision_sha256"],"preference_sha256":preference["preference_sha256"],
        "owner":grant["owner"],"grant_id":grant["grant_id"],"grant_sha256":digest(grant),
        "current_rows_sha256":digest(current["current"]),"historical_rows_sha256":digest(current["historical"]),
        "current_precedence_preserved":True,"historical_not_automatically_applied":True,
        "review_hold":preference["review_hold"],"execution_allowed":False,"grants_authority":False}
    receipt={**material,"attestation_sha256":digest(material)}
    old=con.execute("SELECT revision_sha256,pref_sha256,receipt_json,created_at FROM cognitive_owner_preference_attestations WHERE cycle_id=?",
        (cycle["cycle_id"],)).fetchone()
    if old is not None:
        if (old[0]!=rev["revision_sha256"] or old[1]!=preference["preference_sha256"]
            or json.loads(old[2],object_pairs_hook=unique)!=receipt):
            raise PermissionError("owner_preference_attestation_conflict")
        if expiry(old[3])>now:
            raise PermissionError("owner_preference_attestation_clock_regressed")
        return receipt
    con.execute("INSERT INTO cognitive_owner_preference_attestations VALUES(?,?,?,?,?)",
        (cycle["cycle_id"],rev["revision_sha256"],preference["preference_sha256"],
            json.dumps(receipt,sort_keys=True),now.astimezone(timezone.utc).isoformat()))
    saved=con.execute("SELECT revision_sha256,pref_sha256,receipt_json,created_at FROM cognitive_owner_preference_attestations WHERE cycle_id=?",(cycle["cycle_id"],)).fetchone()
    if saved is None or saved[0]!=rev["revision_sha256"] or saved[1]!=preference["preference_sha256"] or json.loads(saved[2],object_pairs_hook=unique)!=receipt or expiry(saved[3])!=now:
        raise ValueError("owner_preference_attestation_postcondition")
    if verify_cycle_plan_revision(cycle)!=rev or verify_cycle_preferences(cycle)!=preference or digest(current["current"])!=receipt["current_rows_sha256"] or digest(current["historical"])!=receipt["historical_rows_sha256"]:
        raise ValueError("owner_preference_attestation_source_changed")
    return receipt

def history(con,cycle,grant,now):
    """Retrieve durable prior owner-attested preferences for the exact same
    scope, objective and graph. Current explicit rows always take precedence.
    Historical records remain advisory and never enter the optimizer.
    """
    from services.fabric.msc_plan_revision import verify_registered
    rev=verify_registered(con,cycle)
    if grant["cycle_id"]!=cycle["cycle_id"] or grant["revision_sha256"]!=rev["revision_sha256"] or expiry(grant["expires_at"])<=now:
        raise PermissionError("owner_preference_history_binding_denied")
    current=verify_cycle_preferences(cycle)
    if not current["declared"] or current["scope_admitted"] is not True or grant["pref_sha256"]!=current["preference_sha256"]:
        raise PermissionError("owner_preference_history_binding_denied")
    rows=con.execute("""SELECT a.cycle_id,a.revision_sha256,a.pref_sha256,a.receipt_json,c.result_json,a.created_at
        FROM cognitive_owner_preference_attestations a JOIN cognitive_cycles c ON c.cycle_id=a.cycle_id
        WHERE a.cycle_id<>? AND json_valid(a.receipt_json) AND json_extract(a.receipt_json,'$.owner')=?
        ORDER BY a.created_at DESC,a.cycle_id LIMIT 65""",(cycle["cycle_id"],grant["owner"])).fetchall()
    explicit={r["step_id"] for r in cycle["observations"][FIELD]["current"]}
    selected={};overrides=set()
    for cid,revision,pref,raw,core,created in rows[:64]:
        r=json.loads(raw);old=json.loads(core)
        if (r.get("schema")!=OWNER_SCHEMA or r.get("cycle_id")!=cid or r.get("owner")!=grant["owner"]
            or r.get("revision_sha256")!=revision or r.get("preference_sha256")!=pref
            or r.get("execution_allowed") is not False or r.get("grants_authority") is not False
            or r.get("attestation_sha256")!=digest({k:v for k,v in r.items() if k!="attestation_sha256"})):
            raise ValueError("owner_preference_history_receipt_changed")
        if old.get("cycle_id")!=cid or r.get("current_precedence_preserved") is not True or r.get("historical_not_automatically_applied") is not True:
            raise ValueError("owner_preference_history_origin_changed")
        old_rev=verify_registered(con,old)
        old_pref=verify_cycle_preferences(old)
        if r.get("review_hold") is not old_pref["review_hold"] or old_rev["revision_sha256"]!=revision or old_pref["preference_sha256"]!=pref or r["current_rows_sha256"]!=digest(old["observations"][FIELD]["current"]) or r["historical_rows_sha256"]!=digest(old["observations"][FIELD]["historical"]):
            raise ValueError("owner_preference_history_origin_changed")
        if expiry(created)>now:
            raise ValueError("owner_preference_history_clock_regressed")
        if any(old_rev[k]!=rev[k] for k in ("scope_sha256","objective_sha256","graph_sha256")) or old_pref["constraints_sha256"]!=current["constraints_sha256"]:
            continue
        for item in old["observations"][FIELD]["current"]:
            # The grant attests CURRENT preferences, not arbitrary historical
            # reports that happen to be included in the same request.
            key=item["step_id"]
            if key in explicit:
                overrides.add(key)
            elif key not in selected:
                selected[key]={"step_id":key,"prior_prefer":item["prefer"],"prior_weight":item["weight"],
                    "origin_attestation_sha256":r["attestation_sha256"],"historical_only":True}
    material={"schema":"MSC-OWNER-PREFERENCE-HISTORY-1.0","cycle_id":cycle["cycle_id"],"revision_sha256":rev["revision_sha256"],
        "historical_suggestions":[selected[k] for k in sorted(selected)],"current_override_step_ids":sorted(overrides),
        "history_window_truncated":len(rows)>64,"historical_grants_reauthenticated":False,
        "historical_automatically_applied":False,"hard_constraints_changed":False,"execution_allowed":False,"grants_authority":False}
    return {**material,"history_sha256":digest(material)}
