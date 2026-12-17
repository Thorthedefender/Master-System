"""PR37-096: persistent native source withdrawal and reverse dependency index.

Withdrawals are irreversible in this registry. No source deletion, authority
expansion, or historical receipt rewriting is performed.
"""
import hashlib
import hmac
import json
import os
from datetime import datetime,timezone
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_context_manifest import ContextHold

SCHEMA="MSC-SOURCE-WITHDRAWAL-1.0"
ENV="MSC_MASTER_SOURCE_WITHDRAWAL_GRANTS"
LANES=frozenset({"memory","association","world","world_revision","rule_revision"})
MAX_GRANTS=64
MAX_WITHDRAWALS=4096
DDL="""CREATE TABLE IF NOT EXISTS cognitive_source_dependency_manifests(
    cycle_id TEXT PRIMARY KEY REFERENCES cognitive_cycles(cycle_id),manifest_sha256 TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_source_reverse_dependencies(
    cycle_id TEXT NOT NULL REFERENCES cognitive_source_dependency_manifests(cycle_id),
    source_key TEXT NOT NULL,PRIMARY KEY(cycle_id,source_key));
CREATE INDEX IF NOT EXISTS idx_cognitive_source_reverse_key ON cognitive_source_reverse_dependencies(source_key,cycle_id);
CREATE TABLE IF NOT EXISTS cognitive_source_withdrawals(
    source_key TEXT PRIMARY KEY,grant_id TEXT NOT NULL UNIQUE,receipt_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cognitive_source_withdrawal_tombstones(
    source_key TEXT PRIMARY KEY,receipt_sha256 TEXT NOT NULL);"""

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def key(lane,reference):
    if type(lane) is not str or lane not in LANES or type(reference) is not str or not 1<=len(reference)<=256:
        raise ValueError("source_withdrawal_reference_invalid")
    return digest([SCHEMA,lane,reference])

def manifest(dependencies):
    keys={key(r["lane"],r["reference"]) for r in dependencies["dependencies"]}
    if dependencies["world_revision"] is not None:
        keys.add(key("world_revision",str(dependencies["world_revision"])))
    keys.add(key("rule_revision",dependencies["rule_revision"]))
    if len(keys)>32:
        raise ValueError("source_reverse_index_capacity")
    material={"schema":SCHEMA,"source_keys":sorted(keys),"dependencies_sha256":digest(dependencies),
        "grants_authority":False}
    return {**material,"manifest_sha256":digest(material)}

def register(con,cycle_id,receipt):
    if not con.in_transaction:
        raise ValueError("source_registry_transaction_required")
    require_keys(con,receipt["source_keys"])
    con.execute("INSERT INTO cognitive_source_dependency_manifests VALUES(?,?)",(cycle_id,receipt["manifest_sha256"]))
    con.executemany("INSERT INTO cognitive_source_reverse_dependencies VALUES(?,?)",[(cycle_id,k) for k in receipt["source_keys"]])

def verify_registered(con,cycle_id,receipt):
    row=con.execute("SELECT manifest_sha256 FROM cognitive_source_dependency_manifests WHERE cycle_id=?",(cycle_id,)).fetchone()
    keys=[r[0] for r in con.execute("SELECT source_key FROM cognitive_source_reverse_dependencies WHERE cycle_id=? ORDER BY source_key LIMIT 33",(cycle_id,))]
    if row is None or row[0]!=receipt["manifest_sha256"] or keys!=receipt["source_keys"]:
        raise ContextHold(["native_source_reverse_index_changed"])

