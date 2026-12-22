"""PR37-170: authenticated, durable emergency stop for local autonomy admission."""
import hashlib
import hmac
import json
import os
from services.fabric import msc_autonomy_pause as admission
from services.fabric import msc_autonomy_scheduler as scheduler
from services.fabric.msc_autonomy_modes import clock
from services.fabric.msc_plan_approval import expiry,unique,ID,HEX
from services.fabric.msc_goal_normalization import digest

ENV="MSC_MASTER_AUTONOMY_EMERGENCY_STOP_GRANTS"
FIELDS={"grant_id","operator","token_sha256","expected_revision","expected_control_sha256","expires_at"}

def policy(environ):
    try:
        raw=environ.get(ENV,"[]")
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        ids=set();tokens=set()
        for r in rows:
            if type(r) is not dict or set(r)!=FIELDS:
                raise ValueError()
            if any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator")):
                raise ValueError()
            if any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("token_sha256","expected_control_sha256")):
                raise ValueError()
            if type(r["expected_revision"]) is not int or not 0<=r["expected_revision"]<admission.MAX_HISTORY:
                raise ValueError()
            if r["grant_id"] in ids or r["token_sha256"] in tokens:
                raise ValueError()
            expiry(r["expires_at"]);ids.add(r["grant_id"]);tokens.add(r["token_sha256"])
        return rows
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("autonomy_emergency_stop_policy_invalid") from None

def engage(con,expected_revision,expected_control_sha256,token,now,*,environ=None):
    scheduler.tx(con);current=clock(now)
    if type(expected_revision) is not int or type(expected_control_sha256) is not str or not HEX.fullmatch(expected_control_sha256):
        raise ValueError("autonomy_emergency_stop_request_invalid")
    if type(token) is not str or not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("autonomy_emergency_stop_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[g for g in policy(os.environ if environ is None else environ)
             if hmac.compare_digest(g["token_sha256"],hashed) and expiry(g["expires_at"])>current
             and (g["expected_revision"],g["expected_control_sha256"])==(expected_revision,expected_control_sha256)]
    if len(matches)!=1:
        raise PermissionError("autonomy_emergency_stop_grant_denied")
    grant=matches[0];old=admission.load(con)
    if old["state"]=="EMERGENCY_STOPPED":
        if old["grant_fingerprint"]==digest(grant) and current>=expiry(old["changed_at"]):
            if grant not in policy(os.environ if environ is None else environ) or admission.load(con)!=old:
                raise PermissionError("autonomy_emergency_stop_grant_changed")
            return old
        raise PermissionError("autonomy_emergency_stop_already_engaged")
    if (old["revision"],old["control_sha256"])!=(expected_revision,expected_control_sha256):
        raise PermissionError("autonomy_emergency_stop_pin_changed")
    if old["revision"]>=admission.MAX_HISTORY:
        raise PermissionError("autonomy_emergency_stop_history_capacity")
    if old["revision"] and current<expiry(old["changed_at"]):
        raise PermissionError("autonomy_emergency_stop_clock_regressed")
    material={"schema":admission.SCHEMA,"revision":old["revision"]+1,"state":"EMERGENCY_STOPPED",
        "previous_sha256":old["control_sha256"],"changed_at":scheduler.stamp(current),
        "drain_deadline":scheduler.stamp(current),"grant_id":grant["grant_id"],"operator":grant["operator"],
        "grant_fingerprint":digest(grant),"grant_expires_at":scheduler.stamp(expiry(grant["expires_at"])),
        "automatic_resume":False,"execution_allowed":False,"grants_authority":False}
    receipt={**material,"control_sha256":digest(material)}
    prior_latch=con.execute("SELECT revision,control_sha256 FROM cognitive_autonomy_emergency_latch WHERE singleton=1").fetchone()
    con.execute("SAVEPOINT autonomy_emergency_stop_unit")
    try:
        con.execute("INSERT INTO cognitive_autonomy_admission_controls VALUES(?,?)",(receipt["revision"],json.dumps(receipt,sort_keys=True)))
        # Independent latch corroborates the append-only control history.
        if prior_latch is None:
            con.execute("INSERT INTO cognitive_autonomy_emergency_latch VALUES(1,?,?)",(receipt["revision"],receipt["control_sha256"]))
        elif con.execute("UPDATE cognitive_autonomy_emergency_latch SET revision=?,control_sha256=? WHERE singleton=1 AND revision=? AND control_sha256=?",
            (receipt["revision"],receipt["control_sha256"],*prior_latch)).rowcount!=1:
            raise ValueError("autonomy_emergency_latch_changed")
        saved_latch=con.execute("SELECT revision,control_sha256 FROM cognitive_autonomy_emergency_latch WHERE singleton=1").fetchone()
        if admission.load(con)!=receipt or saved_latch is None or tuple(saved_latch)!=(receipt["revision"],receipt["control_sha256"]):
            raise ValueError("autonomy_emergency_stop_persistence_invalid")
        if grant not in policy(os.environ if environ is None else environ):
            raise PermissionError("autonomy_emergency_stop_grant_changed")
        try:
            admission.require_open(con)
        except PermissionError:
            pass
        else:
            raise ValueError("autonomy_emergency_stop_admission_not_latched")
    except BaseException:
        con.execute("ROLLBACK TO autonomy_emergency_stop_unit")
        con.execute("RELEASE autonomy_emergency_stop_unit")
        raise
    con.execute("RELEASE autonomy_emergency_stop_unit")
    return receipt
