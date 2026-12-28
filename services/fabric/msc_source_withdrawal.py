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
LANES=frozenset({"memory","association","world","world_revision","rule_revision","domain_input","domain_revision","domain_grant","learning_source"})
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

def domain_keys(domain):
    """Stable exact-input, revision and grant fences for native domain adapters."""
    if not domain or "native_evidence" not in domain:
        return []
    from services.fabric.msc_plan_approval import HEX
    e=domain["native_evidence"]
    if (type(e) is not dict or any(type(e.get(k)) is not str or not HEX.fullmatch(e[k]) for k in ("input_sha256","source_revision_sha256","grant_binding"))):
        raise ValueError("source_domain_dependency_invalid")
    keys=[key("domain_input",e["input_sha256"]),key("domain_revision",e["source_revision_sha256"]),key("domain_grant",e["grant_binding"])]
    if "source_identity_sha256" in e:
        ref=e["source_identity_sha256"]
        if e.get("domain")!="learning" or type(ref) is not str or not HEX.fullmatch(ref):
            raise ValueError("source_learning_dependency_invalid")
        keys.append(key("learning_source",ref))
    return sorted(keys)

def manifest(dependencies,domain=None):
    keys={key(r["lane"],r["reference"]) for r in dependencies["dependencies"]}
    if dependencies["world_revision"] is not None:
        keys.add(key("world_revision",str(dependencies["world_revision"])))
    keys.add(key("rule_revision",dependencies["rule_revision"]))
    keys.update(domain_keys(domain))
    if len(keys)>36:
        raise ValueError("source_reverse_index_capacity")
    material={"schema":SCHEMA,"source_keys":sorted(keys),"dependencies_sha256":digest(dependencies),
        "grants_authority":False}
    return {**material,"manifest_sha256":digest(material)}

def register(con,cycle_id,receipt,*,historical=False):
    if not con.in_transaction:
        raise ValueError("source_registry_transaction_required")
    from services.fabric.msc_plan_approval import HEX
    keys=receipt.get("source_keys")
    if (type(keys) is not list or len(keys)>36 or any(type(k) is not str or not HEX.fullmatch(k) for k in keys)
        or keys!=sorted(set(keys)) or receipt.get("schema")!=SCHEMA or receipt.get("grants_authority") is not False
        or receipt.get("manifest_sha256")!=digest({k:v for k,v in receipt.items() if k!="manifest_sha256"})):
        raise ValueError("source_registry_manifest_invalid")
    if not historical:
        require_keys(con,keys)
    con.execute("SAVEPOINT source_registration_unit")
    try:
        con.execute("INSERT INTO cognitive_source_dependency_manifests VALUES(?,?)",(cycle_id,receipt["manifest_sha256"]))
        con.executemany("INSERT INTO cognitive_source_reverse_dependencies VALUES(?,?)",[(cycle_id,k) for k in receipt["source_keys"]])
        verify_registered(con,cycle_id,receipt)
        if not historical:
            require_keys(con,keys)
    except BaseException:
        con.execute("ROLLBACK TO source_registration_unit")
        con.execute("RELEASE source_registration_unit")
        raise
    con.execute("RELEASE source_registration_unit")

def verify_registered(con,cycle_id,receipt):
    row=con.execute("SELECT manifest_sha256 FROM cognitive_source_dependency_manifests WHERE cycle_id=?",(cycle_id,)).fetchone()
    keys=[r[0] for r in con.execute("SELECT source_key FROM cognitive_source_reverse_dependencies WHERE cycle_id=? ORDER BY source_key LIMIT 37",(cycle_id,))]
    if row is None or row[0]!=receipt["manifest_sha256"] or keys!=receipt["source_keys"]:
        raise ContextHold(["native_source_reverse_index_changed"])

def _valid_source_key(value):
    return type(value) is str and len(value)==64 and all(c in "0123456789abcdef" for c in value)