def load(con,source_key):
    row=con.execute("SELECT grant_id,receipt_json FROM cognitive_source_withdrawals WHERE source_key=?",(source_key,)).fetchone()
    pin=con.execute("SELECT receipt_sha256 FROM cognitive_source_withdrawal_tombstones WHERE source_key=?",(source_key,)).fetchone()
    if row is None and pin is None:
        return None
    if row is None or pin is None:
        raise ContextHold(["native_source_withdrawal_history_gap"])
    from services.fabric.msc_plan_approval import expiry
    r=json.loads(row[1])
    if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("source_key")!=source_key
        or r.get("grant_id")!=row[0] or r.get("withdrawn") is not True or r.get("grants_authority") is not False
        or r.get("receipt_sha256")!=pin[0] or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})):
        raise ValueError("source_withdrawal_receipt_invalid")
    expiry(r["recorded_at"])
    return r

def require_keys(con,keys):
    for k in keys:
        if load(con,k) is not None:
            raise ContextHold(["native_source_explicitly_withdrawn"])

def policy(environ):
    from services.fabric.msc_plan_approval import unique,expiry,HEX,ID
    raw=environ.get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>MAX_GRANTS:
            raise ValueError()
        ids=set();tokens=set()
        for r in rows:
            if (type(r) is not dict or set(r)!={"grant_id","operator","source_key","token_sha256","expires_at"}
                or any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator"))
                or any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("source_key","token_sha256"))
                or r["grant_id"] in ids or r["token_sha256"] in tokens):
                raise ValueError()
            expiry(r["expires_at"]);ids.add(r["grant_id"]);tokens.add(r["token_sha256"])
        return rows
    except (TypeError,ValueError,KeyError,OverflowError,RecursionError):
        raise PermissionError("source_withdrawal_policy_invalid") from None

def withdraw(con,lane,reference,token,now,*,environ=None):
    from services.fabric.msc_plan_approval import expiry
    if not con.in_transaction or not isinstance(now,datetime) or now.tzinfo is None:
        raise ValueError("source_withdrawal_transaction_or_clock_invalid")
    now=now.astimezone(timezone.utc);source_key=key(lane,reference)
    if type(token) is not str or not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
        raise PermissionError("source_withdrawal_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[g for g in policy(os.environ if environ is None else environ) if g["source_key"]==source_key
        and hmac.compare_digest(g["token_sha256"],hashed) and now<expiry(g["expires_at"])]
    if len(matches)!=1:
        raise PermissionError("source_withdrawal_grant_denied")
    grant=matches[0];prior=load(con,source_key)
    if prior is not None:
        if prior["grant_sha256"]!=digest(grant) or now<expiry(prior["recorded_at"]):
            raise PermissionError("source_withdrawal_grant_changed")
        return prior
    if con.execute("SELECT COUNT(*) FROM cognitive_source_withdrawals").fetchone()[0]>=MAX_WITHDRAWALS:
        raise PermissionError("source_withdrawal_capacity")
    material={"schema":SCHEMA,"source_key":source_key,"grant_id":grant["grant_id"],"operator":grant["operator"],
        "grant_sha256":digest(grant),"recorded_at":now.isoformat(),"withdrawn":True,"grants_authority":False,
        "historical_records_deleted":False,"automatic_reauthorization":False}
    r={**material,"receipt_sha256":digest(material)}
    con.execute("INSERT INTO cognitive_source_withdrawals VALUES(?,?,?)",(source_key,grant["grant_id"],json.dumps(r,sort_keys=True)))
    con.execute("INSERT INTO cognitive_source_withdrawal_tombstones VALUES(?,?)",(source_key,r["receipt_sha256"]))
    return r

def affected(con,lane,reference,*,after="",limit=8):
    if type(after) is not str or len(after)>160 or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("source_withdrawal_page_invalid")
    k=key(lane,reference)
    if load(con,k) is None:
        raise PermissionError("source_not_withdrawn")
    rows=con.execute("SELECT cycle_id FROM cognitive_source_reverse_dependencies WHERE source_key=? AND cycle_id>? ORDER BY cycle_id LIMIT ?",(k,after,limit+1)).fetchall()
    return {"cycle_ids":[r[0] for r in rows[:limit]],"next_after":rows[limit-1][0] if len(rows)>limit else None,
        "legacy_cycles_indexed":False,"current_reuse_allowed":False,"grants_authority":False}