def load(con,source_key):
    if not _valid_source_key(source_key):
        raise ValueError("source_withdrawal_reference_invalid")
    # One SQLite statement observes the receipt and tombstone in one snapshot,
    # even when a standalone caller has not opened a read transaction.
    row=con.execute("""SELECT w.grant_id,w.receipt_json,t.receipt_sha256
        FROM (SELECT ? AS source_key) k
        LEFT JOIN cognitive_source_withdrawals w ON w.source_key=k.source_key
        LEFT JOIN cognitive_source_withdrawal_tombstones t ON t.source_key=k.source_key""",(source_key,)).fetchone()
    if row==(None,None,None) or all(v is None for v in row):
        return None
    if any(v is None for v in row):
        raise ContextHold(["native_source_withdrawal_history_gap"])
    from services.fabric.msc_plan_approval import expiry,unique,HEX,ID
    if type(row[1]) is not str or len(row[1])>16384:
        raise ValueError("source_withdrawal_receipt_limit")
    r=json.loads(row[1],object_pairs_hook=unique)
    fields={"schema","source_key","grant_id","operator","grant_sha256","recorded_at","withdrawn","grants_authority","historical_records_deleted","automatic_reauthorization","receipt_sha256"}
    if (type(r) is not dict or set(r)!=fields
        or r["historical_records_deleted"] is not False or r["automatic_reauthorization"] is not False
        or any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("source_key","grant_sha256","receipt_sha256"))
        or any(type(r[k]) is not str or not ID.fullmatch(r[k]) for k in ("grant_id","operator"))):
        raise ValueError("source_withdrawal_receipt_invalid")
    if (type(r) is not dict or r.get("schema")!=SCHEMA or r.get("source_key")!=source_key
        or r.get("grant_id")!=row[0] or r.get("withdrawn") is not True or r.get("grants_authority") is not False
        or r.get("receipt_sha256")!=row[2] or r.get("receipt_sha256")!=digest({k:v for k,v in r.items() if k!="receipt_sha256"})):
        raise ValueError("source_withdrawal_receipt_invalid")
    expiry(r["recorded_at"])
    return r

def require_keys(con,keys):
    if type(keys) not in (list,tuple,set,frozenset) or any(not _valid_source_key(k) for k in keys):
        raise ValueError("source_withdrawal_reference_invalid")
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

def require_registry_pairs(con):
    if con.execute("SELECT COUNT(*) FROM (SELECT source_key FROM cognitive_source_withdrawals LIMIT ?)",(MAX_WITHDRAWALS+1,)).fetchone()[0]>MAX_WITHDRAWALS:
        raise ValueError("source_withdrawal_registry_capacity")
    for first,second in (("cognitive_source_withdrawals","cognitive_source_withdrawal_tombstones"),("cognitive_source_withdrawal_tombstones","cognitive_source_withdrawals")):
        if con.execute(f"SELECT 1 FROM {first} a LEFT JOIN {second} b ON a.source_key=b.source_key WHERE b.source_key IS NULL LIMIT 1").fetchone():
            raise ContextHold(["native_source_withdrawal_history_gap"])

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
    grant=matches[0];require_registry_pairs(con);prior=load(con,source_key)
    if prior is not None:
        if prior["grant_sha256"]!=digest(grant) or now<expiry(prior["recorded_at"]):
            raise PermissionError("source_withdrawal_grant_changed")
        if grant not in policy(os.environ if environ is None else environ) or load(con,source_key)!=prior:
            raise PermissionError("source_withdrawal_policy_changed")
        return prior
    if con.execute("SELECT COUNT(*) FROM cognitive_source_withdrawals").fetchone()[0]>=MAX_WITHDRAWALS:
        raise PermissionError("source_withdrawal_capacity")
    material={"schema":SCHEMA,"source_key":source_key,"grant_id":grant["grant_id"],"operator":grant["operator"],
        "grant_sha256":digest(grant),"recorded_at":now.isoformat(),"withdrawn":True,"grants_authority":False,
        "historical_records_deleted":False,"automatic_reauthorization":False}
    r={**material,"receipt_sha256":digest(material)}
    con.execute("SAVEPOINT source_withdrawal_unit")
    try:
        con.execute("INSERT INTO cognitive_source_withdrawals VALUES(?,?,?)",(source_key,grant["grant_id"],json.dumps(r,sort_keys=True)))
        con.execute("INSERT INTO cognitive_source_withdrawal_tombstones VALUES(?,?)",(source_key,r["receipt_sha256"]))
        if load(con,source_key)!=r:
            raise ValueError("source_withdrawal_postcondition_failed")
        require_registry_pairs(con)
        if grant not in policy(os.environ if environ is None else environ):
            raise PermissionError("source_withdrawal_policy_changed")
    except BaseException:
        con.execute("ROLLBACK TO source_withdrawal_unit")
        con.execute("RELEASE source_withdrawal_unit")
        raise
    con.execute("RELEASE source_withdrawal_unit")
    return r


def withdraw_many(con,entries,now,*,environ=None):
    """Commit all explicitly granted native source fences in one caller transaction.

    A revocation may cover input, revision and grant references together. Each
    entry still requires its own exact owner credential. No cross-database
    transaction, external provider authentication or source deletion is implied.
    """
    if not con.in_transaction or not isinstance(now,datetime) or now.tzinfo is None:
        raise ValueError("source_withdrawal_transaction_or_clock_invalid")
    if type(entries) is not list or not 1<=len(entries)<=32:
        raise ValueError("source_withdrawal_batch_invalid")
    # Detach bounded scalar fields and reject aliases before any registry writes.
    requests=[];seen=set()
    for entry in entries:
        if type(entry) is not dict or set(entry)!={"lane","reference","token"}:
            raise ValueError("source_withdrawal_batch_invalid")
        lane,reference,token=entry["lane"],entry["reference"],entry["token"]
        source_key=key(lane,reference)
        if source_key in seen:
            raise ValueError("source_withdrawal_batch_duplicate")
        seen.add(source_key)
        if type(token) is not str or not 32<=len(token)<=512 or any(not 33<=ord(c)<=126 for c in token):
            raise PermissionError("source_withdrawal_grant_required")
        requests.append((lane,reference,token))
    # Bind all grants to a single configuration snapshot. A changed policy
    # invalidates the complete batch before its savepoint is released.
    live=os.environ if environ is None else environ
    raw=live.get(ENV,"[]")
    snapshot={ENV:raw}
    policy(snapshot)
    con.execute("SAVEPOINT source_withdrawal_batch")
    try:
        receipts=[withdraw(con,lane,reference,token,now,environ=snapshot)
                  for lane,reference,token in requests]
        if any(load(con,r["source_key"])!=r for r in receipts):
            raise ValueError("source_withdrawal_batch_postcondition_failed")
        if live.get(ENV,"[]")!=raw:
            raise PermissionError("source_withdrawal_policy_changed")
    except BaseException:
        con.execute("ROLLBACK TO source_withdrawal_batch")
        con.execute("RELEASE source_withdrawal_batch")
        raise
    con.execute("RELEASE source_withdrawal_batch")
    return {"receipts":receipts,"registry_atomic":True,"cross_store_atomic":False,
            "grants_authority":False,"historical_records_deleted":False}


def backfill(con,*,after="",limit=32):
    """Index historical receipts without reauthorizing or rewriting inference.

    A caller walks the stable cycle-ID cursor until next_after is None.
    Existing manifests must validate before adding the domain keys introduced
    by this upgrade. Pre-receipt cycles remain audit-only.
    """
    from services.fabric.msc_source_dependencies import index,cycle_args
    if not con.in_transaction:
        raise ValueError("source_registry_transaction_required")
    if type(after) is not str or len(after)>160 or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("source_withdrawal_page_invalid")
    rows=con.execute("SELECT cycle_id,result_json FROM cognitive_cycles WHERE cycle_id>? ORDER BY cycle_id LIMIT ?",(after,limit+1)).fetchall()
    indexed=0;audit_only=0
    con.execute("SAVEPOINT source_backfill_unit")
    try:
        for cid,raw in rows[:limit]:
            cycle=json.loads(raw)
            if cycle.get("cycle_id")!=cid:
                raise ValueError("source_backfill_cycle_identity")
            evidence=cycle.get("evidence",{})
            deps=evidence.get("source_dependencies")
            if deps is None:
                audit_only+=1
                continue
            if canonical(index(**cycle_args(cycle)))!=canonical(deps):
                raise ContextHold(["native_source_dependency_receipt_mismatch"])
            old=manifest(deps);new=manifest(deps,evidence.get("domain_adapter"))
            stored=evidence.get("source_dependency_registry")
            if stored is not None and stored not in (old,new):
                raise ContextHold(["native_source_reverse_index_changed"])
            row=con.execute("SELECT manifest_sha256 FROM cognitive_source_dependency_manifests WHERE cycle_id=?",(cid,)).fetchone()
            if row is None:
                if stored is not None:
                    # A missing manifest for a cycle that claims registration is corruption.
                    raise ContextHold(["native_source_reverse_index_changed"])
                register(con,cid,new,historical=True)
            elif row[0]==old["manifest_sha256"]:
                if stored==new and old!=new:
                    raise ContextHold(["native_source_reverse_index_changed"])
                verify_registered(con,cid,old)
                if old!=new:
                    con.executemany("INSERT INTO cognitive_source_reverse_dependencies VALUES(?,?)",[(cid,k) for k in sorted(set(new["source_keys"])-set(old["source_keys"]))])
                    con.execute("UPDATE cognitive_source_dependency_manifests SET manifest_sha256=? WHERE cycle_id=?",(new["manifest_sha256"],cid))
            else:
                verify_registered(con,cid,new)
            verify_registered(con,cid,new)
            indexed+=1
    except BaseException:
        con.execute("ROLLBACK TO source_backfill_unit")
        con.execute("RELEASE source_backfill_unit")
        raise
    con.execute("RELEASE source_backfill_unit")
    return {"indexed":indexed,"audit_only":audit_only,"next_after":rows[limit-1][0] if len(rows)>limit else None,
            "historical_records_rewritten":False,"current_reuse_allowed":False,"grants_authority":False}

def verify_cycle_registry(con,cycle_id,dependencies,domain,stored):
    old=manifest(dependencies);new=manifest(dependencies,domain)
    if stored is not None and stored not in (old,new):
        raise ContextHold(["native_source_reverse_index_changed"])
    row=con.execute("SELECT manifest_sha256 FROM cognitive_source_dependency_manifests WHERE cycle_id=?",(cycle_id,)).fetchone()
    if row is None:
        raise ContextHold(["native_source_reverse_index_changed"])
    # Old registered cycles remain usable only with current domain authorization;
    # the migration can add domain keys without rewriting their immutable receipt.
    if stored==new and row[0]!=new["manifest_sha256"]:
        raise ContextHold(["native_source_reverse_index_changed"])
    verify_registered(con,cycle_id,new if row[0]==new["manifest_sha256"] else old)
    require_keys(con,new["source_keys"])

def affected(con,lane,reference,*,after="",limit=8):
    if type(after) is not str or len(after)>160 or type(limit) is not int or not 1<=limit<=32:
        raise ValueError("source_withdrawal_page_invalid")
    k=key(lane,reference)
    if load(con,k) is None:
        raise PermissionError("source_not_withdrawn")
    rows=con.execute("SELECT cycle_id FROM cognitive_source_reverse_dependencies WHERE source_key=? AND cycle_id>? ORDER BY cycle_id LIMIT ?",(k,after,limit+1)).fetchall()
    return {"cycle_ids":[r[0] for r in rows[:limit]],"next_after":rows[limit-1][0] if len(rows)>limit else None,
        "legacy_cycles_indexed":False,"inventory_scope":"registered_receipts_only","current_reuse_allowed":False,"grants_authority":False}
